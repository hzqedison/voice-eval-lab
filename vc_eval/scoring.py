"""Deterministic 4-group multi-engine scoring, instant weight recomputation, and plain-language summaries."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np


def _clip(val: float, lo: float = 1.0, hi: float = 5.0) -> float:
    return float(np.clip(val, lo, hi))


def _scale_to_5(val: float, src_lo: float, src_hi: float) -> float:
    if src_hi <= src_lo:
        return 3.0
    return _clip(1.0 + (val - src_lo) / (src_hi - src_lo) * 4.0)


def _weighted_avg(parts: List[Tuple[float, Optional[float]]]) -> Optional[float]:
    valid = [(w, float(v)) for w, v in parts if v is not None and w > 0]
    if not valid:
        return None
    wsum = sum(w for w, _ in valid)
    return round(_clip(sum(w * v for w, v in valid) / wsum), 4)


GROUP_META = [
    ("naturalness", "自然度与听感", "UTMOSv2 + NISQA-TTS + Meta Audiobox"),
    ("acoustic", "声学重建与抗噪", "NISQA v2 + DNSMOS P.835 + SQUIM"),
    ("intelligibility", "清晰度与不吞字", "FunASR CER / DNSMOS SIG + SQUIM STOI"),
    ("stability", "稳定·去原声·韵律", "CAM++ 声纹 + F0/能量韵律保真"),
]

GROUP_LABELS = {k: name for k, name, _ in GROUP_META}

GRADE_BANDS = [
    ("S", 4.30, "接近真人直录水准", "#047857", "#D1FAE5"),
    ("A", 3.85, "商用优秀水准（推荐上线）", "#1D4ED8", "#DBEAFE"),
    ("B", 3.30, "基本可用（存在可察觉瑕疵）", "#B45309", "#FEF3C7"),
    ("C", 0.00, "需重点优化（硬伤明显）", "#B91C1C", "#FEE2E2"),
]

METRIC_TOOLTIPS = {
    "自然度": "自然度与听感（30%）：融合 UTMOSv2 + NISQA-TTS + Meta Audiobox，越高越像真人说话、AI 合成味越少。",
    "声学": "声学重建与抗噪（30%）：融合 NISQA v2 + 微软 DNSMOS + SQUIM，衡量去闷罐、防卡顿断层与背景洁净度。",
    "清晰": "清晰度与不吞字（20%）：提供文案时看中文 ASR 字错率 CER；无文案时看语音信号清晰度 SIG 与可懂度 STOI。",
    "稳定": "稳定/去原声/韵律（20%）：CAM++ 段内音色一致性（防中途变调跳音）；提供原声时叠加去原声彻底度与 F0 语调保真。",
    "综合总分": "4 大能力组加权总分（满分 5.0）：S >= 4.30 | A >= 3.85 | B >= 3.30 | C < 3.30。",
    "UTMOSv2": "东大 VoiceMOS 冠军自然度模型（全段 4s 均匀滑窗确定性均值），越低越有电音/机械味。",
    "NISQA-TTS": "专攻合成/变声语音的自然度模型，对机械朗读感和声码器伪影敏感。",
    "Audiobox": "Meta 2025 开源音频美学模型，综合制作质感 PQ 与听感愉悦度 CE。",
    "NISQA v2": "德国 TUB 多维通信音质模型，综合抗发闷(COL)、防卡顿(DIS)、抗底噪(NOI)与总分。",
    "DNSMOS": "微软实时语音通信降噪标准 (ITU-T P.835)，综合人声质量 SIG 与背景降噪 BAK。",
    "SQUIM": "TorchAudio 无参考信号模型，综合估算 PESQ、可懂度 STOI 与信噪比 SI-SDR。",
    "ASR CER": "FunASR Paraformer 中文识别字错率映射分，吞字/丢擦音越少分数越高。",
    "CAM++": "达摩院中文声纹模型：衡量段内音色稳不稳定 + 模式一下是否彻底去掉原声特征。",
    "F0韵律": "跨性别归一化基频曲线与能量包络相关性：仅模式一有原声时计算，越高说明情绪起伏保留越好。",
}


def assign_grade(score: float) -> Tuple[str, str, str, str]:
    """Return (grade_letter, desc, fg_hex, bg_hex)."""
    for letter, thresh, desc, fg, bg in GRADE_BANDS:
        if score >= thresh:
            return letter, desc, fg, bg
    return "C", "需重点优化", "#B91C1C", "#FEE2E2"


@dataclass
class SampleEvalResult:
    name: str
    path: str
    group: str = "default"
    is_source: bool = False
    grade: str = "B"
    dsp: Dict[str, Any] = field(default_factory=dict)
    raw_metrics: Dict[str, Any] = field(default_factory=dict)
    engine_scores: Dict[str, Optional[float]] = field(default_factory=dict)  # per-project normalized [1, 5]
    dim_scores: Dict[str, Optional[float]] = field(default_factory=dict)     # 4 capability groups [1, 5]
    timelines: Dict[str, List[Dict[str, float]]] = field(default_factory=dict)
    total_score: float = 0.0
    asr_text: str = ""
    asr_diff: List[str] = field(default_factory=list)
    diagnostics: List[str] = field(default_factory=list)


def compute_scores(
    result: SampleEvalResult,
    cfg: dict,
    weights_override: Optional[Dict[str, float]] = None,
) -> SampleEvalResult:
    """Compute per-project normalized scores, 4 group scores, weighted total, and objective diagnostics."""
    m = result.raw_metrics
    sw = cfg.get("sub_weights", {})
    w = weights_override if weights_override is not None else cfg.get("weights", {})

    # --- Per-open-source-project normalized scores [1.0, 5.0] ---
    e_utmos = round(_clip(float(m["utmosv2_mos"])), 4) if m.get("utmosv2_mos") is not None else None
    e_nisqa_tts = round(_clip(float(m["nisqa_tts_mos"])), 4) if m.get("nisqa_tts_mos") is not None else None

    e_audiobox: Optional[float] = None
    if m.get("aes_pq") is not None and m.get("aes_ce") is not None:
        # Meta Audiobox PQ/CE live on roughly [1, 10] (speech usually 3.5 ~ 8.5)
        raw_aes = 0.65 * float(m["aes_pq"]) + 0.35 * float(m["aes_ce"])
        e_audiobox = round(_scale_to_5(raw_aes, 2.0, 8.5), 4)

    e_nisqa: Optional[float] = None
    if all(m.get(k) is not None for k in ("nisqa_col", "nisqa_dis", "nisqa_noi", "nisqa_mos")):
        e_nisqa = round(
            _clip(
                0.35 * float(m["nisqa_col"])
                + 0.30 * float(m["nisqa_dis"])
                + 0.20 * float(m["nisqa_noi"])
                + 0.15 * float(m["nisqa_mos"])
            ),
            4,
        )

    e_dnsmos: Optional[float] = None
    if all(m.get(k) is not None for k in ("dns_bak", "dns_ovr", "dns_sig")):
        e_dnsmos = round(
            _clip(0.45 * float(m["dns_bak"]) + 0.35 * float(m["dns_ovr"]) + 0.20 * float(m["dns_sig"])),
            4,
        )

    e_squim: Optional[float] = None
    if all(m.get(k) is not None for k in ("squim_pesq", "squim_stoi", "squim_sisdr")):
        p5 = _scale_to_5(float(m["squim_pesq"]), 1.0, 4.5)
        st5 = _scale_to_5(float(m["squim_stoi"]), 0.55, 1.0)
        sd5 = _scale_to_5(float(m["squim_sisdr"]), 0.0, 28.0)
        e_squim = round(_clip(0.45 * p5 + 0.30 * st5 + 0.25 * sd5), 4)

    e_asr: Optional[float] = None
    if m.get("asr_cer") is not None:
        scale = float(sw.get("cer_penalty_scale", 2.5))
        e_asr = round(_clip(5.0 * (1.0 - float(m["asr_cer"]) * scale)), 4)

    e_campp: Optional[float] = None
    self_cons = m.get("timbre_consistency_mean")
    self_min = m.get("timbre_consistency_min")
    src_sim = m.get("src_speaker_sim")
    self_score: Optional[float] = None
    if self_cons is not None:
        eff_cons = 0.70 * float(self_cons) + 0.30 * float(self_min if self_min is not None else self_cons)
        self_score = _scale_to_5(eff_cons, 0.40, 0.95)

    deid_score: Optional[float] = None
    if src_sim is not None and not result.is_source:
        # Source similarity <= 0.25 => thorough de-identification (5.0); >= 0.85 => leaked (1.0)
        deid_score = _clip(5.0 - max(0.0, float(src_sim) - 0.25) / (0.85 - 0.25) * 4.0)

    e_campp = _weighted_avg([(0.60, self_score), (0.40, deid_score)])

    e_prosody: Optional[float] = None
    if m.get("prosody_f0_corr") is not None and m.get("prosody_energy_corr") is not None and not result.is_source:
        # Correlation typically 0.1 ~ 0.95
        raw_p = 0.50 * float(m["prosody_f0_corr"]) + 0.50 * float(m["prosody_energy_corr"])
        e_prosody = round(_scale_to_5(raw_p, 0.0, 0.90), 4)

    result.engine_scores = {
        "utmos": e_utmos,
        "nisqa_tts": e_nisqa_tts,
        "audiobox": e_audiobox,
        "nisqa": e_nisqa,
        "dnsmos": e_dnsmos,
        "squim": e_squim,
        "asr": e_asr,
        "campp": e_campp,
        "prosody": e_prosody,
    }

    # --- 4 Capability Group Scores [1.0, 5.0] ---
    g1 = _weighted_avg([
        (float(sw.get("g1_utmos", 0.40)), e_utmos),
        (float(sw.get("g1_nisqa_tts", 0.30)), e_nisqa_tts),
        (float(sw.get("g1_audiobox", 0.30)), e_audiobox),
    ])

    g2 = _weighted_avg([
        (float(sw.get("g2_nisqa", 0.40)), e_nisqa),
        (float(sw.get("g2_dnsmos", 0.35)), e_dnsmos),
        (float(sw.get("g2_squim", 0.25)), e_squim),
    ])

    if e_asr is not None:
        g3 = e_asr
    else:
        sig_5 = _clip(float(m["dns_sig"])) if m.get("dns_sig") is not None else None
        stoi_5 = _scale_to_5(float(m["squim_stoi"]), 0.55, 1.0) if m.get("squim_stoi") is not None else None
        g3 = _weighted_avg([(0.55, sig_5), (0.45, stoi_5)])

    if result.is_source:
        # For source baseline reference, stability is measured purely by self-consistency (no self-deid penalty)
        g4 = round(self_score, 4) if self_score is not None else None
    else:
        g4 = _weighted_avg([
            (float(sw.get("g4_self_cons", 0.45)), self_score),
            (float(sw.get("g4_deid", 0.30)), deid_score),
            (float(sw.get("g4_prosody", 0.25)), e_prosody),
        ])

    result.dim_scores = {
        "naturalness": g1,
        "acoustic": g2,
        "intelligibility": g3,
        "stability": g4,
    }

    # Weighted total over active groups
    active = [(float(w.get(k, 0.0)), v) for k, v in result.dim_scores.items() if v is not None]
    if active and sum(x[0] for x in active) > 0:
        wsum = sum(x[0] for x in active)
        result.total_score = round(sum(x[0] * x[1] for x in active) / wsum, 4)
    else:
        result.total_score = 0.0
    result.grade = assign_grade(result.total_score)[0]

    # Plain-language diagnostic alerts
    diags: List[str] = []
    if result.dsp.get("edge_flags"):
        diags.extend(result.dsp["edge_flags"])
    if result.dsp.get("clip_pct", 0.0) > 0.1:
        diags.append(f"存在削波爆音风险 (Clipping {result.dsp['clip_pct']:.2f}%)")
    if m.get("asr_cer") is not None and float(m["asr_cer"]) > 0.02:
        diags.append(f"中文吞字/错音 (CER={float(m['asr_cer'])*100:.1f}%): {'；'.join(result.asr_diff[:5])}")
    if m.get("nisqa_col") is not None and float(m["nisqa_col"]) < 3.4:
        diags.append(f"人声发闷/频响偏扁 (NISQA_col={float(m['nisqa_col']):.2f})")
    if m.get("nisqa_dis") is not None and float(m["nisqa_dis"]) < 3.6:
        diags.append(f"语流存在卡顿/断层 (NISQA_dis={float(m['nisqa_dis']):.2f})")
    if m.get("nisqa_noi") is not None and float(m["nisqa_noi"]) < 3.5:
        diags.append(f"背景底噪或杂音偏重 (NISQA_noi={float(m['nisqa_noi']):.2f})")
    if src_sim is not None and not result.is_source and float(src_sim) > 0.55:
        diags.append(f"疑似漏原声 (原声声纹相似度={float(src_sim):.3f})")
    if self_min is not None and float(self_min) < 0.65:
        diags.append(f"中途音色波动较大 (段内最低一致性={float(self_min):.3f})")
    if m.get("prosody_f0_corr") is not None and not result.is_source and float(m["prosody_f0_corr"]) < 0.30:
        diags.append(f"语调起伏偏离原声 (F0 相关性={float(m['prosody_f0_corr']):.2f})")
    result.diagnostics = diags
    return result


def recompute_all(
    results: List[SampleEvalResult],
    cfg: dict,
    weights_override: Optional[Dict[str, float]] = None,
) -> List[SampleEvalResult]:
    """Instant in-memory score recomputation when user drags weight sliders."""
    for r in results:
        compute_scores(r, cfg, weights_override=weights_override)
    return results


def compare_pair(a: SampleEvalResult, b: SampleEvalResult, cfg: dict) -> List[Dict[str, Any]]:
    pw = cfg.get("pairwise", {})
    dim_margin = float(pw.get("dimension_tie_margin", 0.05))
    tot_margin = float(pw.get("total_tie_margin", 0.04))

    rows: List[Dict[str, Any]] = []
    for k, label, _ in GROUP_META:
        va = a.dim_scores.get(k)
        vb = b.dim_scores.get(k)
        if va is None or vb is None:
            rows.append({"dim": label, "a": va, "b": vb, "diff": None, "winner": "N/A"})
            continue
        diff = round(va - vb, 4)
        if abs(diff) < dim_margin:
            winner = "平手"
        elif diff > 0:
            winner = f"{a.name} 胜"
        else:
            winner = f"{b.name} 胜"
        rows.append({"dim": label, "a": va, "b": vb, "diff": diff, "winner": winner})

    tdiff = round(a.total_score - b.total_score, 4)
    if abs(tdiff) < tot_margin:
        twinner = "平手（分差极小）"
    elif tdiff > 0:
        twinner = f"{a.name} 胜出"
    else:
        twinner = f"{b.name} 胜出"
    rows.append({"dim": "综合加权总分", "a": a.total_score, "b": b.total_score, "diff": tdiff, "winner": twinner})
    return rows


def generate_plain_summary(results: List[SampleEvalResult], cfg: dict) -> Dict[str, Any]:
    """Build an easy-to-understand Chinese conclusion card for product & R&D teams."""
    source_res = next((r for r in results if r.is_source), None)
    vc_list = [r for r in results if not r.is_source]
    if not vc_list:
        return {"headline": "未包含待测变声样本", "bullets": []}

    ranked = sorted(vc_list, key=lambda r: r.total_score, reverse=True)
    best = ranked[0]
    margin = float(cfg.get("pairwise", {}).get("total_tie_margin", 0.04))

    bullets: List[str] = []
    if len(ranked) == 1:
        headline = f"单样本评测完成：{best.name} 综合得分 {best.total_score:.3f} / 5.0"
    else:
        second = ranked[1]
        gap = best.total_score - second.total_score
        if gap < margin:
            headline = f"实力接近平手：{best.name} ({best.total_score:.3f}) 与 {second.name} ({second.total_score:.3f}) 分差仅 {gap:.3f}"
        else:
            headline = f"综合最佳：{best.name}（{best.total_score:.3f} 分），领先第 2 名 {second.name} +{gap:.3f} 分"

        # Find strongest advantage and biggest weakness of best vs second
        diffs = []
        for k, label, _ in GROUP_META:
            v1 = best.dim_scores.get(k)
            v2 = second.dim_scores.get(k)
            if v1 is not None and v2 is not None:
                diffs.append((v1 - v2, label, v1, v2))
        if diffs:
            diffs.sort(reverse=True)
            top_d = diffs[0]
            if top_d[0] >= 0.03:
                bullets.append(f"主要领先项：【{top_d[1]}】高出 {second.name} +{top_d[0]:.3f} 分（{top_d[2]:.2f} vs {top_d[3]:.2f}）。")
            low_d = diffs[-1]
            if low_d[0] <= -0.03:
                bullets.append(f"相对弱项：【{low_d[1]}】落后 {second.name} {low_d[0]:.3f} 分（{low_d[2]:.2f} vs {low_d[3]:.2f}）。")

    if source_res is not None:
        ratio = (best.total_score / max(source_res.total_score, 0.01)) * 100.0
        bullets.append(
            f"对照原声天花板（{source_res.name}：{source_res.total_score:.3f} 分）：最佳变声达到原声客观质量水平的 {ratio:.1f}%。"
        )
        if best.raw_metrics.get("src_speaker_sim") is not None:
            sim = float(best.raw_metrics["src_speaker_sim"])
            tag = "去原声非常彻底" if sim < 0.25 else ("去原声较好" if sim < 0.50 else "疑似存在原声残留")
            bullets.append(f"去原声核验：{best.name} 与原声声纹相似度 {sim:.3f}（越低越不漏原声 → {tag}）。")

    if best.diagnostics:
        bullets.append(f"待改进提示（{best.name}）：{'；'.join(best.diagnostics[:2])}。")
    else:
        bullets.append(f"健康度提示：{best.name} 未触发头尾杂音、削波或严重吞字告警。")

    return {"headline": headline, "bullets": bullets, "best": best.name}
