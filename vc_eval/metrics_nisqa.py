"""Deterministic multi-dimensional speech quality assessment via NISQA v2.0."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd
import soundfile as sf

from .accelerator import unsafe_torch_load_guard


class NISQAMetric:
    def __init__(self, nisqa_repo_dir: str, weights_path: str | None = None, device: str = "auto") -> None:
        self.repo_dir = str(Path(nisqa_repo_dir).resolve())
        if self.repo_dir not in sys.path:
            sys.path.insert(0, self.repo_dir)
        self.weights_path = weights_path or os.path.join(self.repo_dir, "weights", "nisqa.tar")
        self.device = str(device or "auto").strip().lower()
        if not os.path.exists(self.weights_path):
            raise FileNotFoundError(f"NISQA 权重不存在: {self.weights_path}")

    def _run_nisqa_paths(self, paths_and_keys: List[tuple]) -> Dict[str, Dict[str, float]]:
        from nisqa.NISQA_model import nisqaModel

        if not paths_and_keys:
            return {}
        with tempfile.TemporaryDirectory(prefix="vc_nisqa_") as tmpdir:
            deg_paths: List[str] = []
            tmp_to_orig: Dict[str, str] = {}
            for idx, (src_p, orig_key) in enumerate(paths_and_keys):
                use_p = str(Path(src_p).resolve())
                try:
                    info = sf.info(use_p)
                    min_frames = int(0.28 * max(8000, int(info.samplerate)))
                    if info.frames < min_frames:
                        wav, sr_f = sf.read(use_p, dtype="float32")
                        pad_len = max(1, min_frames - len(wav))
                        wav_p = np.pad(wav, (0, pad_len)) if wav.ndim == 1 else np.pad(wav, ((0, pad_len), (0, 0)))
                        padded_path = os.path.join(tmpdir, f"pad_{idx}.wav")
                        sf.write(padded_path, wav_p, sr_f, subtype="PCM_16")
                        use_p = str(Path(padded_path).resolve())
                except Exception:
                    pass
                deg_paths.append(use_p)
                tmp_to_orig[use_p] = orig_key

            csv_path = os.path.join(tmpdir, "files.csv")
            pd.DataFrame({"deg": deg_paths}).to_csv(csv_path, index=False)

            args: Dict[str, object] = {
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
            if self.device == "cpu":
                args["tr_device"] = "cpu"
            elif self.device.startswith("cuda"):
                args["tr_device"] = "cuda"
            with unsafe_torch_load_guard():
                model = nisqaModel(args)
            df_out = model.predict()

        results: Dict[str, Dict[str, float]] = {}
        for _, row in df_out.iterrows():
            raw_deg = str(Path(str(row["deg"])).resolve())
            orig_k = tmp_to_orig.get(raw_deg, raw_deg)
            results[orig_k] = {
                "nisqa_mos": round(float(row["mos_pred"]), 4),
                "nisqa_noi": round(float(row["noi_pred"]), 4),
                "nisqa_dis": round(float(row["dis_pred"]), 4),
                "nisqa_col": round(float(row["col_pred"]), 4),
                "nisqa_lou": round(float(row["loud_pred"]), 4),
            }
        return results

    def evaluate_batch(self, wav48k_paths: List[str]) -> Dict[str, Dict[str, float]]:
        """Run official NISQA v2 batch inference with short-clip padding and per-item isolation."""
        if not wav48k_paths:
            return {}
        pairs = [(p, str(Path(p).resolve())) for p in wav48k_paths]
        try:
            return self._run_nisqa_paths(pairs)
        except Exception:
            results: Dict[str, Dict[str, float]] = {}
            for pair in pairs:
                try:
                    results.update(self._run_nisqa_paths([pair]))
                except Exception:
                    pass
            return results
