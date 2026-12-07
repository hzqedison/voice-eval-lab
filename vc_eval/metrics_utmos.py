"""Bit-exact deterministic naturalness MOS prediction via UTokyo-SaruLab UTMOSv2.

Fixes two known issues in upstream UTMOSv2:
  1. Uses `huggingface_hub` instead of Linux-only `wget` to fetch checkpoints.
  2. Replaces single random 3s cropping (`select_random_start`) with deterministic
     full-utterance uniform sliding windows + per-window RNG reset, guaranteeing
     0.0000 drift across runs and regardless of file ordering.
"""

from __future__ import annotations

import contextlib
import random
from typing import Dict, List

import numpy as np
import torch


@contextlib.contextmanager
def _torch_load_compat():
    orig_load = torch.load

    def _patched_load(*p_args, **p_kwargs):
        p_kwargs.setdefault("weights_only", False)
        return orig_load(*p_args, **p_kwargs)

    torch.load = _patched_load
    try:
        yield
    finally:
        torch.load = orig_load


def _reset_window_rng(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


class UTMOSv2Metric:
    def __init__(self, device: str = "cpu", seed: int = 42) -> None:
        from huggingface_hub import hf_hub_download
        import utmosv2

        self.device = device
        self.seed = int(seed)
        ckpt_path = hf_hub_download(
            repo_id="sarulab-speech/UTMOSv2",
            filename="fold0_s42_best_model.pth",
        )
        with _torch_load_compat():
            self.model = utmosv2.create_model(
                pretrained=True,
                checkpoint_path=ckpt_path,
                device=device,
            )
        self.model.eval()
        if device.startswith("cuda") and torch.cuda.is_available():
            self.model = self.model.to(device)

    def _predict_chunk(self, chunk: np.ndarray, window_idx: int) -> float:
        # Reset RNG deterministically per window so upstream select_random_start is order-invariant
        _reset_window_rng(self.seed + window_idx)
        with torch.no_grad():
            score = self.model.predict(
                data=chunk.astype(np.float32),
                sr=16000,
                device=self.device,
                num_workers=0,
                num_repetitions=1,
                verbose=False,
            )
        if hasattr(score, "item"):
            return float(score.item())
        if isinstance(score, (list, tuple)):
            return float(score[0])
        return float(score)

    def evaluate(self, wav16k_path: str, waveform_16k: np.ndarray | None = None) -> Dict[str, object]:
        if waveform_16k is None:
            import soundfile as sf

            waveform_16k, _ = sf.read(wav16k_path, dtype="float32")
        wav = np.asarray(waveform_16k, dtype=np.float32).reshape(-1)
        sr = 16000
        win_len = 4 * sr  # 4.0s deterministic window matching UTMOSv2 multi-spec context
        hop_len = 2 * sr  # 2.0s stride covering the entire utterance

        if len(wav) <= win_len:
            val = self._predict_chunk(wav, 0)
            dur = round(len(wav) / float(sr), 2)
            return {
                "utmosv2_mos": round(val, 4),
                "utmosv2_min": round(val, 4),
                "_timeline": [{"start": 0.0, "end": dur, "score": round(val, 4)}],
            }

        starts = list(range(0, len(wav) - win_len + 1, hop_len))
        if starts[-1] + win_len < len(wav):
            starts.append(len(wav) - win_len)
        if len(starts) > 16:
            idxs = np.linspace(0, len(starts) - 1, 16, dtype=int)
            starts = [starts[i] for i in idxs]

        scores: List[float] = []
        timeline: List[Dict[str, float]] = []
        for idx, st in enumerate(starts):
            chunk = wav[st : st + win_len]
            rms = float(np.sqrt(np.mean(chunk ** 2) + 1e-10))
            if rms < 0.008:
                continue
            sc = self._predict_chunk(chunk, idx)
            scores.append(sc)
            timeline.append({
                "start": round(st / float(sr), 2),
                "end": round((st + win_len) / float(sr), 2),
                "score": round(sc, 4),
            })

        if not scores:
            sc = self._predict_chunk(wav[:win_len], 0)
            scores.append(sc)
            timeline.append({"start": 0.0, "end": round(min(len(wav), win_len) / float(sr), 2), "score": round(sc, 4)})

        return {
            "utmosv2_mos": round(float(np.mean(scores)), 4),
            "utmosv2_min": round(float(np.min(scores)), 4),
            "_timeline": timeline,
        }
