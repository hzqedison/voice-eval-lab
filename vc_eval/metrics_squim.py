"""Deterministic reference-free PESQ / STOI / SI-SDR estimation via TorchAudio SQUIM."""

from __future__ import annotations

from typing import Dict, List

import numpy as np
import torch

from .audio_io import chunk_active_ratio


class SQUIMMetric:
    def __init__(self, device: str = "cpu") -> None:
        from torchaudio.pipelines import SQUIM_OBJECTIVE

        self.device = device
        self.model = SQUIM_OBJECTIVE.get_model()
        self.model.eval()
        if device.startswith("cuda") and torch.cuda.is_available():
            self.model = self.model.to(device)

    def evaluate(self, waveform_16k: np.ndarray) -> Dict[str, float]:
        wav = np.asarray(waveform_16k, dtype=np.float32).reshape(-1)
        sr = 16000
        # Use deterministic 10s sliding windows (5s hop) to stay well within 8GB VRAM for long audio
        win = 10 * sr
        hop = 5 * sr
        chunks: List[np.ndarray] = []
        if len(wav) <= win:
            chunks.append(wav)
        else:
            starts = list(range(0, len(wav) - win + 1, hop))
            if starts[-1] + win < len(wav):
                starts.append(len(wav) - win)
            if len(starts) > 10:
                idxs = np.linspace(0, len(starts) - 1, 10, dtype=int)
                starts = [starts[i] for i in idxs]
            for st in starts:
                c = wav[st : st + win]
                if chunk_active_ratio(c, sr=sr) >= 0.25:
                    chunks.append(c)
            if not chunks:
                best_st = max(starts, key=lambda s: float(np.mean(wav[s : s + win] ** 2)))
                chunks.append(wav[best_st : best_st + win])

        stois, pesqs, sisdrs = [], [], []
        with torch.no_grad():
            for c in chunks:
                t = torch.from_numpy(c).unsqueeze(0).to(self.device)
                stoi_t, pesq_t, sisdr_t = self.model(t)
                stois.append(float(np.clip(stoi_t.item(), 0.0, 1.0)))
                pesqs.append(float(np.clip(pesq_t.item(), 1.0, 4.5)))
                sisdrs.append(float(np.clip(sisdr_t.item(), -10.0, 35.0)))

        return {
            "squim_stoi": round(float(np.mean(stois)), 4),
            "squim_pesq": round(float(np.mean(pesqs)), 4),
            "squim_sisdr": round(float(np.mean(sisdrs)), 4),
        }
