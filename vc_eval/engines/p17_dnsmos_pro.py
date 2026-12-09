"""Plugin 17: DNSMOS Pro (KTH/Interspeech probabilistic MOS mean + uncertainty)."""

from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np

from ..net_env import get_dnsmos_pro_weight_path
from ..scoring import SampleEvalResult
from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, ScoreColumn


class DNSMOSProPlugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="dnsmos_pro",
        name="DNSMOS Pro",
        desc="概率高斯 MOS 预测与失真不确定度评估",
        org="KTH (Interspeech)",
        upstream_repo="fcumlin/DNSMOSPro",
        order=52,
        default_enabled=True,
        languages=("all",),
        language_badge="全球通用",
        source_type="github_file",
        source_label="DNSMOS Pro (GitHub TorchScript)",
        repo_id="fcumlin/DNSMOSPro",
        cache_spec={
            "gh_repo": "fcumlin/DNSMOSPro",
            "gh_path": "runs/NISQA/model_best.pt",
            "local_kind": "dnsmos_pro",
            "filename": "model_best.pt",
            "download_urls": [
                "https://ghfast.top/https://raw.githubusercontent.com/fcumlin/DNSMOSPro/main/runs/NISQA/model_best.pt",
                "https://raw.githubusercontent.com/fcumlin/DNSMOSPro/main/runs/NISQA/model_best.pt",
            ],
        },
        score_columns=(
            ScoreColumn(
                key="dnsmos_pro",
                header="DNSMOS Pro",
                group="acoustic",
                sub_weight_key="g2_dnsmos_pro",
                default_sub_weight=0.22,
                tooltip="Interspeech DNSMOS Pro 概率质量评估：输出人耳 MOS 均值与预测方差，比传统 P.835 对神经降噪与声码器失真更敏感。",
            ),
        ),
        presets=("all", "standard", "fast", "flagship"),
        supports_cuda=True,
        supports_mps=True,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..accelerator import get_precision_mode_from_ctx
        from ..metrics_dnsmos_pro import DNSMOSProMetric
        from ..runtime_cache import get_cache_mode_from_ctx, get_or_load_model

        dev = ctx.effective_device(self.spec)
        pm = get_precision_mode_from_ctx(ctx)
        wp = str(get_dnsmos_pro_weight_path())
        m, retained = get_or_load_model(
            f"dnsmos_pro|{dev}|{wp}|{pm}",
            lambda: DNSMOSProMetric(wp, device=dev, precision_mode=pm),
            est_mb=120,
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
                    r.timelines["dnsmos_pro"] = list(tl)
        finally:
            if not retained:
                del m

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        m = result.raw_metrics
        mos = m.get("dnsmos_pro_mos")
        if mos is None:
            return {"dnsmos_pro": None}
        var = float(m.get("dnsmos_pro_var") or 0.0)
        # Mild uncertainty penalty when neural artifacts produce unstable posterior variance
        pen = max(0.0, var - 0.35) * 0.40
        return {"dnsmos_pro": round(float(np.clip(float(mos) - pen, 1.0, 5.0)), 4)}

    def check_diagnostics(self, result: SampleEvalResult) -> List[str]:
        m = result.raw_metrics
        out: List[str] = []
        mos = m.get("dnsmos_pro_mos")
        var = m.get("dnsmos_pro_var")
        if mos is not None and float(mos) < 2.85:
            out.append(f"DNSMOS Pro 感知抗噪评分偏低 ({float(mos):.2f}/5.0)，存在残留降噪伪影或发闷")
        if var is not None and float(var) > 0.55:
            out.append(f"DNSMOS Pro 听感分布方差异常 ({float(var):.2f})，声音质量存在剧烈波动")
        return out
