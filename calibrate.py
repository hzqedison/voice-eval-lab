"""Calibrate 4-group objective weights against internal human double-blind A/B votes.

Also reports alignment rate of every individual open-source project so you see which model matches your ears best.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
import yaml
from scipy.optimize import minimize

DIM_COLS = [
    ("naturalness", "dim_naturalness", "自然度与听感"),
    ("acoustic", "dim_acoustic", "声学重建与抗噪"),
    ("intelligibility", "dim_intelligibility", "清晰度与不吞字"),
    ("stability", "dim_stability", "稳定·去原声·情感"),
]


def _get_engine_cols() -> List[Tuple[str, str, str]]:
    """Dynamically build engine columns from all registered plugins under `vc_eval/engines/`."""
    try:
        from vc_eval.engines import get_score_columns

        return [(c.key, f"eng_{c.key}", c.header) for c in get_score_columns()]
    except Exception:
        return [
            ("utmos", "eng_utmos", "UTMOSv2"),
            ("nisqa_tts", "eng_nisqa_tts", "NISQA-TTS"),
            ("audiobox", "eng_audiobox", "Meta Audiobox"),
            ("scoreq", "eng_scoreq", "SCOREQ"),
            ("nisqa", "eng_nisqa", "NISQA v2"),
            ("dnsmos", "eng_dnsmos", "DNSMOS"),
            ("squim", "eng_squim", "SQUIM"),
            ("asr", "eng_asr", "中文ASR"),
            ("whisper", "eng_whisper", "多语ASR"),
            ("campp", "eng_campp", "CAM++"),
            ("prosody", "eng_prosody", "F0韵律"),
            ("emotion", "eng_emotion", "情感保真"),
        ]


def _alignment(scores_diff: np.ndarray, y: np.ndarray, margin: float = 0.03) -> float:
    preds = np.where(scores_diff > margin, 1, np.where(scores_diff < -margin, -1, 0))
    valid = y != 0
    if not np.any(valid):
        return float(np.mean(preds == y))
    return float(np.mean(preds[valid] == y[valid]))


def fit_weights_from_votes(
    eval_records: List[dict],
    votes: List[Tuple[str, str, str]],
    cfg: dict,
) -> dict:
    """Pure-Python callable shared by CLI and PySide6 GUI blind-calibration tab."""
    lookup: Dict[str, dict] = {}
    for rec in eval_records:
        lookup[str(rec.get("name", ""))] = rec
        if rec.get("path"):
            lookup[str(Path(str(rec["path"])).resolve())] = rec
            lookup[Path(str(rec["path"])).name] = rec

    engine_cols = _get_engine_cols()
    X_diffs: List[List[float]] = []
    ys: List[int] = []
    eng_diffs: Dict[str, List[float]] = {k: [] for k, _, _ in engine_cols}

    for sa, sb, winner in votes:
        ra = lookup.get(sa) or lookup.get(Path(sa).name)
        rb = lookup.get(sb) or lookup.get(Path(sb).name)
        if ra is None or rb is None:
            continue
        w_up = winner.strip().upper()
        y_val = 1 if w_up == "A" else (-1 if w_up == "B" else 0)
        ys.append(y_val)
        X_diffs.append([
            float(ra.get(col) if ra.get(col) is not None and not pd.isna(ra.get(col)) else 3.0)
            - float(rb.get(col) if rb.get(col) is not None and not pd.isna(rb.get(col)) else 3.0)
            for _, col, _ in DIM_COLS
        ])
        for k, col, _ in engine_cols:
            va, vb = ra.get(col), rb.get(col)
            if va is not None and vb is not None and not pd.isna(va) and not pd.isna(vb):
                eng_diffs[k].append(float(va) - float(vb))
            else:
                eng_diffs[k].append(np.nan)

    if not X_diffs:
        raise ValueError("未匹配到有效双盲配对记录，请先确保已跑完客观评测且样本名称一致。")

    X = np.array(X_diffs, dtype=np.float64)
    y = np.array(ys, dtype=np.int64)
    w0 = np.array([float(cfg["weights"][k]) for k, _, _ in DIM_COLS], dtype=np.float64)

    dim_accs = {}
    for idx, (k, _, label) in enumerate(DIM_COLS):
        dim_accs[label] = round(_alignment(X[:, idx], y, margin=0.02) * 100.0, 1)

    eng_accs = {}
    for k, _, label in engine_cols:
        arr = np.array(eng_diffs[k], dtype=np.float64)
        mask = ~np.isnan(arr) & (y != 0)
        if np.any(mask):
            eng_accs[label] = round(_alignment(arr[mask], y[mask], margin=0.02) * 100.0, 1)

    before_acc = round(_alignment(X @ w0, y, margin=0.03) * 100.0, 1)

    non_tie = y != 0
    if np.sum(non_tie) >= 2:
        X_fit, y_fit = X[non_tie], y[non_tie]

        def loss_fn(w: np.ndarray) -> float:
            logits = y_fit * (X_fit @ w) * 4.0
            return float(np.mean(np.logaddexp(0.0, -logits)) + 0.08 * np.sum((w - w0) ** 2))

        res = minimize(
            loss_fn,
            w0,
            method="SLSQP",
            bounds=[(0.05, 0.55)] * len(DIM_COLS),
            constraints={"type": "eq", "fun": lambda w: np.sum(w) - 1.0},
        )
        w_opt = np.round(res.x, 3)
        w_opt[-1] = round(1.0 - float(np.sum(w_opt[:-1])), 3)
    else:
        w_opt = w0.copy()

    after_acc = round(_alignment(X @ w_opt, y, margin=0.03) * 100.0, 1)
    new_weights = {k: float(v) for (k, _, _), v in zip(DIM_COLS, w_opt)}

    return {
        "matched_pairs": int(len(y)),
        "before_acc": before_acc,
        "after_acc": after_acc,
        "dim_accs": dim_accs,
        "eng_accs": eng_accs,
        "old_weights": {k: float(v) for (k, _, _), v in zip(DIM_COLS, w0)},
        "new_weights": new_weights,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="用内部人工双盲投票结果校准 8 引擎权重")
    parser.add_argument("--eval-csv", required=True, help="eval_vc.py 导出的 CSV 路径")
    parser.add_argument("--blind-csv", required=True, help="双盲 CSV（列: sample_a, sample_b, human_winner[A/B/TIE]）")
    parser.add_argument("--config", default="config.yaml", help="原配置文件路径")
    parser.add_argument("--out", default="config_calibrated.yaml", help="校准后配置文件")
    args = parser.parse_args()

    eval_df = pd.read_csv(args.eval_csv)
    blind_df = pd.read_csv(args.blind_csv)
    with open(args.config, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    votes = [
        (str(r["sample_a"]).strip(), str(r["sample_b"]).strip(), str(r["human_winner"]).strip())
        for _, r in blind_df.iterrows()
    ]
    out = fit_weights_from_votes(eval_df.to_dict(orient="records"), votes, cfg)

    print(f"成功匹配 {out['matched_pairs']} 组双盲样本对\n")
    print("=== 各开源项目与人工双盲一致率 ===")
    for k, v in out["eng_accs"].items():
        print(f"  - {k:18s}: {v:5.1f}%")
    print("\n=== 4 大能力组一致率 ===")
    for k, v in out["dim_accs"].items():
        print(f"  - {k:14s}: {v:5.1f}%")
    print(f"\n原权重一致率: {out['before_acc']:.1f}%  ->  校准后一致率: {out['after_acc']:.1f}%")
    for k in out["new_weights"]:
        print(f"  - {k:16s}: {out['old_weights'][k]:.3f} -> {out['new_weights'][k]:.3f}")
        cfg["weights"][k] = out["new_weights"][k]

    with open(args.out, "w", encoding="utf-8") as f:
        yaml.safe_dump(cfg, f, allow_unicode=True, sort_keys=False)
    print(f"\n已写入校准配置: {args.out}")


if __name__ == "__main__":
    main()
