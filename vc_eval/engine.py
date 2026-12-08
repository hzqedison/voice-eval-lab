"""Serial VRAM-safe, language-aware, extensible N-engine evaluation orchestrator.

Automatically discovers and executes all enabled plugins under `vc_eval/engines/`, releasing
CUDA/MPS device memory after every stage so 8GB GPUs and Apple Silicon Macs never OOM.
"""

from __future__ import annotations

import gc
import random
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Dict, List, Optional

import numpy as np
import torch

from .audio_io import AudioData, compute_dsp_stats, prepare_audio, resample_deterministic
from .diagnostics_ai import compute_spectral_profile, compute_vocal_clarity_profile
from .voice_diagnostics import (
    compute_metallic_vocoder_profile,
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
from .i18n import resolve_speech_language
from .net_env import (
    configure_hf_mirror,
    configure_local_model_cache,
    get_optimal_inference_profile,
    inspect_models_status,
    local_hf_offline_guard,
)
from .scoring import SampleEvalResult, compute_scores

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


def _release_device_memory() -> None:
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    if hasattr(torch, "mps") and hasattr(torch.mps, "empty_cache"):
        try:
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
        if self.language != "zh" and self.engines.get("asr", False):
            self.engines["asr"] = False

        self._status_map = {x["key"]: bool(x.get("ready")) for x in inspect_models_status()}
        if any(enabled and not self._status_map.get(k, False) for k, enabled in self.engines.items()):
            configure_hf_mirror(self.mirror_mode)

    def evaluate_items(
        self,
        items: List[Dict[str, Optional[str]]],
        progress_cb: Optional[Callable[[int, str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
        include_source_baseline: bool = True,
    ) -> List[SampleEvalResult]:
        set_deterministic(self.seed)

        def _emit(pct: int, msg: str) -> None:
            if progress_cb:
                progress_cb(pct, msg)
            else:
                print(f"[vc-eval {pct:3d}%] {msg}")

        def _check_cancel() -> None:
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("用户已取消评测任务")

        # Mode 1 shared source baseline auto-prepend
        eval_items = [dict(it) for it in items]
        if include_source_baseline:
            src_paths = {
                str(Path(str(it["source_path"])).resolve())
                for it in eval_items
                if it.get("source_path") and not it.get("is_source")
            }
            existing_paths = {str(Path(str(it["path"])).resolve()) for it in eval_items}
            if len(src_paths) == 1:
                sp = next(iter(src_paths))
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
                        },
                    )

        active_plugins = [p for p in get_all_plugins() if self.engines.get(p.spec.key, False)]
        total_steps = max(1, len(active_plugins) + 2)

        with tempfile.TemporaryDirectory(prefix="vc_eval_work_") as work_dir:
            _emit(3, f"并发解码与全频声学预处理 {len(eval_items)} 个音频 (PyAV/DSP · 语种: {self.language})...")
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
                return a, r

            max_w = min(len(eval_items), max(1, int(self.profile.get("decode_workers", 2))))
            if max_w > 1:
                with ThreadPoolExecutor(max_workers=max_w) as ex:
                    prepped = list(ex.map(_prep_one, eval_items))
            else:
                prepped = [_prep_one(it) for it in eval_items]

            audios: List[AudioData] = [pair[0] for pair in prepped]
            results: List[SampleEvalResult] = [pair[1] for pair in prepped]
            audio_by_resolved: Dict[str, AudioData] = {
                str(Path(str(it["path"])).resolve()): a for it, a in zip(eval_items, audios)
            }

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

            total_active = len(active_plugins)
            stage_timings: Dict[str, float] = {}
            for idx, plugin in enumerate(active_plugins, start=1):
                _check_cancel()
                pct = int(idx / total_steps * 95)
                _emit(pct, f"运行引擎 [{idx}/{total_active}] {plugin.spec.name}（{plugin.spec.desc}）...")
                ctx = EvalStageContext(
                    cfg=self.cfg,
                    device=self.device,
                    seed=self.seed,
                    language=self.language,
                    eval_items=eval_items,
                    audios=audios,
                    results=results,
                    audio_by_resolved=audio_by_resolved,
                    check_cancel=_check_cancel,
                    emit=lambda m, p=pct: _emit(p, m),
                )
                t0 = time.perf_counter()
                is_cached = bool(self._status_map.get(plugin.spec.key, False))
                try:
                    try:
                        with local_hf_offline_guard(is_cached):
                            plugin.run_stage(ctx)
                    except Exception as first_exc:
                        low_msg = str(first_exc).lower()
                        if is_cached and any(
                            tok in low_msg for tok in ("local_files_only", "offline", "cannot find the requested files", "not cached")
                        ):
                            configure_hf_mirror(self.mirror_mode)
                            with local_hf_offline_guard(False):
                                plugin.run_stage(ctx)
                        else:
                            raise
                    stage_timings[plugin.spec.key] = round(time.perf_counter() - t0, 2)
                    _emit(pct, f"完成引擎 [{idx}/{total_active}] {plugin.spec.name} ({stage_timings[plugin.spec.key]:.1f}s)")
                except Exception as exc:
                    stage_timings[plugin.spec.key] = round(time.perf_counter() - t0, 2)
                    _emit(pct, f"[警告] {plugin.spec.name} 跳过: {exc}")
                finally:
                    if self.vram_safe:
                        _release_device_memory()

            _emit(98, f"汇总 {total_active} 引擎指标并计算加权综合评分...")
            for r in results:
                r.dsp["eval_stage_timings_sec"] = dict(stage_timings)
                compute_scores(r, self.cfg)
            tot_s = round(sum(stage_timings.values()), 1)
            _emit(100, f"全部 {total_active} 个开源评测引擎运行完成（总推理 {tot_s:.1f}s）！")
            return results
