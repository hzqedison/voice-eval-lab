"""Engine #16: Microsoft DistillMOS (XLS-R distilled multilingual perceptual MOS)."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np
import torch

from .audio_io import chunk_active_ratio


def _extract_windows(wav: np.ndarray, sr: int = 16000) -> List[Tuple[float, float, np.ndarray]]:
    win_len = 6 * sr
    hop_len = 3 * sr
    if len(wav) <= win_len:
        if len(wav) < int(0.5 * sr):
            wav = np.pad(wav, (0, int(0.5 * sr) - len(wav)))
        return [(0.0, round(len(wav) / float(sr), 2), wav)]

    starts = list(range(0, len(wav) - win_len + 1, hop_len))
    if starts[-1] + win_len < len(wav):
        starts.append(len(wav) - win_len)
    if len(starts) > 12:
        idxs = np.linspace(0, len(starts) - 1, 12, dtype=int)
        starts = [starts[i] for i in idxs]

    windows: List[Tuple[float, float, np.ndarray]] = []
    for st in starts:
        chunk = wav[st : st + win_len]
        if chunk_active_ratio(chunk, sr=sr) >= 0.25:
            windows.append((round(st / float(sr), 2), round((st + win_len) / float(sr), 2), chunk))

    if not windows:
        st0 = starts[0]
        windows.append((round(st0 / float(sr), 2), round((st0 + win_len) / float(sr), 2), wav[st0 : st0 + win_len]))
    return windows


class DistillMOSMetric:
    """Microsoft Distill-MOS v7 SQA predictor running deterministically over active speech windows."""

    def __init__(self, device: str = "cpu") -> None:
        import distillmos

        self.device = device if (str(device).startswith("cuda") and torch.cuda.is_available()) else "cpu"
        self.model = distillmos.ConvTransformerSQAModel().to(self.device).eval()

    def evaluate(self, waveform_16k: np.ndarray, sr: int = 16000) -> Dict[str, Any]:
        wav = np.asarray(waveform_16k, dtype=np.float32).reshape(-1)
        wins = _extract_windows(wav, sr=sr)
        scores: List[float] = []
        timeline: List[Dict[str, float]] = []

        with torch.no_grad():
            for st, ed, chunk in wins:
                x = torch.from_numpy(np.asarray(chunk, dtype=np.float32)).unsqueeze(0).to(self.device)
                val = float(self.model(x).squeeze().item())
                val = float(np.clip(val, 1.0, 5.0))
                scores.append(val)
                timeline.append({"start": st, "end": ed, "score": round(val, 4)})

        arr = np.asarray(scores, dtype=np.float64)
        k_tail = max(1, int(np.ceil(0.20 * len(arr))))
        p20 = float(np.mean(np.sort(arr)[:k_tail]))
        return {
            "distillmos_mos": round(float(np.mean(arr)), 4),
            "distillmos_p20": round(p20, 4),
            "distillmos_min": round(float(np.min(arr)), 4),
            "_timeline": timeline,
        }
