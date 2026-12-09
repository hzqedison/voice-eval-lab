"""Plugin 11 (NEW Engine #10): emotion2vec+ (universal cross-lingual emotion preservation & coherence)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from ..scoring import SampleEvalResult
from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, ScoreColumn


def _scale_to_5(val: float, lo: float, hi: float) -> float:
    return float(np.clip(1.0 + (val - lo) / (hi - lo) * 4.0, 1.0, 5.0))


def _weighted_avg(parts):
    valid = [(w, float(v)) for w, v in parts if v is not None and w > 0]
    if not valid:
        return None
    return round(float(np.clip(sum(w * v for w, v in valid) / sum(w for w, _ in valid), 1.0, 5.0)), 4)


class Emotion2VecPlugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="emotion",
        name="emotion2vec+ 情感",
        desc="跨语种情绪表现力保留与段内情绪连贯度（防棒读）",
        org="中科大 / 阿里达摩院 (ModelScope)",
        upstream_repo="ddlBoJack/emotion2vec",
        order=90,
        default_enabled=True,
        languages=("all",),
        language_badge="全球多语情感",
        source_type="modelscope",
        source_label="情感保真与连贯（ModelScope）",
        repo_id="iic/emotion2vec_plus_base",
        cache_spec={"ms_glob": "*emotion2vec*", "weight_file": "model.pt", "glob": "*.pt"},
        score_columns=(
            ScoreColumn(
                key="emotion",
                header="情感保真",
                group="stability",
                sub_weight_key="g4_emotion",
                default_sub_weight=0.25,
                tooltip="emotion2vec+ 通用跨语种情感模型：模式一测与原声的情绪保真度，模式二测段内情绪连贯度（防机械棒读）。",
            ),
        ),
        presets=("all",),
        supports_cuda=True,
        supports_mps=False,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..accelerator import get_precision_mode_from_ctx
        from ..metrics_emotion import Emotion2VecMetric
        from ..runtime_cache import get_cache_mode_from_ctx, get_or_load_model

        dev = ctx.effective_device(self.spec)
        pm = get_precision_mode_from_ctx(ctx)
        m, retained = get_or_load_model(
            f"emotion|{dev}|{pm}",
            lambda: Emotion2VecMetric(device=dev, precision_mode=pm),
            est_mb=550,
            on_gpu=dev.startswith("cuda"),
            mode=get_cache_mode_from_ctx(ctx),
            gpu_device=dev,
        )
        try:
            src_emb_cache: Dict[str, Optional[np.ndarray]] = {}
            for it in ctx.eval_items:
                sp = it.get("source_path")
                if sp:
                    res_p = str(Path(str(sp)).resolve())
                    if res_p not in src_emb_cache and res_p in ctx.audio_by_resolved:
                        src_emb_cache[res_p] = m.extract(ctx.audio_by_resolved[res_p].wav16k_path).get("emb")

            for it, a, r in zip(ctx.eval_items, ctx.audios, ctx.results):
                ctx.check_cancel()
                src_p = str(Path(str(it["source_path"])).resolve()) if it.get("source_path") else None
                src_emb = src_emb_cache.get(src_p) if (src_p and not r.is_source) else None
                emo_out = m.evaluate(a.wav16k_path, a.waveform_16k, src_emb=src_emb)
                r.raw_metrics.update(emo_out)
        finally:
            if not retained:
                del m

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        m = result.raw_metrics
        src_sim = m.get("emotion_src_sim")
        cons = m.get("emotion_consistency")

        s_src = _scale_to_5(float(src_sim), 0.20, 0.92) if (src_sim is not None and not result.is_source) else None
        s_cons = _scale_to_5(float(cons), 0.45, 0.96) if cons is not None else None

        # Mode-2 anti-monotone guard: a dead-flat robotic voice (f0_std < 1.0 semitone)
        # should not receive a maxed-out emotion score solely for being consistently flat
        f0_std = result.dsp.get("f0_dynamic_std_st")
        if s_cons is not None and f0_std is not None and 0.0 < float(f0_std) < 1.0:
            vitality = max(0.55, float(f0_std) / 1.0)
            s_cons = float(np.clip(1.0 + (s_cons - 1.0) * vitality, 1.0, 5.0))

        if result.is_source:
            return {"emotion": _weighted_avg([(0.65, 5.0), (0.35, s_cons)]) if s_cons is not None else None}

        base_emo = _weighted_avg([(0.65, s_src), (0.35, s_cons)])
        # Expressive cross-timbre non-robotic floor: avoid pinning dynamic converted voices to 1.00 solely
        # because a deeper/warmer timbre shifts emotion classification relative to the source speaker.
        energy_corr = m.get("prosody_energy_corr")
        if (
            base_emo is not None
            and f0_std is not None
            and float(f0_std) >= 3.0
            and energy_corr is not None
            and float(energy_corr) >= 0.75
        ):
            floor_v = min(
                3.2,
                2.2 + 0.12 * min(6.0, float(f0_std) - 3.0) + 0.5 * max(0.0, float(energy_corr) - 0.75),
            )
            base_emo = round(max(base_emo, floor_v), 4)
        return {"emotion": base_emo}

    def check_diagnostics(self, result: SampleEvalResult) -> List[str]:
        m = result.raw_metrics
        out: List[str] = []
        src_sim = m.get("emotion_src_sim")
        if src_sim is not None and not result.is_source and float(src_sim) < 0.45:
            out.append(f"情绪表达偏平/偏离原声 (emotion2vec 相似度={float(src_sim):.3f})")
        f0_std = result.dsp.get("f0_dynamic_std_st")
        if f0_std is not None and 0.0 < float(f0_std) < 1.0:
            out.append(f"语调过于平直/疑似机械棒读 (基频动态仅 {float(f0_std):.2f} 半音)")
        return out
