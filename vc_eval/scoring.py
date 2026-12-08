"""Dynamic N-engine 4-group scoring, instant weight recomputation, and plain-language summaries."""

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
    ("naturalness", "自然度与听感", "UTMOSv2 + NISQA-TTS + Audiobox + SCOREQ"),
    ("acoustic", "声学重建与抗噪", "NISQA v2 + DNSMOS P.835 + SQUIM"),
    ("intelligibility", "清晰度与不吞字", "中文 Paraformer / 海外 Whisper / SIG+STOI"),
    ("stability", "稳定·去原声·情感", "CAM++ 声纹 + F0 韵律 + emotion2vec+ 情感"),
]

GROUP_LABELS = {k: name for k, name, _ in GROUP_META}

GRADE_BANDS = [
    ("S", 4.30, "接近真人直录水准", "#047857", "#D1FAE5"),
    ("A", 3.85, "商用优秀水准（推荐上线）", "#1D4ED8", "#DBEAFE"),
    ("B", 3.30, "基本可用（存在可察觉瑕疵）", "#B45309", "#FEF3C7"),
    ("C", 0.00, "需重点优化（硬伤明显）", "#B91C1C", "#FEE2E2"),
]

METRIC_TOOLTIPS: Dict[str, str] = {
    "自然度": "自然度与听感（30%）：融合 UTMOSv2 + NISQA-TTS + Meta Audiobox + SCOREQ，越高越像真人、AI 合成味越少。",
    "声学": "声学重建与抗噪（30%）：融合 NISQA v2 + 微软 DNSMOS + SQUIM，衡量去闷罐、防卡顿断层与背景洁净度（语言无关）。",
    "清晰": "清晰度与不吞字（20%）：中文看 Paraformer CER，海外语种看 Whisper WER/CER；无文案时回退 DNSMOS SIG + SQUIM STOI。",
    "稳定": "稳定/去原声/韵律/情感（20%）：CAM++ 音色稳定性 + 去原声彻底度 + F0 语调保真 + emotion2vec+ 情绪表达保留。",
    "综合总分": "4 大能力组加权总分（满分 5.0）：S >= 4.30 | A >= 3.85 | B >= 3.30 | C < 3.30。",
    "UTMOSv2": "东大 VoiceMOS 冠军自然度模型（全段 4s 均匀滑窗确定性均值），越低越有电音/机械味。",
    "NISQA-TTS": "专攻合成/变声语音的自然度模型，对机械朗读感和声码器伪影敏感。",
    "Audiobox": "Meta 2025 开源音频美学模型，综合制作质感 PQ 与听感愉悦度 CE。",
    "SCOREQ": "NeurIPS 对比学习音质评估（ONNX），跨域/跨语种泛化极稳，专抓传统回归 MOS 漏检的变声伪影。",
    "NISQA v2": "德国 TUB 多维通信音质模型，综合抗发闷(COL)、防卡顿(DIS)、抗底噪(NOI)与总分。",
    "DNSMOS": "微软实时语音通信降噪标准 (ITU-T P.835)，综合人声质量 SIG 与背景降噪 BAK。",
    "SQUIM": "TorchAudio 无参考信号模型，综合估算 PESQ、可懂度 STOI 与信噪比 SI-SDR。",
    "中文ASR": "达摩院 Paraformer-zh 中文识别字错率映射分（仅中文语境启用，支持热词）。",
    "多语ASR": "OpenAI Whisper-small 99 语种识别：英语/欧美按词错率 WER，日韩按字错率 CER。",
    "CAM++": "达摩院声纹模型：衡量段内音色稳不稳定 + 模式一下是否彻底去掉原声特征。",
    "F0韵律": "跨性别归一化基频曲线与能量包络相关性：仅模式一有原声时计算，越高说明情绪起伏保留越好。",
    "情感保真": "emotion2vec+ 跨语种情感表征：模式一测原声情绪保留度，模式二测段内情绪连贯度（防棒读）。",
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
    engine_scores: Dict[str, Optional[float]] = field(default_factory=dict)  # per-engine normalized [1, 5]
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
    """Dynamically compute normalized scores from all registered engine plugins + 4 capability groups."""
    from .engines import get_all_plugins

    plugins = get_all_plugins()
    m = result.raw_metrics
    sw = cfg.get("sub_weights", {})
    w = weights_override if weights_override is not None else cfg.get("weights", {})

    # 1. Ask every registered engine plugin to normalize its own score column(s)
    eng_scores: Dict[str, Optional[float]] = {}
    group_parts: Dict[str, List[Tuple[float, Optional[float]]]] = {
        "naturalness": [],
        "acoustic": [],
        "intelligibility": [],
        "stability": [],
    }
    diags: List[str] = []

    if result.dsp.get("edge_flags"):
        diags.extend(result.dsp["edge_flags"])
    if result.dsp.get("clip_pct", 0.0) > 0.1:
        diags.append(f"存在削波爆音风险 (Clipping {result.dsp['clip_pct']:.2f}%)")
    bw98 = result.dsp.get("effective_bw98_hz")
    if bw98 is not None and 0 < float(bw98) < 4200.0:
        diags.append(f"高频带宽偏窄/易发闷 (98% 能量截止 {float(bw98):.0f} Hz)")

    mid_hnr = result.dsp.get("mid_hnr_db")
    mid_p20 = result.dsp.get("mid_hnr_p20_db")
    if (mid_hnr is not None and float(mid_hnr) < -1.5) or (mid_p20 is not None and float(mid_p20) < -5.5):
        mh_v = float(mid_hnr) if mid_hnr is not None else 0.0
        mp_v = float(mid_p20) if mid_p20 is not None else 0.0
        diags.append(
            f"人声中高频谐波发糊/带痰感 (0.7–3.5kHz 谐噪比 {mh_v:+.1f} dB，最差20% {mp_v:+.1f} dB，请到【秒级排障曲线】点红叉跳听)"
        )

    wet_sec = result.dsp.get("wet_smear_sec")
    wet_pct = result.dsp.get("wet_smear_pct")
    if wet_pct is not None and float(wet_pct) >= 10.0 and float(wet_sec or 0.0) >= 0.40:
        diags.append(
            f"句首/换气处存在湿糊气声/痰音涂抹 ({float(wet_sec):.2f}s · 占发声 {float(wet_pct):.1f}%，建议收紧 UV/V 门控与吸气抑制)"
        )

    if m.get("utmosv2_min") is not None and float(m["utmosv2_min"]) < 2.0:
        diags.append(
            f"局部自然度严重崩坏 (UTMOSv2 最低窗 {float(m['utmosv2_min']):.2f}，存在明显电音或咬字含糊段落)"
        )

    for plugin in plugins:
        col_vals = plugin.normalize_scores(result, cfg)
        for col in plugin.spec.score_columns:
            val = col_vals.get(col.key)
            eng_scores[col.key] = val
            METRIC_TOOLTIPS.setdefault(col.header, col.tooltip)
            sub_w = float(sw.get(col.sub_weight_key, col.default_sub_weight))
            if col.group in group_parts:
                group_parts[col.group].append((sub_w, val))
        diags.extend(plugin.check_diagnostics(result))

    result.engine_scores = eng_scores

    # 2. Aggregate 4 capability groups dynamically
    g1 = _weighted_avg(group_parts["naturalness"])
    g2 = _weighted_avg(group_parts["acoustic"])

    # G3 intelligibility: prefer ASR (zh Paraformer or overseas Whisper); fallback to language-agnostic SIG + STOI
    g3 = _weighted_avg(group_parts["intelligibility"])
    if g3 is None:
        sig_5 = _clip(float(m["dns_sig"])) if m.get("dns_sig") is not None else None
        stoi_5 = _scale_to_5(float(m["squim_stoi"]), 0.55, 1.0) if m.get("squim_stoi") is not None else None
        g3 = _weighted_avg([(0.55, sig_5), (0.45, stoi_5)])

    # G4 stability: combine campp (self-consistency + deid) + prosody + emotion dynamically
    g4 = _weighted_avg(group_parts["stability"])

    # Anti-inflation guard when 0.7-3.5kHz harmonics are smeared ("phlegmy/muddy" vocal articulation)
    muddy_pen = 0.0
    if mid_hnr is not None and float(mid_hnr) < -1.0:
        muddy_pen += min(0.55, (-1.0 - float(mid_hnr)) * 0.14)
    if wet_pct is not None and float(wet_pct) > 10.0:
        muddy_pen += min(0.25, (float(wet_pct) - 10.0) * 0.015)
    if muddy_pen > 0.0:
        if g1 is not None:
            g1 = round(float(np.clip(g1 - 0.55 * muddy_pen, 1.0, 5.0)), 4)
        if g2 is not None:
            g2 = round(float(np.clip(g2 - 0.85 * muddy_pen, 1.0, 5.0)), 4)

    result.dim_scores = {
        "naturalness": g1,
        "acoustic": g2,
        "intelligibility": g3,
        "stability": g4,
    }

    # 3. Weighted total across active capability groups
    active = [(float(w.get(k, 0.0)), v) for k, v in result.dim_scores.items() if v is not None]
    if active and sum(x[0] for x in active) > 0:
        wsum = sum(x[0] for x in active)
        result.total_score = round(sum(x[0] * x[1] for x in active) / wsum, 4)
    else:
        result.total_score = 0.0
    result.grade = assign_grade(result.total_score)[0]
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
            rows.append({"dim": label, "a": va, "b": vb, "diff": None, "winner": "无数据"})
            continue
        diff = round(va - vb, 4)
        if abs(diff) <= dim_margin:
            win = "平手"
        else:
            win = f"{a.name} 胜" if diff > 0 else f"{b.name} 胜"
        rows.append({"dim": label, "a": va, "b": vb, "diff": diff, "winner": win})

    dtot = round(a.total_score - b.total_score, 4)
    if abs(dtot) <= tot_margin:
        wtot = "综合平手"
    else:
        wtot = f"{a.name} 胜出" if dtot > 0 else f"{b.name} 胜出"
    rows.append({"dim": "综合加权总分", "a": a.total_score, "b": b.total_score, "diff": dtot, "winner": wtot})
    return rows


def generate_plain_summary(results: List[SampleEvalResult], cfg: dict) -> Dict[str, Any]:
    """Generate human-readable one-line conclusion & key bullets (localized via vc_eval.i18n)."""
    from .i18n import tr

    if not results:
        return {"headline": tr("cmp.kpi_idle_title"), "bullets": []}

    vcs = [r for r in results if not r.is_source]
    srcs = [r for r in results if r.is_source]
    ranked = sorted(vcs if vcs else results, key=lambda r: r.total_score, reverse=True)
    best = ranked[0]

    bullets: List[str] = []
    if len(ranked) >= 2:
        second = ranked[1]
        margin = float(cfg.get("pairwise", {}).get("total_tie_margin", 0.04))
        diff = best.total_score - second.total_score
        if abs(diff) <= margin:
            headline = tr("sum.tie", a=best.name, sa=best.total_score, b=second.name, sb=second.total_score)
        else:
            headline = tr("sum.win", a=best.name, sa=best.total_score, b=second.name, diff=diff)

        dim_diffs = []
        for k, label, _ in GROUP_META:
            va, vb = best.dim_scores.get(k), second.dim_scores.get(k)
            if va is not None and vb is not None:
                dim_diffs.append((va - vb, tr(f"grp.{k}"), va, vb))
        dim_diffs.sort(key=lambda x: x[0], reverse=True)
        if dim_diffs and dim_diffs[0][0] > 0.05:
            d, lbl, va, vb = dim_diffs[0]
            bullets.append(tr("sum.lead", lbl=lbl, b=second.name, d=d, va=va, vb=vb))
        if dim_diffs and dim_diffs[-1][0] < -0.05:
            d, lbl, va, vb = dim_diffs[-1]
            bullets.append(tr("sum.weak", lbl=lbl, b=second.name, d=d, va=va, vb=vb))

        rms_a = best.dsp.get("active_rms_db")
        rms_b = second.dsp.get("active_rms_db")
        if rms_a is not None and rms_b is not None and abs(float(rms_a) - float(rms_b)) >= 5.0:
            bullets.append(tr("sum.loudness", a=best.name, ra=float(rms_a), b=second.name, rb=float(rms_b)))
    else:
        headline = tr("sum.single", a=best.name, sa=best.total_score)

    if srcs:
        s0 = srcs[0]
        gap = s0.total_score - best.total_score
        sim = best.raw_metrics.get("src_speaker_sim")
        deid_txt = ""
        if sim is not None:
            if sim < 0.25:
                deid_txt = tr("sum.deid_full", sim=float(sim))
            elif sim < 0.50:
                deid_txt = tr("sum.deid_good", sim=float(sim))
            else:
                deid_txt = tr("sum.deid_risk", sim=float(sim))
        bullets.append(tr("sum.src_ref", s=s0.total_score, gap=gap, deid=deid_txt))

    if best.diagnostics:
        bullets.append(tr("sum.alerts", name=best.name, alerts="; ".join(best.diagnostics[:3])))
    else:
        bullets.append(tr("sum.healthy", name=best.name))

    return {"headline": headline, "bullets": bullets}
