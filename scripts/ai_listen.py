"""Generate an independent listening study. Paths in the manifest are local."""
import argparse
import json
from pathlib import Path
import sys
import secrets

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vc_eval.ai_judge.scheduler import plan, execute
from vc_eval.ai_judge.providers.antigravity_acp import ACP
from vc_eval.ai_judge.report import export
from vc_eval.ai_judge.risk_report import (
    export_risks,
    freeze_sources,
    offline_tasks,
    has_risk_report,
)
from vc_eval.ai_judge.listening import compare, write_pages
from vc_eval.ai_judge.protocol import unique_keys


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--mode", choices=["single", "pairs", "both", "baseline"], default="both")
    p.add_argument("--level", choices=["matched", "raw"], default="matched")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--controls", action="store_true")
    p.add_argument("--pages", action="store_true", help="Make offline listening and review packs")
    p.add_argument("--votes", type=Path, help="Compare exported votes locally, no inference")
    p.add_argument("--agy", default="agy")
    p.add_argument("--model", default="gemini-4-neon-high")
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--retries", type=int, default=1)
    p.add_argument("--timeout", type=float, default=120)
    p.add_argument(
        "--allow-upload", action="store_true", help="Send the listed audio to Antigravity"
    )
    p.add_argument(
        "--local-risk-only",
        action="store_true",
        help="Offline dual-track report only. Never contacts the provider.",
    )
    args = p.parse_args()
    if args.local_risk_only and (args.allow_upload or args.votes or args.pages):
        p.error("--local-risk-only cannot be combined with upload, votes or pages")
    if args.votes:
        mapping = json.loads(
            (args.out / "mapping.json").read_bytes(), object_pairs_hook=unique_keys
        )
        votes = json.loads(args.votes.read_bytes(), object_pairs_hook=unique_keys)
        comparison = compare(mapping, votes)
        destination = args.out / ("comparison-" + secrets.token_hex(8) + ".json")
        with destination.open("x", encoding="utf8") as f:
            json.dump(comparison, f, ensure_ascii=False, indent=2)
        print(destination.name)
        print(f'Agreement {comparison["agree"]}/{comparison["n"]}')
        return 0
    groups = json.loads(
        args.manifest.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys
    )
    for g in groups:
        for role in ("source", "target", "local_source"):
            if g.get(role):
                g[role] = args.manifest.parent / g[role]
        g["clips"] = {k: args.manifest.parent / v for k, v in g["clips"].items()}
    if args.local_risk_only:
        # Do not create AI reference trials or require a target for local diagnostics.
        rows = offline_tasks(groups, args.level)
        args.out.mkdir(parents=True, exist_ok=False)
        export_risks(rows, groups, args.out)
        print("Offline reports: risk.md, risk.csv, risk.json")
        return 0
    rows = plan(groups, args.mode, args.level, args.seed, args.controls)
    print(f"Planned {len(rows)} trials. Upload enabled: {args.allow_upload}", flush=True)
    if not args.allow_upload:
        return 0
    if has_risk_report(args.out) or any(
        (args.out / name).exists()
        for name in ("mapping.json", "comparison.json", "blind.html", "reveal.html")
    ):
        p.error("This listening pack is locked. Use a fresh output directory.")
    if args.pages and args.mode == "single":
        print("Single mode produces a review page only.")
    refs = freeze_sources(groups)
    client = ACP(args.agy, args.model, True, args.timeout)
    data = execute(rows, client, args.out, args.workers, args.retries)
    if len(data) != len(rows) or any(r.get("error") == "quota" for r in data):
        print("Incomplete: paused or quota reached. Resume with the same arguments.")
        return 2
    export(data, args.out, tasks=rows)
    failed = sum("error" in r for r in data)
    if not failed:
        export_risks(rows, groups, args.out, refs)
    if args.pages and not failed:
        write_pages(rows, data, args.out)
    elif args.pages:
        print("Pack not issued. Resume with the same arguments to retry missing trials.")
    print(f"Finished {len(data)} trials, {failed} failed.")
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
