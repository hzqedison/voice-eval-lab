"""Plugin 22: ASLP-lab/VoiceJudge Chinese 5-dimension reward model & pairwise/GRPO group voting."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from ..metrics_voicejudge import (
    VOICEJUDGE_DIM_HF_DIRS,
    VOICEJUDGE_PUBLIC_DIMS,
    VOICEJUDGE_SSL_HF_DIR,
    VOICEJUDGE_SSL_REPO,
    normalize_voicejudge_mode,
    normalize_voicejudge_to_mos5,
    pairwise_compare,
    score_group_votes,
)
from ..scoring import SampleEvalResult
from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, ScoreColumn

VOICEJUDGE_BATCH_METRIC_KEYS = frozenset({
    "vj_group_vote",
    "vj_group_vote_nat",
    "vj_group_vote_custom",
    "vj_delta_vs_ref",
    "vj_winner_vs_ref",
    "vj_ref_label",
    "vj_delta_custom_vc",
    *(f"vj_delta_{d}" for d in VOICEJUDGE_PUBLIC_DIMS),
})


def voicejudge_custom_head_fingerprint(cfg: Optional[dict]) -> str:
    """Return a deterministic fingerprint for the configured custom VC head (or 'none')."""
    rt = (cfg or {}).get("runtime") or {}
    raw = str(rt.get("voicejudge_custom_head", "") or "").strip()
    if not raw:
        return "none"
    p = Path(raw)
    if not p.exists():
        return "none"
    target = p if p.is_file() else (p / "model.pt")
    cfg_file = target.parent / "config.json"
    parts: List[str] = []
    if target.is_file():
        st = target.stat()
        parts.append(f"{target.resolve()}|{st.st_size}|{st.st_mtime_ns}")
    else:
        parts.append(str(p.resolve()))
    if cfg_file.is_file():
        cst = cfg_file.stat()
        parts.append(f"cfg:{cst.st_size}:{cst.st_mtime_ns}")
    return "|".join(parts)


def strip_voicejudge_batch_metrics(raw_metrics: Dict[str, Any]) -> Dict[str, Any]:
    """Return a copy of `raw_metrics` without batch-relative VoiceJudge fields (safe for per-sample cache)."""
    return {k: v for k, v in raw_metrics.items() if k not in VOICEJUDGE_BATCH_METRIC_KEYS}


def recompute_voicejudge_cross_sample_metrics(results: Sequence[SampleEvalResult]) -> None:
    """Recompute GRPO graded group votes & order-invariant Pairwise Δ across the current full batch."""
    for r in results:
        for bk in VOICEJUDGE_BATCH_METRIC_KEYS:
            r.raw_metrics.pop(bk, None)

    valid_results = [r for r in results if r.raw_metrics.get("vj_avg5") is not None]
    if len(valid_results) < 2:
        return

    avg_scores = [float(r.raw_metrics["vj_avg5"]) for r in valid_results]
    avg_votes, _ = score_group_votes(avg_scores, vote_mode="graded", vote_tau=0.8, vote_deadzone=0.1)
    nat_scores = [float(r.raw_metrics.get("vj_naturalness", 0.0)) for r in valid_results]
    nat_votes, _ = score_group_votes(nat_scores, vote_mode="graded", vote_tau=0.8, vote_deadzone=0.1)

    for r, v_avg, v_nat in zip(valid_results, avg_votes, nat_votes):
        r.raw_metrics["vj_group_vote"] = round(float(v_avg), 4)
        r.raw_metrics["vj_group_vote_nat"] = round(float(v_nat), 4)

    # Reference sample: prefer source clip if present; otherwise highest vj_avg5 candidate
    src_cands = [r for r in valid_results if r.is_source]
    ref = src_cands[0] if src_cands else max(valid_results, key=lambda x: float(x.raw_metrics["vj_avg5"]))
    ref_avg = float(ref.raw_metrics["vj_avg5"])
    ref_label = str(ref.name or ("source" if ref.is_source else "leader"))

    for r in valid_results:
        cmp_res = pairwise_compare(float(r.raw_metrics["vj_avg5"]), ref_avg, tie_tau=0.05)
        r.raw_metrics["vj_delta_vs_ref"] = round(float(cmp_res["delta"]), 4)
        r.raw_metrics["vj_winner_vs_ref"] = cmp_res["winner"]
        r.raw_metrics["vj_ref_label"] = ref_label
        for d in VOICEJUDGE_PUBLIC_DIMS:
            rv = ref.raw_metrics.get(f"vj_{d}")
            cv = r.raw_metrics.get(f"vj_{d}")
            if rv is not None and cv is not None:
                r.raw_metrics[f"vj_delta_{d}"] = round(float(cv) - float(rv), 4)
        if ref.raw_metrics.get("vj_custom_vc") is not None and r.raw_metrics.get("vj_custom_vc") is not None:
            r.raw_metrics["vj_delta_custom_vc"] = round(
                float(r.raw_metrics["vj_custom_vc"]) - float(ref.raw_metrics["vj_custom_vc"]), 4
            )
    if all(r.raw_metrics.get("vj_custom_vc") is not None for r in valid_results):
        c_scores = [float(r.raw_metrics["vj_custom_vc"]) for r in valid_results]
        c_votes, _ = score_group_votes(c_scores, vote_mode="graded", vote_tau=0.8, vote_deadzone=0.1)
        for r, cv in zip(valid_results, c_votes):
            r.raw_metrics["vj_group_vote_custom"] = round(float(cv), 4)


class VoiceJudgePlugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="voicejudge",
        name="VoiceJudge 中文5维",
        desc="ASLP-lab 中文5维语音评价与 A/B 胜负奖惩模型 (HuBERT + 5×TransformerHead)",
        org="ASLP-lab (NWPU)",
        upstream_repo="ASLP-lab/VoiceJudge",
        order=44,
        default_enabled=False,
        languages=("zh", "zh-tw", "yue"),
        language_badge="中文专精",
        source_type="huggingface",
        source_label="中文5维感知奖惩模型（HuggingFace · ~394 MB）",
        repo_id=VOICEJUDGE_SSL_REPO,
        cache_spec={
            "hf_dir_name": VOICEJUDGE_SSL_HF_DIR,
            "glob": "*.bin",
            "alt_glob": "*.safetensors",
            "sub_hf_dirs": [VOICEJUDGE_DIM_HF_DIRS[d] for d in VOICEJUDGE_PUBLIC_DIMS],
        },
        score_columns=(
            ScoreColumn(
                key="voicejudge",
                header="VoiceJudge中文",
                group="naturalness",
                sub_weight_key="g1_voicejudge",
                default_sub_weight=0.0,
                tooltip=(
                    "ASLP-lab VoiceJudge 中文5维感知分（自然度/清晰度/表现力/标点停顿/句内停顿）；"
                    "中文/繁中/粤语启用时按 0.30 子权重参与 G1 自然度融合，其他语种权重为 0 仅作参考；支持 6s 活跃窗与 Full 原版整段模式。"
                ),
            ),
        ),
        presets=(),
        supports_cuda=True,
        supports_mps=True,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..metrics_voicejudge import VoiceJudgeMetric
        from ..runtime_cache import acquire_cached_model, get_cache_mode_from_ctx

        rt = (ctx.cfg or {}).get("runtime") or {}
        vj_mode = normalize_voicejudge_mode(rt.get("voicejudge_mode", "win6s"))
        custom_head_raw = str(rt.get("voicejudge_custom_head", "") or "").strip()
        custom_heads = None
        ch_tag = voicejudge_custom_head_fingerprint(ctx.cfg)
        if custom_head_raw and ch_tag != "none":
            ch_path = Path(custom_head_raw)
            if ch_path.exists():
                custom_heads = {"custom_vc": ch_path}
        device_str = ctx.effective_device(self.spec)
        on_gpu = device_str.startswith("cuda") or device_str == "mps"
        cache_key = f"voicejudge|{device_str}|fp32|{ch_tag}"

        offline_only = os.environ.get("HF_HUB_OFFLINE", "").strip().lower() in ("1", "true", "yes")
        with acquire_cached_model(
            cache_key,
            lambda: VoiceJudgeMetric(
                device=device_str,
                mode=vj_mode,
                local_files_only=offline_only,
                custom_heads=custom_heads,
            ),
            est_mb=950,
            on_gpu=on_gpu,
            mode=get_cache_mode_from_ctx(ctx),
            gpu_device=device_str if on_gpu else "",
        ) as m:
            for a, r in zip(ctx.audios, ctx.results):
                ctx.check_cancel()
                out = m.evaluate(a.waveform_16k, mode=vj_mode)
                tl = out.pop("_timeline", [])
                r.raw_metrics.update(out)
                if tl:
                    r.timelines["voicejudge"] = list(tl)

        # Cross-sample original VoiceJudge capabilities: GRPO graded group votes & order-invariant Pairwise Δ
        recompute_voicejudge_cross_sample_metrics(ctx.results)

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        avg5 = result.raw_metrics.get("vj_avg5")
        if avg5 is None:
            return {"voicejudge": None}
        return {"voicejudge": round(normalize_voicejudge_to_mos5(float(avg5)), 4)}

    def check_diagnostics(self, result: SampleEvalResult) -> List[str]:
        m = result.raw_metrics
        out: List[str] = []
        nat = m.get("vj_naturalness")
        intg = m.get("vj_intelligibility")
        isp = m.get("vj_in_sentence_pause")
        if nat is not None and float(nat) < -0.5:
            out.append(f"VoiceJudge 中文自然度偏低 (naturalness={float(nat):+.2f}，可能存在合成腔调或韵律生硬)")
        if intg is not None and float(intg) < -0.5:
            out.append(f"VoiceJudge 中文清晰度偏低 (intelligibility={float(intg):+.2f}，建议排查吞字或含糊发声)")
        if isp is not None and float(isp) < -0.5:
            out.append(f"VoiceJudge 中文句内停顿异常 (in_sentence_pause={float(isp):+.2f}，可能存在生硬断句或卡顿)")
        return out
