"""Deterministic prosody preservation (pitch contour F0 & energy correlation) inspired by Amphion.

Computes speaker/gender-invariant pitch contour similarity (z-normalized log-F0) and
energy envelope correlation between source audio and converted audio using DTW alignment.
"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

import librosa
import numpy as np


def _trim_active(wav: np.ndarray, top_db: float = 35.0) -> np.ndarray:
    trimmed, _ = librosa.effects.trim(wav.astype(np.float32), top_db=top_db)
    return trimmed if len(trimmed) >= 1600 else wav.astype(np.float32)


def _extract_prosody_features(wav_16k: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Extract frame-level (log_f0_norm, log_rms_norm) at 20ms hop (50 Hz)."""
    y = _trim_active(wav_16k)
    sr = 16000
    hop = 320  # 20ms
    frame_len = 1024

    rms = librosa.feature.rms(y=y, frame_length=frame_len, hop_length=hop)[0]
    log_rms = np.log(rms + 1e-6)
    rms_std = float(np.std(log_rms))
    log_rms_z = (log_rms - float(np.mean(log_rms))) / (rms_std + 1e-6)

    # Fast deterministic YIN pitch tracker (wide gender range 60Hz ~ 500Hz)
    f0 = librosa.yin(y, fmin=60.0, fmax=500.0, sr=sr, frame_length=frame_len, hop_length=hop)
    # Mask unvoiced / silent frames based on energy
    voiced = (rms > max(float(np.percentile(rms, 20)), 0.008)) & (f0 > 65.0) & (f0 < 480.0)
    log_f0 = np.zeros_like(f0, dtype=np.float64)
    if np.sum(voiced) >= 5:
        vf0 = np.log(f0[voiced])
        mean_f0 = float(np.mean(vf0))
        std_f0 = float(np.std(vf0)) + 1e-6
        # Interpolate unvoiced gaps smoothly for DTW alignment, z-normalized so male/female shift cancels out
        idx_all = np.arange(len(f0))
        idx_v = np.where(voiced)[0]
        interp_f0 = np.interp(idx_all, idx_v, vf0)
        log_f0 = (interp_f0 - mean_f0) / std_f0

    min_len = min(len(log_f0), len(log_rms_z))
    return log_f0[:min_len].astype(np.float64), log_rms_z[:min_len].astype(np.float64)


def _safe_pearson(a: np.ndarray, b: np.ndarray) -> float:
    if len(a) < 5 or np.std(a) < 1e-6 or np.std(b) < 1e-6:
        return 0.0
    c = float(np.corrcoef(a, b)[0, 1])
    return 0.0 if np.isnan(c) else float(np.clip(c, -1.0, 1.0))


def compute_prosody_preservation(
    vc_wav_16k: np.ndarray,
    src_wav_16k: Optional[np.ndarray],
) -> Dict[str, Optional[float]]:
    """Compare pitch contour & loudness dynamics between converted speech and source speech."""
    if src_wav_16k is None:
        return {"prosody_f0_corr": None, "prosody_energy_corr": None}

    vc_f0, vc_en = _extract_prosody_features(vc_wav_16k)
    src_f0, src_en = _extract_prosody_features(src_wav_16k)

    if len(vc_en) < 8 or len(src_en) < 8:
        return {"prosody_f0_corr": 0.0, "prosody_energy_corr": 0.0}

    # Sub-sequence DTW when VC is a prefix/clip of source (e.g. 25s clip vs 32s full source)
    ratio = len(vc_en) / float(len(src_en))
    subseq = ratio < 0.85 or ratio > 1.18

    # Align on combined normalized [energy, 0.5*f0] trajectory so timing offsets match accurately
    feat_vc = np.vstack([vc_en, 0.5 * vc_f0])
    feat_src = np.vstack([src_en, 0.5 * src_f0])

    if len(vc_en) <= len(src_en):
        _, wp = librosa.sequence.dtw(X=feat_vc, Y=feat_src, subseq=subseq)
        wp = wp[::-1]
        idx_vc, idx_src = wp[:, 0], wp[:, 1]
    else:
        _, wp = librosa.sequence.dtw(X=feat_src, Y=feat_vc, subseq=subseq)
        wp = wp[::-1]
        idx_src, idx_vc = wp[:, 0], wp[:, 1]

    f0_corr = _safe_pearson(vc_f0[idx_vc], src_f0[idx_src])
    en_corr = _safe_pearson(vc_en[idx_vc], src_en[idx_src])
    return {
        "prosody_f0_corr": round(f0_corr, 4),
        "prosody_energy_corr": round(en_corr, 4),
    }
