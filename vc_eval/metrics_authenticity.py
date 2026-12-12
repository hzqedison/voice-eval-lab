"""Engine #12: AI Speech Authenticity / Deepfake Detection (MelodyMachine/Deepfake-audio-detection-V2).

Zero extra pip dependencies (reuses installed `transformers` + `huggingface_hub`), caches strictly
inside `<project_root>/models_cache/huggingface/hub/`, runs deterministically across 4s sliding
windows with active-speech gating on CUDA / Apple Silicon MPS / CPU, and quantifies how
human/bonafide the converted voice sounds (catching "clean yet synthetic/vocoder" artifacts).
"""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
import torch

from .accelerator import PRECISION_FAST, amp_autocast, resolve_torch_device
from .audio_io import select_active_window_starts
from .net_env import configure_local_model_cache, get_optimal_inference_profile

AUTHENTICITY_REPO_ID = "MelodyMachine/Deepfake-audio-detection-V2"


def _chunk_active_ratio(chunk: np.ndarray, sr: int = 16000) -> float:
    """Fraction of 25 ms frames in `chunk` containing audible speech (RMS > 0.008)."""
    hop = max(1, int(0.025 * sr))
    n = len(chunk) // hop
    if n <= 0:
        return 0.0
    frames = chunk[: n * hop].reshape(n, hop)
    rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
    return float(np.mean(rms > 0.008))


def _resolve_device(device: str) -> str:
    dev = str(device or "cpu")
    if dev.startswith("cuda") and torch.cuda.is_available():
        return dev
    if dev == "mps" and hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def _resolve_real_label_index(id2label: Any) -> int:
    if isinstance(id2label, dict):
        for idx, lbl in id2label.items():
            low = str(lbl).strip().lower()
            if any(tok in low for tok in ("real", "bonafide", "human")):
                try:
                    return int(idx)
                except (TypeError, ValueError):
                    pass
    return 1


class AuthenticityMetric:
    """Sliding-window human naturalness / anti-spoofing detector via Wav2Vec2 classifier."""

    def __init__(
        self,
        device: str = "cpu",
        repo_id: str = AUTHENTICITY_REPO_ID,
        precision_mode: str = PRECISION_FAST,
    ) -> None:
        configure_local_model_cache()
        from transformers import AutoFeatureExtractor, AutoModelForAudioClassification

        self.device = resolve_torch_device(device, allow_mps=True)
        self.repo_id = repo_id
        self.precision_mode = precision_mode
        try:
            self.feature_extractor = AutoFeatureExtractor.from_pretrained(repo_id, local_files_only=True)
            self.model = AutoModelForAudioClassification.from_pretrained(repo_id, local_files_only=True)
        except Exception:
            self.feature_extractor = AutoFeatureExtractor.from_pretrained(repo_id)
            self.model = AutoModelForAudioClassification.from_pretrained(repo_id)

        self.model = self.model.to(self.device).eval()
        self.real_idx = _resolve_real_label_index(getattr(self.model.config, "id2label", None))
        self.batch_size = int(get_optimal_inference_profile(self.device).get("hf_batch_size", 8))

    def move_to_device(self, target_device: str) -> bool:
        try:
            self.model = self.model.to(target_device)
            self.device = target_device
            return True
        except Exception:
            return False

    def _predict_chunk_real_prob(self, chunk: np.ndarray, sr: int = 16000) -> float:
        inputs = self.feature_extractor(
            np.asarray(chunk, dtype=np.float32),
            sampling_rate=sr,
            return_tensors="pt",
        )
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        with torch.no_grad(), amp_autocast(self.device, self.precision_mode):
            logits = self.model(**inputs).logits.float()
            probs = torch.softmax(logits, dim=-1)
        idx = min(max(0, self.real_idx), probs.shape[-1] - 1)
        return float(probs[0, idx].item())

    def _predict_batch_real_probs(self, chunks: List[np.ndarray], sr: int = 16000) -> List[float]:
        if not chunks:
            return []
        if len(chunks) == 1:
            return [self._predict_chunk_real_prob(chunks[0], sr=sr)]
        arrs = [np.asarray(c, dtype=np.float32) for c in chunks]
        inputs = self.feature_extractor(arrs, sampling_rate=sr, return_tensors="pt")
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        with torch.no_grad(), amp_autocast(self.device, self.precision_mode):
            logits = self.model(**inputs).logits.float()
            probs = torch.softmax(logits, dim=-1)
        idx = min(max(0, self.real_idx), probs.shape[-1] - 1)
        return [float(p) for p in probs[:, idx].detach().cpu().tolist()]

    def evaluate(
        self,
        waveform_16k: np.ndarray,
        sr: int = 16000,
        win_sec: float = 4.0,
        hop_sec: float = 2.0,
    ) -> Dict[str, Any]:
        wav = np.asarray(waveform_16k, dtype=np.float32).reshape(-1)
        if len(wav) < int(0.4 * sr):
            return {
                "auth_real_prob": 0.5,
                "auth_real_p20": 0.5,
                "auth_real_min": 0.5,
                "auth_fake_prob": 0.5,
                "_timeline": [],
            }

        win_samples = int(win_sec * sr)
        hop_samples = max(1, int(hop_sec * sr))
        min_tail = int(0.5 * sr)

        windows: List[tuple[float, float, np.ndarray]] = []
        if len(wav) <= win_samples:
            windows.append((0.0, len(wav) / float(sr), wav))
        else:
            starts = select_active_window_starts(
                wav,
                sr=sr,
                win_samples=win_samples,
                hop_samples=hop_samples,
                max_windows=16,
                active_thresh=0.25,
                fallback_loudest=True,
            )
            for start in starts:
                end = min(len(wav), start + win_samples)
                chunk = wav[start:end]
                if len(chunk) < min_tail:
                    continue
                windows.append((start / float(sr), end / float(sr), chunk))

        probs: List[float] = [0.0] * len(windows)
        full_indices = [i for i, (_, _, ch) in enumerate(windows) if len(ch) == win_samples]
        tail_indices = [i for i, (_, _, ch) in enumerate(windows) if len(ch) != win_samples]

        for b_start in range(0, len(full_indices), max(1, self.batch_size)):
            b_idx = full_indices[b_start : b_start + max(1, self.batch_size)]
            b_probs = self._predict_batch_real_probs([windows[i][2] for i in b_idx], sr=sr)
            for idx, p_real in zip(b_idx, b_probs):
                probs[idx] = float(np.clip(p_real, 0.0, 1.0))

        for idx in tail_indices:
            probs[idx] = float(np.clip(self._predict_chunk_real_prob(windows[idx][2], sr=sr), 0.0, 1.0))

        timeline: List[Dict[str, float]] = [
            {"t": round(0.5 * (st_s + ed_s), 2), "score": round(p_real, 4)}
            for (st_s, ed_s, _), p_real in zip(windows, probs)
        ]

        arr = np.sort(np.asarray(probs, dtype=np.float64))
        tail_k = max(1, int(np.ceil(len(arr) * 0.20)))
        mean_p = float(np.mean(arr))
        p20 = float(np.mean(arr[:tail_k]))
        min_p = float(arr[0])
        return {
            "auth_real_prob": round(mean_p, 4),
            "auth_real_p20": round(p20, 4),
            "auth_real_min": round(min_p, 4),
            "auth_fake_prob": round(1.0 - mean_p, 4),
            "_timeline": timeline,
        }
