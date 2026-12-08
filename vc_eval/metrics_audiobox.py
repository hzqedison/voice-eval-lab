"""Deterministic audio production & enjoyment assessment via Meta Audiobox-Aesthetics."""

from __future__ import annotations

from typing import Dict

import numpy as np
import torch


class AudioboxAestheticsMetric:
    def __init__(self, device: str = "cpu") -> None:
        from audiobox_aesthetics.infer import AesPredictor

        self.device = device
        self.predictor = AesPredictor(checkpoint_pth=None, precision="fp32", data_col="path")
        # Respect explicit CPU override (AesPredictor auto-selects CUDA/MPS otherwise)
        if str(device) == "cpu" and getattr(self.predictor, "device", None) != torch.device("cpu"):
            self.predictor.device = torch.device("cpu")
            self.predictor.model = self.predictor.model.to("cpu")

    def evaluate(self, waveform_16k: np.ndarray) -> Dict[str, float]:
        wav = np.asarray(waveform_16k, dtype=np.float32).reshape(1, -1)
        wav_t = torch.from_numpy(wav)
        res = self.predictor.forward([{"path": wav_t, "sample_rate": 16000}])[0]
        return {
            "aes_pq": round(float(res.get("PQ", 0.0)), 4),
            "aes_ce": round(float(res.get("CE", 0.0)), 4),
            "aes_cu": round(float(res.get("CU", 0.0)), 4),
            "aes_pc": round(float(res.get("PC", 0.0)), 4),
        }
