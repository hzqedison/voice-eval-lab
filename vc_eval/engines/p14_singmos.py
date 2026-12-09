"""Plugin 14: SingMOS-Pro singing naturalness predictor (South-Twilight / VoiceMOS Singing Track)."""

from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np

from ..scoring import SampleEvalResult
from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, ScoreColumn


class SingMOSPlugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="singmos",
        name="SingMOS-Pro",
        desc="权威开源歌声自然度 (ICASSP / VoiceMOS Singing)",
        org="USTC / Nagoya / CUHK",
        upstream_repo="South-Twilight/SingMOS",
        order=15,
        default_enabled=False,
        languages=("all",),
        language_badge="歌声专用",
        source_type="github_file",
        source_label="歌声自然度基准（GitHub Release）",
        repo_id="South-Twilight/SingMOS",
        cache_spec={
            "local_kind": "singmos",
            "filename": "singmos_pro.pth",
            "gh_repo": "South-Twilight/SingMOS",
            "gh_path": "hubconf.py",
            "download_urls": [
                "https://github.com/South-Twilight/SingMOS/releases/download/ckpt_v3/ft_wav2vec2_large_ll60k_mdf_p1_200epochs_all_192epochs.pth",
                "https://ghfast.top/https://github.com/South-Twilight/SingMOS/releases/download/ckpt_v3/ft_wav2vec2_large_ll60k_mdf_p1_200epochs_all_192epochs.pth",
            ],
        },
        score_columns=(
            ScoreColumn(
                key="singmos",
                header="歌声MOS",
                group="naturalness",
                sub_weight_key="g1_singmos",
                default_sub_weight=0.42,
                tooltip="SingMOS-Pro (ICASSP / VoiceMOS 歌声专项 MOS)：专门针对清唱与翻唱评价人声连贯度、换声自然度与声码器伪影，避免说话 MOS 对高音颤音误判。",
            ),
        ),
        presets=("singing",),
        supports_cuda=True,
        supports_mps=True,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..metrics_singmos import SingMOSMetric
        from ..runtime_cache import get_cache_mode_from_ctx, get_or_load_model, pin_cached_model

        dev = ctx.effective_device(self.spec)
        ck = f"singmos|{dev}"
        m, retained = get_or_load_model(
            ck,
            lambda: SingMOSMetric(device=dev),
            est_mb=1200,
            on_gpu=dev.startswith("cuda") or dev == "mps",
            mode=get_cache_mode_from_ctx(ctx),
            gpu_device=dev,
        )
        try:
            with pin_cached_model(ck):
                for a, r in zip(ctx.audios, ctx.results):
                    ctx.check_cancel()
                    out = m.evaluate(a.waveform_16k)
                    tl = out.pop("_timeline", [])
                    r.raw_metrics.update(out)
                    r.timelines["singmos"] = list(tl)
        finally:
            if not retained:
                del m

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        m = result.raw_metrics
        mos = m.get("singmos_mos")
        if mos is None:
            return {"singmos": None}
        p20 = m.get("singmos_p20", mos)
        score = float(np.clip(0.78 * float(mos) + 0.22 * float(p20), 1.0, 5.0))
        smin = m.get("singmos_min")
        if not result.is_source and smin is not None and float(smin) < 2.0:
            score = float(np.clip(score - min(0.8, (2.0 - float(smin)) * 0.6), 1.0, 5.0))
        return {"singmos": round(score, 4)}

    def check_diagnostics(self, result: SampleEvalResult) -> List[str]:
        m = result.raw_metrics
        out: List[str] = []
        mos = m.get("singmos_mos")
        smin = m.get("singmos_min")
        if mos is not None and float(mos) < 2.8:
            out.append(f"SingMOS-Pro 歌声自然度偏低 ({float(mos):.2f}/5.0)，存在明显电音或声码器断层感")
        elif smin is not None and float(smin) < 2.0:
            out.append(f"局部副歌/高音段出现歌声质量骤降 (SingMOS 最低窗 {float(smin):.2f})")
        return out
