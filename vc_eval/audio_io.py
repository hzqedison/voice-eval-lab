"""Deterministic audio loading (PyAV for compressed formats, soundfile for lossless) & DSP health checks."""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from math import gcd
from pathlib import Path
from typing import Tuple

import numpy as np
import soundfile as sf


LOSSLESS_EXTS = {".wav", ".flac", ".aiff", ".aif"}


@dataclass
class AudioData:
    path: str
    name: str
    waveform_16k: np.ndarray  # float32 mono [-1, 1] @ 16kHz
    waveform_orig: np.ndarray  # float32 mono [-1, 1] @ orig_sr
    orig_sr: int
    duration_sec: float
    wav16k_path: str  # canonical PCM16 16kHz wav for deterministic model I/O
    wav48k_path: str  # canonical PCM16 48kHz wav for NISQA


def _decode_with_pyav(path: str, target_sr: int | None = None) -> Tuple[np.ndarray, int]:
    """Full-fidelity deterministic decoding via FFmpeg (PyAV); avoids libsndfile VBR MP3 truncation."""
    import av

    container = av.open(path)
    stream = container.streams.audio[0]
    orig_sr = int(stream.rate)
    out_sr = int(target_sr or orig_sr)
    resampler = av.AudioResampler(format="flt", layout="mono", rate=out_sr)

    chunks = []
    for frame in container.decode(stream):
        for rf in resampler.resample(frame):
            chunks.append(rf.to_ndarray().reshape(-1))
    # Flush internal resampler buffer
    for rf in resampler.resample(None):
        chunks.append(rf.to_ndarray().reshape(-1))
    container.close()

    if not chunks:
        raise ValueError(f"无法从音频中解码有效帧: {path}")
    wav = np.concatenate(chunks).astype(np.float32)
    return np.clip(wav, -1.0, 1.0), orig_sr


def resample_deterministic(wav: np.ndarray, orig_sr: int, target_sr: int) -> np.ndarray:
    """Deterministic polyphase resampling via scipy."""
    if orig_sr == target_sr:
        return wav.astype(np.float32, copy=False)
    from scipy.signal import resample_poly

    g = gcd(orig_sr, target_sr)
    up = target_sr // g
    down = orig_sr // g
    out = resample_poly(wav.astype(np.float64), up, down).astype(np.float32)
    return np.clip(out, -1.0, 1.0)


def load_audio_multi(path: str) -> Tuple[np.ndarray, np.ndarray, np.ndarray, int]:
    """Return (orig_mono, wav_16k, wav_48k, orig_sr) deterministically without VBR MP3 truncation."""
    p = Path(path)
    if p.suffix.lower() in LOSSLESS_EXTS:
        try:
            data, sr = sf.read(str(p), dtype="float32", always_2d=True)
            orig = np.clip(data.mean(axis=1).astype(np.float32), -1.0, 1.0)
            orig_sr = int(sr)
            wav_16k = resample_deterministic(orig, orig_sr, 16000)
            wav_48k = resample_deterministic(orig, orig_sr, 48000)
            return orig, wav_16k, wav_48k, orig_sr
        except Exception:
            pass

    # For MP3/M4A/OGG/AAC/etc., always use PyAV (FFmpeg) so VBR frames are never truncated
    orig, orig_sr = _decode_with_pyav(str(p), target_sr=None)
    wav_16k = resample_deterministic(orig, orig_sr, 16000)
    wav_48k = resample_deterministic(orig, orig_sr, 48000)
    return orig, wav_16k, wav_48k, orig_sr


def prepare_audio(path: str, work_dir: str, alias: str | None = None) -> AudioData:
    """Load audio and write canonical 16kHz & 48kHz PCM16 wav files for deterministic inference."""
    p = Path(path).resolve()
    if not p.exists():
        raise FileNotFoundError(f"音频文件不存在: {p}")

    orig_wav, wav_16k, wav_48k, orig_sr = load_audio_multi(str(p))

    os.makedirs(work_dir, exist_ok=True)
    raw_stem = alias or p.stem
    safe_stem = re.sub(r'[\\/:*?"<>|\s]+', "_", raw_stem).strip("_")[:60] or "clip"
    h = hashlib.md5(str(p).encode("utf-8")).hexdigest()[:8]
    wav16k_path = os.path.join(work_dir, f"{safe_stem}_{h}_16k.wav")
    wav48k_path = os.path.join(work_dir, f"{safe_stem}_{h}_48k.wav")

    sf.write(wav16k_path, wav_16k, 16000, subtype="PCM_16")
    sf.write(wav48k_path, wav_48k, 48000, subtype="PCM_16")

    return AudioData(
        path=str(p),
        name=alias or p.name,
        waveform_16k=wav_16k,
        waveform_orig=orig_wav,
        orig_sr=orig_sr,
        duration_sec=round(len(wav_16k) / 16000.0, 2),
        wav16k_path=wav16k_path,
        wav48k_path=wav48k_path,
    )


