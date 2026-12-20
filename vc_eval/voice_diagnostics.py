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
    """Detect metallic comb-filter harshness, ringing, electronic vocoder buzz, and chunk pumping."""
    y = np.nan_to_num(np.asarray(wav_16k, dtype=np.float32).reshape(-1), nan=0.0, posinf=1.0, neginf=-1.0)
    if len(y) < 1024 or sr < 1000:
        return {
            "metallic_harshness_index": 0.0,
            "vocoder_buzz_index": 0.0,
            "chunk_pumping_index": 0.0,
            "metallic_peak_ratio_p85": 0.0,
        }, []

    n_fft = 1024
    hop = 256  # 16 ms
    S = np.abs(librosa.stft(y, n_fft=n_fft, hop_length=hop))
    power = S ** 2
    freqs = librosa.fft_frequencies(sr=sr, n_fft=n_fft)

    frame_rms = np.sqrt(np.mean(power, axis=0) + 1e-12)
    voiced_mask = frame_rms > max(float(np.percentile(frame_rms, 30)) * 0.8, 1e-5)
    if int(np.sum(voiced_mask)) < 4:
        return {
            "metallic_harshness_index": 0.0,
            "vocoder_buzz_index": 0.0,
            "chunk_pumping_index": 0.0,
            "metallic_peak_ratio_p85": 0.0,
        }, []

    hi_mask = (freqs >= 1400.0) & (freqs <= 6500.0)
    mid_mask = (freqs >= 300.0) & (freqs < 1400.0)
    hi_pow = power[hi_mask, :]
    mid_pow = power[mid_mask, :]
    hi_freqs = freqs[hi_mask]

    # 1. Peak-dominance concentration in 1.4-6.5 kHz: catches both 1.4-2.4kHz vocoder ringing & 2.4-6.5kHz comb whistling
    hi_sum = np.sum(hi_pow, axis=0) + 1e-12
    mid_sum = np.sum(mid_pow, axis=0) + 1e-12
    pk_idx = np.argmax(hi_pow, axis=0)
    peak_dom = np.max(hi_pow, axis=0) / hi_sum
    hi_to_mid = hi_sum / mid_sum
    active_hi_mask = voiced_mask & (hi_to_mid >= 0.03)

    # Spectral flux jitter in 1.4-6.5 kHz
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
    p85_crest = float(p85_dom * float(np.sum(hi_mask)))

    # Soprano / high-pitch discrete harmonic attenuation: avoid misclassifying clean k*F0 harmonics (>280Hz) as metallic
    harmonic_attenuation = 1.0
    try:
        f0_est = librosa.yin(y, fmin=70.0, fmax=650.0, sr=sr, frame_length=1024, hop_length=hop)
        vf0 = f0_est[: len(voiced_mask)][voiced_mask]
        if len(vf0) >= 4:
            f0_med = float(np.median(vf0))
            if f0_med >= 280.0:
                dom_pk_f = float(np.median(hi_freqs[pk_idx[eval_mask]]))
                k_harm = max(1.0, round(dom_pk_f / f0_med))
                if abs(dom_pk_f - k_harm * f0_med) <= 35.0 and mean_flux < 0.22:
                    harmonic_attenuation = 0.55
    except Exception:
        pass

    dom_score = np.clip((p85_dom - 0.14) / 0.28, 0.0, 1.0)
    flux_score = np.clip((mean_flux - 0.14) / 0.16, 0.0, 1.0)
    hf_dominance = np.clip((p85_ratio - 0.35) / 0.85, 0.0, 1.0)
    harsh_idx = float(
        np.clip(
            harmonic_attenuation * (0.55 * dom_score + 0.25 * flux_score + 0.20 * hf_dominance) * 100.0,
            0.0,
            100.0,
        )
    )

    # 2. Electronic ring-mod / AM buzz modulation (35-105 Hz) & streaming chunk pumping (8-35 Hz)
    # Anti-aliased envelope extraction (120 Hz lowpass BEFORE 500 Hz decimation) prevents 130-350 Hz
    # natural vocal harmonics from aliasing into 35-105 Hz, and per-segment analysis avoids stitching pauses.
    buzz_idx = 0.0
    pumping_idx = 0.0
    env = np.sqrt(np.mean(power[(freqs >= 250.0) & (freqs <= 4500.0), :], axis=0) + 1e-12)
    env_active = env[voiced_mask]
    if len(env_active) >= 24:
        # Notch genuine low male F0 (65-125 Hz) ONLY when actual acoustic energy exists at F0
        # so high-F0 female speech with 55-90 Hz AM buzz never gets self-notched.
        f0_notch: float | None = None
        try:
            f0_e = librosa.yin(y, fmin=65.0, fmax=450.0, sr=sr, frame_length=1024, hop_length=hop)
            m_n = min(len(f0_e), len(voiced_mask), power.shape[1])
            vm = voiced_mask[:m_n]
            if int(np.sum(vm)) >= 4:
                f0_c = float(np.median(f0_e[:m_n][vm]))
                if 65.0 <= f0_c <= 125.0:
                    f0_band = (freqs >= max(50.0, f0_c - 18.0)) & (freqs <= f0_c + 18.0)
                    ref_band = (freqs >= 50.0) & (freqs <= 1500.0)
                    e_f0 = float(np.sum(power[f0_band, :m_n][:, vm]))
                    e_ref = float(np.sum(power[ref_band, :m_n][:, vm])) + 1e-12
                    if (e_f0 / e_ref) >= 0.08:
                        f0_notch = f0_c
        except Exception:
            f0_notch = None

        nyq = 0.5 * float(sr)
        lp_hz = min(120.0, nyq * 0.85)
        sos_lp = sps.butter(4, lp_hz, btype="lowpass", fs=sr, output="sos")
        step = max(1, int(round(0.002 * sr)))  # ~500 Hz envelope sampling rate
        fs_e = sr / float(step)
        sm_k = max(3, int(round(0.040 * fs_e)))
        sm_kernel = np.ones(sm_k, dtype=np.float64) / float(sm_k)
        trim_bins = int(round(0.025 * fs_e))
        min_run = int(round(0.160 * fs_e))

        def _band_mod_scores(lo_hz: float, hi_hz: float) -> Tuple[float, float, float]:
            eff_hi = min(float(hi_hz), nyq * 0.94)
            if eff_hi <= float(lo_hz) + 50.0 or len(y) <= 32:
                return 0.0, 0.0, 0.0
            sos_bp = sps.butter(4, [float(lo_hz), eff_hi], btype="bandpass", fs=sr, output="sos")
            y_bp = sps.sosfiltfilt(sos_bp, y.astype(np.float64))
            band_energy = float(np.mean(y_bp ** 2))
            env_full = np.maximum(0.0, sps.sosfiltfilt(sos_lp, np.abs(y_bp)))
            e2 = env_full[::step]
            n2 = len(e2)
            if n2 < 64:
                return 0.0, 0.0, band_energy
            e_smooth = np.convolve(e2, sm_kernel, mode="same")
            p90 = float(np.percentile(e_smooth, 90))
            if p90 < 1e-4:
                return 0.0, 0.0, band_energy
            act_mask = e_smooth >= max(p90 * 0.22, 1e-5)

            segs: List[np.ndarray] = []
            i_run = 0
            while i_run < n2:
                if not act_mask[i_run]:
                    i_run += 1
                    continue
                j_run = i_run
                while j_run < n2 and act_mask[j_run]:
                    j_run += 1
                if (j_run - i_run) >= min_run:
                    s0 = i_run + trim_bins
                    s1 = j_run - trim_bins
                    if (s1 - s0) >= 48:
                        segs.append(e2[s0:s1])
                i_run = j_run

            if not segs:
                return 0.0, 0.0, band_energy

            b_acc = 0.0
            p_acc = 0.0
            w_acc = 0.0
            for seg in segs:
                mu = float(np.mean(seg))
                if mu < 1e-5:
                    continue
                seg_det = sps.detrend((seg - mu) / mu, type="linear")
                seg_len = len(seg_det)
                win_h = np.hanning(seg_len)
                win_pow = float(np.sum(win_h ** 2)) + 1e-12
                psd = (np.abs(np.fft.rfft(seg_det * win_h)) ** 2) / (float(seg_len) * win_pow)
                if len(psd) > 2:
                    if seg_len % 2 == 0:
                        psd[1:-1] *= 2.0
                    else:
                        psd[1:] *= 2.0
                f_e = np.fft.rfftfreq(seg_len, d=1.0 / fs_e)

                # Exclude genuine low male glottal F0 beat from both numerator and total-modulation
                # denominator so deep male voices (65-125 Hz) remain sensitive to 8-35 Hz chunk pumping
                # and 35-105 Hz buzz while absolute depth gates (m_buzz/m_pump) prevent noise blow-up.
                psd_clean = psd.copy()
                if f0_notch is not None:
                    notch_w = max(10.0, min(14.0, 0.13 * f0_notch))
                    psd_clean[np.abs(f_e - f0_notch) <= notch_w] = 0.0

                p_buzz = float(np.sum(psd_clean[(f_e >= 35.0) & (f_e <= 105.0)]))
                p_pump = float(np.sum(psd_clean[(f_e >= 8.0) & (f_e < 35.0)]))
                p_tot = float(np.sum(psd_clean[(f_e >= 2.0) & (f_e <= 120.0)])) + 1e-12

                m_buzz = float(np.sqrt(max(0.0, 2.0 * p_buzz)))
                m_pump = float(np.sqrt(max(0.0, 2.0 * p_pump)))
                r_buzz = p_buzz / p_tot
                r_pump = p_pump / p_tot

                seg_buzz = float(np.clip((m_buzz - 0.12) / 0.36, 0.0, 1.0)) * float(np.clip((r_buzz - 0.12) / 0.32, 0.0, 1.0)) * 100.0
                seg_pump = float(np.clip((m_pump - 0.18) / 0.38, 0.0, 1.0)) * float(np.clip((r_pump - 0.18) / 0.34, 0.0, 1.0)) * 100.0
                w_seg = float(seg_len)
                b_acc += w_seg * seg_buzz
                p_acc += w_seg * seg_pump
                w_acc += w_seg

            if w_acc <= 0.0:
                return 0.0, 0.0, band_energy
            return b_acc / w_acc, p_acc / w_acc, band_energy

        b_full, p_full, e_full = _band_mod_scores(220.0, 4500.0)
        b_mid, p_mid, e_mid = _band_mod_scores(220.0, 1800.0)
        use_mid = e_mid >= e_full * 0.08
        buzz_idx = float(np.clip(max(b_full, b_mid if use_mid else 0.0), 0.0, 100.0))
        pumping_idx = float(np.clip(max(p_full, p_mid if use_mid else 0.0), 0.0, 100.0))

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
                harmonic_attenuation
                * (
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
        "chunk_pumping_index": round(pumping_idx, 2),
        "metallic_peak_ratio_p85": round(p85_crest, 2),
    }, metallic_events


