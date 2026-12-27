"""AI-readable structured debugging log generator & spectral/timeline anomaly analyzer.

Produces complete, deterministic diagnostic logs explicitly formatted so developers can
paste them into AI coding assistants (Cursor / Claude / Antigravity) to diagnose vocoder,
VAD, denoiser, pitch, and timbre-stability bugs immediately.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Optional

import librosa
import numpy as np
from scipy import signal as sps

from .i18n import resolve_speech_language
from .scoring import (
    GROUP_META,
    SampleEvalResult,
    are_results_comparable,
    compare_pair,
    display_grade,
    display_total_score,
    generate_plain_summary,
    get_result_content_type,
    get_result_eval_coverage,
    is_result_rank_eligible,
    sort_results_for_display,
)


def _fmt_sec(sec: float) -> str:
    s = max(0.0, float(sec))
    return f"{int(s // 60):02d}:{s % 60:04.1f}"


def compute_spectral_profile(
    wav_16k: np.ndarray,
    wav_orig: Optional[np.ndarray] = None,
    orig_sr: int = 16000,
) -> Dict[str, float]:
    """Extract deterministic frequency-band energy, full-band effective bandwidth, and pitch vitality."""
    y = np.asarray(wav_16k, dtype=np.float32).reshape(-1)
    sr = 16000
    if len(y) < 512:
        return {}
    # Trim leading/trailing silence so spectral balance reflects active voice only
    y_trim, _ = librosa.effects.trim(y, top_db=35.0)
    y_active = y_trim if len(y_trim) >= 512 else y

    S = np.abs(librosa.stft(y_active, n_fft=1024, hop_length=256)) ** 2
    freqs = librosa.fft_frequencies(sr=sr, n_fft=1024)
    total = float(np.sum(S) + 1e-12)

    low_r = float(np.sum(S[(freqs >= 60) & (freqs < 300), :]) / total)       # Chest/boom/muffle band
    mid_r = float(np.sum(S[(freqs >= 300) & (freqs < 3000), :]) / total)     # Core intelligibility formants
    high_r = float(np.sum(S[(freqs >= 3000) & (freqs < 7500), :]) / total)   # Air/sibilance/brightness
    centroid = float(np.mean(librosa.feature.spectral_centroid(S=np.sqrt(S), sr=sr)))
    flatness = float(np.mean(librosa.feature.spectral_flatness(S=np.sqrt(S))))
    rolloff85 = float(np.mean(librosa.feature.spectral_rolloff(S=np.sqrt(S), sr=sr, roll_percent=0.85)))

    # Full-band effective bandwidth (exposes upsampled muffled narrowband audio inside 48kHz files)
    bw98_hz = 0.0
    air_pct = 0.0
    if wav_orig is not None and orig_sr >= 16000 and len(wav_orig) >= 2048:
        yo = np.asarray(wav_orig, dtype=np.float32).reshape(-1)
        yo_trim, _ = librosa.effects.trim(yo, top_db=35.0)
        yo_act = yo_trim if len(yo_trim) >= 2048 else yo
        n_fft_fb = 2048 if orig_sr >= 24000 else 1024
        S_fb = np.abs(librosa.stft(yo_act, n_fft=n_fft_fb, hop_length=n_fft_fb // 4)) ** 2
        f_fb = librosa.fft_frequencies(sr=orig_sr, n_fft=n_fft_fb)
        pf = np.mean(S_fb, axis=1)
        cum = np.cumsum(pf) / (float(np.sum(pf)) + 1e-12)
        idx98 = int(min(len(f_fb) - 1, np.searchsorted(cum, 0.98)))
        bw98_hz = float(f_fb[idx98])
        if orig_sr >= 24000:
            air_pct = float(np.sum(pf[(f_fb >= 7500) & (f_fb <= 16000)]) / (float(np.sum(pf)) + 1e-12) * 100.0)
    else:
        pf = np.mean(S, axis=1)
        cum = np.cumsum(pf) / (float(np.sum(pf)) + 1e-12)
        bw98_hz = float(freqs[int(min(len(freqs) - 1, np.searchsorted(cum, 0.98)))])

    # Pitch expressiveness vitality (robust std in semitones rejecting single-frame YIN octave jump outliers)
    f0_std_st = 0.0
    if len(y_active) >= 2048:
        f0 = librosa.yin(y_active, fmin=60.0, fmax=500.0, sr=sr, frame_length=1024, hop_length=320)
        rms = librosa.feature.rms(y=y_active, frame_length=1024, hop_length=320)[0]
        n = min(len(f0), len(rms))
        act_p75 = float(np.percentile(rms[:n], 75)) if n else 0.02
        thr_rms = max(float(np.percentile(rms[:n], 25)), act_p75 * 0.10, 0.002)
        voiced = (rms[:n] > thr_rms) & (f0[:n] > 65.0) & (f0[:n] < 480.0)
        v_idx = np.flatnonzero(voiced)
        if len(v_idx) >= 8:
            st_vals = 12.0 * np.log2(f0[v_idx] / 100.0)
            # Filter isolated octave-jump glitch frames relative to local median
            med_st = float(np.median(st_vals))
            clean_st = st_vals[np.abs(st_vals - med_st) <= 9.0]
            if len(clean_st) >= 6:
                p5, p95 = float(np.percentile(clean_st, 5)), float(np.percentile(clean_st, 95))
                trimmed = clean_st[(clean_st >= p5) & (clean_st <= p95)]
                f0_std_st = float(np.std(trimmed if len(trimmed) >= 4 else clean_st))

    return {
        "band_low_60_300_pct": round(low_r * 100.0, 2),
        "band_mid_300_3k_pct": round(mid_r * 100.0, 2),
        "band_high_3k_7k5_pct": round(high_r * 100.0, 2),
        "band_air_7k5_16k_pct": round(air_pct, 2),
        "effective_bw98_hz": round(bw98_hz, 0),
        "spectral_centroid_hz": round(centroid, 1),
        "spectral_rolloff85_hz": round(rolloff85, 1),
        "spectral_flatness": round(flatness, 5),
        "f0_dynamic_std_st": round(f0_std_st, 2),
    }


def _cpps_from_ceps_pow(ceps_pow: np.ndarray, sr: int) -> np.ndarray:
    """Compute per-frame CPPS (dB) from precomputed linear cepstral power `(n_frames, win // 2)`."""
    from scipy.ndimage import uniform_filter1d

    if ceps_pow.shape[0] == 0:
        return np.empty(0)
    smoothed = ceps_pow
    if smoothed.shape[0] >= 5:
        smoothed = uniform_filter1d(smoothed, size=5, axis=0, mode="nearest")
    smoothed = uniform_filter1d(smoothed, size=5, axis=1, mode="nearest")
    ceps = 10.0 * np.log10(np.maximum(smoothed, 1e-12))
    q_lo, q_hi = max(4, int(0.002 * sr)), min(ceps.shape[1] - 1, int(0.016 * sr))
    if q_hi > q_lo + 4:
        # Normalize per frame against linear regression baseline across quefrencies
        qs = np.arange(q_lo, q_hi, dtype=np.float64)
        q_mean = float(np.mean(qs))
        q_var = float(np.sum((qs - q_mean) ** 2)) + 1e-12
        sub_c = ceps[:, q_lo:q_hi]
        c_mean = np.mean(sub_c, axis=1, keepdims=True)
        slopes = np.sum((qs[None, :] - q_mean) * (sub_c - c_mean), axis=1, keepdims=True) / q_var
        baseline = c_mean + slopes * (qs[None, :] - q_mean)
        cpps_vals = np.max(sub_c - baseline, axis=1)
        return cpps_vals
    return np.empty(0)


def _cpps_frames(pow_spec: np.ndarray, voiced: np.ndarray, sr: int, win: int) -> np.ndarray:
    """Core cepstral peak evidence, in dB, for the caller-selected voiced frames."""
    v_spec = pow_spec[voiced, :]
    n_v = v_spec.shape[0]
    if n_v == 0:
        return np.empty(0)
    half = win // 2
    ceps_pow = np.empty((n_v, half), dtype=np.float64)
    for c0 in range(0, n_v, 1024):
        c1 = min(n_v, c0 + 1024)
        log_pow = 10.0 * np.log10(np.maximum(v_spec[c0:c1], 1e-12))
        ceps_raw = np.fft.irfft(log_pow, n=2048, axis=1)[:, :half]
        ceps_pow[c0:c1] = ceps_raw ** 2
    return _cpps_from_ceps_pow(ceps_pow, sr)


def compute_vocal_clarity_profile(
    wav_16k: np.ndarray,
    bucket_sec: float = 0.5,
    *, frame_evidence: Optional[Dict[str, np.ndarray]] = None,
) -> tuple[Dict[str, float], List[Dict[str, Any]]]:
    """Boersma (1993) Praat HNR, mid-band (0.7-3.5kHz) harmonic clarity, and wet-breath/phlegm smear."""
    y = np.asarray(wav_16k, dtype=np.float32).reshape(-1)
    sr = 16000
    win = int(0.045 * sr)  # 720 samples (45 ms >= 3 periods @ 70 Hz)
    hop = 160              # 10 ms hop
    if len(y) < win + hop:
        return {}, []

    # Bandpass 700-3500 Hz where phlegmy/muddy vocoder smear destroys formants while low F0 looks clean
    sos_mid = sps.butter(4, [700, 3500], btype="bandpass", fs=sr, output="sos")
    y_mid = sps.sosfiltfilt(sos_mid, y.astype(np.float64)).astype(np.float32)

    w = np.hanning(win).astype(np.float64)
    ac_w_raw = np.correlate(w, w, mode="full")[win - 1 :]
    ac_w = np.maximum(ac_w_raw / max(float(ac_w_raw[0]), 1e-12), 1e-6)

    n_f = 1 + (len(y) - win) // hop
    frames_view = np.lib.stride_tricks.sliding_window_view(y, win)[::hop]
    frames_mid_view = np.lib.stride_tricks.sliding_window_view(y_mid, win)[::hop]

    min_lag = int(sr / 420)  # 38
    max_lag = int(sr / 60)   # 266
    ac_w_slice = ac_w[None, : max_lag + 1]

    freqs = np.fft.rfftfreq(2048, 1.0 / sr)
    mid_band_mask = (freqs >= 400.0) & (freqs <= 3200.0)
    sibilant_mask = (freqs >= 3200.0) & (freqs <= 7800.0)

    rms_vals = np.empty(n_f, dtype=np.float64)
    pk_lag = np.empty(n_f, dtype=np.int64)
    r_full = np.empty(n_f, dtype=np.float64)
    e_tot = np.empty(n_f, dtype=np.float64)
    e_mid = np.empty(n_f, dtype=np.float64)
    e_sib = np.empty(n_f, dtype=np.float64)

    # Chunked Pass 1: zero-copy frames -> bounded ~30MB peak RAM even for 30-min+ recordings
    chunk_sz = 2048
    for c0 in range(0, n_f, chunk_sz):
        c1 = min(n_f, c0 + chunk_sz)
        f_blk = frames_view[c0:c1].astype(np.float64)
        rms_vals[c0:c1] = np.sqrt(np.mean(f_blk ** 2, axis=1) + 1e-12)
        fw_blk = (f_blk - np.mean(f_blk, axis=1, keepdims=True)) * w[None, :]
        spec_blk = np.fft.rfft(fw_blk, n=2048, axis=1)
        pow_blk = np.abs(spec_blk) ** 2
        e_tot[c0:c1] = np.sum(pow_blk, axis=1) + 1e-12
        e_mid[c0:c1] = np.sum(pow_blk[:, mid_band_mask], axis=1)
        e_sib[c0:c1] = np.sum(pow_blk[:, sibilant_mask], axis=1)
        ac_blk = np.fft.irfft(pow_blk, n=2048, axis=1)[:, : max_lag + 1]
        ac_norm = (ac_blk / np.maximum(ac_blk[:, 0:1], 1e-12)) / ac_w_slice
        sub_blk = ac_norm[:, min_lag : max_lag + 1]
        pk_rel = np.argmax(sub_blk, axis=1)
        pk_lag[c0:c1] = min_lag + pk_rel
        r_full[c0:c1] = np.clip(sub_blk[np.arange(c1 - c0), pk_rel], 1e-5, 0.9995)

    rms_db = 20.0 * np.log10(rms_vals + 1e-12)
    hnr_full = 10.0 * np.log10(r_full / (1.0 - r_full))

    # Dynamic relative threshold captures S5 whispers/low-gain clips without missing syllables
    act_p75_db = float(np.percentile(rms_db, 75)) if len(rms_db) else -40.0
    voiced_thr_db = max(-56.0, min(-26.0, act_p75_db - 22.0))
    voiced = (rms_db > voiced_thr_db) & (r_full >= 0.45)
    voiced_idxs = np.flatnonzero(voiced)
    n_voiced = int(len(voiced_idxs))

    # Chunked Pass 2: compute mid-band autocorrelation & compact CPPS cepstral power on voiced frames only
    hnr_mid = np.full(n_f, np.nan, dtype=np.float64)
    half_win = win // 2
    ceps_pow_voiced = np.empty((n_voiced, half_win), dtype=np.float64) if n_voiced >= 3 else None
    if n_voiced > 0:
        v_chunk = 1024
        for vc0 in range(0, n_voiced, v_chunk):
            vc1 = min(n_voiced, vc0 + v_chunk)
            v_slice = voiced_idxs[vc0:vc1]
            if ceps_pow_voiced is not None:
                vf_blk = frames_view[v_slice].astype(np.float64)
                vfw_blk = (vf_blk - np.mean(vf_blk, axis=1, keepdims=True)) * w[None, :]
                vpow_blk = np.abs(np.fft.rfft(vfw_blk, n=2048, axis=1)) ** 2
                vlog_blk = 10.0 * np.log10(np.maximum(vpow_blk, 1e-12))
                vceps_raw = np.fft.irfft(vlog_blk, n=2048, axis=1)[:, :half_win]
                ceps_pow_voiced[vc0:vc1] = vceps_raw ** 2
            vm_blk = frames_mid_view[v_slice].astype(np.float64)
            vmw_blk = (vm_blk - np.mean(vm_blk, axis=1, keepdims=True)) * w[None, :]
            spec_m = np.fft.rfft(vmw_blk, n=2048, axis=1)
            ac_m = np.fft.irfft(np.abs(spec_m) ** 2, n=2048, axis=1)[:, : max_lag + 1]
            ac_m_norm = (ac_m / np.maximum(ac_m[:, 0:1], 1e-12)) / ac_w_slice
            for local_j, i in enumerate(v_slice):
                lo = max(min_lag, int(pk_lag[i]) - 3)
                hi = min(max_lag + 1, int(pk_lag[i]) + 4)
                seg_m = ac_m_norm[local_j, lo:hi]
                idx_rel = int(np.argmax(seg_m))
                rm = float(seg_m[idx_rel])
                # Boersma 3-point parabolic sub-sample interpolation prevents 3-5dB drop at high F0
                if 0 < idx_rel < len(seg_m) - 1:
                    y0, y1, y2 = float(seg_m[idx_rel - 1]), rm, float(seg_m[idx_rel + 1])
                    den = 2.0 * (y0 - 2.0 * y1 + y2)
                    if abs(den) > 1e-12:
                        delta = float(np.clip((y0 - y2) / den, -0.5, 0.5))
                        rm_interp = y1 - 0.25 * (y0 - y2) * delta
                        if rm_interp > rm:
                            rm = rm_interp
                rm_c = float(np.clip(rm, 1e-5, 0.9995))
                hnr_mid[i] = 10.0 * np.log10(rm_c / (1.0 - rm_c))

    # Wet-breath / phlegm-smear detector: unvoiced mud in 400-3200 Hz while guarding clean high-freq sibilants (>3.2kHz)
    wet_lo_db = max(-56.0, voiced_thr_db - 10.0)
    wet_smear = (~voiced) & (rms_db >= wet_lo_db) & (rms_db <= -24.0) & ((e_mid / e_tot) > 0.55) & ((e_sib / e_tot) < 0.40)

    # Keep the original whole-clip CPPS aggregation for existing scores.
    cpps_db = 0.0
    if n_voiced >= 3 and ceps_pow_voiced is not None:
        values = _cpps_from_ceps_pow(ceps_pow_voiced, sr)
        if len(values):
            cpps_db = round(float(max(0.0, np.median(values))), 2)

    if frame_evidence is not None:
        # Local evidence uses contiguous runs only. Never smooth across unvoiced gaps.
        local = np.full(n_f, np.nan)
        if n_voiced >= 3 and ceps_pow_voiced is not None:
            edges = np.flatnonzero(np.diff(np.r_[False, voiced, False].astype(int)))
            pos = 0
            for a, b in edges.reshape(-1, 2):
                run_len = int(b - a)
                if run_len >= 3:
                    local[a:b] = _cpps_from_ceps_pow(ceps_pow_voiced[pos : pos + run_len], sr)
                pos += run_len
        frame_evidence.update(voiced=voiced, cpps_db=local, hnr_db=hnr_full, wet_smear=wet_smear)
    vf_full = hnr_full[voiced]
    vf_mid = hnr_mid[voiced & np.isfinite(hnr_mid)]
    if n_voiced == 0 or len(vf_mid) == 0:
        return {}, []

    full_med = float(np.median(vf_full))
    full_p20 = float(np.percentile(vf_full, 20))
    mid_med = float(np.median(vf_mid))
    mid_p20 = float(np.percentile(vf_mid, 20))
    muddy_pct = float(np.mean(vf_mid < -2.0) * 100.0)
    smear_frames = int(np.sum(wet_smear))
    smear_sec = round(smear_frames * (hop / float(sr)), 2)
    smear_pct = round(smear_frames / max(1, n_voiced) * 100.0, 1)

    clarity_score = float(np.clip(1.0 + 4.0 * np.clip((mid_med + 7.0) / 11.0, 0.0, 1.0) - min(0.8, smear_pct / 50.0), 1.0, 5.0))

    # Build 0.5s clarity timeline for red-cross click-to-audition
    t_frames = np.arange(n_f) * (hop / float(sr))
    dur_sec = float(len(y) / float(sr))
    clarity_tl: List[Dict[str, Any]] = []
    b_start = 0.0
    while b_start < dur_sec - 0.15:
        b_end = min(dur_sec, b_start + bucket_sec)
        in_b = (t_frames >= b_start) & (t_frames < b_end)
        if np.any(in_b):
            v_b = in_b & voiced & np.isfinite(hnr_mid)
            sm_b_pct = float(np.mean(wet_smear[in_b]) * 100.0)
            if np.any(v_b):
                mid_b = float(np.median(hnr_mid[v_b]))
                full_b = float(np.median(hnr_full[v_b]))
                base_s = 1.0 + 4.0 * float(np.clip((mid_b + 7.0) / 11.0, 0.0, 1.0))
                pen = min(1.2, sm_b_pct / 45.0)
                sc_b = float(np.clip(base_s - pen, 1.0, 5.0))
                clarity_tl.append({
                    "start": round(b_start, 2),
                    "end": round(b_end, 2),
                    "score": round(sc_b, 3),
                    "mid_hnr": round(mid_b, 2),
                    "full_hnr": round(full_b, 2),
                    "smear_pct": round(sm_b_pct, 1),
                })
            elif sm_b_pct >= 25.0:
                sc_b = float(np.clip(2.2 - sm_b_pct / 60.0, 1.0, 5.0))
                clarity_tl.append({
                    "start": round(b_start, 2),
                    "end": round(b_end, 2),
                    "score": round(sc_b, 3),
                    "mid_hnr": None,
                    "full_hnr": None,
                    "smear_pct": round(sm_b_pct, 1),
                })
        b_start += bucket_sec

    dsp_out = {
        "full_hnr_db": round(full_med, 2),
        "full_hnr_p20_db": round(full_p20, 2),
        "mid_hnr_db": round(mid_med, 2),
        "mid_hnr_p20_db": round(mid_p20, 2),
        "cpps_db": float(cpps_db),
        "muddy_voiced_pct": round(muddy_pct, 1),
        "wet_smear_sec": smear_sec,
        "wet_smear_pct": smear_pct,
        "vocal_clarity_score": round(clarity_score, 3),
    }
    return dsp_out, clarity_tl


def detect_timeline_anomalies(
    result: SampleEvalResult,
    content_type: str = "speech",
    source_ref: Optional[SampleEvalResult] = None,
) -> List[Dict[str, Any]]:
    """Extract exact timestamped dips from sliding-window UTMOSv2, SCOREQ, SingMOS, SingPitch, AASIST3 & speaker timelines."""
    from .i18n import get_ui_language

    is_zh = get_ui_language() == "zh"
    is_singing = str(content_type or "speech").strip().lower() == "singing"
    anomalies: List[Dict[str, Any]] = []
    ut_tl = result.timelines.get("utmos") or []
    if len(ut_tl) >= 2:
        mean_ut = float(np.mean([p["score"] for p in ut_tl]))
        for pt in ut_tl:
            drop = pt["score"] - mean_ut
            if pt["score"] < 2.2 or drop <= -0.45:
                anomalies.append({
                    "time_range": f"{_fmt_sec(pt['start'])}-{_fmt_sec(pt['end'])}",
                    "start_sec": pt["start"],
                    "end_sec": pt["end"],
                    "kind": "utmos",
                    "type": "自然度骤降 (UTMOSv2)" if is_zh else "Naturalness Dip (UTMOSv2)",
                    "value": round(pt["score"], 3),
                    "delta_vs_mean": round(drop, 3),
                    "hint": "该时间段可能存在电音、咬字失真、抽气杂音或声码器伪影" if is_zh else "Possible metallic vocoder artifacts, slurred pronunciation, or breath glitches",
                })

    sq_tl = result.timelines.get("scoreq") or []
    if len(sq_tl) >= 2:
        mean_sq = float(np.mean([p["score"] for p in sq_tl]))
        for pt in sq_tl:
            drop = pt["score"] - mean_sq
            if pt["score"] < 2.4 or drop <= -0.45:
                anomalies.append({
                    "time_range": f"{_fmt_sec(pt['start'])}-{_fmt_sec(pt['end'])}",
                    "start_sec": pt["start"],
                    "end_sec": pt["end"],
                    "kind": "scoreq",
                    "type": "泛化音质低谷 (SCOREQ)" if is_zh else "Perceptual Quality Dip (SCOREQ)",
                    "value": round(pt["score"], 3),
                    "delta_vs_mean": round(drop, 3),
                    "hint": "对比学习音质模型检出显著失真段落，建议跳秒复听核查声码器/伪影" if is_zh else "Contrastive quality model flagged notable distortion; audition this slice for vocoder artifacts",
                })

    spk_tl = result.timelines.get("timbre") or []
    if spk_tl:
        for pt in spk_tl:
            if pt["sim"] < 0.72:
                anomalies.append({
                    "time_range": f"{_fmt_sec(pt['start'])}-{_fmt_sec(pt['end'])}",
                    "start_sec": pt["start"],
                    "end_sec": pt["end"],
                    "kind": "timbre",
                    "type": "音色波动/漂移 (CAM++)" if is_zh else "Timbre Drift (CAM++)",
                    "value": round(pt["sim"], 3),
                    "delta_vs_mean": round(pt["sim"] - float(result.raw_metrics.get("timbre_consistency_mean") or pt["sim"]), 3),
                    "hint": "该时间段音色偏离全局均值或与前段突变，检查变调/串音/断层" if is_zh else "Timbre drifted from utterance centroid; inspect pitch jump, speaker bleed, or discontinuity",
                })

    # Add edge noise anomalies from DSP check
    dsp = result.dsp or {}
    if dsp.get("head_lead_sec", 0.0) >= 0.25 and dsp.get("head_noise_peak_db", -90.0) > -45.0:
        anomalies.append({
            "time_range": f"00:00.0-{_fmt_sec(dsp['head_lead_sec'])}",
            "start_sec": 0.0,
            "end_sec": float(dsp["head_lead_sec"]),
            "kind": "head_noise",
            "type": "句首非语音杂音泄漏 (DSP)" if is_zh else "Leading Non-Speech Noise Leak (DSP)",
            "value": dsp["head_noise_peak_db"],
            "delta_vs_mean": None,
            "hint": "起音前 VAD/门限未拦住环境噪、唇齿音或误转杂字" if is_zh else "Pre-onset VAD gate leaked ambient noise, lip clicks, or spurious phonemes",
        })
    if dsp.get("tail_trail_sec", 0.0) >= 0.20 and dsp.get("tail_noise_peak_db", -90.0) > -45.0:
        dur = float(dsp.get("duration_sec") or 0.0)
        st = max(0.0, dur - float(dsp["tail_trail_sec"]))
        anomalies.append({
            "time_range": f"{_fmt_sec(st)}-{_fmt_sec(dur)}",
            "start_sec": round(st, 2),
            "end_sec": round(dur, 2),
            "kind": "tail_noise",
            "type": "句尾按键/底噪泄漏 (DSP)" if is_zh else "Trailing Keyclick / Noise Leak (DSP)",
            "value": dsp["tail_noise_peak_db"],
            "delta_vs_mean": None,
            "hint": "尾音结束后门限关闭偏慢，漏出键盘/鼠标敲击或底噪" if is_zh else "Slow post-speech gate release leaked keyboard/mouse clicks or background floor",
        })

    # Merge contiguous 0.5s vocal clarity dips (wet-breath smear or mid-band harmonic muddiness)
    cl_tl = result.timelines.get("clarity") or []
    smear_spans: List[Dict[str, Any]] = []
    mud_spans: List[Dict[str, Any]] = []
    for pt in cl_tl:
        if pt.get("start") is None or pt.get("end") is None:
            continue
        sm_p = float(pt.get("smear_pct") or 0.0)
        mh = pt.get("mid_hnr")
        if sm_p >= 25.0:
            if smear_spans and abs(float(pt["start"]) - smear_spans[-1]["end_sec"]) <= 0.05:
                smear_spans[-1]["end_sec"] = float(pt["end"])
                smear_spans[-1]["value"] = round(max(smear_spans[-1]["value"], sm_p), 1)
            else:
                smear_spans.append({"start_sec": float(pt["start"]), "end_sec": float(pt["end"]), "value": round(sm_p, 1)})
        if mh is not None and float(mh) < -3.0:
            mh_v = float(mh)
            if mud_spans and abs(float(pt["start"]) - mud_spans[-1]["end_sec"]) <= 0.05:
                mud_spans[-1]["end_sec"] = float(pt["end"])
                mud_spans[-1]["value"] = round(min(mud_spans[-1]["value"], mh_v), 2)
            else:
                mud_spans.append({"start_sec": float(pt["start"]), "end_sec": float(pt["end"]), "value": round(mh_v, 2)})

    for sp in smear_spans:
        anomalies.append({
            "time_range": f"{_fmt_sec(sp['start_sec'])}-{_fmt_sec(sp['end_sec'])}",
            "start_sec": sp["start_sec"],
            "end_sec": sp["end_sec"],
            "kind": "wet_smear",
            "type": "湿糊气声/痰音涂抹 (0.5s 声学)" if is_zh else "Wet-Breath / Phlegm Smear (0.5s DSP)",
            "value": f"{sp['value']:.0f}%",
            "delta_vs_mean": None,
            "hint": "非浊音吸气/起音段在 400-3200Hz 出现宽带湿糊噪团，听感偏卡痰含糊" if is_zh else "Unvoiced breath/onset shows 400-3200Hz broadband smear typical of phlegmy vocoder artifacts",
        })
    for mp in mud_spans:
        anomalies.append({
            "time_range": f"{_fmt_sec(mp['start_sec'])}-{_fmt_sec(mp['end_sec'])}",
            "start_sec": mp["start_sec"],
            "end_sec": mp["end_sec"],
            "kind": "mid_hnr",
            "type": "中高频谐波糊/含糊感 (MidHNR)" if is_zh else "Mid-Band Harmonic Muddiness (MidHNR)",
            "value": f"{mp['value']:+.1f} dB",
            "delta_vs_mean": None,
            "hint": "0.7-3.5kHz 人声谐波散乱、咬字清脆度不足，可点曲线红叉直接复听" if is_zh else "0.7-3.5kHz harmonics are smeared/noisy causing muffled or phlegmy articulation",
        })

    # Metallic harshness / ringing comb artifacts
    for me in (result.timelines.get("metallic") or []):
        anomalies.append({
            "time_range": f"{_fmt_sec(me['start'])}-{_fmt_sec(me['end'])}",
            "start_sec": float(me["start"]),
            "end_sec": float(me["end"]),
            "kind": "metallic",
            "type": "金属电音/声码器刺耳伪影 (DSP)" if is_zh else "Metallic / Robotic Ringing (DSP)",
            "value": round(float(me.get("harshness", 0.0)), 1),
            "delta_vs_mean": None,
            "hint": "2.4-6.5kHz 出现窄带共振峰刺或机械音色，建议排查声码器相位与高频阻尼" if is_zh else "Narrowband comb/ringing in 2.4-6.5kHz indicating metallic/robotic vocoder trace",
        })

    # SingMOS-Pro dips & wide-range singing pitch anomalies
    sm_tl = result.timelines.get("singmos") or []
    if sm_tl:
        mean_sm = float(np.mean([float(p.get("score", 3.0)) for p in sm_tl]))
        for pt in sm_tl:
            sc = float(pt.get("score", 3.0))
            drop = sc - mean_sm
            if sc < 2.4 or (len(sm_tl) >= 2 and drop <= -0.50):
                anomalies.append({
                    "time_range": f"{_fmt_sec(pt['start'])}-{_fmt_sec(pt['end'])}",
                    "start_sec": float(pt["start"]),
                    "end_sec": float(pt["end"]),
                    "kind": "singmos",
                    "type": "歌声自然度骤降 (SingMOS-Pro)" if is_zh else "Singing Naturalness Dip (SingMOS-Pro)",
                    "value": round(sc, 3),
                    "delta_vs_mean": round(drop, 3),
                    "hint": "该副歌/高音段出现电音、声码器断层或气息发抖" if is_zh else "Vocal vocoder break, metallic vibrato artifact, or breathiness in singing",
                })

    sp_tl = result.timelines.get("sing_pitch") or []
    for pt in sp_tl:
        err_st = pt.get("rmse_st") if pt.get("rmse_st") is not None else pt.get("err_st")
        brk_pct = float(pt.get("break_pct") or 0.0)
        is_brk = bool(pt.get("is_break")) or brk_pct >= 3.5
        if is_brk or (err_st is not None and abs(float(err_st)) >= 1.2):
            if is_brk and err_st is not None and brk_pct >= 3.5:
                val_str = f"{float(err_st):+.2f} st · Break {brk_pct:.1f}%"
            elif err_st is not None:
                val_str = f"{float(err_st):+.2f} st"
            elif brk_pct > 0.0:
                val_str = f"Break {brk_pct:.1f}%"
            else:
                val_str = "Break"
            anomalies.append({
                "time_range": f"{_fmt_sec(pt['start'])}-{_fmt_sec(pt['end'])}",
                "start_sec": float(pt["start"]),
                "end_sec": float(pt["end"]),
                "kind": "sing_pitch",
                "type": "歌声高音破音/跑调 (SingPitch)" if is_zh else "Singing Pitch Off-Key / Break (SingPitch)",
                "value": val_str,
                "delta_vs_mean": None,
                "hint": "歌唱音准偏离原曲音阶或出现假声换声断音" if is_zh else "Singing pitch drifted off melody/12-TET or suffered vocal register break",
            })

    # Spectra-AASIST3 anti-spoof / vocoder artifact dips
    aa_tl = result.timelines.get("aasist3") or []
    for pt in aa_tl:
        prob = pt.get("bonafide_prob", pt.get("score"))
        if prob is not None and float(prob) < 0.25:
            pv = float(prob)
            anomalies.append({
                "time_range": f"{_fmt_sec(pt['start'])}-{_fmt_sec(pt['end'])}",
                "start_sec": float(pt["start"]),
                "end_sec": float(pt["end"]),
                "kind": "aasist3",
                "type": "声码器合成伪影 (AASIST3)" if is_zh else "Neural Vocoder Artifact (AASIST3)",
                "value": f"{pv * 100:.1f}%",
                "delta_vs_mean": None,
                "hint": "ASVspoof 5 鉴伪器在该片段检出明显神经声码器相位/高频伪影" if is_zh else "ASVspoof 5 detector flagged strong neural vocoder phase/HF synthetic trace",
            })

    # Pitch octave jumps / vocal cracks (speech YIN 650Hz cap skipped in singing mode)
    for pg in ([] if is_singing else (result.timelines.get("pitch_glitches") or [])):
        anomalies.append({
            "time_range": f"{_fmt_sec(pg['start'])}-{_fmt_sec(pg['end'])}",
            "start_sec": float(pg["start"]),
            "end_sec": float(pg["end"]),
            "kind": "pitch_glitch",
            "type": "基频八度跳变/破音 (F0 Glitch)" if is_zh else "Pitch Octave-Jump / Crack (F0 Glitch)",
            "value": f"{float(pg.get('jump_st', 0.0)):.1f} st",
            "delta_vs_mean": None,
            "hint": (
                f"基频由 {pg.get('f0_from', '?')}Hz 突跳至 {pg.get('f0_to', '?')}Hz，检查 F0 提取器与八度平滑"
                if is_zh
                else f"Sudden pitch jump {pg.get('f0_from', '?')}Hz -> {pg.get('f0_to', '?')}Hz; check F0 tracker & octave smoothing"
            ),
        })

    # Streaming chunk boundary clicks / pops
    for ck in (result.timelines.get("clicks") or []):
        anomalies.append({
            "time_range": f"{_fmt_sec(ck['start'])}-{_fmt_sec(ck['end'])}",
            "start_sec": float(ck["start"]),
            "end_sec": float(ck["end"]),
            "kind": "chunk_click",
            "type": "流式分块咔嗒爆音 (Chunk Click)" if is_zh else "Streaming Chunk Click / Pop (DSP)",
            "value": f"+{float(ck.get('peak_ratio_db', 0.0)):.1f} dB",
            "delta_vs_mean": None,
            "hint": "高频存在孤立脉冲爆音（常见于流式推理重叠窗衔接或相位跳变）" if is_zh else "Isolated HF impulse click typical of streaming chunk overlap discontinuity",
        })

    anomalies.sort(key=lambda x: x["start_sec"])
    if not result.is_source:
        def _src_has_baseline_for_kind(src_obj: Optional[SampleEvalResult], kind: str) -> bool:
            if src_obj is None:
                return False
            tl_s = src_obj.timelines or {}
            dsp_s = src_obj.dsp or {}
            if kind == "utmos":
                return bool(tl_s.get("utmos"))
            if kind == "scoreq":
                return bool(tl_s.get("scoreq"))
            if kind == "timbre":
                return bool(tl_s.get("timbre"))
            if kind == "singmos":
                return bool(tl_s.get("singmos"))
            if kind == "sing_pitch":
                return bool(tl_s.get("sing_pitch"))
            if kind == "pitch_glitch":
                return bool(tl_s.get("pitch_glitches")) or (dsp_s.get("pitch_glitch_count") is not None)
            if kind == "aasist3":
                return bool(tl_s.get("aasist3"))
            if kind == "chunk_click":
                return ("clicks" in tl_s) or (dsp_s.get("chunk_click_count") is not None)
            if kind == "head_noise":
                return dsp_s.get("head_noise_peak_db") is not None
            if kind == "tail_noise":
                return dsp_s.get("tail_noise_peak_db") is not None
            if kind == "metallic":
                return bool(tl_s.get("metallic")) or (dsp_s.get("metallic_harshness_index") is not None)
            if kind == "wet_smear":
                return any(isinstance(p, dict) and p.get("smear_pct") is not None for p in (tl_s.get("clarity") or [])) or (dsp_s.get("wet_smear_pct") is not None)
            if kind == "mid_hnr":
                return any(isinstance(p, dict) and p.get("mid_hnr") is not None for p in (tl_s.get("clarity") or [])) or (dsp_s.get("mid_hnr_db") is not None)
            return False

        src_anoms = (
            detect_timeline_anomalies(source_ref, content_type=content_type, source_ref=None)
            if source_ref is not None
            else []
        )
        for a in anomalies:
            a_st = float(a.get("start_sec", 0.0))
            a_en = float(a.get("end_sec", a_st))
            a_kind = str(a.get("kind", ""))
            if not _src_has_baseline_for_kind(source_ref, a_kind):
                a["origin"] = "unattributed"
                continue
            inherited = any(
                (str(sa.get("kind", "")) == a_kind)
                and (float(sa.get("start_sec", 0.0)) <= a_en + 1.2)
                and (float(sa.get("end_sec", 0.0)) >= a_st - 1.2)
                for sa in src_anoms
            )
            a["origin"] = "source_inherited" if inherited else "model_introduced"
    return anomalies


def build_ai_debug_payload(
    results: List[SampleEvalResult],
    cfg: dict,
    ref_text: Optional[str] = None,
    source_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Build complete structured JSON payload designed for direct AI-assisted debugging & diffing."""
    src_rows = [r for r in results if r.is_source]
    vc_ranked = sort_results_for_display([r for r in results if not r.is_source], cfg)
    summary = generate_plain_summary(results, cfg)

    pairwise_diff = None
    eligible_vcs = [r for r in vc_ranked if is_result_rank_eligible(r, cfg)]
    if len(eligible_vcs) >= 2 and are_results_comparable(eligible_vcs[0], eligible_vcs[1], cfg):
        a, b = eligible_vcs[0], eligible_vcs[1]
        raw_deltas = {}
        for k in sorted(set(a.raw_metrics.keys()) | set(b.raw_metrics.keys())):
            va, vb = a.raw_metrics.get(k), b.raw_metrics.get(k)
            if isinstance(va, (int, float)) and isinstance(vb, (int, float)):
                raw_deltas[k] = {"best": va, "second": vb, "delta_best_minus_second": round(va - vb, 4)}
        pairwise_diff = {
            "best": a.name,
            "second": b.name,
            "group_comparison": compare_pair(a, b, cfg),
            "raw_metric_deltas": raw_deltas,
        }

    all_cts = {get_result_content_type(r, cfg) for r in (src_rows + vc_ranked)}
    ctype_ai = "mixed" if len(all_cts) > 1 else (next(iter(all_cts)) if all_cts else str(cfg.get("runtime", {}).get("content_type", "speech")).lower())
    src_by_ct = {get_result_content_type(r, cfg): r for r in src_rows}
    samples_data = []
    for r in src_rows + vc_ranked:
        r_ct = get_result_content_type(r, cfg)
        cov_r = get_result_eval_coverage(r, cfg)
        eff_src_ref = None if r.is_source else src_by_ct.get(r_ct)
        samples_data.append({
            "name": r.name,
            "path": r.path,
            "is_source": r.is_source,
            "content_type": r_ct,
            "grade": display_grade(r, cfg),
            "total_score": display_total_score(r, cfg),
            "eval_coverage": cov_r,
            "relative_to_source": r.relative_to_source,
            "defect_attribution": r.defect_attribution,
            "group_scores": r.dim_scores,
            "per_engine_normalized_scores": r.engine_scores,
            "raw_objective_metrics": r.raw_metrics,
            "dsp_and_spectral": r.dsp,
            "asr_transcription": r.asr_text,
            "asr_phoneme_diff": r.asr_diff,
            "diagnostics_alerts": r.diagnostics,
            "timestamped_anomalies": detect_timeline_anomalies(
                r,
                content_type=r_ct,
                source_ref=eff_src_ref,
            ),
            "timelines": r.timelines,
        })

    from .model_updater import get_local_model_manifest

    manifest = get_local_model_manifest()
    model_versions = {k: v["local_version"] for k, v in manifest.items() if v.get("ready")}
    from .scoring import DEFAULT_SINGING_WEIGHTS

    speech_w = dict(cfg.get("weights") or {})
    singing_w = dict(cfg.get("singing_weights") or DEFAULT_SINGING_WEIGHTS)
    eff_weights_ai = singing_w if ctype_ai == "singing" else speech_w

    return {
        "schema_version": "vc-eval-ai-debug-v1",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "mode": "source_vs_vcs" if (source_path or src_rows) else "vc_vs_vc",
        "content_type": ctype_ai,
        "language": resolve_speech_language(str(cfg.get("runtime", {}).get("language", "auto"))),
        "weights": eff_weights_ai,
        "speech_weights": speech_w,
        "singing_weights": singing_w,
        "model_versions": model_versions,
        "reference_text": ref_text,
        "summary": summary,
        "top2_diff": pairwise_diff,
        "actionable_recommendations": summary.get("recommendations", []),
        "samples": samples_data,
    }


