"""Plugin 04: Meta Audiobox-Aesthetics (production quality PQ & enjoyment CE)."""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from ..scoring import SampleEvalResult
from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, ScoreColumn


def _scale_to_5(val: float, lo: float, hi: float) -> float:
    return float(np.clip(1.0 + (val - lo) / (hi - lo) * 4.0, 1.0, 5.0))


class AudioboxPlugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="audiobox",
        name="Meta Audiobox",
        desc="制作质感 PQ & 听感愉悦 CE",
        org="Meta (Facebook Research)",
        upstream_repo="facebook/audiobox-aesthetics",
        order=40,
        default_enabled=True,
        languages=("all",),
        language_badge="全球通用",
        source_type="huggingface",
        source_label="音频美学 PQ/CE（HuggingFace）",
        repo_id="facebook/audiobox-aesthetics",
        cache_spec={"hf_dir_name": "models--facebook--audiobox-aesthetics", "glob": "*.pt", "alt_glob": "*.safetensors", "key_file": "checkpoint.pt"},
        score_columns=(
            ScoreColumn(
                key="audiobox",
                header="Audiobox",
                group="naturalness",
                sub_weight_key="g1_audiobox",
                default_sub_weight=0.22,
                tooltip="Meta 2025 开源音频美学模型，综合制作质感 PQ 与听感愉悦度 CE（全球通用）。",
            ),
        ),
        presets=("all", "standard", "fast"),
        supports_cuda=True,
        supports_mps=True,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..accelerator import get_precision_mode_from_ctx
        from ..metrics_audiobox import AudioboxAestheticsMetric
        from ..runtime_cache import get_cache_mode_from_ctx, get_or_load_model

        dev = ctx.effective_device(self.spec)
        pm = get_precision_mode_from_ctx(ctx)
        m, retained = get_or_load_model(
            f"audiobox|{dev}|{pm}",
            lambda: AudioboxAestheticsMetric(device=dev, precision_mode=pm),
            est_mb=650,
            on_gpu=dev.startswith("cuda") or dev == "mps",
            mode=get_cache_mode_from_ctx(ctx),
            gpu_device=dev,
        )
        try:
            ctx.check_cancel()
            if hasattr(m, "evaluate_batch"):
                batch_outs = m.evaluate_batch([a.waveform_16k for a in ctx.audios])
                for r, out in zip(ctx.results, batch_outs):
                    r.raw_metrics.update(out)
            else:
                for a, r in zip(ctx.audios, ctx.results):
                    ctx.check_cancel()
                    r.raw_metrics.update(m.evaluate(a.waveform_16k))
        finally:
            if not retained:
                del m

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        m = result.raw_metrics
        if m.get("aes_pq") is not None and m.get("aes_ce") is not None:
            raw_aes = 0.65 * float(m["aes_pq"]) + 0.35 * float(m["aes_ce"])
            return {"audiobox": round(_scale_to_5(raw_aes, 2.2, 8.4), 4)}
        return {"audiobox": None}
