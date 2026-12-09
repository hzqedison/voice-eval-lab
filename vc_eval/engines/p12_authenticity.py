"""Plugin 12: AI Speech Authenticity / Deepfake Detection (MelodyMachine Wav2Vec2)."""

from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np

from ..scoring import SampleEvalResult
from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, ScoreColumn


class AuthenticityPlugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="authenticity",
        name="AI 拟真检测",
        desc="真人自然度 / 合成伪影鉴伪 (Wav2Vec2)",
        org="MelodyMachine",
        upstream_repo="MelodyMachine/Deepfake-audio-detection-V2",
        order=42,
        default_enabled=True,
        languages=("all",),
        language_badge="全球通用",
        source_type="huggingface",
        source_label="真人拟真鉴伪（HuggingFace）",
        repo_id="MelodyMachine/Deepfake-audio-detection-V2",
        cache_spec={
            "hf_dir_name": "models--MelodyMachine--Deepfake-audio-detection-V2",
            "glob": "*.safetensors",
            "key_file": "model.safetensors",
        },
        score_columns=(
            ScoreColumn(
                key="authenticity",
                header="AI拟真",
                group="naturalness",
                sub_weight_key="g1_authenticity",
                default_sub_weight=0.06,
                tooltip="MelodyMachine Wav2Vec2 语音真伪鉴别模型：检测声码器机械感、合成味与局部伪影（100% 为纯真人听感）。",
            ),
        ),
        presets=("all", "standard"),
        supports_cuda=True,
        supports_mps=True,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..accelerator import get_precision_mode_from_ctx
        from ..metrics_authenticity import AuthenticityMetric
        from ..runtime_cache import get_cache_mode_from_ctx, get_or_load_model

        dev = ctx.effective_device(self.spec)
        pm = get_precision_mode_from_ctx(ctx)
        m, retained = get_or_load_model(
            f"authenticity|{dev}|{pm}",
            lambda: AuthenticityMetric(device=dev, precision_mode=pm),
            est_mb=480,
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
                r.timelines["authenticity"] = list(tl)
        finally:
            if not retained:
                del m

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        m = result.raw_metrics
        real_mean = m.get("auth_real_prob")
        if real_mean is None:
            return {"authenticity": None}
        real_p20 = m.get("auth_real_p20", real_mean)
        blended = 0.78 * float(real_mean) + 0.22 * float(real_p20)
        score = float(np.clip(1.0 + 4.0 * blended, 1.0, 5.0))
        real_min = m.get("auth_real_min")
        if not result.is_source and real_min is not None and float(real_min) < 0.20:
            score = float(np.clip(score - min(1.20, (0.20 - float(real_min)) * 6.0), 1.0, 5.0))
        return {"authenticity": round(score, 4)}

    def check_diagnostics(self, result: SampleEvalResult) -> List[str]:
        m = result.raw_metrics
        out: List[str] = []
        real_mean = m.get("auth_real_prob")
        real_min = m.get("auth_real_min")
        if real_mean is not None and float(real_mean) < 0.45:
            out.append(
                f"检测到较明显的 AI 合成/声码器伪影痕迹 (真人拟真度={float(real_mean) * 100:.1f}%)"
            )
        elif real_min is not None and float(real_min) < 0.20:
            out.append(
                f"局部时段出现合成音色断层/电音伪影 (最低真人概率={float(real_min) * 100:.1f}%)"
            )
        return out
