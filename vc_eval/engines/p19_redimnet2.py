"""Plugin 19: ReDimNet2-B6 Next-Gen Multilingual Speaker Verification (ONNX, DirectML/ANE/OpenVINO accelerated)."""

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


class ReDimNet2Plugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="redimnet2",
        name="ReDimNet2 声纹",
        desc="2026 新一代抗压缩/跨语声纹、去原声与目标匹配 (ONNX)",
        org="PalabraAI / WeSpeaker",
        upstream_repo="soniqo/ReDimNet2-B6-ONNX-FP32",
        order=86,
        default_enabled=True,
        languages=("all",),
        language_badge="全球通用",
        source_type="huggingface",
        source_label="新一代声纹 ONNX（HuggingFace）",
        repo_id="soniqo/ReDimNet2-B6-ONNX-FP32",
        cache_spec={
            "hf_dir_name": "models--soniqo--ReDimNet2-B6-ONNX-FP32",
            "glob": "*.onnx",
            "key_file": "ReDimNet2B6.onnx",
        },
        score_columns=(
            ScoreColumn(
                key="redimnet2",
                header="ReDimNet2",
                group="stability",
                sub_weight_key="g4_redimnet2",
                default_sub_weight=0.25,
                tooltip="ReDimNet2-B6 新一代抗噪声/抗VoIP压缩声纹模型（ONNX GPU/NPU 加速）：评估段内音色稳定、去原声门控与目标音色贴合度。",
            ),
        ),
        presets=("all", "standard"),
        supports_cuda=False,
        supports_mps=False,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..accelerator import detect_accelerators, get_precision_mode_from_ctx
        from ..metrics_redimnet2 import ReDimNet2SpeakerMetric
        from ..runtime_cache import acquire_cached_model, get_cache_mode_from_ctx

        pm = get_precision_mode_from_ctx(ctx)
        is_dml = detect_accelerators().get("onnx_accelerator") == "directml"
        with acquire_cached_model(
            f"redimnet2|onnx|{pm}",
            lambda: ReDimNet2SpeakerMetric(precision_mode=pm),
            est_mb=260 if is_dml else 180,
            on_gpu=bool(is_dml),
            mode=get_cache_mode_from_ctx(ctx),
            gpu_device="cuda:0" if is_dml else "",
        ) as m:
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
                out = m.evaluate(a.waveform_16k, src_emb=src_emb, tgt_emb=tgt_emb)
                tl = out.pop("_timeline", [])
                r.raw_metrics.update(out)
                if tl:
                    r.timelines["redimnet2"] = list(tl)

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        m = result.raw_metrics
        cons_mean = m.get("redimnet2_consistency_mean")
        cons_min = m.get("redimnet2_consistency_min")
        src_sim = m.get("redimnet2_src_sim")
        tgt_sim = m.get("redimnet2_tgt_sim")

        self_score: Optional[float] = None
        if cons_mean is not None:
            s_mean = _scale_to_5(float(cons_mean), 0.45, 0.90)
            s_min = _scale_to_5(float(cons_min if cons_min is not None else cons_mean), 0.35, 0.85)
            self_score = 0.70 * s_mean + 0.30 * s_min

        if result.is_source:
            return {"redimnet2": round(self_score, 4) if self_score is not None else None}

        # ReDimNet2 cosine calibration: unrelated speakers < 0.25, same speaker >= 0.55
        deid_score: Optional[float] = None
        if src_sim is not None:
            deid_score = float(np.clip(5.0 - max(0.0, float(src_sim) - 0.22) / (0.72 - 0.22) * 4.0, 1.0, 5.0))

        tgt_score: Optional[float] = None
        if tgt_sim is not None:
            tgt_score = _scale_to_5(float(tgt_sim), 0.25, 0.78)

        if tgt_score is not None:
            score = _weighted_avg([(0.40, self_score), (0.30, deid_score), (0.30, tgt_score)])
        else:
            score = _weighted_avg([(0.60, self_score), (0.40, deid_score)])
        return {"redimnet2": score}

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
        rdm_thr = float(deid_cfg.get("redimnet2_mild", 0.55)) + headroom
        src_sim = m.get("redimnet2_src_sim")
        tgt_sim = m.get("redimnet2_tgt_sim")
        if gate_enabled and src_sim is not None and float(src_sim) >= rdm_thr:
            out.append(f"ReDimNet2 检出原声声纹漏底 (原声相似度={float(src_sim):.3f})")
        if tgt_sim is not None and float(tgt_sim) < 0.42:
            out.append(f"ReDimNet2 检出与目标参考音色贴合度偏低 (目标相似度={float(tgt_sim):.3f})")
        return out
