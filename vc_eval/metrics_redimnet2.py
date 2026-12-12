"""Engine #19: ReDimNet2-B6 Next-Gen Multilingual Speaker Verification via accelerated ONNX Runtime.

Uses the MIT-licensed ONNX export of PalabraAI/ReDimNet2 B6 (`soniqo/ReDimNet2-B6-ONNX-FP32`, 48.9 MB,
cosine 1.0000 parity with PyTorch `b6-vb2+vox2_v0-lm.pt`).
Routes automatically to the fastest local ONNX Execution Provider (DirectML GPU/NPU on Windows,
CoreML Apple Neural Engine on macOS, Intel OpenVINO NPU, Qualcomm QNN, or CPU) with zero extra pip deps.

Measures:
  - Channel/VoIP-robust intra-clip speaker consistency (`redimnet2_consistency_mean`, `redimnet2_consistency_min`)
  - Source speaker de-identification cosine similarity (`redimnet2_src_sim`) -> feeds `deid_gate`!
  - Optional Target Reference speaker cosine similarity (`redimnet2_tgt_sim`)
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np

from .accelerator import PRECISION_FAST, create_onnx_session
from .audio_io import select_active_window_starts
from .net_env import MODELS_CACHE_DIR, configure_local_model_cache

REDIMNET2_REPO_ID = "soniqo/ReDimNet2-B6-ONNX-FP32"
REDIMNET2_FILENAME = "ReDimNet2B6.onnx"
REDIMNET2_INPUT_SAMPLES = 96000  # Fixed 6.0s @ 16 kHz contract


def _l2_norm(vec: np.ndarray) -> Optional[np.ndarray]:
    arr = np.asarray(vec, dtype=np.float32).reshape(-1)
    n = float(np.linalg.norm(arr))
    if n <= 1e-12 or not np.isfinite(n):
        return None
    return (arr / n).astype(np.float32)


def _prepare_fixed_6s(seg: np.ndarray, target_len: int = REDIMNET2_INPUT_SAMPLES) -> np.ndarray:
    """Deterministically tile short segments or center-crop longer segments to exact 96,000 samples (6.0s @ 16kHz)."""
    x = np.asarray(seg, dtype=np.float32).reshape(-1)
    n = x.size
    if n == 0:
        return np.zeros(target_len, dtype=np.float32)
    if n == target_len:
        return np.ascontiguousarray(x, dtype=np.float32)
    if n > target_len:
        st = (n - target_len) // 2
        return np.ascontiguousarray(x[st : st + target_len], dtype=np.float32)
    reps = target_len // n + 1
    return np.ascontiguousarray(np.tile(x, reps)[:target_len], dtype=np.float32)


class ReDimNet2SpeakerMetric:
    """Next-gen channel/codec-robust speaker verification via ReDimNet2-B6 ONNX."""

    def __init__(
        self,
        repo_id: str = REDIMNET2_REPO_ID,
        filename: str = REDIMNET2_FILENAME,
        precision_mode: str = PRECISION_FAST,
        prefer_accelerator: bool = True,
    ) -> None:
        configure_local_model_cache()
        from huggingface_hub import hf_hub_download

        self.repo_id = repo_id
        self.filename = filename
        self.precision_mode = precision_mode
        hub_cache = str(MODELS_CACHE_DIR / "huggingface" / "hub")
        try:
            model_path = hf_hub_download(
                repo_id=repo_id,
                filename=filename,
                cache_dir=hub_cache,
                local_files_only=True,
            )
        except Exception:
            model_path = hf_hub_download(repo_id=repo_id, filename=filename, cache_dir=hub_cache)

        # DirectML's opset-18 graph-fusion passes corrupt ReDimNet2 embeddings; ORT_DISABLE_ALL
        # preserves exact cos_vs_cpu=1.0000 numerical parity while keeping ~2.5x DirectML speedup.
        probe_x = np.zeros((1, REDIMNET2_INPUT_SAMPLES), dtype=np.float32)
        self.session, self.active_provider = create_onnx_session(
            model_path,
            prefer_accelerator=prefer_accelerator,
            precision_mode=precision_mode,
            graph_opt="disable",
            allow_coreml=False,
        )
        self.input_name = self.session.get_inputs()[0].name
        self.output_name = self.session.get_outputs()[0].name

        if self.active_provider != "CPUExecutionProvider":
            try:
                self.session.run([self.output_name], {self.input_name: probe_x})
            except Exception:
                self.session, self.active_provider = create_onnx_session(
                    model_path,
                    prefer_accelerator=False,
                    precision_mode=precision_mode,
                )
                self.input_name = self.session.get_inputs()[0].name
                self.output_name = self.session.get_outputs()[0].name

    def _encode_segment(self, seg: np.ndarray, sr: int = 16000) -> Optional[np.ndarray]:
        arr = np.asarray(seg, dtype=np.float32).reshape(-1)
        if arr.size < int(0.3 * sr):
            return None
        x = _prepare_fixed_6s(arr, REDIMNET2_INPUT_SAMPLES)[None, :]
        out = self.session.run([self.output_name], {self.input_name: x})[0]
        return _l2_norm(out)

    def extract_embedding(self, waveform_16k: np.ndarray, sr: int = 16000) -> Optional[np.ndarray]:
        wav = np.asarray(waveform_16k, dtype=np.float32).reshape(-1)
        if wav.size < int(0.3 * sr):
            return None
        if wav.size <= int(8.0 * sr):
            return self._encode_segment(wav, sr=sr)

        # Filter all candidate 6s windows for active speech BEFORE subsampling to 4 evenly-spaced embeddings
        seg_len = REDIMNET2_INPUT_SAMPLES
        starts = select_active_window_starts(
            wav,
            sr=sr,
            win_samples=seg_len,
            hop_samples=seg_len // 2,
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

        # Sliding 3.0s active windows (hop 2.0s, max 10 windows) for intra-clip timbre stability
        win_samples = int(3.0 * sr)
        hop_samples = int(2.0 * sr)
        min_tail = int(1.0 * sr)
        sims: List[float] = []
        timeline: List[Dict[str, float]] = []
        if wav.size > int(4.5 * sr):
            all_starts = select_active_window_starts(
                wav,
                sr=sr,
                win_samples=win_samples,
                hop_samples=hop_samples,
                max_windows=10,
                active_thresh=0.25,
                fallback_loudest=False,
            )
            chunks: List[tuple] = []
            for s in all_starts:
                ed = min(wav.size, s + win_samples)
                chunk = wav[s:ed]
                if chunk.size < min_tail:
                    continue
                chunks.append((round(s / float(sr), 2), round(ed / float(sr), 2), chunk))
            for st_s, ed_s, ch in chunks:
                ce = self._encode_segment(ch, sr=sr)
                if ce is not None:
                    sim_v = float(np.clip(np.dot(ce, full_emb), -1.0, 1.0))
                    sims.append(sim_v)
                    timeline.append({"start": st_s, "end": ed_s, "sim": round(sim_v, 4)})

        if sims:
            cons_mean = float(np.mean(sims))
            cons_min = float(np.min(sims))
        else:
            # Conservative baseline matching CAM++ on clips <= 4.5s so short sentences aren't auto-maxed to 5.0
            cons_mean = 0.80
            cons_min = 0.80

        out: Dict[str, Any] = {
            "redimnet2_consistency_mean": round(cons_mean, 4),
            "redimnet2_consistency_min": round(cons_min, 4),
            "_timeline": timeline,
        }
        if src_emb is not None:
            out["redimnet2_src_sim"] = round(float(np.clip(np.dot(full_emb, src_emb), -1.0, 1.0)), 4)
        if tgt_emb is not None:
            out["redimnet2_tgt_sim"] = round(float(np.clip(np.dot(full_emb, tgt_emb), -1.0, 1.0)), 4)
        return out
