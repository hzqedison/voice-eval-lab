"""Deterministic wide-range singing pitch accuracy, octave alignment, and vocal break detection (65-1100 Hz)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import librosa
import numpy as np


_HOP = 320
_FRAME = 1024


def _review_cut(rms: np.ndarray) -> float:
    # A sustained note can itself occupy P15. Keep the scoring engine's
    # relative and absolute floors, and rely on measured periodicity.
    return max(float(np.percentile(rms, 80)) * 0.06, 0.002)


def review_rms_cut(wav_16k: np.ndarray) -> float:
    """Track-wide review gate with bounded RMS windows, including the end centre."""
    wav = np.asarray(wav_16k, dtype=np.float32).reshape(-1)
    if len(wav) < _FRAME:
        return 0.002
    # One scalar per centred frame (at most 6001 for a 120 s listening track).
    rms = np.empty(1 + len(wav) // _HOP, dtype=np.float64)
    margin = (_FRAME // 2 + _HOP - 1) // _HOP
    for first in range(0, len(rms), 500):
        end = min(first + 500, len(rms))
        begin = max(0, first - margin)
        block = wav[begin * _HOP:(end + margin) * _HOP]
        values = librosa.feature.rms(y=block, frame_length=_FRAME, hop_length=_HOP)[0]
        rms[first:end] = values[first - begin:end - begin]
    return _review_cut(rms)


def extract_singing_frames(
    wav_16k: np.ndarray, *, review: bool = False, track_rms_cut: Optional[float] = None,
) -> Dict[str, np.ndarray]:
    """Extract 20 ms RMS, YIN pitch, MIDI semitones and normalized DTW vectors.

    Scoring retains the historical gate. For listening, use review=True on
    the whole signal or supply its review_rms_cut for every overlapping block.
    """
    wav = np.asarray(wav_16k, dtype=np.float32).reshape(-1)
    sr = 16000
    hop = _HOP
    frame_len = _FRAME
    if len(wav) < frame_len:
        return {
            **({"nacf": np.zeros(0, dtype=np.float64)} if review else {}),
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
    # Only legacy scoring substitutes unit confidence on short clips.
    nacf = np.zeros(n, dtype=np.float64) if review else np.ones(n, dtype=np.float64)
    if review or len(wav) >= frame_len + hop * 2:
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

    if review:
        act_rms_cut = _review_cut(rms) if track_rms_cut is None else track_rms_cut
    else:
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
    return {"rms": rms, "nacf": nacf, "midi": midi, "voiced": voiced, "z_rms": z_rms, "z_midi": z_midi}


# Compatibility for existing Python callers.
_extract_singing_frames = extract_singing_frames


def singing_shift(vc_co: np.ndarray, src_co: np.ndarray, eff_mode: str) -> Tuple[float, bool]:
    """Choose a global shift from aligned, co-voiced MIDI pairs. Alignment belongs to the caller."""
    transposed_non_octave = False
    # Best exact octave shift k*12 (k in -2..2)
    best_k = 0
    best_oct_med = float("inf")
    for k in (-2, -1, 0, 1, 2):
        med = float(np.median(np.abs((vc_co - k * 12.0) - src_co)))
        if med < best_oct_med:
            best_oct_med = med
            best_k = k
    best_oct = float(best_k * 12)

    if eff_mode == "semitone":
        diffs_st = vc_co - src_co
        best_shift_s = float(round(float(np.median(diffs_st))))
        best_med = float("inf")
        for cand_s in range(int(best_shift_s) - 2, int(best_shift_s) + 3):
            med = float(np.median(np.abs((vc_co - float(cand_s)) - src_co)))
            if med < best_med:
                best_med = med
                best_shift_s = float(cand_s)
        shift = best_shift_s
        transposed_non_octave = abs(shift - best_oct) >= 2.0
    elif eff_mode == "auto":
        # Auto clean-key transposition: adopt non-octave integer key shift ONLY when
        # >=78% of the song locks cleanly (<=0.40 st median) to a shifted key,
        # while partial/wobbly off-key singing stays octave-aligned and gets caught!
        best_semi = best_oct
        best_semi_med = best_oct_med
        for cand_s in range(-24, 25):
            med = float(np.median(np.abs((vc_co - float(cand_s)) - src_co)))
            if med < best_semi_med:
                best_semi_med = med
                best_semi = float(cand_s)
        semi_hit = float(np.mean(np.abs((vc_co - best_semi) - src_co) <= 0.65))
        if (
            abs(best_semi - best_oct) >= 2.0
            and best_oct_med >= 1.50
            and best_semi_med <= 0.40
            and semi_hit >= 0.78
        ):
            shift = best_semi
            transposed_non_octave = True
        else:
            shift = best_oct
    else:
        shift = best_oct
    return shift, transposed_non_octave


def detect_singing_accompaniment_or_reverb(
    wav_16k: np.ndarray,
    sr: int = 16000,
    frames: Optional[Dict[str, np.ndarray]] = None,
    *, explain: bool = False,
) -> Dict[str, Any]:
    """Deterministic DSP pre-check detecting backing accompaniment (BGM) or heavy reverb in singing audio."""
    wav = np.asarray(wav_16k, dtype=np.float32).reshape(-1)
    if len(wav) < 2048:
        return {
            "sing_pause_contrast_db": 40.0,
            "sing_subbass_pct": 0.0,
            "sing_bgm_unvoiced_ratio": 0.0,
            "singing_bgm_suspected": False,
            "singing_heavy_reverb": False,
        }

    fr = frames if frames is not None else extract_singing_frames(wav)
    rms = fr["rms"]
    nacf = fr.get("nacf", np.ones_like(rms))
    if len(rms) < 12:
        return {
            "sing_pause_contrast_db": 40.0,
            "sing_subbass_pct": 0.0,
            "sing_bgm_unvoiced_ratio": 0.0,
            "singing_bgm_suspected": False,
            "singing_heavy_reverb": False,
        }

    p90 = float(np.percentile(rms, 90))
    p10 = float(np.percentile(rms, 10))
    pause_contrast_db = float(20.0 * np.log10((p90 + 1e-8) / (p10 + 1e-8)))

    S = np.abs(librosa.stft(wav, n_fft=1024, hop_length=320)) ** 2
    freqs = librosa.fft_frequencies(sr=sr, n_fft=1024)
    sub_mask = (freqs >= 20.0) & (freqs < 85.0)
    tot_mask = (freqs >= 20.0) & (freqs <= 7500.0)
    subbass_pct = float(np.sum(S[sub_mask, :]) / (float(np.sum(S[tot_mask, :])) + 1e-12) * 100.0)

    low_per = nacf < 0.30
    if int(np.sum(low_per)) >= 8 and p90 > 1e-4:
        bgm_unvoiced_ratio = float(np.mean(rms[low_per] > p90 * 0.14))
    else:
        bgm_unvoiced_ratio = 0.0

    bass = subbass_pct >= 8.0 and pause_contrast_db < 22.0
    irregular = bgm_unvoiced_ratio >= 0.45 and pause_contrast_db < 18.0 and int(np.sum(low_per)) >= 8
    bgm_suspected = bool(bass or irregular)
    heavy_reverb = bool(
        (not bgm_suspected)
        and pause_contrast_db < 14.0
        and p90 > 1e-3
        and float(np.mean(rms > p90 * 0.12)) > 0.90
        and int(np.sum(low_per)) >= 8
        and bgm_unvoiced_ratio >= 0.30
    )

    return {
        **({"branch": "、".join(name for name, hit in (
            ("低频能量", bass), ("非周期帧能量", irregular), ("重混响", heavy_reverb)) if hit)}
           if explain else {}),
        "sing_pause_contrast_db": round(pause_contrast_db, 1),
        "sing_subbass_pct": round(subbass_pct, 2),
        "sing_bgm_unvoiced_ratio": round(bgm_unvoiced_ratio, 3),
        "singing_bgm_suspected": bgm_suspected,
        "singing_heavy_reverb": heavy_reverb,
    }


def _safe_pearson(a: np.ndarray, b: np.ndarray) -> float:
    if len(a) < 5 or np.std(a) < 1e-6 or np.std(b) < 1e-6:
        return 0.0
    c = float(np.corrcoef(a, b)[0, 1])
    return 0.0 if np.isnan(c) else float(np.clip(c, -1.0, 1.0))


def compute_singing_pitch_metrics(
    vc_wav_16k: np.ndarray,
    src_wav_16k: Optional[np.ndarray] = None,
    allow_semitone_transpose: bool = False,
    pitch_align_mode: Optional[str] = None,
) -> Dict[str, Any]:
    """Evaluate singing pitch stability, octave/key-aligned intonation (RMSE & RPA +-50c), 12-TET stability & BGM pre-check."""
    vc = extract_singing_frames(vc_wav_16k)
    bgm_info = detect_singing_accompaniment_or_reverb(vc_wav_16k, frames=vc)
    voiced = vc["voiced"]
    midi = vc["midi"]
    n_frames = len(voiced)
    if n_frames < 8 or int(np.sum(voiced)) < 5:
        out_empty: Dict[str, Any] = {
            "sing_break_pct": None,
            "sing_pitch_jitter_st": None,
            "sing_range_st": None,
            "sing_voiced_pct": 0.0,
            "sing_f0_rmse_st": None,
            "sing_rpa_50c": None,
            "sing_f0_corr": None,
            "sing_octave_shift_st": None,
            "sing_transposed_non_octave": False,
            "sing_scale_dev_cents": None,
            "sing_melody_flat_flag": False,
            "_timeline": [],
        }
        out_empty.update(bgm_info)
        return out_empty

    voiced_pct = float(np.mean(voiced) * 100.0)
    vm = midi[voiced]
    range_st = float(np.percentile(vm, 95) - np.percentile(vm, 5))
    melody_flat_flag = bool(range_st < 1.5 and n_frames >= 40)

    # Adjacent voiced frame jumps > 3.5 semitones per 20ms indicate vocal breaks / octave cracks
    adj_both = voiced[:-1] & voiced[1:]
    if np.any(adj_both):
        jumps = np.abs(midi[1:] - midi[:-1])[adj_both]
        break_pct = float(np.mean(jumps > 3.5) * 100.0)
    else:
        break_pct = 0.0

    # Local 3-frame smoothness error & steady-note 12-TET semitone-grid deviation (tuning-offset invariant)
    jitters: List[float] = []
    steady_midi: List[float] = []
    for i in range(1, n_frames - 1):
        if voiced[i - 1] and voiced[i] and voiced[i + 1]:
            d_prev = abs(midi[i] - midi[i - 1])
            d_next = abs(midi[i + 1] - midi[i])
            if d_prev <= 3.5 and d_next <= 3.5:
                jitters.append(float(abs(midi[i] - 0.5 * (midi[i - 1] + midi[i + 1]))))
            if d_prev <= 0.35 and d_next <= 0.35:
                steady_midi.append(float(midi[i]))
    jitter_st = float(np.median(jitters)) if jitters else 0.0

    scale_dev_cents: Optional[float] = None
    if len(steady_midi) >= 8:
        sm = np.asarray(steady_midi, dtype=np.float64)
        res = ((sm + 0.5) % 1.0) - 0.5  # [-0.5, +0.5] semitones
        # Remove global concert-pitch offset (e.g. A=432Hz vs A=440Hz) via circular mean
        theta = float(np.angle(np.mean(np.exp(1j * 2.0 * np.pi * res))) / (2.0 * np.pi))
        centered = np.abs(((res - theta + 0.5) % 1.0) - 0.5) * 100.0
        scale_dev_cents = round(float(np.median(centered)), 1)

    # Reference comparison (Mode 1)
    rmse_st: Optional[float] = None
    rpa_50c: Optional[float] = None
    f0_corr: Optional[float] = None
    best_shift: Optional[float] = None
    transposed_non_octave = False
    frame_err = np.full(n_frames, np.nan, dtype=np.float64)

    eff_mode = "semitone" if allow_semitone_transpose else str(pitch_align_mode or "octave_only").strip().lower()

    if src_wav_16k is not None:
        src = extract_singing_frames(src_wav_16k)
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

                shift, transposed_non_octave = singing_shift(vc_co, src_co, eff_mode)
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

    out_res: Dict[str, Any] = {
        "sing_break_pct": round(break_pct, 2),
        "sing_pitch_jitter_st": round(jitter_st, 3),
        "sing_range_st": round(range_st, 2),
        "sing_voiced_pct": round(voiced_pct, 1),
        "sing_f0_rmse_st": rmse_st,
        "sing_rpa_50c": rpa_50c,
        "sing_f0_corr": f0_corr,
        "sing_octave_shift_st": best_shift,
        "sing_transposed_non_octave": transposed_non_octave,
        "sing_scale_dev_cents": scale_dev_cents,
        "sing_melody_flat_flag": melody_flat_flag,
        "_timeline": timeline,
    }
    out_res.update(bgm_info)
    return out_res
