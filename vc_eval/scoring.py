"""Dynamic N-engine 4-group scoring, instant weight recomputation, and plain-language summaries."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple

import numpy as np


DEFAULT_SPEECH_WEIGHTS: Dict[str, float] = {
    "naturalness": 0.30,
    "acoustic": 0.30,
    "intelligibility": 0.20,
    "stability": 0.20,
}

DEFAULT_SINGING_WEIGHTS: Dict[str, float] = {
    "naturalness": 0.35,
    "acoustic": 0.25,
    "intelligibility": 0.10,
    "stability": 0.30,
}

BLIND_SUGGEST_MARGIN: float = 0.08


def get_sample_uid(result: Any, fallback_idx: int = 0) -> str:
    """Return stable canonical identifier for a SampleEvalResult (compatible with legacy cached objects)."""
    dsp = getattr(result, "dsp", None) or {}
    existing = str(dsp.get("sample_uid") or "").strip()
    if existing:
        return existing
    role = "src" if bool(getattr(result, "is_source", False)) else "vc"
    ct = normalize_content_type(getattr(result, "content_type", "speech"))
    p_raw = str(getattr(result, "path", "") or "").strip()
    p_norm = ""
    if p_raw:
        try:
            p_norm = str(Path(p_raw).resolve())
        except Exception:
            p_norm = p_raw
    nm = str(getattr(result, "name", "") or "").strip()
    return f"{role}|{ct}|{p_norm or nm}|{int(fallback_idx)}"


def ensure_canonical_sample_uids(results: List[Any]) -> None:
    """Assign and persist unique canonical sample_uid into r.dsp once for legacy/new results."""
    seen: set[str] = set()
    for idx, r in enumerate(results or []):
        dsp = getattr(r, "dsp", None)
        if not isinstance(dsp, dict):
            dsp = {}
            try:
                r.dsp = dsp
            except Exception:
                continue
        existing = str(dsp.get("sample_uid") or "").strip()
        uid = existing if existing else get_sample_uid(r, idx)
        if uid in seen:
            suffix = 1
            while f"{uid}#{suffix}" in seen:
                suffix += 1
            uid = f"{uid}#{suffix}"
        seen.add(uid)
        dsp["sample_uid"] = uid


def format_disambiguated_sample_labels(results: List[Any]) -> Dict[str, str]:
    """Build display labels keyed by sample_uid; appends [parent_dir] only when duplicate names exist."""
    counts: Dict[str, int] = {}
    for r in results:
        nm = str(getattr(r, "name", "") or "")
        counts[nm] = counts.get(nm, 0) + 1
    out: Dict[str, str] = {}
    for idx, r in enumerate(results):
        uid = get_sample_uid(r, idx)
        nm = str(getattr(r, "name", "") or "")
        if counts.get(nm, 0) > 1:
            p_raw = str(getattr(r, "path", "") or "")
            parent = Path(p_raw).parent.name if p_raw else f"#{idx + 1}"
            out[uid] = f"{nm} [{parent}]" if parent else f"{nm} [#{idx + 1}]"
        else:
            out[uid] = nm
    return out

_SINGING_ALIASES = frozenset({"singing", "sing", "song", "cover", "vocal_sing", "唱歌", "歌声", "翻唱", "清唱", "歌唱"})
_SPEECH_ALIASES = frozenset({"speech", "talk", "speak", "voice", "说话", "人声", "语音", "对白", "朗读"})
_SINGING_DIR_RE = re.compile(
    r"^(?:sing|singing|song|songs|cover|covers|vocal[_-]?sing|music[_-]?sing|acapella|唱歌|歌声|翻唱|清唱|歌唱)$",
    re.IGNORECASE,
)
_SINGING_TOKEN_RE = re.compile(
    r"(?:^|[\s/_.\-\(\)\[\]])(?:sing|singing|song|songs|cover|acapella)(?:$|[\s/_.\-\(\)\[\]0-9])",
    re.IGNORECASE,
)
_SINGING_CJK_RE = re.compile(r"(?:唱歌|歌声|翻唱|清唱|歌唱)")


def normalize_content_type(value: Any, default: str = "speech") -> str:
    """Normalize arbitrary content type label to `'speech'` or `'singing'`."""
    raw = str(value or "").strip().lower()
    if not raw:
        return "singing" if str(default or "speech").strip().lower() in _SINGING_ALIASES else "speech"
    if raw in _SINGING_ALIASES:
        return "singing"
    if raw in _SPEECH_ALIASES:
        return "speech"
    return "singing" if str(default or "speech").strip().lower() in _SINGING_ALIASES else "speech"


def infer_sample_content_type(
    name: str,
    path: str = "",
    explicit: Optional[str] = None,
    auto_detect: bool = True,
) -> str:
    """Infer `'speech'` (default) or `'singing'` from explicit tag, directory segment, or filename keyword."""
    if explicit is not None and str(explicit).strip():
        return normalize_content_type(explicit, default="speech")
    if not auto_detect:
        return "speech"

    norm_name = str(name or "").replace("\\", "/")
    norm_path = str(path or "").replace("\\", "/")
    candidates = [s for s in (norm_name, norm_path) if s]
    for cand in candidates:
        parts = [p for p in cand.split("/") if p]
        for seg in parts[:-1]:
            if _SINGING_DIR_RE.match(seg.strip()):
                return "singing"
        stem = Path(parts[-1]).stem if parts else ""
        if _SINGING_TOKEN_RE.search(stem) or _SINGING_CJK_RE.search(stem):
            return "singing"
    return "speech"


def get_result_content_type(result: "SampleEvalResult", cfg: Optional[dict] = None) -> str:
    """Return effective `'speech'` or `'singing'` domain for a SampleEvalResult with full legacy fallback."""
    raw = str(getattr(result, "content_type", "") or "").strip().lower()
    if raw:
        return normalize_content_type(raw, default="speech")
    rt_ct = str(((cfg or {}).get("runtime") or {}).get("content_type", "speech")).strip().lower()
    return "singing" if rt_ct in _SINGING_ALIASES else "speech"


def resolve_domain_weights(
    cfg: dict,
    content_type: str,
    weights_override: Optional[Dict[str, float]] = None,
    singing_weights_override: Optional[Dict[str, float]] = None,
) -> Dict[str, float]:
    """Resolve 4-group weights for a specific sample domain (`speech` vs `singing`)."""
    ctype = normalize_content_type(content_type, default="speech")
    if ctype == "singing":
        if singing_weights_override is not None:
            return dict(singing_weights_override)
        cfg_sw = cfg.get("singing_weights") if isinstance(cfg, dict) else None
        if isinstance(cfg_sw, dict) and cfg_sw:
            return dict(cfg_sw)
        # Legacy single-domain compatibility: caller passed weights_override while runtime.content_type == "singing"
        rt_ct = str(((cfg or {}).get("runtime") or {}).get("content_type", "speech")).strip().lower()
        if weights_override is not None and rt_ct == "singing":
            return dict(weights_override)
        return dict(DEFAULT_SINGING_WEIGHTS)
    if weights_override is not None:
        return dict(weights_override)
    cfg_w = cfg.get("weights") if isinstance(cfg, dict) else None
    if isinstance(cfg_w, dict) and cfg_w:
        return dict(cfg_w)
    return dict(DEFAULT_SPEECH_WEIGHTS)


def _clip(val: float, lo: float = 1.0, hi: float = 5.0) -> float:
    fv = float(val)
    if not math.isfinite(fv):
        return float(lo)
    return float(np.clip(fv, lo, hi))


def _scale_to_5(val: float, src_lo: float, src_hi: float) -> float:
    fv = float(val)
    if not math.isfinite(fv) or src_hi <= src_lo:
        return 3.0
    return _clip(1.0 + (fv - src_lo) / (src_hi - src_lo) * 4.0)


def _weighted_avg(parts: List[Tuple[float, Optional[float]]]) -> Optional[float]:
    valid = []
    for w, v in parts:
        if v is None or w <= 0:
            continue
        fv = float(v)
        if math.isfinite(fv):
            valid.append((float(w), fv))
    if not valid:
        return None
    wsum = sum(w for w, _ in valid)
    return round(_clip(sum(w * v for w, v in valid) / wsum), 4)


def _robust_weighted_avg_with_diag(
    parts: List[Tuple[float, Optional[float]]],
    outlier_dampen_threshold: float = 0.85,
    outlier_peer_spread: float = 0.45,
    outlier_weight_scale: float = 0.35,
    engine_names: Optional[List[str]] = None,
    exempt_downward_names: Optional[set] = None,
    exempt_all_names: Optional[set] = None,
) -> Tuple[Optional[float], float, List[str]]:
    """Deterministic Robust Consensus Fusion returning `(score, consensus_spread, outlier_engines)`."""
    valid: List[Tuple[int, str, float, float]] = []
    for idx, (w, v) in enumerate(parts):
        if v is None or w <= 0:
            continue
        fv = float(v)
        if math.isfinite(fv):
            nm = engine_names[idx] if (engine_names is not None and idx < len(engine_names)) else f"eng_{idx}"
            valid.append((idx, nm, float(w), fv))
    if not valid:
        return None, 0.0, []

    vals = [x[3] for x in valid]
    spread = round(float(max(vals) - min(vals)), 4) if len(vals) >= 2 else 0.0
    outliers: List[str] = []
    weights_eff = [x[2] for x in valid]

    if len(valid) >= 3:
        med = float(np.median(vals))
        best_out_pos: Optional[int] = None
        best_dev = 0.0
        for pos, (_idx, nm, _w, fv) in enumerate(valid):
            if exempt_all_names and nm in exempt_all_names:
                continue
            if exempt_downward_names and fv < med and nm in exempt_downward_names:
                continue
            dev = abs(fv - med)
            if dev > float(outlier_dampen_threshold):
                peers = [vals[j] for j in range(len(valid)) if j != pos]
                peer_spread = float(max(peers) - min(peers)) if len(peers) >= 2 else 0.0
                if peer_spread <= float(outlier_peer_spread) and dev > best_dev:
                    best_dev = dev
                    best_out_pos = pos
        if best_out_pos is not None:
            weights_eff[best_out_pos] = weights_eff[best_out_pos] * max(0.05, float(outlier_weight_scale))
            outliers.append(valid[best_out_pos][1])

    wsum = sum(weights_eff)
    if wsum <= 0.0:
        return None, spread, outliers
    score = round(_clip(sum(we * x[3] for we, x in zip(weights_eff, valid)) / wsum), 4)
    return score, spread, outliers


def _robust_weighted_avg(
    parts: List[Tuple[float, Optional[float]]],
    outlier_dampen_threshold: float = 0.85,
    outlier_peer_spread: float = 0.45,
    outlier_weight_scale: float = 0.35,
) -> Optional[float]:
    """Deterministic Robust Consensus Fusion for G1/G2 sub-engines.

    When >=3 engines exist and one engine deviates from the median by more than
    `outlier_dampen_threshold` while remaining peers cluster within `outlier_peer_spread`,
    dampen the outlier weight by `outlier_weight_scale`.
    """
    score, _spread, _outliers = _robust_weighted_avg_with_diag(
        parts,
        outlier_dampen_threshold=outlier_dampen_threshold,
        outlier_peer_spread=outlier_peer_spread,
        outlier_weight_scale=outlier_weight_scale,
    )
    return score


GROUP_META = [
    ("naturalness", "自然度与听感", "UTMOSv2 + DistillMOS + SCOREQ (+ AASIST3/SingMOS)"),
    ("acoustic", "声学重建与抗噪", "NISQA v2 + DNSMOS P.835 + DNSMOS Pro + SQUIM"),
    ("intelligibility", "清晰度与不吞字", "Qwen3-ASR 0.6B (30+语种/22方言) + SIG/STOI/MidHNR"),
    ("stability", "稳定·去原声·情感", "CAM++ + ReDimNet2-B6 + F0 韵律 + emotion2vec+"),
]

GROUP_LABELS = {k: name for k, name, _ in GROUP_META}

GRADE_BANDS = [
    ("S", 4.30, "接近真人直录水准", "#047857", "#D1FAE5"),
    ("A", 3.85, "商用优秀水准（推荐上线）", "#1D4ED8", "#DBEAFE"),
    ("B", 3.30, "基本可用（存在可察觉瑕疵）", "#B45309", "#FEF3C7"),
    ("C", 0.00, "需重点优化（硬伤明显）", "#B91C1C", "#FEE2E2"),
]

METRIC_TOOLTIPS: Dict[str, str] = {
    "自然度": "自然度与听感（30%）：融合 UTMOSv2 + DistillMOS + SCOREQ（及专项 SingMOS-Pro / Spectra-AASIST3），越高越像真人、AI 合成味越少。",
    "声学": "声学重建与抗噪（30%）：融合 NISQA v2 + 微软 DNSMOS + DNSMOS Pro + SQUIM，并叠加高频带宽截断、MidHNR 发糊、低频淤积与湿糊涂抹惩罚。",
    "清晰": "清晰度与不吞字（20%）：说话评测 0.60×ASR + 0.40×声学清脆度；歌声评测 0.35×ASR + 0.65×声学清脆度。",
    "稳定": "稳定/去原声/目标匹配/韵律/情感（20%）：CAM++ + ReDimNet2-B6 抗压缩声纹 + 去原声硬门控 + F0 语调/音准 + emotion2vec+ 情绪。",
    "综合总分": "4 大能力组加权总分（满分 5.0）：S >= 4.30 | A >= 3.85 | B >= 3.30 | C < 3.30。",
    "UTMOSv2": "东大 VoiceMOS 冠军自然度模型（全段 4s 均匀滑窗确定性均值），越低越有电音/机械味。",
    "DistillMOS": "微软 XLS-R 蒸馏感知 MOS 模型：非英语/中文等跨语种自然度与人耳相关性极高。",
    "NISQA-TTS": "专攻合成/变声语音的自然度模型（已归档旧版，可用 UTMOSv2/DistillMOS/SCOREQ 替代）。",
    "Audiobox": "Meta 2025 开源音频美学模型 PQ/CE（已归档旧版）。",
    "AI拟真": "MelodyMachine Wav2Vec2 鉴伪模型（已归档旧版，建议启用 Spectra-AASIST3）。",
    "AASIST3鉴伪": "Spectra-AASIST3（ASVspoof 5 XLS-R + KAN 图注意力）：专抓新型声码器伪影与合成感。",
    "VoiceJudge中文": "ASLP-lab VoiceJudge 中文5维感知分（自然度/清晰度/表现力/标点停顿/句内停顿）；中文/繁中/粤语启用时按 0.30 子权重参与 G1 自然度，其他语种权重为 0 仅作参考。",
    "SCOREQ": "NeurIPS 对比学习音质评估（ONNX），跨域/跨语种泛化极稳，专抓传统回归 MOS 漏检的变声伪影。",
    "NISQA v2": "德国 TUB 多维通信音质模型，综合抗发闷(COL)、防卡顿(DIS)、抗底噪(NOI)与总分。",
    "DNSMOS": "微软实时语音通信降噪标准 (ITU-T P.835)，综合人声质量 SIG 与背景降噪 BAK。",
    "DNSMOS Pro": "KTH/Interspeech 概率高斯 MOS 预测器，同步评估响度/失真均值与方差不确定度。",
    "SQUIM": "TorchAudio 无参考信号模型，综合估算 PESQ、可懂度 STOI 与信噪比 SI-SDR。",
    "Qwen3-ASR": "阿里 Qwen3-ASR 0.6B：单模型统一覆盖 30+ 语种、22 种中文方言与热词，检出吞字与发音错漏。",
    "中文ASR": "达摩院 Paraformer-zh 中文识别字错率映射分（已归档旧版）。",
    "多语ASR": "OpenAI Whisper-small 99 语种识别（已归档旧版）。",
    "CAM++": "达摩院声纹模型：衡量段内音色稳不稳定 + 去原声彻底度 + 可选目标音色相似度。",
    "ReDimNet2": "PalabraAI ReDimNet2-B6（2026 抗 VoIP 压缩跨语声纹）：精准识别音色稳定、去原声漏底与目标音色贴合。",
    "WavLM声纹": "微软 WavLM-Base-Plus-SV 声纹模型（已归档旧版）。",
    "F0韵律": "跨性别归一化基频曲线与能量包络相关性：仅模式一有原声时计算，越高说明情绪起伏保留越好。",
    "情感保真": "emotion2vec+ 跨语种情感表征：模式一测原声情绪保留度，模式二测段内情绪连贯度（防棒读）。",
    "歌声MOS": "SingMOS-Pro 歌声自然度基准，评估清唱/翻唱的连贯度与声码器伪影。",
    "音准唱功": "65–1100Hz 宽域歌声 F0 与 ±12/24 半音自动移调对齐、12-TET 音准与高音破音检测。",
}


SCORING_VERSION = "0.71.1"
ALL_DIM_KEYS: Tuple[str, ...] = ("naturalness", "acoustic", "intelligibility", "stability")


def assign_grade(score: Optional[float]) -> Tuple[str, str, str, str]:
    """Return (grade_letter, desc, fg_hex, bg_hex). Returns N/A when score is missing or non-positive."""
    if score is None:
        return "N/A", "无有效评分", "#5F6368", "#F1F3F4"
    try:
        val = float(score)
    except (TypeError, ValueError):
        return "N/A", "无有效评分", "#5F6368", "#F1F3F4"
    if (not math.isfinite(val)) or val <= 0.0:
        return "N/A", "无有效评分", "#5F6368", "#F1F3F4"
    for letter, thresh, desc, fg, bg in GRADE_BANDS:
        if val >= thresh:
            return letter, desc, fg, bg
    return "C", "需重点优化", "#B91C1C", "#FEE2E2"


def get_result_eval_coverage(result: "SampleEvalResult", cfg: Optional[dict] = None) -> Dict[str, Any]:
    """Return normalized per-sample evidence coverage metadata (with legacy cache fallback)."""
    ctype = get_result_content_type(result, cfg)
    dsp = result.dsp if isinstance(result.dsp, dict) else {}
    existing = dsp.get("eval_coverage") if isinstance(dsp.get("eval_coverage"), dict) else {}
    dims = result.dim_scores if isinstance(result.dim_scores, dict) else {}

    if isinstance(cfg, dict):
        w = resolve_domain_weights(cfg, ctype)
        expected_dims = [k for k in ALL_DIM_KEYS if float(w.get(k, 0.0) or 0.0) > 0.0]
    else:
        raw_exp = existing.get("expected_dims")
        expected_dims = [k for k in ALL_DIM_KEYS if k in raw_exp] if isinstance(raw_exp, list) and raw_exp else list(ALL_DIM_KEYS)
    if not expected_dims:
        expected_dims = list(ALL_DIM_KEYS)

    active_dims = [
        k for k in expected_dims
        if dims.get(k) is not None and math.isfinite(float(dims[k]))
    ]
    missing_dims = [k for k in expected_dims if k not in active_dims]

    failed_raw = existing.get("failed_engines")
    failed_engines: Dict[str, str] = dict(failed_raw) if isinstance(failed_raw, dict) else {}
    has_failed = bool(failed_engines)

    succ_raw = existing.get("succeeded_engines")
    if isinstance(succ_raw, list):
        succeeded_engines = [str(x) for x in succ_raw]
    else:
        succeeded_engines = sorted(
            str(k) for k, v in (result.engine_scores or {}).items()
            if v is not None and math.isfinite(float(v))
        )

    req_raw = existing.get("requested_engines")
    requested_engines = [str(x) for x in req_raw] if isinstance(req_raw, list) else list(succeeded_engines)
    preset = str(existing.get("preset") or "")

    tot = getattr(result, "total_score", None)
    tot_valid = tot is not None and math.isfinite(float(tot)) and float(tot) > 0.0
    grade_str = str(getattr(result, "grade", "") or "").strip().upper()

    if len(active_dims) == 0 or (not tot_valid and not active_dims):
        evidence_status = "no_evidence"
        score_valid = False
        is_complete = False
        rank_eligible = False
    elif has_failed:
        evidence_status = "engine_failed"
        score_valid = False
        is_complete = False
        rank_eligible = False
    elif len(missing_dims) > 0:
        evidence_status = "partial"
        score_valid = bool(tot_valid)
        is_complete = False
        rank_eligible = False
    else:
        evidence_status = "complete"
        score_valid = bool(tot_valid)
        is_complete = bool(tot_valid)
        rank_eligible = bool(tot_valid and grade_str != "N/A")

    if not active_dims:
        scope_dims = "none"
    elif len(missing_dims) == 0:
        scope_dims = "all4"
    else:
        scope_dims = "partial:" + "+".join(sorted(active_dims))
    scope_suffix = f":{preset}" if preset == "fast" else ""
    if has_failed:
        scope_suffix += ":failed"
    comparable_scope = f"{ctype}:{scope_dims}{scope_suffix}"

    return {
        "scoring_version": str(existing.get("scoring_version") or SCORING_VERSION),
        "content_type": ctype,
        "preset": preset,
        "requested_engines": requested_engines,
        "succeeded_engines": succeeded_engines,
        "failed_engines": failed_engines,
        "has_failed_engines": has_failed,
        "expected_dims": expected_dims,
        "active_dims": active_dims,
        "missing_dims": missing_dims,
        "dim_count": len(active_dims),
        "expected_dim_count": len(expected_dims),
        "evidence_status": evidence_status,
        "score_valid": score_valid,
        "is_complete": is_complete,
        "rank_eligible": rank_eligible,
        "comparable_scope": comparable_scope,
    }


def is_result_score_valid(result: "SampleEvalResult", cfg: Optional[dict] = None) -> bool:
    return bool(get_result_eval_coverage(result, cfg)["score_valid"])


def is_result_rank_eligible(result: "SampleEvalResult", cfg: Optional[dict] = None) -> bool:
    return bool(get_result_eval_coverage(result, cfg)["rank_eligible"])


def display_total_score(result: "SampleEvalResult", cfg: Optional[dict] = None) -> Optional[float]:
    """Return composite total score ONLY when sample has complete, rank-eligible evidence."""
    cov = get_result_eval_coverage(result, cfg)
    if not cov["rank_eligible"]:
        return None
    tot = getattr(result, "total_score", None)
    if tot is None or not math.isfinite(float(tot)) or float(tot) <= 0.0:
        return None
    return float(tot)


def display_grade(result: "SampleEvalResult", cfg: Optional[dict] = None) -> str:
    """Return S/A/B/C grade ONLY when sample has complete, rank-eligible evidence; otherwise N/A."""
    tot = display_total_score(result, cfg)
    if tot is None:
        return "N/A"
    g = str(getattr(result, "grade", "") or "").strip().upper()
    return g if g in ("S", "A", "B", "C") else assign_grade(tot)[0]


def are_results_comparable(
    a: "SampleEvalResult",
    b: "SampleEvalResult",
    cfg: Optional[dict] = None,
    allow_same_partial_scope: bool = False,
) -> bool:
    """Check whether two samples share identical task domain, evidence scope, and have no engine failures."""
    ca = get_result_eval_coverage(a, cfg)
    cb = get_result_eval_coverage(b, cfg)
    if ca["has_failed_engines"] or cb["has_failed_engines"]:
        return False
    if not ca["score_valid"] or not cb["score_valid"]:
        return False
    if ca["content_type"] != cb["content_type"]:
        return False
    if ca["comparable_scope"] != cb["comparable_scope"]:
        return False
    if ca["rank_eligible"] and cb["rank_eligible"]:
        return True
    if allow_same_partial_scope and ca["dim_count"] >= 2 and ca["active_dims"] == cb["active_dims"]:
        return True
    return False


def sort_results_for_display(
    vcs: List["SampleEvalResult"],
    cfg: Optional[dict] = None,
) -> List["SampleEvalResult"]:
    """Sort candidates with rank-eligible samples first (descending score), incomplete/failed last."""
    def _key(r: SampleEvalResult) -> Tuple[int, float, int, str]:
        cov = get_result_eval_coverage(r, cfg)
        if cov["rank_eligible"] and r.total_score is not None:
            return (0, -float(r.total_score), -int(cov["dim_count"]), str(r.name))
        return (1, 0.0, -int(cov["dim_count"]), str(r.name))
    return sorted(vcs, key=_key)


# Transparent registry of perceptual veto & anti-inflation guards actually executed in `compute_scores`
PERCEPTUAL_VETO_RULES: List[Dict[str, Any]] = [
    {
        "key": "metallic",
        "trigger": "MetalIdx ≥ 48 / 100",
        "groups": ("naturalness", "acoustic"),
        "max_penalty": "-0.50 (G1) / -0.23 (G2)",
    },
    {
        "key": "buzz",
        "trigger": "VocoderBuzz ≥ 38 / 100",
        "groups": ("naturalness", "acoustic"),
        "max_penalty": "-0.60 (G1) / -0.27 (G2)",
    },
    {
        "key": "pitch_glitch",
        "trigger": "F0 Octave Glitch > 2.5% or ≥ 3",
        "groups": ("naturalness", "stability"),
        "max_penalty": "-0.22 (G1) / -0.28 (G4)",
    },
    {
        "key": "formant",
        "trigger": "Cross-gender Formant / Chest Leak",
        "groups": ("naturalness", "stability"),
        "max_penalty": "-0.22 (G1) / -0.18 (G4)",
    },
    {
        "key": "clicks",
        "trigger": "Streaming Chunk Clicks ≥ 3",
        "groups": ("acoustic",),
        "max_penalty": "-0.30 (G2)",
    },
    {
        "key": "chunk_pumping",
        "trigger": "8–35 Hz ChunkPump ≥ 28 / 100",
        "groups": ("naturalness", "acoustic"),
        "max_penalty": "-0.18 (G1) / -0.24 (G2)",
    },
    {
        "key": "clipping",
        "trigger": "Digital Clip% > 0.25%",
        "groups": ("naturalness", "acoustic"),
        "max_penalty": "-0.21 (G1) / -0.32 (G2)",
    },
    {
        "key": "cpps",
        "trigger": "CPPS < 9.5 dB (8.5 singing; src-protected)",
        "groups": ("naturalness", "acoustic"),
        "max_penalty": "-0.22 (G1) / -0.18 (G2)",
    },
    {
        "key": "vad_edge",
        "trigger": "VAD Onset/Tail Clip or Edge Noise > -36 dBFS",
        "groups": ("naturalness", "acoustic"),
        "max_penalty": "-0.08 (G1) / -0.16 (G2)",
    },
    {
        "key": "bandwidth",
        "trigger": "98% Energy BW < 5200 Hz",
        "groups": ("naturalness", "acoustic"),
        "max_penalty": "-0.17 (G1) / -0.55 (G2)",
    },
    {
        "key": "mid_hnr",
        "trigger": "0.7–3.5 kHz MidHNR < 0.5 dB",
        "groups": ("naturalness", "acoustic"),
        "max_penalty": "-0.20 (G1) / -0.38 (G2)",
    },
    {
        "key": "wet_smear",
        "trigger": "Wet/Phlegm Smear > 20% (35% singing)",
        "groups": ("naturalness", "acoustic"),
        "max_penalty": "-0.14 (G1) / -0.26 (G2)",
    },
    {
        "key": "tail_dip",
        "trigger": "UTMOSv2 < 1.50 · SCOREQ < 1.75 · DistillMOS < 1.85 (excl. outlier)",
        "groups": ("naturalness", "acoustic"),
        "max_penalty": "-0.15 (G1) / -0.30 (G2)",
    },
    {
        "key": "bottleneck_drag",
        "trigger": "Min Group < 2.45 & Gap ≥ 0.85 vs Total",
        "groups": ("total",),
        "max_penalty": "-0.28 (Total)",
    },
    {
        "key": "deid_gate",
        "trigger": "CAM++ ≥ 0.58/0.72 · WavLM ≥ 0.78/0.86 · ReDimNet2 ≥ 0.55/0.70",
        "groups": ("total",),
        "max_penalty": "Cap 3.30 (G1) / 2.60 (G2)",
    },
]


_DEFAULT_SINGING_SUB_WEIGHTS: Dict[str, float] = {
    "g1_singmos": 0.66,
    "g1_scoreq": 0.16,
    "g1_utmos": 0.10,
    "g1_distillmos": 0.08,
    "g1_audiobox": 0.00,
    "g1_nisqa_tts": 0.00,
    "g1_authenticity": 0.00,
    "g1_aasist3": 0.00,
    "g1_voicejudge": 0.00,
    "g4_sing_pitch": 0.50,
    "g4_redimnet2": 0.22,
    "g4_campp": 0.18,
    "g4_wavlm_sv": 0.00,
    "g4_prosody": 0.05,
    "g4_emotion": 0.05,
}


_TONAL_LANGS = frozenset({"zh", "zh-tw", "yue", "th", "vi"})
_CHINESE_VOICEJUDGE_LANGS = frozenset({"zh", "zh-tw", "yue"})
_EAST_ASIAN_JK_LANGS = frozenset({"ja", "ko"})

# 4 acoustic language-family G1 naturalness sub-weight profiles (en stays 100% factory baseline)
_DEFAULT_LANG_GROUP_SUB_WEIGHTS: Dict[str, Dict[str, float]] = {
    "tonal": {
        "g1_distillmos": 0.55,
        "g1_utmos": 0.20,
        "g1_scoreq": 0.15,
    },
    "east_asian_jk": {
        "g1_distillmos": 0.38,
        "g1_utmos": 0.30,
        "g1_scoreq": 0.18,
    },
    "euro_eurasian": {
        "g1_distillmos": 0.35,
        "g1_utmos": 0.28,
        "g1_scoreq": 0.25,
    },
}


def resolve_acoustic_lang_group(language: str) -> str:
    """Map speech language code to one of 4 acoustic language families (`en` | `tonal` | `east_asian_jk` | `euro_eurasian`)."""
    code = str(language or "en").strip().lower().replace("_", "-")
    if code == "en" or code.startswith("en-"):
        return "en"
    if code in _TONAL_LANGS or code.startswith("zh-"):
        return "tonal"
    if code in _EAST_ASIAN_JK_LANGS:
        return "east_asian_jk"
    return "euro_eurasian"


def _merge_language_subweights(sw: Dict[str, Any], cfg: dict, eff_lang: str) -> str:
    """Apply language-family G1 naturalness sub-weights in speech mode; returns resolved acoustic lang group."""
    grp = resolve_acoustic_lang_group(eff_lang)
    if grp == "en":
        return grp
    cfg_groups = cfg.get("sub_weights_by_lang_group") if isinstance(cfg, dict) else None
    custom_grp = cfg_groups.get(grp) if isinstance(cfg_groups, dict) else None
    merged = dict(_DEFAULT_LANG_GROUP_SUB_WEIGHTS.get(grp, {}))
    if isinstance(custom_grp, dict):
        merged.update(custom_grp)
    # Give VoiceJudge real G1 weight ONLY for Chinese/Traditional Chinese/Cantonese (never Thai/Vietnamese)
    if str(eff_lang or "").strip().lower() in _CHINESE_VOICEJUDGE_LANGS:
        merged.setdefault("g1_voicejudge", 0.30)
    else:
        merged["g1_voicejudge"] = 0.0
    sw.update(merged)
    return grp


def _merge_singing_subweights(sw: Dict[str, Any], cfg: dict) -> None:
    """Merge singing-domain sub-weights cleanly without legacy archived engine drift."""
    sing_sw = dict(cfg.get("sub_weights_singing") or {})
    if not sing_sw:
        sing_sw = dict(_DEFAULT_SINGING_SUB_WEIGHTS)
    else:
        sing_sw.setdefault("g1_distillmos", 0.08)
        sing_sw.setdefault("g1_aasist3", 0.00)
        sing_sw.setdefault("g1_voicejudge", 0.00)
        sing_sw.setdefault("g4_redimnet2", 0.22)
    sw.update(sing_sw)


def compute_effective_weight_breakdown(
    cfg: dict,
    selected_engines: Optional[Dict[str, bool]] = None,
    weights_override: Optional[Dict[str, float]] = None,
    content_type: Optional[str] = None,
) -> Dict[str, Any]:
    """Compute live normalized 4-group weights & each engine's effective share of Total Score.

    Mirrors `compute_scores()` exactly so GUI dashboards and reports show true effective weights
    for whatever subset of engines (Recommended 14, Fast 5, Flagship 15, Singing, Custom) is active.
    """
    from .engines import CORE_ENGINE_KEYS, get_all_plugins, get_default_engines_for_language
    from .i18n import resolve_speech_language

    plugins = get_all_plugins()
    rt = cfg.get("runtime", {})
    ctype = str(content_type if content_type is not None else rt.get("content_type", "speech")).lower()
    is_singing = ctype == "singing"

    eff_lang = resolve_speech_language(str(rt.get("language", "auto")))
    sw = dict(cfg.get("sub_weights", {}))
    if is_singing:
        _merge_singing_subweights(sw, cfg)
    else:
        _merge_language_subweights(sw, cfg, eff_lang)

    raw_w = weights_override if weights_override is not None else cfg.get("weights", {})
    if weights_override is None and is_singing:
        raw_w = resolve_domain_weights(cfg, "singing")

    groups_order = ("naturalness", "acoustic", "intelligibility", "stability")
    g_raw = {g: max(0.0, float(raw_w.get(g, 0.25))) for g in groups_order}
    g_sum = sum(g_raw.values()) or 1.0
    group_weights = {g: round(g_raw[g] / g_sum, 4) for g in groups_order}

    lang_defaults = get_default_engines_for_language(eff_lang, preset="all", content_type=ctype)
    cfg_eng = rt.get("engines", {})
    eff_sel: Dict[str, bool] = {}
    for p in plugins:
        k = p.spec.key
        if selected_engines is not None and k in selected_engines:
            eff_sel[k] = bool(selected_engines[k])
        elif is_singing:
            eff_sel[k] = bool(lang_defaults.get(k, k in CORE_ENGINE_KEYS))
        elif k in cfg_eng:
            eff_sel[k] = bool(cfg_eng[k])
        else:
            eff_sel[k] = bool(lang_defaults.get(k, p.spec.default_enabled))

    # Sum active sub-weights per capability group
    group_sub_sums: Dict[str, float] = {g: 0.0 for g in groups_order}
    rows: List[Dict[str, Any]] = []
    for p in plugins:
        en = eff_sel.get(p.spec.key, False)
        for col in p.spec.score_columns:
            sub_w = max(0.0, float(sw.get(col.sub_weight_key, col.default_sub_weight)))
            if en and col.group in group_sub_sums:
                group_sub_sums[col.group] += sub_w
            rows.append({
                "group": col.group,
                "engine_key": p.spec.key,
                "engine_name": p.spec.name,
                "col_key": col.key,
                "header": col.header,
                "tooltip": col.tooltip,
                "enabled": en,
                "raw_sub_weight": round(sub_w, 4),
                "group_share_pct": 0.0,
                "total_share_pct": 0.0,
            })

    # Re-normalize across active groups (a group with zero enabled engines still gets G3 acoustic fallback if acoustic clarity active)
    active_group_has_signal = {g: group_sub_sums[g] > 0.0 for g in groups_order}
    # G3 always has DSP MidHNR / acoustic clarity fallback even when ASR is off (e.g., Fast-5)
    active_group_has_signal["intelligibility"] = True
    eff_g_sum = sum(group_weights[g] for g in groups_order if active_group_has_signal[g]) or 1.0
    effective_group_weights = {
        g: round((group_weights[g] / eff_g_sum) if active_group_has_signal[g] else 0.0, 4)
        for g in groups_order
    }

    g3_asr_share = 0.35 if is_singing else 0.60
    g3_dsp_share = 1.0 - g3_asr_share
    for r in rows:
        g = r["group"]
        if not r["enabled"] or group_sub_sums.get(g, 0.0) <= 0.0:
            continue
        in_grp = r["raw_sub_weight"] / group_sub_sums[g]
        # Inside G3 (intelligibility), ASR accounts for 60% in speech (35% in singing) and acoustic clarity 40% (65% in singing)
        g_factor = g3_asr_share if g == "intelligibility" else 1.0
        r["group_share_pct"] = round(in_grp * g_factor * 100.0, 1)
        r["total_share_pct"] = round(in_grp * g_factor * effective_group_weights.get(g, 0.0) * 100.0, 2)

    # Sort rows cleanly by capability group order, enabled first, then descending total share
    g_rank = {g: i for i, g in enumerate(groups_order)}
    rows.sort(key=lambda x: (g_rank.get(x["group"], 9), not x["enabled"], -x["total_share_pct"], x["header"]))

    return {
        "content_type": ctype,
        "group_weights": group_weights,
        "effective_group_weights": effective_group_weights,
        "active_engine_count": sum(1 for v in eff_sel.values() if v),
        "total_engine_count": len(plugins),
        "g3_has_asr": group_sub_sums["intelligibility"] > 0.0,
        "g3_acoustic_clarity_total_pct": round(
            effective_group_weights["intelligibility"] * (g3_dsp_share if group_sub_sums["intelligibility"] > 0.0 else 1.0) * 100.0,
            2,
        ),
        "rows": rows,
        "veto_rules": list(PERCEPTUAL_VETO_RULES),
    }


@dataclass
class SampleEvalResult:
    name: str
    path: str
    group: str = "default"
    is_source: bool = False
    content_type: str = ""  # "" inherits cfg.runtime.content_type ("speech" | "singing")
    grade: str = "B"
    dsp: Dict[str, Any] = field(default_factory=dict)
    raw_metrics: Dict[str, Any] = field(default_factory=dict)
    engine_scores: Dict[str, Optional[float]] = field(default_factory=dict)  # per-engine normalized [1, 5]
    dim_scores: Dict[str, Optional[float]] = field(default_factory=dict)     # 4 capability groups [1, 5]
    timelines: Dict[str, List[Dict[str, float]]] = field(default_factory=dict)
    total_score: Optional[float] = 0.0
    asr_text: str = ""
    asr_diff: List[str] = field(default_factory=list)
    diagnostics: List[str] = field(default_factory=list)
    relative_to_source: Optional[Dict[str, Any]] = None
    defect_attribution: Optional[Dict[str, Any]] = None


def classify_relative_to_source(vc_score: float, src_score: float) -> Dict[str, Any]:
    """Classify a converted sample's score relative to its source audio baseline (Direction 1)."""
    vc_v = float(vc_score)
    src_v = float(src_score)
    delta = round(vc_v - src_v, 4)
    retention = round((vc_v / max(0.01, src_v)) * 100.0, 1)
    if delta >= 0.08:
        tier = "enhanced"
        color = "emerald"
    elif retention >= 95.0 and delta >= -0.18:
        tier = "preserved"
        color = "accent"
    elif retention >= 86.0 and delta >= -0.50:
        tier = "mild_loss"
        color = "gold"
    else:
        tier = "degraded"
        color = "crimson"
    return {
        "delta": delta,
        "retention_pct": retention,
        "source_score": round(src_v, 4),
        "source_low_quality": bool(src_v < 3.50),
        "tier": tier,
        "label_key": f"rel.tier_{tier}",
        "color": color,
    }


