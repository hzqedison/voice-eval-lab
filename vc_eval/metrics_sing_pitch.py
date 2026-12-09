"""Deterministic wide-range singing pitch accuracy, octave alignment, and vocal break detection (65-1100 Hz)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import librosa
import numpy as np


def _extract_singing_frames(wav_16k: np.ndarray) -> Dict[str, np.ndarray]:
    """Extract 20ms-hop RMS, wide-range YIN pitch (65-1100 Hz), MIDI semitones, and z-normalized DTW vectors."""
    wav = np.asarray(wav_16k, dtype=np.float32).reshape(-1)
    sr = 16000
    hop = 320
    frame_len = 1024
    if len(wav) < frame_len:
        return {
            "rms": np.zeros(0, dtype=np.float64),
            "midi": np.zeros(0, dtype=np.float64),
            "voiced": np.zeros(0, dtype=bool),
            "z_rms": np.zeros(0, dtype=np.float64),
            "z_midi": np.zeros(0, dtype=np.float64),
        }

    rms = librosa.feature.rms(y=wav, frame_length=frame_len, hop_length=hop)[0].astype(np.float64)
    f0 = librosa.yin(wav, fmin=65.0, fmax=1100.0, sr=sr, frame_length=frame_len, hop_length=hop).astype(np.float64)
    n = min(len(rms), len(f0))
    rms = rms[:n]
    f0 = f0[:n]

    # Periodicity confidence (unbiased NACF on 65-1100 Hz lag window) filters unvoiced fricatives/breath
    nacf = np.ones(n, dtype=np.float64)
    if len(wav) >= frame_len + hop * 2:
        padded = np.pad(wav.astype(np.float64), (frame_len // 2, frame_len // 2))
        lag_min = max(12, int(sr / 1100.0))
        lag_max = min(frame_len - 32, int(sr / 65.0))
        for fi in range(n):
            st_i = fi * hop
            seg = padded[st_i : st_i + frame_len]
            if len(seg) < frame_len:
                continue
            seg_dc = seg - np.mean(seg)
            denom0 = float(np.sum(seg_dc ** 2))
            if denom0 < 1e-10:
                nacf[fi] = 0.0
                continue
            sp = np.fft.rfft(seg_dc, n=2048)
            acf = np.fft.irfft(np.abs(sp) ** 2, n=2048)[: lag_max + 1]
            best_lag = int(np.argmax(acf[lag_min : lag_max + 1])) + lag_min
            e1 = float(np.sum(seg_dc[: frame_len - best_lag] ** 2))
            e2 = float(np.sum(seg_dc[best_lag:] ** 2))
            nacf[fi] = float(acf[best_lag] / np.sqrt(max(e1 * e2, 1e-18)))

    act_rms_cut = max(float(np.percentile(rms, 15)), float(np.percentile(rms, 80)) * 0.06, 0.002)
    voiced = (rms > act_rms_cut) & (f0 >= 68.0) & (f0 <= 1050.0) & (nacf >= 0.38)
    midi = np.zeros(n, dtype=np.float64)
    z_midi = np.zeros(n, dtype=np.float64)
    if np.any(voiced):
        vm = 69.0 + 12.0 * np.log2(np.clip(f0[voiced], 65.0, 1100.0) / 440.0)
        midi[voiced] = vm
        idx_all = np.arange(n)
        idx_v = np.where(voiced)[0]
        interp_m = np.interp(idx_all, idx_v, vm)
        z_midi = (interp_m - float(np.mean(vm))) / (float(np.std(vm)) + 1e-6)

    log_rms = np.log(rms + 1e-6)
    z_rms = (log_rms - float(np.mean(log_rms))) / (float(np.std(log_rms)) + 1e-6)
    return {"rms": rms, "midi": midi, "voiced": voiced, "z_rms": z_rms, "z_midi": z_midi}


def _safe_pearson(a: np.ndarray, b: np.ndarray) -> float:
    if len(a) < 5 or np.std(a) < 1e-6 or np.std(b) < 1e-6:
        return 0.0
    c = float(np.corrcoef(a, b)[0, 1])
    return 0.0 if np.isnan(c) else float(np.clip(c, -1.0, 1.0))


def compute_singing_pitch_metrics(
    vc_wav_16k: np.ndarray,
    src_wav_16k: Optional[np.ndarray] = None,
    allow_semitone_transpose: bool = False,
) -> Dict[str, Any]:
    """Evaluate singing pitch stability, octave-aligned intonation (RMSE & RPA +-50c), and vocal break slices."""
    vc = _extract_singing_frames(vc_wav_16k)
    voiced = vc["voiced"]
    midi = vc["midi"]
    n_frames = len(voiced)
    if n_frames < 8 or int(np.sum(voiced)) < 5:
        return {
            "sing_break_pct": None,
            "sing_pitch_jitter_st": None,
            "sing_range_st": None,
            "sing_voiced_pct": 0.0,
            "sing_f0_rmse_st": None,
            "sing_rpa_50c": None,
            "sing_f0_corr": None,
            "sing_octave_shift_st": None,
            "_timeline": [],
        }

    voiced_pct = float(np.mean(voiced) * 100.0)
    vm = midi[voiced]
    range_st = float(np.percentile(vm, 95) - np.percentile(vm, 5))

    # Adjacent voiced frame jumps > 3.5 semitones per 20ms indicate vocal breaks / octave cracks
    adj_both = voiced[:-1] & voiced[1:]
    if np.any(adj_both):
        jumps = np.abs(midi[1:] - midi[:-1])[adj_both]
        break_pct = float(np.mean(jumps > 3.5) * 100.0)
    else:
        break_pct = 0.0

    # Local 3-frame smoothness error on contiguous non-break voiced triplets
    jitters: List[float] = []
    for i in range(1, n_frames - 1):
        if voiced[i - 1] and voiced[i] and voiced[i + 1]:
            if abs(midi[i] - midi[i - 1]) <= 3.5 and abs(midi[i + 1] - midi[i]) <= 3.5:
                jitters.append(float(abs(midi[i] - 0.5 * (midi[i - 1] + midi[i + 1]))))
    jitter_st = float(np.median(jitters)) if jitters else 0.0

    # Reference comparison (Mode 1)
    rmse_st: Optional[float] = None
    rpa_50c: Optional[float] = None
    f0_corr: Optional[float] = None
    best_shift: Optional[float] = None
    frame_err = np.full(n_frames, np.nan, dtype=np.float64)

    if src_wav_16k is not None:
        src = _extract_singing_frames(src_wav_16k)
        if len(src["voiced"]) >= 8 and int(np.sum(src["voiced"])) >= 5:
            ratio = n_frames / float(len(src["voiced"]))
            subseq = ratio < 0.85 or ratio > 1.18
            f_vc = np.vstack([vc["z_rms"], 0.5 * vc["z_midi"]])
            f_src = np.vstack([src["z_rms"], 0.5 * src["z_midi"]])
            if n_frames <= len(src["voiced"]):
                _, wp = librosa.sequence.dtw(X=f_vc, Y=f_src, subseq=subseq)
                wp = wp[::-1]
                idx_vc, idx_src = wp[:, 0], wp[:, 1]
            else:
                _, wp = librosa.sequence.dtw(X=f_src, Y=f_vc, subseq=subseq)
                wp = wp[::-1]
                idx_src, idx_vc = wp[:, 0], wp[:, 1]

            co = vc["voiced"][idx_vc] & src["voiced"][idx_src]
            if int(np.sum(co)) >= 8:
                vc_co = vc["midi"][idx_vc[co]]
                src_co = src["midi"][idx_src[co]]
                f0_corr = round(_safe_pearson(vc_co, src_co), 4)

                if allow_semitone_transpose:
                    diffs_st = vc_co - src_co
                    best_shift_s = float(round(float(np.median(diffs_st))))
                    best_med = float("inf")
                    for cand_s in range(int(best_shift_s) - 2, int(best_shift_s) + 3):
                        med = float(np.median(np.abs((vc_co - float(cand_s)) - src_co)))
                        if med < best_med:
                            best_med = med
                            best_shift_s = float(cand_s)
                    shift = best_shift_s
                else:
                    # Pick exact octave shift k*12 (k in -2..2) minimizing median absolute semitone error
                    best_k = 0
                    best_med = float("inf")
                    for k in (-2, -1, 0, 1, 2):
                        med = float(np.median(np.abs((vc_co - k * 12.0) - src_co)))
                        if med < best_med:
                            best_med = med
                            best_k = k
                    shift = float(best_k * 12)
                best_shift = shift

                errs = np.abs((vc_co - shift) - src_co)
                p95 = float(np.percentile(errs, 95))
                trimmed = errs[errs <= max(p95, 0.25)]
                rmse_st = round(float(np.sqrt(np.mean(trimmed ** 2))), 4)
                rpa_50c = round(float(np.mean(errs <= 0.50) * 100.0), 1)

                # Store per-vc-frame aligned pitch error for timeline dip locating
                co_vc_indices = idx_vc[co]
                for vi, e_val in zip(co_vc_indices, errs):
                    if np.isnan(frame_err[vi]) or e_val < frame_err[vi]:
                        frame_err[vi] = float(e_val)

    # 1.0s sliding window timeline (hop=0.5s, 25 frames per 0.5s)
    win_f = 50
    hop_f = 25
    timeline: List[Dict[str, float]] = []
    pos = 0
    while pos + 15 <= n_frames:
        end_f = min(n_frames, pos + win_f)
        seg_v = voiced[pos:end_f]
        if int(np.sum(seg_v)) >= 5:
            seg_m = midi[pos:end_f]
            seg_adj = seg_v[:-1] & seg_v[1:]
            loc_break = float(np.mean(np.abs(seg_m[1:] - seg_m[:-1])[seg_adj] > 3.5) * 100.0) if np.any(seg_adj) else 0.0
            valid_err = frame_err[pos:end_f]
            valid_err = valid_err[~np.isnan(valid_err)]
            loc_rmse = float(np.sqrt(np.mean(valid_err ** 2))) if len(valid_err) >= 4 else None

            if loc_rmse is not None:
                err_sc = float(np.clip(5.0 - (loc_rmse / 0.65), 1.0, 5.0))
                brk_pen = min(2.2, loc_break * 0.20)
                w_sc = float(np.clip(err_sc - brk_pen, 1.0, 5.0))
            else:
                w_sc = float(np.clip(4.8 - loc_break * 0.22 - jitter_st * 1.5, 1.0, 5.0))

            rec_t: Dict[str, float] = {
                "start": round(pos * 0.02, 2),
                "end": round(end_f * 0.02, 2),
                "score": round(w_sc, 3),
                "break_pct": round(loc_break, 1),
            }
            if loc_rmse is not None:
                rec_t["rmse_st"] = round(loc_rmse, 2)
            timeline.append(rec_t)
        if end_f >= n_frames:
            break
        pos += hop_f

    return {
        "sing_break_pct": round(break_pct, 2),
        "sing_pitch_jitter_st": round(jitter_st, 3),
        "sing_range_st": round(range_st, 2),
        "sing_voiced_pct": round(voiced_pct, 1),
        "sing_f0_rmse_st": rmse_st,
        "sing_rpa_50c": rpa_50c,
        "sing_f0_corr": f0_corr,
        "sing_octave_shift_st": best_shift,
        "_timeline": timeline,
    }
