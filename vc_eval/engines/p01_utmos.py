"""Plugin 01: UTMOSv2 (University of Tokyo Sarulab VoiceMOS champion)."""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from ..scoring import SampleEvalResult
from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, ScoreColumn


def _clip(v: float) -> float:
    return float(np.clip(v, 1.0, 5.0))


class UTMOSv2Plugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="utmos",
        name="UTMOSv2",
        desc="自然度 MOS（东大 VoiceMOS 冠军）",
        org="东京大学 Sarulab",
        upstream_repo="sarulab-speech/UTMOSv2",
        order=10,
        default_enabled=True,
        languages=("all",),
        language_badge="多语(英中日强)",
        source_type="huggingface",
        source_label="自然度 MOS（HuggingFace）",
        repo_id="sarulab-speech/UTMOSv2",
        cache_spec={"hf_dir_name": "models--sarulab-speech--UTMOSv2", "glob": "*.pth", "key_file": "fold0_s42_best_model.pth"},
        score_columns=(
            ScoreColumn(
                key="utmos",
                header="UTMOSv2",
                group="naturalness",
                sub_weight_key="g1_utmos",
                default_sub_weight=0.32,
                tooltip="东大 VoiceMOS 冠军自然度模型（4s 确定性滑窗均值），越低越有电音/合成味。",
            ),
        ),
        presets=("all", "standard", "fast"),
        supports_cuda=True,
        supports_mps=False,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..metrics_utmos import UTMOSv2Metric

        m = UTMOSv2Metric(device=ctx.effective_device(self.spec), seed=ctx.seed)
        try:
            for a, r in zip(ctx.audios, ctx.results):
                ctx.check_cancel()
                out = m.evaluate(a.wav16k_path, a.waveform_16k)
                tl = out.pop("_timeline", [])
                r.raw_metrics.update(out)
                r.timelines["utmos"] = list(tl)
        finally:
            del m

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        v = result.raw_metrics.get("utmosv2_mos")
        return {"utmos": round(_clip(float(v)), 4) if v is not None else None}
