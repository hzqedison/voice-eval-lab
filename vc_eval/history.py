"""Persistent evaluation history archive and cross-version regression diffing."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .diagnostics_ai import build_ai_debug_payload
from .scoring import SampleEvalResult

ROOT_DIR = Path(__file__).resolve().parent.parent
HISTORY_DIR = ROOT_DIR / "results" / "history"
INDEX_FILE = HISTORY_DIR / "index.json"


def save_run_to_history(
    results: List[SampleEvalResult],
    cfg: dict,
    ref_text: Optional[str] = None,
    source_path: Optional[str] = None,
    label: Optional[str] = None,
) -> Dict[str, Any]:
    """Persist a full evaluation run snapshot to results/history/ for later recall & cross-version diffing."""
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_id = f"run_{ts}"
    payload = build_ai_debug_payload(results, cfg, ref_text=ref_text, source_path=source_path)
    payload["run_id"] = run_id
    payload["label"] = label or payload["summary"]["headline"][:48]

    run_file = HISTORY_DIR / f"{run_id}.json"
    with open(run_file, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    vc_samples = [s for s in payload["samples"] if not s.get("is_source")]
    best = max(vc_samples, key=lambda x: x["total_score"]) if vc_samples else None

    entry = {
        "run_id": run_id,
        "timestamp": payload["generated_at"],
        "label": payload["label"],
        "mode": payload["mode"],
        "sample_count": len(vc_samples),
        "best_name": best["name"] if best else "-",
        "best_score": best["total_score"] if best else 0.0,
        "best_grade": best["grade"] if best else "-",
        "file": str(run_file),
    }

    index = list_history()
    index.insert(0, entry)
    index = index[:200]  # Keep most recent 200 runs in index
    with open(INDEX_FILE, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)
    return entry


def list_history() -> List[Dict[str, Any]]:
    if not INDEX_FILE.exists():
        return []
    try:
        data = json.loads(INDEX_FILE.read_text(encoding="utf-8"))
        return [x for x in data if Path(x.get("file", "")).exists()]
    except Exception:
        return []


def load_history_run(run_id: str) -> Optional[Dict[str, Any]]:
    fp = HISTORY_DIR / f"{run_id}.json"
    if not fp.exists():
        return None
    return json.loads(fp.read_text(encoding="utf-8"))


def delete_history_run(run_id: str) -> None:
    fp = HISTORY_DIR / f"{run_id}.json"
    if fp.exists():
        os.remove(fp)
    index = [x for x in list_history() if x.get("run_id") != run_id]
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    with open(INDEX_FILE, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)


def build_cross_version_diff_md(old_run: Dict[str, Any], new_run: Dict[str, Any]) -> str:
    """Build an AI-friendly cross-version regression report comparing two historical runs."""
    def _best_sample(run: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        vcs = [s for s in run.get("samples", []) if not s.get("is_source")]
        return max(vcs, key=lambda x: x["total_score"]) if vcs else None

    old_b = _best_sample(old_run)
    new_b = _best_sample(new_run)
    lines = [
        "# Voice Eval Lab 跨版本回归对比日志（可直接发给 AI 分析版本涨跌原因）",
        "",
        f"- **基线旧版**：`{old_run.get('run_id')}` ({old_run.get('generated_at')}) — 最佳 `{old_b['name'] if old_b else '-'}` (`{old_b['total_score'] if old_b else 0}`)",
        f"- **当前新版**：`{new_run.get('run_id')}` ({new_run.get('generated_at')}) — 最佳 `{new_b['name'] if new_b else '-'}` (`{new_b['total_score'] if new_b else 0}`)",
    ]
    old_lang = old_run.get("language")
    new_lang = new_run.get("language")
    if old_lang and new_lang and old_lang != new_lang:
        lines.append(f"- **注意（测评语种不同）**：旧版 `{old_lang}` vs 新版 `{new_lang}`（跨语种分数仅供参考）")
    old_mv = old_run.get("model_versions") or {}
    new_mv = new_run.get("model_versions") or {}
    if old_mv and new_mv and old_mv != new_mv:
        diffs = [
            f"`{k}`: {old_mv.get(k, '-')} → {new_mv.get(k, '-')}"
            for k in sorted(set(old_mv) | set(new_mv))
            if old_mv.get(k) != new_mv.get(k)
        ]
        lines.append(f"- **注意（引擎版本有变更）**：{'；'.join(diffs)}（分数对比时请留意基线模型变动）")
    lines.append("")
    if old_b and new_b:
        delta_tot = round(new_b["total_score"] - old_b["total_score"], 4)
        status = "提升" if delta_tot > 0.02 else ("退步/告警" if delta_tot < -0.02 else "基本持平")
        lines.append(f"## 核心涨跌结论：**{status}（`{delta_tot:+.4f}` 分）**")
        lines += [
            "",
            "| 能力组 | 旧版得分 | 新版得分 | 变化量 |",
            "| :--- | :---: | :---: | :---: |",
        ]
        for k in ("naturalness", "acoustic", "intelligibility", "stability"):
            ov = old_b["group_scores"].get(k)
            nv = new_b["group_scores"].get(k)
            d = f"{nv - ov:+.4f}" if (ov is not None and nv is not None) else "N/A"
            lines.append(f"| {k} | {ov} | {nv} | **{d}** |")

        lines += [
            "",
            "| 底层关键指标 | 旧版 | 新版 | 变化量 |",
            "| :--- | :---: | :---: | :---: |",
        ]
        all_keys = sorted(set(old_b["raw_objective_metrics"].keys()) | set(new_b["raw_objective_metrics"].keys()))
        for k in all_keys:
            ov = old_b["raw_objective_metrics"].get(k)
            nv = new_b["raw_objective_metrics"].get(k)
            if isinstance(ov, (int, float)) and isinstance(nv, (int, float)):
                lines.append(f"| `{k}` | {ov} | {nv} | `{nv - ov:+.4f}` |")

        lines += [
            "",
            "## 新版秒级异常点",
            *(
                [f"- `{a['time_range']}` {a['type']} ({a['value']}): {a['hint']}" for a in new_b.get("timestamped_anomalies", [])]
                or ["- 无显著异常点"]
            ),
        ]
    return "\n".join(lines)


def build_history_trend_series(
    entries: Optional[List[Dict[str, Any]]] = None,
    limit: int = 30,
    name_filter: str = "",
) -> List[Dict[str, Any]]:
    """Build chronological multi-version score series (`total` + 4 groups) from archived runs."""
    rows = entries if entries is not None else list_history()
    flt = (name_filter or "").strip().lower()
    series: List[Dict[str, Any]] = []
    # list_history() stores newest first; reverse for chronological trend
    for e in reversed(rows):
        if flt:
            hay = f"{e.get('label', '')} {e.get('best_name', '')}".lower()
            if flt not in hay:
                continue
        run_id = str(e.get("run_id") or "")
        run_obj = load_history_run(run_id) if run_id else None
        dims: Dict[str, Optional[float]] = {"naturalness": None, "acoustic": None, "intelligibility": None, "stability": None}
        lang = "-"
        if run_obj:
            lang = str(run_obj.get("language") or "-")
            vcs = [s for s in run_obj.get("samples", []) if not s.get("is_source")]
            if vcs:
                best = max(vcs, key=lambda x: float(x.get("total_score") or 0.0))
                gs = best.get("group_scores") or {}
                for k in dims:
                    if gs.get(k) is not None:
                        dims[k] = round(float(gs[k]), 4)
        series.append({
            "run_id": run_id,
            "timestamp": str(e.get("timestamp", "")),
            "label": str(e.get("label") or e.get("best_name") or run_id),
            "best_name": str(e.get("best_name") or "-"),
            "total_score": round(float(e.get("best_score") or 0.0), 4),
            "language": lang,
            **dims,
        })
    if limit > 0 and len(series) > limit:
        series = series[-limit:]
    return series


def _extract_gate_snapshot(doc: Dict[str, Any], target_system: Optional[str] = None) -> Dict[str, Any]:
    """Normalize either a batch_analytics JSON or an ai_debug/history JSON into comparable summary dict."""
    if "system_summary" in doc and doc["system_summary"]:
        rows = doc["system_summary"]
        picked = rows[0]
        if target_system:
            low = target_system.strip().lower()
            picked = next((r for r in rows if str(r.get("system", "")).strip().lower() == low), rows[0])
        sys_name = str(picked.get("system") or "")
        conds = {
            c: float(vals[sys_name])
            for c, vals in (doc.get("condition_matrix") or {}).items()
            if sys_name in vals and vals[sys_name] is not None
        }
        return {
            "target": sys_name,
            "total_score": float(picked.get("total_score") or 0.0),
            "dims": {
                "naturalness": picked.get("dim_naturalness"),
                "acoustic": picked.get("dim_acoustic"),
                "intelligibility": picked.get("dim_intelligibility"),
                "stability": picked.get("dim_stability"),
            },
            "avg_latency_ms": picked.get("avg_latency_ms"),
            "conditions": conds,
        }

    samples = [s for s in (doc.get("samples") or []) if not s.get("is_source")]
    if not samples:
        raise ValueError("Snapshot contains no non-source samples for regression gate comparison")
    picked = max(samples, key=lambda x: float(x.get("total_score") or 0.0))
    if target_system:
        low = target_system.strip().lower()
        picked = next((s for s in samples if low in str(s.get("name", "")).lower()), picked)
    gs = picked.get("group_scores") or {}
    return {
        "target": str(picked.get("name") or "unknown"),
        "total_score": float(picked.get("total_score") or 0.0),
        "dims": {k: gs.get(k) for k in ("naturalness", "acoustic", "intelligibility", "stability")},
        "avg_latency_ms": (picked.get("dsp_and_spectral") or {}).get("avg_latency_ms"),
        "conditions": {},
    }


def evaluate_regression_gate(
    baseline: Dict[str, Any],
    current: Dict[str, Any],
    max_drop: float = 0.05,
    max_dim_drop: float = 0.08,
    max_latency_ms: Optional[float] = None,
    target_system: Optional[str] = None,
) -> Dict[str, Any]:
    """Automated CI/release regression check comparing current run against baseline JSON."""
    base_s = _extract_gate_snapshot(baseline, target_system=target_system)
    curr_s = _extract_gate_snapshot(current, target_system=target_system)

    failures: List[str] = []
    warnings: List[str] = []
    tot_delta = round(curr_s["total_score"] - base_s["total_score"], 4)
    if tot_delta < -abs(float(max_drop)):
        failures.append(
            f"Total score regressed {tot_delta:+.4f} (allowed drop <= {abs(float(max_drop)):.4f}; baseline {base_s['total_score']:.4f} -> current {curr_s['total_score']:.4f})"
        )

    dim_deltas: Dict[str, Optional[float]] = {}
    for k in ("naturalness", "acoustic", "intelligibility", "stability"):
        bv, cv = base_s["dims"].get(k), curr_s["dims"].get(k)
        if bv is not None and cv is not None:
            d = round(float(cv) - float(bv), 4)
            dim_deltas[k] = d
            if d < -abs(float(max_dim_drop)):
                failures.append(
                    f"Dimension '{k}' regressed {d:+.4f} (allowed drop <= {abs(float(max_dim_drop)):.4f}; {float(bv):.3f} -> {float(cv):.3f})"
                )
        else:
            dim_deltas[k] = None

    cond_deltas: Dict[str, float] = {}
    for cond, bv in base_s["conditions"].items():
        if cond in curr_s["conditions"]:
            cd = round(curr_s["conditions"][cond] - bv, 4)
            cond_deltas[cond] = cd
            if cd < -abs(float(max_dim_drop)):
                warnings.append(f"Condition {cond} dropped {cd:+.4f} ({bv:.3f} -> {curr_s['conditions'][cond]:.3f})")

    lat_cur = curr_s.get("avg_latency_ms")
    if max_latency_ms is not None and lat_cur is not None and float(lat_cur) > float(max_latency_ms):
        failures.append(f"Latency {float(lat_cur):.1f}ms exceeded budget {float(max_latency_ms):.1f}ms")

    passed = len(failures) == 0
    lines = [
        f"# Release Regression Gate: **{'PASS' if passed else 'FAIL'}**",
        f"- Target: `{curr_s['target']}` vs baseline `{base_s['target']}`",
        f"- Total Score: `{base_s['total_score']:.4f}` -> `{curr_s['total_score']:.4f}` (`{tot_delta:+.4f}`)",
        *(f"- **FAIL**: {f}" for f in failures),
        *(f"- **WARN**: {w}" for w in warnings),
    ]
    return {
        "passed": passed,
        "baseline_target": base_s["target"],
        "current_target": curr_s["target"],
        "total_delta": tot_delta,
        "dim_deltas": dim_deltas,
        "condition_deltas": cond_deltas,
        "avg_latency_ms": lat_cur,
        "failures": failures,
        "warnings": warnings,
        "summary_md": "\n".join(lines),
    }
