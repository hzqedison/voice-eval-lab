"""Deterministic reference-free PESQ / STOI / SI-SDR estimation via TorchAudio SQUIM."""

from __future__ import annotations

from typing import Dict, List, Optional

import math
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

    def evaluate(self, waveform_16k: np.ndarray) -> Dict[str, Optional[float]]:
        wav = np.asarray(waveform_16k, dtype=np.float32).reshape(-1)
        if wav.size == 0 or float(np.sqrt(np.mean(wav ** 2))) < 1e-6:
            return {"squim_stoi": None, "squim_pesq": None, "squim_sisdr": None}
        sr = 16000
        # Deterministic 6s sliding windows (5s hop, max 6 active windows) keep CPU DPRNN/TasNet
        # memory & macOS wall-clock time tightly bounded on 40s+ clips with zero drift.
        win = 6 * sr
        hop = 5 * sr
        chunks: List[np.ndarray] = []
        if len(wav) <= win:
            chunks.append(wav)
        else:
            starts = list(range(0, len(wav) - win + 1, hop))
            if starts[-1] + win < len(wav):
                starts.append(len(wav) - win)
            if len(starts) > 6:
                idxs = np.linspace(0, len(starts) - 1, 6, dtype=int)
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
                if float(np.sqrt(np.mean(c ** 2))) < 1e-6:
                    continue
                t = torch.from_numpy(c).unsqueeze(0).to(self.device)
                stoi_t, pesq_t, sisdr_t = self.model(t)
                sv, pv, dv = float(stoi_t.item()), float(pesq_t.item()), float(sisdr_t.item())
                del t, stoi_t, pesq_t, sisdr_t
                if math.isfinite(sv):
                    stois.append(float(np.clip(sv, 0.0, 1.0)))
                if math.isfinite(pv):
                    pesqs.append(float(np.clip(pv, 1.0, 4.5)))
                if math.isfinite(dv):
                    sisdrs.append(float(np.clip(dv, -10.0, 35.0)))

        return {
            "squim_stoi": round(float(np.mean(stois)), 4) if stois else None,
            "squim_pesq": round(float(np.mean(pesqs)), 4) if pesqs else None,
            "squim_sisdr": round(float(np.mean(sisdrs)), 4) if sisdrs else None,
        }
