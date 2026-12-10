"""T3 CLI: Export recording scripts, fetch native speech from Google FLEURS & synthesize 4-condition gaming corpus."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from vc_eval.net_env import configure_local_model_cache  # noqa: E402

configure_local_model_cache()

from vc_eval.corpus import (  # noqa: E402
    EXTENDED_CONDITION_DIRS,
    FLEURS_LANG_MAP,
    build_gaming_corpus,
    export_recording_script_md,
    fetch_fleurs_corpus,
)


def cmd_script(args: argparse.Namespace) -> None:
    fp = export_recording_script_md(args.out, lang=args.lang)
    print(f"Exported {args.lang} recording script -> {fp}")


def cmd_fetch(args: argparse.Namespace) -> None:
    print(f"Fetching {args.count} native {args.lang} speaker clips from google/fleurs (into models_cache/)...")
    res = fetch_fleurs_corpus(
        language=args.lang,
        out_dir=args.out,
        count=args.count,
        male_ratio=args.male_ratio,
        min_sec=args.min_sec,
        max_sec=args.max_sec,
        split=args.split,
        mirror_mode=args.mirror,
    )
    print(f"Done! Saved {res['fetched_clips']} native clips -> {res['out_dir']}")
    print(f"  Manifest : {res['manifest_csv']}")
    print(f"  Texts    : {res['texts_csv']}")
    print(f"Next step: run `python scripts/tools/build_gaming_corpus.py build --input {res['out_dir']} --out ./sample_audio/corpus/{args.lang} --lang {args.lang}`")


def cmd_build(args: argparse.Namespace) -> None:
    cond_tuple = None
    if getattr(args, "conditions", None):
        wanted = {c.strip().upper() for c in str(args.conditions).split(",") if c.strip()}
        cond_map = {code: sub for code, sub in EXTENDED_CONDITION_DIRS}
        cond_tuple = tuple((c, cond_map[c]) for c in ("S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8") if c in wanted)
        if not cond_tuple:
            raise SystemExit(f"Unsupported --conditions filter: {args.conditions} (valid: S1..S8)")

    res = build_gaming_corpus(
        input_dir=args.input,
        out_dir=args.out,
        language=args.lang,
        sr=args.sr,
        noise_wav=args.noise_wav,
        snr_db=args.snr,
        mode=args.mode,
        conditions=cond_tuple,
    )
    if cond_tuple is not None:
        cond_desc = " / ".join(sub for _, sub in cond_tuple)
    elif args.mode == "extended":
        cond_desc = " / ".join(sub for _, sub in EXTENDED_CONDITION_DIRS)
    else:
        cond_desc = "S1_clean / S2_keyboard / S3_shout / S4_fast"
    print("=" * 68)
    print(f"Built gaming corpus ({args.lang}, mode={args.mode}) from {res['input_files']} dry files -> {res['generated_clips']} WAV clips")
    print(f"  Corpus Dir : {res['out_dir']} ({cond_desc})")
    print(f"  Manifest   : {res['manifest_csv']}")
    print(f"  Texts CSV  : {res['texts_csv']} (pass to `scripts/eval_vc.py batch --texts`)")
    print("=" * 68)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Voice Eval Lab — Gaming Voice Corpus Script Exporter, FLEURS Fetcher & 4-Condition Builder"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_sc = sub.add_parser("script", help="Export ready-to-read 12-line gaming voice recording script")
    p_sc.add_argument("--lang", default="zh", choices=["zh", "en", "ru", "pt"], help="Script language")
    p_sc.add_argument("--out", required=True, help="Output Markdown file path")

    p_ft = sub.add_parser("fetch", help="Download clean native-speaker dry audio + texts from Google FLEURS")
    p_ft.add_argument("--lang", required=True, choices=sorted(FLEURS_LANG_MAP.keys()), help="Target language")
    p_ft.add_argument("--out", required=True, help="Output folder for raw dry 48kHz WAV clips")
    p_ft.add_argument("--count", type=int, default=12, help="Number of native clips (default: 12)")
    p_ft.add_argument("--male-ratio", type=float, default=0.67, help="Male speaker fraction (default: 0.67 -> 8M + 4F)")
    p_ft.add_argument("--min-sec", type=float, default=6.0, help="Minimum clip length in seconds")
    p_ft.add_argument("--max-sec", type=float, default=15.0, help="Maximum clip length in seconds")
    p_ft.add_argument("--split", default="dev", choices=["dev", "test"], help="FLEURS split (default: dev)")
    p_ft.add_argument("--mirror", default="auto", choices=["auto", "mirror", "official"], help="HuggingFace mirror mode")

    p_bd = sub.add_parser("build", help="Synthesize 48 kHz gaming corpus (S1..S4 standard or S1..S8 extended)")
    p_bd.add_argument("--input", required=True, help="Directory with clean dry recordings (WAV/MP3/etc.)")
    p_bd.add_argument("--out", required=True, help="Output corpus directory")
    p_bd.add_argument("--lang", default="zh", help="Language code for manifest metadata & script matching")
    p_bd.add_argument("--noise-wav", default=None, help="Optional custom keyboard/ambient WAV (uses built-in switch synth if omitted)")
    p_bd.add_argument("--snr", type=float, default=12.0, help="Active speech SNR in dB for S2_keyboard (default: 12.0)")
    p_bd.add_argument("--mode", default="all", choices=["all", "extended", "split"], help="'all': S1..S4; 'extended': full S1..S8 stress corpus; 'split': 1 condition per clip round-robin")
    p_bd.add_argument("--conditions", default=None, help="Optional comma-separated subset e.g. S1,S5,S6,S8")
    p_bd.add_argument("--sr", type=int, default=48000, help="Output WAV sample rate (default: 48000)")

    args = parser.parse_args()
    if args.cmd == "script":
        cmd_script(args)
    elif args.cmd == "fetch":
        cmd_fetch(args)
    elif args.cmd == "build":
        cmd_build(args)


if __name__ == "__main__":
    main()
