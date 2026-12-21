"""Controlled 6-defect waveform probe regression gate (pure DSP + production compute_scores).

Kept strictly independent from `vc_eval/rank_audit.py` (12/12 feature-dict contract) and
100% torchless so CI gates & static exports stay lightweight and instant.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import yaml
from scipy import signal as sps

from .audio_io import AudioData, compute_dsp_stats, resample_deterministic
from .diagnostics_ai import compute_spectral_profile, compute_vocal_clarity_profile
from .scoring import SampleEvalResult, compute_scores
from .voice_diagnostics import (
    compute_metallic_vocoder_profile,
    compute_noise_hallucination_metrics,
    compute_pitch_and_formant_profile,
    compute_streaming_glitch_profile,
)

ROOT_DIR = Path(__file__).resolve().parent.parent

DEFECT_CATALOG: Tuple[Dict[str, str], ...] = (
    {
        "key": "metallic_comb",
        "label_zh": "金属梳状滤波",
        "label_en": "Metallic Comb Filter",
        "primary_metric": "metallic_harshness_index",
    },
    {
        "key": "vocoder_buzz",
        "label_zh": "声码器电音嗡鸣",
        "label_en": "Vocoder Buzz",
        "primary_metric": "vocoder_buzz_index",
    },
    {
        "key": "chunk_stutter",
        "label_zh": "流式分块抽搐/咔嗒",
        "label_en": "Streaming Chunk Stutter & Clicks",
        "primary_metric": "chunk_pumping_index",
    },
    {
        "key": "narrowband_muffle",
        "label_zh": "窄带截断发闷",
        "label_en": "Narrowband Bandwidth Muffle",
        "primary_metric": "effective_bw98_hz",
    },
    {
        "key": "hard_clipping",
        "label_zh": "数字硬削波爆麦",
        "label_en": "Digital Hard Clipping",
        "primary_metric": "clip_pct",
    },
    {
        "key": "intra_sentence_pause",
        "label_zh": "句内突兀断句/硬切",
        "label_en": "Abrupt Intra-Sentence Pause & Splice",
        "primary_metric": "chunk_click_count",
    },
)


def _load_default_cfg() -> dict:
    cfg_path = ROOT_DIR / "config.yaml"
    if cfg_path.is_file():
        data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    return {
        "runtime": {"content_type": "speech", "language": "zh"},
        "weights": {"naturalness": 0.30, "acoustic": 0.30, "intelligibility": 0.20, "stability": 0.20},
        "penalties": {"enabled": True, "g1_max_pen": 1.25, "g2_max_pen": 1.25, "g4_max_pen": 0.90},
    }


def _baseline_neutral_raw_metrics() -> Dict[str, Any]:
    return {
        "utmosv2_mos": 4.00,
        "utmosv2_p20": 3.85,
        "utmosv2_min": 3.65,
        "scoreq_mos": 4.00,
        "scoreq_p20": 3.85,
        "scoreq_min": 3.65,
        "distillmos_mos": 4.00,
        "distillmos_p20": 3.85,
        "distillmos_min": 3.65,
        "nisqa_col": 4.20,
        "nisqa_dis": 4.30,
        "nisqa_noi": 4.20,
        "nisqa_mos": 4.20,
        "dns_sig": 4.00,
        "dns_bak": 4.20,
        "dns_ovr": 4.00,
        "dnsmos_pro_mos": 4.00,
        "dnsmos_pro_var": 0.14,
        "squim_pesq": 3.50,
        "squim_stoi": 0.96,
        "squim_sisdr": 20.0,
        "qwen3_asr_err": 0.01,
        "src_speaker_sim": 0.15,
        "redimnet2_src_sim": 0.15,
        "timbre_consistency_mean": 0.90,
        "timbre_consistency_min": 0.84,
        "redimnet2_consistency_mean": 0.88,
        "prosody_f0_corr": 0.82,
        "emotion_src_sim": 0.84,
        "emotion_consistency": 0.86,
    }


def synthesize_clean_speech_probe(
    duration_sec: float = 4.0,
    sr: int = 48000,
    seed: int = 42,
) -> np.ndarray:
    """Synthesize a deterministic speech-like 48 kHz mono probe with full HF bandwidth and clean cadence."""
    rng = np.random.default_rng(seed)
    n = max(sr, int(round(duration_sec * sr)))
    t = np.arange(n, dtype=np.float64) / float(sr)

    # Natural gliding F0 (165-215 Hz)
    f0 = 188.0 + 18.0 * np.sin(2.0 * np.pi * 0.75 * t) + 7.0 * np.sin(2.0 * np.pi * 2.1 * t)
    phase = 2.0 * np.pi * np.cumsum(f0) / float(sr)

    # Rich glottal-like harmonic series (1..42 -> extends past 7.5 kHz for clean 48 kHz BW98)
    src = np.zeros(n, dtype=np.float64)
    for k in range(1, 43):
        amp = 1.0 / (k ** 0.78)
        src += amp * np.sin(k * phase)

    # Add gentle airy aspiration across 3.5-10 kHz so HF energy is realistically present
    noise = rng.standard_normal(n)
    sos_air = sps.butter(2, [3200.0, min(11000.0, 0.45 * sr)], btype="bandpass", fs=sr, output="sos")
    air = sps.sosfiltfilt(sos_air, noise)

    # Apply 3 vowel formant resonances
    sig = src.copy()
    for fc, bw, gain in ((520.0, 120.0, 0.90), (1650.0, 180.0, 0.75), (2750.0, 260.0, 0.45)):
        q = fc / bw
        b, a = sps.iirpeak(fc, q, fs=sr)
        sig = sig + gain * sps.lfilter(b, a, src)

    # Add modest broadband HF presence (clean sibilance/harmonic floor)
    sig = sig / (np.std(sig) + 1e-9)
    air = air / (np.std(air) + 1e-9)
    sig = 0.86 * sig + 0.28 * air

    # Smooth syllabic envelope (3.2 Hz syllables with gentle head/tail silence)
    syl = np.clip(0.55 + 0.48 * np.sin(2.0 * np.pi * 3.1 * t - 0.6), 0.15, 1.0) ** 1.3
    gate = np.ones(n, dtype=np.float64)
    pad = int(0.18 * sr)
    fade = int(0.04 * sr)
    if n > 2 * (pad + fade):
        gate[:pad] = 0.0
        gate[-pad:] = 0.0
        ramp = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, fade)))
        gate[pad : pad + fade] = ramp
        gate[-pad - fade : -pad] = ramp[::-1]

    wav = sig * syl * gate
    # Normalize to clean ~ -20 dBFS active RMS with generous peak headroom
    rms = float(np.sqrt(np.mean(wav ** 2) + 1e-12))
    wav = wav * (0.10 / rms)
    peak = float(np.max(np.abs(wav)) + 1e-12)
    if peak > 0.65:
        wav = wav * (0.65 / peak)
    return wav.astype(np.float32)


def _match_rms(wav: np.ndarray, target_rms: float) -> np.ndarray:
    cur = float(np.sqrt(np.mean(wav.astype(np.float64) ** 2) + 1e-12))
    if cur < 1e-7:
        return wav.astype(np.float32)
    out = wav.astype(np.float64) * (target_rms / cur)
    peak = float(np.max(np.abs(out)) + 1e-12)
    if peak > 0.89:
        out = out * (0.89 / peak)
    return out.astype(np.float32)


def inject_defect(
    wav_orig: np.ndarray,
    sr: int,
    defect_key: str,
    seed: int = 42,
) -> np.ndarray:
    """Deterministically inject a single controlled VC defect onto a clean waveform."""
    rng = np.random.default_rng(seed)
    w = np.asarray(wav_orig, dtype=np.float64).reshape(-1).copy()
    n = w.size
    if n == 0:
        return w.astype(np.float32)
    base_rms = float(np.sqrt(np.mean(w ** 2) + 1e-12))
    t = np.arange(n, dtype=np.float64) / float(sr)

    if defect_key == "metallic_comb":
        # Strong narrowband comb feedback resonance + whistling 3.1 / 4.3 kHz ringing
        delay_s = max(2, int(round(0.00058 * sr)))  # ~1.72 kHz comb spacing
        comb = w.copy()
        fb = 0.86
        for i in range(delay_s, n):
            comb[i] += fb * comb[i - delay_s]
        ring = np.sin(2.0 * np.pi * 3150.0 * t) * 0.55 + np.sin(2.0 * np.pi * 4320.0 * t) * 0.40
        env = np.clip(np.abs(w) / (base_rms * 1.4 + 1e-9), 0.0, 1.0)
        out = 0.55 * (comb / (np.std(comb) + 1e-9) * base_rms) + 0.45 * (ring * env * base_rms * 2.1)
        return _match_rms(out, base_rms)

    if defect_key == "vocoder_buzz":
        # Periodic electronic vocoder buzz + harsh harmonic ring modulation + slight noise floor
        buzz_carrier = sps.sawtooth(2.0 * np.pi * 195.0 * t)
        am = 0.5 + 0.5 * sps.square(2.0 * np.pi * 92.0 * t)
        tone = (0.65 * np.sin(2.0 * np.pi * 2340.0 * t) + 0.55 * np.sin(2.0 * np.pi * 3900.0 * t)) * am
        env = np.clip(np.abs(w) / (base_rms + 1e-9), 0.0, 1.2)
        out = 0.45 * w + 0.35 * (buzz_carrier * env * base_rms * 1.8) + 0.40 * (tone * base_rms * 2.2)
        out += 0.03 * base_rms * rng.standard_normal(n)
        return _match_rms(out, base_rms)

    if defect_key == "chunk_stutter":
        # 16 Hz rhythmic streaming chunk pumping + hard zero-jump splice clicks
        pump = 0.10 + 0.90 * (0.5 + 0.5 * sps.square(2.0 * np.pi * 16.0 * t, duty=0.42))
        out = w * pump
        step = max(256, int(round(0.064 * sr)))
        for idx in range(step, n - 8, step * 2):
            out[idx : idx + 3] = np.clip(out[idx] + 0.72 * np.sign(rng.standard_normal()), -0.95, 0.95)
        return _match_rms(out, base_rms)

    if defect_key == "narrowband_muffle":
        # Severe 3.0 kHz low-pass cutoff inside 48 kHz container (fakes upsampled narrowband muffle)
        sos = sps.butter(6, 3000.0, btype="lowpass", fs=sr, output="sos")
        out = sps.sosfiltfilt(sos, w)
        return _match_rms(out, base_rms)

    if defect_key == "hard_clipping":
        # Aggressive digital overdrive + hard clip at +-1.0 (>= 2% clipped samples)
        gain = 14.0 / (float(np.max(np.abs(w)) + 1e-9))
        out = np.clip(w * gain, -1.0, 1.0)
        return out.astype(np.float32)

    if defect_key == "intra_sentence_pause":
        # Multiple abrupt mid-speech zero-cut drop pauses + realistic ~0.8ms splice discontinuity bursts
        out = w.copy()
        active_start = int(0.35 * sr)
        active_end = max(active_start + int(0.5 * sr), n - int(0.35 * sr))
        span = active_end - active_start
        n_cuts = 8
        burst_len = max(8, int(round(0.0018 * sr)))
        for k in range(n_cuts):
            c_pos = active_start + int((k + 0.5) * span / n_cuts)
            cut_len = max(128, int(0.11 * sr))
            c_end = min(active_end, c_pos + cut_len)
            out[c_pos:c_end] = 0.0
            # Realistic 5.2 kHz transient splice burst (survives 48k->16k antialias + 3.5kHz click HPF)
            if c_end + burst_len < n:
                tb = np.arange(burst_len, dtype=np.float64) / float(sr)
                burst = 0.85 * np.sin(2.0 * np.pi * 5200.0 * tb) * np.hanning(burst_len)
                out[c_end : c_end + burst_len] = burst if (k % 2 == 0) else -burst
        return out.astype(np.float32)

    raise ValueError(f"Unknown defect key: {defect_key!r}. Valid: {[d['key'] for d in DEFECT_CATALOG]}")


def extract_production_dsp_bundle(
    wav_orig: np.ndarray,
    orig_sr: int,
    name: str,
) -> Tuple[AudioData, SampleEvalResult]:
    """Run all 7 production DSP extractors from `vc_eval/engine.py` on an in-memory waveform."""
    w_orig = np.asarray(wav_orig, dtype=np.float32).reshape(-1)
    w_16k = resample_deterministic(w_orig, int(orig_sr), 16000) if int(orig_sr) != 16000 else w_orig
    audio = AudioData(
        path=f"probe://{name}.wav",
        name=name,
        waveform_16k=w_16k,
        waveform_orig=w_orig,
        orig_sr=int(orig_sr),
        duration_sec=round(float(w_16k.size) / 16000.0, 2),
        wav16k_path="",
        wav48k_path="",
    )
    res = SampleEvalResult(name=name, group="probe", path=audio.path, is_source=False)
    res.dsp = compute_dsp_stats(audio, edge_window_sec=1.5)
    res.dsp.update(compute_spectral_profile(audio.waveform_16k, audio.waveform_orig, audio.orig_sr))
    clarity_dsp, clarity_tl = compute_vocal_clarity_profile(audio.waveform_16k)
    res.dsp.update(clarity_dsp)
    if clarity_tl:
        res.timelines["clarity"] = clarity_tl
    metal_dsp, metal_ev = compute_metallic_vocoder_profile(audio.waveform_16k)
    res.dsp.update(metal_dsp)
    if metal_ev:
        res.timelines["metallic"] = metal_ev
    pf_dsp, pitch_ev = compute_pitch_and_formant_profile(audio.waveform_16k)
    res.dsp.update(pf_dsp)
    if pitch_ev:
        res.timelines["pitch_glitches"] = pitch_ev
    clk_dsp, clk_ev = compute_streaming_glitch_profile(audio.waveform_16k)
    res.dsp.update(clk_dsp)
    if clk_ev:
        res.timelines["clicks"] = clk_ev
    res.dsp.update(compute_noise_hallucination_metrics(audio.waveform_16k))
    return audio, res


def _check_detector(defect_key: str, clean_dsp: dict, def_dsp: dict) -> Tuple[bool, str]:
    if defect_key == "metallic_comb":
        c_v = float(clean_dsp.get("metallic_harshness_index", 0.0))
        d_v = float(def_dsp.get("metallic_harshness_index", 0.0))
        return (d_v >= 48.0 and d_v > c_v + 15.0), f"metallic_harshness_index: {c_v:.1f} -> {d_v:.1f}"
    if defect_key == "vocoder_buzz":
        c_v = float(clean_dsp.get("vocoder_buzz_index", 0.0))
        d_v = float(def_dsp.get("vocoder_buzz_index", 0.0))
        c_m = float(clean_dsp.get("metallic_harshness_index", 0.0))
        d_m = float(def_dsp.get("metallic_harshness_index", 0.0))
        ok = (d_v >= 38.0 and d_v > c_v + 12.0) or (d_m >= 48.0 and d_m > c_m + 15.0)
        return ok, f"vocoder_buzz_index: {c_v:.1f} -> {d_v:.1f} (metal: {c_m:.1f} -> {d_m:.1f})"
    if defect_key == "chunk_stutter":
        c_p = float(clean_dsp.get("chunk_pumping_index", 0.0))
        d_p = float(def_dsp.get("chunk_pumping_index", 0.0))
        c_k = int(clean_dsp.get("chunk_click_count", 0))
        d_k = int(def_dsp.get("chunk_click_count", 0))
        ok = (d_p >= 28.0 and d_p > c_p + 10.0) or (d_k >= 3 and d_k > c_k)
        return ok, f"chunk_pumping_index: {c_p:.1f} -> {d_p:.1f}, clicks: {c_k} -> {d_k}"
    if defect_key == "narrowband_muffle":
        c_bw = float(clean_dsp.get("effective_bw98_hz", 0.0))
        d_bw = float(def_dsp.get("effective_bw98_hz", 0.0))
        return (d_bw > 0.0 and d_bw < 4800.0 and d_bw < c_bw - 1200.0), f"effective_bw98_hz: {c_bw:.0f} -> {d_bw:.0f}"
    if defect_key == "hard_clipping":
        c_cl = float(clean_dsp.get("clip_pct", 0.0))
        d_cl = float(def_dsp.get("clip_pct", 0.0))
        return (d_cl >= 0.5 and d_cl > c_cl + 0.4), f"clip_pct: {c_cl:.3f}% -> {d_cl:.3f}%"
    if defect_key == "intra_sentence_pause":
        c_k = int(clean_dsp.get("chunk_click_count", 0))
        d_k = int(def_dsp.get("chunk_click_count", 0))
        c_sr = float(clean_dsp.get("speech_ratio_pct", 0.0))
        d_sr = float(def_dsp.get("speech_ratio_pct", 0.0))
        ok = (d_k >= 3 and d_k > c_k) or (d_sr < c_sr - 8.0)
        return ok, f"clicks: {c_k} -> {d_k}, speech_ratio_pct: {c_sr:.1f}% -> {d_sr:.1f}%"
    return False, f"unknown defect {defect_key}"


def run_dsp_waveform_probe_gate(
    cfg: Optional[dict] = None,
    base_wav: Optional[np.ndarray] = None,
    base_sr: int = 48000,
    seed: int = 42,
) -> Dict[str, Any]:
    """Run all 6 controlled defect probes through real production DSP + compute_scores()."""
    eff_cfg = copy.deepcopy(cfg) if isinstance(cfg, dict) else _load_default_cfg()
    clean_wav = (
        np.asarray(base_wav, dtype=np.float32).reshape(-1)
        if base_wav is not None
        else synthesize_clean_speech_probe(duration_sec=4.0, sr=int(base_sr), seed=seed)
    )
    clean_audio, clean_res = extract_production_dsp_bundle(clean_wav, int(base_sr), "clean_probe")
    clean_res.raw_metrics = _baseline_neutral_raw_metrics()
    compute_scores(clean_res, eff_cfg)
    clean_score = float(clean_res.total_score)

    probe_results: List[Dict[str, Any]] = []
    passed_cnt = 0
    for spec in DEFECT_CATALOG:
        dk = spec["key"]
        def_wav = inject_defect(clean_wav, int(base_sr), dk, seed=seed)
        _def_audio, def_res = extract_production_dsp_bundle(def_wav, int(base_sr), f"probe_{dk}")
        def_res.raw_metrics = _baseline_neutral_raw_metrics()
        compute_scores(def_res, eff_cfg)
        def_score = float(def_res.total_score)

        det_ok, det_detail = _check_detector(dk, clean_res.dsp, def_res.dsp)
        score_drop = round(clean_score - def_score, 4)
        score_ok = def_score < clean_score
        ok = bool(det_ok and score_ok)
        if ok:
            passed_cnt += 1
        probe_results.append({
            "key": dk,
            "label_zh": spec["label_zh"],
            "label_en": spec["label_en"],
            "primary_metric": spec["primary_metric"],
            "detector_passed": bool(det_ok),
            "detector_detail": det_detail,
            "clean_score": round(clean_score, 4),
            "defect_score": round(def_score, 4),
            "score_drop": score_drop,
            "score_dropped": bool(score_ok),
            "passed": ok,
        })

    return {
        "passed": passed_cnt,
        "total": len(DEFECT_CATALOG),
        "all_passed": passed_cnt == len(DEFECT_CATALOG),
        "clean_score": round(clean_score, 4),
        "clean_dsp": {
            "effective_bw98_hz": clean_res.dsp.get("effective_bw98_hz"),
            "metallic_harshness_index": clean_res.dsp.get("metallic_harshness_index"),
            "vocoder_buzz_index": clean_res.dsp.get("vocoder_buzz_index"),
            "chunk_pumping_index": clean_res.dsp.get("chunk_pumping_index"),
            "chunk_click_count": clean_res.dsp.get("chunk_click_count"),
            "clip_pct": clean_res.dsp.get("clip_pct"),
            "speech_ratio_pct": clean_res.dsp.get("speech_ratio_pct"),
        },
        "probes": probe_results,
    }
