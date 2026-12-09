"""Plugin 06: Microsoft DNSMOS P.835 (ITU-T real-time speech & background noise ONNX)."""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from ..net_env import get_dnsmos_weight_path
from ..scoring import SampleEvalResult
from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, ScoreColumn


class DNSMOSPlugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="dnsmos",
        name="微软 DNSMOS",
        desc="实时语音人声 SIG & 背景降噪 BAK",
        org="微软研究院 (Microsoft Research)",
        upstream_repo="microsoft/DNS-Challenge",
        order=50,
        default_enabled=True,
        languages=("all",),
        language_badge="全球通用",
        source_type="github_file",
        source_label="实时抗噪 ITU P.835（ONNX）",
        repo_id="microsoft/DNS-Challenge",
        cache_spec={
            "gh_repo": "microsoft/DNS-Challenge",
            "gh_path": "DNSMOS/DNSMOS/sig_bak_ovr.onnx",
            "local_kind": "dnsmos",
            "filename": "sig_bak_ovr.onnx",
            "download_urls": [
                "https://raw.githubusercontent.com/microsoft/DNS-Challenge/master/DNSMOS/DNSMOS/sig_bak_ovr.onnx",
                "https://ghfast.top/https://raw.githubusercontent.com/microsoft/DNS-Challenge/master/DNSMOS/DNSMOS/sig_bak_ovr.onnx",
            ],
        },
        score_columns=(
            ScoreColumn(
                key="dnsmos",
                header="DNSMOS",
                group="acoustic",
                sub_weight_key="g2_dnsmos",
                default_sub_weight=0.35,
                tooltip="微软实时语音通信降噪标准 (ITU-T P.835)，综合人声质量 SIG 与背景降噪 BAK（语言无关）。",
            ),
        ),
        presets=("all", "standard"),
        supports_cuda=False,
        supports_mps=False,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..accelerator import get_precision_mode_from_ctx
        from ..metrics_dnsmos import DNSMOSMetric
        from ..runtime_cache import get_cache_mode_from_ctx, get_or_load_model

        wp = str(get_dnsmos_weight_path())
        pm = get_precision_mode_from_ctx(ctx)
        m, retained = get_or_load_model(
            f"dnsmos|{wp}|{pm}",
            lambda: DNSMOSMetric(wp, precision_mode=pm),
            est_mb=60,
            on_gpu=False,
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
        if all(m.get(k) is not None for k in ("dns_bak", "dns_ovr", "dns_sig")):
            # Mild anti-inflation P.835 calibration: keep raw BAK [1,5], gently stretch empirical OVR/SIG ceiling
            bak_c = float(np.clip(float(m["dns_bak"]), 1.0, 5.0))
            ovr_c = float(np.clip(1.0 + (float(m["dns_ovr"]) - 1.5) / 3.0 * 4.0, 1.0, 5.0))
            sig_c = float(np.clip(1.0 + (float(m["dns_sig"]) - 1.5) / 3.05 * 4.0, 1.0, 5.0))
            val = round(float(np.clip(0.45 * bak_c + 0.35 * ovr_c + 0.20 * sig_c, 1.0, 5.0)), 4)
            return {"dnsmos": val}
        return {"dnsmos": None}
