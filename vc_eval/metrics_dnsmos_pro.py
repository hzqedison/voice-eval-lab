"""Engine #17: DNSMOS Pro (KTH/Interspeech probabilistic MOS mean + uncertainty variance)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Tuple

import librosa
import numpy as np
import torch

from .accelerator import PRECISION_FAST, amp_autocast, resolve_torch_device
from .audio_io import chunk_active_ratio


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
    active: List[Tuple[float, float, np.ndarray]] = []
    for st in starts:
        seg = wav[st : st + target_len].astype(np.float32)
        if chunk_active_ratio(seg, sr=sr) >= 0.25:
            active.append((round(st / float(sr), 2), round((st + target_len) / float(sr), 2), seg))
    if not active:
        best_st = max(starts, key=lambda s: float(np.mean(wav[s : s + target_len] ** 2)))
        active.append((
            round(best_st / float(sr), 2),
            round((best_st + target_len) / float(sr), 2),
            wav[best_st : best_st + target_len].astype(np.float32),
        ))
    return active


class DNSMOSProMetric:
    """Interspeech DNSMOS Pro Gaussian MOS predictor (NISQA TorchScript checkpoint)."""

    def __init__(self, weight_path: str | Path, device: str = "cpu", precision_mode: str = PRECISION_FAST) -> None:
        wp = Path(weight_path)
        if not wp.is_file() or wp.stat().st_size < 100_000:
            from .model_updater import sync_engine_update
            from .net_env import get_dnsmos_pro_weight_path

            sync_engine_update("dnsmos_pro", allow_mirror_fallback=True)
            wp = Path(get_dnsmos_pro_weight_path())
        if not wp.is_file():
            raise FileNotFoundError(f"Missing DNSMOS Pro weight at {wp}")
        self.device = resolve_torch_device(device, allow_mps=True)
        self.precision_mode = precision_mode
        try:
            self.model = torch.jit.load(str(wp), map_location=self.device).eval()
        except Exception:
            self.device = "cpu"
            self.model = torch.jit.load(str(wp), map_location="cpu").eval()

    def move_to_device(self, target_device: str) -> bool:
        try:
            self.model = self.model.to(target_device)
            self.device = target_device
            return True
        except Exception:
            return False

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

        specs = [self._compute_log_spec(seg) for _, _, seg in chunks]
        with torch.no_grad(), amp_autocast(self.device, self.precision_mode):
            batched_ok = False
            if len(specs) > 1:
                try:
                    bt = torch.cat(specs, dim=0).to(self.device)
                    preds = self.model(bt).detach().float().cpu().numpy()
                    if preds.shape[0] == len(chunks):
                        for (st, ed, _), pred in zip(chunks, preds):
                            m_val = float(np.clip(pred[0], 1.0, 5.0))
                            v_val = float(max(0.0, pred[1]))
                            means.append(m_val)
                            vars_out.append(v_val)
                            timeline.append({"start": st, "end": ed, "score": round(m_val, 4), "var": round(v_val, 4)})
                        batched_ok = True
                except Exception:
                    means.clear()
                    vars_out.clear()
                    timeline.clear()
            if not batched_ok:
                for (st, ed, _), sp in zip(chunks, specs):
                    pred = self.model(sp.to(self.device)).detach().float().cpu().numpy()[0]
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