def compute_pitch_and_formant_profile(
    wav_16k: np.ndarray,
    sr: int = 16000,
) -> Tuple[Dict[str, Any], List[Dict[str, float]]]:
    """Extract F0 octave-jump glitches, LPC vowel formants (F1/F2/F3), and cross-gender coherence."""
    y = np.nan_to_num(np.asarray(wav_16k, dtype=np.float32).reshape(-1), nan=0.0, posinf=1.0, neginf=-1.0)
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
    # Relative dynamic loudness gate captures quiet S5 whisper/ASMR while avoiding dead silence
    active_p75 = float(np.percentile(rms_db, 75)) if len(rms_db) else -40.0
    voiced_thr_db = max(-56.0, min(-26.0, active_p75 - 22.0))
    voiced = (rms_db > voiced_thr_db) & (f0 > 65.0) & (f0 < 620.0)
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

    # 2. F0-adaptive LPC Formant Extraction (order=12 for high female F0>230Hz prevents pole locking to F0)
    lpc_order = 12 if f0_med > 230.0 else 18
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
        seg_pe = np.append(seg[0], seg[1:] - 0.97 * seg[:-1]) * hann
        if float(np.sum(seg_pe ** 2)) < 1e-8:
            continue
        try:
            a = librosa.lpc(seg_pe, order=lpc_order)
            roots = np.roots(a)
        except Exception:
            continue
        roots = roots[np.imag(roots) >= 0.01]
        if len(roots) == 0:
            continue
        ang = np.arctan2(np.imag(roots), np.real(roots))
        freqs_r = ang * (sr / (2.0 * np.pi))
        bw_r = -0.5 * (sr / (2.0 * np.pi)) * np.log(np.maximum(np.abs(roots), 1e-6))
        valid = (freqs_r >= max(240.0, f0_med * 0.95)) & (freqs_r <= 4200.0) & (bw_r < 480.0)
        cand_f = np.sort(freqs_r[valid])
        # Group into typical F1 [240..1000], F2 [620..2900] (covers back vowels /u,o/), F3 [1850..4100]
        f1s = cand_f[(cand_f >= 240.0) & (cand_f <= 1000.0)]
        f2s = cand_f[(cand_f >= 620.0) & (cand_f <= 2900.0)]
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

    # 3. Sub-harmonic Chest leak energy: strictly below 0.78 * f0_p10 (never confuses natural female trailing low intonation)
    S_mag = np.abs(librosa.stft(y, n_fft=1024, hop_length=hop)) ** 2
    n_st = min(S_mag.shape[1], len(voiced))
    S_v = S_mag[:, voiced_idxs[voiced_idxs < n_st]]
    freqs_stft = librosa.fft_frequencies(sr=sr, n_fft=1024)
    chest_hi = min(170.0, max(95.0, f0_p10 * 0.78))
    chest_mask = (freqs_stft >= 70.0) & (freqs_stft <= chest_hi)
    speech_mask = (freqs_stft >= 70.0) & (freqs_stft <= 3500.0)
    chest_leak_pct = float(np.sum(S_v[chest_mask, :]) / (float(np.sum(S_v[speech_mask, :])) + 1e-12) * 100.0) if np.any(chest_mask) else 0.0

    # 4. Log-VTL Vocal-tract (F1 + F2 + 1.5*F3) vs F0 coherence check & symmetric F2M guard
    vt_index = float(
        np.exp(
            (np.log(max(f1_med, 120.0) / 520.0) + np.log(max(f2_med, 400.0) / 1550.0) + 1.5 * np.log(max(f3_med, 1200.0) / 2550.0))
            / 3.5
        )
    )
    f0_t = float(np.clip((f0_med - 115.0) / 120.0, 0.0, 1.0))
    vt_expected = 0.96 + f0_t * 0.22
    mismatch = float(vt_index - vt_expected)

    formant_issue = "none"
    if f0_med >= 180.0 and mismatch < -0.11:
        formant_issue = "pitch_only_shift"
    elif f0_med >= 185.0 and chest_leak_pct > 18.0:
        formant_issue = "male_chest_leak"
    elif mismatch > 0.13:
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
    *, click_ratio: float = 9.5,
) -> Tuple[Dict[str, Any], List[Dict[str, float]]]:
    """Detect streaming chunk-boundary clicks/pops and abrupt VAD onset/tail truncation."""
    y = np.nan_to_num(np.asarray(wav_16k, dtype=np.float32).reshape(-1), nan=0.0, posinf=1.0, neginf=-1.0)
    if len(y) < max(64, int(0.4 * sr)) or sr < 1000:
        return {
            "chunk_click_count": 0,
            "chunk_click_rate_per_min": 0.0,
            "vad_onset_clip_risk": False,
            "vad_tail_clip_risk": False,
        }, []

    # High-pass > 3.5 kHz (clamped safely below Nyquist for narrowband clips) isolates crisp impulsive phase clicks
    hp_hz = min(3500.0, float(sr) * 0.46)
    sos_hp = sps.butter(4, hp_hz, btype="highpass", fs=sr, output="sos")
    y_hp = sps.sosfiltfilt(sos_hp, y.astype(np.float64))

    hop2 = max(1, int(0.002 * sr))  # 2ms resolution
    n_f = len(y_hp) // hop2
    click_events: List[Dict[str, float]] = []
    if n_f >= 25:
        frames = y_hp[: n_f * hop2].reshape(n_f, hop2)
        rms2 = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
        # Running local median over +-20ms (21 bins) in C via scipy.ndimage.median_filter
        from scipy.ndimage import median_filter

        win_m = 21
        med_local = median_filter(rms2, size=win_m, mode="nearest").astype(np.float64, copy=False)

        active_rms_hp = float(np.percentile(rms2, 80)) if len(rms2) else 0.01
        abs_floor = max(0.015, min(0.085, active_rms_hp * 2.2))
        spike_mask = rms2 > np.maximum(med_local * click_ratio, abs_floor)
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
        act_thr_10 = max(-48.0, min(-28.0, float(np.percentile(db10, 75)) - 20.0))
        act_bins = np.flatnonzero(db10 > act_thr_10)
        if len(act_bins) >= 4:
            first_i = int(act_bins[0])
            last_i = int(act_bins[-1])
            if first_i >= 2:
                rise = float(db10[first_i] - np.mean(db10[max(0, first_i - 2) : first_i]))
                if rise >= 24.0 and db10[first_i] >= act_thr_10 + 12.0:
                    vad_onset_risk = True
            if last_i + 2 < n10:
                drop = float(db10[last_i] - np.mean(db10[last_i + 1 : min(n10, last_i + 3)]))
                if drop >= 24.0 and db10[last_i] >= act_thr_10 + 12.0:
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
    y = np.nan_to_num(np.asarray(wav_16k, dtype=np.float32).reshape(-1), nan=0.0, posinf=1.0, neginf=-1.0)
    win = 512   # 32 ms @ 16 kHz
    hop = 160   # 10 ms @ 16 kHz
    if len(y) < win or sr < 1000:
        return {
            "hallucination_voiced_pct": 0.0,
            "false_trigger_sec": 0.0,
            "false_trigger_peak_db": -90.0,
        }

    # Zero-copy strided frame view + chunked FFT keeps peak RAM < 25 MB even on 30-min+ clips
    frames_view = librosa.util.frame(y, frame_length=win, hop_length=hop).T  # (n_f, win) float32 view
    n_f = frames_view.shape[0]
    if n_f == 0:
        return {
            "hallucination_voiced_pct": 0.0,
            "false_trigger_sec": 0.0,
            "false_trigger_peak_db": -90.0,
        }

    rms = np.empty(n_f, dtype=np.float64)
    peak_abs = np.empty(n_f, dtype=np.float64)
    chunk_p1 = 2048
    for c0 in range(0, n_f, chunk_p1):
        c1 = min(n_f, c0 + chunk_p1)
        f_blk = frames_view[c0:c1].astype(np.float64)
        rms[c0:c1] = np.sqrt(np.mean(f_blk ** 2, axis=1) + 1e-12)
        peak_abs[c0:c1] = np.max(np.abs(f_blk), axis=1)
    rms_db = 20.0 * np.log10(rms + 1e-12)
    peak_db = 20.0 * np.log10(peak_abs + 1e-12)

    active_idx = np.flatnonzero(rms_db > -48.0)
    n_act = int(len(active_idx))
    if n_act == 0:
        return {
            "hallucination_voiced_pct": 0.0,
            "false_trigger_sec": 0.0,
            "false_trigger_peak_db": -90.0,
        }

    lag_min = max(8, int(sr / 450.0))   # ~35 samples (450 Hz)
    lag_max = min(win - 64, int(sr / 80.0))  # ~200 samples (80 Hz)
    if lag_max < lag_min:
        return {
            "hallucination_voiced_pct": 0.0,
            "false_trigger_sec": 0.0,
            "false_trigger_peak_db": -90.0,
        }
    n_fft_acf = 1024
    hann = np.hanning(win).astype(np.float64)
    freqs_sp = np.fft.rfftfreq(win, d=1.0 / float(sr))
    sp_mask = (freqs_sp >= 80.0) & (freqs_sp <= 3500.0)
    formant_mod_mask = (freqs_sp >= 280.0) & (freqs_sp <= 3200.0)
    lags = np.arange(lag_min, lag_max + 1)

    max_nacf = np.empty(n_act, dtype=np.float64)
    sp_ratio = np.empty(n_act, dtype=np.float64)
    fmt_ratio = np.empty(n_act, dtype=np.float64)
    flux_cand = np.zeros(n_act, dtype=np.float64)

    prev_norm_vec: np.ndarray | None = None
    prev_act_idx: int = -1
    chunk_p2 = 1024
    for a0 in range(0, n_act, chunk_p2):
        a1 = min(n_act, a0 + chunk_p2)
        idx_blk = active_idx[a0:a1]
        cand_frames = frames_view[idx_blk].astype(np.float64)
        cand_dc = cand_frames - np.mean(cand_frames, axis=1, keepdims=True)

        # Exact unbiased normalized autocorrelation across lags [lag_min, lag_max] via FFT + prefix energies
        spec_acf = np.fft.rfft(cand_dc, n=n_fft_acf, axis=1)
        acf_full = np.fft.irfft(spec_acf * np.conj(spec_acf), n=n_fft_acf, axis=1)[:, : lag_max + 1]
        sq = cand_dc ** 2
        csum = np.concatenate([np.zeros((a1 - a0, 1), dtype=np.float64), np.cumsum(sq, axis=1)], axis=1)
        tot_e = csum[:, -1:]
        e_prefix = csum[:, win - lags]
        e_suffix = tot_e - csum[:, lags]
        denom = np.sqrt(np.maximum(e_prefix * e_suffix, 1e-18))
        max_nacf[a0:a1] = np.max(acf_full[:, lag_min : lag_max + 1] / denom, axis=1)

        # Speech-band energy ratio (80-3500 Hz) + normalized spectral flux
        pow_sp = np.abs(np.fft.rfft(cand_dc * hann[None, :], n=win, axis=1)) ** 2
        tot_pow = np.sum(pow_sp, axis=1) + 1e-12
        sp_ratio[a0:a1] = np.sum(pow_sp[:, sp_mask], axis=1) / tot_pow
        fmt_ratio[a0:a1] = np.sum(pow_sp[:, formant_mod_mask], axis=1) / tot_pow

        # Detect stationary fan/AC hum (extremely stable spectrum across adjacent frames) vs dynamic voice/breathy babble
        mag_sp = np.sqrt(pow_sp)
        norm_spec = mag_sp / (np.linalg.norm(mag_sp, axis=1, keepdims=True) + 1e-9)
        if prev_norm_vec is not None:
            gap0 = int(idx_blk[0]) - prev_act_idx
            flux_cand[a0] = float(np.linalg.norm(norm_spec[0] - prev_norm_vec)) if gap0 <= 2 else 0.25
        if (a1 - a0) > 1:
            adj_diff = np.linalg.norm(np.diff(norm_spec, axis=0), axis=1)
            flux_cand[a0 + 1 : a1] = np.where(np.diff(idx_blk) <= 2, adj_diff, 0.25)
        prev_norm_vec = norm_spec[-1].copy()
        prev_act_idx = int(idx_blk[-1])

    cand_db = rms_db[active_idx]
    cand_rms = rms[active_idx]
    cand_peak = peak_abs[active_idx]
    cand_crest = cand_peak / (cand_rms + 1e-9)
    # Loud voiced speech hallucination OR sustained dynamic whispery/breathy babble (-48..-40 dBFS)
    # Guard against transient mechanical keyboard keyclicks via crest factor (< 4.2) & higher formant ratio (>= 0.78)
    voiced_strong = (cand_db > -40.0) & (max_nacf >= 0.55) & (sp_ratio >= 0.45) & (flux_cand >= 0.03)
    breathy_babble = (cand_db > -48.0) & (cand_crest < 4.2) & (fmt_ratio >= 0.78) & (flux_cand >= 0.14) & (max_nacf >= 0.35)

    raw_voiced = np.zeros(n_f, dtype=bool)
    raw_voiced[active_idx] = voiced_strong
    raw_breathy = np.zeros(n_f, dtype=bool)
    raw_breathy[active_idx] = breathy_babble

    # Keep persistent voiced runs >= 4 frames (40 ms) and breathy babble runs >= 10 frames (100 ms)
    voiced_mask = np.zeros(n_f, dtype=bool)
    for mask_src, min_run in ((raw_voiced, 4), (raw_breathy, 10)):
        i = 0
        while i < n_f:
            if not mask_src[i]:
                i += 1
                continue
            j = i
            while j < n_f and mask_src[j]:
                j += 1
            if (j - i) >= min_run:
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
