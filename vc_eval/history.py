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

    def _sample_rank_eligible(s: Dict[str, Any]) -> bool:
        cov = s.get("eval_coverage")
        if isinstance(cov, dict) and "rank_eligible" in cov:
            return bool(cov["rank_eligible"])
        tot = s.get("total_score")
        grd = str(s.get("grade") or "").strip().upper()
        if tot is None or grd == "N/A":
            return False
        try:
            return float(tot) > 0.0
        except (TypeError, ValueError):
            return False

    vc_samples = [s for s in payload["samples"] if not s.get("is_source")]
    elig_vcs = [s for s in vc_samples if _sample_rank_eligible(s)]
    is_mixed_run = bool((payload.get("summary") or {}).get("is_mixed_domains"))
    best = (
        max(elig_vcs, key=lambda x: float(x["total_score"]))
        if (elig_vcs and not is_mixed_run)
        else None
    )

    entry = {
        "run_id": run_id,
        "timestamp": payload["generated_at"],
        "label": payload["label"],
        "mode": payload["mode"],
        "sample_count": len(vc_samples),
        "best_name": best["name"] if best else "-",
        "best_score": float(best["total_score"]) if best else None,
        "best_grade": best["grade"] if best else "N/A",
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
        vcs = []
        for s in run.get("samples", []):
            if s.get("is_source"):
                continue
            cov = s.get("eval_coverage")
            if isinstance(cov, dict) and not cov.get("rank_eligible", True):
                continue
            tot = s.get("total_score")
            if tot is None or str(s.get("grade") or "").upper() == "N/A":
                continue
            try:
                if float(tot) > 0.0:
                    vcs.append(s)
            except (TypeError, ValueError):
                continue
        return max(vcs, key=lambda x: float(x["total_score"])) if vcs else None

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


def _format_short_timestamp(ts: str, run_id: str) -> str:
    raw = (ts or "").strip()
    if len(raw) >= 16 and "-" in raw:
        # ISO "2026-12-09T01:34:45" -> "12-09 01:34"
        return f"{raw[5:10]} {raw[11:16]}"
    clean = (run_id or "").replace("run_", "")
    if len(clean) >= 15 and "_" in clean:
        # "20261209_013445" -> "12-09 01:34"
        return f"{clean[4:6]}-{clean[6:8]} {clean[9:11]}:{clean[11:13]}"
    return clean[-6:] or "-"


def _format_weights_compact(weights: Optional[Dict[str, Any]]) -> str:
    if not isinstance(weights, dict) or not weights:
        return "-"
    vals = [
        int(round(float(weights.get(k, 0.0) or 0.0) * 100.0))
        for k in ("naturalness", "acoustic", "intelligibility", "stability")
    ]
    if sum(vals) <= 0:
        return "-"
    return "/".join(str(v) for v in vals)


def _count_run_engines(sample: Dict[str, Any]) -> int:
    dsp = sample.get("dsp_and_spectral") or {}
    timings = dsp.get("eval_stage_timings_sec")
    if isinstance(timings, dict) and timings:
        return len(timings)
    per_eng = sample.get("per_engine_normalized_scores")
    if isinstance(per_eng, dict) and per_eng:
        return len(per_eng)
    return 0


def list_history_sample_names(entries: Optional[List[Dict[str, Any]]] = None) -> List[tuple[str, int]]:
    """Return unique non-source sample names across archived runs sorted by occurrence count descending."""
    rows = entries if entries is not None else list_history()
    counts: Dict[str, int] = {}
    for e in rows:
        run_id = str(e.get("run_id") or "")
        run_obj = load_history_run(run_id) if run_id else None
        seen_in_run: set[str] = set()
        if run_obj:
            for s in run_obj.get("samples", []):
                if s.get("is_source"):
                    continue
                nm = str(s.get("name") or "").strip()
                if nm and nm not in seen_in_run:
                    counts[nm] = counts.get(nm, 0) + 1
                    seen_in_run.add(nm)
        else:
            bn = str(e.get("best_name") or "").strip()
            if bn and bn != "-":
                counts[bn] = counts.get(bn, 0) + 1
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))


