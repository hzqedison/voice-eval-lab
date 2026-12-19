"""Launch the MVC2 workbench on this computer."""
import argparse
import os
from pathlib import Path
import sys
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from vc_eval.workbench.server import serve
from vc_eval.workbench.store import Store


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "results", help="素材输入根目录")
    parser.add_argument("--home", type=Path, default=ROOT / "results" / "workbench", help="工作区目录")
    parser.add_argument("--voxcore", type=Path, default=ROOT.parent / "voxcore", help="本机 Voxcore 根目录")
    parser.add_argument("--dry-root", type=Path, help="授权的干声目录，默认 voxcore/source_voices")
    parser.add_argument("--agy", default="agy", help="可选的 Antigravity CLI 路径，仅供逐条授权听评")
    parser.add_argument("--port", type=int, default=8769)
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    for key in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "VC_EVAL_NO_UPDATE_CHECK"):
        os.environ[key] = "1"
    for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        os.environ[key] = "1"
    args.root.mkdir(parents=True, exist_ok=True)
    db = Store(args.home, args.root)
    try:
        from vc_eval.workbench.analysis import Analyzer
        from vc_eval.workbench.queue import Queue

        from vc_eval.workbench.dry import DryRuns
        from vc_eval.workbench.rendering import Renderer

        analyzer = Analyzer()
        renderer = Renderer(args.voxcore, args.dry_root or args.voxcore / "source_voices")
        dry = DryRuns(db, renderer, analyzer, args.agy)
        # The server owns the listening worker and joins it before the store closes.
        with serve(db, args.port, dry) as web:
            queue = Queue(db, analyzer)
            dry.thread.start()
            queue.start()
            try:
                url = f"http://127.0.0.1:{web.server_port}/"
                print(url, flush=True)
                if not args.no_open:
                    webbrowser.open(url)
                web.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                dry.stop()
                queue.stop()
    finally:
        db.close()


if __name__ == "__main__":
    main()
