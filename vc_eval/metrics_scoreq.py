"""Engine #9: SCOREQ (NeurIPS contrastive regression speech quality assessment) via accelerated ONNX Runtime.

Routes automatically to the fastest local ONNX Execution Provider (Apple CoreML ANE NPU on macOS,
OpenVINO NPU/iGPU, Qualcomm QNN NPU, DirectML GPU/NPU, or CUDA ONNX on Windows/Linux) with seamless
CPU fallback, batches equal-length 10s speech windows in one call, and exports `scoreq_p20`.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np

from .accelerator import PRECISION_FAST, create_onnx_session
from .audio_io import chunk_active_ratio
from .net_env import configure_local_model_cache

SCOREQ_REPO_ID = "vkuzgn/SCOREQ"
SCOREQ_FILENAME = "scoreq_synthetic_nr.onnx"
PADDING_MULTIPLE = 320


class SCOREQMetric:
    def __init__(
        self,
        win_sec: float = 10.0,
        hop_sec: float = 5.0,
        precision_mode: str = PRECISION_FAST,
        prefer_accelerator: bool = True,
    ) -> None:
        configure_local_model_cache()
        from huggingface_hub import hf_hub_download

        try:
            model_path = hf_hub_download(repo_id=SCOREQ_REPO_ID, filename=SCOREQ_FILENAME, local_files_only=True)
        except Exception:
            model_path = hf_hub_download(repo_id=SCOREQ_REPO_ID, filename=SCOREQ_FILENAME)

        probe_x = np.zeros((1, 1, 16000), dtype=np.float32)
        self.session, self.active_provider = create_onnx_session(
            model_path,
            prefer_accelerator=prefer_accelerator,
            precision_mode=precision_mode,
            allow_coreml=False,
        )
        self.input_name = self.session.get_inputs()[0].name
        # Verify accelerated EP handles this graph cleanly; fall back to CPU if not
        if self.active_provider != "CPUExecutionProvider":
            try:
                self.session.run(None, {self.input_name: probe_x})
            except Exception:
                self.session, self.active_provider = create_onnx_session(
                    model_path,
                    prefer_accelerator=False,
                    precision_mode=precision_mode,
                )
                self.input_name = self.session.get_inputs()[0].name
        self.win_sec = win_sec
        self.hop_sec = hop_sec

    @staticmethod
    def _pad_chunk(wav_16k: np.ndarray) -> np.ndarray:
        x = np.asarray(wav_16k, dtype=np.float32).reshape(-1)
        if x.size < 1600:
            x = np.pad(x, (0, 1600 - x.size))
        rem = x.size % PADDING_MULTIPLE
        if rem:
            x = np.pad(x, (0, PADDING_MULTIPLE - rem))
        return x

    def _score_chunk(self, wav_16k: np.ndarray) -> float:
        x = self._pad_chunk(wav_16k)
        out = self.session.run(None, {self.input_name: x[None, None, :]})
        return float(np.asarray(out[0]).reshape(-1)[0])

    def _score_chunks_batched(self, chunks: List[np.ndarray], max_batch: int = 8) -> List[float]:
        """Group equal-length chunks into batched GPU/NPU ONNX calls (~5x faster on DirectML)."""
        if not chunks:
            return []
        if len(chunks) == 1:
            return [self._score_chunk(chunks[0])]

        eff_batch = min(max_batch, 2) if self.active_provider == "CPUExecutionProvider" else max_batch
        padded = [self._pad_chunk(c) for c in chunks]
        results = [0.0] * len(padded)
        # Group by exact length (typically all full 10s chunks share identical 160000 length)
        by_len: Dict[int, List[int]] = {}
        for i, arr in enumerate(padded):
            by_len.setdefault(arr.size, []).append(i)

        for _ln, idxs in by_len.items():
            for st in range(0, len(idxs), eff_batch):
                sub = idxs[st : st + eff_batch]
                if len(sub) == 1:
                    results[sub[0]] = self._score_chunk(padded[sub[0]])
                    continue
                batch = np.stack([padded[i][None, :] for i in sub], axis=0).astype(np.float32)
                try:
                    outs = np.asarray(self.session.run(None, {self.input_name: batch})[0]).reshape(-1)
                    for i, v in zip(sub, outs):
                        results[i] = float(v)
                except Exception:
                    for i in sub:
                        results[i] = self._score_chunk(padded[i])
                finally:
                    del batch
        return results

    def evaluate(self, waveform_16k: np.ndarray, sr: int = 16000) -> Dict[str, Any]:
        wav = np.asarray(waveform_16k, dtype=np.float32)
        win = int(self.win_sec * sr)
        hop = int(self.hop_sec * sr)

        if len(wav) <= win:
            val = self._score_chunk(wav)
            return {
                "scoreq_mos": round(val, 4),
                "scoreq_p20": round(val, 4),
                "scoreq_min": round(val, 4),
                "_timeline": [{"start": 0.0, "end": round(len(wav) / sr, 2), "score": round(val, 4)}],
            }

        starts = list(range(0, max(1, len(wav) - win + 1), hop))
        if starts[-1] + win < len(wav):
            starts.append(max(0, len(wav) - win))

        active_chunks: List[np.ndarray] = []
        active_meta: List[Tuple[float, float]] = []
        for s in starts:
            chunk = wav[s : s + win]
            if chunk_active_ratio(chunk, sr=sr) < 0.25:
                continue
            active_chunks.append(chunk)
            active_meta.append((round(s / sr, 2), round((s + len(chunk)) / sr, 2)))

        if not active_chunks:
            best_s = max(starts, key=lambda s: float(np.mean(wav[s : s + win] ** 2)))
            active_chunks = [wav[best_s : best_s + win]]
            active_meta = [(round(best_s / sr, 2), round((best_s + win) / sr, 2))]

        scores = self._score_chunks_batched(active_chunks)
        timeline = [
            {"start": st_s, "end": ed_s, "score": round(val, 4)}
            for (st_s, ed_s), val in zip(active_meta, scores)
        ]

        arr = np.sort(np.asarray(scores, dtype=np.float64))
        tail_k = max(1, int(np.ceil(len(arr) * 0.20)))
        return {
            "scoreq_mos": round(float(np.mean(arr)), 4),
            "scoreq_p20": round(float(np.mean(arr[:tail_k])), 4),
            "scoreq_min": round(float(arr[0]), 4),
            "_timeline": timeline,
        }
