"""Serial VRAM-safe, language-aware, extensible N-engine evaluation orchestrator.

Automatically discovers and executes all enabled plugins under `vc_eval/engines/`, releasing
CUDA/MPS device memory after every stage so 8GB GPUs and Apple Silicon Macs never OOM.
"""

from __future__ import annotations

import gc
import random
import tempfile
import threading
from pathlib import Path
from typing import Callable, Dict, List, Optional

import numpy as np
import torch

from .audio_io import AudioData, compute_dsp_stats, prepare_audio
from .diagnostics_ai import compute_spectral_profile, compute_vocal_clarity_profile
from .engines import (
    EvalStageContext,
    get_all_plugins,
    get_default_engines_for_language,
    get_engine_catalog,
)
from .net_env import configure_hf_mirror, configure_local_model_cache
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
        self.language = (language or str(rt.get("language", "zh"))).lower()
        configure_hf_mirror(self.mirror_mode)

        lang_defaults = get_default_engines_for_language(self.language, preset="all")
        cfg_eng = rt.get("engines", {})
        self.engines: Dict[str, bool] = {}
        for plugin in get_all_plugins():
            key = plugin.spec.key
            if selected_engines is not None and key in selected_engines:
                self.engines[key] = bool(selected_engines[key])
            elif key in cfg_eng and self.language == str(rt.get("language", "zh")).lower():
                self.engines[key] = bool(cfg_eng[key])
            else:
                self.engines[key] = bool(lang_defaults.get(key, plugin.spec.default_enabled))

        # Safety guard: never run Chinese-only ASR on non-Chinese audio even if accidentally left checked
        if self.language != "zh" and self.engines.get("asr", False):
            self.engines["asr"] = False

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
            _emit(3, f"解码并统一重采样 {len(eval_items)} 个音频文件 (PyAV/FFmpeg) · 语种: {self.language}...")
            _check_cancel()

            audios: List[AudioData] = []
            results: List[SampleEvalResult] = []
            audio_by_resolved: Dict[str, AudioData] = {}

            for it in eval_items:
                _check_cancel()
                a = prepare_audio(str(it["path"]), work_dir, alias=it.get("name"))
                audios.append(a)
                audio_by_resolved[str(Path(str(it["path"])).resolve())] = a
                r = SampleEvalResult(
                    name=a.name,
                    path=a.path,
                    group=str(it.get("group") or a.name),
                    is_source=bool(it.get("is_source", False)),
                )
                r.dsp = compute_dsp_stats(
                    a, edge_window_sec=float(self.cfg.get("boundary_check", {}).get("edge_window_sec", 1.5))
                )
                r.dsp.update(compute_spectral_profile(a.waveform_16k, a.waveform_orig, a.orig_sr))
                clarity_dsp, clarity_tl = compute_vocal_clarity_profile(a.waveform_16k)
                r.dsp.update(clarity_dsp)
                if clarity_tl:
                    r.timelines["clarity"] = clarity_tl
                results.append(r)

            for it in eval_items:
                for ref_key in ("source_path", "target_path"):
                    rp = it.get(ref_key)
                    if rp:
                        res_p = str(Path(str(rp)).resolve())
                        if res_p not in audio_by_resolved:
                            audio_by_resolved[res_p] = prepare_audio(res_p, work_dir)

            total_active = len(active_plugins)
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
                try:
                    plugin.run_stage(ctx)
                except Exception as exc:
                    _emit(pct, f"[警告] {plugin.spec.name} 跳过: {exc}")
                finally:
                    if self.vram_safe:
                        _release_device_memory()

            _emit(98, f"汇总 {total_active} 引擎指标并计算加权综合评分...")
            for r in results:
                compute_scores(r, self.cfg)
            _emit(100, f"全部 {total_active} 个开源评测引擎运行完成！")
            return results
