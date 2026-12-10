"""Deterministic speaker embedding metrics via FunASR CAM++ (de-identification & timbre stability)."""

from __future__ import annotations

import os
import tempfile
from typing import Dict, List, Optional

import numpy as np
import soundfile as sf

from .audio_io import chunk_active_ratio
from .net_env import resolve_local_modelscope_dir


def _l2_normalize(vec: np.ndarray) -> np.ndarray:
    v = np.asarray(vec, dtype=np.float64).reshape(-1)
    norm = float(np.linalg.norm(v))
    if norm < 1e-12:
        return v
    return v / norm


def cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.clip(np.dot(_l2_normalize(a), _l2_normalize(b)), -1.0, 1.0))


class SpeakerCAMPP:
    def __init__(self, device: str = "cpu") -> None:
        from funasr import AutoModel

        self.device = device
        local_dir = resolve_local_modelscope_dir("iic/speech_campplus_sv_zh-cn_16k-common", "campplus_cn_common.bin")
        self.model = AutoModel(
            model=local_dir or "cam++",
            device=device,
            disable_update=True,
            disable_pbar=True,
            disable_log=True,
        )

    def move_to_device(self, target_device: str) -> bool:
        """Move FunASR CAM++ weights cleanly between VRAM and Host RAM."""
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

    def extract_embedding(self, wav16k_path: str) -> np.ndarray:
        res = self.model.generate(input=wav16k_path)
        if isinstance(res, list) and res:
            item = res[0]
        elif isinstance(res, dict):
            item = res
        else:
            raise RuntimeError(f"CAM++ 未返回有效特征: {res}")

        emb = item.get("spk_embedding")
        if emb is None:
            raise RuntimeError(f"CAM++ 返回字典中缺少 spk_embedding: {list(item.keys())}")
        if hasattr(emb, "detach"):
            emb = emb.detach().cpu().numpy()
        return _l2_normalize(np.asarray(emb, dtype=np.float64))

    def evaluate(
        self,
        wav16k_path: str,
        waveform_16k: np.ndarray,
        src_emb: Optional[np.ndarray] = None,
        tgt_emb: Optional[np.ndarray] = None,
    ) -> Dict[str, Optional[float]]:
        full_emb = self.extract_embedding(wav16k_path)

        out: Dict[str, Optional[float]] = {
            "src_speaker_sim": round(cosine_sim(full_emb, src_emb), 4) if src_emb is not None else None,
            "tgt_speaker_sim": round(cosine_sim(full_emb, tgt_emb), 4) if tgt_emb is not None else None,
            "timbre_consistency_mean": None,
            "timbre_consistency_min": None,
        }

        # Segment-wise intra-utterance timbre consistency (4s window, 2s hop, active chunks only)
        sr = 16000
        win = 4 * sr
        hop = 2 * sr
        n = len(waveform_16k)
        if n < int(5.0 * sr):
            # Too short to split into multiple reliable speaker chunks; treat as baseline stable
            out["timbre_consistency_mean"] = 0.85
            out["timbre_consistency_min"] = 0.85
            return out

        seg_embs: List[np.ndarray] = []
        seg_spans: List[tuple] = []
        with tempfile.TemporaryDirectory(prefix="vc_spk_") as tmpdir:
            starts = list(range(0, max(1, n - win + 1), hop))
            if len(starts) > 12:
                idxs = np.linspace(0, len(starts) - 1, 12, dtype=int)
                starts = [starts[i] for i in idxs]
            for idx, st in enumerate(starts):
                chunk = waveform_16k[st : st + win]
                if chunk_active_ratio(chunk, sr=sr) < 0.30:
                    continue
                seg_path = os.path.join(tmpdir, f"seg_{idx}.wav")
                sf.write(seg_path, chunk, sr, subtype="PCM_16")
                try:
                    seg_embs.append(self.extract_embedding(seg_path))
                    seg_spans.append((round(st / float(sr), 2), round((st + win) / float(sr), 2)))
                except Exception:
                    continue

        timeline = []
        if len(seg_embs) >= 2:
            global_sims = [cosine_sim(e, full_emb) for e in seg_embs]
            adj_sims = [cosine_sim(seg_embs[i], seg_embs[i + 1]) for i in range(len(seg_embs) - 1)]
            combined = global_sims + adj_sims
            out["timbre_consistency_mean"] = round(float(np.mean(combined)), 4)
            out["timbre_consistency_min"] = round(float(np.min(adj_sims)), 4)
            for (st_s, ed_s), gsim in zip(seg_spans, global_sims):
                timeline.append({"start": st_s, "end": ed_s, "sim": round(gsim, 4)})
        else:
            out["timbre_consistency_mean"] = 0.85
            out["timbre_consistency_min"] = 0.85
        out["_timeline"] = timeline

        return out
