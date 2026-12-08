"""Plugin 02: NISQA v2 (TU Berlin multidimensional speech communication quality)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from ..net_env import ROOT_DIR, get_nisqa_weight_path
from ..scoring import SampleEvalResult
from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, ScoreColumn


def _clip(v: float) -> float:
    return float(np.clip(v, 1.0, 5.0))


class NISQAv2Plugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="nisqa",
        name="NISQA v2",
        desc="声学重建：去闷/防卡顿/抗底噪",
        org="德国柏林工业大学 (TU Berlin)",
        upstream_repo="gabrielmittag/NISQA",
        order=20,
        default_enabled=True,
        languages=("all",),
        language_badge="全球通用",
        source_type="github_file",
        source_label="多维声学质量（GitHub 基线）",
        repo_id="gabrielmittag/NISQA",
        cache_spec={
            "gh_repo": "gabrielmittag/NISQA",
            "gh_path": "weights/nisqa.tar",
            "local_kind": "nisqa",
            "filename": "nisqa.tar",
            "download_urls": [
                "https://raw.githubusercontent.com/gabrielmittag/NISQA/master/weights/nisqa.tar",
                "https://ghfast.top/https://raw.githubusercontent.com/gabrielmittag/NISQA/master/weights/nisqa.tar",
            ],
        },
        score_columns=(
            ScoreColumn(
                key="nisqa",
                header="NISQA v2",
                group="acoustic",
                sub_weight_key="g2_nisqa",
                default_sub_weight=0.40,
                tooltip="德国 TUB 多维通信音质模型，综合去闷(COL)、防卡顿(DIS)、抗底噪(NOI)与总分。",
            ),
        ),
        presets=("all", "standard", "fast"),
        supports_cuda=True,
        supports_mps=False,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..metrics_nisqa import NISQAMetric
        from ..runtime_cache import get_cache_mode_from_ctx, get_or_load_model

        wp = str(get_nisqa_weight_path("nisqa.tar"))
        m, retained = get_or_load_model(
            f"nisqa|{wp}",
            lambda: NISQAMetric(str(ROOT_DIR / "vendor" / "NISQA"), weights_path=wp),
            est_mb=220,
            on_gpu=ctx.effective_device(self.spec).startswith("cuda"),
            mode=get_cache_mode_from_ctx(ctx),
        )
        try:
            nmap = m.evaluate_batch([a.wav48k_path for a in ctx.audios])
            for a, r in zip(ctx.audios, ctx.results):
                key = str(Path(a.wav48k_path).resolve())
                if key in nmap:
                    r.raw_metrics.update(nmap[key])
        finally:
            if not retained:
                del m

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        m = result.raw_metrics
        if all(m.get(k) is not None for k in ("nisqa_col", "nisqa_dis", "nisqa_noi", "nisqa_mos")):
            val = round(
                _clip(
                    0.35 * float(m["nisqa_col"])
                    + 0.30 * float(m["nisqa_dis"])
                    + 0.20 * float(m["nisqa_noi"])
                    + 0.15 * float(m["nisqa_mos"])
                ),
                4,
            )
            return {"nisqa": val}
        return {"nisqa": None}

    def check_diagnostics(self, result: SampleEvalResult) -> List[str]:
        m = result.raw_metrics
        out: List[str] = []
        if m.get("nisqa_col") is not None and float(m["nisqa_col"]) < 3.4:
            out.append(f"人声发闷/频响偏扁 (NISQA_col={float(m['nisqa_col']):.2f})")
        if m.get("nisqa_dis") is not None and float(m["nisqa_dis"]) < 3.6:
            out.append(f"语流存在卡顿/断层 (NISQA_dis={float(m['nisqa_dis']):.2f})")
        if m.get("nisqa_noi") is not None and float(m["nisqa_noi"]) < 3.5:
            out.append(f"背景底噪或杂音偏重 (NISQA_noi={float(m['nisqa_noi']):.2f})")
        return out
