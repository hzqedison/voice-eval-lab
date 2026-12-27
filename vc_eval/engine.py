"""Serial VRAM-safe, language-aware, extensible N-engine evaluation orchestrator.

Automatically discovers and executes all enabled plugins under `vc_eval/engines/`, releasing
CUDA/MPS device memory after every stage so 8GB GPUs and Apple Silicon Macs never OOM.
"""

from __future__ import annotations

import gc
import logging
import random
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Dict, List, Optional

import numpy as np
import torch

from .accelerator import (
    configure_macos_mps_env,
    detect_accelerators,
    enable_fast_math_backends,
    get_precision_mode,
    is_qwen3_asr_supported,
)
from .audio_io import AudioData, compute_dsp_stats, prepare_audio, resample_deterministic
from .diagnostics_ai import compute_spectral_profile, compute_vocal_clarity_profile
from .voice_diagnostics import (
    compute_metallic_vocoder_profile,
    compute_noise_hallucination_metrics,
    compute_pitch_and_formant_profile,
    compute_streaming_glitch_profile,
)
from .voip_sim import simulate_voip_chain
from .engines import (
    EvalStageContext,
    get_all_plugins,
    get_default_engines_for_language,
    get_engine_catalog,
)
from .i18n import get_ui_language, resolve_speech_language
from .net_env import (
    configure_hf_mirror,
    configure_local_model_cache,
    get_optimal_inference_profile,
    inspect_models_status,
    local_hf_offline_guard,
)
from .runtime_cache import (
    build_eval_cache_key,
    compute_audio_digest,
    detect_gpu_free_vram_gb,
    get_eval_cache,
    get_model_cache,
)
from .scoring import SampleEvalResult, compute_scores, get_result_content_type, normalize_content_type

SINGING_ONLY_ENGINES = frozenset({"singmos", "sing_pitch"})

configure_macos_mps_env()
configure_local_model_cache()

ROOT_DIR = Path(__file__).resolve().parent.parent

# Dynamically populated from `vc_eval/engines/` plugins (kept for backward compatibility)
ENGINE_CATALOG = get_engine_catalog()


def set_deterministic(seed: int = 42) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    if hasattr(torch.backends, "cudnn"):
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False


def resolve_device(pref: str) -> str:
    if pref == "auto":
        if torch.cuda.is_available():
            return "cuda:0"
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            return "mps"
        return "cpu"
    return pref


_LOG = logging.getLogger("vc_eval.engine")


def _current_process_rss_mb() -> Optional[float]:
    """Return current process resident memory (RSS) in MB safely across macOS/Windows/Linux."""
    try:
        import psutil  # type: ignore

        return round(float(psutil.Process().memory_info().rss) / (1024.0 * 1024.0), 1)
    except Exception:
        pass
    try:
        import resource  # type: ignore

        ru = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        if ru > 0:
            # macOS reports bytes; Linux reports KiB
            mb = ru / (1024.0 * 1024.0) if sys.platform == "darwin" else ru / 1024.0
            return round(mb, 1)
    except Exception:
        pass
    return None


def _release_device_memory() -> None:
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    if hasattr(torch, "mps"):
        try:
            if hasattr(torch.mps, "synchronize"):
                torch.mps.synchronize()
            if hasattr(torch.mps, "empty_cache"):
                torch.mps.empty_cache()
        except Exception:
            pass


