"""Multi-dimensional Batch Analytics (System x Condition x Language x Gender x Bucket), Paired Wilcoxon Significance, S8 Hallucination, & Pareto Frontier."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

from .scoring import SampleEvalResult

KNOWN_LANGS = ("zh", "en", "ru", "pt", "es", "ja", "ko", "fr", "de", "id", "vi", "th", "ar")

_BUCKET_PATTERNS: Tuple[Tuple[str, str], ...] = (
    ("M2F", r"(?:^|[/_.-])(?:m2f|male2female|male_to_female|man2woman)(?:[/_.-]|$)"),
    ("F2M", r"(?:^|[/_.-])(?:f2m|female2male|female_to_male|woman2man)(?:[/_.-]|$)"),
    ("M2M", r"(?:^|[/_.-])(?:m2m|male2male|male_to_male)(?:[/_.-]|$)"),
    ("F2F", r"(?:^|[/_.-])(?:f2f|female2female|female_to_female)(?:[/_.-]|$)"),
    ("CrossGender", r"(?:^|[/_.-])(?:crossgender|cross_gender|cross-gender)(?:[/_.-]|$)"),
    ("SameGender", r"(?:^|[/_.-])(?:samegender|same_gender|same-gender)(?:[/_.-]|$)"),
)


def parse_sample_metadata(name: str, path: str = "") -> Dict[str, str]:
    """Infer condition (S1..S8), language code, speaker gender (M/F/U), and conversion difficulty bucket."""
    norm_path = str(path or "").replace("\\", "/")
    joined = f"{name}/{Path(norm_path).name if norm_path else ''}"
    joined_full = f"{name}/{norm_path}"

    m_cond = re.search(r"(?:^|[/_.-])(S[1-8])(?:[/_.-]|$)", joined_full, re.IGNORECASE)
    if m_cond:
        cond = m_cond.group(1).upper()
    elif re.search(r"noise[_-]?only", joined_full, re.IGNORECASE):
        cond = "S8"
    else:
        cond = "Other"

    m_lang = re.search(rf"(?:^|[/_.-])({'|'.join(KNOWN_LANGS)})(?:[_.-]|$)", joined, re.IGNORECASE)
    lang = m_lang.group(1).lower() if m_lang else "unknown"

    m_gen = re.search(r"(?:^|[/_.-])(M|F|male|female)(?:[_.-]|$)", joined)
    if not m_gen:
        m_gen = re.search(r"(?:^|[/_.-])(male|female)(?:[_.-]|$)", joined, re.IGNORECASE)
    gender = "U"
    if m_gen:
        tok = m_gen.group(1).upper()
        gender = "M" if tok in ("M", "MALE") else ("F" if tok in ("F", "FEMALE") else "U")

    bucket = "Unspecified"
    for b_label, pat in _BUCKET_PATTERNS:
        if re.search(pat, joined_full, re.IGNORECASE):
            bucket = b_label
            break

    return {"condition": cond, "language": lang, "gender": gender, "bucket": bucket}


def _paired_clip_key(r: SampleEvalResult) -> str:
    """Canonical clip stem used to pair identical test utterances across compared systems."""
    nm = str(r.name or "").replace("\\", "/").strip()
    grp = str(r.group or "").strip()
    if grp and nm.lower().startswith(grp.lower() + "/"):
        nm = nm[len(grp) + 1 :]
    elif grp and nm.lower().startswith(grp.lower() + ":"):
        nm = nm[len(grp) + 1 :]
    base = Path(nm).stem if nm else ""
    if (not base or base.lower() == grp.lower()) and r.path:
        base = Path(str(r.path)).stem
    base_low = base.strip().lower()
    if not base_low:
        return ""
    meta = parse_sample_metadata(r.name, r.path)
    cond = meta.get("condition", "Other")
    # Preserve condition prefix when bare filenames (e.g. S1/01.wav vs S2/01.wav) would otherwise collide
    if cond != "Other" and cond.lower() not in base_low:
        return f"{cond.lower()}/{base_low}"
    return base_low


def compute_pairwise_significance(
    results: List[SampleEvalResult],
    system_order: Optional[List[str]] = None,
    tie_margin: float = 0.04,
    n_bootstrap: int = 1000,
    seed: int = 42,
    exclude_s8: bool = True,
) -> List[Dict[str, Any]]:
    """Compute paired Wilcoxon signed-rank p-value, deterministic 95% Bootstrap CI, and clip-level W/T/L."""
    vcs = [r for r in results if not r.is_source]
    if exclude_s8:
        speech_only = [r for r in vcs if parse_sample_metadata(r.name, r.path)["condition"] != "S8"]
        if speech_only:
            vcs = speech_only
    by_sys_clip: Dict[str, Dict[str, List[float]]] = defaultdict(lambda: defaultdict(list))
    for r in vcs:
        ck = _paired_clip_key(r)
        if ck:
            by_sys_clip[r.group][ck].append(float(r.total_score))

    systems = list(system_order) if system_order else sorted(by_sys_clip.keys())
    systems = [s for s in systems if s in by_sys_clip]
    if len(systems) < 2:
        return []

    collapsed: Dict[str, Dict[str, float]] = {
        s: {ck: float(np.mean(vals)) for ck, vals in by_sys_clip[s].items()}
        for s in systems
    }

    pairs_out: List[Dict[str, Any]] = []
    for i in range(len(systems)):
        for j in range(i + 1, len(systems)):
            sa, sb = systems[i], systems[j]
            common = sorted(set(collapsed[sa].keys()) & set(collapsed[sb].keys()))
            if len(common) < 5:
                continue
            va = np.array([collapsed[sa][k] for k in common], dtype=np.float64)
            vb = np.array([collapsed[sb][k] for k in common], dtype=np.float64)
            diffs = va - vb
            mean_diff = float(np.mean(diffs))

            # Paired two-sided Wilcoxon signed-rank test (handles exact zero-diff ties safely)
            if np.all(np.abs(diffs) < 1e-12):
                p_val = 1.0
            else:
                try:
                    stat = wilcoxon(diffs, zero_method="wilcox", alternative="two-sided")
                    p_val = float(stat.pvalue) if not np.isnan(stat.pvalue) else 1.0
                except ValueError:
                    p_val = 1.0

            # Deterministic 95% Bootstrap confidence interval for mean difference
            rng = np.random.default_rng(int(seed))
            idx_b = rng.integers(0, len(diffs), size=(max(100, int(n_bootstrap)), len(diffs)))
            boot_means = np.mean(diffs[idx_b], axis=1)
            ci_lo = float(np.percentile(boot_means, 2.5))
            ci_hi = float(np.percentile(boot_means, 97.5))

            wins_a = int(np.sum(diffs > float(tie_margin)))
            losses_a = int(np.sum(diffs < -float(tie_margin)))
            ties = int(len(diffs) - wins_a - losses_a)

            pairs_out.append({
                "sys_a": sa,
                "sys_b": sb,
                "n_paired": len(common),
                "mean_a": round(float(np.mean(va)), 4),
                "mean_b": round(float(np.mean(vb)), 4),
                "mean_diff": round(mean_diff, 4),
                "ci95_low": round(ci_lo, 4),
                "ci95_high": round(ci_hi, 4),
                "wilcoxon_p": round(p_val, 6),
                "wilcoxon_p_adj": round(p_val, 6),
                "significant_p05": bool(p_val < 0.05),
                "significant_p05_adj": bool(p_val < 0.05),
                "underpowered_n_lt_6": len(common) < 6,
                "practical_significant": False,
                "wins_a": wins_a,
                "ties": ties,
                "losses_a": losses_a,
            })

    # Holm-Bonferroni family-wise error rate adjustment across all tested system pairs
    if pairs_out:
        m_pairs = len(pairs_out)
        order_idx = sorted(range(m_pairs), key=lambda k: pairs_out[k]["wilcoxon_p"])
        prev_adj = 0.0
        for rank_k, p_i in enumerate(order_idx):
            raw_p = float(pairs_out[p_i]["wilcoxon_p"])
            adj_p = min(1.0, max(prev_adj, raw_p * float(m_pairs - rank_k)))
            prev_adj = adj_p
            pairs_out[p_i]["wilcoxon_p_adj"] = round(adj_p, 6)
            pairs_out[p_i]["significant_p05_adj"] = bool(adj_p < 0.05)
            pairs_out[p_i]["practical_significant"] = bool(
                adj_p < 0.05 and abs(float(pairs_out[p_i]["mean_diff"])) > float(tie_margin)
            )

    return pairs_out


def load_system_capture_perf(folder: str | Path) -> Dict[str, Any]:
    """Read optional `capture_summary.json` produced by Test Wizard Loopback/Live capture."""
    p = Path(folder)
    for cand in (p / "capture_summary.json", p.parent / "capture_summary.json"):
        if cand.is_file():
            try:
                data = json.loads(cand.read_text(encoding="utf-8"))
                perf = data.get("process_perf") or {}
                return {
                    "avg_latency_ms": float(data.get("avg_latency_ms")) if data.get("avg_latency_ms") is not None else None,
                    "p95_latency_ms": float(data.get("p95_latency_ms")) if data.get("p95_latency_ms") is not None else None,
                    "latency_grade": str(data.get("latency_grade") or "-"),
                    "cpu_avg_pct": float(perf.get("cpu_avg_pct")) if perf.get("cpu_avg_pct") is not None else None,
                    "gpu_avg_pct": float(perf.get("gpu_avg_pct")) if perf.get("gpu_avg_pct") is not None else None,
                    "ram_peak_mb": float(perf.get("ram_peak_mb")) if perf.get("ram_peak_mb") is not None else None,
                }
            except Exception:
                pass
    return {
        "avg_latency_ms": None,
        "p95_latency_ms": None,
        "latency_grade": "-",
        "cpu_avg_pct": None,
        "gpu_avg_pct": None,
        "ram_peak_mb": None,
    }


def compute_pareto_frontier(points: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Mark systems on the non-dominated Quality (max) x Latency (min) Pareto frontier."""
    valid = [pt for pt in points if pt.get("avg_latency_ms") is not None and pt.get("total_score") is not None]
    for pt in points:
        pt["is_pareto"] = False
    for pt in valid:
        q = float(pt["total_score"])
        lat = float(pt["avg_latency_ms"])
        dominated = any(
            (other is not pt)
            and float(other["total_score"]) >= q
            and float(other["avg_latency_ms"]) <= lat
            and (float(other["total_score"]) > q or float(other["avg_latency_ms"]) < lat)
            for other in valid
        )
        pt["is_pareto"] = not dominated
    return points


