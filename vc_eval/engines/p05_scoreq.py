"""Plugin 05 (NEW Engine #9): SCOREQ (NeurIPS contrastive regression MOS via local ONNX)."""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from ..scoring import SampleEvalResult
from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, ScoreColumn


class SCOREQPlugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="scoreq",
        name="SCOREQ (ONNX)",
        desc="NeurIPS 对比学习泛化 MOS（跨语种/跨域极稳）",
        org="Sony / Univ. of Surrey (NeurIPS)",
        upstream_repo="santi-pdp/scoreq (HF: vkuzgn/SCOREQ)",
        order=45,
        default_enabled=True,
        languages=("all",),
        language_badge="全球通用",
        source_type="huggingface",
        source_label="对比学习 MOS（HuggingFace ONNX）",
        repo_id="vkuzgn/SCOREQ",
        cache_spec={"hf_dir_name": "models--vkuzgn--SCOREQ", "glob": "*.onnx", "key_file": "scoreq_synthetic_nr.onnx"},
        score_columns=(
            ScoreColumn(
                key="scoreq",
                header="SCOREQ",
                group="naturalness",
                sub_weight_key="g1_scoreq",
                default_sub_weight=0.24,
                tooltip="NeurIPS 对比学习音质评估模型（纯 ONNX 本地推理），面对未见过的变声伪影与海外语种泛化能力强。",
            ),
        ),
        presets=("all",),
        supports_cuda=False,
        supports_mps=False,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..accelerator import detect_accelerators, get_precision_mode_from_ctx
        from ..metrics_scoreq import SCOREQMetric
        from ..runtime_cache import acquire_cached_model, get_cache_mode_from_ctx

        pm = get_precision_mode_from_ctx(ctx)
        is_dml = detect_accelerators().get("onnx_accelerator") == "directml"
        with acquire_cached_model(
            f"scoreq|onnx|{pm}",
            lambda: SCOREQMetric(precision_mode=pm),
            est_mb=650 if is_dml else 240,
            on_gpu=bool(is_dml),
            mode=get_cache_mode_from_ctx(ctx),
            gpu_device="cuda:0" if is_dml else "",
        ) as m:
            for a, r in zip(ctx.audios, ctx.results):
                ctx.check_cancel()
                out = m.evaluate(a.waveform_16k)
                tl = out.pop("_timeline", [])
                r.raw_metrics.update(out)
                r.timelines["scoreq"] = list(tl)

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        m = result.raw_metrics
        v_mean = m.get("scoreq_mos")
        if v_mean is None:
            return {"scoreq": None}
        v_p20 = m.get("scoreq_p20")
        eff = (0.78 * float(v_mean) + 0.22 * float(v_p20)) if v_p20 is not None else float(v_mean)
        # Symmetric catastrophic-window tail collapse guard (aligned with UTMOSv2 & DistillMOS)
        v_min = m.get("scoreq_min")
        if v_min is not None and float(v_min) < 1.85:
            eff -= min(0.50, (1.85 - float(v_min)) * 0.50)
        return {"scoreq": round(float(np.clip(eff, 1.0, 5.0)), 4)}
