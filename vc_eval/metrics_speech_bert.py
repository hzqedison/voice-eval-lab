"""Engine #18: SpeechBERTScore (CMU VERSA / DiscreteSpeechMetrics SSL perceptual F1).

Reuses locally cached `microsoft/wavlm-base-plus-sv` hidden states (Layer 8 semantic/phonetic layer)
to measure reference-aware frame-level perceptual articulation similarity without needing text transcripts.
"""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np
import torch

from .net_env import configure_local_model_cache

SPEECH_BERT_REPO_ID = "microsoft/wavlm-base-plus-sv"


class SpeechBERTScoreMetric:
    """Computes WavLM layer-8 BERTScore (Precision, Recall, F1) between converted & source speech."""

    def __init__(self, device: str = "cpu", repo_id: str = SPEECH_BERT_REPO_ID, layer: int = 8) -> None:
        configure_local_model_cache()
        from transformers import AutoFeatureExtractor, AutoModelForAudioXVector

        self.device = device if (str(device).startswith("cuda") and torch.cuda.is_available()) else "cpu"
        self.layer = int(layer)
        try:
            self.extractor = AutoFeatureExtractor.from_pretrained(repo_id, local_files_only=True)
            full_model = AutoModelForAudioXVector.from_pretrained(repo_id, local_files_only=True)
        except Exception:
            self.extractor = AutoFeatureExtractor.from_pretrained(repo_id)
            full_model = AutoModelForAudioXVector.from_pretrained(repo_id)
        # Access underlying WavLM encoder backbone so zero extra weights are downloaded
        self.backbone = getattr(full_model, "wavlm", full_model).to(self.device).eval()

    def extract_frame_features(self, waveform_16k: np.ndarray, sr: int = 16000) -> Optional[np.ndarray]:
        wav = np.asarray(waveform_16k, dtype=np.float32).reshape(-1)
        if len(wav) < int(0.4 * sr):
            return None
        # Cap direct pass at 20s deterministic center/prefix slice to bound memory cleanly
        max_len = 20 * sr
        if len(wav) > max_len:
            wav = wav[:max_len]
        inputs = self.extractor(wav, sampling_rate=sr, return_tensors="pt")
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        with torch.no_grad():
            out = self.backbone(**inputs, output_hidden_states=True)
            hs = getattr(out, "hidden_states", None)
            if hs and 0 <= self.layer < len(hs):
                feats = hs[self.layer][0].detach().cpu().numpy()
            else:
                feats = out.last_hidden_state[0].detach().cpu().numpy()
        norms = np.linalg.norm(feats, axis=1, keepdims=True) + 1e-8
        return (feats / norms).astype(np.float32)

    def evaluate_pair(self, vc_feats: Optional[np.ndarray], src_feats: Optional[np.ndarray]) -> Dict[str, Optional[float]]:
        if vc_feats is None or src_feats is None or len(vc_feats) == 0 or len(src_feats) == 0:
            return {"speech_bert_f1": None, "speech_bert_precision": None, "speech_bert_recall": None}
        sim = vc_feats @ src_feats.T  # [T_vc, T_src]
        prec = float(np.mean(np.max(sim, axis=1)))
        rec = float(np.mean(np.max(sim, axis=0)))
        f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 1e-8 else 0.0
        return {
            "speech_bert_f1": round(float(np.clip(f1, 0.0, 1.0)), 4),
            "speech_bert_precision": round(float(np.clip(prec, 0.0, 1.0)), 4),
            "speech_bert_recall": round(float(np.clip(rec, 0.0, 1.0)), 4),
        }
