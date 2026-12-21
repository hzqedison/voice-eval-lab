"""Standalone CLI for ASLP-lab/VoiceJudge Chinese 5-dimension scoring, A/B Δ & GRPO group votes.

Examples:
    # 1. Score 1..N audio files (6s active-windowed default)
    .venv\\Scripts\\python.exe scripts/tools/voicejudge_eval.py a.wav b.wav

    # 2. Exact upstream full-clip inference
    .venv\\Scripts\\python.exe scripts/tools/voicejudge_eval.py a.wav --mode full

    # 3. Order-invariant pairwise A/B comparison across all 5 dimensions
    .venv\\Scripts\\python.exe scripts/tools/voicejudge_eval.py --compare a.wav b.wav --tie-tau 0.1

    # 4. GRPO / RL intra-group graded relative voting + export JSON/CSV
    .venv\\Scripts\\python.exe scripts/tools/voicejudge_eval.py c1.wav c2.wav c3.wav --group-votes --out vj_report.json

    # 5. Auto-download weights into models_cache/huggingface/hub if missing
    .venv\\Scripts\\python.exe scripts/tools/voicejudge_eval.py a.wav --download
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from vc_eval.audio_io import load_audio_single
from vc_eval.metrics_voicejudge import (
    SAMPLE_RATE,
    VOICEJUDGE_DIM_LABELS_ZH,
    VOICEJUDGE_PUBLIC_DIMS,
    VoiceJudgeMetric,
)


def _write_output(out_path: Path, payload: Dict[str, Any]) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.suffix.lower() == ".csv":
        rows: List[Dict[str, Any]] = []
        if "items" in payload:
            rows = list(payload["items"])
        elif "scores_a" in payload and "scores_b" in payload:
            row_a = dict(payload["scores_a"])
            row_a["role"] = "A"
            row_b = dict(payload["scores_b"])
            row_b["role"] = "B"
            rows = [row_a, row_b]
        fieldnames: List[str] = []
        for r in rows:
            for k in r.keys():
                if k not in fieldnames:
                    fieldnames.append(k)
        with open(out_path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
    else:
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _print_single_table(items: Sequence[Dict[str, Any]], dims: Sequence[str]) -> None:
    hdr_dims = "  ".join(f"{VOICEJUDGE_DIM_LABELS_ZH.get(d, d):>8}" for d in dims)
    has_vote = any("vj_group_vote" in it for it in items)
    extra = "  GRPO投票" if has_vote else ""
    pub_cnt = sum(1 for d in dims if d in VOICEJUDGE_PUBLIC_DIMS)
    avg_hdr = "自定义头" if pub_cnt == 0 else f"均分{pub_cnt}维"
    print(f"{'音频':<30} {'模式':<6} {avg_hdr:>8}  {hdr_dims}{extra}")
    print("-" * (50 + 10 * len(dims) + (10 if has_vote else 0)))
    for it in items:
        name = str(it.get("name") or it.get("path") or "")[:28]
        dvals = "  ".join(f"{float(it.get(f'vj_{d}', 0.0)):+8.3f}" for d in dims)
        v_s = f"  {float(it['vj_group_vote']):+8.3f}" if has_vote and "vj_group_vote" in it else ""
        print(f"{name:<30} {it.get('vj_mode', 'win6s'):<6} {float(it.get('vj_avg5', 0.0)):+8.3f}  {dvals}{v_s}")


def _print_compare_table(res: Dict[str, Any], name_a: str, name_b: str, dims: Sequence[str]) -> None:
    print(f"=== VoiceJudge Pairwise A/B 对比 (mode={res['mode']}, tie_tau={res['tie_tau']}) ===")
    print(f"A: {name_a}")
    print(f"B: {name_b}")
    print(f"{'维度':<14} {'A':>9} {'B':>9} {'Δ(A-B)':>10}  {'胜方'}")
    print("-" * 52)
    pub_cnt = sum(1 for d in dims if d in VOICEJUDGE_PUBLIC_DIMS)
    avg_lbl = "自定义头" if pub_cnt == 0 else f"{pub_cnt}维均值"
    for key in list(dims) + ["avg5"]:
        lbl = avg_lbl if key == "avg5" else VOICEJUDGE_DIM_LABELS_ZH.get(key, key)
        c = res["comparisons"][key]
        print(f"{lbl:<14} {c['score_a']:+9.3f} {c['score_b']:+9.3f} {c['delta']:+10.3f}  {c['winner']}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Standalone ASLP-lab/VoiceJudge Chinese 5-dim evaluator (win6s / full / A-B Δ / GRPO votes)."
    )
    p.add_argument("audios", nargs="*", help="Audio file paths to score or rank.")
    p.add_argument("--compare", nargs=2, metavar=("AUDIO_A", "AUDIO_B"), help="Order-invariant pairwise A/B comparison.")
    p.add_argument("--group-votes", action="store_true", help="Compute GRPO/RL intra-group relative votes across inputs.")
    p.add_argument("--vote-mode", choices=("graded", "binary"), default="graded", help="Group voting mode.")
    p.add_argument("--vote-tau", type=float, default=0.8, help="Saturation margin for graded group votes.")
    p.add_argument("--vote-deadzone", type=float, default=0.1, help="Deadzone for graded group votes.")
    p.add_argument("--tie-tau", type=float, default=0.0, help="Tie threshold for pairwise/binary comparisons.")
    p.add_argument("--mode", choices=("win6s", "full"), default="win6s", help="win6s (default) or full (exact upstream).")
    p.add_argument(
        "--dims",
        nargs="+",
        choices=VOICEJUDGE_PUBLIC_DIMS,
        default=list(VOICEJUDGE_PUBLIC_DIMS),
        help="Subset of public dimensions to evaluate.",
    )
    p.add_argument("--custom-head", type=Path, default=None, help="Optional trained custom VC head directory or model.pt.")
    p.add_argument("--only-custom", action="store_true", help="Score ONLY with --custom-head (skip public 5 heads).")
    p.add_argument("--device", choices=("auto", "cuda", "mps", "cpu"), default="auto", help="Inference device.")
    p.add_argument("--cache-dir", type=Path, default=None, help="Override HuggingFace hub cache directory.")
    p.add_argument("--download", action="store_true", help="Allow downloading missing VoiceJudge weights.")
    p.add_argument("--offline", action="store_true", help="Strict offline mode (default unless --download is given).")
    p.add_argument("--out", type=Path, default=None, help="Write structured results to .json or .csv.")
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    for _st in (sys.stdout, sys.stderr):
        if hasattr(_st, "reconfigure"):
            try:
                _st.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.compare and not args.audios:
        parser.error("请至少传入 1 个音频路径，或使用 --compare AUDIO_A AUDIO_B。")

    if args.only_custom and args.custom_head is None:
        parser.error("--only-custom 需要同时传入 --custom-head PATH。")

    custom_heads = None
    active_dims: List[str] = [] if args.only_custom else list(args.dims)
    if args.custom_head is not None:
        custom_heads = {"custom_vc": args.custom_head}
        active_dims.append("custom_vc")

    local_files_only = (not args.download) or bool(args.offline)
    metric = VoiceJudgeMetric(
        device=args.device,
        dimensions=() if args.only_custom else tuple(args.dims),
        mode=args.mode,
        local_files_only=local_files_only,
        cache_dir=args.cache_dir,
        custom_heads=custom_heads,
    )

    if args.compare:
        pa, pb = Path(args.compare[0]), Path(args.compare[1])
        wa, _ = load_audio_single(str(pa), target_sr=SAMPLE_RATE)
        wb, _ = load_audio_single(str(pb), target_sr=SAMPLE_RATE)
        payload = metric.compare_waveforms(wa, wb, mode=args.mode, tie_tau=args.tie_tau)
        payload["scores_a"]["path"] = str(pa)
        payload["scores_a"]["name"] = pa.name
        payload["scores_b"]["path"] = str(pb)
        payload["scores_b"]["name"] = pb.name
        _print_compare_table(payload, pa.name, pb.name, active_dims)
        if args.out is not None:
            _write_output(args.out, payload)
            print(f"\n已导出报告: {args.out}")
        return 0

    wavs = []
    paths = [Path(x) for x in args.audios]
    for p in paths:
        w, _ = load_audio_single(str(p), target_sr=SAMPLE_RATE)
        wavs.append(w)

    if args.group_votes:
        payload = metric.rank_group(
            wavs,
            mode=args.mode,
            vote_mode=args.vote_mode,
            vote_tau=args.vote_tau,
            vote_deadzone=args.vote_deadzone,
            tie_tau=args.tie_tau if args.tie_tau > 0.0 else 0.1,
        )
        for p, it in zip(paths, payload["items"]):
            it["path"] = str(p)
            it["name"] = p.name
    else:
        items: List[Dict[str, Any]] = []
        for p, w in zip(paths, wavs):
            it = metric.evaluate(w, mode=args.mode)
            it.pop("_timeline", None)
            it["path"] = str(p)
            it["name"] = p.name
            items.append(it)
        payload = {"mode": args.mode, "items": items}

    _print_single_table(payload["items"], active_dims)
    if args.group_votes and "avg5_stats" in payload:
        st = payload["avg5_stats"]
        print(
            f"\nGRPO 组内统计 ({payload['vote_mode']}): "
            f"win={st['win']} lose={st['lose']} tie={st['tie']} vote_mass={st['vote_mass']:.3f}"
        )
    if args.out is not None:
        _write_output(args.out, payload)
        print(f"\n已导出报告: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
