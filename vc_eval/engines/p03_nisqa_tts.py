"""Plugin 03: NISQA-TTS (TU Berlin TTS/VC synthesis naturalness predictor)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

import numpy as np

from ..net_env import ROOT_DIR, get_nisqa_weight_path
from ..scoring import SampleEvalResult
from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, ScoreColumn


class NISQATTSPlugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="nisqa_tts",
        name="NISQA-TTS",
        desc="合成/变声专用自然度",
        org="德国柏林工业大学 (TU Berlin)",
        upstream_repo="gabrielmittag/NISQA",
        order=30,
        default_enabled=True,
        languages=("all",),
        language_badge="多语(英语强)",
        source_type="github_file",
        source_label="合成自然度（GitHub 基线）",
        repo_id="gabrielmittag/NISQA",
        cache_spec={
            "gh_repo": "gabrielmittag/NISQA",
            "gh_path": "weights/nisqa_tts.tar",
            "local_kind": "nisqa",
            "filename": "nisqa_tts.tar",
            "download_urls": [
                "https://raw.githubusercontent.com/gabrielmittag/NISQA/master/weights/nisqa_tts.tar",
                "https://ghfast.top/https://raw.githubusercontent.com/gabrielmittag/NISQA/master/weights/nisqa_tts.tar",
            ],
        },
        score_columns=(
            ScoreColumn(
                key="nisqa_tts",
                header="NISQA-TTS",
                group="naturalness",
                sub_weight_key="g1_nisqa_tts",
                default_sub_weight=0.22,
                tooltip="专攻合成/变声语音的自然度模型，对机械朗读感和声码器伪影敏感。",
            ),
        ),
        presets=("all", "standard"),
        supports_cuda=True,
        supports_mps=False,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..metrics_nisqa_tts import NISQATTSMetric
        from ..runtime_cache import get_cache_mode_from_ctx, get_or_load_model

        wp = str(get_nisqa_weight_path("nisqa_tts.tar"))
        m, retained = get_or_load_model(
            f"nisqa_tts|{wp}",
            lambda: NISQATTSMetric(str(ROOT_DIR / "vendor" / "NISQA"), weights_path=wp),
            est_mb=180,
            on_gpu=ctx.effective_device(self.spec).startswith("cuda"),
            mode=get_cache_mode_from_ctx(ctx),
        )
        try:
            ntmap = m.evaluate_batch([a.wav48k_path for a in ctx.audios])
            for a, r in zip(ctx.audios, ctx.results):
                key = str(Path(a.wav48k_path).resolve())
                if key in ntmap:
                    r.raw_metrics.update(ntmap[key])
        finally:
            if not retained:
                del m

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        v = result.raw_metrics.get("nisqa_tts_mos")
        return {"nisqa_tts": round(float(np.clip(float(v), 1.0, 5.0)), 4) if v is not None else None}