def _finite_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        fv = float(val)
        return fv if math.isfinite(fv) else None
    except (TypeError, ValueError):
        return None


_NON_ACOUSTIC_DIAG_PATTERNS = (
    "评测引擎异常",
    "引擎异常",
    "引擎失败",
    "超时",
    "timeout",
    "error",
    "failed",
    "缺失",
    "未测",
    "跳过",
    "不可用",
    "unmeasured",
    "missing",
    "exception",
)


def _has_any_finite_metric(container: Dict[str, Any], keys: Tuple[str, ...], positive_only: bool = False) -> bool:
    for k in keys:
        fv = _finite_float(container.get(k))
        if fv is None:
            continue
        if positive_only and fv <= 0.0:
            continue
        return True
    return False


def _source_supports_diagnostic(
    msg: str,
    sd: Dict[str, Any],
    sm: Dict[str, Any],
    vd: Optional[Dict[str, Any]] = None,
    vm: Optional[Dict[str, Any]] = None,
    *,
    is_singing: bool = False,
) -> bool:
    """Return True only when source_ref carries the real finite baseline metric(s) needed to attribute this diagnostic."""
    low = msg.lower()
    vd = vd or {}
    vm = vm or {}
    if any(pat in low for pat in _NON_ACOUSTIC_DIAG_PATTERNS):
        return False

    def _check_mid_hnr() -> bool:
        vc_h = _finite_float(vd.get("mid_hnr_db"))
        vc_p20 = _finite_float(vd.get("mid_hnr_p20_db"))
        need_mean = vc_h is not None and vc_h < -1.5
        need_p20 = vc_p20 is not None and vc_p20 < -5.5
        if not need_mean and not need_p20:
            if "p20" in low or "最差20%" in msg:
                return _has_any_finite_metric(sd, ("mid_hnr_p20_db",))
            return _has_any_finite_metric(sd, ("mid_hnr_db",))
        if need_mean and not _has_any_finite_metric(sd, ("mid_hnr_db",)):
            return False
        if need_p20 and not _has_any_finite_metric(sd, ("mid_hnr_p20_db",)):
            return False
        return True

    def _check_metallic() -> bool:
        metal_thr = 65.0 if is_singing else 48.0
        buzz_thr = 50.0 if is_singing else 38.0
        vc_met = _finite_float(vd.get("metallic_harshness_index"))
        vc_buz = _finite_float(vd.get("vocoder_buzz_index"))
        need_met = vc_met is not None and vc_met >= metal_thr
        need_buz = vc_buz is not None and vc_buz >= buzz_thr
        if not need_met and not need_buz:
            return _has_any_finite_metric(sd, ("metallic_harshness_index",)) and _has_any_finite_metric(sd, ("vocoder_buzz_index",))
        if need_met and not _has_any_finite_metric(sd, ("metallic_harshness_index",)):
            return False
        if need_buz and not _has_any_finite_metric(sd, ("vocoder_buzz_index",)):
            return False
        return True

    def _check_pitch_glitch() -> bool:
        vc_pgc = _finite_float(vd.get("pitch_glitch_count"))
        vc_pgp = _finite_float(vd.get("pitch_glitch_pct"))
        need_cnt = vc_pgc is not None and vc_pgc >= 3
        need_pct = (vc_pgp is not None and vc_pgp >= 2.5) or ("%" in low)
        if not need_cnt and not need_pct:
            return _has_any_finite_metric(sd, ("pitch_glitch_count",))
        if need_cnt and not _has_any_finite_metric(sd, ("pitch_glitch_count",)):
            return False
        if need_pct and not _has_any_finite_metric(sd, ("pitch_glitch_pct",)):
            return False
        return True

    checks = (
        (("nisqa_col",), lambda: _has_any_finite_metric(sm, ("nisqa_col",))),
        (("nisqa_dis",), lambda: _has_any_finite_metric(sm, ("nisqa_dis",))),
        (("nisqa_noi",), lambda: _has_any_finite_metric(sm, ("nisqa_noi",))),
        (("utmosv2 最低窗",), lambda: _has_any_finite_metric(sm, ("utmosv2_min",))),
        (("singmos",), lambda: _has_any_finite_metric(sm, ("singmos_min",))),
        (("背景噪声", "dnsmos"), lambda: _has_any_finite_metric(sm, ("dns_bak", "dnsmos_bak"))),
        (("削波爆音", "clipping"), lambda: _has_any_finite_metric(sd, ("clip_pct",))),
        (("高频带宽偏窄", "发闷", "bandwidth"), lambda: _has_any_finite_metric(sd, ("effective_bw98_hz",), positive_only=True)),
        (("中高频谐波发糊", "mid_hnr"), _check_mid_hnr),
        (("湿糊气声", "wet smear"), lambda: _has_any_finite_metric(sd, ("wet_smear_pct",))),
        (("峰值逼近 0 dbfs", "peak", "limiter"), lambda: _has_any_finite_metric(sd, ("peak_db",))),
        (("机械金属感", "电音嗡鸣", "metallic", "buzz"), _check_metallic),
        (("临床 cpps", "沙哑", "cpps"), lambda: _has_any_finite_metric(sd, ("cpps_db",), positive_only=True)),
        (("基频八度跳变", "八度破音", "pitch glitch"), _check_pitch_glitch),
        (("咔嗒爆音", "分块爆音", "chunk click"), lambda: _has_any_finite_metric(sd, ("chunk_click_count",))),
        (("流式分块抽搐", "能量周期起伏", "pumping"), lambda: _has_any_finite_metric(sd, ("chunk_pumping_index",))),
        (("句首", "head noise"), lambda: _has_any_finite_metric(sd, ("head_noise_peak_db",))),
        (("句尾", "tail noise"), lambda: _has_any_finite_metric(sd, ("tail_noise_peak_db",))),
        (("[去原声硬门控", "de-id"), lambda: _has_any_finite_metric(sm, ("src_speaker_sim", "wavlm_src_sim", "redimnet2_src_sim"))),
    )
    for patterns, fn in checks:
        if any(p in low for p in patterns):
            return bool(fn())
    # Default-safe: unmapped diagnostic strings must NEVER be blamed as model_introduced without explicit baseline proof.
    return False


