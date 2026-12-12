"""Deterministic reference-free PESQ / STOI / SI-SDR estimation via TorchAudio SQUIM."""

from __future__ import annotations

from typing import Dict, List, Optional

import math
import numpy as np
import torch

from .audio_io import select_active_window_starts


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
            starts = select_active_window_starts(
                wav,
                sr=sr,
                win_samples=win,
                hop_samples=hop,
                max_windows=6,
                active_thresh=0.25,
                fallback_loudest=True,
            )
            chunks = [wav[st : st + win] for st in starts]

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
