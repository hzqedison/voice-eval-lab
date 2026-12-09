"""Plugin 16: Microsoft DistillMOS (XLS-R distilled multilingual perceptual MOS)."""

from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np

from ..scoring import SampleEvalResult
from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, ScoreColumn


class DistillMOSPlugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="distillmos",
        name="微软 DistillMOS",
        desc="跨语种 XLS-R 蒸馏感知 MOS（非英语听感高相关）",
        org="Microsoft Research",
        upstream_repo="microsoft/Distill-MOS",
        order=22,
        default_enabled=True,
        languages=("all",),
        language_badge="全球高相关",
        source_type="builtin",
        source_label="DistillMOS v7 (Python 包内置权重)",
        repo_id="microsoft/Distill-MOS",
        cache_spec={"package": "distillmos"},
        score_columns=(
            ScoreColumn(
                key="distillmos",
                header="DistillMOS",
                group="naturalness",
                sub_weight_key="g1_distillmos",
                default_sub_weight=0.14,
                tooltip="微软基于 XLS-R 蒸馏的多语种感知质量模型 (Distill-MOS v7)，在非英语及跨语种变声上与人耳主观 MOS 高度一致。",
            ),
        ),
        presets=("all", "standard", "fast", "flagship"),
        supports_cuda=True,
        supports_mps=True,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..accelerator import get_precision_mode_from_ctx
        from ..metrics_distillmos import DistillMOSMetric
        from ..runtime_cache import get_cache_mode_from_ctx, get_or_load_model

        dev = ctx.effective_device(self.spec)
        pm = get_precision_mode_from_ctx(ctx)
        m, retained = get_or_load_model(
            f"distillmos|{dev}|{pm}",
            lambda: DistillMOSMetric(device=dev, precision_mode=pm),
            est_mb=320,
            on_gpu=dev.startswith("cuda") or dev == "mps",
            mode=get_cache_mode_from_ctx(ctx),
            gpu_device=dev,
        )
        try:
            for a, r in zip(ctx.audios, ctx.results):
                ctx.check_cancel()
                out = m.evaluate(a.waveform_16k)
                tl = out.pop("_timeline", [])
                r.raw_metrics.update(out)
                if tl:
                    r.timelines["distillmos"] = list(tl)
        finally:
            if not retained:
                del m

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        m = result.raw_metrics
        mos = m.get("distillmos_mos")
        if mos is None:
            return {"distillmos": None}
        p20 = m.get("distillmos_p20", mos)
        score = float(np.clip(0.78 * float(mos) + 0.22 * float(p20), 1.0, 5.0))
        dmin = m.get("distillmos_min")
        if dmin is not None and float(dmin) < 2.20:
            score = float(np.clip(score - min(0.55, (2.20 - float(dmin)) * 0.50), 1.0, 5.0))
        return {"distillmos": round(score, 4)}

    def check_diagnostics(self, result: SampleEvalResult) -> List[str]:
        m = result.raw_metrics
        out: List[str] = []
        mos = m.get("distillmos_mos")
        dmin = m.get("distillmos_min")
        if mos is not None and float(mos) < 2.85:
            out.append(f"DistillMOS 跨语种自然度偏低 ({float(mos):.2f}/5.0)，人耳听感易察觉合成或失真痕迹")
        elif dmin is not None and float(dmin) < 2.10:
            out.append(f"DistillMOS 检测到局部音质骤降窗 (最低 {float(dmin):.2f})")
        return out
