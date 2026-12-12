"""Engine #16: Microsoft DistillMOS (XLS-R distilled multilingual perceptual MOS)."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np
import torch

from .accelerator import PRECISION_FAST, amp_autocast, resolve_torch_device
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
    """Microsoft Distill-MOS v7 SQA predictor running deterministically over batched active windows."""

    def __init__(self, device: str = "cpu", precision_mode: str = PRECISION_FAST) -> None:
        import distillmos

        self.device = resolve_torch_device(device, allow_mps=True)
        self.precision_mode = precision_mode
        self.model = distillmos.ConvTransformerSQAModel().to(self.device).eval()

    def move_to_device(self, target_device: str) -> bool:
        try:
            self.model = self.model.to(target_device)
            self.device = target_device
            return True
        except Exception:
            return False

    def evaluate(self, waveform_16k: np.ndarray, sr: int = 16000) -> Dict[str, Any]:
        wav = np.asarray(waveform_16k, dtype=np.float32).reshape(-1)
        wins = _extract_windows(wav, sr=sr)
        scores: List[float] = []
        timeline: List[Dict[str, float]] = []

        # Cap mini-batch size (4 windows) so Apple Silicon / CPU never allocates a huge activation tensor
        same_len = len(wins) > 1 and len({len(c) for _, _, c in wins}) == 1
        max_bs = 4
        with torch.no_grad(), amp_autocast(self.device, self.precision_mode):
            if same_len:
                try:
                    for st_i in range(0, len(wins), max_bs):
                        sub_w = wins[st_i : st_i + max_bs]
                        batch = torch.from_numpy(
                            np.stack([np.asarray(c, dtype=np.float32) for _, _, c in sub_w], axis=0)
                        ).to(self.device)
                        vals = self.model(batch).detach().float().cpu().numpy().reshape(-1)
                        if len(vals) != len(sub_w):
                            raise RuntimeError("DistillMOS batch shape mismatch")
                        for (st, ed, _), raw_v in zip(sub_w, vals):
                            val = float(np.clip(float(raw_v), 1.0, 5.0))
                            scores.append(val)
                            timeline.append({"start": st, "end": ed, "score": round(val, 4)})
                        del batch, vals
                except Exception:
                    scores.clear()
                    timeline.clear()
            if not scores:
                for st, ed, chunk in wins:
                    x = torch.from_numpy(np.asarray(chunk, dtype=np.float32)).unsqueeze(0).to(self.device)
                    val = float(self.model(x).detach().float().squeeze().item())
                    val = float(np.clip(val, 1.0, 5.0))
                    scores.append(val)
                    timeline.append({"start": st, "end": ed, "score": round(val, 4)})
                    del x

        arr = np.asarray(scores, dtype=np.float64)
        k_tail = max(1, int(np.ceil(0.20 * len(arr))))
        p20 = float(np.mean(np.sort(arr)[:k_tail]))
        return {
            "distillmos_mos": round(float(np.mean(arr)), 4),
            "distillmos_p20": round(p20, 4),
            "distillmos_min": round(float(np.min(arr)), 4),
            "_timeline": timeline,
        }
