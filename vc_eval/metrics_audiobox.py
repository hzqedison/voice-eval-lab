"""Deterministic & batched audio production & enjoyment assessment via Meta Audiobox-Aesthetics."""

from __future__ import annotations

from typing import Dict, List

import numpy as np
import torch

from .accelerator import PRECISION_FAST, detect_accelerators, resolve_torch_device


class AudioboxAestheticsMetric:
    def __init__(self, device: str = "cpu", precision_mode: str = PRECISION_FAST) -> None:
        from audiobox_aesthetics.infer import AesPredictor

        self.device = resolve_torch_device(device, allow_mps=True)
        self.precision_mode = precision_mode
        acc = detect_accelerators()
        use_bf16 = (
            precision_mode == PRECISION_FAST
            and self.device.startswith("cuda")
            and bool(acc.get("cuda_bf16_ok"))
        )
        prec = "bf16" if use_bf16 else "fp32"
        bs = 8 if self.device != "cpu" else 2
        self.predictor = AesPredictor(checkpoint_pth=None, precision=prec, batch_size=bs, data_col="path")
        # Align predictor device cleanly with requested device (CUDA / MPS / CPU)
        target_dev = torch.device(self.device)
        if getattr(self.predictor, "device", None) != target_dev:
            self.predictor.device = target_dev
            self.predictor.model = self.predictor.model.to(target_dev)

    def move_to_device(self, target_device: str) -> bool:
        try:
            td = torch.device(target_device)
            self.predictor.model = self.predictor.model.to(td)
            self.predictor.device = td
            self.device = target_device
            return True
        except Exception:
            return False

    def evaluate_batch(self, waveforms_16k: List[np.ndarray]) -> List[Dict[str, float]]:
        if not waveforms_16k:
            return []
        payload = [
            {"path": torch.from_numpy(np.asarray(w, dtype=np.float32).reshape(1, -1)), "sample_rate": 16000}
            for w in waveforms_16k
        ]
        with torch.inference_mode():
            try:
                res_list = self.predictor.forward(payload)
            except Exception:
                res_list = [self.predictor.forward([item])[0] for item in payload]
        return [
            {
                "aes_pq": round(float(res.get("PQ", 0.0)), 4),
                "aes_ce": round(float(res.get("CE", 0.0)), 4),
                "aes_cu": round(float(res.get("CU", 0.0)), 4),
                "aes_pc": round(float(res.get("PC", 0.0)), 4),
            }
            for res in res_list
        ]

    def evaluate(self, waveform_16k: np.ndarray) -> Dict[str, float]:
        return self.evaluate_batch([waveform_16k])[0]
