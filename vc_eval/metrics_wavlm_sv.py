"""Engine #13: Global Multilingual Speaker Verification (microsoft/wavlm-base-plus-sv).

Zero extra pip dependencies (reuses installed `transformers` + `huggingface_hub`), caches strictly
inside `<project_root>/models_cache/huggingface/hub/`, runs deterministically across active speech
chunks on CUDA / Apple Silicon MPS / CPU, and measures:
  - Cross-lingual intra-clip speaker consistency (`wavlm_consistency_mean`, `wavlm_consistency_min`)
  - Source speaker de-identification cosine similarity (`wavlm_src_sim`)
  - Optional Target Reference speaker cosine similarity (`wavlm_tgt_sim`)
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np
import torch

from .accelerator import PRECISION_FAST, amp_autocast, resolve_torch_device
from .audio_io import select_active_window_starts
from .net_env import configure_local_model_cache, get_optimal_inference_profile

WAVLM_SV_REPO_ID = "microsoft/wavlm-base-plus-sv"


def _resolve_device(device: str) -> str:
    dev = str(device or "cpu")
    if dev.startswith("cuda") and torch.cuda.is_available():
        return dev
    if dev == "mps" and hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def _chunk_active_ratio(chunk: np.ndarray, sr: int = 16000) -> float:
    hop = max(1, int(0.025 * sr))
    n = len(chunk) // hop
    if n <= 0:
        return 0.0
    frames = chunk[: n * hop].reshape(n, hop)
    rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
    return float(np.mean(rms > 0.008))


def _l2_norm(vec: np.ndarray) -> Optional[np.ndarray]:
    arr = np.asarray(vec, dtype=np.float32).reshape(-1)
    n = float(np.linalg.norm(arr))
    if n <= 1e-12:
        return None
    return (arr / n).astype(np.float32)


class WavLMSpeakerMetric:
    """Global x-vector speaker verification & timbre consistency via Microsoft WavLM-Base-Plus-SV."""

    def __init__(
        self,
        device: str = "cpu",
        repo_id: str = WAVLM_SV_REPO_ID,
        precision_mode: str = PRECISION_FAST,
    ) -> None:
        configure_local_model_cache()
        from transformers import AutoFeatureExtractor, AutoModelForAudioXVector

        self.device = resolve_torch_device(device, allow_mps=True)
        self.repo_id = repo_id
        self.precision_mode = precision_mode
        try:
            self.feature_extractor = AutoFeatureExtractor.from_pretrained(repo_id, local_files_only=True)
            self.model = AutoModelForAudioXVector.from_pretrained(repo_id, local_files_only=True)
        except Exception:
            self.feature_extractor = AutoFeatureExtractor.from_pretrained(repo_id)
            self.model = AutoModelForAudioXVector.from_pretrained(repo_id)

        self.model = self.model.to(self.device).eval()
        self.batch_size = int(get_optimal_inference_profile(self.device).get("hf_batch_size", 8))

    def move_to_device(self, target_device: str) -> bool:
        try:
            self.model = self.model.to(target_device)
            self.device = target_device
            return True
        except Exception:
            return False

    def _encode_segment(self, seg: np.ndarray, sr: int = 16000) -> Optional[np.ndarray]:
        arr = np.asarray(seg, dtype=np.float32).reshape(-1)
        if len(arr) < int(0.3 * sr):
            return None
        inputs = self.feature_extractor(arr, sampling_rate=sr, return_tensors="pt")
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        with torch.no_grad(), amp_autocast(self.device, self.precision_mode):
            emb = self.model(**inputs).embeddings[0].detach().float().cpu().numpy()
        return _l2_norm(emb)

    def _encode_equal_segments_batch(self, segs: List[np.ndarray], sr: int = 16000) -> List[Optional[np.ndarray]]:
        if not segs:
            return []
        if len(segs) == 1:
            return [self._encode_segment(segs[0], sr=sr)]
        arrs = [np.asarray(s, dtype=np.float32).reshape(-1) for s in segs]
        inputs = self.feature_extractor(arrs, sampling_rate=sr, return_tensors="pt")
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        with torch.no_grad(), amp_autocast(self.device, self.precision_mode):
            embs = self.model(**inputs).embeddings.detach().float().cpu().numpy()
        return [_l2_norm(embs[i]) for i in range(len(arrs))]

    def extract_embedding(self, waveform_16k: np.ndarray, sr: int = 16000) -> Optional[np.ndarray]:
        wav = np.asarray(waveform_16k, dtype=np.float32).reshape(-1)
        if len(wav) < int(0.3 * sr):
            return None

        max_direct = int(16.0 * sr)
        if len(wav) <= max_direct:
            return self._encode_segment(wav, sr=sr)

        # Filter all candidate 8s windows for active speech BEFORE subsampling to 4 evenly-spaced embeddings
        seg_len = int(8.0 * sr)
        starts = select_active_window_starts(
            wav,
            sr=sr,
            win_samples=seg_len,
            hop_samples=int(4.0 * sr),
            max_windows=4,
            active_thresh=0.15,
            fallback_loudest=True,
        )
        embs: List[np.ndarray] = []
        for s in starts:
            e = self._encode_segment(wav[s : s + seg_len], sr=sr)
            if e is not None:
                embs.append(e)
        if not embs:
            return None
        return _l2_norm(np.mean(np.stack(embs, axis=0), axis=0))

    def evaluate(
        self,
        waveform_16k: np.ndarray,
        sr: int = 16000,
        src_emb: Optional[np.ndarray] = None,
        tgt_emb: Optional[np.ndarray] = None,
    ) -> Dict[str, Any]:
        wav = np.asarray(waveform_16k, dtype=np.float32).reshape(-1)
        full_emb = self.extract_embedding(wav, sr=sr)
        if full_emb is None:
            return {}

        win_samples = int(3.0 * sr)
        hop_samples = int(1.5 * sr)
        min_tail = int(1.0 * sr)
        chunks: List[np.ndarray] = []
        if len(wav) > win_samples:
            all_starts = select_active_window_starts(
                wav,
                sr=sr,
                win_samples=win_samples,
                hop_samples=hop_samples,
                max_windows=16,
                active_thresh=0.25,
                fallback_loudest=False,
            )
            for s in all_starts:
                chunk = wav[s : min(len(wav), s + win_samples)]
                if len(chunk) < min_tail:
                    continue
                chunks.append(chunk)

        sims: List[float] = []
        full_chunks = [ch for ch in chunks if len(ch) == win_samples]
        tail_chunks = [ch for ch in chunks if len(ch) != win_samples]

        for b_start in range(0, len(full_chunks), max(1, self.batch_size)):
            b_embs = self._encode_equal_segments_batch(full_chunks[b_start : b_start + max(1, self.batch_size)], sr=sr)
            for ce in b_embs:
                if ce is not None:
                    sims.append(float(np.clip(np.dot(ce, full_emb), -1.0, 1.0)))

        for ch in tail_chunks:
            ce = self._encode_segment(ch, sr=sr)
            if ce is not None:
                sims.append(float(np.clip(np.dot(ce, full_emb), -1.0, 1.0)))

        if sims:
            cons_mean = float(np.mean(sims))
            cons_min = float(np.min(sims))
        else:
            # Conservative baseline matching CAM++ / emotion2vec+ so short clips aren't auto-maxed to 5.0
            cons_mean = 0.85
            cons_min = 0.85

        out: Dict[str, Any] = {
            "wavlm_consistency_mean": round(cons_mean, 4),
            "wavlm_consistency_min": round(cons_min, 4),
        }
        if src_emb is not None:
            out["wavlm_src_sim"] = round(float(np.clip(np.dot(full_emb, src_emb), -1.0, 1.0)), 4)
        if tgt_emb is not None:
            out["wavlm_tgt_sim"] = round(float(np.clip(np.dot(full_emb, tgt_emb), -1.0, 1.0)), 4)
        return out