def build_history_trend_series(
    entries: Optional[List[Dict[str, Any]]] = None,
    limit: int = 30,
    name_filter: str = "",
    sample_name: str = "",
) -> List[Dict[str, Any]]:
    """Build chronological multi-version score series (`total` + 4 groups) from archived runs.

    When `sample_name` is specified, tracks that exact sample across all runs (even when it did not
    rank #1 in a given run). Otherwise plots the highest-scoring matching VC sample per run.
    """
    rows = entries if entries is not None else list_history()
    flt = (name_filter or "").strip().lower()
    exact_sample = (sample_name or "").strip()
    series: List[Dict[str, Any]] = []
    # list_history() stores newest first; reverse for chronological trend
    for e in reversed(rows):
        run_id = str(e.get("run_id") or "")
        run_obj = load_history_run(run_id) if run_id else None
        dims: Dict[str, Optional[float]] = {"naturalness": None, "acoustic": None, "intelligibility": None, "stability": None}
        lang = "-"
        picked_name = str(e.get("best_name") or "-")
        raw_best_sc = e.get("best_score")
        picked_score: Optional[float] = (
            round(float(raw_best_sc), 4)
            if (raw_best_sc is not None and float(raw_best_sc) > 0.0)
            else None
        )
        picked_grade = str(e.get("best_grade") or "-")
        picked_rank = 1
        total_vcs = int(e.get("sample_count") or 1)
        engine_count = 0
        weights_str = "-"

        if run_obj:
            lang = str(run_obj.get("language") or "-")
            ct_run = str(run_obj.get("content_type") or "").strip().lower()
            if ct_run == "singing" and isinstance(run_obj.get("singing_weights"), dict):
                weights_str = _format_weights_compact(run_obj.get("singing_weights"))
            elif ct_run == "mixed" and isinstance(run_obj.get("speech_weights"), dict) and isinstance(run_obj.get("singing_weights"), dict):
                weights_str = f"S:{_format_weights_compact(run_obj['speech_weights'])}|G:{_format_weights_compact(run_obj['singing_weights'])}"
            else:
                weights_str = _format_weights_compact(run_obj.get("weights"))
            vcs = []
            for s in run_obj.get("samples", []):
                if s.get("is_source"):
                    continue
                cov = s.get("eval_coverage")
                if isinstance(cov, dict) and not cov.get("rank_eligible", True):
                    continue
                tot_s = s.get("total_score")
                if tot_s is None or str(s.get("grade") or "").upper() == "N/A":
                    continue
                try:
                    if float(tot_s) > 0.0:
                        vcs.append(s)
                except (TypeError, ValueError):
                    continue
            vcs_sorted = sorted(vcs, key=lambda x: float(x.get("total_score") or 0.0), reverse=True)
            total_vcs = len(vcs_sorted)
            chosen: Optional[Dict[str, Any]] = None

            if exact_sample:
                for idx_r, s in enumerate(vcs_sorted, start=1):
                    if str(s.get("name") or "").strip() == exact_sample:
                        chosen = s
                        picked_rank = idx_r
                        break
                if chosen is None:
                    continue
                if flt:
                    hay = f"{e.get('label', '')} {exact_sample}".lower()
                    if flt not in hay:
                        continue
            elif flt:
                for idx_r, s in enumerate(vcs_sorted, start=1):
                    if flt in str(s.get("name") or "").lower():
                        chosen = s
                        picked_rank = idx_r
                        break
                if chosen is None:
                    hay = f"{e.get('label', '')} {e.get('best_name', '')}".lower()
                    if flt not in hay:
                        continue
                    chosen = vcs_sorted[0] if vcs_sorted else None
                    picked_rank = 1
            else:
                chosen = vcs_sorted[0] if vcs_sorted else None
                picked_rank = 1

            if chosen is None:
                continue
            picked_name = str(chosen.get("name") or picked_name)
            picked_score = round(float(chosen["total_score"]), 4)
            picked_grade = str(chosen.get("grade") or picked_grade)
            engine_count = _count_run_engines(chosen)
            gs = chosen.get("group_scores") or {}
            for k in dims:
                if gs.get(k) is not None:
                    dims[k] = round(float(gs[k]), 4)
        else:
            if picked_score is None:
                continue
            if exact_sample and str(e.get("best_name") or "").strip() != exact_sample:
                continue
            if flt:
                hay = f"{e.get('label', '')} {e.get('best_name', '')}".lower()
                if flt not in hay:
                    continue

        ts_str = str(e.get("timestamp", ""))
        series.append({
            "run_id": run_id,
            "timestamp": ts_str,
            "short_time": _format_short_timestamp(ts_str, run_id),
            "label": str(e.get("label") or e.get("best_name") or run_id),
            "best_name": picked_name,
            "sample_name": picked_name,
            "total_score": picked_score,
            "grade": picked_grade,
            "rank": picked_rank,
            "sample_count": total_vcs,
            "engine_count": engine_count,
            "weights_str": weights_str,
            "language": lang,
            "config_changed": False,
            **dims,
        })

    if limit > 0 and len(series) > limit:
        series = series[-limit:]

    prev_sig: Optional[tuple[int, str]] = None
    for pt in series:
        cur_sig = (int(pt["engine_count"]), str(pt["weights_str"]))
        if prev_sig is not None and cur_sig != prev_sig and (cur_sig[0] > 0 or cur_sig[1] != "-"):
            pt["config_changed"] = True
        if cur_sig[0] > 0 or cur_sig[1] != "-":
            prev_sig = cur_sig
    return series


