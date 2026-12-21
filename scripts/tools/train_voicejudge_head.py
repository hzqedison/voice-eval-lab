"""CLI to train a custom ~6.8 MB VC-specific VoiceJudge TransformerHead on blind pairs.

Examples:
    .venv\\Scripts\\python.exe scripts/tools/train_voicejudge_head.py \\
        --manifest results/blind/blind_votes_train_cleaned.csv \\
        --audio-root samples/vc_round1 \\
        --out-dir models_cache/custom_heads/vc_custom \\
        --name custom_vc --epochs 20 --mode win6s
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from vc_eval.voicejudge_trainer import load_pairwise_training_manifest, train_custom_vc_head


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Train a custom 6.8 MB VC-specific VoiceJudge TransformerHead.")
    p.add_argument("--manifest", type=Path, required=True, help="CSV/JSONL/JSON pairwise blind judgment manifest.")
    p.add_argument("--audio-root", type=Path, default=None, help="Optional root directory for relative audio paths.")
    p.add_argument("--out-dir", type=Path, required=True, help="Output directory for model.pt, config.json & report.")
    p.add_argument("--name", type=str, default="custom_vc", help="Custom head dimension name (default: custom_vc).")
    p.add_argument("--mode", choices=("win6s", "full"), default="win6s", help="Feature windowing mode.")
    p.add_argument("--epochs", type=int, default=20, help="Training epochs.")
    p.add_argument("--lr", type=float, default=3e-4, help="AdamW learning rate.")
    p.add_argument("--weight-decay", type=float, default=1e-2, help="AdamW weight decay.")
    p.add_argument("--val-ratio", type=float, default=0.2, help="Validation group fraction.")
    p.add_argument("--seed", type=int, default=42, help="Random seed.")
    p.add_argument("--device", choices=("auto", "cuda", "mps", "cpu"), default="auto", help="Compute device.")
    p.add_argument("--cache-dir", type=Path, default=None, help="Override HuggingFace hub cache directory.")
    p.add_argument("--download", action="store_true", help="Allow downloading Chinese HuBERT backbone if missing.")
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    for _st in (sys.stdout, sys.stderr):
        if hasattr(_st, "reconfigure"):
            try:
                _st.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    args = build_parser().parse_args(argv)
    pairs = load_pairwise_training_manifest(args.manifest, audio_root=args.audio_root)
    if not pairs:
        raise SystemExit(f"未从 {args.manifest} 解析到有效配对记录。")

    report = train_custom_vc_head(
        pairs=pairs,
        out_dir=args.out_dir,
        head_name=args.name,
        mode=args.mode,
        epochs=args.epochs,
        lr=args.lr,
        weight_decay=args.weight_decay,
        val_ratio=args.val_ratio,
        seed=args.seed,
        device=args.device,
        cache_dir=args.cache_dir,
        local_files_only=(not args.download),
    )
    bv = report["best_val"]
    print(f"=== 自定义 VC 打分头训练完成 ({report['head_name']}) ===")
    print(f"权重路径: {report['model_path']} ({report['model_size_mb']:.3f} MB, weights_only=True 校验通过)")
    print(f"切分策略: {report['split_mode']} (train={report['n_train_pairs']} / val={report['n_val_pairs']})")
    print(
        f"最佳轮次: epoch {report['best_epoch']} | "
        f"val_pairwise_acc={bv.get('pairwise_acc', 0.0):.2f}% | "
        f"val_macro_acc={bv.get('macro_acc', 0.0):.2f}% | "
        f"val_loss={bv.get('loss', 0.0):.4f}"
    )
    print(f"报告文件: {Path(report['out_dir']) / 'training_report.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
