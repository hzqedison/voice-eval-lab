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


def _frame_periodicity_confidence(
    y: np.ndarray,
    f0: np.ndarray,
    sr: int,
    frame_len: int,
    hop: int,
) -> np.ndarray:
    """Fast deterministic frame-level normalized autocorrelation confidence at YIN lag `sr / f0`.

    Rejects impulsive mechanical keyboard clicks (S2) and broadband BGM/noise bleed (S6) that pass
    naive RMS thresholds but lack true glottal periodicity.
    """
    n_frames = len(f0)
    if n_frames == 0:
        return np.zeros(0, dtype=np.float64)

    # Pad centered to align with librosa.yin / librosa.feature.rms frame centers
    pad = frame_len // 2
    y_pad = np.pad(y.astype(np.float64), (pad, pad), mode="reflect")
    frames = librosa.util.frame(y_pad, frame_length=frame_len, hop_length=hop).T
    n_use = min(n_frames, frames.shape[0])
    conf = np.zeros(n_frames, dtype=np.float64)
    if n_use == 0:
        return conf

    f_sub = frames[:n_use]
    f_dc = f_sub - np.mean(f_sub, axis=1, keepdims=True)
    n_fft = 2048
    spec = np.fft.rfft(f_dc, n=n_fft, axis=1)
    acf = np.fft.irfft(spec * np.conj(spec), n=n_fft, axis=1)[:, : frame_len // 2]

    sq = f_dc ** 2
    csum = np.concatenate([np.zeros((n_use, 1), dtype=np.float64), np.cumsum(sq, axis=1)], axis=1)
    tot_e = csum[:, -1]

    max_lag = frame_len // 2 - 2
    for i in range(n_use):
        fi = float(f0[i])
        if fi <= 60.0 or fi >= 500.0 or tot_e[i] < 1e-10:
            continue
        tau = int(round(sr / fi))
        lo = max(16, tau - 2)
        hi = min(max_lag, tau + 2)
        if hi < lo:
            continue
        best_r = 0.0
        for t in range(lo, hi + 1):
            e1 = csum[i, frame_len - t]
            e2 = tot_e[i] - csum[i, t]
            den = float(np.sqrt(max(e1 * e2, 1e-18)))
            r = float(acf[i, t]) / den
            if r > best_r:
                best_r = r
        conf[i] = max(0.0, min(1.0, best_r))
    return conf


def _extract_prosody_features(wav_16k: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Extract noise-resilient frame-level (log_f0_norm, log_rms_norm) at 20ms hop (50 Hz)."""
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
    # Periodicity autocorrelation confidence + spectral flatness gate against S2 keyboard & S6 BGM bleed
    nacf = _frame_periodicity_confidence(y, f0, sr=sr, frame_len=frame_len, hop=hop)
    flat = librosa.feature.spectral_flatness(y=y, n_fft=frame_len, hop_length=hop)[0]
    m_len = min(len(rms), len(f0), len(nacf), len(flat))
    rms_m = rms[:m_len]
    f0_m = f0[:m_len]
    nacf_m = nacf[:m_len]
    flat_m = flat[:m_len]

    energy_ok = (rms_m > max(float(np.percentile(rms_m, 20)), 0.008)) & (f0_m > 65.0) & (f0_m < 480.0)
    voiced = energy_ok & (nacf_m >= 0.42) & (flat_m < 0.35)
    # Graceful fallback for heavily whispered clips so valid speech still yields a smooth contour
    if int(np.sum(voiced)) < 5:
        voiced = energy_ok & (nacf_m >= 0.28) & (flat_m < 0.45)

    log_f0 = np.zeros(m_len, dtype=np.float64)
    if int(np.sum(voiced)) >= 5:
        vf0 = np.log(f0_m[voiced])
        # Suppress isolated 1-frame transient spikes with deterministic 3-point median smoothing
        if len(vf0) >= 5:
            vf0_pad = np.pad(vf0, (1, 1), mode="edge")
            vf0 = np.median(np.vstack([vf0_pad[:-2], vf0_pad[1:-1], vf0_pad[2:]]), axis=0)
        mean_f0 = float(np.mean(vf0))
        std_f0 = float(np.std(vf0)) + 1e-6
        # Interpolate unvoiced gaps smoothly for DTW alignment, z-normalized so male/female shift cancels out
        idx_all = np.arange(m_len)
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
    vc_arr = np.asarray(vc_wav_16k, dtype=np.float32).reshape(-1)
    src_arr = np.asarray(src_wav_16k, dtype=np.float32).reshape(-1)
    if vc_arr.size < 160 or src_arr.size < 160:
        return {"prosody_f0_corr": 0.0, "prosody_energy_corr": 0.0}

    vc_f0, vc_en = _extract_prosody_features(vc_arr)
    src_f0, src_en = _extract_prosody_features(src_arr)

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
