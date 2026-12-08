"""Engine #10: emotion2vec+ (universal speech emotion representation & preservation via FunASR).

Reuses the existing FunASR/ModelScope runtime (zero new pip dependencies) and caches strictly
inside `<project_root>/models_cache/modelscope/`.
- Mode 1 (Source vs VC): measures semantic emotion preservation via 768-dim cosine similarity
  between source speech and converted speech (`emotion_src_sim`).
- Mode 1 & Mode 2: measures segment-level emotional coherence (`emotion_consistency`) across
  4-second sliding windows and detects primary emotion label (`emotion_label`).
"""

from __future__ import annotations

import os
import tempfile
from typing import Any, Dict, List, Optional

import numpy as np
import soundfile as sf

from .audio_io import chunk_active_ratio
from .net_env import configure_local_model_cache, resolve_local_modelscope_dir

EMOTION_MODEL_ID = "iic/emotion2vec_plus_base"


def _cos_sim(a: np.ndarray, b: np.ndarray) -> float:
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na < 1e-8 or nb < 1e-8:
        return 0.0
    return float(np.clip(np.dot(a, b) / (na * nb), -1.0, 1.0))


class Emotion2VecMetric:
    def __init__(self, device: str = "cuda:0") -> None:
        configure_local_model_cache()
        from funasr import AutoModel

        # FunASR AutoModel accepts "cuda:0" / "cpu" (MPS falls back to cpu safely on macOS)
        dev = device if str(device).startswith("cuda") else "cpu"
        local_dir = resolve_local_modelscope_dir(EMOTION_MODEL_ID, "model.pt")
        self.model = AutoModel(
            model=local_dir or EMOTION_MODEL_ID,
            hub="ms",
            device=dev,
            disable_update=True,
            disable_pbar=True,
            disable_log=True,
        )

    def extract(self, wav16k_path: str) -> Dict[str, Any]:
        res = self.model.generate(wav16k_path, granularity="utterance", extract_embedding=True)
        if not res:
            return {"emb": None, "label": "unknown", "confidence": 0.0}
        r0 = res[0]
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
            out["emotion_consistency"] = 1.0
            return out

        sims: List[float] = []
        starts = list(range(0, max(1, len(waveform_16k) - win + 1), hop))
        if len(starts) > 12:
            idxs = np.linspace(0, len(starts) - 1, 12, dtype=int)
            starts = [starts[i] for i in idxs]
        with tempfile.TemporaryDirectory(prefix="vc_emo_seg_") as td:
            for idx, s in enumerate(starts):
                seg = waveform_16k[s : s + win]
                if chunk_active_ratio(seg, sr=sr) < 0.30:
                    continue
                seg_p = os.path.join(td, f"seg_{idx}.wav")
                sf.write(seg_p, seg, sr, subtype="PCM_16")
                seg_res = self.extract(seg_p)
                if seg_res["emb"] is not None:
                    sims.append(_cos_sim(seg_res["emb"], emb))

        if sims:
            out["emotion_consistency"] = round(float(np.mean(sims)), 4)
        else:
            out["emotion_consistency"] = 1.0
        return out
