"""Calibrate 4-group objective weights against internal human double-blind A/B votes.

Delegates to `vc_eval.human_aligner` for Bradley-Terry Elo fitting, Leave-One-Out / K-Fold CV gating,
SRCC/Kendall-Tau correlation diagnostics, and persistent self-evolution logs.
"""

from __future__ import annotations

import argparse
from typing import List, Tuple

import pandas as pd
import yaml

from vc_eval.human_aligner import DIM_COLS, evolve_alignment_profile  # noqa: F401


def fit_weights_from_votes(
    eval_records: List[dict],
    votes: List[Tuple[str, str, str]],
    cfg: dict,
    region: str = "global",
    persist: bool = False,
) -> dict:
    """Pure-Python callable shared by CLI and PySide6 GUI blind-calibration tab."""
    return evolve_alignment_profile(
        eval_records=eval_records,
        votes=votes,
        cfg=cfg,
        region=region,
        persist=persist,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Calibrate multi-engine objective weights via human blind A/B or MUSHRA votes")
    parser.add_argument("--eval-csv", required=True, help="eval_vc.py 导出的 CSV 路径")
    parser.add_argument("--blind-csv", default=None, help="双盲 CSV（列: sample_a, sample_b, human_winner[A/B/TIE]）")
    parser.add_argument("--mushra", default=None, help="MUSHRA 0-100 导出 JSON/目录或分析 JSON")
    parser.add_argument("--import-pack", default=None, help="导入竞品对比包 / 听测 JSON/CSV 目录进行自进化")
    parser.add_argument("--config", default="config.yaml", help="原配置文件路径")
    parser.add_argument("--out", default="config_calibrated.yaml", help="校准后配置文件")
    parser.add_argument("--region", default="global", help="地区/市场标签 (global | us_eu | jp_kr | cn | sea)")
    parser.add_argument("--persist-bank", action="store_true", help="将本批投票追加到持久化人耳票仓并记录自进化日志")
    args = parser.parse_args()

    eval_df = pd.read_csv(args.eval_csv)
    with open(args.config, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    votes: List[Tuple[str, str, str]] = []
    if args.blind_csv:
        blind_df = pd.read_csv(args.blind_csv)
        votes.extend(
            (str(r["sample_a"]).strip(), str(r["sample_b"]).strip(), str(r["human_winner"]).strip())
            for _, r in blind_df.iterrows()
        )
    if args.mushra or args.import_pack:
        from vc_eval.mushra import import_real_competitor_pack

        pack_target = args.mushra or args.import_pack
        pk = import_real_competitor_pack(pack_target)
        votes.extend(pk.get("votes") or [])
    if not votes:
        raise SystemExit("必须提供 --blind-csv、--mushra 或包含投票的 --import-pack。")
    out = fit_weights_from_votes(
        eval_df.to_dict(orient="records"),
        votes,
        cfg,
        region=args.region,
        persist=bool(args.persist_bank),
    )

    print(f"成功匹配 {out['matched_pairs']} 组双盲样本对 (Region: {out['region']})\n")
    print("=== 各开源引擎与人工双盲一致率 & SRCC ===")
    for k, v in out["eng_accs"].items():
        sr = (out.get("engine_correlations", {}).get(k) or {}).get("srcc")
        sr_s = f" | SRCC={sr:+.3f}" if sr is not None else ""
        print(f"  - {k:18s}: {v:5.1f}%{sr_s}")
    print("\n=== 4 大能力组一致率 ===")
    for k, v in out["dim_accs"].items():
        print(f"  - {k:22s}: {v:5.1f}%")
    print(
        f"\n原权重一致率: {out['before_acc']:.1f}% (CV {out['cv_before_acc']:.1f}%, SRCC {out['srcc_before']:+.3f})"
        f"  ->  校准后: {out['after_acc']:.1f}% (CV {out['cv_after_acc']:.1f}%, SRCC {out['srcc_after']:+.3f}) | 晋级门禁={'PASS' if out['promoted'] else 'HOLD'}"
    )
    for k in out["new_weights"]:
        print(f"  - {k:16s}: {out['old_weights'][k]:.3f} -> {out['new_weights'][k]:.3f}")
        cfg["weights"][k] = out["new_weights"][k]

    with open(args.out, "w", encoding="utf-8") as f:
        yaml.safe_dump(cfg, f, allow_unicode=True, sort_keys=False)
    print(f"\n已写入校准配置: {args.out}")


if __name__ == "__main__":
    main()
