"""Multi-dimensional Batch Analytics (System x Condition x Language x Gender x Bucket), Paired Wilcoxon Significance, S8 Hallucination, & Pareto Frontier."""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

from .scoring import (
    SCORING_VERSION,
    SampleEvalResult,
    are_results_comparable,
    classify_relative_to_source,
    display_grade,
    display_total_score,
    get_result_content_type,
    get_result_eval_coverage,
    normalize_content_type,
)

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
    """Canonical clip key used to pair identical test utterances across compared systems."""
    dsp = r.dsp or {}
    if dsp.get("source_match_ambiguous"):
        return ""
    paired_key = str(dsp.get("paired_source_key") or "").replace("\\", "/").strip().lower()
    if paired_key:
        return paired_key
    paired_src = str(dsp.get("paired_source_stem") or "").strip().lower()
    if paired_src:
        return paired_src
    nm = str(r.name or "").replace("\\", "/").strip()
    grp = str(r.group or "").strip()
    if grp and nm.lower().startswith(grp.lower() + "/"):
        nm = nm[len(grp) + 1 :]
    elif grp and nm.lower().startswith(grp.lower() + ":"):
        nm = nm[len(grp) + 1 :]
    if "/" in nm:
        parts = [p for p in nm.split("/") if p]
        parent = "/".join(parts[:-1]).strip().lower()
        stem = Path(parts[-1]).stem.strip().lower()
        if parent and stem:
            return f"{parent}/{stem}"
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