def _extract_gate_snapshot(doc: Dict[str, Any], target_system: Optional[str] = None) -> Dict[str, Any]:
    """Normalize either a batch_analytics JSON or an ai_debug/history JSON into comparable summary dict."""
    if "system_summary" in doc and doc["system_summary"]:
        rows = doc["system_summary"]
        picked = rows[0]
        if target_system:
            low = target_system.strip().lower()
            matched = next((r for r in rows if str(r.get("system", "")).strip().lower() == low), None)
            if matched is None:
                avail = [str(r.get("system") or "") for r in rows]
                raise ValueError(f"Target system '{target_system}' not found in snapshot (available: {avail})")
            picked = matched
        sys_name = str(picked.get("system") or "")
        conds = {
            c: float(vals[sys_name])
            for c, vals in (doc.get("condition_matrix") or {}).items()
            if sys_name in vals and vals[sys_name] is not None
        }
        s8_row = next(
            (x for x in (doc.get("noise_hallucination_summary") or []) if str(x.get("system") or "") == sys_name),
            None,
        )
        s8_pct = picked.get("s8_hallucination_pct")
        s8_pass = picked.get("s8_pass_clean")
        if s8_row is not None:
            if s8_pct is None:
                s8_pct = s8_row.get("avg_hallucination_voiced_pct")
            if s8_pass is None:
                s8_pass = s8_row.get("pass_clean")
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
            "s8_hallucination_pct": float(s8_pct) if s8_pct is not None else None,
            "s8_pass_clean": bool(s8_pass) if s8_pass is not None else None,
            "deid_g2_count": int(picked.get("deid_g2_count") or 0),
        }

    samples = [s for s in (doc.get("samples") or []) if not s.get("is_source")]
    if not samples:
        raise ValueError("Snapshot contains no non-source samples for regression gate comparison")
    picked = max(samples, key=lambda x: float(x.get("total_score") or 0.0))
    if target_system:
        low = target_system.strip().lower()
        matched_s = next((s for s in samples if low in str(s.get("name", "")).lower()), None)
        if matched_s is None:
            avail_s = [str(s.get("name") or "") for s in samples]
            raise ValueError(f"Target sample '{target_system}' not found in snapshot (available: {avail_s})")
        picked = matched_s
    gs = picked.get("group_scores") or {}
    dsp_s = picked.get("dsp_and_spectral") or {}
    g2_flag = 1 if str(dsp_s.get("deid_gate_status") or "") == "G2_SEVERE" else 0
    return {
        "target": str(picked.get("name") or "unknown"),
        "total_score": float(picked.get("total_score") or 0.0),
        "dims": {k: gs.get(k) for k in ("naturalness", "acoustic", "intelligibility", "stability")},
        "avg_latency_ms": dsp_s.get("avg_latency_ms"),
        "conditions": {},
        "s8_hallucination_pct": None,
        "s8_pass_clean": None,
        "deid_g2_count": g2_flag,
    }


def evaluate_regression_gate(
    baseline: Dict[str, Any],
    current: Dict[str, Any],
    max_drop: float = 0.05,
    max_dim_drop: float = 0.08,
    max_latency_ms: Optional[float] = None,
    target_system: Optional[str] = None,
    max_s8_hallucination_rise: float = 3.0,
    fail_on_deid_severe: bool = True,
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

    # S8 noise-only anti-hallucination regression guard
    s8_base_pct = base_s.get("s8_hallucination_pct")
    s8_curr_pct = curr_s.get("s8_hallucination_pct")
    s8_base_pass = base_s.get("s8_pass_clean")
    s8_curr_pass = curr_s.get("s8_pass_clean")
    s8_delta_pct: Optional[float] = None
    if s8_base_pct is not None and s8_curr_pct is not None:
        s8_delta_pct = round(float(s8_curr_pct) - float(s8_base_pct), 2)
        if (s8_base_pass is True and s8_curr_pass is False) or s8_delta_pct >= abs(float(max_s8_hallucination_rise)):
            failures.append(
                f"S8 noise-only hallucination regressed {s8_delta_pct:+.2f}% ({float(s8_base_pct):.2f}% -> {float(s8_curr_pct):.2f}%)"
            )
    elif s8_curr_pass is False and s8_curr_pct is not None:
        warnings.append(f"S8 noise-only false-trigger active ({float(s8_curr_pct):.2f}% voiced)")

    # De-ID severe leakage (G2_SEVERE) release guard
    g2_base = int(base_s.get("deid_g2_count") or 0)
    g2_curr = int(curr_s.get("deid_g2_count") or 0)
    if fail_on_deid_severe and g2_curr > g2_base:
        failures.append(f"De-ID severe leakage (G2_SEVERE) increased ({g2_base} -> {g2_curr} clip(s))")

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
        "s8_hallucination_delta_pct": s8_delta_pct,
        "deid_g2_count": g2_curr,
        "failures": failures,
        "warnings": warnings,
        "summary_md": "\n".join(lines),
    }
