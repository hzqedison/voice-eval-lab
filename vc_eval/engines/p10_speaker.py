"""Plugin 10: FunASR CAM++ Speaker Consistency / De-ID + Cross-Gender F0/Energy Prosody."""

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


class SpeakerCAMPPPlugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="speaker",
        name="CAM++ & F0韵律",
        desc="段内音色稳定、去原声彻底度与 F0 语调保真",
        org="阿里达摩院 (ModelScope)",
        upstream_repo="modelscope/3D-Speaker (CAM++)",
        order=80,
        default_enabled=True,
        languages=("all",),
        language_badge="通用(偏中文)",
        source_type="modelscope",
        source_label="声纹稳定/去原声（ModelScope）",
        repo_id="iic/speech_campplus_sv_zh-cn_16k-common",
        cache_spec={"ms_glob": "*campplus*", "weight_file": "campplus_cn_common.bin", "glob": "*.bin"},
        score_columns=(
            ScoreColumn(
                key="campp",
                header="CAM++",
                group="stability",
                sub_weight_key="g4_campp",
                default_sub_weight=0.55,
                tooltip="达摩院声纹模型：衡量段内音色稳不稳定 + 模式一下是否彻底去掉原声特征。",
            ),
            ScoreColumn(
                key="prosody",
                header="F0韵律",
                group="stability",
                sub_weight_key="g4_prosody",
                default_sub_weight=0.20,
                tooltip="跨性别归一化基频曲线与能量包络相关性：仅模式一有原声时计算，语言无关。",
            ),
        ),
        presets=("all", "standard", "fast"),
        supports_cuda=True,
        supports_mps=False,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..metrics_prosody import compute_prosody_preservation
        from ..metrics_speaker import SpeakerCAMPP
        from ..runtime_cache import acquire_cached_model, get_cache_mode_from_ctx

        dev = ctx.effective_device(self.spec)
        with acquire_cached_model(
            f"speaker|{dev}",
            lambda: SpeakerCAMPP(device=dev),
            est_mb=220,
            on_gpu=dev.startswith("cuda"),
            mode=get_cache_mode_from_ctx(ctx),
            gpu_device=dev,
        ) as m:
            emb_cache: Dict[str, np.ndarray] = {}
            for it in ctx.eval_items:
                for ref_key in ("source_path", "target_path"):
                    rp = it.get(ref_key)
                    if rp:
                        res_p = str(Path(str(rp)).resolve())
                        if res_p not in emb_cache and res_p in ctx.audio_by_resolved:
                            emb_cache[res_p] = m.extract_embedding(ctx.audio_by_resolved[res_p].wav16k_path)

            for it, a, r in zip(ctx.eval_items, ctx.audios, ctx.results):
                ctx.check_cancel()
                src_p = str(Path(str(it["source_path"])).resolve()) if it.get("source_path") else None
                tgt_p = str(Path(str(it["target_path"])).resolve()) if it.get("target_path") else None
                src_emb = emb_cache.get(src_p) if (src_p and not r.is_source) else None
                tgt_emb = emb_cache.get(tgt_p) if (tgt_p and not r.is_source) else None
                spk_out = m.evaluate(a.wav16k_path, a.waveform_16k, src_emb=src_emb, tgt_emb=tgt_emb)
                tl_spk = spk_out.pop("_timeline", [])
                r.raw_metrics.update(spk_out)
                r.timelines["timbre"] = list(tl_spk)
                src_wav = ctx.audio_by_resolved[src_p].waveform_16k if (src_p and not r.is_source and src_p in ctx.audio_by_resolved) else None
                r.raw_metrics.update(compute_prosody_preservation(a.waveform_16k, src_wav))

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        m = result.raw_metrics
        self_cons = m.get("timbre_consistency_mean")
        self_min = m.get("timbre_consistency_min")
        src_sim = m.get("src_speaker_sim")
        tgt_sim = m.get("tgt_speaker_sim")

        self_score: Optional[float] = None
        if self_cons is not None:
            eff_cons = 0.70 * float(self_cons) + 0.30 * float(self_min if self_min is not None else self_cons)
            self_score = _scale_to_5(eff_cons, 0.40, 0.95)

        deid_score: Optional[float] = None
        if src_sim is not None and not result.is_source:
            deid_score = float(np.clip(5.0 - max(0.0, float(src_sim) - 0.25) / (0.85 - 0.25) * 4.0, 1.0, 5.0))

        tgt_score: Optional[float] = None
        if tgt_sim is not None and not result.is_source:
            tgt_score = _scale_to_5(float(tgt_sim), 0.20, 0.80)

        if result.is_source and self_score is not None:
            e_campp = round(self_score, 4)
        elif tgt_score is not None:
            e_campp = _weighted_avg([(0.40, self_score), (0.30, deid_score), (0.30, tgt_score)])
        else:
            e_campp = _weighted_avg([(0.60, self_score), (0.40, deid_score)])

        e_prosody: Optional[float] = None
        if m.get("prosody_f0_corr") is not None and m.get("prosody_energy_corr") is not None and not result.is_source:
            raw_p = 0.80 * float(m["prosody_f0_corr"]) + 0.20 * float(m["prosody_energy_corr"])
            e_prosody = round(_scale_to_5(raw_p, 0.0, 0.90), 4)

        return {"campp": e_campp, "prosody": e_prosody}

    def check_diagnostics(self, result: SampleEvalResult, cfg: Optional[dict] = None) -> List[str]:
        m = result.raw_metrics
        out: List[str] = []
        src_sim = m.get("src_speaker_sim")
        tgt_sim = m.get("tgt_speaker_sim")
        self_min = m.get("timbre_consistency_min")
        rt = (cfg or {}).get("runtime", {}) if isinstance(cfg, dict) else {}
        is_singing = str(rt.get("content_type", "speech")).lower() == "singing"
        deid_cfg = (cfg or {}).get("deid_gate", {}) if isinstance(cfg, dict) else {}
        gate_enabled = bool(deid_cfg.get("enabled", True)) and str(deid_cfg.get("mode", "standard")).lower() != "mild_beautify"
        headroom = float((cfg or {}).get("singing", {}).get("deid_headroom", 0.06)) if (isinstance(cfg, dict) and is_singing) else 0.0
        cam_thr = float(deid_cfg.get("campp_mild", 0.58)) + headroom
        if gate_enabled and src_sim is not None and not result.is_source and float(src_sim) >= cam_thr:
            out.append(f"疑似漏原声 (原声声纹相似度={float(src_sim):.3f})")
        if tgt_sim is not None and not result.is_source and float(tgt_sim) < 0.50:
            out.append(f"与目标参考音色相似度偏低 (CAM++ 目标相似度={float(tgt_sim):.3f})")
        if self_min is not None and float(self_min) < 0.65:
            out.append(f"中途音色波动较大 (段内最低一致性={float(self_min):.3f})")
        if not is_singing and m.get("prosody_f0_corr") is not None and not result.is_source and float(m["prosody_f0_corr"]) < 0.42:
            out.append(f"语调/声调偏离原声，疑似洋腔或语调失真 (F0 相关性={float(m['prosody_f0_corr']):.2f})")
        return out
