"""Deep acoustic R&D diagnostics for real-time Voice Conversion:
1. Metallic / robotic harshness & vocoder buzz detector (#1 human perceptual veto)
2. Cross-gender F0-formant coherence (LPC formants, chest leak, pitch octave jumps)
3. Streaming chunk-boundary click/pop & VAD edge truncation detector
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import librosa
import numpy as np
from scipy import signal as sps


def compute_metallic_vocoder_profile(
    wav_16k: np.ndarray,
    sr: int = 16000,
) -> Tuple[Dict[str, Any], List[Dict[str, float]]]:
    """Detect metallic comb-filter harshness, ringing, and electronic vocoder buzz."""
    y = np.asarray(wav_16k, dtype=np.float32).reshape(-1)
    if len(y) < 1024:
        return {
            "metallic_harshness_index": 0.0,
            "vocoder_buzz_index": 0.0,
            "metallic_peak_ratio_p85": 0.0,
        }, []

    n_fft = 1024
    hop = 256  # 16 ms
    S = np.abs(librosa.stft(y, n_fft=n_fft, hop_length=hop))
    power = S ** 2
    freqs = librosa.fft_frequencies(sr=sr, n_fft=n_fft)

    frame_rms = np.sqrt(np.mean(power, axis=0) + 1e-12)
    voiced_mask = frame_rms > max(float(np.percentile(frame_rms, 30)) * 0.8, 1e-4)
    if int(np.sum(voiced_mask)) < 4:
        return {
            "metallic_harshness_index": 0.0,
            "vocoder_buzz_index": 0.0,
            "metallic_peak_ratio_p85": 0.0,
        }, []

    hi_mask = (freqs >= 2400.0) & (freqs <= 6500.0)
    mid_mask = (freqs >= 300.0) & (freqs < 2400.0)
    hi_pow = power[hi_mask, :]
    mid_pow = power[mid_mask, :]

    # 1. Peak-dominance concentration in 2.4-6.5 kHz: fraction of band energy locked in a single narrow resonance
    hi_sum = np.sum(hi_pow, axis=0) + 1e-12
    mid_sum = np.sum(mid_pow, axis=0) + 1e-12
    peak_dom = np.max(hi_pow, axis=0) / hi_sum  # [0, 1]; clean speech ~0.04-0.14, metallic comb/whistle >0.22
    hi_to_mid = hi_sum / mid_sum
    active_hi_mask = voiced_mask & (hi_to_mid >= 0.03)

    # Spectral flux jitter in 2.4-6.5 kHz
    hi_norm = S[hi_mask, :] / (np.sum(S[hi_mask, :], axis=0, keepdims=True) + 1e-8)
    flux = np.zeros(S.shape[1], dtype=np.float64)
    if S.shape[1] > 1:
        flux[1:] = np.sqrt(np.sum(np.diff(hi_norm, axis=1) ** 2, axis=0))

    eval_mask = active_hi_mask if int(np.sum(active_hi_mask)) >= 4 else voiced_mask
    dom_v = peak_dom[eval_mask]
    flux_v = flux[eval_mask]
    ratio_v = hi_to_mid[eval_mask]

    p85_dom = float(np.percentile(dom_v, 85))
    mean_flux = float(np.mean(flux_v))
    p85_ratio = float(np.percentile(ratio_v, 85))
    # Back-compat crest ratio metric
    p85_crest = float(p85_dom * float(np.sum(hi_mask)))

    # Clean speech typically has p85_dom ~ 0.05-0.15, flux ~ 0.06-0.12 -> MetalIdx ~ 5-25
    # Metallic comb ringing / whistling has p85_dom >= 0.24 & elevated HF ratio -> 55-95
    dom_score = np.clip((p85_dom - 0.14) / 0.28, 0.0, 1.0)
    flux_score = np.clip((mean_flux - 0.14) / 0.16, 0.0, 1.0)
    hf_dominance = np.clip((p85_ratio - 0.35) / 0.85, 0.0, 1.0)
    harsh_idx = float(np.clip((0.55 * dom_score + 0.25 * flux_score + 0.20 * hf_dominance) * 100.0, 0.0, 100.0))

    # 2. Electronic ring-mod / AM buzz modulation energy in 35-95 Hz on active speech amplitude envelope
    buzz_idx = 0.0
    env = np.sqrt(np.mean(power[(freqs >= 250.0) & (freqs <= 4500.0), :], axis=0) + 1e-12)
    env_active = env[voiced_mask]
    if len(env_active) >= 24:
        env_ac = env_active - np.mean(env_active)
        env_rms = float(np.sqrt(np.mean(env_ac ** 2)) + 1e-8)
        fs_env = sr / float(hop)  # ~62.5 Hz -> Nyquist 31.25 Hz
        # Use 2ms envelope for 30-110 Hz electronic buzz modulation
        win2 = int(0.002 * sr)
        n2 = len(y) // win2
        if n2 >= 128:
            e2 = np.sqrt(np.mean(y[: n2 * win2].reshape(n2, win2) ** 2, axis=1) + 1e-12)
            # Focus on high-amplitude speech frames
            thr_e2 = float(np.percentile(e2, 40))
            if thr_e2 > 1e-4:
                e2_c = e2 - np.mean(e2)
                spec_e = np.abs(np.fft.rfft(e2_c * np.hanning(len(e2_c)))) ** 2
                f_e = np.fft.rfftfreq(len(e2_c), d=0.002)
                mod_tot = float(np.sum(spec_e[(f_e >= 2.0) & (f_e <= 120.0)]) + 1e-12)
                mod_buzz = float(np.sum(spec_e[(f_e >= 35.0) & (f_e <= 105.0)]))
                buzz_ratio = mod_buzz / mod_tot
                buzz_idx = float(np.clip((buzz_ratio - 0.14) / 0.36 * 100.0, 0.0, 100.0))
        else:
            buzz_idx = float(np.clip((env_rms / (np.mean(env_active) + 1e-8) - 0.45) * 40.0, 0.0, 100.0))

    # 3. Build 0.5s bucket events for Timeline / Badcase Miner
    metallic_events: List[Dict[str, float]] = []
    frames_per_bucket = max(1, int(round(0.5 * sr / hop)))
    for b_start in range(0, S.shape[1], frames_per_bucket):
        b_end = min(S.shape[1], b_start + frames_per_bucket)
        bm = voiced_mask[b_start:b_end]
        if int(np.sum(bm)) < 3:
            continue
        b_dom = float(np.percentile(peak_dom[b_start:b_end][bm], 80))
        b_flux = float(np.mean(flux[b_start:b_end][bm]))
        b_ratio = float(np.percentile(hi_to_mid[b_start:b_end][bm], 80))
        b_idx = float(
            np.clip(
                (
                    0.55 * np.clip((b_dom - 0.14) / 0.28, 0.0, 1.0)
                    + 0.25 * np.clip((b_flux - 0.14) / 0.16, 0.0, 1.0)
                    + 0.20 * np.clip((b_ratio - 0.35) / 0.85, 0.0, 1.0)
                )
                * 100.0,
                0.0,
                100.0,
            )
        )
        if b_idx >= 55.0:
            t0 = round(b_start * hop / float(sr), 2)
            t1 = round(min(len(y) / float(sr), b_end * hop / float(sr)), 2)
            if metallic_events and t0 - metallic_events[-1]["end"] <= 0.15:
                metallic_events[-1]["end"] = t1
                metallic_events[-1]["harshness"] = round(max(metallic_events[-1]["harshness"], b_idx), 1)
            else:
                metallic_events.append({"start": t0, "end": t1, "harshness": round(b_idx, 1)})

    return {
        "metallic_harshness_index": round(harsh_idx, 2),
        "vocoder_buzz_index": round(buzz_idx, 2),
        "metallic_peak_ratio_p85": round(p85_crest, 2),
    }, metallic_events


def compute_pitch_and_formant_profile(
    wav_16k: np.ndarray,
    sr: int = 16000,
) -> Tuple[Dict[str, Any], List[Dict[str, float]]]:
    """Extract F0 octave-jump glitches, LPC vowel formants (F1/F2/F3), and cross-gender coherence."""
    y = np.asarray(wav_16k, dtype=np.float32).reshape(-1)
    frame_len = 1024
    hop = 160  # 10 ms
    if len(y) < frame_len + hop * 4:
        return {
            "f0_median_hz": 0.0,
            "pitch_glitch_count": 0,
            "pitch_glitch_pct": 0.0,
            "f1_median_hz": 0.0,
            "f2_median_hz": 0.0,
            "f3_median_hz": 0.0,
            "chest_leak_pct": 0.0,
            "formant_f0_mismatch": 0.0,
            "formant_issue": "none",
            "formant_coherence_score": 5.0,
            "voice_register": "unknown",
        }, []

    f0 = librosa.yin(y, fmin=60.0, fmax=650.0, sr=sr, frame_length=frame_len, hop_length=hop)
    rms = librosa.feature.rms(y=y, frame_length=frame_len, hop_length=hop)[0]
    n = min(len(f0), len(rms))
    f0 = f0[:n]
    rms = rms[:n]
    rms_db = 20.0 * np.log10(rms + 1e-12)
    voiced = (rms_db > -36.0) & (f0 > 65.0) & (f0 < 620.0)
    voiced_idxs = np.flatnonzero(voiced)

    if len(voiced_idxs) < 6:
        return {
            "f0_median_hz": 0.0,
            "pitch_glitch_count": 0,
            "pitch_glitch_pct": 0.0,
            "f1_median_hz": 0.0,
            "f2_median_hz": 0.0,
            "f3_median_hz": 0.0,
            "chest_leak_pct": 0.0,
            "formant_f0_mismatch": 0.0,
            "formant_issue": "none",
            "formant_coherence_score": 5.0,
            "voice_register": "unknown",
        }, []

    vf0 = f0[voiced_idxs]
    f0_med = float(np.median(vf0))
    f0_p10 = float(np.percentile(vf0, 10))
    f0_p90 = float(np.percentile(vf0, 90))

    # 1. Octave-jump / sudden pitch crack detection (>= 9 semitones between close voiced frames)
    glitch_frames = 0
    pitch_events: List[Dict[str, float]] = []
    for k in range(1, len(voiced_idxs)):
        i_prev = int(voiced_idxs[k - 1])
        i_cur = int(voiced_idxs[k])
        if (i_cur - i_prev) <= 2:
            st_jump = abs(12.0 * np.log2(max(1e-3, float(f0[i_cur])) / max(1e-3, float(f0[i_prev]))))
            if st_jump >= 9.0:
                glitch_frames += 1
                t_sec = round(i_cur * hop / float(sr), 2)
                if pitch_events and t_sec - pitch_events[-1]["end"] <= 0.25:
                    pitch_events[-1]["end"] = round(t_sec + 0.05, 2)
                    pitch_events[-1]["jump_st"] = round(max(pitch_events[-1]["jump_st"], st_jump), 1)
                else:
                    pitch_events.append({
                        "start": max(0.0, round(t_sec - 0.05, 2)),
                        "end": round(t_sec + 0.05, 2),
                        "jump_st": round(st_jump, 1),
                        "f0_from": round(float(f0[i_prev]), 1),
                        "f0_to": round(float(f0[i_cur]), 1),
                    })

    pitch_glitch_pct = round(glitch_frames / max(1, len(voiced_idxs)) * 100.0, 2)
    pitch_glitch_count = len(pitch_events)

    # 2. LPC Formant Extraction on strong vowel frames (order=18 @ 16kHz -> 8 complex pole pairs)
    loud_cut = float(np.percentile(rms[voiced_idxs], 35))
    cand_idxs = [int(i) for i in voiced_idxs if rms[i] >= loud_cut and (i * hop + 512) <= len(y)]
    if len(cand_idxs) > 96:
        sel = np.linspace(0, len(cand_idxs) - 1, 96, dtype=int)
        cand_idxs = [cand_idxs[j] for j in sel]

    win_lpc = 512
    hann = np.hanning(win_lpc).astype(np.float64)
    f1_list: List[float] = []
    f2_list: List[float] = []
    f3_list: List[float] = []

    for idx in cand_idxs:
        st_s = idx * hop
        seg = y[st_s : st_s + win_lpc].astype(np.float64)
        if len(seg) < win_lpc:
            continue
        # Pre-emphasis + Hann window
        seg_pe = np.append(seg[0], seg[1:] - 0.97 * seg[:-1]) * hann
        if float(np.sum(seg_pe ** 2)) < 1e-8:
            continue
        try:
            a = librosa.lpc(seg_pe, order=18)
            roots = np.roots(a)
        except Exception:
            continue
        roots = roots[np.imag(roots) >= 0.01]
        if len(roots) == 0:
            continue
        ang = np.arctan2(np.imag(roots), np.real(roots))
        freqs_r = ang * (sr / (2.0 * np.pi))
        bw_r = -0.5 * (sr / (2.0 * np.pi)) * np.log(np.maximum(np.abs(roots), 1e-6))
        valid = (freqs_r >= 240.0) & (freqs_r <= 4200.0) & (bw_r < 480.0)
        cand_f = np.sort(freqs_r[valid])
        # Group into typical F1 [240..1000], F2 [850..2900], F3 [1850..4100]
        f1s = cand_f[(cand_f >= 240.0) & (cand_f <= 1000.0)]
        f2s = cand_f[(cand_f >= 850.0) & (cand_f <= 2900.0)]
        f3s = cand_f[(cand_f >= 1850.0) & (cand_f <= 4100.0)]
        if len(f1s):
            f1_v = float(f1s[0])
            f1_list.append(f1_v)
            f2_gt = f2s[f2s > f1_v + 250.0]
            if len(f2_gt):
                f2_v = float(f2_gt[0])
                f2_list.append(f2_v)
                f3_gt = f3s[f3s > f2_v + 350.0]
                if len(f3_gt):
                    f3_list.append(float(f3_gt[0]))

    f1_med = float(np.median(f1_list)) if f1_list else 480.0
    f2_med = float(np.median(f2_list)) if f2_list else 1500.0
    f3_med = float(np.median(f3_list)) if f3_list else 2550.0

    # 3. Chest leak energy (80-170 Hz relative to 80-3500 Hz on active voiced speech)
    S_mag = np.abs(librosa.stft(y, n_fft=1024, hop_length=hop)) ** 2
    n_st = min(S_mag.shape[1], len(voiced))
    S_v = S_mag[:, voiced_idxs[voiced_idxs < n_st]]
    freqs_stft = librosa.fft_frequencies(sr=sr, n_fft=1024)
    chest_mask = (freqs_stft >= 80.0) & (freqs_stft <= 170.0)
    speech_mask = (freqs_stft >= 80.0) & (freqs_stft <= 3500.0)
    chest_leak_pct = float(np.sum(S_v[chest_mask, :]) / (float(np.sum(S_v[speech_mask, :])) + 1e-12) * 100.0)

    # 4. Vocal-tract vs F0 coherence check
    vt_index = (f1_med / 520.0 + f2_med / 1550.0) / 2.0
    f0_t = float(np.clip((f0_med - 115.0) / 120.0, 0.0, 1.0))
    vt_expected = 0.96 + f0_t * 0.22
    mismatch = float(vt_index - vt_expected)

    formant_issue = "none"
    if f0_med >= 180.0 and mismatch < -0.11:
        formant_issue = "pitch_only_shift"
    elif f0_med >= 185.0 and chest_leak_pct > 20.0:
        formant_issue = "male_chest_leak"
    elif mismatch > 0.20:
        formant_issue = "formant_over_shifted"

    coherence = float(np.clip(5.0 - max(0.0, abs(mismatch) - 0.06) * 12.0 - max(0.0, pitch_glitch_pct - 1.0) * 0.25, 1.0, 5.0))
    if f0_med < 155.0:
        reg = "male_low"
    elif f0_med < 190.0:
        reg = "neutral_mid"
    elif f0_med < 280.0:
        reg = "female_high"
    else:
        reg = "character_extreme"

    return {
        "f0_median_hz": round(f0_med, 1),
        "f0_p10_hz": round(f0_p10, 1),
        "f0_p90_hz": round(f0_p90, 1),
        "pitch_glitch_count": int(pitch_glitch_count),
        "pitch_glitch_pct": pitch_glitch_pct,
        "f1_median_hz": round(f1_med, 1),
        "f2_median_hz": round(f2_med, 1),
        "f3_median_hz": round(f3_med, 1),
        "chest_leak_pct": round(chest_leak_pct, 2),
        "formant_f0_mismatch": round(mismatch, 3),
        "formant_issue": formant_issue,
        "formant_coherence_score": round(coherence, 3),
        "voice_register": reg,
    }, pitch_events


def compute_streaming_glitch_profile(
    wav_16k: np.ndarray,
    sr: int = 16000,
) -> Tuple[Dict[str, Any], List[Dict[str, float]]]:
    """Detect streaming chunk-boundary clicks/pops and abrupt VAD onset/tail truncation."""
    y = np.asarray(wav_16k, dtype=np.float32).reshape(-1)
    if len(y) < int(0.4 * sr):
        return {
            "chunk_click_count": 0,
            "chunk_click_rate_per_min": 0.0,
            "vad_onset_clip_risk": False,
            "vad_tail_clip_risk": False,
        }, []

    # High-pass > 3.5 kHz isolates crisp impulsive phase clicks from natural voiced speech vowels
    sos_hp = sps.butter(4, 3500.0, btype="highpass", fs=sr, output="sos")
    y_hp = sps.sosfiltfilt(sos_hp, y.astype(np.float64))

    hop2 = max(1, int(0.002 * sr))  # 2ms resolution
    n_f = len(y_hp) // hop2
    click_events: List[Dict[str, float]] = []
    if n_f >= 25:
        frames = y_hp[: n_f * hop2].reshape(n_f, hop2)
        rms2 = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
        # Running local median over +-20ms (21 bins) excluding center
        win_m = 21
        pad_m = win_m // 2
        padded = np.pad(rms2, (pad_m, pad_m), mode="edge")
        med_local = np.array([np.median(padded[i : i + win_m]) for i in range(n_f)], dtype=np.float64)

        spike_mask = rms2 > np.maximum(med_local * 9.5, 0.085)
        # Keep only narrow impulsive discontinuities (<= 3 bins = 6ms); sustained typing bursts or fricatives are filtered out
        idx = 0
        while idx < n_f:
            if not spike_mask[idx]:
                idx += 1
                continue
            ed = idx
            while ed < n_f and spike_mask[ed]:
                ed += 1
            width = ed - idx
            if width <= 3:
                peak_val = float(np.max(rms2[idx:ed]))
                base_val = max(1e-5, float(med_local[idx]))
                ratio_db = round(20.0 * np.log10(peak_val / base_val), 1)
                t_sec = round(idx * 0.002, 2)
                if click_events and t_sec - click_events[-1]["end"] <= 0.20:
                    click_events[-1]["end"] = round(t_sec + 0.03, 2)
                    click_events[-1]["peak_ratio_db"] = max(click_events[-1]["peak_ratio_db"], ratio_db)
                else:
                    click_events.append({
                        "start": max(0.0, round(t_sec - 0.02, 2)),
                        "end": round(t_sec + 0.03, 2),
                        "peak_ratio_db": ratio_db,
                    })
            idx = ed

    dur_min = max(1.0 / 60.0, len(y) / float(sr) / 60.0)
    click_count = len(click_events)

    # VAD abrupt onset/tail truncation check (10ms energy step > 24 dB into loud speech)
    hop10 = max(1, int(0.010 * sr))
    n10 = len(y) // hop10
    vad_onset_risk = False
    vad_tail_risk = False
    if n10 >= 12:
        r10 = np.sqrt(np.mean(y[: n10 * hop10].reshape(n10, hop10) ** 2, axis=1) + 1e-12)
        db10 = 20.0 * np.log10(r10 + 1e-12)
        act_bins = np.flatnonzero(db10 > -32.0)
        if len(act_bins) >= 4:
            first_i = int(act_bins[0])
            last_i = int(act_bins[-1])
            if first_i >= 2:
                rise = float(db10[first_i] - np.mean(db10[max(0, first_i - 2) : first_i]))
                if rise >= 24.0 and db10[first_i] >= -18.0:
                    vad_onset_risk = True
            if last_i + 2 < n10:
                drop = float(db10[last_i] - np.mean(db10[last_i + 1 : min(n10, last_i + 3)]))
                if drop >= 24.0 and db10[last_i] >= -18.0:
                    vad_tail_risk = True

    return {
        "chunk_click_count": int(click_count),
        "chunk_click_rate_per_min": round(click_count / dur_min, 2),
        "vad_onset_clip_risk": bool(vad_onset_risk),
        "vad_tail_clip_risk": bool(vad_tail_risk),
    }, click_events


def compute_noise_hallucination_metrics(
    wav_16k: np.ndarray,
    sr: int = 16000,
) -> Dict[str, float]:
    """Detect false-triggered pseudo-speech / vocal hallucination on noise-only (S8) VC outputs.

    Uses frame RMS (> -40 dBFS) + unbiased normalized autocorrelation periodicity (80-450 Hz)
    + speech-band energy concentration (80-3500 Hz) + >= 30ms run-length persistence so pure silence,
    broadband fan hum, and transient mechanical keyboard clicks do not false-trigger.
    """
    y = np.asarray(wav_16k, dtype=np.float32).reshape(-1)
    win = 512   # 32 ms @ 16 kHz
    hop = 160   # 10 ms @ 16 kHz
    if len(y) < win:
        return {
            "hallucination_voiced_pct": 0.0,
            "false_trigger_sec": 0.0,
            "false_trigger_peak_db": -90.0,
        }

    frames = librosa.util.frame(y, frame_length=win, hop_length=hop).T.astype(np.float64)  # (n_f, win)
    n_f = frames.shape[0]
    if n_f == 0:
        return {
            "hallucination_voiced_pct": 0.0,
            "false_trigger_sec": 0.0,
            "false_trigger_peak_db": -90.0,
        }

    rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
    rms_db = 20.0 * np.log10(rms + 1e-12)
    peak_db = 20.0 * np.log10(np.max(np.abs(frames), axis=1) + 1e-12)

    active_idx = np.flatnonzero(rms_db > -40.0)
    if len(active_idx) == 0:
        return {
            "hallucination_voiced_pct": 0.0,
            "false_trigger_sec": 0.0,
            "false_trigger_peak_db": -90.0,
        }

    lag_min = max(8, int(sr / 450.0))   # ~35 samples (450 Hz)
    lag_max = min(win - 64, int(sr / 80.0))  # ~200 samples (80 Hz)
    n_fft_acf = 1024
    hann = np.hanning(win).astype(np.float64)
    freqs_sp = np.fft.rfftfreq(win, d=1.0 / float(sr))
    sp_mask = (freqs_sp >= 80.0) & (freqs_sp <= 3500.0)

    cand_frames = frames[active_idx]
    cand_dc = cand_frames - np.mean(cand_frames, axis=1, keepdims=True)

    # Exact unbiased normalized autocorrelation across lags [lag_min, lag_max] via FFT + prefix energies
    spec_acf = np.fft.rfft(cand_dc, n=n_fft_acf, axis=1)
    acf_full = np.fft.irfft(spec_acf * np.conj(spec_acf), n=n_fft_acf, axis=1)[:, : lag_max + 1]
    sq = cand_dc ** 2
    csum = np.concatenate([np.zeros((len(active_idx), 1), dtype=np.float64), np.cumsum(sq, axis=1)], axis=1)
    tot_e = csum[:, -1:]
    lags = np.arange(lag_min, lag_max + 1)
    e_prefix = csum[:, win - lags]
    e_suffix = tot_e - csum[:, lags]
    denom = np.sqrt(np.maximum(e_prefix * e_suffix, 1e-18))
    nacf_band = acf_full[:, lag_min : lag_max + 1] / denom
    max_nacf = np.max(nacf_band, axis=1)

    # Speech-band energy ratio (80-3500 Hz)
    pow_sp = np.abs(np.fft.rfft(cand_dc * hann[None, :], n=win, axis=1)) ** 2
    sp_ratio = np.sum(pow_sp[:, sp_mask], axis=1) / (np.sum(pow_sp, axis=1) + 1e-12)

    raw_voiced = np.zeros(n_f, dtype=bool)
    raw_voiced[active_idx] = (max_nacf >= 0.55) & (sp_ratio >= 0.45)

    # Keep only persistent voiced runs >= 3 consecutive frames (>= 30 ms) to ignore transient clicks
    voiced_mask = np.zeros(n_f, dtype=bool)
    i = 0
    while i < n_f:
        if not raw_voiced[i]:
            i += 1
            continue
        j = i
        while j < n_f and raw_voiced[j]:
            j += 1
        if (j - i) >= 3:
            voiced_mask[i:j] = True
        i = j

    n_voiced = int(np.sum(voiced_mask))
    if n_voiced == 0:
        return {
            "hallucination_voiced_pct": 0.0,
            "false_trigger_sec": 0.0,
            "false_trigger_peak_db": -90.0,
        }

    return {
        "hallucination_voiced_pct": round(100.0 * n_voiced / float(n_f), 2),
        "false_trigger_sec": round(n_voiced * hop / float(sr), 3),
        "false_trigger_peak_db": round(float(np.max(peak_db[voiced_mask])), 2),
    }