def build_ai_debug_markdown(
    results: List[SampleEvalResult],
    cfg: dict,
    ref_text: Optional[str] = None,
    source_path: Optional[str] = None,
) -> str:
    """Generate a compact, information-dense Markdown log optimized for pasting directly into an AI assistant."""
    payload = build_ai_debug_payload(results, cfg, ref_text=ref_text, source_path=source_path)
    lines: List[str] = [
        "# VC-Eval AI 研发排障日志（可直接粘贴给 AI 分析问题与差异）",
        "",
        "## 给 AI 的排障指令提示",
        "请基于下方 100% 确定性多引擎客观评测数据、秒级时间轴低谷定位、频带能量剖面与 ASR 吞错 Diff，对比各样本差异并指出最可能出问题的模块（前端 VAD/降噪、音素内容编码器、基频 F0 预测、说话人解耦/目标音色注入、声码器重建或后处理门限），给出优先级排序的调优建议。",
        "",
        f"- **评测时间**：`{payload['generated_at']}`",
        f"- **对比模式**：`{payload['mode']}` · **测评语种**：`{payload.get('language', 'zh')}`",
        f"- **引擎版本指纹**：`{json.dumps(payload.get('model_versions', {}), ensure_ascii=False)}`",
        f"- **综合结论**：**{payload['summary']['headline']}**",
    ]
    if payload.get("samples"):
        timings = (payload["samples"][0].get("dsp_and_spectral") or {}).get("eval_stage_timings_sec")
        if isinstance(timings, dict) and timings:
            tot_t = round(sum(float(v) for v in timings.values()), 2)
            lines.append(f"- **各引擎耗时 (总 {tot_t}s)**：`{json.dumps(timings, ensure_ascii=False)}`")
    for b in payload["summary"].get("bullets", []):
        lines.append(f"  - {b}")

    recs = payload.get("actionable_recommendations") or []
    if recs:
        lines += ["", "## 优先调优建议（研发落地清单）", ""]
        for rec in recs:
            lines.append(
                f"- **[{rec.get('tag', rec.get('severity', ''))}] {rec.get('title', '')}**："
                f"{rec.get('evidence', '')} → {rec.get('action', '')}"
            )

    if payload.get("top2_diff"):
        td = payload["top2_diff"]
        lines += [
            "",
            f"## 关键差异对比（`{td['best']}` vs `{td['second']}`）",
            "",
            "| 能力组 | 第一名得分 | 第二名得分 | 差值 | 判定 |",
            "| :--- | :---: | :---: | :---: | :---: |",
        ]
        for row in td["group_comparison"]:
            ds = f"{row['diff']:+.4f}" if row["diff"] is not None else "N/A"
            lines.append(f"| {row['dim']} | {row['a']} | {row['b']} | {ds} | {row['winner']} |")

    lines += ["", "## 逐样本完整排障切片（含秒级异常时间点与频段剖面）", ""]
    for s in payload["samples"]:
        tag = "[原声基准] " if s["is_source"] else ""
        lines.append(f"### {tag}{s['name']} | 评级 `{s['grade']}` | 综合分 `{s['total_score']}`")
        lines.append(f"- **4 组得分**：`{json.dumps(s['group_scores'], ensure_ascii=False)}`")
        lines.append(f"- **各引擎归一分**：`{json.dumps(s['per_engine_normalized_scores'], ensure_ascii=False)}`")
        lines.append(f"- **底层原始指标**：`{json.dumps(s['raw_objective_metrics'], ensure_ascii=False)}`")
        rm = s["raw_objective_metrics"]
        extra_v18 = []
        if rm.get("aasist3_bonafide_prob") is not None:
            extra_v18.append(
                f"Spectra-AASIST3真人率 `{float(rm['aasist3_bonafide_prob']) * 100:.1f}%` (最低 `{float(rm.get('aasist3_bonafide_min', rm['aasist3_bonafide_prob'])) * 100:.1f}%`)"
            )
        elif rm.get("auth_real_prob") is not None:
            extra_v18.append(f"AI拟真度 `{float(rm['auth_real_prob']) * 100:.1f}%` (最低 `{float(rm.get('auth_real_min', rm['auth_real_prob'])) * 100:.1f}%`)")
        if rm.get("vj_avg5") is not None:
            vj_parts = [f"mode=`{rm.get('vj_mode', 'win6s')}`", f"avg5=`{float(rm['vj_avg5']):+.3f}`"]
            for dk in ("naturalness", "intelligibility", "expressiveness", "punctuation_pause", "in_sentence_pause", "custom_vc"):
                if rm.get(f"vj_{dk}") is not None:
                    vj_parts.append(f"{dk}=`{float(rm[f'vj_{dk}']):+.2f}`")
            if rm.get("vj_delta_vs_ref") is not None:
                vj_parts.append(f"ΔvsRef=`{float(rm['vj_delta_vs_ref']):+.2f}` ({rm.get('vj_winner_vs_ref', '')})")
            if rm.get("vj_group_vote") is not None:
                vj_parts.append(f"GRPO=`{float(rm['vj_group_vote']):+.3f}`")
            extra_v18.append("VoiceJudge " + " ".join(vj_parts))
        if rm.get("redimnet2_consistency_mean") is not None:
            extra_v18.append(f"ReDimNet2一致性 `{float(rm['redimnet2_consistency_mean']):.3f}`")
        if rm.get("redimnet2_src_sim") is not None:
            extra_v18.append(f"ReDimNet2原声 `{float(rm['redimnet2_src_sim']):.3f}`")
        if rm.get("src_speaker_sim") is not None:
            extra_v18.append(f"CAM++原声 `{float(rm['src_speaker_sim']):.3f}`")
        if rm.get("wavlm_consistency_mean") is not None:
            extra_v18.append(f"WavLM一致性 `{float(rm['wavlm_consistency_mean']):.3f}`")
        if rm.get("wavlm_src_sim") is not None:
            extra_v18.append(f"WavLM原声 `{float(rm['wavlm_src_sim']):.3f}`")
        if rm.get("tgt_speaker_sim") is not None or rm.get("redimnet2_tgt_sim") is not None or rm.get("wavlm_tgt_sim") is not None:
            t_parts = []
            if rm.get("tgt_speaker_sim") is not None:
                t_parts.append(f"CAM++ `{float(rm['tgt_speaker_sim']):.3f}`")
            if rm.get("redimnet2_tgt_sim") is not None:
                t_parts.append(f"ReDimNet2 `{float(rm['redimnet2_tgt_sim']):.3f}`")
            if rm.get("wavlm_tgt_sim") is not None:
                t_parts.append(f"WavLM `{float(rm['wavlm_tgt_sim']):.3f}`")
            extra_v18.append(f"目标音色 {' / '.join(t_parts)}")
        if rm.get("singmos_mos") is not None or rm.get("sing_f0_rmse_st") is not None:
            s_parts = []
            if rm.get("singmos_mos") is not None:
                s_parts.append(f"SingMOS `{float(rm['singmos_mos']):.2f}`")
            if rm.get("sing_rpa_50c") is not None:
                s_parts.append(f"RPA50c `{float(rm['sing_rpa_50c']):.1f}%`")
            if rm.get("sing_f0_rmse_st") is not None:
                s_parts.append(f"RMSE `{float(rm['sing_f0_rmse_st']):.2f}st`")
            if rm.get("sing_octave_shift_st") is not None:
                s_parts.append(f"移调 `{float(rm['sing_octave_shift_st']):+.0f}st`")
            extra_v18.append(" · ".join(s_parts))
        if extra_v18:
            lines.append(f"- **2026 核心/防伪/声纹/歌声核心遥测**：{' | '.join(extra_v18)}")
        dsp = s["dsp_and_spectral"]
        hf_g_str = f" | HF毛刺脉冲 `{dsp['hf_glitch_per_10s']}/10s`" if dsp.get("hf_glitch_per_10s") is not None else ""
        lines.append(
            f"- **频段能量与声学**：时长 `{dsp.get('duration_sec')}s` | 有效人声响度 `{dsp.get('active_rms_db', dsp.get('rms_db'))} dBFS` | "
            f"峰值 `{dsp.get('peak_db', 'N/A')} dBFS` | 底噪 `{dsp.get('noise_floor_db')} dBFS` | 有效带宽(98%) `{dsp.get('effective_bw98_hz', 'N/A')} Hz` | "
            f"低/中/高频 `{dsp.get('band_low_60_300_pct')}% / {dsp.get('band_mid_300_3k_pct')}% / {dsp.get('band_high_3k_7k5_pct')}%` | "
            f"空气感(7.5-16k) `{dsp.get('band_air_7k5_16k_pct', 0)}%` | 语调动态 `{dsp.get('f0_dynamic_std_st', 'N/A')} 半音`{hf_g_str}"
        )
        if dsp.get("f0_median_hz"):
            lines.append(
                f"- **音色共振峰与流式健康度**：F0中位 `{dsp.get('f0_median_hz')}Hz` (`{dsp.get('voice_register', '-')}`) | "
                f"F1/F2 `{dsp.get('f1_median_hz')}/{dsp.get('f2_median_hz')}Hz` (失配度 `{dsp.get('formant_f0_mismatch', 0)}`, 胸声漏 `{dsp.get('chest_leak_pct', 0)}%`) | "
                f"金属刺耳度 `{dsp.get('metallic_harshness_index', 0):.1f}/100` | 电音嗡鸣 `{dsp.get('vocoder_buzz_index', 0):.1f}/100` | "
                f"八度破音 `{dsp.get('pitch_glitch_count', 0)}` 处 (`{dsp.get('pitch_glitch_pct', 0)}%`) | 分块爆音 `{dsp.get('chunk_click_count', 0)}` 处"
            )
        if s["asr_transcription"]:
            lines.append(f"- **ASR 转写**：`{s['asr_transcription']}`")
        if s["asr_phoneme_diff"]:
            lines.append(f"- **ASR 逐字吞错**：`{' ; '.join(s['asr_phoneme_diff'])}`")
        rel_info = s.get("relative_to_source")
        if isinstance(rel_info, dict):
            lines.append(
                f"- **相对原声表现**：`{rel_info.get('tier')}` | Δ=`{float(rel_info.get('delta', 0.0)):+.4f}` "
                f"(保持率 `{float(rel_info.get('retention_pct', 0.0)):.1f}%`，原声基准 `{float(rel_info.get('source_score', 0.0)):.4f}`)"
            )
        attr_info = s.get("defect_attribution")
        if isinstance(attr_info, dict):
            m_iss = attr_info.get("model_issues") or []
            u_iss = attr_info.get("unattributed_or_unknown") or []
            s_inh = attr_info.get("source_inherited") or []
            m_imp = attr_info.get("model_improved") or []
            if m_iss:
                lines.append("- **需模型优化（变声新引入/恶化）**：")
                for it_m in m_iss:
                    lines.append(f"  - [{it_m.get('category', 'model_introduced')}] {it_m.get('message', '')}")
            if u_iss:
                lines.append("- **未归因 / 待核查（缺原声基线或非声学告警）**：")
                for it_u in u_iss:
                    lines.append(f"  - [{it_u.get('category', 'unattributed')}] {it_u.get('message', '')}")
            if m_imp:
                lines.append("- **变声正向改善（优于原声）**：")
                for it_p in m_imp:
                    lines.append(f"  - {it_p.get('message', '')}")
            if s_inh:
                lines.append("- **原声自带问题（非变声模型锅，仅供参考）**：")
                for it_s in s_inh:
                    lines.append(f"  - {it_s.get('message', '')}")
        if s["timestamped_anomalies"]:
            lines.append("- **秒级异常时间点清单（研发可直接按秒复听）**：")
            for a in s["timestamped_anomalies"]:
                org_tag = " [原声同位置已存在]" if a.get("origin") == "source_inherited" else ""
                lines.append(f"  - `{a['time_range']}` | **{a['type']}**{org_tag} | 数值=`{a['value']}` | {a['hint']}")
        else:
            lines.append("- **秒级异常时间点清单**：无显著滑窗异常低谷。")
        lines.append("")

    return "\n".join(lines)
