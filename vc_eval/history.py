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
