"""Multi-dimensional Batch Analytics (System x Condition x Language x Gender) & Latency/CPU/GPU Pareto Frontier."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from .scoring import SampleEvalResult

KNOWN_LANGS = ("zh", "en", "ru", "pt", "es", "ja", "ko", "fr", "de", "id", "vi", "th", "ar")


def parse_sample_metadata(name: str, path: str = "") -> Dict[str, str]:
    """Infer condition (S1..S7), language code, and speaker gender (M/F/U) deterministically from name/path."""
    joined = f"{name}/{Path(path).name if path else ''}"

    m_cond = re.search(r"(?:^|[/_.-])(S[1-7])(?:[_.-]|$)", joined, re.IGNORECASE)
    cond = m_cond.group(1).upper() if m_cond else "Other"

    m_lang = re.search(rf"(?:^|[/_.-])({'|'.join(KNOWN_LANGS)})(?:[_.-]|$)", joined, re.IGNORECASE)
    lang = m_lang.group(1).lower() if m_lang else "unknown"

    m_gen = re.search(r"(?:^|[/_.-])(M|F|male|female)(?:[_.-]|$)", joined)
    if not m_gen:
        m_gen = re.search(r"(?:^|[/_.-])(male|female)(?:[_.-]|$)", joined, re.IGNORECASE)
    gender = "U"
    if m_gen:
        tok = m_gen.group(1).upper()
        gender = "M" if tok in ("M", "MALE") else ("F" if tok in ("F", "FEMALE") else "U")

    return {"condition": cond, "language": lang, "gender": gender}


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
) -> Dict[str, Any]:
    """Aggregate batch results by System, Condition (S1-S7), Language, Gender, and Quality-Latency Pareto."""
    vcs = [r for r in results if not r.is_source]
    by_sys: Dict[str, List[SampleEvalResult]] = defaultdict(list)
    by_cond_sys: Dict[tuple, List[float]] = defaultdict(list)
    by_lang_sys: Dict[tuple, List[float]] = defaultdict(list)
    by_gen_sys: Dict[tuple, List[float]] = defaultdict(list)

    for r in vcs:
        by_sys[r.group].append(r)
        meta = parse_sample_metadata(r.name, r.path)
        by_cond_sys[(meta["condition"], r.group)].append(r.total_score)
        by_lang_sys[(meta["language"], r.group)].append(r.total_score)
        by_gen_sys[(meta["gender"], r.group)].append(r.total_score)

    def _mean_dim(rows: List[SampleEvalResult], dim: str) -> Optional[float]:
        vals = [float(x.dim_scores[dim]) for x in rows if x.dim_scores.get(dim) is not None]
        return round(float(np.mean(vals)), 4) if vals else None

    sys_dirs = system_dirs or {}
    summary: List[Dict[str, Any]] = []
    for grp, rows in by_sys.items():
        perf = load_system_capture_perf(sys_dirs[grp]) if grp in sys_dirs else load_system_capture_perf(Path(rows[0].path).parent)
        mean_tot = round(float(np.mean([r.total_score for r in rows])), 4) if rows else 0.0
        summary.append({
            "system": grp,
            "count": len(rows),
            "dim_naturalness": _mean_dim(rows, "naturalness"),
            "dim_acoustic": _mean_dim(rows, "acoustic"),
            "dim_intelligibility": _mean_dim(rows, "intelligibility"),
            "dim_stability": _mean_dim(rows, "stability"),
            "total_score": mean_tot,
            **perf,
        })

    summary.sort(key=lambda x: (-x["total_score"], x["system"]))
    for idx, row in enumerate(summary, 1):
        row["rank"] = idx
    compute_pareto_frontier(summary)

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

    return {
        "system_summary": summary,
        "condition_matrix": _pivot(by_cond_sys, ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "Other"]),
        "language_matrix": _pivot(by_lang_sys),
        "gender_matrix": _pivot(by_gen_sys, ["M", "F", "U"]),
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