def attribute_sample_defects(
    result: SampleEvalResult,
    source_ref: Optional[SampleEvalResult],
    cfg: Optional[dict] = None,
) -> Dict[str, Any]:
    """Separate detected defects into model-introduced/worsened, source-inherited, model-improved, and unattributed_or_unknown."""
    if source_ref is None or result.is_source:
        return {
            "has_source": False,
            "model_issues": [],
            "source_inherited": [],
            "model_improved": [],
            "unattributed_or_unknown": [
                {"key": f"diag_{idx}", "category": "unattributed", "message": str(d)}
                for idx, d in enumerate(result.diagnostics or [])
            ],
        }

    is_singing = get_result_content_type(result, cfg) == "singing"
    vd = result.dsp or {}
    sd = source_ref.dsp or {}
    vm = result.raw_metrics or {}
    sm = source_ref.raw_metrics or {}

    model_issues: List[Dict[str, Any]] = []
    source_inherited: List[Dict[str, Any]] = []
    model_improved: List[Dict[str, Any]] = []
    unattributed_or_unknown: List[Dict[str, Any]] = []

    # Map diagnostic substring patterns to attribution bucket so every existing diagnostic alert is classified cleanly
    inherited_matchers: List[str] = []
    worsened_notes: Dict[str, str] = {}

    def _add_issue(bucket: List[Dict[str, Any]], key: str, category: str, message: str, vc_v=None, src_v=None) -> None:
        bucket.append({
            "key": key,
            "category": category,
            "message": message,
            "vc_val": vc_v,
            "src_val": src_v,
        })

    # 1. Clipping
    vc_clip, src_clip = _finite_float(vd.get("clip_pct")), _finite_float(sd.get("clip_pct"))
    if vc_clip is not None and src_clip is not None:
        if vc_clip > 0.10:
            if src_clip > 0.10 and (vc_clip - src_clip) <= 0.15:
                inherited_matchers.append("削波爆音")
                _add_issue(
                    source_inherited,
                    "clipping",
                    "source_inherited",
                    f"削波爆音（原声自带 {src_clip:.2f}% → 变声 {vc_clip:.2f}%，未明显加重）",
                    vc_clip,
                    src_clip,
                )
            elif src_clip > 0.10:
                worsened_notes["削波爆音"] = f"原声 {src_clip:.2f}% → 变声加重至 {vc_clip:.2f}%"
        elif src_clip > 0.25 and vc_clip <= 0.05:
            _add_issue(
                model_improved,
                "clipping",
                "model_improved",
                f"修复了原声削波爆音（原声 {src_clip:.2f}% → 变声 {vc_clip:.2f}%）",
                vc_clip,
                src_clip,
            )

    # 2. High-frequency bandwidth / muffled
    vc_bw, src_bw = _finite_float(vd.get("effective_bw98_hz")), _finite_float(sd.get("effective_bw98_hz"))
    if vc_bw is not None and src_bw is not None and vc_bw > 0 and src_bw > 0:
        if vc_bw < 4200.0:
            if src_bw < 4200.0 and (src_bw - vc_bw) < 400.0:
                inherited_matchers.append("高频带宽偏窄")
                _add_issue(
                    source_inherited,
                    "bandwidth",
                    "source_inherited",
                    f"高频带宽偏窄/发闷（原声自带 {src_bw:.0f} Hz → 变声 {vc_bw:.0f} Hz，属录音设备/输入底子限制）",
                    vc_bw,
                    src_bw,
                )
            elif src_bw < 4200.0:
                worsened_notes["高频带宽偏窄"] = f"原声 {src_bw:.0f} Hz → 变声进一步砍至 {vc_bw:.0f} Hz"
        elif src_bw < 4200.0 and (vc_bw - src_bw) >= 600.0:
            _add_issue(
                model_improved,
                "bandwidth",
                "model_improved",
                f"高频明亮度提升（原声 {src_bw:.0f} Hz → 变声 {vc_bw:.0f} Hz）",
                vc_bw,
                src_bw,
            )

    # 3. Mid-high harmonic muddiness (mid_hnr_db / mid_hnr_p20_db)
    vc_hnr, src_hnr = _finite_float(vd.get("mid_hnr_db")), _finite_float(sd.get("mid_hnr_db"))
    vc_p20, src_p20 = _finite_float(vd.get("mid_hnr_p20_db")), _finite_float(sd.get("mid_hnr_p20_db"))
    vc_mean_mud = (vc_hnr is not None) and (vc_hnr < -1.5)
    vc_p20_mud = (vc_p20 is not None) and (vc_p20 < -5.5)
    vc_mud = vc_mean_mud or vc_p20_mud
    if vc_mud:
        # Check each triggered sub-metric independently against its matching source baseline.
        mean_inherited = vc_mean_mud and (src_hnr is not None) and (src_hnr < -1.5) and ((src_hnr - vc_hnr) <= 1.0)
        p20_inherited = vc_p20_mud and (src_p20 is not None) and (src_p20 < -5.5) and ((src_p20 - vc_p20) <= 1.0)
        mean_worsened = vc_mean_mud and (src_hnr is not None) and (src_hnr < -1.5) and ((src_hnr - vc_hnr) > 1.0)
        p20_worsened = vc_p20_mud and (src_p20 is not None) and (src_p20 < -5.5) and ((src_p20 - vc_p20) > 1.0)
        mean_ok = (not vc_mean_mud) or mean_inherited
        p20_ok = (not vc_p20_mud) or p20_inherited
        if mean_ok and p20_ok:
            inherited_matchers.append("中高频谐波发糊")
            if vc_mean_mud and vc_p20_mud:
                _add_issue(
                    source_inherited,
                    "mid_hnr",
                    "source_inherited",
                    f"中高频谐波发糊（原声中位数 {src_hnr:+.1f} dB / 第20百分位(P20) {src_p20:+.1f} dB → 变声 {vc_hnr:+.1f} dB / P20 {vc_p20:+.1f} dB）",
                    vc_hnr,
                    src_hnr,
                )
            elif vc_p20_mud:
                _add_issue(
                    source_inherited,
                    "mid_hnr",
                    "source_inherited",
                    f"中高频谐波发糊（原声第20百分位(P20)已为 {src_p20:+.1f} dB → 变声 {vc_p20:+.1f} dB）",
                    vc_p20,
                    src_p20,
                )
            else:
                _add_issue(
                    source_inherited,
                    "mid_hnr",
                    "source_inherited",
                    f"中高频谐波发糊（原声自带 {src_hnr:+.1f} dB → 变声 {vc_hnr:+.1f} dB）",
                    vc_hnr,
                    src_hnr,
                )
        elif mean_worsened and p20_worsened:
            worsened_notes["中高频谐波发糊"] = (
                f"原声中位数 {src_hnr:+.1f} dB / P20 {src_p20:+.1f} dB → 变声恶化至 {vc_hnr:+.1f} dB / P20 {vc_p20:+.1f} dB"
            )
        elif mean_worsened:
            worsened_notes["中高频谐波发糊"] = f"原声 {src_hnr:+.1f} dB → 变声恶化至 {vc_hnr:+.1f} dB"
        elif p20_worsened:
            worsened_notes["中高频谐波发糊"] = f"原声第20百分位(P20) {src_p20:+.1f} dB → 变声恶化至 {vc_p20:+.1f} dB"
    elif vc_hnr is not None and src_hnr is not None and src_hnr < -2.0 and (vc_hnr - src_hnr) >= 1.5:
        _add_issue(
            model_improved,
            "mid_hnr",
            "model_improved",
            f"中高频清晰度改善（谐噪比原声 {src_hnr:+.1f} dB → 变声 {vc_hnr:+.1f} dB）",
            vc_hnr,
            src_hnr,
        )

    # 4. Wet breathy smear
    wet_thr = 35.0 if is_singing else 10.0
    vc_wet, src_wet = _finite_float(vd.get("wet_smear_pct")), _finite_float(sd.get("wet_smear_pct"))
    vc_wsec = _finite_float(vd.get("wet_smear_sec")) or 0.0
    if vc_wet is not None and src_wet is not None:
        if vc_wet >= wet_thr and vc_wsec >= 0.40:
            if src_wet >= wet_thr and (vc_wet - src_wet) <= 6.0:
                inherited_matchers.append("湿糊气声")
                _add_issue(
                    source_inherited,
                    "wet_smear",
                    "source_inherited",
                    f"句首/换气湿糊气声（原声自带 {src_wet:.1f}% → 变声 {vc_wet:.1f}%）",
                    vc_wet,
                    src_wet,
                )
            elif src_wet >= wet_thr:
                worsened_notes["湿糊气声"] = f"原声 {src_wet:.1f}% → 变声加重至 {vc_wet:.1f}%"
        elif src_wet >= wet_thr + 8.0 and vc_wet < wet_thr:
            _add_issue(
                model_improved,
                "wet_smear",
                "model_improved",
                f"抑制了原声气声/痰音涂抹（原声 {src_wet:.1f}% → 变声 {vc_wet:.1f}%）",
                vc_wet,
                src_wet,
            )

    # 5. Peak 0 dBFS limiter
    peak_thr = -0.15 if is_singing else -0.5
    vc_pk, src_pk = _finite_float(vd.get("peak_db")), _finite_float(sd.get("peak_db"))
    if vc_pk is not None and src_pk is not None and vc_pk > peak_thr:
        if src_pk > peak_thr and (vc_pk - src_pk) <= 0.20:
            inherited_matchers.append("峰值逼近 0 dBFS")
            _add_issue(
                source_inherited,
                "peak_limit",
                "source_inherited",
                f"峰值逼近 0 dBFS（原声自带 {src_pk:.2f} dB → 变声 {vc_pk:.2f} dB）",
                vc_pk,
                src_pk,
            )

    # 6. Metallic / Vocoder buzz
    metal_thr = 65.0 if is_singing else 48.0
    buzz_thr = 50.0 if is_singing else 38.0
    vc_met, src_met = _finite_float(vd.get("metallic_harshness_index")), _finite_float(sd.get("metallic_harshness_index"))
    vc_buz, src_buz = _finite_float(vd.get("vocoder_buzz_index")), _finite_float(sd.get("vocoder_buzz_index"))
    if (vc_met is not None and vc_met >= metal_thr) or (vc_buz is not None and vc_buz >= buzz_thr):
        met_inh = (vc_met is None or vc_met < metal_thr) or (src_met is not None and src_met >= metal_thr - 4.0 and (vc_met - src_met) <= 8.0)
        buz_inh = (vc_buz is None or vc_buz < buzz_thr) or (src_buz is not None and src_buz >= buzz_thr - 4.0 and (vc_buz - src_buz) <= 8.0)
        if met_inh and buz_inh:
            inherited_matchers.append("机械金属感")
            _add_issue(
                source_inherited,
                "metallic",
                "source_inherited",
                f"高频尖刺/金属听感（原声自带金属 {src_met or 0:.1f} → 变声 {vc_met or 0:.1f}）",
                vc_met,
                src_met,
            )

    # 7. Clinical CPPS hoarseness (note: scoring.py already suppresses cpps diag when inherited, so record it clearly!)
    cpps_thr = 8.5 if is_singing else 9.5
    vc_cpps, src_cpps = _finite_float(vd.get("cpps_db")), _finite_float(sd.get("cpps_db"))
    if vc_cpps is not None and src_cpps is not None and vc_cpps > 0 and src_cpps > 0:
        if vc_cpps < cpps_thr and src_cpps < cpps_thr + 1.0 and (src_cpps - vc_cpps) <= 1.2:
            inherited_matchers.append("临床 CPPS")
            _add_issue(
                source_inherited,
                "cpps",
                "source_inherited",
                f"沙哑/气声偏重（原声自带 CPPS {src_cpps:.1f} dB → 变声 {vc_cpps:.1f} dB，属原声嗓音特质）",
                vc_cpps,
                src_cpps,
            )
        elif src_cpps < cpps_thr and (vc_cpps - src_cpps) >= 1.5:
            _add_issue(
                model_improved,
                "cpps",
                "model_improved",
                f"人声谐波周期性增强（CPPS 原声 {src_cpps:.1f} dB → 变声 {vc_cpps:.1f} dB）",
                vc_cpps,
                src_cpps,
            )

    # 8. Background noise (DNSMOS BAK)
    vc_bak = _finite_float(vm.get("dns_bak") if vm.get("dns_bak") is not None else vm.get("dnsmos_bak"))
    src_bak = _finite_float(sm.get("dns_bak") if sm.get("dns_bak") is not None else sm.get("dnsmos_bak"))
    if vc_bak is not None and src_bak is not None:
        bak_thr = 3.10 if is_singing else 3.45
        if vc_bak < bak_thr and src_bak < bak_thr + 0.15 and (src_bak - vc_bak) <= 0.25:
            inherited_matchers.append("背景噪声")
            inherited_matchers.append("DNSMOS")
            _add_issue(
                source_inherited,
                "dns_bak",
                "source_inherited",
                f"环境背景噪声（原声自带 BAK={src_bak:.2f} → 变声 BAK={vc_bak:.2f}）",
                vc_bak,
                src_bak,
            )
        elif src_bak < 3.20 and (vc_bak - src_bak) >= 0.45:
            _add_issue(
                model_improved,
                "dns_bak",
                "model_improved",
                f"背景降噪正向改善（DNSMOS_BAK 原声 {src_bak:.2f} → 变声 {vc_bak:.2f}）",
                vc_bak,
                src_bak,
            )

    # 9. NISQA coloration / discontinuity / noisiness
    for nk, thr, pat, lbl in (
        ("nisqa_col", 3.4, "NISQA_col", "人声发闷/频响偏扁"),
        ("nisqa_dis", 3.6, "NISQA_dis", "断续卡顿"),
        ("nisqa_noi", 3.5, "NISQA_noi", "背景噪声偏明显"),
    ):
        vv, sv = _finite_float(vm.get(nk)), _finite_float(sm.get(nk))
        if vv is not None and sv is not None:
            if vv < thr:
                if sv < thr + 0.15 and (sv - vv) <= 0.25:
                    inherited_matchers.append(pat)
                    _add_issue(
                        source_inherited,
                        nk,
                        "source_inherited",
                        f"{lbl}（原声自带 {nk}={sv:.2f} → 变声 {vv:.2f}）",
                        vv,
                        sv,
                    )
                elif sv < thr + 0.15:
                    worsened_notes[pat] = f"原声 {sv:.2f} → 变声恶化至 {vv:.2f}"
            elif sv < thr - 0.20 and (vv - sv) >= 0.45:
                _add_issue(
                    model_improved,
                    nk,
                    "model_improved",
                    f"{lbl}明显改善（{nk} 原声 {sv:.2f} → 变声 {vv:.2f}）",
                    vv,
                    sv,
                )

    # 10. Local naturalness dip (UTMOSv2 min / SingMOS min)
    for lk, thr, pat, lbl in (
        ("utmosv2_min", 2.0, "UTMOSv2 最低窗", "局部自然度骤降"),
        ("singmos_min", 2.0, "SingMOS", "局部歌声自然度骤降"),
    ):
        vv, sv = _finite_float(vm.get(lk)), _finite_float(sm.get(lk))
        if vv is not None and sv is not None and vv < thr:
            if sv < thr + 0.15 and (sv - vv) <= 0.25:
                inherited_matchers.append(pat)
                _add_issue(
                    source_inherited,
                    lk,
                    "source_inherited",
                    f"{lbl}（原声最低窗已为 {sv:.2f} → 变声 {vv:.2f}）",
                    vv,
                    sv,
                )
            elif sv < thr + 0.15:
                worsened_notes[pat] = f"原声最低窗 {sv:.2f} → 变声进一步掉至 {vv:.2f}"

    # 11. Pitch breaks / Clicks / Pumping
    vc_pgc, src_pgc = _finite_float(vd.get("pitch_glitch_count")), _finite_float(sd.get("pitch_glitch_count"))
    vc_pgp, src_pgp = _finite_float(vd.get("pitch_glitch_pct")), _finite_float(sd.get("pitch_glitch_pct"))
    vc_pg_trig = (vc_pgc is not None and vc_pgc >= 3) or (vc_pgp is not None and vc_pgp >= 2.5)
    src_pg_trig = (src_pgc is not None and src_pgc >= 3) or (src_pgp is not None and src_pgp >= 2.5)
    pg_cnt_ok = (vc_pgc - src_pgc) <= 1 if (vc_pgc is not None and src_pgc is not None) else (vc_pgc is None or vc_pgc < 3)
    pg_pct_ok = (vc_pgp - src_pgp) <= 1.0 if (vc_pgp is not None and src_pgp is not None) else (vc_pgp is None or vc_pgp < 2.5)
    if vc_pg_trig and src_pg_trig and pg_cnt_ok and pg_pct_ok:
        inherited_matchers.append("基频八度跳变")
        cnt_s = f"{int(src_pgc)} 处" if src_pgc is not None else ""
        pct_s = f"{src_pgp:.1f}%" if src_pgp is not None else ""
        vc_cnt_s = f"{int(vc_pgc)} 处" if vc_pgc is not None else ""
        vc_pct_s = f"{vc_pgp:.1f}%" if vc_pgp is not None else ""
        _add_issue(
            source_inherited,
            "pitch_glitch",
            "source_inherited",
            f"基频跳变/破音（原声自带 {cnt_s}{' ' if cnt_s and pct_s else ''}{pct_s} → 变声 {vc_cnt_s}{' ' if vc_cnt_s and vc_pct_s else ''}{vc_pct_s}）",
            vc_pgc if vc_pgc is not None else vc_pgp,
            src_pgc if src_pgc is not None else src_pgp,
        )
    vc_clk, src_clk = _finite_float(vd.get("chunk_click_count")), _finite_float(sd.get("chunk_click_count"))
    if vc_clk is not None and src_clk is not None and vc_clk >= 3 and src_clk >= 3 and (vc_clk - src_clk) <= 1:
        inherited_matchers.append("咔嗒爆音")
        _add_issue(
            source_inherited,
            "chunk_click",
            "source_inherited",
            f"咔嗒爆音（原声自带 {int(src_clk)} 处 → 变声 {int(vc_clk)} 处）",
            vc_clk,
            src_clk,
        )
    vc_pmp, src_pmp = _finite_float(vd.get("chunk_pumping_index")), _finite_float(sd.get("chunk_pumping_index"))
    if vc_pmp is not None and src_pmp is not None and vc_pmp >= 28.0 and src_pmp >= 28.0 and (vc_pmp - src_pmp) <= 5.0:
        inherited_matchers.append("流式分块抽搐")
        _add_issue(
            source_inherited,
            "chunk_pumping",
            "source_inherited",
            f"能量周期起伏（原声自带 {src_pmp:.1f} → 变声 {vc_pmp:.1f}）",
            vc_pmp,
            src_pmp,
        )

    # Classify remaining diagnostics: only baseline-verified acoustic issues enter model_issues;
    # engine failures, unmapped diagnostics, and alerts lacking source baseline metrics go to unattributed_or_unknown.
    for idx, diag_msg in enumerate(result.diagnostics or []):
        msg_s = str(diag_msg)
        if any(pat in msg_s for pat in inherited_matchers):
            continue
        if not _source_supports_diagnostic(msg_s, sd, sm, vd=vd, vm=vm, is_singing=is_singing):
            _add_issue(unattributed_or_unknown, f"unk_{idx}", "unattributed", msg_s)
            continue
        worsened_note = next((note for pat, note in worsened_notes.items() if pat in msg_s), None)
        cat = "model_worsened" if worsened_note else "model_introduced"
        final_msg = f"{msg_s}（{worsened_note}）" if worsened_note else msg_s
        _add_issue(model_issues, f"diag_{idx}", cat, final_msg)

    return {
        "has_source": True,
        "model_issues": model_issues,
        "source_inherited": source_inherited,
        "model_improved": model_improved,
        "unattributed_or_unknown": unattributed_or_unknown,
    }


