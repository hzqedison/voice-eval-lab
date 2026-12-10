"""T4 CLI: Export zero-backend multilingual H5 blind listening tests & statistically analyze responses."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Tuple

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from vc_eval.net_env import configure_local_model_cache  # noqa: E402

configure_local_model_cache()

from vc_eval.blind_web import analyze_blind_responses, export_blind_web_bundle  # noqa: E402


def _parse_system(spec: str) -> Tuple[str, str]:
    if "=" not in spec:
        raise SystemExit(f"Invalid --system {spec!r}; use name=directory_path")
    name, folder = spec.split("=", 1)
    return name.strip(), folder.strip()


def cmd_export(args: argparse.Namespace) -> None:
    systems: List[Tuple[str, str]] = [_parse_system(s) for s in args.system]
    res = export_blind_web_bundle(
        systems=systems,
        out_dir=args.out,
        title=args.title,
        default_lang=args.lang,
        source_dir=args.source_dir,
        max_pairs=args.max_pairs,
        min_listen_sec=args.min_listen,
        submit_url=args.submit_url,
        seed=args.seed,
    )
    print("=" * 70)
    print("Double-Blind Web Test Bundle Ready!")
    print(f"  Upload Folder (static H5) : {res['site_dir']}")
    print(f"  Entry HTML                : {res['index_html']}")
    print(f"  Trials Exported           : {res['real_trials']} real A/B + {res['anchor_trials']} quality-control anchor")
    print(f"  PRIVATE Answer Key        : {res['answer_key_json']}  (KEEP LOCAL! Never upload site/../)")
    print("\nDeploy tip: Drag the `site/` folder onto Cloudflare Pages or GitHub Pages to get a public link.")
    print("=" * 70)


def cmd_analyze(args: argparse.Namespace) -> None:
    res = analyze_blind_responses(
        key_path=args.key,
        responses_path=args.responses,
        out_dir=args.out,
    )
    print("=" * 70)
    print(
        f"Blind Test Analysis Complete | Valid Respondents: {res['valid_participants']}/{res['total_participants']} "
        f"(Filtered Spam: {res['filtered_spam']})"
    )
    for ps in res["pair_summaries"]:
        sig = "SIGNIFICANT p<0.05" if ps["significant_p05"] else "Not yet significant"
        print(
            f"  • {ps['sys_a']} vs {ps['sys_b']}: "
            f"{ps['a_wins']}W - {ps['b_wins']}L - {ps['ties']}T "
            f"(A win rate {ps['a_win_rate_pct']:.1f}%, p={ps['p_value']:.4f} [{sig}])"
        )
    print(f"\n  Report Markdown  : {res['report_md']}")
    print(f"  Calibrate CSV    : {res['calibrate_csv']}")
    print("  Next step: Run `python scripts/calibrate.py --eval-csv <batch_csv> --blind-csv " + res["calibrate_csv"] + "`")
    print("=" * 70)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Voice Eval Lab — Zero-Backend Multilingual Blind Web Test Generator & Statistical Analyzer"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_exp = sub.add_parser("export", help="Build static EN/RU/PT-BR/ZH blind listening H5 bundle")
    p_exp.add_argument("--system", action="append", required=True, help="System entry `name=folder_path` (at least 2)")
    p_exp.add_argument("--out", required=True, help="Output directory (creates `site/` + private `answer_key.json`)")
    p_exp.add_argument("--source-dir", default=None, help="Optional clean source audio dir for quality-control anchor")
    p_exp.add_argument("--title", default="Gaming Voice Blind Listening Test", help="Web page header title")
    p_exp.add_argument("--lang", default="en", choices=["en", "ru", "pt", "zh"], help="Default UI language of the web page")
    p_exp.add_argument("--max-pairs", type=int, default=8, help="Max A/B clips per system pair (default: 8)")
    p_exp.add_argument("--min-listen", type=float, default=3.0, help="Seconds listeners must play both clips before voting")
    p_exp.add_argument("--submit-url", default="", help="Optional webhook POST URL (Formspree / Cloudflare Worker / Apps Script)")
    p_exp.add_argument("--seed", type=int, default=42, help="Random seed for anonymized file tokens")

    p_ana = sub.add_parser("analyze", help="Analyze player JSON votes, filter spam & export calibrate.py CSV")
    p_ana.add_argument("--key", required=True, help="Path to private `answer_key.json` created by `export`")
    p_ana.add_argument("--responses", required=True, help="Collected JSON vote file or folder of player JSONs")
    p_ana.add_argument("--out", default=None, help="Output folder (defaults to folder of answer_key.json)")

    args = parser.parse_args()
    if args.cmd == "export":
        cmd_export(args)
    elif args.cmd == "analyze":
        cmd_analyze(args)


if __name__ == "__main__":
    main()