def _is_batch_clip_scorable(r: SampleEvalResult, has_any_complete: bool) -> bool:
    """Return True if clip can enter batch means/Wilcoxon without mixing incomplete/failed evidence."""
    cov = get_result_eval_coverage(r)
    if cov["has_failed_engines"] or not cov["score_valid"]:
        return False
    tot = getattr(r, "total_score", None)
    if tot is None or not np.isfinite(float(tot)) or float(tot) <= 0.0:
        return False
    if has_any_complete:
        return bool(cov["rank_eligible"])
    # Pure legacy/partial batch with identical multi-dim scope (>=2 dims, 0 failures)
    return bool(cov["dim_count"] >= 2)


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
    has_any_complete = any(get_result_eval_coverage(r)["rank_eligible"] for r in vcs)
    by_sys_clip: Dict[str, Dict[str, List[Tuple[float, str]]]] = defaultdict(lambda: defaultdict(list))
    for r in vcs:
        if not _is_batch_clip_scorable(r, has_any_complete):
            continue
        ck = _paired_clip_key(r)
        if ck:
            cov = get_result_eval_coverage(r)
            by_sys_clip[r.group][ck].append((float(r.total_score), str(cov["comparable_scope"])))

    systems = list(system_order) if system_order else sorted(by_sys_clip.keys())
    systems = [s for s in systems if s in by_sys_clip]
    if len(systems) < 2:
        return []

    collapsed: Dict[str, Dict[str, Tuple[float, str]]] = {}
    for s in systems:
        collapsed[s] = {}
        for ck, pairs_sc in by_sys_clip[s].items():
            scopes = {sc for _, sc in pairs_sc}
            if len(scopes) != 1:
                continue
            collapsed[s][ck] = (float(np.mean([v for v, _ in pairs_sc])), next(iter(scopes)))

    pairs_out: List[Dict[str, Any]] = []
    for i in range(len(systems)):
        for j in range(i + 1, len(systems)):
            sa, sb = systems[i], systems[j]
            common = sorted(
                k for k in (set(collapsed[sa].keys()) & set(collapsed[sb].keys()))
                if collapsed[sa][k][1] == collapsed[sb][k][1]
            )
            if len(common) < 5:
                continue
            va = np.array([collapsed[sa][k][0] for k in common], dtype=np.float64)
            vb = np.array([collapsed[sb][k][0] for k in common], dtype=np.float64)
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
    by_domain_sys: Dict[tuple, List[float]] = defaultdict(list)
    s8_by_sys: Dict[str, List[SampleEvalResult]] = defaultdict(list)

    non_s8_vcs = [r for r in vcs if parse_sample_metadata(r.name, r.path)["condition"] != "S8"]
    has_any_complete = any(get_result_eval_coverage(r)["rank_eligible"] for r in non_s8_vcs)
    by_sys_incomplete: Dict[str, int] = defaultdict(int)
    by_sys_ambiguous: Dict[str, int] = defaultdict(int)

    for r in vcs:
        by_sys_all[r.group].append(r)
        if (r.dsp or {}).get("source_match_ambiguous"):
            by_sys_ambiguous[r.group] += 1
        meta = parse_sample_metadata(r.name, r.path)
        if meta["condition"] == "S8":
            # S8 noise-only clips expect silence; isolate them from speech MOS means & Wilcoxon tests
            s8_by_sys[r.group].append(r)
            continue
        if not _is_batch_clip_scorable(r, has_any_complete):
            by_sys_incomplete[r.group] += 1
            continue
        by_sys_speech[r.group].append(r)
        tot_v = float(r.total_score)
        by_cond_sys[(meta["condition"], r.group)].append(tot_v)
        by_lang_sys[(meta["language"], r.group)].append(tot_v)
        by_gen_sys[(meta["gender"], r.group)].append(tot_v)
        by_bucket_sys[(meta["bucket"], r.group)].append(tot_v)
        dom = get_result_content_type(r)
        by_domain_sys[(dom, r.group)].append(tot_v)

    def _mean_dim(rows: List[SampleEvalResult], dim: str) -> Optional[float]:
        vals = [float(x.dim_scores[dim]) for x in rows if x.dim_scores.get(dim) is not None]
        return round(float(np.mean(vals)), 4) if vals else None

    sys_dirs = system_dirs or {}
    summary: List[Dict[str, Any]] = []
    for grp, all_rows in by_sys_all.items():
        # Never allow S8 noise-only or incomplete/failed clips to contaminate speech total_score
        speech_rows = list(by_sys_speech.get(grp) or [])
        s8_rows = s8_by_sys.get(grp) or []
        non_s8_all = [r for r in all_rows if parse_sample_metadata(r.name, r.path)["condition"] != "S8"]
        perf = load_system_capture_perf(sys_dirs[grp]) if grp in sys_dirs else load_system_capture_perf(Path(all_rows[0].path).parent)
        mean_tot: Optional[float] = round(float(np.mean([float(r.total_score) for r in speech_rows])), 4) if speech_rows else None
        g2_cnt = sum(1 for r in speech_rows if str((r.dsp or {}).get("deid_gate_status") or "") == "G2_SEVERE")
        g1_cnt = sum(1 for r in speech_rows if str((r.dsp or {}).get("deid_gate_status") or "") == "G1_MILD")
        s8_vpct: Optional[float] = None
        s8_pass: Optional[bool] = None
        if s8_rows:
            vpcts_s = [float((r.dsp or {}).get("hallucination_voiced_pct", 0.0)) for r in s8_rows]
            fsecs_s = [float((r.dsp or {}).get("false_trigger_sec", 0.0)) for r in s8_rows]
            s8_vpct = round(float(np.mean(vpcts_s)), 2)
            s8_pass = bool(s8_vpct < 2.0 and float(np.mean(fsecs_s)) < 0.20)
        speech_dom_rows = [r for r in speech_rows if get_result_content_type(r) != "singing"]
        singing_dom_rows = [r for r in speech_rows if get_result_content_type(r) == "singing"]
        speech_mean_score = (
            round(float(np.mean([float(r.total_score) for r in speech_dom_rows])), 4) if speech_dom_rows else None
        )
        singing_mean_score = (
            round(float(np.mean([float(r.total_score) for r in singing_dom_rows])), 4) if singing_dom_rows else None
        )
        model_iss_cnt = sum(
            len((r.defect_attribution or {}).get("model_issues") or [])
            for r in speech_rows
            if isinstance(r.defect_attribution, dict) and r.defect_attribution.get("has_source")
        )
        src_inh_cnt = sum(
            len((r.defect_attribution or {}).get("source_inherited") or [])
            for r in speech_rows
            if isinstance(r.defect_attribution, dict) and r.defect_attribution.get("has_source")
        )
        rel_rows = [
            r.relative_to_source
            for r in speech_rows
            if isinstance(r.relative_to_source, dict) and r.relative_to_source.get("source_score") is not None
        ]
        if rel_rows:
            avg_src_score = round(float(np.mean([float(x["source_score"]) for x in rel_rows])), 4)
            avg_delta_src = round(float(np.mean([float(x["delta"]) for x in rel_rows])), 4)
            avg_ret_pct = round(float(np.mean([float(x["retention_pct"]) for x in rel_rows])), 1)
            rel_agg = classify_relative_to_source(avg_src_score + avg_delta_src, avg_src_score)
            rel_tier_sys = str(rel_agg["tier"])
            rel_color_sys = str(rel_agg["color"])
        else:
            avg_src_score = None
            avg_delta_src = None
            avg_ret_pct = None
            rel_tier_sys = ""
            rel_color_sys = ""

        dim_rows_src = speech_rows if speech_rows else non_s8_all
        summary.append({
            "system": grp,
            "count": len(speech_rows),
            "speech_count": len(speech_rows),
            "incomplete_count": int(by_sys_incomplete.get(grp, 0)),
            "ambiguous_source_count": int(by_sys_ambiguous.get(grp, 0)),
            "speech_domain_count": len(speech_dom_rows),
            "singing_domain_count": len(singing_dom_rows),
            "speech_mean_score": speech_mean_score,
            "singing_mean_score": singing_mean_score,
            "avg_source_score": avg_src_score,
            "avg_delta_vs_source": avg_delta_src,
            "avg_retention_pct": avg_ret_pct,
            "rel_tier": rel_tier_sys,
            "rel_color": rel_color_sys,
            "model_issue_count": model_iss_cnt,
            "source_inherited_count": src_inh_cnt,
            "s8_count": len(s8_rows),
            "s8_only": len(speech_rows) == 0 and len(s8_rows) > 0,
            "s8_hallucination_pct": s8_vpct,
            "s8_pass_clean": s8_pass,
            "deid_g1_count": g1_cnt,
            "deid_g2_count": g2_cnt,
            "dim_naturalness": _mean_dim(dim_rows_src, "naturalness"),
            "dim_acoustic": _mean_dim(dim_rows_src, "acoustic"),
            "dim_intelligibility": _mean_dim(dim_rows_src, "intelligibility"),
            "dim_stability": _mean_dim(dim_rows_src, "stability"),
            "total_score": mean_tot,
            **perf,
        })

    summary.sort(key=lambda x: (0 if x["total_score"] is not None else 1, -(x["total_score"] or 0.0), x["system"]))
    rank_seq = 0
    for row in summary:
        if row["total_score"] is not None:
            rank_seq += 1
            row["rank"] = rank_seq
        else:
            row["rank"] = None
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

    domain_matrix = _pivot(by_domain_sys, ["speech", "singing"])
    has_mixed_domains = ("speech" in domain_matrix) and ("singing" in domain_matrix)
    has_source_baseline = any(s.get("avg_retention_pct") is not None for s in summary)

    return {
        "system_summary": summary,
        "has_mixed_domains": has_mixed_domains,
        "has_source_baseline": has_source_baseline,
        "domain_matrix": domain_matrix,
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
    results: Optional[List[SampleEvalResult]] = None,
) -> Dict[str, str]:
    """Write `<prefix>_breakdown_matrix.csv`, `<prefix>_analytics.json`, and `<prefix>_batch_workbook.xlsx`."""
    root = Path(out_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    sys_names = [s["system"] for s in analytics.get("system_summary", [])]
    rows: List[Dict[str, Any]] = []
    for axis_name, mat_key in (
        ("Domain", "domain_matrix"),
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

    wb_path = export_batch_excel_workbook(analytics, results or [], root / f"{prefix}_batch_workbook.xlsx")
    return {
        "breakdown_csv": str(csv_p),
        "analytics_json": str(json_p),
        "workbook_xlsx": wb_path,
    }


def _json_safe(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, (np.floating, float)):
        fv = float(obj)
        return fv if np.isfinite(fv) else None
    if isinstance(obj, (np.integer, int)):
        return int(obj)
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, Path):
        return str(obj)
    return obj


def sample_result_to_dict(r: SampleEvalResult) -> Dict[str, Any]:
    """Serialize SampleEvalResult losslessly into a JSON-safe dictionary."""
    return _json_safe(asdict(r))


def sample_result_from_dict(d: Dict[str, Any]) -> SampleEvalResult:
    """Reconstruct SampleEvalResult from a persisted checkpoint dictionary without coercing None to 0."""
    raw_tot = d.get("total_score")
    if raw_tot is None:
        tot_val: Optional[float] = None
    else:
        try:
            fv = float(raw_tot)
            tot_val = fv if (np.isfinite(fv) and fv > 0.0) else None
        except (TypeError, ValueError):
            tot_val = None
    raw_grade = str(d.get("grade") or "").strip()
    eff_grade = raw_grade if (raw_grade and tot_val is not None) else ("N/A" if tot_val is None else "B")
    return SampleEvalResult(
        name=str(d.get("name") or ""),
        path=str(d.get("path") or ""),
        group=str(d.get("group") or "default"),
        is_source=bool(d.get("is_source", False)),
        content_type=str(d.get("content_type") or ""),
        grade=eff_grade,
        dsp=dict(d.get("dsp") or {}),
        raw_metrics=dict(d.get("raw_metrics") or {}),
        engine_scores=dict(d.get("engine_scores") or {}),
        dim_scores=dict(d.get("dim_scores") or {}),
        timelines=dict(d.get("timelines") or {}),
        total_score=tot_val,
        asr_text=str(d.get("asr_text") or ""),
        asr_diff=list(d.get("asr_diff") or []),
        diagnostics=list(d.get("diagnostics") or []),
        relative_to_source=dict(d["relative_to_source"]) if isinstance(d.get("relative_to_source"), dict) else None,
        defect_attribution=dict(d["defect_attribution"]) if isinstance(d.get("defect_attribution"), dict) else None,
    )


def _file_content_fingerprint(path_str: Any) -> str:
    """Return compact SHA-256 content digest for existing local files (empty string if missing/unreadable)."""
    if not path_str:
        return ""
    try:
        p = Path(str(path_str))
        if not p.is_file():
            return ""
        h = hashlib.sha256()
        with p.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()[:16]
    except OSError:
        return ""


def batch_item_key(item: Dict[str, Any]) -> str:
    """Stable unique key identifying an item within a batch job (domain-, pairing-, and content-sensitive)."""
    grp = str(item.get("group") or "").strip()
    path = str(Path(str(item.get("path") or "")).resolve()) if item.get("path") else str(item.get("name") or "")
    ct = normalize_content_type(item.get("content_type"), default="speech")
    base_key = f"{grp}::{path}::singing" if ct == "singing" else f"{grp}::{path}"
    if item.get("source_match_ambiguous"):
        key = f"{base_key}::src=__ambiguous__"
    else:
        sp = item.get("source_path")
        if sp:
            sp_norm = str(Path(str(sp)).resolve())
            key = f"{base_key}::src={sp_norm}"
        else:
            key = base_key

    audio_sha = _file_content_fingerprint(item.get("path"))
    source_sha = "" if item.get("source_match_ambiguous") else _file_content_fingerprint(item.get("source_path"))
    tgt_raw = item.get("target_path")
    target_norm = str(Path(str(tgt_raw)).resolve()) if tgt_raw else ""
    target_sha = _file_content_fingerprint(tgt_raw)
    ref_text = str(item.get("ref_text") or "").strip()
    hotwords = str(item.get("hotwords") or "").strip()
    if any((audio_sha, source_sha, target_norm, target_sha, ref_text, hotwords)):
        fp_payload = {
            "audio_sha": audio_sha,
            "source_sha": source_sha,
            "target_path": target_norm,
            "target_sha": target_sha,
            "ref_text": ref_text,
            "hotwords": hotwords,
        }
        fp_hash = hashlib.sha256(json.dumps(fp_payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]
        return f"{key}::fp={fp_hash}"
    return key


def compute_batch_config_sig(cfg: dict, selected_engines: Optional[Dict[str, bool]]) -> str:
    """Compute compact deterministic signature so incompatible checkpoints do not silently mix settings."""
    rt = cfg.get("runtime", {}) if isinstance(cfg, dict) else {}
    payload = {
        "scoring_version": SCORING_VERSION,
        "language": str(rt.get("language", "auto")),
        "content_type": str(rt.get("content_type", "speech")),
        "voip_profile": str(rt.get("voip_profile", "none")),
        "whisper_model": str(rt.get("whisper_model", "small")),
        "precision_mode": str(rt.get("precision_mode", "fast_fp16")),
        "weights": cfg.get("weights", {}) if isinstance(cfg, dict) else {},
        "singing_weights": cfg.get("singing_weights", {}) if isinstance(cfg, dict) else {},
        "sub_weights": cfg.get("sub_weights", {}) if isinstance(cfg, dict) else {},
        "sub_weights_by_lang_group": cfg.get("sub_weights_by_lang_group", {}) if isinstance(cfg, dict) else {},
        "sub_weights_singing": cfg.get("sub_weights_singing", {}) if isinstance(cfg, dict) else {},
        "singing": cfg.get("singing", {}) if isinstance(cfg, dict) else {},
        "deid_gate": cfg.get("deid_gate", {}) if isinstance(cfg, dict) else {},
        "penalties": cfg.get("penalties", {}) if isinstance(cfg, dict) else {},
        "rank_alignment": cfg.get("rank_alignment", {}) if isinstance(cfg, dict) else {},
        "engines": {k: bool(v) for k, v in sorted((selected_engines or {}).items()) if v},
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


class BatchCheckpointStore:
    """Append-safe JSONL checkpoint manager for large-scale batch pause/resume & failed-item retry."""

    def __init__(self, path: str | Path, config_sig: str = "") -> None:
        self.path = Path(path).resolve()
        self.config_sig = str(config_sig or "")
        self._records: Dict[str, Dict[str, Any]] = {}
        self.load_state()

    def load_state(self) -> Dict[str, Dict[str, Any]]:
        self._records.clear()
        if not self.path.is_file():
            return self._records
        try:
            for line in self.path.read_text(encoding="utf-8").splitlines():
                line_s = line.strip()
                if not line_s:
                    continue
                rec = json.loads(line_s)
                if not isinstance(rec, dict):
                    continue
                if rec.get("type") == "meta":
                    sig = str(rec.get("config_sig") or "")
                    if self.config_sig and sig and sig != self.config_sig:
                        # Different evaluation parameters -> ignore stale records safely
                        self._records.clear()
                        return self._records
                    continue
                key = str(rec.get("item_key") or "")
                if key:
                    self._records[key] = rec
        except Exception:
            pass
        return self._records

    def _ensure_header(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists() or self.path.stat().st_size == 0:
            meta = {"type": "meta", "config_sig": self.config_sig}
            with open(self.path, "w", encoding="utf-8") as f:
                f.write(json.dumps(meta, ensure_ascii=False) + "\n")

    def _append(self, rec: Dict[str, Any]) -> None:
        self._ensure_header()
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(_json_safe(rec), ensure_ascii=False) + "\n")
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass

    def record_ok(self, item_key: str, result: SampleEvalResult) -> None:
        rec = {
            "type": "item",
            "item_key": str(item_key),
            "status": "ok",
            "result": sample_result_to_dict(result),
        }
        self._records[str(item_key)] = rec
        self._append(rec)

    def record_error(self, item_key: str, err: str) -> None:
        rec = {
            "type": "item",
            "item_key": str(item_key),
            "status": "error",
            "error": str(err)[:500],
        }
        self._records[str(item_key)] = rec
        self._append(rec)

    def split_pending(
        self,
        items: List[Dict[str, Any]],
        retry_failed: bool = True,
    ) -> Tuple[List[SampleEvalResult], List[Dict[str, Any]]]:
        done: List[SampleEvalResult] = []
        pending: List[Dict[str, Any]] = []
        for it in items:
            key = batch_item_key(it)
            rec = self._records.get(key)
            if rec and rec.get("status") == "ok" and isinstance(rec.get("result"), dict):
                res_obj = sample_result_from_dict(rec["result"])
                cov = get_result_eval_coverage(res_obj)
                if cov.get("has_failed_engines") or cov.get("evidence_status") == "engine_failed":
                    pending.append(it)
                else:
                    done.append(res_obj)
            elif rec and rec.get("status") == "error" and not retry_failed:
                continue
            else:
                pending.append(it)
        return done, pending

    def has_pending_for(self, items: Optional[List[Dict[str, Any]]] = None) -> bool:
        if not self._records:
            return False
        if items is None:
            return any(r.get("status") == "ok" for r in self._records.values()) or any(
                r.get("status") == "error" for r in self._records.values()
            )
        done, pending = self.split_pending(items, retry_failed=True)
        return bool(done and pending) or any(
            self._records.get(batch_item_key(it), {}).get("status") == "error" for it in items
        )

    def get_completed_results(self) -> List[SampleEvalResult]:
        return [
            sample_result_from_dict(rec["result"])
            for rec in self._records.values()
            if rec.get("status") == "ok" and isinstance(rec.get("result"), dict)
        ]

    def get_errors(self) -> Dict[str, str]:
        return {
            k: str(rec.get("error") or "")
            for k, rec in self._records.items()
            if rec.get("status") == "error"
        }

    def clear(self) -> None:
        self._records.clear()
        try:
            if self.path.exists():
                self.path.unlink()
        except OSError:
            pass


def export_batch_excel_workbook(
    analytics: Dict[str, Any],
    results: List[SampleEvalResult],
    out_path: str | Path,
) -> str:
    """Export multi-sheet executive batch workbook (.xlsx) covering Summary, Slice Matrix, Significance, S8 & Clips."""
    target = Path(out_path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        import openpyxl  # noqa: F401
    except Exception:
        return ""

    sum_rows = list(analytics.get("system_summary") or [])
    df_sum = pd.DataFrame(sum_rows) if sum_rows else pd.DataFrame(columns=["rank", "system", "count", "total_score"])

    sys_names = [s["system"] for s in sum_rows]
    slice_rows: List[Dict[str, Any]] = []
    for axis_name, mat_key in (
        ("Domain", "domain_matrix"),
        ("Condition", "condition_matrix"),
        ("Language", "language_matrix"),
        ("Gender", "gender_matrix"),
        ("Bucket", "bucket_matrix"),
    ):
        mat = analytics.get(mat_key) or {}
        for slice_val, sys_scores in mat.items():
            row: Dict[str, Any] = {"Axis": axis_name, "Slice": slice_val}
            for sn in sys_names:
                row[sn] = sys_scores.get(sn)
            slice_rows.append(row)
    df_slice = pd.DataFrame(slice_rows) if slice_rows else pd.DataFrame(columns=["Axis", "Slice"])

    pw_rows = list(analytics.get("pairwise_significance") or [])
    df_sig = pd.DataFrame(pw_rows) if pw_rows else pd.DataFrame(columns=["sys_a", "sys_b", "n_paired", "mean_diff", "wilcoxon_p_adj"])

    s8_rows = list(analytics.get("noise_hallucination_summary") or [])
    df_s8 = pd.DataFrame(s8_rows) if s8_rows else pd.DataFrame(columns=["system", "s8_count", "avg_hallucination_voiced_pct", "pass_clean"])

    clip_rows: List[Dict[str, Any]] = []
    for r in results:
        meta = parse_sample_metadata(r.name, r.path)
        dsp = r.dsp or {}
        attr = r.defect_attribution if isinstance(r.defect_attribution, dict) else {}
        rel_s = r.relative_to_source if isinstance(r.relative_to_source, dict) else {}
        rec: Dict[str, Any] = {
            "name": r.name,
            "system": r.group,
            "content_type": get_result_content_type(r),
            "condition": meta["condition"],
            "language": meta["language"],
            "gender": meta["gender"],
            "grade": display_grade(r),
            "total_score": display_total_score(r),
            "evidence_status": get_result_eval_coverage(r)["evidence_status"],
            "rel_tier": rel_s.get("tier", ""),
            "delta_vs_source": rel_s.get("delta"),
            "model_issues_n": len(attr.get("model_issues") or []) if attr.get("has_source") else None,
            "source_inherited_n": len(attr.get("source_inherited") or []) if attr.get("has_source") else None,
            "deid_gate": dsp.get("deid_gate_status", ""),
            "chunk_pumping_index": dsp.get("chunk_pumping_index"),
            "cpps_db": dsp.get("cpps_db"),
        }
        for k, v in (r.dim_scores or {}).items():
            rec[f"dim_{k}"] = v
        for k, v in (r.engine_scores or {}).items():
            rec[f"eng_{k}"] = v
        clip_rows.append(rec)
    df_clips = pd.DataFrame(clip_rows) if clip_rows else pd.DataFrame(columns=["name", "system", "grade", "total_score"])

    try:
        with pd.ExcelWriter(str(target), engine="openpyxl") as writer:
            df_sum.to_excel(writer, sheet_name="System_Summary", index=False)
            df_slice.to_excel(writer, sheet_name="Slice_Matrix", index=False)
            df_sig.to_excel(writer, sheet_name="Pairwise_Significance", index=False)
            df_s8.to_excel(writer, sheet_name="S8_Anti_Hallucination", index=False)
            df_clips.to_excel(writer, sheet_name="Clip_Details", index=False)
            for ws in writer.sheets.values():
                for col_cells in ws.columns:
                    col_letter = col_cells[0].column_letter
                    max_len = max((len(str(c.value or "")) for c in col_cells[:80]), default=8)
                    ws.column_dimensions[col_letter].width = min(42, max(10, max_len + 3))
        return str(target)
    except Exception:
        return ""