class SerialMultiEngineEvaluator:
    """Runs all enabled engine plugins serially and releases GPU/MPS memory after every stage.

    Supports:
      - Mode 1: Source vs VC_1 vs VC_2 ... (source evaluated as reference + de-id / prosody / emotion)
      - Mode 2: VC_1 vs VC_2 ... (direct blind comparison without source)
      - Language Profiles: zh / en / ja / ko / global (prevents Chinese ASR from misfiring on overseas audio)
    """

    def __init__(
        self,
        cfg: dict,
        selected_engines: Optional[Dict[str, bool]] = None,
        language: Optional[str] = None,
    ) -> None:
        self.cfg = cfg
        rt = cfg.get("runtime", {})
        self.seed = int(rt.get("seed", 42))
        self.device = resolve_device(str(rt.get("device", "auto")))
        self.vram_safe = bool(rt.get("serial_vram_safe", True))
        self.mirror_mode = str(rt.get("hf_mirror", "auto"))
        raw_rt_lang = str(rt.get("language", "auto")).strip().lower()
        rt_resolved_lang = resolve_speech_language(raw_rt_lang)
        self.language = resolve_speech_language(language if language else raw_rt_lang)
        self.content_type = str(rt.get("content_type", "speech")).lower()
        self.voip_profile = str(rt.get("voip_profile", "none")).strip().lower() or "none"
        self.whisper_model = str(rt.get("whisper_model", "small")).strip().lower() or "small"
        self.model_cache_mode = str(rt.get("model_cache_mode", "auto")).strip().lower() or "auto"
        self.precision_mode = get_precision_mode(cfg)
        self.enable_eval_cache = bool(rt.get("enable_eval_cache", True))
        self.parallel_cpu_gpu = bool(rt.get("parallel_cpu_gpu", True))
        self.accel_info = detect_accelerators()
        self.profile = get_optimal_inference_profile(self.device)
        if not str(self.device).startswith("cuda"):
            try:
                torch.set_num_threads(self.profile["cpu_threads"])
            except Exception:
                pass

        lang_defaults = get_default_engines_for_language(self.language, preset="all", content_type=self.content_type)
        cfg_eng = rt.get("engines", {})
        self.engines: Dict[str, bool] = {}
        for plugin in get_all_plugins():
            key = plugin.spec.key
            if selected_engines is not None and key in selected_engines:
                self.engines[key] = bool(selected_engines[key])
            elif (
                key in cfg_eng
                and not (raw_rt_lang == "auto" and key in {"asr", "whisper"})
                and self.language == rt_resolved_lang
                and self.content_type == "speech"
            ):
                self.engines[key] = bool(cfg_eng[key])
            else:
                self.engines[key] = bool(lang_defaults.get(key, plugin.spec.default_enabled))

        # Safety guard: never run Chinese-only ASR on non-Chinese audio even if accidentally left checked
        if self.language not in ("zh", "zh-tw") and self.engines.get("asr", False):
            self.engines["asr"] = False

        # Compatibility guard: fall back cleanly from Qwen3-ASR when torch/transformers or Intel Mac lacks support
        if self.engines.get("qwen3_asr", False) and not is_qwen3_asr_supported():
            self.engines["qwen3_asr"] = False
            if not self.engines.get("asr", False) and not self.engines.get("whisper", False):
                if self.language in ("zh", "zh-tw"):
                    self.engines["asr"] = True
                else:
                    self.engines["whisper"] = True

        self._status_map = {x["key"]: bool(x.get("ready")) for x in inspect_models_status()}
        if any(enabled and not self._status_map.get(k, False) for k, enabled in self.engines.items()):
            configure_hf_mirror(self.mirror_mode)

    def evaluate_items(
        self,
        items: List[Dict[str, Optional[str]]],
        progress_cb: Optional[Callable[[int, str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
        include_source_baseline: bool = True,
        event_cb: Optional[Callable[[Dict[str, object]], None]] = None,
        precomputed_source_refs: Optional[Dict[str, SampleEvalResult]] = None,
    ) -> List[SampleEvalResult]:
        set_deterministic(self.seed)
        enable_fast_math_backends(self.precision_mode)

        def _emit(pct: int, msg: str) -> None:
            if progress_cb:
                progress_cb(pct, msg)
            else:
                line = f"[vc-eval {pct:3d}%] {msg}"
                try:
                    print(line)
                except UnicodeEncodeError:
                    enc = getattr(sys.stdout, "encoding", None) or "ascii"
                    print(line.encode(enc, errors="replace").decode(enc, errors="replace"))

        def _emit_event(payload: Dict[str, object]) -> None:
            if event_cb is not None:
                try:
                    event_cb(payload)
                except Exception:
                    pass

        def _check_cancel() -> None:
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("用户已取消评测任务")

        # Mode 1 shared source baseline auto-prepend + per-item content_type normalization
        default_item_ct = "singing" if self.content_type == "singing" else "speech"
        eval_items = []
        for it in items:
            item_copy = dict(it)
            item_copy["content_type"] = normalize_content_type(item_copy.get("content_type"), default=default_item_ct)
            eval_items.append(item_copy)

        if include_source_baseline:
            src_paths = {
                str(Path(str(it["source_path"])).resolve())
                for it in eval_items
                if it.get("source_path") and not it.get("is_source")
            }
            existing_src_pairs = {
                (str(Path(str(it["path"])).resolve()), str(it.get("content_type") or "speech"))
                for it in eval_items
                if it.get("is_source")
            }
            existing_paths = {str(Path(str(it["path"])).resolve()) for it in eval_items}
            if len(src_paths) == 1:
                sp = next(iter(src_paths))
                non_src_cts = sorted({it["content_type"] for it in eval_items if not it.get("is_source")})
                if not non_src_cts:
                    non_src_cts = ["speech"]
                if len(non_src_cts) == 1:
                    if sp not in existing_paths:
                        first_it = eval_items[0]
                        eval_items.insert(
                            0,
                            {
                                "path": sp,
                                "name": f"原声基准 ({Path(sp).stem})",
                                "group": "原声基准",
                                "ref_text": first_it.get("ref_text"),
                                "hotwords": first_it.get("hotwords"),
                                "source_path": None,
                                "target_path": None,
                                "is_source": True,
                                "content_type": non_src_cts[0],
                            },
                        )
                else:
                    # Mixed speech + singing with a shared source: insert per-domain source baselines so
                    # singing candidates are NEVER scored or retained against a speech-scored baseline.
                    ins_pos = 0
                    for src_ct in ("speech", "singing"):
                        if src_ct not in non_src_cts or (sp, src_ct) in existing_src_pairs:
                            continue
                        dom_first = next((x for x in eval_items if not x.get("is_source") and x.get("content_type") == src_ct), eval_items[0])
                        dom_tag = "歌声" if src_ct == "singing" else "说话"
                        eval_items.insert(
                            ins_pos,
                            {
                                "path": sp,
                                "name": f"原声基准·{dom_tag} ({Path(sp).stem})",
                                "group": "原声基准",
                                "ref_text": dom_first.get("ref_text"),
                                "hotwords": dom_first.get("hotwords"),
                                "source_path": None,
                                "target_path": None,
                                "is_source": True,
                                "content_type": src_ct,
                            },
                        )
                        ins_pos += 1

        has_singing = any(it.get("content_type") == "singing" for it in eval_items)
        all_plugins = get_all_plugins()
        active_plugins = []
        for p in all_plugins:
            pkey = p.spec.key
            if pkey in SINGING_ONLY_ENGINES:
                if has_singing or self.engines.get(pkey, False):
                    active_plugins.append(p)
            elif self.engines.get(pkey, False):
                active_plugins.append(p)
        if any(not self._status_map.get(p.spec.key, False) for p in active_plugins):
            configure_hf_mirror(self.mirror_mode)
        total_steps = max(1, len(active_plugins) + 2)
        # Apple Silicon shares one unified RAM/GPU pool; running 3 heavy engines concurrently
        # thrash-allocates swap. Keep CUDA+CPU overlap on discrete VRAM while serializing MPS safely.
        is_cuda_primary = str(self.device).startswith("cuda")
        low_vram_guard = False
        severe_vram_starved = False
        free_vram_gb: Optional[float] = None
        if is_cuda_primary:
            free_vram_gb = detect_gpu_free_vram_gb()
            if free_vram_gb is not None and free_vram_gb < 1.5:
                get_model_cache().release_idle_gpu_models(keep_in_ram=False)
                _release_device_memory()
                free_vram_gb = detect_gpu_free_vram_gb()
            if free_vram_gb is not None:
                low_vram_guard = free_vram_gb < 2.2
                severe_vram_starved = free_vram_gb < 0.9
                if severe_vram_starved:
                    _emit(
                        2,
                        f"[显存告警] 当前 CUDA 可用显存仅 {free_vram_gb:.2f} GB（可能被远程桌面或其他应用占用），"
                        "已自动启用逐阶段回收与 CPU 安全降级以防共享显存卡死。",
                    )
                elif low_vram_guard:
                    _emit(
                        2,
                        f"[显存保护] 当前 CUDA 可用显存 {free_vram_gb:.2f} GB 偏紧，已切换串行逐阶段释放模式。",
                    )
        use_parallel = self.parallel_cpu_gpu and is_cuda_primary and (not low_vram_guard) and len(active_plugins) > 1
        _emit_event(
            {
                "type": "run_start",
                "total_engines": len(active_plugins),
                "sample_count": len(eval_items),
                "device": str(self.device),
                "parallel": bool(use_parallel),
                "precision_mode": self.precision_mode,
                "accel_badge": str(self.accel_info.get("summary_badge") or self.device),
                "onnx_label": str(self.accel_info.get("onnx_label") or ""),
                "engines": [
                    {
                        "key": p.spec.key,
                        "name": p.spec.name,
                        "desc": p.spec.desc,
                        "cuda": bool(p.spec.supports_cuda),
                        "mps": bool(p.spec.supports_mps),
                    }
                    for p in active_plugins
                ],
            }
        )

        with tempfile.TemporaryDirectory(prefix="vc_eval_work_") as work_dir:
            _emit(3, f"并发解码与全频声学预处理 {len(eval_items)} 个音频 (PyAV/DSP · 语种: {self.language})...")
            _emit_event({"type": "stage_preprocess", "sample_count": len(eval_items), "pct": 3})
            _check_cancel()

            edge_w = float(self.cfg.get("boundary_check", {}).get("edge_window_sec", 1.5))

            def _prep_one(it: Dict[str, Optional[str]]):
                _check_cancel()
                a = prepare_audio(str(it["path"]), work_dir, alias=it.get("name"))
                voip_meta: Dict[str, object] = {}
                if self.voip_profile != "none" and not bool(it.get("is_source", False)):
                    import soundfile as sf_io

                    proc_orig, voip_meta = simulate_voip_chain(a.waveform_orig, a.orig_sr, profile=self.voip_profile)
                    proc_16k = resample_deterministic(proc_orig, a.orig_sr, 16000)
                    proc_48k = resample_deterministic(proc_orig, a.orig_sr, 48000)
                    sf_io.write(a.wav16k_path, np.clip(proc_16k, -1.0, 1.0), 16000, subtype="PCM_16")
                    sf_io.write(a.wav48k_path, np.clip(proc_48k, -1.0, 1.0), 48000, subtype="PCM_16")
                    a = AudioData(
                        path=a.path,
                        name=a.name,
                        waveform_16k=proc_16k,
                        waveform_orig=proc_orig,
                        orig_sr=a.orig_sr,
                        duration_sec=a.duration_sec,
                        wav16k_path=a.wav16k_path,
                        wav48k_path=a.wav48k_path,
                        media_info=a.media_info,
                    )
                r = SampleEvalResult(
                    name=a.name,
                    path=a.path,
                    group=str(it.get("group") or a.name),
                    is_source=bool(it.get("is_source", False)),
                    content_type=str(it.get("content_type") or default_item_ct),
                )
                r.dsp = compute_dsp_stats(a, edge_window_sec=edge_w)
                if voip_meta:
                    r.dsp.update(voip_meta)
                r.dsp.update(compute_spectral_profile(a.waveform_16k, a.waveform_orig, a.orig_sr))
                clarity_dsp, clarity_tl = compute_vocal_clarity_profile(a.waveform_16k)
                r.dsp.update(clarity_dsp)
                if clarity_tl:
                    r.timelines["clarity"] = clarity_tl
                metal_dsp, metal_ev = compute_metallic_vocoder_profile(a.waveform_16k)
                r.dsp.update(metal_dsp)
                if metal_ev:
                    r.timelines["metallic"] = metal_ev
                pf_dsp, pitch_ev = compute_pitch_and_formant_profile(a.waveform_16k)
                r.dsp.update(pf_dsp)
                if pitch_ev:
                    r.timelines["pitch_glitches"] = pitch_ev
                clk_dsp, clk_ev = compute_streaming_glitch_profile(a.waveform_16k)
                r.dsp.update(clk_dsp)
                if clk_ev:
                    r.timelines["clicks"] = clk_ev
                r.dsp.update(compute_noise_hallucination_metrics(a.waveform_16k))
                is_src_item = bool(it.get("is_source", False))
                src_p_in = "" if is_src_item else str(it.get("source_path") or "")
                tgt_p_in = "" if is_src_item else str(it.get("target_path") or "")
                r.dsp["has_source_input"] = bool(src_p_in)
                r.dsp["has_target_ref_input"] = bool(tgt_p_in)
                r.dsp["source_path"] = src_p_in
                r.dsp["target_path"] = tgt_p_in
                return a, r

            max_w = min(len(eval_items), max(1, int(self.profile.get("decode_workers", 2))))
            if max_w > 1:
                with ThreadPoolExecutor(max_workers=max_w) as ex:
                    prepped = list(ex.map(_prep_one, eval_items))
            else:
                prepped = [_prep_one(it) for it in eval_items]

            audios: List[AudioData] = [pair[0] for pair in prepped]
            results: List[SampleEvalResult] = [pair[1] for pair in prepped]
            for slot_idx, r in enumerate(results):
                p_norm = ""
                if r.path:
                    try:
                        p_norm = str(Path(r.path).resolve())
                    except Exception:
                        p_norm = str(r.path)
                role = "src" if r.is_source else "vc"
                ct_u = str(r.content_type or "speech").strip().lower() or "speech"
                r.dsp["sample_uid"] = f"{role}|{ct_u}|{p_norm or r.name}|{slot_idx}"
            audio_by_resolved: Dict[str, AudioData] = {}
            for it, a in zip(eval_items, audios):
                res_p = str(Path(str(it["path"])).resolve())
                if self.voip_profile == "none" or bool(it.get("is_source", False)):
                    if res_p not in audio_by_resolved or bool(it.get("is_source", False)):
                        audio_by_resolved[res_p] = a

            extra_refs: List[str] = []
            for it in eval_items:
                for ref_key in ("source_path", "target_path"):
                    rp = it.get(ref_key)
                    if rp:
                        res_p = str(Path(str(rp)).resolve())
                        if res_p not in audio_by_resolved and res_p not in extra_refs:
                            extra_refs.append(res_p)
            for res_p in extra_refs:
                _check_cancel()
                audio_by_resolved[res_p] = prepare_audio(res_p, work_dir)

            # Content digests for O(1) incremental cross-run sample caching
            digest_by_resolved: Dict[str, str] = {
                res_p: compute_audio_digest(a.waveform_16k, a.path) for res_p, a in audio_by_resolved.items()
            }
            item_digests: List[str] = [compute_audio_digest(a.waveform_16k, a.path) for a in audios]
            item_digests_48k: List[str] = [
                compute_audio_digest(None, a.wav48k_path) if getattr(a, "wav48k_path", None) else ""
                for a in audios
            ]
            eval_cache = get_eval_cache() if self.enable_eval_cache else None
            ui_lang = str(get_ui_language() or "en")
            manifest_map: Dict[str, Dict[str, object]] = {}
            try:
                from .model_updater import get_local_model_manifest

                manifest_map = get_local_model_manifest()
            except Exception:
                manifest_map = {}
            sing_align_mode = str((self.cfg.get("singing") or {}).get("pitch_align_mode", "auto") or "auto").strip().lower()
            from .engines.p22_voicejudge import (
                recompute_voicejudge_cross_sample_metrics,
                strip_voicejudge_batch_metrics,
                voicejudge_custom_head_fingerprint,
            )
            from .metrics_voicejudge import normalize_voicejudge_mode

            vj_mode_tag = normalize_voicejudge_mode((self.cfg.get("runtime") or {}).get("voicejudge_mode", "win6s"))
            vj_ch_fp = voicejudge_custom_head_fingerprint(self.cfg)
            any_uncached = any(
                self.engines.get(p.spec.key, False) and not self._status_map.get(p.spec.key, False)
                for p in active_plugins
            )

            def _item_cache_key(plugin_key: str, idx_item: int, auto_ref_override: Optional[str] = None) -> str:
                it = eval_items[idx_item]
                r_obj = results[idx_item]
                sp = str(Path(str(it["source_path"])).resolve()) if it.get("source_path") else None
                tp = str(Path(str(it["target_path"])).resolve()) if it.get("target_path") else None
                eff_ref_txt = it.get("ref_text") or auto_ref_override
                mf_ver = str((manifest_map.get(plugin_key) or {}).get("local_version") or "")
                ex_tag = None
                if plugin_key == "sing_pitch":
                    ex_tag = f"pam={sing_align_mode}"
                elif plugin_key == "voicejudge":
                    ex_tag = f"vjm={vj_mode_tag}|vjch={vj_ch_fp}"
                return build_eval_cache_key(
                    plugin_key=plugin_key,
                    audio_digest=item_digests[idx_item],
                    voip_profile=self.voip_profile,
                    language=self.language,
                    whisper_model=self.whisper_model,
                    ref_text=eff_ref_txt,
                    hotwords=it.get("hotwords"),
                    source_digest=digest_by_resolved.get(sp) if sp else None,
                    target_digest=digest_by_resolved.get(tp) if tp else None,
                    is_source=r_obj.is_source,
                    precision_mode=self.precision_mode,
                    device=str(self.device),
                    audio48k_digest=item_digests_48k[idx_item] if plugin_key in {"nisqa", "nisqa_tts"} else None,
                    ui_language=ui_lang if plugin_key in {"asr", "whisper", "qwen3_asr"} else None,
                    model_fingerprint=mf_ver or None,
                    extra_tag=ex_tag,
                )

            results_lock = threading.Lock()
            stage_timings: Dict[str, float] = {}
            stage_cache_hits: Dict[str, int] = {}
            stage_rss_mb: Dict[str, Dict[str, float]] = {}
            stage_errors: Dict[str, str] = {}
            item_requested_engines: Dict[int, List[str]] = {i: [] for i in range(len(eval_items))}
            item_succeeded_engines: Dict[int, List[str]] = {i: [] for i in range(len(eval_items))}
            item_failed_engines: Dict[int, Dict[str, str]] = {i: {} for i in range(len(eval_items))}
            for _p_req in active_plugins:
                _pk_req = _p_req.spec.key
                _elig_req = (
                    {i for i, it in enumerate(eval_items) if it.get("content_type") == "singing"}
                    if (_pk_req in SINGING_ONLY_ENGINES and has_singing)
                    else set(range(len(eval_items)))
                )
                for _i_req in _elig_req:
                    item_requested_engines[_i_req].append(_pk_req)
            completed_count = 0
            emit_lock = threading.Lock()
            total_active = len(active_plugins)
            source_item_paths = list(
                dict.fromkeys(
                    str(Path(rs.path).resolve())
                    for rs in results
                    if rs.is_source and rs.path
                )
            )
            source_item_path_set = set(source_item_paths)
            single_src_path: Optional[str] = source_item_paths[0] if len(source_item_paths) == 1 else None

            def _extra_src_cache_key(plugin_key: str, src_res_path: str, hotwords: Optional[str]) -> Optional[str]:
                src_dig = digest_by_resolved.get(src_res_path)
                if not src_dig:
                    return None
                mf_ver = str((manifest_map.get(plugin_key) or {}).get("local_version") or "")
                return build_eval_cache_key(
                    plugin_key=plugin_key,
                    audio_digest=src_dig,
                    voip_profile=self.voip_profile,
                    language=self.language,
                    whisper_model=self.whisper_model,
                    ref_text=None,
                    hotwords=hotwords,
                    source_digest=None,
                    target_digest=None,
                    is_source=True,
                    precision_mode=self.precision_mode,
                    device=str(self.device),
                    ui_language=ui_lang,
                    model_fingerprint=mf_ver or None,
                )

            def _resolve_auto_src_ref(
                it_obj: Dict[str, Optional[str]],
                is_src_flag: bool,
                src_map: Dict[str, str],
                extra_map: Optional[Dict[tuple, str]] = None,
            ) -> Optional[str]:
                if is_src_flag or (it_obj.get("ref_text") or "").strip():
                    return None
                sp_raw = it_obj.get("source_path")
                if sp_raw:
                    sp_res = str(Path(str(sp_raw)).resolve())
                    if extra_map is not None:
                        hw_norm = (it_obj.get("hotwords") or "").strip()
                        txt_ex = (extra_map.get((sp_res, hw_norm)) or "").strip()
                        if txt_ex:
                            return txt_ex
                    txt = (src_map.get(sp_res) or "").strip()
                    return txt or None
                if single_src_path:
                    txt = (src_map.get(single_src_path) or "").strip()
                    return txt or None
                return None

            def _run_one_plugin(plugin, use_shadow: bool = False) -> None:
                nonlocal completed_count
                _check_cancel()
                pkey = plugin.spec.key
                with emit_lock:
                    pct = int((completed_count + 1) / total_steps * 95)
                    _emit(pct, f"运行引擎 {plugin.spec.name}（{plugin.spec.desc}）...")
                    _emit_event(
                        {
                            "type": "engine_start",
                            "key": pkey,
                            "name": plugin.spec.name,
                            "desc": plugin.spec.desc,
                            "cuda": bool(plugin.spec.supports_cuda),
                            "pct": pct,
                        }
                    )

                is_asr_stage = pkey in {"asr", "whisper", "qwen3_asr"}
                stage_src_txt_by_path: Dict[str, str] = {}
                stage_extra_src_txt: Dict[tuple, str] = {}
                if is_asr_stage:
                    with results_lock:
                        for rs in results:
                            if rs.is_source and rs.path:
                                txt_s = str(rs.raw_metrics.get(f"{pkey}_text") or "").strip()
                                if txt_s:
                                    stage_src_txt_by_path[str(Path(rs.path).resolve())] = txt_s
                    if eval_cache is not None:
                        for it_i, r_i in zip(eval_items, results):
                            if r_i.is_source or (it_i.get("ref_text") or "").strip() or not it_i.get("source_path"):
                                continue
                            sp_res = str(Path(str(it_i["source_path"])).resolve())
                            if sp_res in source_item_path_set:
                                continue
                            hw_norm = (it_i.get("hotwords") or "").strip()
                            if (sp_res, hw_norm) in stage_extra_src_txt:
                                continue
                            ex_ck = _extra_src_cache_key(pkey, sp_res, it_i.get("hotwords"))
                            if not ex_ck:
                                continue
                            ex_hit = eval_cache.lookup(ex_ck)
                            if ex_hit is not None:
                                hit_txt = str(
                                    (ex_hit.get("raw_metrics") or {}).get(f"{pkey}_text")
                                    or ex_hit.get("asr_text")
                                    or ""
                                ).strip()
                                if hit_txt:
                                    stage_extra_src_txt[(sp_res, hw_norm)] = hit_txt
                                    stage_src_txt_by_path.setdefault(sp_res, hit_txt)

                miss_indices: List[int] = []
                hits = 0
                cache_keys: Dict[int, str] = {}
                eligible_set = (
                    {i for i, it in enumerate(eval_items) if it.get("content_type") == "singing"}
                    if (pkey in SINGING_ONLY_ENGINES and has_singing)
                    else set(range(len(eval_items)))
                )
                src_first_order = (
                    [i for i in range(len(eval_items)) if i in eligible_set and results[i].is_source]
                    + [i for i in range(len(eval_items)) if i in eligible_set and not results[i].is_source]
                )
                for i_item in src_first_order:
                    if eval_cache is not None:
                        it_cur = eval_items[i_item]
                        is_src_cur = results[i_item].is_source
                        needs_auto_ref_here = bool(
                            is_asr_stage
                            and not is_src_cur
                            and not (it_cur.get("ref_text") or "").strip()
                            and (it_cur.get("source_path") or single_src_path is not None)
                        )
                        auto_ref_here = (
                            _resolve_auto_src_ref(it_cur, is_src_cur, stage_src_txt_by_path, stage_extra_src_txt)
                            if is_asr_stage
                            else None
                        )
                        ck = _item_cache_key(pkey, i_item, auto_ref_override=auto_ref_here)
                        cache_keys[i_item] = ck
                        # Never match a stale empty-ref cache entry when a paired source transcript is expected
                        if not (needs_auto_ref_here and not auto_ref_here):
                            cached_payload = eval_cache.lookup(ck)
                            if cached_payload is not None:
                                with results_lock:
                                    target_r = results[i_item]
                                    target_r.raw_metrics.update(cached_payload.get("raw_metrics", {}))
                                    for tk, tv in (cached_payload.get("timelines") or {}).items():
                                        target_r.timelines[tk] = list(tv)
                                    if cached_payload.get("asr_text") and not target_r.asr_text:
                                        target_r.asr_text = str(cached_payload["asr_text"])
                                    if cached_payload.get("asr_diff") and not target_r.asr_diff:
                                        target_r.asr_diff = list(cached_payload["asr_diff"])
                                    if is_asr_stage and target_r.is_source and target_r.path:
                                        hit_src = str(
                                            (cached_payload.get("raw_metrics") or {}).get(f"{pkey}_text")
                                            or cached_payload.get("asr_text")
                                            or ""
                                        ).strip()
                                        if hit_src:
                                            stage_src_txt_by_path[str(Path(target_r.path).resolve())] = hit_src
                                hits += 1
                                continue
                    miss_indices.append(i_item)

                stage_cache_hits[pkey] = hits
                if not miss_indices:
                    if pkey == "voicejudge":
                        with results_lock:
                            recompute_voicejudge_cross_sample_metrics(results)
                    stage_timings[pkey] = 0.0
                    with emit_lock:
                        completed_count += 1
                        pct_done = int(completed_count / total_steps * 95)
                        _emit(pct_done, f"命中缓存 [{completed_count}/{total_active}] {plugin.spec.name} ({hits}/{len(eval_items)} 条秒过 0.0s)")
                        _emit_event(
                            {
                                "type": "engine_done",
                                "key": pkey,
                                "name": plugin.spec.name,
                                "status": "cached",
                                "elapsed_sec": 0.0,
                                "cache_hits": hits,
                                "sample_count": len(eval_items),
                                "completed": completed_count,
                                "total": total_active,
                                "pct": pct_done,
                            }
                        )
                    return

                # Keep original item order for non-ASR stages, or source-first for ASR stages
                if not is_asr_stage:
                    miss_indices.sort()
                sub_items = [dict(eval_items[i]) for i in miss_indices]
                if is_asr_stage:
                    for i_orig, si in zip(miss_indices, sub_items):
                        auto_ref_si = _resolve_auto_src_ref(
                            si, results[i_orig].is_source, stage_src_txt_by_path, stage_extra_src_txt
                        )
                        if auto_ref_si:
                            si["_auto_src_ref"] = auto_ref_si
                sub_audios = [audios[i] for i in miss_indices]
                sub_shadows: List[SampleEvalResult] = []
                for i in miss_indices:
                    orig_r = results[i]
                    sh = SampleEvalResult(
                        name=orig_r.name,
                        path=orig_r.path,
                        group=orig_r.group,
                        is_source=orig_r.is_source,
                        content_type=orig_r.content_type,
                        dsp=dict(orig_r.dsp),
                    )
                    sub_shadows.append(sh)

                stage_device = (
                    "cpu"
                    if (severe_vram_starved and str(self.device).startswith("cuda"))
                    else self.device
                )
                ctx = EvalStageContext(
                    cfg=self.cfg,
                    device=stage_device,
                    seed=self.seed,
                    language=self.language,
                    eval_items=sub_items,
                    audios=sub_audios,
                    results=sub_shadows,
                    audio_by_resolved=audio_by_resolved,
                    check_cancel=_check_cancel,
                    emit=lambda m: _emit(int(completed_count / total_steps * 95), m),
                )
                t0 = time.perf_counter()
                rss_before = _current_process_rss_mb()
                is_cached = bool(self._status_map.get(pkey, False))
                # Avoid flipping global HF_HUB_OFFLINE when parallel threads may simultaneously download uncached weights
                use_offline_guard = bool(is_cached and not (use_parallel and any_uncached))
                stage_dirty = False
                try:
                    try:
                        with local_hf_offline_guard(use_offline_guard):
                            plugin.run_stage(ctx)
                    except InterruptedError:
                        raise
                    except Exception as first_exc:
                        low_msg = str(first_exc).lower()
                        if is_cached and any(
                            tok in low_msg for tok in ("local_files_only", "offline", "cannot find the requested files", "not cached")
                        ):
                            configure_hf_mirror(self.mirror_mode)
                            with local_hf_offline_guard(False):
                                plugin.run_stage(ctx)
                        elif str(ctx.device) == "mps":
                            # Safe macOS MPS fallback to CPU if any individual op/graph rejects Metal
                            ctx.device = "cpu"
                            with local_hf_offline_guard(use_offline_guard):
                                plugin.run_stage(ctx)
                        else:
                            raise

                    # Merge shadow delta into live results + persist per-sample cache payloads incrementally
                    live_src_txt_by_path: Dict[str, str] = dict(stage_src_txt_by_path)
                    live_extra_src_txt: Dict[tuple, str] = dict(stage_extra_src_txt)
                    if is_asr_stage:
                        for sh in sub_shadows:
                            if sh.is_source and sh.path:
                                t_sh = str(sh.raw_metrics.get(f"{pkey}_text") or sh.asr_text or "").strip()
                                if t_sh:
                                    live_src_txt_by_path[str(Path(sh.path).resolve())] = t_sh
                        for si in sub_items:
                            ref_used = str(si.get("_resolved_auto_src_ref") or "").strip()
                            sp_raw = si.get("source_path")
                            if ref_used and sp_raw:
                                sp_res = str(Path(str(sp_raw)).resolve())
                                hw_norm = (si.get("hotwords") or "").strip()
                                live_extra_src_txt.setdefault((sp_res, hw_norm), ref_used)
                                live_src_txt_by_path.setdefault(sp_res, ref_used)
                        with results_lock:
                            for rs in results:
                                if rs.is_source and rs.path:
                                    t_rs = str(rs.raw_metrics.get(f"{pkey}_text") or "").strip()
                                    if t_rs:
                                        live_src_txt_by_path.setdefault(str(Path(rs.path).resolve()), t_rs)
                    with results_lock:
                        stored_extra_src_keys: set = set()
                        for i_orig, si, sh in zip(miss_indices, sub_items, sub_shadows):
                            target_r = results[i_orig]
                            target_r.raw_metrics.update(sh.raw_metrics)
                            for tk, tv in sh.timelines.items():
                                target_r.timelines[tk] = list(tv)
                            if sh.asr_text and not target_r.asr_text:
                                target_r.asr_text = sh.asr_text
                            if sh.asr_diff and not target_r.asr_diff:
                                target_r.asr_diff = list(sh.asr_diff)
                            if eval_cache is not None and i_orig in cache_keys:
                                it_orig = eval_items[i_orig]
                                needs_auto_ref = bool(
                                    is_asr_stage
                                    and not target_r.is_source
                                    and not (it_orig.get("ref_text") or "").strip()
                                    and (it_orig.get("source_path") or single_src_path is not None)
                                )
                                item_live_src_txt = (
                                    str(si.get("_resolved_auto_src_ref") or "").strip()
                                    or (
                                        _resolve_auto_src_ref(
                                            it_orig, target_r.is_source, live_src_txt_by_path, live_extra_src_txt
                                        )
                                        or ""
                                    )
                                ) if is_asr_stage else ""
                                # Never persist broken empty-ref ASR metrics when a paired source transcript was expected
                                if needs_auto_ref and not item_live_src_txt:
                                    continue
                                eff_auto_ref = item_live_src_txt if (needs_auto_ref and item_live_src_txt) else None
                                store_key = (
                                    _item_cache_key(pkey, i_orig, auto_ref_override=eff_auto_ref)
                                    if eff_auto_ref
                                    else cache_keys[i_orig]
                                )
                                raw_for_cache = (
                                    strip_voicejudge_batch_metrics(sh.raw_metrics)
                                    if pkey == "voicejudge"
                                    else sh.raw_metrics
                                )
                                eval_cache.store(
                                    store_key,
                                    {
                                        "raw_metrics": raw_for_cache,
                                        "timelines": sh.timelines,
                                        "asr_text": sh.asr_text,
                                        "asr_diff": sh.asr_diff,
                                    },
                                    flush=False,
                                )
                                stage_dirty = True
                                if is_asr_stage and it_orig.get("source_path") and eff_auto_ref:
                                    sp_res = str(Path(str(it_orig["source_path"])).resolve())
                                    if sp_res not in source_item_path_set:
                                        ex_ck = _extra_src_cache_key(pkey, sp_res, it_orig.get("hotwords"))
                                        if ex_ck and ex_ck not in stored_extra_src_keys:
                                            stored_extra_src_keys.add(ex_ck)
                                            eval_cache.store(
                                                ex_ck,
                                                {
                                                    "raw_metrics": {f"{pkey}_text": eff_auto_ref},
                                                    "timelines": {},
                                                    "asr_text": eff_auto_ref,
                                                    "asr_diff": [],
                                                },
                                                flush=False,
                                            )

                    if pkey == "voicejudge":
                        with results_lock:
                            recompute_voicejudge_cross_sample_metrics(results)

                    if stage_dirty and eval_cache is not None:
                        try:
                            eval_cache.flush()
                        except Exception:
                            pass

                    stage_timings[pkey] = round(time.perf_counter() - t0, 2)
                    rss_after = _current_process_rss_mb()
                    if rss_after is not None:
                        rss_b = float(rss_before if rss_before is not None else rss_after)
                        stage_rss_mb[pkey] = {
                            "before_mb": rss_b,
                            "after_mb": float(rss_after),
                            "delta_mb": round(float(rss_after) - rss_b, 1),
                        }
                        _LOG.info(
                            "stage=%s elapsed=%.2fs rss_before=%.1fMB rss_after=%.1fMB delta=%+.1fMB",
                            pkey,
                            stage_timings[pkey],
                            rss_b,
                            rss_after,
                            stage_rss_mb[pkey]["delta_mb"],
                        )
                    with emit_lock:
                        for i_ok in eligible_set:
                            if pkey not in item_succeeded_engines[i_ok]:
                                item_succeeded_engines[i_ok].append(pkey)
                        completed_count += 1
                        pct_done = int(completed_count / total_steps * 95)
                        hit_txt = f", 缓存命中 {hits}" if hits else ""
                        _emit(pct_done, f"完成引擎 [{completed_count}/{total_active}] {plugin.spec.name} ({stage_timings[pkey]:.1f}s{hit_txt})")
                        _emit_event(
                            {
                                "type": "engine_done",
                                "key": pkey,
                                "name": plugin.spec.name,
                                "status": "done",
                                "elapsed_sec": stage_timings[pkey],
                                "rss_mb": rss_after,
                                "rss_delta_mb": (stage_rss_mb.get(pkey) or {}).get("delta_mb"),
                                "cache_hits": hits,
                                "sample_count": len(eval_items),
                                "completed": completed_count,
                                "total": total_active,
                                "pct": pct_done,
                            }
                        )
                except InterruptedError:
                    raise
                except Exception as exc:
                    stage_timings[pkey] = round(time.perf_counter() - t0, 2)
                    with emit_lock:
                        stage_errors[pkey] = str(exc)
                        for i_err in eligible_set:
                            item_failed_engines[i_err][pkey] = str(exc)
                        completed_count += 1
                        pct_done = int(completed_count / total_steps * 95)
                        _emit(pct_done, f"[警告] {plugin.spec.name} 跳过: {exc}")
                        _emit_event(
                            {
                                "type": "engine_done",
                                "key": pkey,
                                "name": plugin.spec.name,
                                "status": "error",
                                "elapsed_sec": stage_timings[pkey],
                                "cache_hits": hits,
                                "sample_count": len(eval_items),
                                "completed": completed_count,
                                "total": total_active,
                                "pct": pct_done,
                                "error": str(exc),
                            }
                        )
                finally:
                    if not use_shadow and (
                        str(self.device) == "mps"
                        or low_vram_guard
                        or (self.vram_safe and self.model_cache_mode == "off")
                    ):
                        _release_device_memory()

            if use_parallel:
                if str(self.device) == "mps":
                    # On Apple Silicon Macs, run MPS GPU plugins while CPU + CoreML ANE NPU ONNX plugins run in parallel
                    cpu_plugins = [p for p in active_plugins if not p.spec.supports_mps]
                    gpu_plugins = [p for p in active_plugins if p.spec.supports_mps]
                else:
                    # Heavy DirectML ONNX engines share the same physical WDDM GPU as CUDA;
                    # schedule ALL of them sequentially in the GPU lane so two DirectML sessions
                    # never thrash WDDM VRAM or hit the DirectML C++ heap concurrently.
                    dml_heavy = {"scoreq", "redimnet2", "aasist3"} if self.accel_info.get("onnx_accelerator") == "directml" else set()
                    cpu_plugins = [p for p in active_plugins if not p.spec.supports_cuda and p.spec.key not in dml_heavy]
                    gpu_plugins = [p for p in active_plugins if p.spec.supports_cuda or p.spec.key in dml_heavy]
            else:
                cpu_plugins = []
                gpu_plugins = list(active_plugins)

            cpu_futs = []
            bg_pool: Optional[ThreadPoolExecutor] = None
            if cpu_plugins:
                # Serialize DirectML ONNX sessions gently if DirectML is active; allow 2 workers for ANE/OpenVINO/CPU
                bg_workers = 1 if self.accel_info.get("onnx_accelerator") == "directml" else min(2, len(cpu_plugins))
                bg_pool = ThreadPoolExecutor(max_workers=max(1, bg_workers))
                cpu_futs = [bg_pool.submit(_run_one_plugin, p, True) for p in cpu_plugins]

            try:
                for gp in gpu_plugins:
                    _run_one_plugin(gp, False)
                for fut in cpu_futs:
                    fut.result()
            except InterruptedError:
                for fut in cpu_futs:
                    fut.cancel()
                raise
            finally:
                if bg_pool is not None:
                    bg_pool.shutdown(wait=True)

            _emit(98, f"汇总 {total_active} 引擎指标并计算加权综合评分...")
            _emit_event({"type": "stage_scoring", "pct": 98})
            src_by_path: Dict[str, SampleEvalResult] = {}
            src_by_ct: Dict[str, List[SampleEvalResult]] = {}
            for x in results:
                if x.is_source and x.path:
                    res_xp = str(Path(x.path).resolve())
                    x_ct = get_result_content_type(x, self.cfg)
                    src_by_path[f"{res_xp}::{x_ct}"] = x
                    src_by_path.setdefault(res_xp, x)
                    src_by_ct.setdefault(x_ct, []).append(x)
            if precomputed_source_refs:
                for k_sp, sr_val in precomputed_source_refs.items():
                    src_by_path.setdefault(str(k_sp), sr_val)
            # In batch mode (include_source_baseline=False), compute lightweight DSP baselines for paired source files
            # so per-clip defect attribution & penalty symmetry work identically to Mode 1!
            paired_src_pairs = {
                (str(Path(str(it["source_path"])).resolve()), str(it.get("content_type") or "speech"))
                for it in eval_items
                if it.get("source_path") and not it.get("is_source")
            }
            for sp_res, sp_ct in paired_src_pairs:
                if f"{sp_res}::{sp_ct}" in src_by_path or (
                    sp_res in src_by_path and get_result_content_type(src_by_path[sp_res], self.cfg) == sp_ct
                ):
                    continue
                src_a = audio_by_resolved.get(sp_res)
                if src_a is None:
                    continue
                sr_obj = SampleEvalResult(name=src_a.name, path=src_a.path, group="原声基准", is_source=True, content_type=sp_ct)
                sr_obj.dsp = compute_dsp_stats(src_a, edge_window_sec=edge_w)
                sr_obj.dsp.update(compute_spectral_profile(src_a.waveform_16k, src_a.waveform_orig, src_a.orig_sr))
                c_dsp, c_tl = compute_vocal_clarity_profile(src_a.waveform_16k)
                sr_obj.dsp.update(c_dsp)
                if c_tl:
                    sr_obj.timelines["clarity"] = c_tl
                m_dsp, m_ev = compute_metallic_vocoder_profile(src_a.waveform_16k)
                sr_obj.dsp.update(m_dsp)
                if m_ev:
                    sr_obj.timelines["metallic"] = m_ev
                pf_dsp, p_ev = compute_pitch_and_formant_profile(src_a.waveform_16k)
                sr_obj.dsp.update(pf_dsp)
                if p_ev:
                    sr_obj.timelines["pitch_glitches"] = p_ev
                ck_dsp, ck_ev = compute_streaming_glitch_profile(src_a.waveform_16k)
                sr_obj.dsp.update(ck_dsp)
                if ck_ev:
                    sr_obj.timelines["clicks"] = ck_ev
                src_by_path[f"{sp_res}::{sp_ct}"] = sr_obj

            # Score source baselines FIRST so source.total_score is ready for relative_to_source calculation
            preset_name = str((self.cfg.get("runtime") or {}).get("engine_preset") or "")
            scored_pairs = list(enumerate(zip(eval_items, results)))
            for idx_item, (it, r) in scored_pairs:
                if not r.is_source:
                    continue
                r.dsp["eval_stage_timings_sec"] = dict(stage_timings)
                r.dsp["eval_cache_hits"] = dict(stage_cache_hits)
                if stage_rss_mb:
                    r.dsp["eval_stage_rss_mb"] = dict(stage_rss_mb)
                r.dsp["accelerator_summary"] = str(self.accel_info.get("summary_badge") or self.device)
                r.dsp["precision_mode"] = self.precision_mode
                r.dsp["eval_coverage"] = {
                    "preset": preset_name,
                    "requested_engines": list(item_requested_engines.get(idx_item) or []),
                    "succeeded_engines": list(item_succeeded_engines.get(idx_item) or []),
                    "failed_engines": dict(item_failed_engines.get(idx_item) or {}),
                }
                compute_scores(r, self.cfg, source_ref=None)
            for idx_item, (it, r) in scored_pairs:
                if r.is_source:
                    continue
                r.dsp["eval_stage_timings_sec"] = dict(stage_timings)
                r.dsp["eval_cache_hits"] = dict(stage_cache_hits)
                if stage_rss_mb:
                    r.dsp["eval_stage_rss_mb"] = dict(stage_rss_mb)
                r.dsp["accelerator_summary"] = str(self.accel_info.get("summary_badge") or self.device)
                r.dsp["precision_mode"] = self.precision_mode
                r.dsp["eval_coverage"] = {
                    "preset": preset_name,
                    "requested_engines": list(item_requested_engines.get(idx_item) or []),
                    "succeeded_engines": list(item_succeeded_engines.get(idx_item) or []),
                    "failed_engines": dict(item_failed_engines.get(idx_item) or {}),
                }
                is_ambig = bool(it.get("source_match_ambiguous"))
                if is_ambig:
                    r.dsp["source_match_ambiguous"] = True
                sp_it = str(Path(str(it["source_path"])).resolve()) if (it.get("source_path") and not is_ambig) else None
                it_ct = str(it.get("content_type") or "speech")
                eff_src_ref: Optional[SampleEvalResult] = None
                if sp_it:
                    cand_src = src_by_path.get(f"{sp_it}::{it_ct}")
                    if cand_src is None:
                        fallback_src = src_by_path.get(sp_it)
                        if fallback_src is not None and get_result_content_type(fallback_src, self.cfg) == it_ct:
                            cand_src = fallback_src
                    eff_src_ref = cand_src
                    src_rel = str(it.get("source_rel_path") or "").replace("\\", "/").strip().lower()
                    if src_rel:
                        r.dsp["paired_source_key"] = src_rel
                    r.dsp["paired_source_stem"] = Path(sp_it).stem.strip().lower()
                elif not is_ambig:
                    ct_srcs = src_by_ct.get(it_ct) or []
                    if len(ct_srcs) == 1:
                        eff_src_ref = ct_srcs[0]
                compute_scores(r, self.cfg, source_ref=eff_src_ref)
            tot_s = round(sum(stage_timings.values()), 1)
            tot_hits = sum(stage_cache_hits.values())
            hit_summary = f"，命中跨轮缓存 {tot_hits} 项" if tot_hits else ""
            if stage_errors:
                ok_eng = max(0, total_active - len(stage_errors))
                fail_list = ", ".join(sorted(stage_errors.keys()))
                _emit(
                    100,
                    f"评测完成（存在失败引擎）：{ok_eng}/{total_active} 成功，{len(stage_errors)} 失败 [{fail_list}]（分项累计 {tot_s:.1f}s{hit_summary}）",
                )
            else:
                _emit(100, f"全部 {total_active} 个开源评测引擎运行完成（分项累计 {tot_s:.1f}s{hit_summary}）！")
            _emit_event(
                {
                    "type": "run_done",
                    "pct": 100,
                    "total_sec": tot_s,
                    "cache_hits": tot_hits,
                    "error_count": len(stage_errors),
                    "failed_engines": dict(stage_errors),
                }
            )
            return results
