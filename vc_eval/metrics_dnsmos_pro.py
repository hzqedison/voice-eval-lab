"""Engine #17: DNSMOS Pro (KTH/Interspeech probabilistic MOS mean + uncertainty variance)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Tuple

import librosa
import numpy as np
import torch


def _chunk_for_dnsmos_pro(wav: np.ndarray, sr: int = 16000) -> List[Tuple[float, float, np.ndarray]]:
    target_len = 10 * sr
    hop_len = 5 * sr
    if len(wav) <= target_len:
        if len(wav) == 0:
            return [(0.0, 1.0, np.zeros(target_len, dtype=np.float32))]
        reps = int(np.ceil(target_len / float(len(wav))))
        padded = np.tile(wav, reps)[:target_len]
        return [(0.0, round(len(wav) / float(sr), 2), padded.astype(np.float32))]

    starts = list(range(0, len(wav) - target_len + 1, hop_len))
    if starts[-1] + target_len < len(wav):
        starts.append(len(wav) - target_len)
    if len(starts) > 10:
        idxs = np.linspace(0, len(starts) - 1, 10, dtype=int)
        starts = [starts[i] for i in idxs]
    return [
        (round(st / float(sr), 2), round((st + target_len) / float(sr), 2), wav[st : st + target_len].astype(np.float32))
        for st in starts
    ]


class DNSMOSProMetric:
    """Interspeech DNSMOS Pro Gaussian MOS predictor (NISQA TorchScript checkpoint)."""

    def __init__(self, weight_path: str | Path, device: str = "cpu") -> None:
        wp = Path(weight_path)
        if not wp.is_file():
            raise FileNotFoundError(f"Missing DNSMOS Pro weight at {wp}")
        self.device = device if (str(device).startswith("cuda") and torch.cuda.is_available()) else "cpu"
        self.model = torch.jit.load(str(wp), map_location=self.device).eval()

    @staticmethod
    def _compute_log_spec(samples: np.ndarray) -> torch.Tensor:
        spec = librosa.stft(y=np.asarray(samples, dtype=np.float32), win_length=320, hop_length=160, n_fft=320)
        mag = np.abs(spec.T)
        mag = np.clip(mag, 10.0 ** (-7), 10.0 ** 7)
        log_mag = np.log10(mag).astype(np.float32)
        return torch.from_numpy(log_mag).unsqueeze(0).unsqueeze(0)

    def evaluate(self, waveform_16k: np.ndarray, sr: int = 16000) -> Dict[str, Any]:
        wav = np.asarray(waveform_16k, dtype=np.float32).reshape(-1)
        chunks = _chunk_for_dnsmos_pro(wav, sr=sr)
        means: List[float] = []
        vars_out: List[float] = []
        timeline: List[Dict[str, float]] = []

        with torch.no_grad():
            for st, ed, seg in chunks:
                tens = self._compute_log_spec(seg).to(self.device)
                pred = self.model(tens).detach().cpu().numpy()[0]
                m_val = float(np.clip(pred[0], 1.0, 5.0))
                v_val = float(max(0.0, pred[1]))
                means.append(m_val)
                vars_out.append(v_val)
                timeline.append({"start": st, "end": ed, "score": round(m_val, 4), "var": round(v_val, 4)})

        return {
            "dnsmos_pro_mos": round(float(np.mean(means)), 4),
            "dnsmos_pro_var": round(float(np.mean(vars_out)), 4),
            "dnsmos_pro_min": round(float(np.min(means)), 4),
            "_timeline": timeline,
        }
