"""Plugin 13: Global Multilingual Speaker Verification (microsoft/wavlm-base-plus-sv)."""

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


class WavLMSVPlugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="wavlm_sv",
        name="WavLM-SV",
        desc="全球多语声纹一致性 / 去原声 / 目标匹配",
        org="Microsoft",
        upstream_repo="microsoft/wavlm-base-plus-sv",
        order=85,
        default_enabled=False,
        languages=("all",),
        language_badge="全球通用",
        source_type="huggingface",
        source_label="全球多语声纹（HuggingFace）",
        repo_id="microsoft/wavlm-base-plus-sv",
        cache_spec={
            "hf_dir_name": "models--microsoft--wavlm-base-plus-sv",
            "glob": "*.bin",
            "alt_glob": "*.safetensors",
            "key_file": "pytorch_model.bin",
        },
        score_columns=(
            ScoreColumn(
                key="wavlm_sv",
                header="WavLM声纹",
                group="stability",
                sub_weight_key="g4_wavlm_sv",
                default_sub_weight=0.25,
                tooltip="微软 WavLM-Base-Plus-SV 全球多语声纹模型：跨语种评估变声稳定性、去原声彻底度与目标音色相似度。",
            ),
        ),
        presets=(),
        supports_cuda=True,
        supports_mps=True,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..accelerator import get_precision_mode_from_ctx
        from ..metrics_wavlm_sv import WavLMSpeakerMetric
        from ..runtime_cache import get_cache_mode_from_ctx, get_or_load_model

        dev = ctx.effective_device(self.spec)
        pm = get_precision_mode_from_ctx(ctx)
        m, retained = get_or_load_model(
            f"wavlm_sv|{dev}|{pm}",
            lambda: WavLMSpeakerMetric(device=dev, precision_mode=pm),
            est_mb=460,
            on_gpu=dev.startswith("cuda") or dev == "mps",
            mode=get_cache_mode_from_ctx(ctx),
            gpu_device=dev,
        )
        try:
            emb_cache: Dict[str, Optional[np.ndarray]] = {}
            for it in ctx.eval_items:
                for ref_key in ("source_path", "target_path"):
                    rp = it.get(ref_key)
                    if rp:
                        res_p = str(Path(str(rp)).resolve())
                        if res_p not in emb_cache and res_p in ctx.audio_by_resolved:
                            emb_cache[res_p] = m.extract_embedding(ctx.audio_by_resolved[res_p].waveform_16k)

            for it, a, r in zip(ctx.eval_items, ctx.audios, ctx.results):
                ctx.check_cancel()
                src_p = str(Path(str(it["source_path"])).resolve()) if it.get("source_path") else None
                tgt_p = str(Path(str(it["target_path"])).resolve()) if it.get("target_path") else None
                src_emb = emb_cache.get(src_p) if (src_p and not r.is_source) else None
                tgt_emb = emb_cache.get(tgt_p) if (tgt_p and not r.is_source) else None
                r.raw_metrics.update(m.evaluate(a.waveform_16k, src_emb=src_emb, tgt_emb=tgt_emb))
        finally:
            if not retained:
                del m

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        m = result.raw_metrics
        cons_mean = m.get("wavlm_consistency_mean")
        cons_min = m.get("wavlm_consistency_min")
        src_sim = m.get("wavlm_src_sim")
        tgt_sim = m.get("wavlm_tgt_sim")

        self_score: Optional[float] = None
        if cons_mean is not None:
            s_mean = _scale_to_5(float(cons_mean), 0.70, 0.97)
            s_min = _scale_to_5(float(cons_min if cons_min is not None else cons_mean), 0.60, 0.93)
            self_score = 0.70 * s_mean + 0.30 * s_min

        if result.is_source:
            return {"wavlm_sv": round(self_score, 4) if self_score is not None else None}

        deid_score: Optional[float] = None
        if src_sim is not None:
            deid_score = float(np.clip(5.0 - max(0.0, float(src_sim) - 0.65) / (0.92 - 0.65) * 4.0, 1.0, 5.0))

        tgt_score: Optional[float] = None
        if tgt_sim is not None:
            tgt_score = _scale_to_5(float(tgt_sim), 0.55, 0.92)

        if tgt_score is not None:
            score = _weighted_avg([(0.40, self_score), (0.30, deid_score), (0.30, tgt_score)])
        else:
            score = _weighted_avg([(0.60, self_score), (0.40, deid_score)])
        return {"wavlm_sv": score}

    def check_diagnostics(self, result: SampleEvalResult, cfg: Optional[dict] = None) -> List[str]:
        m = result.raw_metrics
        out: List[str] = []
        if result.is_source:
            return out
        rt = (cfg or {}).get("runtime", {}) if isinstance(cfg, dict) else {}
        is_singing = str(rt.get("content_type", "speech")).lower() == "singing"
        deid_cfg = (cfg or {}).get("deid_gate", {}) if isinstance(cfg, dict) else {}
        gate_enabled = bool(deid_cfg.get("enabled", True)) and str(deid_cfg.get("mode", "standard")).lower() != "mild_beautify"
        headroom = float((cfg or {}).get("singing", {}).get("deid_headroom", 0.06)) if (isinstance(cfg, dict) and is_singing) else 0.0
        wlm_thr = min(0.985, 0.85 + headroom)
        src_sim = m.get("wavlm_src_sim")
        tgt_sim = m.get("wavlm_tgt_sim")
        if gate_enabled and src_sim is not None and float(src_sim) >= wlm_thr:
            out.append(f"跨语种声纹疑似残留原声特征 (WavLM 原声相似度={float(src_sim):.3f})")
        if tgt_sim is not None and float(tgt_sim) < 0.68:
            out.append(f"与目标参考音色贴合度偏低 (WavLM 目标相似度={float(tgt_sim):.3f})")
        return out