def chunk_active_ratio(chunk: np.ndarray, sr: int = 16000, rms_thresh: float = 0.01) -> float:
    """Fraction of 25ms frames inside a waveform chunk with active speech energy (> -40 dBFS).

    Used by sliding-window neural quality/emotion/speaker engines so leading/trailing recording
    silence never creates fake low-MOS or broken-emotion penalties.
    """
    wav = np.asarray(chunk, dtype=np.float32).reshape(-1)
    frame_len = max(1, int(0.025 * sr))
    n_frames = len(wav) // frame_len
    if n_frames <= 0:
        return 1.0 if float(np.sqrt(np.mean(wav ** 2) + 1e-10)) >= rms_thresh else 0.0
    frames = wav[: n_frames * frame_len].reshape(n_frames, frame_len)
    f_rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-10)
    return float(np.mean(f_rms >= rms_thresh))


def compute_dsp_stats(audio: AudioData, edge_window_sec: float = 1.5) -> dict:
    """Compute 100% deterministic acoustic DSP diagnostics (loudness, clipping, head/tail noise)."""
    wav = audio.waveform_16k
    sr = 16000
    eps = 1e-10

    rms = float(np.sqrt(np.mean(wav ** 2) + eps))
    rms_db = float(round(20.0 * np.log10(rms + eps), 2))
    peak = float(np.max(np.abs(wav)) + eps)
    peak_db = float(round(20.0 * np.log10(peak + eps), 2))
    clip_ratio = float(round(float(np.mean(np.abs(wav) >= 0.995)) * 100.0, 4))

    # Frame energy (25ms frame, 10ms hop) for VAD ratio and noise floor estimation
    frame_len = int(0.025 * sr)
    hop = int(0.010 * sr)
    if len(wav) >= frame_len:
        n_frames = 1 + (len(wav) - frame_len) // hop
        idx = np.arange(frame_len)[None, :] + (np.arange(n_frames) * hop)[:, None]
        frames = wav[idx]
        frame_rms = np.sqrt(np.mean(frames ** 2, axis=1) + eps)
        frame_db = 20.0 * np.log10(frame_rms + eps)
    else:
        frame_rms = np.array([rms], dtype=np.float32)
        frame_db = np.array([rms_db], dtype=np.float32)

    noise_floor_db = float(round(float(np.percentile(frame_db, 10)), 2))
    speech_thresh_db = max(noise_floor_db + 12.0, -40.0)
    speech_mask = frame_db > speech_thresh_db
    speech_ratio = float(round(float(np.mean(speech_mask)) * 100.0, 1))
    if np.any(speech_mask):
        active_rms = float(np.sqrt(np.mean(frame_rms[speech_mask] ** 2) + eps))
        active_rms_db = float(round(20.0 * np.log10(active_rms + eps), 2))
    else:
        active_rms_db = rms_db

    head_noise_db = -90.0
    tail_noise_db = -90.0
    head_lead_sec = 0.0
    tail_trail_sec = 0.0

    # Contiguous speech runs >= 120ms (12 frames) so isolated clicks/taps stay outside active bounds
    runs = _find_speech_bounds(speech_mask, min_frames=12)
    if runs is not None:
        first_sp, last_sp = runs
        head_lead_sec = float(round(first_sp * 0.01, 2))
        tail_trail_sec = float(round((len(frame_db) - 1 - last_sp) * 0.01, 2))
        if first_sp > 8:
            head_noise_db = float(round(float(np.max(frame_db[: max(1, first_sp - 4)])), 2))
        if last_sp < len(frame_db) - 9:
            tail_noise_db = float(round(float(np.max(frame_db[last_sp + 5 :])), 2))

    edge_flags = []
    if head_lead_sec >= 0.25 and head_noise_db > -45.0:
        edge_flags.append(f"句首前 {head_lead_sec:.2f}s 存在底噪/唇齿杂音峰值 ({head_noise_db:.1f} dBFS)")
    if tail_trail_sec >= 0.20 and tail_noise_db > -45.0:
        edge_flags.append(f"句尾后 {tail_trail_sec:.2f}s 存在按键/环境杂音峰值 ({tail_noise_db:.1f} dBFS)")

    return {
        "orig_sr": int(audio.orig_sr),
        "duration_sec": float(audio.duration_sec),
        "rms_db": rms_db,
        "active_rms_db": active_rms_db,
        "peak_db": peak_db,
        "clip_pct": clip_ratio,
        "noise_floor_db": noise_floor_db,
        "speech_ratio_pct": speech_ratio,
        "head_lead_sec": head_lead_sec,
        "head_noise_peak_db": head_noise_db,
        "tail_trail_sec": tail_trail_sec,
        "tail_noise_peak_db": tail_noise_db,
        "edge_flags": edge_flags,
    }


def _find_speech_bounds(mask: np.ndarray, min_frames: int = 12) -> Tuple[int, int] | None:
    """Find first and last frame index of contiguous speech runs >= min_frames."""
    n = len(mask)
    first_valid = None
    last_valid = None
    i = 0
    while i < n:
        if mask[i]:
            j = i
            while j < n and mask[j]:
                j += 1
            if (j - i) >= min_frames:
                if first_valid is None:
                    first_valid = i
                last_valid = j - 1
            i = j
        else:
            i += 1
    if first_valid is None or last_valid is None:
        return None
    return first_valid, last_valid