def compute_scores(
    result: SampleEvalResult,
    cfg: dict,
    weights_override: Optional[Dict[str, float]] = None,
    source_ref: Optional[SampleEvalResult] = None,
    singing_weights_override: Optional[Dict[str, float]] = None,
) -> SampleEvalResult:
    """Dynamically compute normalized scores from all registered engine plugins + 4 capability groups."""
    from .engines import get_all_plugins
    from .i18n import resolve_speech_language

    plugins = get_all_plugins()
    m = result.raw_metrics
    sw = dict(cfg.get("sub_weights", {}))
    content_type = get_result_content_type(result, cfg)
    is_singing = content_type == "singing"
    eff_lang_score = resolve_speech_language(str((cfg.get("runtime", {}) if isinstance(cfg, dict) else {}).get("language", "auto")))
    if is_singing:
        # Singing domain emphasizes SingMOS-Pro inside G1 and Singing Pitch + ReDimNet2 inside G4
        _merge_singing_subweights(sw, cfg)
        lang_group = resolve_acoustic_lang_group(eff_lang_score)
    else:
        lang_group = _merge_language_subweights(sw, cfg, eff_lang_score)

    w = resolve_domain_weights(
        cfg,
        content_type,
        weights_override=weights_override,
        singing_weights_override=singing_weights_override,
    )

    # Effective per-sample cfg so plugin normalize_scores & check_diagnostics use this sample's domain
    rt_orig = cfg.get("runtime", {}) if isinstance(cfg, dict) else {}
    if str(rt_orig.get("content_type", "speech")).strip().lower() == content_type:
        eff_cfg = cfg
    else:
        eff_cfg = dict(cfg) if isinstance(cfg, dict) else {}
        eff_rt = dict(rt_orig) if isinstance(rt_orig, dict) else {}
        eff_rt["content_type"] = content_type
        eff_cfg["runtime"] = eff_rt

    # 1. Ask every registered engine plugin to normalize its own score column(s)
    eng_scores: Dict[str, Optional[float]] = {}
    group_parts: Dict[str, List[Tuple[float, Optional[float]]]] = {
        "naturalness": [],
        "acoustic": [],
        "intelligibility": [],
        "stability": [],
    }
    group_engine_names: Dict[str, List[str]] = {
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
    wet_diag_thr = 35.0 if is_singing else 10.0
    if wet_pct is not None and float(wet_pct) >= wet_diag_thr and float(wet_sec or 0.0) >= 0.40:
        diags.append(
            f"句首/换气处存在湿糊气声/痰音涂抹 ({float(wet_sec):.2f}s · 占发声 {float(wet_pct):.1f}%，建议收紧 UV/V 门控与吸气抑制)"
        )

    if (not is_singing) and m.get("utmosv2_min") is not None and float(m["utmosv2_min"]) < 2.0:
        diags.append(
            f"局部自然度严重崩坏 (UTMOSv2 最低窗 {float(m['utmosv2_min']):.2f}，存在明显电音或咬字含糊段落)"
        )
    peak_chk = result.dsp.get("peak_db")
    peak_diag_thr = -0.15 if is_singing else -0.5
    if not result.is_source and peak_chk is not None and float(peak_chk) > peak_diag_thr:
        diags.append("峰值逼近 0 dBFS 硬限幅临界，易产生毛刺与削波听感")

    metal_idx = result.dsp.get("metallic_harshness_index")
    buzz_idx = result.dsp.get("vocoder_buzz_index")
    metal_thr = 65.0 if is_singing else 48.0
    buzz_thr = 50.0 if is_singing else 38.0
    if not result.is_source and ((metal_idx is not None and float(metal_idx) >= metal_thr) or (buzz_idx is not None and float(buzz_idx) >= buzz_thr)):
        diags.append(
            f"检测到机械金属感/电音嗡鸣 (金属指数 {float(metal_idx or 0):.1f} · 嗡鸣 {float(buzz_idx or 0):.1f}/100)"
        )

    pg_cnt = result.dsp.get("pitch_glitch_count")
    pg_pct = result.dsp.get("pitch_glitch_pct")
    if (not is_singing) and (not result.is_source) and ((pg_pct is not None and float(pg_pct) >= 2.5) or (pg_cnt is not None and int(pg_cnt) >= 3)):
        diags.append(
            f"检测到明显基频八度跳变/破音 (共 {int(pg_cnt or 0)} 处 · 占发声帧 {float(pg_pct or 0):.1f}%)"
        )

    f_issue = result.dsp.get("formant_issue")
    if (not is_singing) and (not result.is_source) and f_issue == "pitch_only_shift":
        diags.append(
            f"跨性别变声共振峰未跟随基频上移 (F0 {float(result.dsp.get('f0_median_hz') or 0):.0f} Hz, 失配 {float(result.dsp.get('formant_f0_mismatch') or 0):+.2f}，易呈花栗鼠或掐嗓感)"
        )
    elif (not is_singing) and (not result.is_source) and f_issue == "formant_over_shifted":
        diags.append(
            f"共振峰过度上拉导致尖锐失真 (失配 {float(result.dsp.get('formant_f0_mismatch') or 0):+.2f})"
        )
    elif (not is_singing) and (not result.is_source) and f_issue == "male_chest_leak":
        diags.append(
            f"高音女声下残留男声胸腔低频底噪 (80–170 Hz 占 {float(result.dsp.get('chest_leak_pct') or 0):.1f}%)"
        )

    clk_cnt = result.dsp.get("chunk_click_count")
    if not result.is_source and clk_cnt is not None and int(clk_cnt) >= 3:
        diags.append(f"检测到流式分块拼接咔嗒爆音 (共 {int(clk_cnt)} 处)")

    pump_idx = result.dsp.get("chunk_pumping_index")
    if not result.is_source and pump_idx is not None and float(pump_idx) >= 28.0:
        diags.append(f"[流式分块抽搐] 8-35Hz 分块泵浦指数偏高 ({float(pump_idx):.1f})，请排查实时推理窗长/重叠平滑")

    if not result.is_source and (result.dsp.get("vad_onset_clip_risk") or result.dsp.get("vad_tail_clip_risk")):
        diags.append("存在 VAD 门限切头/截尾突变风险，检查起音与尾音保留窗口")

    sing_bgm_flag = bool(m.get("singing_bgm_suspected") or result.dsp.get("singing_bgm_suspected"))
    cpps_raw = result.dsp.get("cpps_db")
    cpps_thr_pre = 8.5 if is_singing else 9.5
    src_cpps_ref = (
        (source_ref.dsp or {}).get("cpps_db")
        if (source_ref is not None and not result.is_source)
        else None
    )
    cpps_inherited = (
        src_cpps_ref is not None
        and cpps_raw is not None
        and math.isfinite(float(src_cpps_ref))
        and math.isfinite(float(cpps_raw))
        and float(src_cpps_ref) > 0.0
        and float(src_cpps_ref) < (cpps_thr_pre + 1.0)
        and (float(src_cpps_ref) - float(cpps_raw)) <= 1.2
    )
    cpps_low_flag = (
        not result.is_source
        and not (is_singing and sing_bgm_flag)
        and cpps_raw is not None
        and math.isfinite(float(cpps_raw))
        and 0.0 < float(cpps_raw) < cpps_thr_pre
        and not cpps_inherited
    )
    if cpps_low_flag:
        diags.append(
            f"人声谐波周期性偏弱/沙哑气声偏重 (临床 CPPS {float(cpps_raw):.1f} dB < {cpps_thr_pre:.1f} dB，建议排查声码器周期激励与清浊音门控)"
        )

    for plugin in plugins:
        col_vals = plugin.normalize_scores(result, eff_cfg)
        for col in plugin.spec.score_columns:
            raw_val = col_vals.get(col.key)
            val: Optional[float] = None
            if raw_val is not None:
                try:
                    fv = float(raw_val)
                    if math.isfinite(fv):
                        val = round(_clip(fv), 4)
                except (TypeError, ValueError):
                    val = None
            eng_scores[col.key] = val
            METRIC_TOOLTIPS.setdefault(col.header, col.tooltip)
            sub_w = float(sw.get(col.sub_weight_key, col.default_sub_weight))
            if col.group in group_parts:
                group_parts[col.group].append((sub_w, val))
                group_engine_names[col.group].append(col.key)
        try:
            diags.extend(plugin.check_diagnostics(result, cfg=eff_cfg))
        except TypeError:
            diags.extend(plugin.check_diagnostics(result))

    result.engine_scores = eng_scores

    # 2. Aggregate 4 capability groups dynamically (with Robust Consensus Fusion for G1/G2)
    ra_cfg = cfg.get("rank_alignment", {}) if isinstance(cfg, dict) else {}
    ra_enabled = bool(ra_cfg.get("enabled", True))
    out_thr = float(ra_cfg.get("outlier_dampen_threshold", 0.85))
    peer_spr = float(ra_cfg.get("outlier_peer_spread", 0.45))
    out_scale = float(ra_cfg.get("outlier_weight_scale", 0.35))
    coinc_max = max(0.0, float(ra_cfg.get("coincidence_max_penalty", 0.35)))

    # Pre-check DSP defect detectors so corroborated downward drops in primary engines are never dampened away
    mud_thresh_pre = -1.0 if is_singing else 0.5
    wet_thresh_pre = 35.0 if is_singing else 20.0
    hf_glitch_val = result.dsp.get("hf_glitch_per_10s")
    peak_pre = result.dsp.get("peak_db")
    clip_pre = result.dsp.get("clip_pct")
    dsp_hits_pre: List[str] = []
    dsp_sevs_pre: List[float] = []
    if metal_idx is not None and float(metal_idx) >= metal_thr:
        dsp_hits_pre.append("metallic")
        dsp_sevs_pre.append(min(1.0, max(0.45, (float(metal_idx) - metal_thr + 10.0) / 40.0)))
    if buzz_idx is not None and float(buzz_idx) >= buzz_thr:
        dsp_hits_pre.append("buzz")
        dsp_sevs_pre.append(min(1.0, max(0.45, (float(buzz_idx) - buzz_thr + 10.0) / 40.0)))
    if clk_cnt is not None and int(clk_cnt) >= 3:
        dsp_hits_pre.append("click")
        dsp_sevs_pre.append(min(1.0, max(0.45, (int(clk_cnt) - 1) / 6.0)))
    if wet_pct is not None and float(wet_pct) > wet_thresh_pre:
        dsp_hits_pre.append("wet_smear")
        dsp_sevs_pre.append(min(1.0, max(0.45, (float(wet_pct) - wet_thresh_pre + 5.0) / 35.0)))
    if (not is_singing) and ((pg_pct is not None and float(pg_pct) >= 2.5) or (pg_cnt is not None and int(pg_cnt) >= 3)):
        dsp_hits_pre.append("octave_jump")
        dsp_sevs_pre.append(min(1.0, max(0.45, max(float(pg_pct or 0.0) / 8.0, int(pg_cnt or 0) / 6.0))))
    if pump_idx is not None and float(pump_idx) >= 28.0:
        dsp_hits_pre.append("chunk_pumping")
        dsp_sevs_pre.append(min(1.0, max(0.45, (float(pump_idx) - 20.0) / 30.0)))
    if (not is_singing) and hf_glitch_val is not None and float(hf_glitch_val) >= 18.0:
        dsp_hits_pre.append("hf_glitch")
        dsp_sevs_pre.append(min(1.0, max(0.45, float(hf_glitch_val) / 35.0)))
    if (not is_singing) and ((peak_pre is not None and float(peak_pre) >= -0.30) or (clip_pre is not None and float(clip_pre) >= 0.50)):
        dsp_hits_pre.append("clip_peak")
        dsp_sevs_pre.append(min(1.0, max(0.45, max((float(peak_pre or -1.0) + 0.35) / 0.35, float(clip_pre or 0.0) / 2.0))))

    if cpps_low_flag:
        dsp_hits_pre.append("cpps_hoarse")
        dsp_sevs_pre.append(min(1.0, max(0.45, (cpps_thr_pre - float(cpps_raw)) / 4.0)))

    dsp_corroborated = (not result.is_source) and (
        bool(dsp_hits_pre)
        or (bw98 is not None and 0 < float(bw98) < 5200.0)
        or (mid_hnr is not None and float(mid_hnr) < mud_thresh_pre)
    )
    exempt_downward = (
        {"utmos", "scoreq", "distillmos", "singmos", "nisqa", "dnsmos", "dnsmos_pro", "squim"}
        if dsp_corroborated
        else None
    )

    # On non-English speech, prevent English-trained MOS models (utmos + scoreq) from ganging up
    # to dampen cross-lingual DistillMOS / Chinese VoiceJudge as "outliers"
    g1_exempt_all = {"distillmos", "voicejudge"} if ((not is_singing) and lang_group != "en") else None

    if ra_enabled:
        g1, g1_spread, g1_outliers = _robust_weighted_avg_with_diag(
            group_parts["naturalness"],
            outlier_dampen_threshold=out_thr,
            outlier_peer_spread=peer_spr,
            outlier_weight_scale=out_scale,
            engine_names=group_engine_names["naturalness"],
            exempt_downward_names=exempt_downward,
            exempt_all_names=g1_exempt_all,
        )
        g2, g2_spread, g2_outliers = _robust_weighted_avg_with_diag(
            group_parts["acoustic"],
            outlier_dampen_threshold=out_thr,
            outlier_peer_spread=peer_spr,
            outlier_weight_scale=out_scale,
            engine_names=group_engine_names["acoustic"],
            exempt_downward_names=exempt_downward,
        )
    else:
        g1 = _weighted_avg(group_parts["naturalness"])
        g2 = _weighted_avg(group_parts["acoustic"])
        g1_spread, g2_spread = 0.0, 0.0
        g1_outliers, g2_outliers = [], []

    # Solo VoiceJudge fallback: when NO weighted G1 engine is active, use VoiceJudge reference score
    # so standalone VoiceJudge GUI runs produce a clean valid score without altering weighted ensembles.
    if g1 is None and eng_scores.get("voicejudge") is not None:
        g1 = float(eng_scores["voicejudge"])

    # G3 intelligibility: unify ASR accuracy (0.60) with acoustic vocal clarity SIG/STOI/MidHNR (0.40)
    asr_g3 = _weighted_avg(group_parts["intelligibility"])
    if (
        asr_g3 is None
        and result.is_source
        and bool((result.asr_text or "").strip())
        and m.get("asr_cer") is None
        and m.get("whisper_err") is None
        and m.get("qwen3_asr_err") is None
    ):
        asr_g3 = 5.0

    sig_raw = m.get("dns_sig") if m.get("dns_sig") is not None else m.get("dnsmos_sig")
    sig_5 = _clip(float(sig_raw)) if (sig_raw is not None and math.isfinite(float(sig_raw))) else None
    stoi_raw = m.get("squim_stoi")
    stoi_5 = _scale_to_5(float(stoi_raw), 0.55, 1.0) if (stoi_raw is not None and math.isfinite(float(stoi_raw))) else None
    midhnr_5 = _scale_to_5(float(mid_hnr), -3.0, 4.0) if (mid_hnr is not None and math.isfinite(float(mid_hnr))) else None
    cpps_5 = (
        _scale_to_5(float(cpps_raw), 6.5, 14.5)
        if (cpps_raw is not None and math.isfinite(float(cpps_raw)) and float(cpps_raw) > 0.0)
        else None
    )
    if cpps_5 is not None:
        ac_clarity = _weighted_avg([(0.35, sig_5), (0.30, stoi_5), (0.20, midhnr_5), (0.15, cpps_5)])
    else:
        ac_clarity = _weighted_avg([(0.40, sig_5), (0.35, stoi_5), (0.25, midhnr_5)])
    if asr_g3 is not None and ac_clarity is not None:
        g3_asr_w = 0.35 if is_singing else 0.60
        g3 = _weighted_avg([(g3_asr_w, asr_g3), (1.0 - g3_asr_w, ac_clarity)])
    else:
        g3 = asr_g3 if asr_g3 is not None else ac_clarity

    cer_val = m.get("asr_cer")
    werr_val = m.get("whisper_err")
    qerr_val = m.get("qwen3_asr_err")
    asr_err_thresh = 0.25 if is_singing else 0.05
    high_err = (
        (cer_val is not None and float(cer_val) >= asr_err_thresh)
        or (werr_val is not None and float(werr_val) >= asr_err_thresh)
        or (qerr_val is not None and float(qerr_val) >= asr_err_thresh)
    )
    if high_err and asr_g3 is not None and g3 is not None:
        g3 = round(min(float(g3), float(asr_g3) + (0.55 if is_singing else 0.25)), 4)

    # G4 stability: combine campp + wavlm_sv + prosody + emotion (+ sing_pitch when singing) dynamically
    g4 = _weighted_avg(group_parts["stability"])

    # Anti-inflation guards: penalize HF bandwidth cutoff, muddy 0.7-3.5kHz harmonics, low-end boom, wet smear,
    # plus non-source F0 accent drift (relaxed in singing), background noise/glitch bursts, 0dBFS limiter stress, & local dip breakdown.
    pen_cfg = cfg.get("penalties", {}) if isinstance(cfg, dict) else {}
    pen_enabled = bool(pen_cfg.get("enabled", True))
    g1_max_pen = max(0.0, float(pen_cfg.get("g1_max_pen", 1.25)))
    g2_max_pen = max(0.0, float(pen_cfg.get("g2_max_pen", 1.25)))
    g4_max_pen = max(0.0, float(pen_cfg.get("g4_max_pen", 0.90)))

    low_pct = result.dsp.get("band_low_60_300_pct")
    f0_med_dsp = result.dsp.get("f0_median_hz")
    low_delta_vs_ref = result.dsp.get("low_freq_delta_vs_ref_pct")
    if low_delta_vs_ref is None and source_ref is not None and not result.is_source:
        src_low_ref = (source_ref.dsp or {}).get("band_low_60_300_pct")
        if low_pct is not None and src_low_ref is not None and float(src_low_ref) > 0.0:
            low_delta_vs_ref = round(float(low_pct) - float(src_low_ref), 2)
            result.dsp["low_freq_delta_vs_ref_pct"] = low_delta_vs_ref

    bw_pen = (
        min(0.55, (5200.0 - float(bw98)) / 2200.0 * 0.55)
        if (bw98 is not None and 0 < float(bw98) < 5200.0)
        else 0.0
    )
    mud_thresh = -1.0 if is_singing else 0.5
    mud_pen = (
        min(0.45, (mud_thresh - float(mid_hnr)) * 0.14)
        if (mid_hnr is not None and float(mid_hnr) < mud_thresh)
        else 0.0
    )
    wet_thresh = 35.0 if is_singing else 20.0
    wet_pen = (
        min(0.30, (float(wet_pct) - wet_thresh) * 0.005)
        if (wet_pct is not None and float(wet_pct) > wet_thresh)
        else 0.0
    )
    # Refined boom_pen: avoid falsely penalizing clean, resonant deep male voices or source-inherited warmth
    src_low_ref = (source_ref.dsp or {}).get("band_low_60_300_pct") if (source_ref is not None and not result.is_source) else None
    boom_cond_muddy = mid_hnr is not None and float(mid_hnr) < 0.0
    boom_cond_pitch = f0_med_dsp is not None and float(f0_med_dsp) > 145.0
    boom_cond_delta = low_delta_vs_ref is not None and float(low_delta_vs_ref) >= 18.0
    source_inherited_warm = (
        src_low_ref is not None
        and low_delta_vs_ref is not None
        and float(low_delta_vs_ref) <= 2.0
        and (mid_hnr is None or float(mid_hnr) >= 0.0)
    )
    boom_triggered = (
        low_pct is not None
        and float(low_pct) > 58.0
        and not source_inherited_warm
        and (boom_cond_muddy or boom_cond_pitch or boom_cond_delta)
    )
    boom_pen = (
        min(0.25, (float(low_pct) - 58.0) * 0.015)
        if boom_triggered
        else 0.0
    )

    f0_c = m.get("prosody_f0_corr")
    f0_pen = (
        min(0.40, (0.42 - float(f0_c)) * 2.2)
        if (not is_singing and not result.is_source and f0_c is not None and float(f0_c) < 0.42)
        else 0.0
    )
    dns_bak = m.get("dns_bak") if m.get("dns_bak") is not None else m.get("dnsmos_bak")
    src_dns_bak = (
        (source_ref.raw_metrics or {}).get("dns_bak") or (source_ref.raw_metrics or {}).get("dnsmos_bak")
        if (source_ref is not None and not result.is_source)
        else None
    )
    if not result.is_source and dns_bak is not None:
        dv = float(dns_bak)
        if is_singing and sing_bgm_flag:
            # Do not double-penalize accompaniment/BGM as microphone background noise (pre-check banner warns user)
            bak_pen = 0.0
        elif is_singing:
            if src_dns_bak is not None and float(src_dns_bak) > 0.0:
                deg = float(src_dns_bak) - dv
                bak_pen = min(0.18, max((deg - 0.45) * 0.65 if deg > 0.45 else 0.0, (3.10 - dv) * 0.55 if dv < 3.10 else 0.0))
            else:
                bak_pen = min(0.18, (3.10 - dv) * 0.55) if dv < 3.10 else 0.0
        elif src_dns_bak is not None and float(src_dns_bak) > 0.0:
            deg = float(src_dns_bak) - dv
            bak_pen = min(0.35, max((deg - 0.25) * 1.1 if deg > 0.25 else 0.0, (3.45 - dv) * 1.1 if dv < 3.45 else 0.0))
        else:
            bak_pen = min(0.35, (4.05 - dv) * 1.1) if dv < 4.05 else 0.0
    else:
        bak_pen = 0.0
    src_dsp_ref = (source_ref.dsp or {}) if (source_ref is not None and not result.is_source) else {}
    peak_db = result.dsp.get("peak_db")
    src_peak_db = _finite_float(src_dsp_ref.get("peak_db"))
    peak_pen_thr = -0.15 if is_singing else -0.8
    peak_inherited = (
        src_peak_db is not None
        and peak_db is not None
        and src_peak_db > peak_pen_thr
        and (float(peak_db) - src_peak_db) <= 0.15
    )
    peak_pen = (
        min(0.18, (float(peak_db) - peak_pen_thr) * 0.25)
        if (not result.is_source and not peak_inherited and peak_db is not None and float(peak_db) > peak_pen_thr)
        else 0.0
    )
    # Direct digital hard-clipping distortion penalty (square-wave crackle hurts both G1 & G2)
    clip_pct_v = result.dsp.get("clip_pct")
    src_clip_pct = _finite_float(src_dsp_ref.get("clip_pct"))
    clip_inherited = (
        src_clip_pct is not None
        and clip_pct_v is not None
        and math.isfinite(float(clip_pct_v))
        and src_clip_pct > 0.25
        and (float(clip_pct_v) - src_clip_pct) <= 0.15
    )
    clip_pen = (
        min(0.35, (float(clip_pct_v) - 0.25) * 0.14)
        if (not result.is_source and not clip_inherited and clip_pct_v is not None and math.isfinite(float(clip_pct_v)) and float(clip_pct_v) > 0.25)
        else 0.0
    )
    # Direct rhythmic streaming chunk-pumping penalty (8-35 Hz stutter audible even when 4s neural mean stays mid-high)
    src_pump_idx = _finite_float(src_dsp_ref.get("chunk_pumping_index"))
    pump_inherited = (
        src_pump_idx is not None
        and pump_idx is not None
        and math.isfinite(float(pump_idx))
        and src_pump_idx >= 28.0
        and (float(pump_idx) - src_pump_idx) <= 5.0
    )
    pump_pen = (
        min(0.28, (float(pump_idx) - 28.0) / 42.0 * 0.28)
        if (not result.is_source and not pump_inherited and pump_idx is not None and math.isfinite(float(pump_idx)) and float(pump_idx) >= 28.0)
        else 0.0
    )
    # Clinical CPPS hoarseness / vocoder periodicity collapse penalty (protects naturally breathy source speakers)
    cpps_pen = (
        min(0.32, (cpps_thr_pre - float(cpps_raw)) * 0.08)
        if cpps_low_flag
        else 0.0
    )
    # Abrupt VAD onset/tail syllable truncation & severe edge non-speech leak penalty
    edge_pen = 0.0
    if not result.is_source:
        if result.dsp.get("vad_onset_clip_risk"):
            edge_pen += 0.07
        if result.dsp.get("vad_tail_clip_risk"):
            edge_pen += 0.07
        head_pk = result.dsp.get("head_noise_peak_db")
        tail_pk = result.dsp.get("tail_noise_peak_db")
        if (
            (float(result.dsp.get("head_lead_sec") or 0.0) >= 0.25 and head_pk is not None and float(head_pk) > -36.0)
            or (float(result.dsp.get("tail_trail_sec") or 0.0) >= 0.20 and tail_pk is not None and float(tail_pk) > -36.0)
        ):
            edge_pen += 0.06
        edge_pen = min(0.16, edge_pen)

    # Cross-engine worst-window local collapse guard (works across all presets even when UTMOSv2 is off,
    # while ignoring uncorroborated single-engine outliers already dampened by Robust Consensus Fusion)
    g1_out_set = set(g1_outliers)
    u_min = m.get("utmosv2_min")
    s_min = m.get("scoreq_min")
    d_min = m.get("distillmos_min")
    local_pens: List[float] = []
    if not is_singing and not result.is_source:
        if "utmos" not in g1_out_set and u_min is not None and math.isfinite(float(u_min)) and float(u_min) < 1.50:
            local_pens.append(min(0.30, (1.50 - float(u_min)) * 0.40))
        if "scoreq" not in g1_out_set and s_min is not None and math.isfinite(float(s_min)) and float(s_min) < 1.75:
            local_pens.append(min(0.28, (1.75 - float(s_min)) * 0.35))
        if "distillmos" not in g1_out_set and d_min is not None and math.isfinite(float(d_min)) and float(d_min) < 1.85:
            local_pens.append(min(0.26, (1.85 - float(d_min)) * 0.32))
    local_pen = max(local_pens, default=0.0)

    # Singing-specific intonation & vocal crack guard
    sing_pen = 0.0
    if is_singing and not result.is_source:
        s_rmse = m.get("sing_f0_rmse_st")
        s_rpa = m.get("sing_rpa_50c")
        s_brk = m.get("sing_break_pct")
        s_mos_min = m.get("singmos_min")
        if s_rmse is not None and float(s_rmse) > 1.0:
            sing_pen += min(0.55, (float(s_rmse) - 1.0) * 0.28)
        if s_rpa is not None and float(s_rpa) < 68.0:
            sing_pen += min(0.45, (68.0 - float(s_rpa)) * 0.015)
        if s_brk is not None and float(s_brk) > 3.5:
            sing_pen += min(0.40, (float(s_brk) - 3.5) * 0.05)
        if s_mos_min is not None and float(s_mos_min) < 2.0:
            sing_pen += min(0.35, (2.0 - float(s_mos_min)) * 0.35)

    # Perceptual veto penalty for #1 human-veto artifacts (relaxed in singing to protect Singer's Formant harmonics;
    # when source already carries metallic/buzz artifacts, only penalize worsening above source)
    metal_pen = 0.0
    if not result.is_source:
        m_scale = 0.60 if is_singing else 1.0
        src_metal = _finite_float(src_dsp_ref.get("metallic_harshness_index"))
        src_buzz = _finite_float(src_dsp_ref.get("vocoder_buzz_index"))
        eff_metal_base = max(metal_thr, src_metal) if (src_metal is not None and src_metal >= metal_thr - 4.0) else metal_thr
        eff_buzz_base = max(buzz_thr, src_buzz) if (src_buzz is not None and src_buzz >= buzz_thr - 4.0) else buzz_thr
        if metal_idx is not None and float(metal_idx) >= eff_metal_base:
            metal_pen += min(0.50 * m_scale, (float(metal_idx) - eff_metal_base) / max(1.0, 100.0 - metal_thr) * 0.50 * m_scale)
        if buzz_idx is not None and float(buzz_idx) >= eff_buzz_base:
            metal_pen += min(0.60 * m_scale, (float(buzz_idx) - eff_buzz_base) / max(1.0, 100.0 - buzz_thr) * 0.60 * m_scale)
    # Match diagnostic contract (pg_pct > 2.5 or pg_cnt >= 3); exempt 650Hz-capped speech YIN breaks in singing mode
    src_pg_cnt = _finite_float(src_dsp_ref.get("pitch_glitch_count"))
    pg_inherited = (
        src_pg_cnt is not None
        and pg_cnt is not None
        and src_pg_cnt >= 3
        and (int(pg_cnt) - int(src_pg_cnt)) <= 1
    )
    pg_pct_pen = (float(pg_pct) - 2.5) * 0.06 if (pg_pct is not None and float(pg_pct) > 2.5) else 0.0
    pg_cnt_pen = max(0, int(pg_cnt) - 2) * 0.05 if (pg_cnt is not None and int(pg_cnt) >= 3) else 0.0
    pitch_break_pen = (
        min(0.40, max(pg_pct_pen, pg_cnt_pen))
        if (not is_singing and not result.is_source and not pg_inherited and (pg_pct_pen > 0.0 or pg_cnt_pen > 0.0))
        else 0.0
    )
    formant_pen = (
        0.22
        if (not is_singing and not result.is_source and f_issue in ("pitch_only_shift", "formant_over_shifted", "male_chest_leak"))
        else 0.0
    )
    src_clk_cnt = _finite_float(src_dsp_ref.get("chunk_click_count"))
    clk_inherited = (
        src_clk_cnt is not None
        and clk_cnt is not None
        and src_clk_cnt >= 3
        and (int(clk_cnt) - int(src_clk_cnt)) <= 1
    )
    click_pen = (
        min(0.30, max(0, int(clk_cnt) - 2) * 0.05)
        if (not result.is_source and not clk_inherited and clk_cnt is not None and int(clk_cnt) >= 3)
        else 0.0
    )

    # Worst-Window Salience & Cross-Signal Coincidence Guard:
    # When BOTH neural tail signals AND DSP artifact detectors flag severe localized defects simultaneously,
    # apply a bounded coincidence penalty so brief ear-grating glitches dominate rankings like Peak-End perception.
    tail_pairs = (
        [("singmos", "singmos_mos", ("singmos_min", "singmos_p20"))]
        if is_singing
        else [
            ("utmos", "utmosv2_mos", ("utmosv2_min", "utmosv2_p20")),
            ("scoreq", "scoreq_mos", ("scoreq_min", "scoreq_p20")),
            ("distillmos", "distillmos_mos", ("distillmos_min", "distillmos_p20")),
        ]
    )
    tail_drops: List[float] = []
    for eng_k, mean_k, tail_ks in tail_pairs:
        if eng_k in g1_out_set:
            continue
        mv = m.get(mean_k)
        if mv is None or not math.isfinite(float(mv)):
            continue
        t_vals = [float(m[tk]) for tk in tail_ks if m.get(tk) is not None and math.isfinite(float(m[tk]))]
        if t_vals:
            tail_drops.append(max(0.0, float(mv) - min(t_vals)))
    salience_tail_drop = round(max(tail_drops, default=0.0), 4)

    tail_sevs: List[float] = []
    if is_singing:
        sm_min = m.get("singmos_min")
        sm_p20 = m.get("singmos_p20")
        if sm_min is not None and float(sm_min) < 2.05:
            tail_sevs.append(min(1.0, max(0.35, (2.10 - float(sm_min)) / 0.85)))
        if sm_p20 is not None and float(sm_p20) < 2.20:
            tail_sevs.append(min(1.0, max(0.35, (2.25 - float(sm_p20)) / 0.85)))
    else:
        u_p20 = m.get("utmosv2_p20")
        s_p20 = m.get("scoreq_p20")
        d_p20 = m.get("distillmos_p20")
        trusted_tails: List[Any] = []
        if "utmos" not in g1_out_set:
            trusted_tails.extend((u_min, u_p20))
            if u_min is not None and math.isfinite(float(u_min)) and float(u_min) < 2.00:
                tail_sevs.append(min(1.0, max(0.35, (2.05 - float(u_min)) / 0.85)))
            if u_p20 is not None and math.isfinite(float(u_p20)) and float(u_p20) < 2.15:
                tail_sevs.append(min(1.0, max(0.35, (2.25 - float(u_p20)) / 0.85)))
        if "scoreq" not in g1_out_set:
            trusted_tails.extend((s_min, s_p20))
            if s_min is not None and math.isfinite(float(s_min)) and float(s_min) < 1.95:
                tail_sevs.append(min(1.0, max(0.35, (2.00 - float(s_min)) / 0.85)))
            if s_p20 is not None and math.isfinite(float(s_p20)) and float(s_p20) < 2.35:
                tail_sevs.append(min(1.0, max(0.35, (2.45 - float(s_p20)) / 0.85)))
        if "distillmos" not in g1_out_set:
            trusted_tails.extend((d_min, d_p20))
            if d_min is not None and math.isfinite(float(d_min)) and float(d_min) < 2.05:
                tail_sevs.append(min(1.0, max(0.35, (2.10 - float(d_min)) / 0.85)))
            if d_p20 is not None and math.isfinite(float(d_p20)) and float(d_p20) < 2.25:
                tail_sevs.append(min(1.0, max(0.35, (2.35 - float(d_p20)) / 0.85)))
        low_tail_present = any(
            v is not None and math.isfinite(float(v)) and float(v) < 2.65
            for v in trusted_tails
        )
        if salience_tail_drop >= 0.75 and low_tail_present:
            tail_sevs.append(min(1.0, max(0.40, (salience_tail_drop - 0.55) / 1.25)))
    tail_sev = max(tail_sevs, default=0.0)

    dsp_hits = dsp_hits_pre
    dsp_sevs = dsp_sevs_pre

    if ra_enabled and (not result.is_source) and tail_sev > 0.0 and dsp_hits and coinc_max > 0.0:
        multi_bonus = min(0.15, 0.07 * max(0, len(dsp_hits) - 1))
        coinc_factor = min(1.0, 0.55 * tail_sev + 0.45 * max(dsp_sevs) + multi_bonus)
        coincidence_penalty = round(min(coinc_max, coinc_max * coinc_factor), 4)
    else:
        coincidence_penalty = 0.0

    # Prevent double-counting mild local UTMOS tail dips while retaining group-level catastrophic veto (< 1.50)
    utmos_already_tail = (
        eng_scores.get("utmos") is not None
        and u_min is not None
        and float(u_min) < 1.60
    )
    g1_local_eff = (0.50 * local_pen) if (not utmos_already_tail or (u_min is not None and float(u_min) < 1.50)) else 0.0
    g1_pen_raw = (
        0.45 * (mud_pen + wet_pen)
        + 0.30 * bw_pen
        + f0_pen
        + g1_local_eff
        + 0.35 * sing_pen
        + metal_pen
        + 0.55 * pitch_break_pen
        + formant_pen
        + 0.70 * cpps_pen
        + 0.65 * pump_pen
        + 0.60 * clip_pen
        + 0.50 * edge_pen
        + coincidence_penalty
    )
    g2_pen_raw = (
        bw_pen
        + 0.85 * (mud_pen + wet_pen)
        + boom_pen
        + bak_pen
        + peak_pen
        + local_pen
        + 0.45 * metal_pen
        + click_pen
        + 0.55 * cpps_pen
        + 0.85 * pump_pen
        + 0.90 * clip_pen
        + edge_pen
        + 0.85 * coincidence_penalty
    )
    g4_pen_raw = sing_pen + 0.70 * pitch_break_pen + 0.80 * formant_pen

    if pen_enabled:
        g1_pen = min(g1_pen_raw, g1_max_pen)
        g2_pen = min(g2_pen_raw, g2_max_pen)
        g4_pen = min(g4_pen_raw, g4_max_pen)
        eff_coincidence_pen = coincidence_penalty
    else:
        g1_pen = 0.0
        g2_pen = 0.0
        g4_pen = 0.0
        eff_coincidence_pen = 0.0

    result.raw_metrics["rank_diagnostics"] = {
        "consensus_spread": round(max(g1_spread, g2_spread), 4),
        "g1_spread": g1_spread,
        "g2_spread": g2_spread,
        "outlier_engines": sorted(set(g1_outliers + g2_outliers)),
        "coincidence_penalty": round(eff_coincidence_pen, 4),
        "coincidence_triggers": list(dsp_hits) if eff_coincidence_pen > 0.0 else [],
        "salience_tail_drop": salience_tail_drop,
    }

    result.dsp["penalty_breakdown"] = {
        "enabled": pen_enabled,
        "bw_pen": round(bw_pen, 4),
        "mud_pen": round(mud_pen, 4),
        "wet_pen": round(wet_pen, 4),
        "boom_pen": round(boom_pen, 4),
        "f0_pen": round(f0_pen, 4),
        "bak_pen": round(bak_pen, 4),
        "peak_pen": round(peak_pen, 4),
        "clip_pen": round(clip_pen, 4),
        "pump_pen": round(pump_pen, 4),
        "cpps_pen": round(cpps_pen, 4),
        "edge_pen": round(edge_pen, 4),
        "local_pen": round(local_pen, 4),
        "sing_pen": round(sing_pen, 4),
        "metal_pen": round(metal_pen, 4),
        "pitch_break_pen": round(pitch_break_pen, 4),
        "formant_pen": round(formant_pen, 4),
        "click_pen": round(click_pen, 4),
        "coincidence_penalty": round(eff_coincidence_pen, 4),
        "bottleneck_drag": 0.0,
        "g1_pen_raw": round(g1_pen_raw, 4),
        "g1_pen_capped": round(g1_pen, 4),
        "g1_max_pen": round(g1_max_pen, 4),
        "g2_pen_raw": round(g2_pen_raw, 4),
        "g2_pen_capped": round(g2_pen, 4),
        "g2_max_pen": round(g2_max_pen, 4),
        "g4_pen_raw": round(g4_pen_raw, 4),
        "g4_pen_capped": round(g4_pen, 4),
        "g4_max_pen": round(g4_max_pen, 4),
    }

    if g1 is not None and g1_pen > 0.0:
        g1 = round(float(np.clip(g1 - g1_pen, 1.0, 5.0)), 4)
    if g2 is not None and g2_pen > 0.0:
        g2 = round(float(np.clip(g2 - g2_pen, 1.0, 5.0)), 4)
    if g4 is not None and g4_pen > 0.0:
        g4 = round(float(np.clip(g4 - g4_pen, 1.0, 5.0)), 4)

    result.dim_scores = {
        "naturalness": g1,
        "acoustic": g2,
        "intelligibility": g3,
        "stability": g4,
    }

    # 3. Weighted total across active capability groups + Non-Compensatory Bottleneck Drag
    expected_dims = [k for k in ALL_DIM_KEYS if float(w.get(k, 0.0) or 0.0) > 0.0]
    active_dims = [
        k for k in expected_dims
        if result.dim_scores.get(k) is not None and math.isfinite(float(result.dim_scores[k]))
    ]
    missing_dims = [k for k in expected_dims if k not in active_dims]

    existing_cov = result.dsp.get("eval_coverage") if isinstance(result.dsp.get("eval_coverage"), dict) else {}
    failed_engines: Dict[str, str] = (
        dict(existing_cov.get("failed_engines")) if isinstance(existing_cov.get("failed_engines"), dict) else {}
    )
    has_failed_engines = bool(failed_engines)
    succeeded_engines = (
        [str(x) for x in existing_cov.get("succeeded_engines")]
        if isinstance(existing_cov.get("succeeded_engines"), list)
        else sorted(str(k) for k, v in (result.engine_scores or {}).items() if v is not None and math.isfinite(float(v)))
    )
    requested_engines = (
        [str(x) for x in existing_cov.get("requested_engines")]
        if isinstance(existing_cov.get("requested_engines"), list)
        else list(succeeded_engines)
    )
    preset_tag = str(existing_cov.get("preset") or "")

    active = [(float(w.get(k, 0.0)), float(result.dim_scores[k])) for k in active_dims]
    if active and sum(x[0] for x in active) > 0:
        wsum = sum(x[0] for x in active)
        raw_total: Optional[float] = round(sum(x[0] * x[1] for x in active) / wsum, 4)
    else:
        raw_total = None

    # Psychoacoustic weakest-link guard: prevent a catastrophic single-dimension failure (e.g. severe
    # word swallowing or robotic collapse < 2.45) from being masked by high scores in other groups.
    bottleneck_max = max(0.0, float(ra_cfg.get("bottleneck_pull_max", 0.28)))
    bottleneck_drag = 0.0
    bottleneck_dim: Optional[str] = None
    if raw_total is not None and ra_enabled and pen_enabled and (not result.is_source) and bottleneck_max > 0.0 and len(active) >= 2:
        dim_items = [
            (k, float(v))
            for k, v in result.dim_scores.items()
            if v is not None and float(w.get(k, 0.0)) > 0.0
        ]
        if len(dim_items) >= 2:
            b_dim, b_val = min(dim_items, key=lambda kv: kv[1])
            b_gap = raw_total - b_val
            if b_val < 2.45 and b_gap >= 0.85:
                sev_floor = min(1.0, (2.45 - b_val) / 1.45 * 1.15)
                sev_gap = min(1.0, (b_gap - 0.55) / 0.95)
                bottleneck_drag = round(min(bottleneck_max, bottleneck_max * sev_floor * sev_gap), 4)
                bottleneck_dim = b_dim
                raw_total = round(max(1.0, raw_total - bottleneck_drag), 4)

    result.raw_metrics["rank_diagnostics"]["bottleneck_drag"] = bottleneck_drag
    result.raw_metrics["rank_diagnostics"]["bottleneck_dim"] = bottleneck_dim
    result.dsp["penalty_breakdown"]["bottleneck_drag"] = bottleneck_drag

    if raw_total is None:
        evidence_status = "no_evidence"
        score_valid = False
        is_complete = False
        rank_eligible = False
        result.raw_metrics["raw_total_score"] = None
        result.dsp["raw_total_score"] = None
        result.total_score = None
    elif has_failed_engines:
        evidence_status = "engine_failed"
        score_valid = False
        is_complete = False
        rank_eligible = False
        result.raw_metrics["partial_total_score"] = raw_total
        result.dsp["partial_total_score"] = raw_total
        result.raw_metrics["raw_total_score"] = None
        result.dsp["raw_total_score"] = None
        result.total_score = None
        fail_names = ", ".join(sorted(failed_engines.keys()))
        diags.insert(0, f"[评测引擎异常] 部分引擎失败 ({fail_names})，本样本不计入综合总分与排名")
    elif len(missing_dims) > 0:
        evidence_status = "partial"
        score_valid = True
        is_complete = False
        rank_eligible = False
        result.raw_metrics["partial_total_score"] = raw_total
        result.dsp["partial_total_score"] = raw_total
        result.raw_metrics["raw_total_score"] = raw_total
        result.dsp["raw_total_score"] = raw_total
        result.total_score = raw_total
        miss_str = ", ".join(missing_dims)
        diags.insert(0, f"[证据不全 {len(active_dims)}/{len(expected_dims)}] 缺少维度 ({miss_str})，仅展示分项分，不参与跨口径排名与相对保留率")
    else:
        evidence_status = "complete"
        score_valid = True
        is_complete = True
        rank_eligible = True
        result.raw_metrics["raw_total_score"] = raw_total
        result.dsp["raw_total_score"] = raw_total
        result.total_score = raw_total

    scope_dims = "none" if not active_dims else ("all4" if not missing_dims else "partial:" + "+".join(sorted(active_dims)))
    scope_suffix = f":{preset_tag}" if preset_tag == "fast" else ""
    if has_failed_engines:
        scope_suffix += ":failed"
    eval_cov = {
        "scoring_version": SCORING_VERSION,
        "content_type": content_type,
        "preset": preset_tag,
        "requested_engines": requested_engines,
        "succeeded_engines": succeeded_engines,
        "failed_engines": failed_engines,
        "has_failed_engines": has_failed_engines,
        "expected_dims": expected_dims,
        "active_dims": active_dims,
        "missing_dims": missing_dims,
        "dim_count": len(active_dims),
        "expected_dim_count": len(expected_dims),
        "evidence_status": evidence_status,
        "score_valid": score_valid,
        "is_complete": is_complete,
        "rank_eligible": rank_eligible,
        "comparable_scope": f"{content_type}:{scope_dims}{scope_suffix}",
    }
    result.dsp["eval_coverage"] = eval_cov
    result.raw_metrics["eval_coverage"] = dict(eval_cov)

    # 4. De-identification leakage hard-cap gate (prevents minimal-VC / near-passthrough gaming 4.3+ S)
    # Uses collaborative CAM++ + WavLM-SV confirmation when both exist to prevent same-gender false positives.
    dg = cfg.get("deid_gate", {}) if isinstance(cfg, dict) else {}
    sing_cfg = cfg.get("singing", {}) if isinstance(cfg, dict) else {}
    dg_headroom = float(sing_cfg.get("deid_headroom", 0.06)) if is_singing else 0.0
    dg_enabled = bool(dg.get("enabled", True))
    dg_mode = str(dg.get("mode", "standard") or "standard").strip().lower()
    campp_mild = min(0.95, float(dg.get("campp_mild", 0.58)) + dg_headroom)
    campp_severe = min(0.97, float(dg.get("campp_severe", 0.72)) + dg_headroom)
    campp_joint_min = min(0.92, float(dg.get("campp_joint_min", 0.48)) + dg_headroom)
    wavlm_mild = min(0.97, float(dg.get("wavlm_mild", 0.78)) + dg_headroom)
    wavlm_severe = min(0.985, float(dg.get("wavlm_severe", 0.86)) + dg_headroom)
    rdm_mild = min(0.95, float(dg.get("redimnet2_mild", 0.55)) + dg_headroom)
    rdm_severe = min(0.97, float(dg.get("redimnet2_severe", 0.70)) + dg_headroom)
    mild_cap = float(dg.get("mild_cap", 3.30))
    severe_cap = float(dg.get("severe_cap", 2.60))

    cam_sim = m.get("src_speaker_sim")
    wlm_sim = m.get("wavlm_src_sim")
    rdm_sim = m.get("redimnet2_src_sim")
    cam_tgt = m.get("tgt_speaker_sim")
    wlm_tgt = m.get("wavlm_tgt_sim")
    rdm_tgt = m.get("redimnet2_tgt_sim")
    margins: List[float] = []
    if cam_tgt is not None and cam_sim is not None and math.isfinite(float(cam_tgt)) and math.isfinite(float(cam_sim)):
        margins.append(float(cam_tgt) - float(cam_sim))
    if wlm_tgt is not None and wlm_sim is not None and math.isfinite(float(wlm_tgt)) and math.isfinite(float(wlm_sim)):
        margins.append(float(wlm_tgt) - float(wlm_sim))
    if rdm_tgt is not None and rdm_sim is not None and math.isfinite(float(rdm_tgt)) and math.isfinite(float(rdm_sim)):
        margins.append(float(rdm_tgt) - float(rdm_sim))
    if margins:
        result.dsp["target_source_margin"] = round(float(np.mean(margins)), 4)

    gate_status = "G_NA"
    applied_cap: Optional[float] = None

    if not result.is_source:
        if (not dg_enabled) or dg_mode == "mild_beautify":
            gate_status = "G_EXEMPT"
        elif cam_sim is None and wlm_sim is None and rdm_sim is None:
            gate_status = "G_NA"
        else:
            if cam_sim is not None and wlm_sim is not None:
                c_val = float(cam_sim)
                w_val = float(wlm_sim)
                cw_severe = (c_val >= campp_severe) or (c_val >= campp_mild and w_val >= wavlm_severe)
                cw_mild = (c_val >= campp_mild) or (c_val >= campp_joint_min and w_val >= wavlm_mild)
            elif cam_sim is not None:
                c_val = float(cam_sim)
                cw_severe = c_val >= campp_severe
                cw_mild = c_val >= campp_mild
            elif wlm_sim is not None:
                w_val = float(wlm_sim)
                # In singing mode, never let WavLM-SV alone trigger G2 if ReDimNet2 is present and clean
                if is_singing and rdm_sim is not None and float(rdm_sim) < rdm_mild:
                    cw_severe = False
                    cw_mild = False
                else:
                    cw_severe = w_val >= wavlm_severe
                    cw_mild = w_val >= wavlm_mild
            else:
                cw_severe = False
                cw_mild = False

            rdm_sev = rdm_sim is not None and float(rdm_sim) >= rdm_severe
            rdm_mld = rdm_sim is not None and float(rdm_sim) >= rdm_mild

            from .i18n import resolve_speech_language

            eff_lang_dg = resolve_speech_language(str((cfg.get("runtime", {}) if isinstance(cfg, dict) else {}).get("language", "zh")))
            if (is_singing or eff_lang_dg not in ("zh", "zh-tw", "yue")) and cam_sim is not None and rdm_sim is not None:
                if float(rdm_sim) < 0.35 and float(cam_sim) < campp_severe:
                    cw_severe = False
                    cw_mild = False
            if cam_sim is not None and rdm_sim is not None:
                if float(cam_sim) >= (campp_mild - 0.04) and float(rdm_sim) >= (rdm_mild - 0.04):
                    cw_mild = True

            is_severe = cw_severe or rdm_sev
            is_mild = cw_mild or rdm_mld
            sim_parts: List[str] = []
            if cam_sim is not None:
                sim_parts.append(f"CAM++={float(cam_sim):.3f}")
            if wlm_sim is not None:
                sim_parts.append(f"WavLM={float(wlm_sim):.3f}")
            if rdm_sim is not None:
                sim_parts.append(f"ReDimNet2={float(rdm_sim):.3f}")
            sim_str = ", ".join(sim_parts)
            sing_hint = "（如测同声线美化翻唱，可在右上角规则弹窗切至「同声线微美化」豁免）" if is_singing else ""
            if is_severe:
                gate_status = "G2_SEVERE"
                applied_cap = severe_cap
                if result.total_score is not None and raw_total is not None:
                    result.total_score = round(min(raw_total, severe_cap), 4)
                    diags.insert(
                        0,
                        f"[去原声硬门控 G2] 严重原声漏底 ({sim_str})，总分硬封顶 {severe_cap:.2f}（封顶前 {raw_total:.3f}）{sing_hint}",
                    )
                else:
                    diags.insert(0, f"[去原声硬门控 G2] 严重原声漏底 ({sim_str}){sing_hint}")
            elif is_mild:
                gate_status = "G1_MILD"
                applied_cap = mild_cap
                if result.total_score is not None and raw_total is not None:
                    result.total_score = round(min(raw_total, mild_cap), 4)
                    diags.insert(
                        0,
                        f"[去原声硬门控 G1] 轻度原声漏底 ({sim_str})，总分封顶 {mild_cap:.2f}（封顶前 {raw_total:.3f}）{sing_hint}",
                    )
                else:
                    diags.insert(0, f"[去原声硬门控 G1] 轻度原声漏底 ({sim_str}){sing_hint}")
            else:
                gate_status = "G0_PASS"

    result.raw_metrics["deid_gate_status"] = gate_status
    result.dsp["deid_gate_status"] = gate_status
    result.dsp["deid_gate_cap"] = applied_cap
    result.dsp["deid_gate_mode"] = dg_mode if dg_enabled else "disabled"

    result.grade = assign_grade(result.total_score)[0] if rank_eligible else "N/A"
    result.diagnostics = diags
    if not result.is_source:
        same_domain_src = (
            source_ref is not None
            and get_result_content_type(source_ref, eff_cfg) == content_type
        )
        eff_attr_src = source_ref if same_domain_src else None
        result.defect_attribution = attribute_sample_defects(result, eff_attr_src, eff_cfg)
        if same_domain_src and source_ref is not None:
            src_cov = get_result_eval_coverage(source_ref, eff_cfg)
            src_tot = getattr(source_ref, "total_score", None)
            if (
                rank_eligible
                and src_cov["rank_eligible"]
                and eval_cov["comparable_scope"] == src_cov["comparable_scope"]
                and result.total_score is not None
                and src_tot is not None
                and float(src_tot) > 0.0
            ):
                result.relative_to_source = classify_relative_to_source(float(result.total_score), float(src_tot))
            else:
                result.relative_to_source = None
        else:
            result.relative_to_source = None
    else:
        result.defect_attribution = None
        result.relative_to_source = None
    return result


def recompute_all(
    results: List[SampleEvalResult],
    cfg: dict,
    weights_override: Optional[Dict[str, float]] = None,
    singing_weights_override: Optional[Dict[str, float]] = None,
) -> List[SampleEvalResult]:
    """Instant in-memory score recomputation when user drags weight sliders or toggles gates."""
    ensure_canonical_sample_uids(results)
    src_by_ct: Dict[str, SampleEvalResult] = {}
    for r in results:
        if not r.is_source:
            continue
        compute_scores(
            r,
            cfg,
            weights_override=weights_override,
            source_ref=None,
            singing_weights_override=singing_weights_override,
        )
        src_by_ct[get_result_content_type(r, cfg)] = r
    for r in results:
        if r.is_source:
            continue
        r_ct = get_result_content_type(r, cfg)
        eff_src = src_by_ct.get(r_ct)
        compute_scores(
            r,
            cfg,
            weights_override=weights_override,
            source_ref=eff_src,
            singing_weights_override=singing_weights_override,
        )
    return results


_LOSSLESS_CODECS = {
    "flac", "alac", "wav", "wavpack", "aiff", "pcm_s16le", "pcm_s24le", "pcm_s32le", "pcm_f32le", "pcm_u8",
}
_LOSSLESS_EXTS = {".wav", ".flac", ".aiff", ".aif"}


def _is_lossless_sample(codec: str, path: str) -> bool:
    c = (codec or "").strip().lower()
    if c.startswith("pcm_") or c in _LOSSLESS_CODECS:
        return True
    if not c and path:
        return Path(path).suffix.lower() in _LOSSLESS_EXTS
    return False


def check_input_fairness(results: List[SampleEvalResult]) -> List[Dict[str, Any]]:
    """Deterministic pre-eval fairness check across non-source samples (SR, codec/bitrate, loudness)."""
    from .i18n import tr

    vcs = sorted([r for r in results if not r.is_source], key=lambda x: (x.name, x.path))
    if not vcs:
        return []

    records: List[Dict[str, Any]] = []
    for r in vcs:
        dsp = r.dsp or {}
        sr_raw = dsp.get("orig_sr")
        orig_sr = int(sr_raw) if (sr_raw is not None and int(sr_raw) > 0) else None
        codec = str(dsp.get("source_codec") or "").strip().lower()
        br_raw = dsp.get("source_bit_rate_kbps")
        kbps = round(float(br_raw), 1) if (br_raw is not None and float(br_raw) > 0.0) else None
        rms_raw = dsp.get("active_rms_db")
        rms_db = round(float(rms_raw), 2) if rms_raw is not None else None
        is_lossless = _is_lossless_sample(codec, r.path)
        records.append({
            "name": r.name,
            "orig_sr": orig_sr,
            "codec": codec or ("pcm" if is_lossless else "unknown"),
            "bit_rate_kbps": kbps,
            "active_rms_db": rms_db,
            "is_lossless": is_lossless,
        })

    alerts: List[Dict[str, Any]] = []
    advice = tr("fair.advice")

    # 1. Any low-bitrate lossy sample (< 64 kbps)
    low_br = [x for x in records if (not x["is_lossless"]) and x["bit_rate_kbps"] is not None and x["bit_rate_kbps"] < 64.0]
    if low_br:
        items_str = ", ".join(
            f"{x['name']} ({x['codec']} {x['bit_rate_kbps']:.0f} kbps"
            + (f" / {x['orig_sr'] // 1000}kHz)" if x["orig_sr"] else ")")
            for x in low_br
        )
        alerts.append({
            "kind": "low_bitrate",
            "severity": "warning",
            "samples": low_br,
            "advice": advice,
            "message": tr("fair.low_bitrate", items=items_str),
        })

    # 2. Lossy bitrate ratio >= 2.0x across compared samples
    lossy_br = [x for x in records if (not x["is_lossless"]) and x["bit_rate_kbps"] is not None]
    if len(lossy_br) >= 2:
        lossy_sorted = sorted(lossy_br, key=lambda x: (x["bit_rate_kbps"], x["name"]))
        lo, hi = lossy_sorted[0], lossy_sorted[-1]
        ratio = hi["bit_rate_kbps"] / max(1e-6, lo["bit_rate_kbps"])
        if ratio >= 2.0:
            alerts.append({
                "kind": "bitrate_ratio",
                "severity": "warning",
                "ratio": round(ratio, 2),
                "samples": [lo, hi],
                "advice": advice,
                "message": tr(
                    "fair.bitrate_ratio",
                    hi_name=hi["name"],
                    hi_br=hi["bit_rate_kbps"],
                    lo_name=lo["name"],
                    lo_br=lo["bit_rate_kbps"],
                    ratio=ratio,
                ),
            })

    # 3. Mixed lossless (WAV/FLAC) vs lossy (MP3/M4A/AAC/OGG) comparison warning
    lossless_recs = [x for x in records if x["is_lossless"]]
    lossy_recs = [x for x in records if not x["is_lossless"]]
    if lossless_recs and lossy_recs:
        has_sub_128 = any(
            x["bit_rate_kbps"] is not None and x["bit_rate_kbps"] < 128.0 for x in lossy_recs
        )
        ll_str = ", ".join(f"{x['name']} ({x['codec']})" for x in lossless_recs[:3])
        ls_str = ", ".join(
            f"{x['name']} ({x['codec']}"
            + (f" {x['bit_rate_kbps']:.0f} kbps)" if x["bit_rate_kbps"] is not None else ")")
            for x in lossy_recs[:3]
        )
        alerts.append({
            "kind": "mixed_lossless_lossy",
            "severity": "warning" if has_sub_128 else "info",
            "samples": lossless_recs + lossy_recs,
            "advice": advice,
            "message": tr("fair.mixed_lossless_lossy", lossless=ll_str, lossy=ls_str),
        })

    # 4. Sample rate mismatch (e.g. 16 kHz vs 48 kHz)
    with_sr = [x for x in records if x["orig_sr"] is not None]
    distinct_srs = sorted({x["orig_sr"] for x in with_sr})
    if len(distinct_srs) >= 2:
        sr_sorted = sorted(with_sr, key=lambda x: (x["orig_sr"], x["name"]))
        items_str = ", ".join(f"{x['name']} ({x['orig_sr']} Hz)" for x in sr_sorted)
        alerts.append({
            "kind": "sample_rate_mismatch",
            "severity": "warning",
            "sample_rates": distinct_srs,
            "samples": sr_sorted,
            "advice": advice,
            "message": tr("fair.sr_mismatch", items=items_str),
        })

    # 4. Active loudness spread >= 6.0 dB
    with_rms = [x for x in records if x["active_rms_db"] is not None]
    if len(with_rms) >= 2:
        rms_sorted = sorted(with_rms, key=lambda x: (x["active_rms_db"], x["name"]))
        lo_r, hi_r = rms_sorted[0], rms_sorted[-1]
        spread = round(hi_r["active_rms_db"] - lo_r["active_rms_db"], 2)
        if spread >= 6.0:
            alerts.append({
                "kind": "loudness_mismatch",
                "severity": "info",
                "spread_db": spread,
                "samples": [lo_r, hi_r],
                "advice": advice,
                "message": tr(
                    "fair.loudness_mismatch",
                    hi_name=hi_r["name"],
                    hi_rms=hi_r["active_rms_db"],
                    lo_name=lo_r["name"],
                    lo_rms=lo_r["active_rms_db"],
                    spread=spread,
                ),
            })

    # 6. Singing accompaniment (BGM) / heavy reverb pre-check warning
    bgm_hits = [
        r.name
        for r in results
        if bool((r.raw_metrics or {}).get("singing_bgm_suspected") or (r.dsp or {}).get("singing_bgm_suspected"))
    ]
    if bgm_hits:
        items_str = ", ".join(bgm_hits[:4]) + (f" (+{len(bgm_hits) - 4})" if len(bgm_hits) > 4 else "")
        alerts.append({
            "kind": "singing_bgm",
            "severity": "warning",
            "samples": [{"name": nm} for nm in bgm_hits],
            "advice": tr("fair.singing_bgm_advice"),
            "message": tr("fair.singing_bgm", items=items_str),
        })

    return alerts


def compare_pair(a: SampleEvalResult, b: SampleEvalResult, cfg: dict) -> List[Dict[str, Any]]:
    from .i18n import tr

    pw = cfg.get("pairwise", {})
    dim_margin = float(pw.get("dimension_tie_margin", 0.05))
    tot_margin = float(pw.get("total_tie_margin", 0.04))

    rows: List[Dict[str, Any]] = []
    for k, _, _ in GROUP_META:
        label = tr(f"grp.{k}")
        va = a.dim_scores.get(k)
        vb = b.dim_scores.get(k)
        if va is None or vb is None:
            rows.append({"dim": label, "a": va, "b": vb, "diff": None, "winner": tr("ab.no_data"), "is_win": False})
            continue
        diff = round(va - vb, 4)
        if abs(diff) <= dim_margin:
            win = tr("ab.tie")
            is_win = False
        else:
            win = tr("ab.win", name=a.name if diff > 0 else b.name)
            is_win = True
        rows.append({"dim": label, "a": va, "b": vb, "diff": diff, "winner": win, "is_win": is_win})

    tot_a = display_total_score(a, cfg)
    tot_b = display_total_score(b, cfg)
    if tot_a is not None and tot_b is not None and are_results_comparable(a, b, cfg):
        dtot: Optional[float] = round(tot_a - tot_b, 4)
        if abs(dtot) <= tot_margin:
            wtot = tr("ab.tot_tie")
            tot_win = False
        else:
            wtot = tr("ab.tot_win", name=a.name if dtot > 0 else b.name)
            tot_win = True
    else:
        dtot = None
        wtot = tr("ab.not_comparable")
        tot_win = False
    rows.append({"dim": tr("ab.total_dim"), "a": tot_a, "b": tot_b, "diff": dtot, "winner": wtot, "is_win": tot_win})
    return rows


def build_actionable_recommendations(
    target: SampleEvalResult,
    source: Optional[SampleEvalResult] = None,
    peer: Optional[SampleEvalResult] = None,
) -> List[Dict[str, Any]]:
    """Distill raw spectral, prosody, bandwidth, ASR, and UTMOS signals into concrete R&D tuning steps."""
    from .i18n import get_ui_language

    is_zh = get_ui_language() == "zh"
    m = target.raw_metrics or {}
    dsp = target.dsp or {}
    src_m = (source.raw_metrics or {}) if source is not None else {}
    src_dsp = (source.dsp or {}) if source is not None else {}
    eng_sc = target.engine_scores or {}
    is_singing_rec = bool(
        m.get("singmos_mos") is not None
        or m.get("sing_break_pct") is not None
        or m.get("singing_bgm_suspected") is not None
        or dsp.get("singing_bgm_suspected") is not None
        or eng_sc.get("singmos") is not None
        or eng_sc.get("sing_pitch") is not None
    )

    recs: List[Dict[str, Any]] = []

    # 1. Low-freq buildup & mid-band muddiness
    low_pct = float(dsp.get("band_low_60_300_pct") or 0.0)
    mid_pct = float(dsp.get("band_mid_300_3k_pct") or 0.0)
    src_low = float(src_dsp.get("band_low_60_300_pct") or 0.0)
    mid_hnr = dsp.get("mid_hnr_db")
    muddy_pct = float(dsp.get("muddy_voiced_pct") or 0.0)
    rec_mid_hnr_thr = -1.0 if is_singing_rec else 0.0
    if (
        low_pct >= 58.0
        or (source is not None and src_low > 0 and (low_pct - src_low) >= 18.0)
        or (mid_hnr is not None and float(mid_hnr) < rec_mid_hnr_thr)
        or muddy_pct >= 32.0
    ):
        vs_src = (
            f"（原声低频仅 {src_low:.1f}%）" if (source is not None and src_low > 0 and is_zh)
            else (f" (source low-freq {src_low:.1f}%)" if (source is not None and src_low > 0) else "")
        )
        hnr_str = f"{float(mid_hnr):+.2f} dB" if mid_hnr is not None else "N/A"
        if is_zh:
            recs.append({
                "severity": "high",
                "tag": "高优必改",
                "title": "抑制低频淤积与中频发糊",
                "evidence": f"60–300Hz 低频占比 {low_pct:.1f}%{vs_src}，300–3kHz 中频 {mid_pct:.1f}%，MidHNR {hnr_str}，发闷浊音帧 {muddy_pct:.1f}%",
                "action": "建议增加 80–250Hz 适度高通/低切，并在 1–3kHz 微提人声临场感以增强声码器中频谐波清晰度。",
            })
        else:
            recs.append({
                "severity": "high",
                "tag": "HIGH PRIORITY",
                "title": "Reduce Low-End Buildup & Mid-Band Muddiness",
                "evidence": f"60–300Hz energy {low_pct:.1f}%{vs_src}, Mid 300–3kHz {mid_pct:.1f}%, MidHNR {hnr_str}, muddy voiced {muddy_pct:.1f}%",
                "action": "Apply a gentle 80–250Hz high-pass/shelf cut and restore 1–3kHz harmonic presence in vocoder/post-EQ.",
            })

    # 2. F0 intonation & emotion drift
    emo_lbl = str(m.get("emotion_label") or "")
    emo_sim = m.get("emotion_src_sim")
    emo_cons = m.get("emotion_consistency")
    f0_corr = m.get("prosody_f0_corr")
    if (
        (emo_sim is not None and float(emo_sim) < 0.45)
        or ((not is_singing_rec) and f0_corr is not None and float(f0_corr) < 0.50)
        or (not target.is_source and emo_cons is not None and float(emo_cons) < 0.55)
    ):
        parts = []
        if emo_lbl:
            emo_show = emo_lbl.split("/", 1)[1] if (not is_zh and "/" in emo_lbl) else emo_lbl
            parts.append(f"情感={emo_show}" if is_zh else f"Emotion={emo_show}")
        if emo_sim is not None:
            parts.append(f"原声情感相似度 {float(emo_sim):.3f}" if is_zh else f"Source Emotion Sim {float(emo_sim):.3f}")
        if f0_corr is not None:
            parts.append(f"F0 韵律相关 {float(f0_corr):.3f}" if is_zh else f"F0 Prosody Corr {float(f0_corr):.3f}")
        ev = ("，" if is_zh else ", ").join(parts)
        if is_zh:
            title_f0 = (
                "修复 F0 语调跑偏与口音/情绪失真"
                if (f0_corr is not None and float(f0_corr) < 0.42)
                else "修复 F0 语调压扁与情绪偏离"
            )
            recs.append({
                "severity": "high",
                "tag": "高优必改",
                "title": title_f0,
                "evidence": ev,
                "action": "排查音高提取或风格校准是否过度平滑/拉偏了声调起伏（中文老外口音感常因 F0 相关 < 0.42），建议放宽基频动态跟踪（目标 ≥ 0.65）。",
            })
        else:
            title_f0_en = (
                "Fix F0 Pitch Drift & Accent/Emotion Distortion"
                if (f0_corr is not None and float(f0_corr) < 0.42)
                else "Restore F0 Intonation & Emotion Fidelity"
            )
            recs.append({
                "severity": "high",
                "tag": "HIGH PRIORITY",
                "title": title_f0_en,
                "evidence": ev,
                "action": "Check pitch predictor / calibration smoothing so F0 contour dynamics match the speaker (target ≥ 0.65).",
            })

    # 3. ASR intelligibility / swallowed words
    cer = m.get("asr_cer")
    werr = m.get("whisper_err")
    qerr = m.get("qwen3_asr_err")
    asr_rec_thr = 0.25 if is_singing_rec else 0.02
    asr_rec_thr_m = 0.25 if is_singing_rec else 0.03
    if (cer is not None and float(cer) > asr_rec_thr) or (werr is not None and float(werr) > asr_rec_thr_m) or (qerr is not None and float(qerr) > asr_rec_thr_m):
        ref_note = (
            "（已自动对齐原声 ASR 转写）"
            if (
                m.get("asr_ref_mode") == "source_asr"
                or m.get("whisper_ref_mode") == "source_asr"
                or m.get("qwen3_asr_ref_mode") == "source_asr"
            )
            else ""
        )
        err_candidates = [float(x) for x in (cer, werr, qerr) if x is not None]
        err_val = max(err_candidates) * 100.0 if err_candidates else 0.0
        diffs = " ; ".join(target.asr_diff[:4]) if target.asr_diff else ""
        if is_zh:
            recs.append({
                "severity": "high",
                "tag": "高优必改",
                "title": "减少吞字与咬字错音",
                "evidence": f"字/词错率 {err_val:.1f}%{ref_note}" + (f" · {diffs}" if diffs else ""),
                "action": "优化内容特征编码器抗音色泄露或缩短帧移延迟，改善快语速辅音清晰度。",
            })
        else:
            recs.append({
                "severity": "high",
                "tag": "HIGH PRIORITY",
                "title": "Fix Swallowed Syllables / Pronunciation Errors",
                "evidence": f"ASR Error {err_val:.1f}% {diffs}".strip(),
                "action": "Strengthen phonetic content encoder invariance and crisp consonant reconstruction.",
            })

    # 4. De-identification source speaker leakage (including G1/G2 hard-gate cap)
    src_spk = m.get("src_speaker_sim")
    wlm_spk = m.get("wavlm_src_sim")
    rdm_spk = m.get("redimnet2_src_sim")
    gate_st = str(dsp.get("deid_gate_status") or m.get("deid_gate_status") or "")
    deid_rec_h = 0.06 if is_singing_rec else 0.0
    deid_leak_hit = (
        gate_st in ("G1_MILD", "G2_SEVERE")
        or (src_spk is not None and float(src_spk) >= 0.45 + deid_rec_h)
        or (rdm_spk is not None and float(rdm_spk) >= 0.50 + deid_rec_h)
        or ((not is_singing_rec or gate_st != "G0_PASS") and wlm_spk is not None and float(wlm_spk) >= 0.75 + deid_rec_h)
    )
    if not target.is_source and gate_st != "G_EXEMPT" and deid_leak_hit and not (is_singing_rec and gate_st == "G0_PASS"):
        ev_parts_d: List[str] = []
        if src_spk is not None:
            ev_parts_d.append(f"CAM++ {float(src_spk):.3f}")
        if wlm_spk is not None:
            ev_parts_d.append(f"WavLM {float(wlm_spk):.3f}")
        if rdm_spk is not None:
            ev_parts_d.append(f"ReDimNet2 {float(rdm_spk):.3f}")
        ev_deid = " · ".join(ev_parts_d)
        raw_tot = dsp.get("raw_total_score")
        tgt_tot_disp = display_total_score(target)
        cap_note_zh = (
            f"（触发 {gate_st[:2]} 封顶 {tgt_tot_disp:.2f}，原分 {float(raw_tot):.3f}）"
            if (gate_st in ("G1_MILD", "G2_SEVERE") and raw_tot is not None and tgt_tot_disp is not None)
            else ""
        )
        cap_note_en = (
            f" ({gate_st[:2]} hard cap {tgt_tot_disp:.2f}, raw {float(raw_tot):.3f})"
            if (gate_st in ("G1_MILD", "G2_SEVERE") and raw_tot is not None and tgt_tot_disp is not None)
            else ""
        )
        if is_zh:
            recs.insert(0, {
                "severity": "high",
                "tag": f"门控封顶 {gate_st[:2]}" if gate_st in ("G1_MILD", "G2_SEVERE") else "高优必改",
                "title": "加强去原声彻底度（防原声漏底/少变声）",
                "evidence": f"与原声声纹相似度偏高（{ev_deid}）{cap_note_zh}",
                "action": "收紧说话人信息瓶颈或增强音色解耦训练权重；若为同声线微美化评测，可在右上角【权重与规则】切换「同声线微美化」模式豁免封顶。",
            })
        else:
            recs.insert(0, {
                "severity": "high",
                "tag": f"GATE {gate_st[:2]}" if gate_st in ("G1_MILD", "G2_SEVERE") else "HIGH PRIORITY",
                "title": "Tighten Speaker Anonymization (Source Leakage)",
                "evidence": f"Source speaker similarity too high ({ev_deid}){cap_note_en}",
                "action": "Tighten speaker disentanglement bottleneck; if evaluating mild same-voice beautification, switch De-ID Gate to Mild Beautify mode.",
            })

    # 4b. Background micro-noise, HF glitches & 0dBFS hard-limiter overload
    dns_bak_rec = m.get("dns_bak") if m.get("dns_bak") is not None else m.get("dnsmos_bak")
    peak_rec = dsp.get("peak_db")
    hf_g = dsp.get("hf_glitch_per_10s")
    rec_bgm_flag = bool(m.get("singing_bgm_suspected") or dsp.get("singing_bgm_suspected"))
    rec_bak_thr = 3.10 if is_singing_rec else 4.05
    rec_peak_thr = -0.15 if is_singing_rec else -0.5
    if not target.is_source and not (is_singing_rec and rec_bgm_flag) and (
        (dns_bak_rec is not None and float(dns_bak_rec) < rec_bak_thr)
        or (peak_rec is not None and float(peak_rec) > rec_peak_thr)
    ):
        ev_parts = []
        if dns_bak_rec is not None:
            ev_parts.append(f"DNSMOS BAK {float(dns_bak_rec):.2f}")
        if peak_rec is not None:
            ev_parts.append(f"峰值 {float(peak_rec):.2f} dBFS" if is_zh else f"Peak {float(peak_rec):.2f} dBFS")
        if hf_g is not None and float(hf_g) > 0:
            ev_parts.append(f"HF毛刺 {float(hf_g):.1f}/10s" if is_zh else f"HF Glitches {float(hf_g):.1f}/10s")
        ev_str = " · ".join(ev_parts)
        sev_n = "high" if (dns_bak_rec is not None and float(dns_bak_rec) < 3.95 and peak_rec is not None and float(peak_rec) > -0.5) else "medium"
        if is_zh:
            recs.append({
                "severity": sev_n,
                "tag": "高优必改" if sev_n == "high" else "建议优化",
                "title": "抑制高频小杂音/毛刺并预留削波余量",
                "evidence": ev_str,
                "action": "建议检查后级降噪与重采样抗混叠滤波以消除间隙微噪与毛刺，并将输出峰值控制留出 -3 dBFS headroom 避免硬限幅擦音。",
            })
        else:
            recs.append({
                "severity": sev_n,
                "tag": "HIGH PRIORITY" if sev_n == "high" else "OPTIMIZE",
                "title": "Suppress Micro-Noise Glitches & Peak Limiting",
                "evidence": ev_str,
                "action": "Inspect post-filter denoising / anti-aliasing and keep ≥3 dB peak headroom below 0 dBFS to avoid limiter crackle.",
            })

    # 5. HF bandwidth cutoff / lack of air
    bw98 = float(dsp.get("effective_bw98_hz") or 0.0)
    src_bw = float(src_dsp.get("effective_bw98_hz") or 0.0)
    air_pct = float(dsp.get("band_air_7k5_16k_pct") or 0.0)
    if (0 < bw98 < 4800.0) or (source is not None and src_bw > 0 and bw98 > 0 and (src_bw - bw98) >= 1800.0):
        cmp_bw = f" vs 原声 {src_bw:.0f} Hz" if (source is not None and src_bw > 0 and is_zh) else ""
        if is_zh:
            recs.append({
                "severity": "medium",
                "tag": "建议优化",
                "title": "拓展高频有效带宽与空气感",
                "evidence": f"98% 能量截止 {bw98:.0f} Hz{cmp_bw}，7.5kHz+ 空气感仅 {air_pct:.2f}%",
                "action": "放宽声码器高频截止或检查重采样抗混叠滤波，提升 4.5–8kHz 齿音与通透度。",
            })
        else:
            recs.append({
                "severity": "medium",
                "tag": "OPTIMIZE",
                "title": "Extend High-Frequency Bandwidth & Air",
                "evidence": f"98% bandwidth {bw98:.0f} Hz (7.5kHz+ air {air_pct:.2f}%)",
                "action": "Check vocoder/resampler HF cutoff to recover 4.5–8kHz clarity and air.",
            })

    # 6. Localized quality dip windows (UTMOSv2 in speech; SingMOS-Pro in singing)
    ut_min = m.get("utmosv2_min")
    sg_min = m.get("singmos_min")
    if (not is_singing_rec) and ut_min is not None and float(ut_min) < 2.1:
        if is_zh:
            recs.append({
                "severity": "medium",
                "tag": "建议优化",
                "title": "排查局部低谷破音/电音段落",
                "evidence": f"UTMOSv2 均分 {float(m.get('utmosv2_mos') or 0):.2f}，但局部最低窗仅 {float(ut_min):.2f}",
                "action": "点击右上角【去秒级排障定位 ↗】，配合【下一卡点】与 A-B 循环试听定位具体坏帧。",
            })
        else:
            recs.append({
                "severity": "medium",
                "tag": "OPTIMIZE",
                "title": "Inspect Localized Quality Dip Segments",
                "evidence": f"UTMOSv2 min window dropped to {float(ut_min):.2f}",
                "action": "Open Timeline Curves and use [Next Dip] + A-B Loop to isolate metallic/glitchy frames.",
            })
    elif is_singing_rec and sg_min is not None and float(sg_min) < 2.1:
        if is_zh:
            recs.append({
                "severity": "medium",
                "tag": "建议优化",
                "title": "排查副歌/高音局部歌声骤降段",
                "evidence": f"SingMOS-Pro 均分 {float(m.get('singmos_mos') or 0):.2f}，局部最低窗仅 {float(sg_min):.2f}",
                "action": "点击右上角【去秒级排障定位 ↗】，定位高音换声区或声码器断层片段。",
            })
        else:
            recs.append({
                "severity": "medium",
                "tag": "OPTIMIZE",
                "title": "Inspect Localized Singing Quality Dip",
                "evidence": f"SingMOS-Pro min window dropped to {float(sg_min):.2f}",
                "action": "Open Timeline Curves to inspect high-note passaggio or vocoder artifact segments.",
            })

    # 7. Wet smear / breathy onset artifacts
    smear_pct = float(dsp.get("wet_smear_pct") or 0.0)
    smear_rec_thr = 35.0 if is_singing_rec else 12.0
    if smear_pct >= smear_rec_thr:
        if is_zh:
            recs.append({
                "severity": "medium",
                "tag": "建议优化",
                "title": "收敛句首换气湿糊与痰音涂抹",
                "evidence": f"清脆湿糊占发声 {smear_pct:.1f}%（时长 {float(dsp.get('wet_smear_sec') or 0):.2f}s）",
                "action": "收紧浊清音门限（UV/V gate）与吸气气声抑制阈值，减少虚糊气音输出。",
            })
        else:
            recs.append({
                "severity": "medium",
                "tag": "OPTIMIZE",
                "title": "Suppress Breathy / Wet Smear Artifacts",
                "evidence": f"Wet smear ratio {smear_pct:.1f}%",
                "action": "Tighten UV/V gating and breath suppression at phrase onsets.",
            })

    # 8. AI synthetic / vocoder artifact warning (Deepfake-V2 & Spectra-AASIST3)
    auth_prob = m.get("auth_real_prob")
    auth_min = m.get("auth_real_min")
    aa_prob = m.get("aasist3_bonafide_prob")
    aa_min = m.get("aasist3_bonafide_min")
    if not target.is_source and (
        (auth_prob is not None and float(auth_prob) < 0.45)
        or (auth_min is not None and float(auth_min) < 0.20)
        or (aa_prob is not None and float(aa_prob) < 0.45)
        or (aa_min is not None and float(aa_min) < 0.20)
    ):
        eff_p = min(x for x in (auth_prob, aa_prob) if x is not None) if (auth_prob is not None or aa_prob is not None) else None
        eff_m = min(x for x in (auth_min, aa_min) if x is not None) if (auth_min is not None or aa_min is not None) else None
        ap_str = f"{float(eff_p) * 100:.1f}%" if eff_p is not None else "N/A"
        am_str = f"{float(eff_m) * 100:.1f}%" if eff_m is not None else "N/A"
        if is_zh:
            recs.append({
                "severity": "medium",
                "tag": "拟真告警",
                "title": "消除声码器机械感与 AI 合成味",
                "evidence": f"真人拟真概率均值 {ap_str}（最低窗 {am_str}）",
                "action": "排查声码器相位重建、过平滑与高频谐波齿音伪影，适度保留真人微气声与共振峰颗粒感。",
            })
        else:
            recs.append({
                "severity": "medium",
                "tag": "SYNTHETIC TRACE",
                "title": "Reduce Vocoder Phase / AI Synthetic Trace",
                "evidence": f"Human authenticity mean {ap_str} (min window {am_str})",
                "action": "Inspect vocoder phase reconstruction & over-smoothing; preserve natural micro-breath texture.",
            })

    # 9. Target speaker similarity mismatch (CAM++ / WavLM-SV / ReDimNet2)
    tgt_cam = m.get("tgt_speaker_sim")
    tgt_wavlm = m.get("wavlm_tgt_sim")
    tgt_rdm = m.get("redimnet2_tgt_sim")
    if not target.is_source and (
        (tgt_cam is not None and float(tgt_cam) < 0.55)
        or (tgt_wavlm is not None and float(tgt_wavlm) < 0.70)
        or (tgt_rdm is not None and float(tgt_rdm) < 0.42)
    ):
        sim_parts = []
        if tgt_cam is not None:
            sim_parts.append(f"CAM++ {float(tgt_cam):.3f}")
        if tgt_wavlm is not None:
            sim_parts.append(f"WavLM {float(tgt_wavlm):.3f}")
        if tgt_rdm is not None:
            sim_parts.append(f"ReDimNet2 {float(tgt_rdm):.3f}")
        ev_tgt = " · ".join(sim_parts)
        if is_zh:
            recs.append({
                "severity": "high",
                "tag": "高优必改",
                "title": "提升目标参考音色贴合度",
                "evidence": f"与目标参考音色相似度偏低（{ev_tgt}）",
                "action": "加强目标说话人 Embedding 注入强度或使用更清晰的目标参考样本微调转化强度。",
            })
        else:
            recs.append({
                "severity": "high",
                "tag": "HIGH PRIORITY",
                "title": "Improve Target Reference Speaker Match",
                "evidence": f"Low similarity to target reference voice ({ev_tgt})",
                "action": "Increase target speaker embedding conditioning or refine voice conversion strength.",
            })

    # 9b. Singing accompaniment (BGM), intonation & crack recommendations
    if is_singing_rec and rec_bgm_flag:
        recs.insert(0, {
            "severity": "high",
            "tag": "干声提示" if is_zh else "DRY VOCAL TIP",
            "title": "建议先分离人声伴奏 (BGM) 再做干声评测" if is_zh else "Separate Backing Music (BGM) Before Scoring",
            "evidence": (
                f"低频非人声占比 {float(m.get('sing_subbass_pct') or 0):.1f}% · 气口动态对比 {float(m.get('sing_pause_contrast_db') or 0):.1f} dB"
                if is_zh
                else f"Sub-bass {float(m.get('sing_subbass_pct') or 0):.1f}% · Pause contrast {float(m.get('sing_pause_contrast_db') or 0):.1f} dB"
            ),
            "action": (
                "SingMOS-Pro 与音准/声学引擎基于无伴奏清唱训练，请先用 UVR5 / Demucs 提取纯干声人声轨后重测。"
                if is_zh
                else "SingMOS-Pro and pitch engines expect dry acapella vocals; extract clean vocal stems with UVR5/Demucs first."
            ),
        })
    s_rmse = m.get("sing_f0_rmse_st")
    s_rpa = m.get("sing_rpa_50c")
    s_brk = m.get("sing_break_pct")
    if not target.is_source and s_rmse is not None and (float(s_rmse) > 1.2 or float(s_rpa or 100.0) < 65.0):
        recs.append({
            "severity": "high",
            "tag": "高优必改" if is_zh else "HIGH PRIORITY",
            "title": "校准歌声半音音准与音高追踪" if is_zh else "Fix Singing Pitch Drift & Intonation",
            "evidence": (
                f"音准误差 RMSE {float(s_rmse):.2f} 半音 · ±50音分命中 {float(s_rpa or 0):.1f}%"
                if is_zh
                else f"Pitch RMSE {float(s_rmse):.2f} st · RPA(±50c) {float(s_rpa or 0):.1f}%"
            ),
            "action": (
                "检查歌唱 F0 提取（建议 RMVPE / FCPE 65–1100Hz 宽域）与移调半音对齐，收紧颤音滑音微调。"
                if is_zh
                else "Verify wide-range RMVPE/FCPE pitch extraction (65-1100 Hz) and semitone key shift alignment."
            ),
        })
    if not target.is_source and s_brk is not None and float(s_brk) >= 3.5:
        recs.append({
            "severity": "high",
            "tag": "高优必改" if is_zh else "HIGH PRIORITY",
            "title": "消除高音破音与八度跳频" if is_zh else "Eliminate Vocal Cracks & Octave Jumps",
            "evidence": (
                f"异常八度/半音跳频帧占比 {float(s_brk):.1f}%"
                if is_zh
                else f"Sudden pitch-break frames {float(s_brk):.1f}%"
            ),
            "action": (
                "在高音换声区平滑 F0 中值滤波或减弱极高音共振峰扭曲，点击【秒级排障曲线】红叉试听破音位置。"
                if is_zh
                else "Smooth F0 octave transitions around high passaggi and audit red-× dips on Timeline Curves."
            ),
        })

    # 9c. Metallic harshness, cross-gender formant, pitch glitch & chunk-click R&D actions
    metal_i = float(dsp.get("metallic_harshness_index") or 0.0)
    buzz_i = float(dsp.get("vocoder_buzz_index") or 0.0)
    rec_metal_thr = 65.0 if is_singing_rec else 55.0
    if not target.is_source and (metal_i >= rec_metal_thr or buzz_i >= 55.0):
        recs.append({
            "severity": "high",
            "tag": "高优必改" if is_zh else "HIGH PRIORITY",
            "title": "消除机械金属音与声码器高频刺耳感" if is_zh else "Eliminate Metallic / Robotic Vocoder Harshness",
            "evidence": (
                f"金属刺耳 {metal_i:.1f}/100 · 电音嗡鸣 {buzz_i:.1f}/100"
                if is_zh
                else f"Metallic harshness {metal_i:.1f}/100 · Vocoder buzz {buzz_i:.1f}/100"
            ),
            "action": (
                "检查声码器 2.4–6.5kHz 谐波相位重建、共振峰平滑度及非周期激励能量比例，避免窄带梳状共振。"
                if is_zh
                else "Inspect 2.4-6.5kHz vocoder phase reconstruction, aperiodic excitation ratio, and narrowband comb ringing."
            ),
        })

    f_issue = str(dsp.get("formant_issue") or "none")
    if (not is_singing_rec) and (not target.is_source) and f_issue != "none":
        recs.append({
            "severity": "high",
            "tag": "高优必改" if is_zh else "HIGH PRIORITY",
            "title": "联动校准基频(F0)与共振峰(Formant)移调比例" if is_zh else "Align Formant Shift with Target Pitch Register",
            "evidence": (
                f"F0={float(dsp.get('f0_median_hz') or 0):.0f}Hz · F1/F2={float(dsp.get('f1_median_hz') or 0):.0f}/{float(dsp.get('f2_median_hz') or 0):.0f}Hz ({f_issue})"
            ),
            "action": (
                "男变女等跨性别场景请同步上移共振峰缩放比例并压低 80–170Hz 胸腔底噪，消除掐嗓/花栗鼠感。"
                if is_zh
                else "Co-shift vocal-tract formant scaling with pitch shift and attenuate 80-170Hz chest residue for cross-gender conversion."
            ),
        })

    pg_c = int(dsp.get("pitch_glitch_count") or 0)
    clk_c = int(dsp.get("chunk_click_count") or 0)
    pump_i = float(dsp.get("chunk_pumping_index") or 0.0)
    if not target.is_source and (((not is_singing_rec) and pg_c >= 3) or clk_c >= 3 or pump_i >= 28.0):
        ev_glitch = (
            f"八度破音 {pg_c} 处 · 分块爆音 {clk_c} 处" + (f" · 分块抽搐 {pump_i:.1f}/100" if pump_i >= 28.0 else "")
            if is_zh
            else f"Pitch glitches {pg_c} · Chunk clicks {clk_c}" + (f" · Pumping {pump_i:.1f}/100" if pump_i >= 28.0 else "")
        )
        recs.append({
            "severity": "high",
            "tag": "高优必改" if is_zh else "HIGH PRIORITY",
            "title": "修复八度跳频破音与流式分块咔嗒/抽搐" if is_zh else "Fix Pitch Octave Jumps & Streaming Chunk Glitches",
            "evidence": ev_glitch,
            "action": (
                "对实时 F0 增加 3–5 帧八度跳转抑制/中值平滑，并核查流式 inference chunk 重叠淡入淡出(SOLA/crossfade)与帧移增益平滑。"
                if is_zh
                else "Add octave-jump smoothing to real-time F0 extraction and verify streaming SOLA/crossfade overlap buffers."
            ),
        })

    # 9d. Clinical CPPS hoarseness / vocoder periodicity collapse R&D action (respects breathy source & singing BGM)
    cpps_rec = dsp.get("cpps_db")
    cpps_rec_thr = 8.5 if is_singing_rec else 9.5
    src_cpps_rec = (source.dsp or {}).get("cpps_db") if (source is not None and not target.is_source) else None
    cpps_rec_inherited = (
        src_cpps_rec is not None
        and cpps_rec is not None
        and math.isfinite(float(src_cpps_rec))
        and math.isfinite(float(cpps_rec))
        and float(src_cpps_rec) > 0.0
        and float(src_cpps_rec) < (cpps_rec_thr + 1.0)
        and (float(src_cpps_rec) - float(cpps_rec)) <= 1.2
    )
    if (
        not target.is_source
        and not (is_singing_rec and rec_bgm_flag)
        and not cpps_rec_inherited
        and cpps_rec is not None
        and math.isfinite(float(cpps_rec))
        and 0.0 < float(cpps_rec) < cpps_rec_thr
    ):
        recs.append({
            "severity": "high",
            "tag": "高优必改" if is_zh else "HIGH PRIORITY",
            "title": "修复人声沙哑气声与声码器谐波周期性崩塌" if is_zh else "Restore Harmonic Periodicity & Reduce Hoarseness",
            "evidence": (
                f"临床 CPPS {float(cpps_rec):.1f} dB（健康基准 ≥ {cpps_rec_thr:.1f} dB）"
                if is_zh
                else f"Clinical CPPS {float(cpps_rec):.1f} dB (healthy target ≥ {cpps_rec_thr:.1f} dB)"
            ),
            "action": (
                "排查神经声码器谐波激励权重与清浊音门控（UV/V），减少非周期噪底渗入浊音段以恢复通透真人颗粒感。"
                if is_zh
                else "Inspect neural vocoder harmonic excitation and UV/V gating to suppress aperiodic noise bleed into voiced segments."
            ),
        })

    # 10. Core strengths to protect
    strength_notes: List[str] = []
    if peer is not None:
        for k, _, _ in GROUP_META:
            vt = target.dim_scores.get(k)
            vp = peer.dim_scores.get(k)
            if vt is not None and vp is not None and (vt - vp) >= 0.20:
                from .i18n import tr

                strength_notes.append(f"{tr(f'grp.{k}')} +{vt - vp:.2f}")
    elif any(m.get(mk) is not None and float(m[mk]) >= 4.0 for mk in ("utmosv2_mos", "distillmos_mos", "scoreq_mos", "singmos_mos", "nisqa_tts_mos")):
        for mk, lbl in (("singmos_mos", "SingMOS"), ("utmosv2_mos", "UTMOSv2"), ("distillmos_mos", "DistillMOS"), ("scoreq_mos", "SCOREQ"), ("nisqa_tts_mos", "NISQA-TTS")):
            if m.get(mk) is not None and float(m[mk]) >= 4.0:
                strength_notes.append(f"{lbl} {float(m[mk]):.2f}")
                break

    if strength_notes:
        if is_zh:
            recs.append({
                "severity": "strength",
                "tag": "保持优势",
                "title": "当前模型核心优势明显",
                "evidence": "、".join(strength_notes),
                "action": "后续调参请锁定此优势区间不要回退。",
            })
        else:
            recs.append({
                "severity": "strength",
                "tag": "STRENGTH",
                "title": "Strong Advantage to Preserve",
                "evidence": ", ".join(strength_notes),
                "action": "Keep these dimensions intact while addressing higher-priority items.",
            })

    if not recs:
        cov_t = get_result_eval_coverage(target)
        tot_disp = display_total_score(target)
        mid_hnr_valid = mid_hnr is not None and math.isfinite(float(mid_hnr))
        if (not cov_t["rank_eligible"]) or tot_disp is None:
            ev_bits: List[str] = []
            if cov_t["has_failed_engines"]:
                fail_names = ", ".join(sorted((cov_t.get("failed_engines") or {}).keys()))
                ev_bits.append(f"失败引擎: {fail_names}" if is_zh else f"Failed engines: {fail_names}")
            ev_bits.append(
                f"有效维度 {cov_t['dim_count']}/{cov_t['expected_dim_count']}"
                if is_zh
                else f"Active dims {cov_t['dim_count']}/{cov_t['expected_dim_count']}"
            )
            if mid_hnr_valid:
                ev_bits.append(f"MidHNR {float(mid_hnr):+.1f} dB")
            if cov_t["has_failed_engines"]:
                sev_fb = "high"
                tag_fb = "评测未完成" if is_zh else "INCOMPLETE"
                title_fb = "暂无足够依据（部分评测引擎失败）" if is_zh else "Insufficient Evidence (Engine Failure)"
                act_fb = (
                    "请检查输入音频、模型缓存及引擎错误提示后重新评测。"
                    if is_zh
                    else "Check input audio, model cache, and engine errors, then re-run evaluation."
                )
            elif cov_t["dim_count"] == 0:
                sev_fb = "medium"
                tag_fb = "暂无依据" if is_zh else "NO EVIDENCE"
                title_fb = "暂无足够依据给出健康或调优结论" if is_zh else "Insufficient Evidence for Health or Tuning Verdict"
                act_fb = (
                    "请检查音频是否静音/损坏以及已启用评测引擎状态，确认后重测。"
                    if is_zh
                    else "Check whether the input audio is silent/corrupted and verify enabled engines, then re-run."
                )
            else:
                sev_fb = "medium"
                tag_fb = "证据不全" if is_zh else "PARTIAL"
                title_fb = (
                    f"仅获取到部分维度（{cov_t['dim_count']}/{cov_t['expected_dim_count']}），暂无完整结论"
                    if is_zh
                    else f"Partial Evidence Only ({cov_t['dim_count']}/{cov_t['expected_dim_count']} dims)"
                )
                act_fb = (
                    "当前仅可参考已测分项；请启用缺失维度对应引擎后重测以获取完整调优建议。"
                    if is_zh
                    else "Inspect measured sub-scores only; enable missing-dimension engines and re-run for full advice."
                )
            recs.append({
                "severity": sev_fb,
                "tag": tag_fb,
                "title": title_fb,
                "evidence": " · ".join(ev_bits),
                "action": act_fb,
            })
        else:
            ev_ok = (
                f"总分 {tot_disp:.3f}" + (f" · MidHNR {float(mid_hnr):+.1f} dB" if mid_hnr_valid else "")
                if is_zh
                else f"Total {tot_disp:.3f}" + (f" · MidHNR {float(mid_hnr):+.1f} dB" if mid_hnr_valid else "")
            )
            recs.append({
                "severity": "strength",
                "tag": "表现均衡" if is_zh else "BALANCED",
                "title": "各项客观与声学指标健康均衡" if is_zh else "Balanced Acoustic & Perceptual Health",
                "evidence": ev_ok,
                "action": "可结合盲测听感微调权重或做细节打磨。" if is_zh else "Fine-tune with double-blind human weights as needed.",
            })
    return recs


def find_closest_comparable_peer(
    target: SampleEvalResult,
    candidates: List[SampleEvalResult],
    cfg: Optional[dict] = None,
) -> Optional[SampleEvalResult]:
    """Return the rank-eligible comparable candidate with smallest total_score distance to target."""
    if not is_result_rank_eligible(target, cfg):
        return None
    t_tot = _finite_float(display_total_score(target, cfg))
    if t_tot is None:
        return None
    t_uid = get_sample_uid(target)
    best_peer: Optional[SampleEvalResult] = None
    best_diff: Optional[float] = None
    for idx, cand in enumerate(candidates or []):
        if cand is target or getattr(cand, "is_source", False):
            continue
        if get_sample_uid(cand, idx) == t_uid and (cand.path == target.path and cand.name == target.name):
            continue
        if not are_results_comparable(target, cand, cfg):
            continue
        c_tot = _finite_float(display_total_score(cand, cfg))
        if c_tot is None:
            continue
        diff = abs(t_tot - c_tot)
        if best_diff is None or diff < best_diff:
            best_diff = diff
            best_peer = cand
    return best_peer


def build_listening_evidence_summary(
    target: SampleEvalResult,
    source: Optional[SampleEvalResult] = None,
    peer: Optional[SampleEvalResult] = None,
    cfg: Optional[dict] = None,
    all_candidates: Optional[List[SampleEvalResult]] = None,
) -> Dict[str, Any]:
    """Build listener-first plain summary, 3-bucket attribution boundaries, real audition segment & next action."""
    from .diagnostics_ai import detect_timeline_anomalies
    from .i18n import get_ui_language, tr

    is_zh = get_ui_language() == "zh"
    cov = get_result_eval_coverage(target, cfg)
    tot = _finite_float(display_total_score(target, cfg))
    target_ct = get_result_content_type(target, cfg)
    same_src = (
        source
        if (source is not None and not target.is_source and get_result_content_type(source, cfg) == target_ct)
        else None
    )

    if peer is None and all_candidates is not None and not target.is_source:
        peer = find_closest_comparable_peer(target, all_candidates, cfg)

    # 1. Honest 3-bucket attribution boundaries
    attr = target.defect_attribution if isinstance(target.defect_attribution, dict) else attribute_sample_defects(target, same_src, cfg)
    new_in_vc = [str(x.get("message", "")) for x in (attr.get("model_issues") or []) if x.get("message")]
    inherited = [str(x.get("message", "")) for x in (attr.get("source_inherited") or []) if x.get("message")]
    attr_unknown_alerts = [str(x.get("message", "")) for x in (attr.get("unattributed_or_unknown") or []) if x.get("message")]
    boundary_notes: List[str] = []

    dsp = target.dsp or {}
    rm = target.raw_metrics or {}
    if not target.is_source:
        # Source presence boundary
        if same_src is None:
            has_src_in = bool(dsp.get("has_source_input")) if "has_source_input" in dsp else False
            if source is not None and get_result_content_type(source, cfg) != target_ct:
                boundary_notes.append(tr("cmp.ev_unk_cross_domain_src"))
            elif has_src_in:
                boundary_notes.append(tr("cmp.ev_unk_src_failed"))
            else:
                boundary_notes.append(tr("cmp.ev_unk_no_src"))
        else:
            src_cov = get_result_eval_coverage(same_src, cfg)
            if not src_cov["rank_eligible"]:
                boundary_notes.append(tr("cmp.ev_unk_src_incomplete"))

        # Target speaker reference 3-state boundary (with legacy fallback)
        has_any_tgt_sim = _has_any_finite_metric(rm, ("tgt_speaker_sim", "wavlm_tgt_sim", "redimnet2_tgt_sim"))
        if "has_target_ref_input" in dsp:
            has_tgt_in = bool(dsp.get("has_target_ref_input"))
            if not has_tgt_in:
                boundary_notes.append(tr("cmp.ev_unk_no_tgt_ref"))
            elif not has_any_tgt_sim:
                boundary_notes.append(tr("cmp.ev_unk_tgt_unmeasured"))
        else:
            if not has_any_tgt_sim:
                boundary_notes.append(tr("cmp.ev_unk_tgt_legacy"))

    # Missing dims / failed engines boundary
    if cov["has_failed_engines"]:
        fail_names = ", ".join(sorted((cov.get("failed_engines") or {}).keys()))
        boundary_notes.append(tr("cmp.ev_unk_failed_engines", names=fail_names))
    if cov["missing_dims"]:
        boundary_notes.append(tr("cmp.ev_unk_missing_dims", n=cov["dim_count"], m=cov["expected_dim_count"]))

    unknown_items = attr_unknown_alerts + boundary_notes

    # 2. Close-score peer check (0.08 blind suggestion threshold with float tolerance)
    close_peer_info: Optional[Dict[str, Any]] = None
    if (
        peer is not None
        and not target.is_source
        and tot is not None
        and are_results_comparable(target, peer, cfg)
    ):
        p_tot = _finite_float(display_total_score(peer, cfg))
        if p_tot is not None:
            diff_abs = abs(tot - p_tot)
            if diff_abs <= (BLIND_SUGGEST_MARGIN + 1e-9):
                close_peer_info = {
                    "name": peer.name,
                    "path": peer.path,
                    "sample_uid": get_sample_uid(peer),
                    "score_diff": round(diff_abs, 4),
                    "peer_score": round(p_tot, 4),
                }

    # 3. Real timestamped audition segment (bidirectional min-window expansion; NEVER fabricate timestamps)
    dur = _finite_float(dsp.get("duration_sec"))
    audition_segment: Optional[Dict[str, Any]] = None
    whole_clip_only = True
    if dur is not None and dur > 0.25:
        anoms = detect_timeline_anomalies(target, content_type=target_ct, source_ref=same_src)
        valid_anoms: List[Dict[str, Any]] = []
        for a in anoms:
            st = _finite_float(a.get("start_sec"))
            en = _finite_float(a.get("end_sec"))
            if st is None:
                continue
            if en is None:
                en = st
            if st < 0.0 or en < st or st > dur:
                continue
            en_c = min(en, dur)
            valid_anoms.append({**a, "_st": st, "_en": en_c})
        if valid_anoms:
            # Prefer non-source_inherited anomalies (model_introduced first, then unattributed, then inherited)
            def _anom_prio(item: Dict[str, Any]) -> Tuple[int, float]:
                org = str(item.get("origin") or "unattributed")
                rank = 0 if org == "model_introduced" else (1 if org == "unattributed" else 2)
                return (rank, float(item["_st"]))

            picked = sorted(valid_anoms, key=_anom_prio)[0]
            min_win = min(0.8, dur)
            lo = max(0.0, min(float(picked["_st"]), dur))
            hi = max(lo, min(float(picked["_en"]), dur))
            focus = round(0.5 * (lo + hi), 3)
            if (hi - lo) < min_win:
                mid = 0.5 * (lo + hi)
                lo = mid - 0.5 * min_win
                hi = mid + 0.5 * min_win
                if lo < 0.0:
                    hi = min(dur, hi - lo)
                    lo = 0.0
                if hi > dur:
                    lo = max(0.0, lo - (hi - dur))
                    hi = dur
            audition_segment = {
                "raw_start_sec": round(lo, 3),
                "raw_end_sec": round(hi, 3),
                "raw_focus_sec": focus,
                "duration_sec": round(dur, 3),
                "label": str(picked.get("type") or ""),
                "origin": str(picked.get("origin") or "unattributed"),
                "whole_clip_only": False,
            }
            whole_clip_only = False

    # 4. Plain-language listener verdict & next action (no raw MidHNR/CPPS jargon in headline!)
    if (not cov["rank_eligible"]) or tot is None:
        if cov["has_failed_engines"]:
            verdict_line = tr("cmp.ev_verdict_failed")
        elif cov["dim_count"] == 0:
            verdict_line = tr("cmp.ev_verdict_no_evidence")
        else:
            verdict_line = tr("cmp.ev_verdict_partial", n=cov["dim_count"], m=cov["expected_dim_count"])
        next_action = tr("cmp.ev_next_retest")
    elif close_peer_info is not None:
        verdict_line = tr("cmp.ev_verdict_close", peer=close_peer_info["name"], diff=close_peer_info["score_diff"])
        next_action = tr("cmp.ev_next_blind")
    elif new_in_vc:
        verdict_line = tr("cmp.ev_verdict_vc_issues", n=len(new_in_vc))
        next_action = tr("cmp.ev_next_replay") if audition_segment is not None else tr("cmp.ev_next_replay_full")
    elif attr_unknown_alerts and not new_in_vc and bool(attr.get("has_source")):
        verdict_line = tr("cmp.ev_verdict_unattributed", n=len(attr_unknown_alerts))
        next_action = tr("cmp.ev_next_replay") if audition_segment is not None else tr("cmp.ev_next_replay_full")
    elif inherited and not new_in_vc and not attr_unknown_alerts:
        verdict_line = tr("cmp.ev_verdict_src_only", n=len(inherited))
        next_action = tr("cmp.ev_next_replay_full")
    elif tot >= 4.0:
        verdict_line = tr("cmp.ev_verdict_good", score=tot)
        next_action = tr("cmp.ev_next_replay_full") if whole_clip_only else tr("cmp.ev_next_replay")
    elif tot >= 3.2:
        verdict_line = tr("cmp.ev_verdict_ok", score=tot)
        next_action = tr("cmp.ev_next_replay") if audition_segment is not None else tr("cmp.ev_next_replay_full")
    else:
        verdict_line = tr("cmp.ev_verdict_weak", score=tot)
        next_action = tr("cmp.ev_next_replay") if audition_segment is not None else tr("cmp.ev_next_replay_full")

    return {
        "sample_uid": get_sample_uid(target),
        "verdict_line": verdict_line,
        "attribution_buckets": {
            "new_in_vc": new_in_vc,
            "inherited_from_source": inherited,
            "unknown_or_unmeasured": unknown_items,
            "unattributed_alerts": attr_unknown_alerts,
            "boundary_notes": boundary_notes,
        },
        "audition_segment": audition_segment,
        "whole_clip_only": whole_clip_only,
        "close_peer": close_peer_info,
        "next_action": next_action,
        "is_zh": is_zh,
    }


def generate_plain_summary(results: List[SampleEvalResult], cfg: dict) -> Dict[str, Any]:
    """Generate human-readable one-line conclusion & key bullets (localized via vc_eval.i18n)."""
    from .i18n import tr

    if not results:
        return {
            "headline": tr("cmp.kpi_idle_title"),
            "bullets": [],
            "recommendations": [],
            "fairness_warnings": [],
            "source_quality_note": None,
            "is_mixed_domains": False,
            "domain_summaries": {},
            "has_valid_winner": False,
        }

    vcs = [r for r in results if not r.is_source]
    srcs = [r for r in results if r.is_source]
    src_by_ct: Dict[str, SampleEvalResult] = {get_result_content_type(r, cfg): r for r in srcs}
    fairness_warnings = check_input_fairness(results)
    pool = vcs if vcs else results
    margin = float(cfg.get("pairwise", {}).get("total_tie_margin", 0.04))

    eligible_all = [r for r in pool if is_result_rank_eligible(r, cfg)]
    excluded_all = [r for r in pool if not is_result_rank_eligible(r, cfg)]
    bullets: List[str] = []

    if excluded_all:
        ex_labels = []
        for ex in excluded_all[:5]:
            cov = get_result_eval_coverage(ex, cfg)
            if cov["has_failed_engines"]:
                ex_labels.append(f"{ex.name}[{tr('cmp.engine_failed_badge')}]")
            elif cov["dim_count"] == 0:
                ex_labels.append(f"{ex.name}[{tr('cmp.no_evidence_badge')}]")
            else:
                ex_labels.append(f"{ex.name}[{tr('cmp.partial_badge', n=cov['dim_count'], m=cov['expected_dim_count'])}]")
        bullets.append(tr("sum.incomplete_excluded", items=", ".join(ex_labels)))

    # Detect mixed speech + singing candidates -> group strictly by task domain, NEVER crown a cross-domain winner
    vc_domains = sorted({get_result_content_type(r, cfg) for r in pool})
    is_mixed_domains = len(vc_domains) > 1
    domain_summaries: Dict[str, Dict[str, Any]] = {}

    if not eligible_all:
        for fw in fairness_warnings:
            if fw.get("severity") == "warning":
                bullets.append(tr("fair.bullet_fmt", msg=fw["message"], advice=fw["advice"]))
        return {
            "headline": tr("sum.no_valid_evidence"),
            "bullets": bullets,
            "recommendations": [],
            "fairness_warnings": fairness_warnings,
            "source_quality_note": None,
            "is_mixed_domains": is_mixed_domains,
            "domain_summaries": {},
            "has_valid_winner": False,
        }

    if is_mixed_domains:
        group_parts: List[str] = []
        for dom in ("speech", "singing"):
            dom_rows = [r for r in pool if get_result_content_type(r, cfg) == dom]
            if not dom_rows:
                continue
            dom_lbl = tr("cmp.type_badge_singing") if dom == "singing" else tr("cmp.type_badge_speech")
            dom_elig = sorted(
                [r for r in dom_rows if is_result_rank_eligible(r, cfg)],
                key=lambda r: float(r.total_score or 0.0),
                reverse=True,
            )
            if not dom_elig:
                group_parts.append(tr("sum.group_no_comparable", domain=dom_lbl))
                domain_summaries[dom] = {"leader": None, "leader_score": None, "eligible_count": 0, "total_count": len(dom_rows)}
                continue
            d_best = dom_elig[0]
            if len(dom_elig) >= 2 and are_results_comparable(d_best, dom_elig[1], cfg):
                d_sec = dom_elig[1]
                diff = float(d_best.total_score) - float(d_sec.total_score)
                if abs(diff) <= margin:
                    group_parts.append(tr("sum.group_tie", domain=dom_lbl, a=d_best.name, sa=float(d_best.total_score), b=d_sec.name, sb=float(d_sec.total_score)))
                else:
                    group_parts.append(tr("sum.group_lead", domain=dom_lbl, a=d_best.name, sa=float(d_best.total_score)))
            else:
                group_parts.append(tr("sum.group_single", domain=dom_lbl, a=d_best.name, sa=float(d_best.total_score)))
            domain_summaries[dom] = {
                "leader": d_best.name,
                "leader_score": float(d_best.total_score),
                "leader_grade": display_grade(d_best, cfg),
                "eligible_count": len(dom_elig),
                "total_count": len(dom_rows),
            }
            dom_src = src_by_ct.get(dom)
            if dom_src is not None and are_results_comparable(d_best, dom_src, cfg):
                gap_d = float(dom_src.total_score) - float(d_best.total_score)
                bullets.append(f"[{dom_lbl}] " + tr("sum.src_ref", s=float(dom_src.total_score), gap=gap_d, deid=""))

        capped_vcs = [r for r in eligible_all if str((r.dsp or {}).get("deid_gate_status") or "") in ("G1_MILD", "G2_SEVERE")]
        if capped_vcs:
            cap_items = ", ".join(
                f"{r.name}[{str(r.dsp.get('deid_gate_status'))[:2]}→{float(r.total_score):.2f}]" for r in capped_vcs
            )
            bullets.append(tr("sum.deid_capped", items=cap_items))
        for fw in fairness_warnings:
            if fw.get("severity") == "warning":
                bullets.append(tr("fair.bullet_fmt", msg=fw["message"], advice=fw["advice"]))
        return {
            "headline": tr("sum.mixed_grouped", groups=" ｜ ".join(group_parts)),
            "bullets": bullets,
            "recommendations": [],
            "fairness_warnings": fairness_warnings,
            "source_quality_note": None,
            "is_mixed_domains": True,
            "domain_summaries": domain_summaries,
            "has_valid_winner": False,
        }

    ranked = sorted(eligible_all, key=lambda r: float(r.total_score or 0.0), reverse=True)
    best = ranked[0]
    best_ct = get_result_content_type(best, cfg)
    comparable_peers = [r for r in ranked[1:] if are_results_comparable(best, r, cfg)]

    if comparable_peers:
        second = comparable_peers[0]
        diff = float(best.total_score) - float(second.total_score)
        if abs(diff) <= margin:
            headline = tr("sum.tie", a=best.name, sa=float(best.total_score), b=second.name, sb=float(second.total_score))
        else:
            headline = tr("sum.win", a=best.name, sa=float(best.total_score), b=second.name, diff=diff)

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
        headline = tr("sum.single", a=best.name, sa=float(best.total_score))

    # De-ID gate summary notes (capped warnings OR unverified without source baseline)
    capped_vcs = [r for r in ranked if str((r.dsp or {}).get("deid_gate_status") or "") in ("G1_MILD", "G2_SEVERE")]
    if capped_vcs:
        cap_items = ", ".join(
            f"{r.name}[{str(r.dsp.get('deid_gate_status'))[:2]}→{float(r.total_score):.2f}]" for r in capped_vcs
        )
        bullets.append(tr("sum.deid_capped", items=cap_items))
    elif vcs and not srcs and any(str((r.dsp or {}).get("deid_gate_status") or "") == "G_NA" for r in vcs):
        bullets.append(tr("sum.deid_na_note"))

    same_src = src_by_ct.get(best_ct)
    if same_src is not None and best is not same_src and are_results_comparable(best, same_src, cfg):
        s0 = same_src
        gap = float(s0.total_score) - float(best.total_score)
        primary_sims = [
            float(v)
            for v in (best.raw_metrics.get("src_speaker_sim"), best.raw_metrics.get("redimnet2_src_sim"))
            if v is not None and math.isfinite(float(v))
        ]
        wlm_only = best.raw_metrics.get("wavlm_src_sim")
        gate_b = str((best.dsp or {}).get("deid_gate_status") or best.raw_metrics.get("deid_gate_status") or "")
        deid_txt = ""
        if gate_b == "G_EXEMPT":
            deid_txt = ""
        elif primary_sims:
            eff_sim = max(primary_sims)
            if gate_b in ("G1_MILD", "G2_SEVERE"):
                deid_txt = tr("sum.deid_risk", sim=eff_sim)
            elif eff_sim < 0.25:
                deid_txt = tr("sum.deid_full", sim=eff_sim)
            elif eff_sim < 0.50:
                deid_txt = tr("sum.deid_good", sim=eff_sim)
            else:
                deid_txt = tr("sum.deid_risk", sim=eff_sim)
        elif wlm_only is not None and math.isfinite(float(wlm_only)):
            eff_sim = float(wlm_only)
            if gate_b in ("G1_MILD", "G2_SEVERE"):
                deid_txt = tr("sum.deid_risk", sim=eff_sim)
            elif eff_sim < 0.65:
                deid_txt = tr("sum.deid_full", sim=eff_sim)
            elif eff_sim < 0.78:
                deid_txt = tr("sum.deid_good", sim=eff_sim)
            else:
                deid_txt = tr("sum.deid_risk", sim=eff_sim)
        bullets.append(tr("sum.src_ref", s=float(s0.total_score), gap=gap, deid=deid_txt))
        if float(s0.total_score) < 3.50:
            rel_best = best.relative_to_source or classify_relative_to_source(float(best.total_score), float(s0.total_score))
            rel_lbl = tr(rel_best["label_key"])
            bullets.append(tr("sum.low_src_note", s=float(s0.total_score), rel_lbl=rel_lbl, delta=rel_best["delta"]))

    for fw in fairness_warnings:
        if fw.get("severity") == "warning":
            bullets.append(tr("fair.bullet_fmt", msg=fw["message"], advice=fw["advice"]))

    attr_best = best.defect_attribution if isinstance(best.defect_attribution, dict) else None
    if attr_best is not None:
        m_issues = attr_best.get("model_issues") or []
        u_issues = attr_best.get("unattributed_or_unknown") or []
        s_inh = attr_best.get("source_inherited") or []
        if m_issues:
            bullets.append(tr("sum.alerts", name=best.name, alerts="; ".join(x["message"] for x in m_issues[:3])))
        elif u_issues:
            bullets.append(tr("sum.unattributed_alerts", name=best.name, n=len(u_issues), alerts="; ".join(x["message"] for x in u_issues[:2])))
        elif s_inh:
            bullets.append(tr("sum.source_only_issues", name=best.name, n=len(s_inh)))
        else:
            bullets.append(tr("sum.healthy", name=best.name))
    elif best.diagnostics:
        bullets.append(tr("sum.unattributed_alerts", name=best.name, n=len(best.diagnostics), alerts="; ".join(best.diagnostics[:2])))
    else:
        bullets.append(tr("sum.healthy", name=best.name))

    src_ref = same_src if (same_src is not None and best is not same_src and are_results_comparable(best, same_src, cfg)) else None
    peer_ref = comparable_peers[0] if comparable_peers else None
    recs = build_actionable_recommendations(best, source=src_ref, peer=peer_ref)
    low_src_note = None
    if src_ref is not None and float(src_ref.total_score) < 3.50:
        rel_b = best.relative_to_source or classify_relative_to_source(float(best.total_score), float(src_ref.total_score))
        low_src_note = tr("sum.low_src_note", s=float(src_ref.total_score), rel_lbl=tr(rel_b["label_key"]), delta=rel_b["delta"])
    return {
        "headline": headline,
        "bullets": bullets,
        "recommendations": recs,
        "fairness_warnings": fairness_warnings,
        "source_quality_note": low_src_note,
        "is_mixed_domains": False,
        "domain_summaries": {
            best_ct: {
                "leader": best.name,
                "leader_score": float(best.total_score),
                "leader_grade": display_grade(best, cfg),
                "eligible_count": len(ranked),
                "total_count": len(pool),
            }
        },
        "has_valid_winner": True,
    }
