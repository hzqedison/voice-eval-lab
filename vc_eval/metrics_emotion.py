"""Engine #10: emotion2vec+ (universal speech emotion representation & preservation via FunASR).

Reuses the existing FunASR/ModelScope runtime (zero new pip dependencies) and caches strictly
inside `<project_root>/models_cache/modelscope/`.
- Mode 1 (Source vs VC): measures semantic emotion preservation via 768-dim cosine similarity
  between source speech and converted speech (`emotion_src_sim`).
- Mode 1 & Mode 2: measures segment-level emotional coherence (`emotion_consistency`) across
  4-second sliding windows using batched in-memory GPU inference (no per-segment disk WAV I/O).
"""

from __future__ import annotations

import os
import tempfile
from typing import Any, Dict, List, Optional

import numpy as np
import soundfile as sf

from .accelerator import PRECISION_FAST, amp_autocast
from .audio_io import select_active_window_starts
from .net_env import configure_local_model_cache, resolve_local_modelscope_dir

EMOTION_MODEL_ID = "iic/emotion2vec_plus_base"


def _cos_sim(a: np.ndarray, b: np.ndarray) -> float:
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na < 1e-8 or nb < 1e-8:
        return 0.0
    return float(np.clip(np.dot(a, b) / (na * nb), -1.0, 1.0))


def _parse_emo_item(r0: Dict[str, Any]) -> Dict[str, Any]:
    feats = r0.get("feats")
    emb = np.asarray(feats, dtype=np.float32).reshape(-1) if feats is not None else None
    labels = r0.get("labels") or []
    scores = [float(x) for x in (r0.get("scores") or [])]
    top_lbl = "unknown"
    top_conf = 0.0
    if labels and scores:
        best_i = int(np.argmax(scores))
        top_lbl = str(labels[best_i])
        top_conf = round(scores[best_i], 4)
    return {"emb": emb, "label": top_lbl, "confidence": top_conf}


class Emotion2VecMetric:
    def __init__(self, device: str = "cuda:0", precision_mode: str = PRECISION_FAST) -> None:
        configure_local_model_cache()
        from funasr import AutoModel

        # FunASR AutoModel accepts "cuda:0" / "cpu" (MPS falls back to cpu safely on macOS)
        dev = device if str(device).startswith("cuda") else "cpu"
        self.device = dev
        self.precision_mode = precision_mode
        local_dir = resolve_local_modelscope_dir(EMOTION_MODEL_ID, "model.pt")
        self.model = AutoModel(
            model=local_dir or EMOTION_MODEL_ID,
            hub="ms",
            device=dev,
            disable_update=True,
            disable_pbar=True,
            disable_log=True,
        )

    def move_to_device(self, target_device: str) -> bool:
        try:
            inner = getattr(self.model, "model", None)
            if inner is not None and hasattr(inner, "to"):
                inner.to(target_device)
            if hasattr(self.model, "kwargs") and isinstance(self.model.kwargs, dict):
                self.model.kwargs["device"] = target_device
            self.device = target_device
            return True
        except Exception:
            return False

    def extract(self, wav16k_path: str) -> Dict[str, Any]:
        with amp_autocast(self.device, self.precision_mode):
            res = self.model.generate(wav16k_path, granularity="utterance", extract_embedding=True)
        if not res:
            return {"emb": None, "label": "unknown", "confidence": 0.0}
        return _parse_emo_item(res[0])

    def extract_batch_waveforms(self, waveforms: List[np.ndarray], sr: int = 16000) -> List[Dict[str, Any]]:
        """Run batched in-memory emotion2vec+ inference (eliminates temp WAV disk I/O & loop overhead)."""
        if not waveforms:
            return []
        try:
            clean_wavs = [np.ascontiguousarray(w, dtype=np.float32).reshape(-1) for w in waveforms]
            with amp_autocast(self.device, self.precision_mode):
                res = self.model.generate(
                    clean_wavs,
                    granularity="utterance",
                    extract_embedding=True,
                    batch_size=min(12, len(clean_wavs)),
                )
            if isinstance(res, list) and len(res) == len(clean_wavs):
                return [_parse_emo_item(r) for r in res]
        except Exception:
            pass

        # Safe fallback using temp WAV batch
        with tempfile.TemporaryDirectory(prefix="vc_emo_seg_") as td:
            paths: List[str] = []
            for idx, seg in enumerate(waveforms):
                seg_p = os.path.join(td, f"seg_{idx}.wav")
                sf.write(seg_p, np.asarray(seg, dtype=np.float32), sr, subtype="PCM_16")
                paths.append(seg_p)
            try:
                with amp_autocast(self.device, self.precision_mode):
                    res = self.model.generate(
                        paths,
                        granularity="utterance",
                        extract_embedding=True,
                        batch_size=min(12, len(paths)),
                    )
                if isinstance(res, list) and len(res) == len(paths):
                    return [_parse_emo_item(r) for r in res]
            except Exception:
                pass
            return [self.extract(p) for p in paths]

    def evaluate(
        self,
        wav16k_path: str,
        waveform_16k: np.ndarray,
        sr: int = 16000,
        src_emb: Optional[np.ndarray] = None,
    ) -> Dict[str, Any]:
        full = self.extract(wav16k_path)
        emb = full["emb"]

        out: Dict[str, Any] = {
            "emotion_label": full["label"],
            "emotion_confidence": full["confidence"],
            "emotion_src_sim": round(_cos_sim(emb, src_emb), 4) if (emb is not None and src_emb is not None) else None,
            "emotion_consistency": None,
        }

        if emb is None:
            return out

        # Deterministic 4s sliding window (2s hop) emotional coherence
        win = int(4.0 * sr)
        hop = int(2.0 * sr)
        if len(waveform_16k) < int(5.0 * sr):
            # Conservative baseline matching CAM++ on short clips so <5s clips aren't auto-maxed to 5.0
            out["emotion_consistency"] = 0.85
            return out

        starts = select_active_window_starts(
            waveform_16k,
            sr=sr,
            win_samples=win,
            hop_samples=hop,
            max_windows=12,
            active_thresh=0.30,
            fallback_loudest=False,
        )
        active_segs: List[np.ndarray] = [waveform_16k[s : s + win] for s in starts]

        sims: List[float] = []
        if active_segs:
            seg_outs = self.extract_batch_waveforms(active_segs, sr=sr)
            for seg_res in seg_outs:
                if seg_res["emb"] is not None:
                    sims.append(_cos_sim(seg_res["emb"], emb))

        if sims:
            out["emotion_consistency"] = round(float(np.mean(sims)), 4)
        else:
            out["emotion_consistency"] = 0.85
        return out
