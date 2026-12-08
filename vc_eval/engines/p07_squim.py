"""Plugin 07: TorchAudio SQUIM (reference-free PESQ / STOI / SI-SDR)."""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from ..scoring import SampleEvalResult
from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, ScoreColumn


def _scale_to_5(val: float, lo: float, hi: float) -> float:
    return float(np.clip(1.0 + (val - lo) / (hi - lo) * 4.0, 1.0, 5.0))


class SQUIMPlugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="squim",
        name="TorchAudio SQUIM",
        desc="无参考信号级 PESQ / STOI / SI-SDR",
        org="PyTorch / Meta 官方",
        upstream_repo="pytorch/audio",
        order=60,
        default_enabled=True,
        languages=("all",),
        language_badge="全球通用",
        source_type="torchaudio",
        source_label="信号级 PESQ/STOI（Torch Hub）",
        repo_id="pytorch/audio",
        cache_spec={"local_kind": "torch", "glob": "*squim*.pth", "alt_glob": "*squim*.pt"},
        score_columns=(
            ScoreColumn(
                key="squim",
                header="SQUIM",
                group="acoustic",
                sub_weight_key="g2_squim",
                default_sub_weight=0.25,
                tooltip="TorchAudio 无参考信号模型，估算 PESQ、可懂度 STOI 与信噪比 SI-SDR（语言无关）。",
            ),
        ),
        presets=("all", "standard"),
        supports_cuda=True,
        supports_mps=False,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..metrics_squim import SQUIMMetric
        from ..runtime_cache import get_cache_mode_from_ctx, get_or_load_model

        dev = ctx.effective_device(self.spec)
        m, retained = get_or_load_model(
            f"squim|{dev}",
            lambda: SQUIMMetric(device=dev),
            est_mb=280,
            on_gpu=dev.startswith("cuda"),
            mode=get_cache_mode_from_ctx(ctx),
        )
        try:
            for a, r in zip(ctx.audios, ctx.results):
                ctx.check_cancel()
                r.raw_metrics.update(m.evaluate(a.waveform_16k))
        finally:
            if not retained:
                del m

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        m = result.raw_metrics
        if all(m.get(k) is not None for k in ("squim_pesq", "squim_stoi", "squim_sisdr")):
            p5 = _scale_to_5(float(m["squim_pesq"]), 1.0, 4.5)
            st5 = _scale_to_5(float(m["squim_stoi"]), 0.55, 1.0)
            sd5 = _scale_to_5(float(m["squim_sisdr"]), 0.0, 28.0)
            return {"squim": round(float(np.clip(0.45 * p5 + 0.30 * st5 + 0.25 * sd5, 1.0, 5.0)), 4)}
        return {"squim": None}
