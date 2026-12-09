"""Deterministic multi-dimensional speech quality assessment via NISQA v2.0."""

from __future__ import annotations

import os
import sys
import tempfile
import threading
from pathlib import Path
from typing import Dict, List

import pandas as pd

_NISQA_TORCH_LOAD_LOCK = threading.RLock()


class NISQAMetric:
    def __init__(self, nisqa_repo_dir: str, weights_path: str | None = None) -> None:
        self.repo_dir = str(Path(nisqa_repo_dir).resolve())
        if self.repo_dir not in sys.path:
            sys.path.insert(0, self.repo_dir)
        self.weights_path = weights_path or os.path.join(self.repo_dir, "weights", "nisqa.tar")
        if not os.path.exists(self.weights_path):
            raise FileNotFoundError(f"NISQA 权重不存在: {self.weights_path}")

    def evaluate_batch(self, wav48k_paths: List[str]) -> Dict[str, Dict[str, float]]:
        """Run official NISQA v2 batch inference (loads checkpoint once; deterministic eval mode)."""
        import contextlib
        import torch
        from nisqa.NISQA_model import nisqaModel

        if not wav48k_paths:
            return {}

        @contextlib.contextmanager
        def _torch_load_compat():
            with _NISQA_TORCH_LOAD_LOCK:
                orig_load = torch.load

                def _patched_load(*p_args, **p_kwargs):
                    p_kwargs.setdefault("weights_only", False)
                    return orig_load(*p_args, **p_kwargs)

                torch.load = _patched_load
                try:
                    yield
                finally:
                    torch.load = orig_load

        # Build a temporary CSV listing all canonical wav files
        with tempfile.TemporaryDirectory(prefix="vc_nisqa_") as tmpdir:
            csv_path = os.path.join(tmpdir, "files.csv")
            # Store paths relative to common parent or absolute with data_dir=""
            df_in = pd.DataFrame({"deg": [str(Path(p).resolve()) for p in wav48k_paths]})
            df_in.to_csv(csv_path, index=False)

            args = {
                "mode": "predict_csv",
                "pretrained_model": self.weights_path,
                "csv_file": csv_path,
                "csv_deg": "deg",
                "data_dir": "",
                "output_dir": None,
                "ms_channel": None,
                "tr_bs_val": 1,
                "tr_num_workers": 0,
                "ms_seg_length": 15,
            }
            with _torch_load_compat():
                model = nisqaModel(args)
                df_out = model.predict()

        results: Dict[str, Dict[str, float]] = {}
        for _, row in df_out.iterrows():
            key = str(Path(str(row["deg"])).resolve())
            results[key] = {
                "nisqa_mos": round(float(row["mos_pred"]), 4),
                "nisqa_noi": round(float(row["noi_pred"]), 4),
                "nisqa_dis": round(float(row["dis_pred"]), 4),
                "nisqa_col": round(float(row["col_pred"]), 4),
                "nisqa_lou": round(float(row["loud_pred"]), 4),
            }
        return results
