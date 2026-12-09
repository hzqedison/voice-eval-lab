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
        presets=("all", "standard"),
        supports_cuda=True,
        supports_mps=True,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..accelerator import get_precision_mode_from_ctx
        from ..metrics_utmos import UTMOSv2Metric
        from ..runtime_cache import get_cache_mode_from_ctx, get_or_load_model, pin_cached_model

        dev = ctx.effective_device(self.spec)
        pm = get_precision_mode_from_ctx(ctx)
        ck = f"utmos|{dev}|{ctx.seed}|{pm}"
        m, retained = get_or_load_model(
            ck,
            lambda: UTMOSv2Metric(device=dev, seed=ctx.seed, precision_mode=pm),
            est_mb=1350,
            on_gpu=dev.startswith("cuda") or dev == "mps",
            mode=get_cache_mode_from_ctx(ctx),
            gpu_device=dev,
        )
        try:
            with pin_cached_model(ck):
                ctx.check_cancel()
                batch_outs = m.evaluate_batch([a.waveform_16k for a in ctx.audios])
                for r, out in zip(ctx.results, batch_outs):
                    tl = out.pop("_timeline", [])
                    r.raw_metrics.update(out)
                    r.timelines["utmos"] = list(tl)
        finally:
            if not retained:
                del m

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        m = result.raw_metrics
        v_mean = m.get("utmosv2_mos")
        if v_mean is None:
            return {"utmos": None}
        v_p20 = m.get("utmosv2_p20")
        # Psychoacoustic tail blend: brief metallic glitches hurt human perception more than naive mean
        eff = (0.78 * float(v_mean) + 0.22 * float(v_p20)) if v_p20 is not None else float(v_mean)
        v_min = m.get("utmosv2_min")
        if v_min is not None and float(v_min) < 1.60:
            eff -= min(0.55, (1.60 - float(v_min)) * 0.55)
        return {"utmos": round(_clip(eff), 4)}
