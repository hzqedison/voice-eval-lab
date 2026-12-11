"""Voice Eval Lab Web Product Comparison Arena & Online Evaluation Server CLI."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from vc_eval.net_env import configure_local_model_cache

configure_local_model_cache()

from vc_eval.web.showcase import export_static_web_arena, load_showcase_config


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Voice Eval Lab Web Product Comparison Arena & Online Evaluation Server",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind host address (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="Listen port (default: 8765)",
    )
    parser.add_argument(
        "--showcase-config",
        default=None,
        help="Optional path to web_showcase.yaml brand & scenario override config",
    )
    parser.add_argument(
        "--export-static",
        default=None,
        metavar="DIR",
        help="Export a standalone static web arena bundle (HTML/CSS/JS/WAV/static_data.js) to DIR and exit",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="Open the web arena URL in the default browser automatically",
    )
    parser.add_argument(
        "--access-token",
        default=os.environ.get("VC_EVAL_WEB_TOKEN", ""),
        help="Optional access token protecting POST /api/evaluate (defaults to VC_EVAL_WEB_TOKEN env var)",
    )
    parser.add_argument(
        "--cache-dir",
        default=os.environ.get("VC_EVAL_WEB_CACHE_DIR", ""),
        help="Single root folder for all Web uploads, latency recordings, demo media & votes (default: results/web_cache)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    for _st in (sys.stdout, sys.stderr):
        if hasattr(_st, "reconfigure"):
            try:
                _st.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.export_static:
        cfg = load_showcase_config(args.showcase_config)
        summary = export_static_web_arena(args.export_static, showcase_cfg=cfg)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    from vc_eval.web.server import run_web_server

    run_web_server(
        host=args.host,
        port=args.port,
        showcase_config=args.showcase_config,
        open_browser=bool(args.open),
        access_token=args.access_token,
        cache_dir=args.cache_dir or None,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
