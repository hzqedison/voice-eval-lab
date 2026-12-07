"""Engine #9: SCOREQ (NeurIPS contrastive regression speech quality assessment) via local ONNX Runtime.

Zero extra pip dependencies: uses `huggingface_hub` to cache `scoreq_synthetic_nr.onnx` strictly
inside `<project_root>/models_cache/huggingface/hub/` and runs deterministically on ONNX Runtime
CPU (works identically on Windows and macOS Apple Silicon / Intel with 0.0000 cross-run drift).
"""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
import onnxruntime as ort

from .net_env import configure_local_model_cache

SCOREQ_REPO_ID = "vkuzgn/SCOREQ"
SCOREQ_FILENAME = "scoreq_synthetic_nr.onnx"
PADDING_MULTIPLE = 320


class SCOREQMetric:
    def __init__(self, win_sec: float = 10.0, hop_sec: float = 5.0) -> None:
        configure_local_model_cache()
        from huggingface_hub import hf_hub_download

        model_path = hf_hub_download(repo_id=SCOREQ_REPO_ID, filename=SCOREQ_FILENAME)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4
        opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            model_path,
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )
        self.input_name = self.session.get_inputs()[0].name
        self.win_sec = win_sec
        self.hop_sec = hop_sec

    def _score_chunk(self, wav_16k: np.ndarray) -> float:
        x = np.asarray(wav_16k, dtype=np.float32)
        if x.size < 1600:
            x = np.pad(x, (0, 1600 - x.size))
        rem = x.size % PADDING_MULTIPLE
        if rem:
            x = np.pad(x, (0, PADDING_MULTIPLE - rem))
        out = self.session.run(None, {self.input_name: x[None, None, :]})
        return float(np.asarray(out[0]).reshape(-1)[0])

    def evaluate(self, waveform_16k: np.ndarray, sr: int = 16000) -> Dict[str, Any]:
        wav = np.asarray(waveform_16k, dtype=np.float32)
        win = int(self.win_sec * sr)
        hop = int(self.hop_sec * sr)

        if len(wav) <= win:
            val = self._score_chunk(wav)
            return {
                "scoreq_mos": round(val, 4),
                "scoreq_min": round(val, 4),
                "_timeline": [{"start": 0.0, "end": round(len(wav) / sr, 2), "score": round(val, 4)}],
            }

        scores: List[float] = []
        timeline: List[Dict[str, float]] = []
        starts = list(range(0, max(1, len(wav) - win + 1), hop))
        if starts[-1] + win < len(wav):
            starts.append(max(0, len(wav) - win))

        for s in starts:
            chunk = wav[s : s + win]
            if float(np.sqrt(np.mean(chunk ** 2) + 1e-12)) < 0.003:
                continue
            val = self._score_chunk(chunk)
            scores.append(val)
            timeline.append({
                "start": round(s / sr, 2),
                "end": round((s + len(chunk)) / sr, 2),
                "score": round(val, 4),
            })

        if not scores:
            val = self._score_chunk(wav[:win])
            scores = [val]
            timeline = [{"start": 0.0, "end": round(min(len(wav), win) / sr, 2), "score": round(val, 4)}]

        return {
            "scoreq_mos": round(float(np.mean(scores)), 4),
            "scoreq_min": round(float(np.min(scores)), 4),
            "_timeline": timeline,
        }