def build_batch_analytics(
    results: List[SampleEvalResult],
    system_dirs: Optional[Dict[str, str]] = None,
    tie_margin: float = 0.04,
) -> Dict[str, Any]:
    """Aggregate batch results by System, Condition (S1-S8), Language, Gender, Conversion Bucket, S8 Hallucination, Paired Wilcoxon, and Pareto."""
    vcs = [r for r in results if not r.is_source]
    by_sys_all: Dict[str, List[SampleEvalResult]] = defaultdict(list)
    by_sys_speech: Dict[str, List[SampleEvalResult]] = defaultdict(list)
    by_cond_sys: Dict[tuple, List[float]] = defaultdict(list)
    by_lang_sys: Dict[tuple, List[float]] = defaultdict(list)
    by_gen_sys: Dict[tuple, List[float]] = defaultdict(list)
    by_bucket_sys: Dict[tuple, List[float]] = defaultdict(list)
    s8_by_sys: Dict[str, List[SampleEvalResult]] = defaultdict(list)

    for r in vcs:
        by_sys_all[r.group].append(r)
        meta = parse_sample_metadata(r.name, r.path)
        if meta["condition"] == "S8":
            # S8 noise-only clips expect silence; isolate them from speech MOS means & Wilcoxon tests
            s8_by_sys[r.group].append(r)
            continue
        by_sys_speech[r.group].append(r)
        by_cond_sys[(meta["condition"], r.group)].append(r.total_score)
        by_lang_sys[(meta["language"], r.group)].append(r.total_score)
        by_gen_sys[(meta["gender"], r.group)].append(r.total_score)
        by_bucket_sys[(meta["bucket"], r.group)].append(r.total_score)

    def _mean_dim(rows: List[SampleEvalResult], dim: str) -> Optional[float]:
        vals = [float(x.dim_scores[dim]) for x in rows if x.dim_scores.get(dim) is not None]
        return round(float(np.mean(vals)), 4) if vals else None

    sys_dirs = system_dirs or {}
    summary: List[Dict[str, Any]] = []
    for grp, all_rows in by_sys_all.items():
        # Never allow S8 noise-only clips to contaminate speech total_score even when speech_count == 0
        speech_rows = list(by_sys_speech.get(grp) or [])
        s8_rows = s8_by_sys.get(grp) or []
        perf = load_system_capture_perf(sys_dirs[grp]) if grp in sys_dirs else load_system_capture_perf(Path(all_rows[0].path).parent)
        mean_tot = round(float(np.mean([r.total_score for r in speech_rows])), 4) if speech_rows else 0.0
        g2_cnt = sum(1 for r in speech_rows if str((r.dsp or {}).get("deid_gate_status") or "") == "G2_SEVERE")
        g1_cnt = sum(1 for r in speech_rows if str((r.dsp or {}).get("deid_gate_status") or "") == "G1_MILD")
        s8_vpct: Optional[float] = None
        s8_pass: Optional[bool] = None
        if s8_rows:
            vpcts_s = [float((r.dsp or {}).get("hallucination_voiced_pct", 0.0)) for r in s8_rows]
            fsecs_s = [float((r.dsp or {}).get("false_trigger_sec", 0.0)) for r in s8_rows]
            s8_vpct = round(float(np.mean(vpcts_s)), 2)
            s8_pass = bool(s8_vpct < 2.0 and float(np.mean(fsecs_s)) < 0.20)
        summary.append({
            "system": grp,
            "count": len(speech_rows),
            "speech_count": len(speech_rows),
            "s8_count": len(s8_rows),
            "s8_only": len(speech_rows) == 0 and len(s8_rows) > 0,
            "s8_hallucination_pct": s8_vpct,
            "s8_pass_clean": s8_pass,
            "deid_g1_count": g1_cnt,
            "deid_g2_count": g2_cnt,
            "dim_naturalness": _mean_dim(speech_rows, "naturalness"),
            "dim_acoustic": _mean_dim(speech_rows, "acoustic"),
            "dim_intelligibility": _mean_dim(speech_rows, "intelligibility"),
            "dim_stability": _mean_dim(speech_rows, "stability"),
            "total_score": mean_tot,
            **perf,
        })

    summary.sort(key=lambda x: (-x["total_score"], x["system"]))
    for idx, row in enumerate(summary, 1):
        row["rank"] = idx
    compute_pareto_frontier(summary)
    sys_order = [s["system"] for s in summary]

    def _pivot(bucket: Dict[tuple, List[float]], order_keys: Optional[List[str]] = None) -> Dict[str, Dict[str, float]]:
        keys = sorted({k[0] for k in bucket})
        if order_keys:
            keys = [k for k in order_keys if k in keys] + [k for k in keys if k not in order_keys]
        out: Dict[str, Dict[str, float]] = {}
        for dim_val in keys:
            out[dim_val] = {}
            for s in summary:
                sn = s["system"]
                vals = bucket.get((dim_val, sn))
                if vals:
                    out[dim_val][sn] = round(float(np.mean(vals)), 4)
        return out

    # S8 pure-noise hallucination / false-trigger summary (computed separately so speech gates don't skip it)
    noise_hallucination_summary: List[Dict[str, Any]] = []
    for sn in sys_order:
        s8_rows = s8_by_sys.get(sn)
        if not s8_rows:
            continue
        vpcts = [float((r.dsp or {}).get("hallucination_voiced_pct", 0.0)) for r in s8_rows]
        fsecs = [float((r.dsp or {}).get("false_trigger_sec", 0.0)) for r in s8_rows]
        peaks = [float((r.dsp or {}).get("false_trigger_peak_db", -90.0)) for r in s8_rows]
        avg_vpct = round(float(np.mean(vpcts)), 2)
        avg_fsec = round(float(np.mean(fsecs)), 3)
        max_pk = round(float(np.max(peaks)), 2)
        noise_hallucination_summary.append({
            "system": sn,
            "s8_count": len(s8_rows),
            "avg_hallucination_voiced_pct": avg_vpct,
            "avg_false_trigger_sec": avg_fsec,
            "max_false_trigger_peak_db": max_pk,
            "pass_clean": bool(avg_vpct < 2.0 and avg_fsec < 0.20),
        })

    pairwise_sig = compute_pairwise_significance(
        results,
        system_order=sys_order,
        tie_margin=tie_margin,
        n_bootstrap=1000,
        seed=42,
    )

    return {
        "system_summary": summary,
        "condition_matrix": _pivot(by_cond_sys, ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "Other"]),
        "language_matrix": _pivot(by_lang_sys),
        "gender_matrix": _pivot(by_gen_sys, ["M", "F", "U"]),
        "bucket_matrix": _pivot(by_bucket_sys, ["M2M", "M2F", "F2M", "F2F", "SameGender", "CrossGender", "Unspecified"]),
        "pairwise_significance": pairwise_sig,
        "noise_hallucination_summary": noise_hallucination_summary,
        "pareto_points": [
            {
                "system": s["system"],
                "total_score": s["total_score"],
                "avg_latency_ms": s["avg_latency_ms"],
                "cpu_avg_pct": s["cpu_avg_pct"],
                "gpu_avg_pct": s["gpu_avg_pct"],
                "is_pareto": s["is_pareto"],
            }
            for s in summary
        ],
    }


def export_batch_analytics_files(
    analytics: Dict[str, Any],
    out_dir: str | Path,
    prefix: str = "batch_report",
) -> Dict[str, str]:
    """Write `<prefix>_breakdown_matrix.csv` and `<prefix>_analytics.json` cleanly."""
    root = Path(out_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    sys_names = [s["system"] for s in analytics.get("system_summary", [])]
    rows: List[Dict[str, Any]] = []
    for axis_name, mat_key in (
        ("Condition", "condition_matrix"),
        ("Language", "language_matrix"),
        ("Gender", "gender_matrix"),
        ("Bucket", "bucket_matrix"),
    ):
        mat = analytics.get(mat_key, {})
        for slice_val, sys_scores in mat.items():
            row: Dict[str, Any] = {"axis": axis_name, "slice": slice_val}
            for sn in sys_names:
                row[sn] = sys_scores.get(sn)
            rows.append(row)

    csv_p = root / f"{prefix}_breakdown_matrix.csv"
    pd.DataFrame(rows).to_csv(csv_p, index=False, encoding="utf-8-sig")

    json_p = root / f"{prefix}_analytics.json"
    json_p.write_text(json.dumps(analytics, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"breakdown_csv": str(csv_p), "analytics_json": str(json_p)}
