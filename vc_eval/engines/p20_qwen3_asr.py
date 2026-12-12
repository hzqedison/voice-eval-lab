"""Plugin 20: Qwen3-ASR-0.6B Next-Gen 30+ Language & 22 Chinese Dialect ASR (Alibaba Qwen, 2026)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from ..scoring import SampleEvalResult
from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, ScoreColumn


class Qwen3ASRPlugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="qwen3_asr",
        name="Qwen3-ASR 0.6B",
        desc="2026 阿里多语+22方言高精 ASR（中文/方言/海外30语种）",
        org="Alibaba Qwen (Transformers)",
        upstream_repo="Qwen/Qwen3-ASR-0.6B-hf",
        order=77,
        default_enabled=True,
        languages=("all",),
        language_badge="30语种+22方言",
        source_type="huggingface",
        source_label="新一代多语/方言 ASR（HuggingFace）",
        repo_id="Qwen/Qwen3-ASR-0.6B-hf",
        cache_spec={
            "hf_dir_name": "models--Qwen--Qwen3-ASR-0.6B-hf",
            "glob": "*.safetensors",
            "key_file": "model.safetensors",
        },
        score_columns=(
            ScoreColumn(
                key="qwen3_asr",
                header="Qwen3-ASR",
                group="intelligibility",
                sub_weight_key="g3_qwen3_asr",
                default_sub_weight=1.0,
                tooltip="阿里 Qwen3-ASR-0.6B（2026 新一代多语与方言 ASR）：统一覆盖 30+ 语种、22 种中文方言及中英混读，支持热词提示，精准捕捉变声吞字与口音错字。",
            ),
        ),
        presets=("all", "standard", "flagship", "singing"),
        supports_cuda=True,
        supports_mps=True,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..accelerator import get_precision_mode_from_ctx
        from ..metrics_qwen3_asr import Qwen3ASRMetric
        from ..runtime_cache import acquire_cached_model, get_cache_mode_from_ctx

        dev = ctx.effective_device(self.spec)
        pm = get_precision_mode_from_ctx(ctx)
        with acquire_cached_model(
            f"qwen3_asr|{dev}|{pm}",
            lambda: Qwen3ASRMetric(device=dev, precision_mode=pm),
            est_mb=1850,
            on_gpu=dev.startswith("cuda") or dev == "mps",
            mode=get_cache_mode_from_ctx(ctx),
            gpu_device=dev,
        ) as m:
            source_indices = [i for i, r in enumerate(ctx.results) if r.is_source]
            non_source_indices = [i for i, r in enumerate(ctx.results) if not r.is_source]
            source_paths_in_stage = list(
                dict.fromkeys(
                    str(Path(ctx.results[i].path).resolve())
                    for i in source_indices
                    if ctx.results[i].path
                )
            )
            unique_src_path: Optional[str] = source_paths_in_stage[0] if len(source_paths_in_stage) == 1 else None
            src_txt_by_path: Dict[str, str] = {}
            extra_src_txt: Dict[Tuple[str, str], str] = {}

            for idx_i in source_indices + non_source_indices:
                ctx.check_cancel()
                it = ctx.eval_items[idx_i]
                a = ctx.audios[idx_i]
                r = ctx.results[idx_i]
                manual_ref = (it.get("ref_text") or "").strip() or None
                eff_ref: Optional[str] = manual_ref
                if not manual_ref and not r.is_source:
                    sp_raw = it.get("source_path")
                    hw_norm = (it.get("hotwords") or "").strip()
                    if sp_raw:
                        sp_res = str(Path(str(sp_raw)).resolve())
                        eff_ref = (
                            src_txt_by_path.get(sp_res)
                            or extra_src_txt.get((sp_res, hw_norm))
                            or ((it.get("_auto_src_ref") or "").strip() or None)
                        )
                        if not eff_ref and (sp_res, hw_norm) not in extra_src_txt and sp_res in ctx.audio_by_resolved:
                            src_out = m.evaluate(
                                ctx.audio_by_resolved[sp_res].waveform_16k,
                                ref_text=None,
                                language=ctx.language,
                                hotwords=it.get("hotwords"),
                            )
                            extra_src_txt[(sp_res, hw_norm)] = str(src_out.get("qwen3_asr_text") or "").strip()
                            eff_ref = extra_src_txt[(sp_res, hw_norm)] or None
                    else:
                        eff_ref = (
                            ((it.get("_auto_src_ref") or "").strip() or None)
                            or (src_txt_by_path.get(unique_src_path) if unique_src_path else None)
                        )
                out = m.evaluate(
                    a.waveform_16k,
                    ref_text=eff_ref,
                    language=ctx.language,
                    hotwords=it.get("hotwords"),
                )
                q_text = str(out.get("qwen3_asr_text") or "")
                r.raw_metrics["qwen3_asr_text"] = q_text
                if not r.asr_text:
                    r.asr_text = q_text
                if not r.asr_diff and out.get("qwen3_asr_diff"):
                    r.asr_diff = list(out["qwen3_asr_diff"])
                r.raw_metrics["qwen3_asr_err"] = out.get("qwen3_asr_err")
                r.raw_metrics["qwen3_asr_metric_kind"] = out.get("qwen3_asr_metric_kind")
                if r.is_source and r.path and q_text.strip():
                    src_txt_by_path[str(Path(r.path).resolve())] = q_text.strip()
                if not manual_ref and eff_ref:
                    r.raw_metrics["qwen3_asr_ref_mode"] = "source_asr"
                    it["_resolved_auto_src_ref"] = eff_ref

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        err = result.raw_metrics.get("qwen3_asr_err")
        if err is None:
            return {"qwen3_asr": None}
        kind = str(result.raw_metrics.get("qwen3_asr_metric_kind") or "CER").upper()
        sw = cfg.get("sub_weights", {}) if isinstance(cfg, dict) else {}
        e = max(0.0, float(err))
        if kind == "CER":
            scale = float(sw.get("cer_penalty_scale", 4.0))
            if e <= 0.15:
                val = 5.0 * (1.0 - e * scale)
            else:
                s_edge = max(1.0, 5.0 * (1.0 - 0.15 * scale))
                val = 1.0 + (s_edge - 1.0) * float(np.exp(-4.5 * (e - 0.15)))
        else:
            scale = float(sw.get("wer_penalty_scale", 2.0))
            val = 1.0 + 4.0 * float(np.exp(-max(0.1, scale) * e))
        return {"qwen3_asr": round(float(np.clip(val, 1.0, 5.0)), 4)}

    def check_diagnostics(self, result: SampleEvalResult, cfg: Optional[dict] = None) -> List[str]:
        err = result.raw_metrics.get("qwen3_asr_err")
        is_singing = str(((cfg or {}).get("runtime", {}) if isinstance(cfg, dict) else {}).get("content_type", "speech")).lower() == "singing"
        thr = 0.25 if is_singing else 0.03
        if err is not None and float(err) > thr:
            kind = result.raw_metrics.get("qwen3_asr_metric_kind") or "CER"
            return [f"Qwen3-ASR 检出咬字/吞字偏差 ({kind}={float(err)*100:.1f}%): {'；'.join(result.asr_diff[:5])}"]
        return []
