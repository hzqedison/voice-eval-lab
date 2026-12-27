"""Configurable Product Comparison Arena, deterministic demo synthesis, and static web exporter."""

from __future__ import annotations

import copy
import hashlib
import json
import math
import shutil
import threading
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import yaml
from scipy.signal import butter, sosfilt

from vc_eval import __version__
from vc_eval.audio_io import AUDIO_EXTS, AudioData, compute_dsp_stats, extract_waveform_envelope, load_audio_multi
from vc_eval.engines import get_all_plugins, get_engine_tier
from vc_eval.scoring import (
    GRADE_BANDS,
    GROUP_META,
    PERCEPTUAL_VETO_RULES,
    SampleEvalResult,
    build_actionable_recommendations,
    compute_effective_weight_breakdown,
    compute_scores,
)

ROOT_DIR = Path(__file__).resolve().parents[2]
STATIC_DIR = Path(__file__).resolve().parent / "static"
DEFAULT_WEB_CACHE_DIR = ROOT_DIR / "results" / "web_cache"
DEFAULT_MEDIA_DIR = DEFAULT_WEB_CACHE_DIR / "demo_media"

DEFAULT_BRAND_CONFIG: Dict[str, Any] = {
    "our_product_name": "VoicePro AI (Flagship)",
    "tagline": "Studio-Grade Real-Time Neural Voice Conversion · <15 ms End-to-End",
    "cta_label": "Deploy VoicePro SDK",
    "cta_url": "https://github.com/voice-eval-lab/voice-eval-lab",
    "highlights": [
        "14.2 ms ultra-low streaming latency with zero SOLA chunk clicks",
        "Strict De-ID isolation (G0_PASS) across same-gender & cross-gender targets",
        "Full-band 16-24 kHz harmonic preservation even under 24 kbps VoIP loss",
    ],
}

_SHOWCASE_LOCK = threading.Lock()
_SHOWCASE_CACHE: Dict[str, Dict[str, Any]] = {}


_COMPACT_DSP_KEYS = (
    "duration_sec",
    "active_rms_db",
    "peak_db",
    "clip_pct",
    "effective_bw98_hz",
    "mid_hnr_db",
    "mid_hnr_p20_db",
    "muddy_voiced_pct",
    "cpps_db",
    "wet_smear_pct",
    "wet_smear_sec",
    "band_low_60_300_pct",
    "band_mid_300_3k_pct",
    "band_air_7k5_16k_pct",
    "low_freq_delta_vs_ref_pct",
    "f0_median_hz",
    "f1_median_hz",
    "f2_median_hz",
    "formant_f0_mismatch",
    "chest_leak_pct",
    "hf_glitch_per_10s",
    "singing_bgm_suspected",
    "metallic_harshness_index",
    "vocoder_buzz_index",
    "chunk_pumping_index",
    "pitch_glitch_count",
    "pitch_glitch_pct",
    "formant_issue",
    "chunk_click_count",
    "edge_flags",
    "vad_onset_clip_risk",
    "vad_tail_clip_risk",
    "head_lead_sec",
    "head_noise_peak_db",
    "tail_trail_sec",
    "tail_noise_peak_db",
    "f0_dynamic_std_st",
    "deid_gate_status",
    "deid_gate_cap",
    "raw_total_score",
    "penalty_breakdown",
)

RULES_GRADE_THRESHOLDS: List[Dict[str, Any]] = [
    {"grade": str(letter), "min": float(thresh)} for letter, thresh, _desc, _fg, _bg in GRADE_BANDS
]

RULES_PRESETS: Dict[str, Dict[str, float]] = {
    "balanced": {"naturalness": 0.30, "acoustic": 0.30, "intelligibility": 0.20, "stability": 0.20},
    "strict_naturalness": {"naturalness": 0.40, "acoustic": 0.25, "intelligibility": 0.20, "stability": 0.15},
    "clarity_first": {"naturalness": 0.25, "acoustic": 0.25, "intelligibility": 0.35, "stability": 0.15},
    "singing_pro": {"naturalness": 0.40, "acoustic": 0.30, "intelligibility": 0.10, "stability": 0.20},
}


def _extract_timeline_anomalies(timelines: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Find localized drops (v < 2.6 or drop from track mean >= 0.55), sorted by t, capped at 8."""
    if not isinstance(timelines, dict):
        return []
    anomalies: List[Dict[str, Any]] = []
    for metric, pts in timelines.items():
        if metric == "anomalies" or not isinstance(pts, list):
            continue
        vals: List[Tuple[float, float]] = []
        for pt in pts:
            if not isinstance(pt, dict):
                continue
            t_v = pt.get("t")
            y_v = pt.get("v")
            if t_v is None or y_v is None:
                continue
            try:
                tf = float(t_v)
                yf = float(y_v)
            except (TypeError, ValueError):
                continue
            if math.isfinite(tf) and math.isfinite(yf):
                vals.append((tf, yf))
        if not vals:
            continue
        mean_v = sum(v for _, v in vals) / float(len(vals))
        for tf, yf in vals:
            drop = mean_v - yf
            if yf < 2.6 or drop >= 0.55:
                sev = "critical" if (yf < 2.0 or drop >= 0.90) else "warning"
                anomalies.append({
                    "t": round(tf, 2),
                    "metric": str(metric),
                    "value": round(yf, 3),
                    "severity": sev,
                    "label": f"{metric} dip ({yf:.2f})",
                })
    anomalies.sort(key=lambda x: (float(x["t"]), float(x["value"]), str(x["metric"])))
    return anomalies[:8]


def _serialize_compact_dsp(dsp: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(dsp, dict):
        return {}
    out: Dict[str, Any] = {}
    for k in _COMPACT_DSP_KEYS:
        if k not in dsp:
            continue
        v = dsp[k]
        if isinstance(v, dict):
            out[k] = {
                str(dk): (round(float(dv), 4) if isinstance(dv, (int, float)) and not isinstance(dv, bool) else dv)
                for dk, dv in v.items()
            }
        elif isinstance(v, (list, tuple)):
            out[k] = [
                (round(float(it), 4) if isinstance(it, float) and math.isfinite(it) else it)
                for it in v
                if isinstance(it, (str, bool, int, float)) and (not isinstance(it, float) or math.isfinite(it))
            ]
        elif isinstance(v, bool) or v is None or isinstance(v, str):
            out[k] = v
        elif isinstance(v, (int, float)) and math.isfinite(float(v)):
            out[k] = round(float(v), 4) if isinstance(v, float) else int(v)
    return out


def _serialize_scalar_raw_metrics(raw_metrics: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(raw_metrics, dict):
        return {}
    out: Dict[str, Any] = {}
    for k, v in raw_metrics.items():
        if isinstance(v, (bool, str)) or v is None:
            out[str(k)] = v
        elif isinstance(v, (int, float)):
            fv = float(v)
            if math.isfinite(fv):
                out[str(k)] = round(fv, 4) if isinstance(v, float) else int(v)
    return out


def _serialize_recommendations(
    res: SampleEvalResult,
    source_ref: Optional[SampleEvalResult] = None,
) -> List[Dict[str, Any]]:
    try:
        recs = build_actionable_recommendations(res, source=source_ref)
    except Exception:
        return []
    out: List[Dict[str, Any]] = []
    for rec in recs or []:
        ev = str(rec.get("evidence") or "").strip()
        act = str(rec.get("action") or "").strip()
        detail = " — ".join(p for p in (ev, act) if p)
        out.append({
            "priority": str(rec.get("severity") or rec.get("tag") or "info"),
            "tag": str(rec.get("tag") or ""),
            "title": str(rec.get("title") or ""),
            "detail": detail,
            "evidence": ev,
            "action": act,
        })
    return out


def _attach_timeline_anomalies(timelines: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    tl: Dict[str, Any] = {}
    if isinstance(timelines, dict):
        for k, v in timelines.items():
            if k != "anomalies" and isinstance(v, list):
                tl[str(k)] = list(v)
    tl["anomalies"] = _extract_timeline_anomalies(tl)
    return tl


def _load_base_cfg() -> dict:
    cfg_path = ROOT_DIR / "config.yaml"
    if cfg_path.is_file():
        try:
            loaded = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                return loaded
        except Exception:
            pass
    return {
        "runtime": {"language": "zh", "content_type": "speech"},
        "weights": {"naturalness": 0.30, "acoustic": 0.30, "intelligibility": 0.20, "stability": 0.20},
        "sub_weights": {},
        "deid_gate": {"enabled": True, "mode": "standard"},
        "penalties": {"enabled": True},
    }


def load_showcase_config(config_path: Optional[Path | str] = None) -> Dict[str, Any]:
    """Load optional `web_showcase.yaml` brand & scenario overrides, falling back to built-in defaults."""
    cfg_out: Dict[str, Any] = {
        "brand": copy.deepcopy(DEFAULT_BRAND_CONFIG),
        "scenarios": [],
    }
    candidates: List[Path] = []
    if config_path:
        candidates.append(Path(config_path))
    else:
        candidates.append(ROOT_DIR / "web_showcase.yaml")

    for p in candidates:
        if p.is_file():
            raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
            if isinstance(raw, dict):
                if isinstance(raw.get("brand"), dict):
                    for k, v in raw["brand"].items():
                        if v is not None:
                            cfg_out["brand"][k] = v
                if isinstance(raw.get("scenarios"), list):
                    cfg_out["scenarios"] = raw["scenarios"]
            break
    return cfg_out


def extract_waveform_96(audio_path: str | Path, num_bins: int = 96) -> Tuple[List[float], float]:
    """Extract normalized 96-bin amplitude envelope [0..1] and duration_sec for fast UI scrubbers."""
    p = Path(audio_path)
    if not p.is_file():
        return [0.0] * num_bins, 0.0

    # Fast deterministic path via built-in envelope helper
    _, env_min, env_max, dur = extract_waveform_envelope(str(p), num_bins=num_bins)
    if len(env_max) > 0:
        amp = np.maximum(np.abs(env_min), np.abs(env_max)).astype(np.float32)
        if len(amp) != num_bins:
            idx = np.linspace(0, len(amp) - 1, num_bins)
            amp = np.interp(idx, np.arange(len(amp)), amp).astype(np.float32)
        peak = float(np.max(amp))
        if peak > 1e-6:
            amp = np.clip(amp / peak, 0.0, 1.0)
        return [round(float(x), 4) for x in amp], round(float(dur), 2)

    # Pure WAV fallback using stdlib wave
    try:
        with wave.open(str(p), "rb") as wf:
            sr = wf.getframerate() or 16000
            n_ch = wf.getnchannels() or 1
            raw = wf.readframes(wf.getnframes())
        arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if n_ch > 1:
            arr = arr.reshape(-1, n_ch).mean(axis=1)
        if len(arr) == 0:
            return [0.0] * num_bins, 0.0
        dur_s = float(len(arr)) / float(sr)
        step = max(1, len(arr) // num_bins)
        usable = (len(arr) // step) * step
        chunks = arr[:usable].reshape(-1, step)
        rms = np.sqrt(np.mean(chunks ** 2, axis=1) + 1e-10)
        if len(rms) != num_bins:
            rms = np.interp(np.linspace(0, len(rms) - 1, num_bins), np.arange(len(rms)), rms)
        pk = float(np.max(rms)) or 1.0
        rms = np.clip(rms / pk, 0.0, 1.0)
        return [round(float(x), 4) for x in rms], round(dur_s, 2)
    except Exception:
        return [0.0] * num_bins, 0.0


def _write_pcm16_wav(path: Path, wav: np.ndarray, sr: int = 24000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.clip(np.asarray(wav, dtype=np.float32), -1.0, 1.0)
    int16 = (pcm * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sr))
        wf.writeframes(int16.tobytes())


def _synthesize_demo_wave(
    seed_key: str,
    profile: str,
    sr: int = 24000,
    duration_sec: float = 3.2,
) -> np.ndarray:
    """Synthesize deterministic, syllable-modulated harmonic voice demo audio with realistic acoustic traits."""
    h = int(hashlib.sha256(seed_key.encode("utf-8")).hexdigest()[:8], 16)
    rng = np.random.default_rng(h)
    n = int(sr * duration_sec)
    t = np.arange(n, dtype=np.float64) / float(sr)

    # Syllable envelope: 4 natural speech/singing phrases with breathy pauses
    env = np.zeros(n, dtype=np.float64)
    syllables = [
        (0.12, 0.72, 1.00),
        (0.84, 1.54, 0.92),
        (1.68, 2.38, 0.96),
        (2.48, 3.06, 0.85),
    ]
    for st_s, en_s, amp in syllables:
        mask = (t >= st_s) & (t <= en_s)
        u = np.zeros_like(t)
        u[mask] = (t[mask] - st_s) / max(1e-4, en_s - st_s)
        # Smooth raised-cosine syllable contour + micro-articulation
        win = np.where(mask, np.sin(np.pi * u) ** 0.65 * (0.82 + 0.18 * np.sin(2.0 * np.pi * 5.2 * t)), 0.0)
        env += amp * win

    # Base F0 trajectory by profile
    if "source_male" in profile:
        f0 = 128.0 + 18.0 * np.sin(2.0 * np.pi * 1.1 * t) + 7.0 * np.cos(2.0 * np.pi * 2.4 * t)
        bright = 0.75
    elif "singing" in profile:
        # Expressive melodic contour with gentle vibrato
        step_f0 = np.where(t < 0.8, 261.6, np.where(t < 1.6, 293.7, np.where(t < 2.4, 329.6, 392.0)))
        vibrato = 4.5 * np.sin(2.0 * np.pi * 5.6 * t)
        f0 = step_f0 + vibrato
        bright = 1.0
    elif "cross_gender" in profile:
        f0 = 232.0 + 28.0 * np.sin(2.0 * np.pi * 1.2 * t) + 10.0 * np.sin(2.0 * np.pi * 2.9 * t)
        bright = 0.95
    else:
        f0 = 206.0 + 24.0 * np.sin(2.0 * np.pi * 1.15 * t) + 9.0 * np.cos(2.0 * np.pi * 2.6 * t)
        bright = 0.92

    if "octave_glitch" in profile:
        # Inject brief octave drop glitch at ~1.9s
        glitch_mask = (t >= 1.85) & (t <= 2.12)
        f0 = np.where(glitch_mask, f0 * 0.5, f0)

    phase = 2.0 * np.pi * np.cumsum(f0) / float(sr)
    sig = np.zeros(n, dtype=np.float64)
    # Rich harmonic stack up to 7.5 kHz shaped by vocal-tract spectral tilt
    for k in range(1, 14):
        tilt = (1.0 / (k ** (1.05 if bright > 0.85 else 1.25))) * (1.0 + 0.25 * math.exp(-((k - 4) ** 2) / 3.0))
        sig += tilt * np.sin(k * phase + (0.15 * k))

    # Subtle natural aspiration breathiness
    breath = rng.normal(0.0, 0.015, size=n)
    sig = (sig * 0.24 + breath) * env

    # Apply realistic competitor impairments where configured
    if "muffled" in profile:
        sos = butter(5, 2900.0, btype="lowpass", fs=sr, output="sos")
        sig = sosfilt(sos, sig)
    if "metallic" in profile:
        sig = sig * (0.76 + 0.24 * np.sin(2.0 * np.pi * 58.0 * t))
        sig = np.round(sig * 36.0) / 36.0
    if "noisy" in profile:
        bg_noise = rng.normal(0.0, 0.022, size=n)
        sos_n = butter(3, [140.0, 3800.0], btype="bandpass", fs=sr, output="sos")
        sig = sig + sosfilt(sos_n, bg_noise)
    if "clicks" in profile:
        for ct in (0.92, 1.74, 2.55):
            ci = int(ct * sr)
            if 0 <= ci < n - 8:
                sig[ci : ci + 6] += np.array([0.45, -0.42, 0.35, -0.25, 0.12, -0.05])

    # Normalize active speech to ~ -22 dBFS with -1.5 dBFS peak safety
    active = sig[env > 0.15]
    rms_cur = float(np.sqrt(np.mean(active ** 2) + 1e-12)) if len(active) else float(np.sqrt(np.mean(sig ** 2) + 1e-12))
    target_rms = 10.0 ** (-22.0 / 20.0)
    sig = sig * (target_rms / max(1e-6, rms_cur))
    peak = float(np.max(np.abs(sig)))
    if peak > 0.84:
        sig = sig * (0.84 / peak)
    return np.clip(sig, -1.0, 1.0).astype(np.float32)


def _timeline_series(base: float, dip: float, dip_t: float, n_pts: int = 12, dur: float = 3.2) -> List[Dict[str, float]]:
    pts: List[Dict[str, float]] = []
    for i in range(n_pts):
        t = round((i + 0.5) * (dur / n_pts), 2)
        dist = abs(t - dip_t)
        delta = -dip * math.exp(-(dist ** 2) / 0.18) + 0.04 * math.sin(i * 1.1)
        v = round(float(np.clip(base + delta, 1.0, 5.0)), 3)
        pts.append({"t": t, "v": v})
    return pts


def _builtin_scenarios(brand_cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    our_name = str(brand_cfg.get("our_product_name") or DEFAULT_BRAND_CONFIG["our_product_name"])
    our_tag = str(brand_cfg.get("tagline") or DEFAULT_BRAND_CONFIG["tagline"])
    return [
        {
            "id": "gaming_voip",
            "title": "Gaming VoIP Noise Suppression",
            "subtitle": "Discord 24 kbps + Keyboard & Fan Noise",
            "category": "gaming_voip",
            "language": "zh",
            "content_type": "speech",
            "voip_profile": "game_voip_24k",
            "description": "High-stress real-time gaming comms with mechanical keyboard clatter, packet jitter, and 24 kbps VoIP bandwidth limits.",
            "source": {
                "name": "Raw Mic Source (Noisy)",
                "synth_profile": "source_male_noisy",
                "dsp_overrides": {
                    "effective_bw98_hz": 7400.0,
                    "mid_hnr_db": 4.2,
                    "mid_hnr_p20_db": 1.1,
                    "metallic_harshness_index": 8.0,
                    "vocoder_buzz_index": 6.0,
                    "f0_dynamic_std_st": 3.6,
                },
                "raw_metrics": {
                    "utmosv2_mos": 3.25, "utmosv2_p20": 2.95, "utmosv2_min": 2.75,
                    "distillmos_mos": 3.30, "distillmos_p20": 3.05,
                    "scoreq_mos": 3.35, "scoreq_p20": 3.10,
                    "nisqa_col": 3.65, "nisqa_dis": 3.80, "nisqa_noi": 2.45, "nisqa_mos": 3.10,
                    "dns_bak": 2.20, "dns_ovr": 3.15, "dns_sig": 3.90,
                    "dnsmos_pro_mos": 3.18, "dnsmos_pro_var": 0.22,
                    "squim_pesq": 2.85, "squim_stoi": 0.90, "squim_sisdr": 12.5,
                    "qwen3_asr_err": 0.02, "qwen3_asr_metric_kind": "CER",
                    "timbre_consistency_mean": 0.90, "timbre_consistency_min": 0.84,
                    "redimnet2_consistency_mean": 0.88, "redimnet2_consistency_min": 0.81,
                    "emotion_consistency": 0.88,
                },
            },
            "candidates": [
                {
                    "id": "ours",
                    "is_ours": True,
                    "brand_name": our_name,
                    "tagline": our_tag,
                    "latency_ms": 14.2,
                    "synth_profile": "clean_female",
                    "dsp_overrides": {
                        "effective_bw98_hz": 9800.0,
                        "mid_hnr_db": 11.4,
                        "mid_hnr_p20_db": 8.1,
                        "metallic_harshness_index": 12.0,
                        "vocoder_buzz_index": 9.5,
                        "pitch_glitch_count": 0,
                        "pitch_glitch_pct": 0.0,
                        "chunk_click_count": 0,
                        "f0_dynamic_std_st": 3.8,
                    },
                    "raw_metrics": {
                        "utmosv2_mos": 4.46, "utmosv2_p20": 4.28, "utmosv2_min": 4.05,
                        "distillmos_mos": 4.42, "distillmos_p20": 4.22,
                        "scoreq_mos": 4.48, "scoreq_p20": 4.30,
                        "nisqa_col": 4.40, "nisqa_dis": 4.45, "nisqa_noi": 4.55, "nisqa_mos": 4.46,
                        "dns_bak": 4.58, "dns_ovr": 4.36, "dns_sig": 4.38,
                        "dnsmos_pro_mos": 4.44, "dnsmos_pro_var": 0.14,
                        "squim_pesq": 4.18, "squim_stoi": 0.97, "squim_sisdr": 23.4,
                        "qwen3_asr_err": 0.012, "qwen3_asr_metric_kind": "CER",
                        "timbre_consistency_mean": 0.91, "timbre_consistency_min": 0.85,
                        "src_speaker_sim": 0.18,
                        "redimnet2_consistency_mean": 0.89, "redimnet2_consistency_min": 0.82,
                        "redimnet2_src_sim": 0.16,
                        "prosody_f0_corr": 0.86, "prosody_energy_corr": 0.90,
                        "emotion_src_sim": 0.84, "emotion_consistency": 0.89,
                    },
                },
                {
                    "id": "comp_a",
                    "is_ours": False,
                    "brand_name": "CloudStream VC",
                    "tagline": "Cloud Denoiser + Standard Neural Vocoder",
                    "latency_ms": 42.5,
                    "synth_profile": "muffled",
                    "dsp_overrides": {
                        "effective_bw98_hz": 3900.0,
                        "mid_hnr_db": 3.8,
                        "mid_hnr_p20_db": 0.8,
                        "metallic_harshness_index": 34.0,
                        "vocoder_buzz_index": 26.0,
                        "pitch_glitch_count": 1,
                        "pitch_glitch_pct": 0.6,
                        "chunk_click_count": 1,
                        "f0_dynamic_std_st": 2.9,
                    },
                    "raw_metrics": {
                        "utmosv2_mos": 3.72, "utmosv2_p20": 3.45, "utmosv2_min": 3.10,
                        "distillmos_mos": 3.68, "distillmos_p20": 3.40,
                        "scoreq_mos": 3.70, "scoreq_p20": 3.45,
                        "nisqa_col": 3.25, "nisqa_dis": 3.65, "nisqa_noi": 3.85, "nisqa_mos": 3.55,
                        "dns_bak": 3.90, "dns_ovr": 3.45, "dns_sig": 3.55,
                        "dnsmos_pro_mos": 3.58, "dnsmos_pro_var": 0.28,
                        "squim_pesq": 3.32, "squim_stoi": 0.89, "squim_sisdr": 16.5,
                        "qwen3_asr_err": 0.068, "qwen3_asr_metric_kind": "CER",
                        "timbre_consistency_mean": 0.82, "timbre_consistency_min": 0.74,
                        "src_speaker_sim": 0.26,
                        "redimnet2_consistency_mean": 0.79, "redimnet2_consistency_min": 0.71,
                        "redimnet2_src_sim": 0.24,
                        "prosody_f0_corr": 0.74, "prosody_energy_corr": 0.80,
                        "emotion_src_sim": 0.72, "emotion_consistency": 0.78,
                    },
                },
                {
                    "id": "comp_b",
                    "is_ours": False,
                    "brand_name": "LiteMorph RT",
                    "tagline": "Lightweight Frame-Level Pitch Shifter",
                    "latency_ms": 24.8,
                    "synth_profile": "noisy_metallic",
                    "dsp_overrides": {
                        "effective_bw98_hz": 5600.0,
                        "mid_hnr_db": -0.6,
                        "mid_hnr_p20_db": -3.8,
                        "metallic_harshness_index": 54.0,
                        "vocoder_buzz_index": 44.0,
                        "pitch_glitch_count": 2,
                        "pitch_glitch_pct": 1.8,
                        "chunk_click_count": 3,
                        "f0_dynamic_std_st": 2.2,
                    },
                    "raw_metrics": {
                        "utmosv2_mos": 3.18, "utmosv2_p20": 2.75, "utmosv2_min": 2.25,
                        "distillmos_mos": 3.12, "distillmos_p20": 2.78,
                        "scoreq_mos": 3.15, "scoreq_p20": 2.82,
                        "nisqa_col": 3.30, "nisqa_dis": 3.15, "nisqa_noi": 2.95, "nisqa_mos": 3.05,
                        "dns_bak": 2.90, "dns_ovr": 3.05, "dns_sig": 3.25,
                        "dnsmos_pro_mos": 3.10, "dnsmos_pro_var": 0.44,
                        "squim_pesq": 2.75, "squim_stoi": 0.82, "squim_sisdr": 12.2,
                        "qwen3_asr_err": 0.115, "qwen3_asr_metric_kind": "CER",
                        "timbre_consistency_mean": 0.74, "timbre_consistency_min": 0.62,
                        "src_speaker_sim": 0.34,
                        "redimnet2_consistency_mean": 0.71, "redimnet2_consistency_min": 0.59,
                        "redimnet2_src_sim": 0.31,
                        "prosody_f0_corr": 0.62, "prosody_energy_corr": 0.71,
                        "emotion_src_sim": 0.60, "emotion_consistency": 0.69,
                    },
                },
            ],
        },
        {
            "id": "cross_gender",
            "title": "Cross-Gender Naturalness",
            "subtitle": "Male-to-Female Vocal Tract & Formant Shift",
            "category": "cross_gender",
            "language": "zh",
            "content_type": "speech",
            "voip_profile": "none",
            "description": "Evaluates formant-F0 co-scaling, chest-leak suppression (80-170 Hz), and strict speaker de-identification.",
            "source": {
                "name": "Male Source Studio",
                "synth_profile": "source_male",
                "dsp_overrides": {
                    "effective_bw98_hz": 10800.0,
                    "mid_hnr_db": 12.2,
                    "mid_hnr_p20_db": 9.4,
                    "metallic_harshness_index": 5.0,
                    "vocoder_buzz_index": 4.0,
                    "f0_dynamic_std_st": 3.9,
                },
                "raw_metrics": {
                    "utmosv2_mos": 4.52, "utmosv2_p20": 4.35, "utmosv2_min": 4.18,
                    "distillmos_mos": 4.48, "distillmos_p20": 4.30,
                    "scoreq_mos": 4.50, "scoreq_p20": 4.35,
                    "nisqa_col": 4.52, "nisqa_dis": 4.60, "nisqa_noi": 4.58, "nisqa_mos": 4.55,
                    "dns_bak": 4.62, "dns_ovr": 4.45, "dns_sig": 4.48,
                    "dnsmos_pro_mos": 4.50, "dnsmos_pro_var": 0.12,
                    "squim_pesq": 4.28, "squim_stoi": 0.98, "squim_sisdr": 24.8,
                    "qwen3_asr_err": 0.008, "qwen3_asr_metric_kind": "CER",
                    "timbre_consistency_mean": 0.93, "timbre_consistency_min": 0.88,
                    "redimnet2_consistency_mean": 0.91, "redimnet2_consistency_min": 0.86,
                    "emotion_consistency": 0.91,
                },
            },
            "candidates": [
                {
                    "id": "ours",
                    "is_ours": True,
                    "brand_name": our_name,
                    "tagline": our_tag,
                    "latency_ms": 14.8,
                    "synth_profile": "cross_gender_clean",
                    "dsp_overrides": {
                        "effective_bw98_hz": 10200.0,
                        "mid_hnr_db": 10.9,
                        "mid_hnr_p20_db": 7.8,
                        "metallic_harshness_index": 14.0,
                        "vocoder_buzz_index": 10.0,
                        "pitch_glitch_count": 0,
                        "pitch_glitch_pct": 0.0,
                        "formant_issue": "none",
                        "f0_dynamic_std_st": 4.1,
                    },
                    "raw_metrics": {
                        "utmosv2_mos": 4.42, "utmosv2_p20": 4.22, "utmosv2_min": 3.98,
                        "distillmos_mos": 4.38, "distillmos_p20": 4.18,
                        "scoreq_mos": 4.44, "scoreq_p20": 4.25,
                        "nisqa_col": 4.35, "nisqa_dis": 4.42, "nisqa_noi": 4.48, "nisqa_mos": 4.40,
                        "dns_bak": 4.50, "dns_ovr": 4.30, "dns_sig": 4.34,
                        "dnsmos_pro_mos": 4.39, "dnsmos_pro_var": 0.15,
                        "squim_pesq": 4.12, "squim_stoi": 0.96, "squim_sisdr": 22.8,
                        "qwen3_asr_err": 0.015, "qwen3_asr_metric_kind": "CER",
                        "timbre_consistency_mean": 0.90, "timbre_consistency_min": 0.84,
                        "src_speaker_sim": 0.14,
                        "redimnet2_consistency_mean": 0.88, "redimnet2_consistency_min": 0.81,
                        "redimnet2_src_sim": 0.13,
                        "prosody_f0_corr": 0.85, "prosody_energy_corr": 0.89,
                        "emotion_src_sim": 0.82, "emotion_consistency": 0.88,
                    },
                },
                {
                    "id": "comp_a",
                    "is_ours": False,
                    "brand_name": "CloudStream VC",
                    "tagline": "Formant-Shifted Cross-Gender Model",
                    "latency_ms": 46.0,
                    "synth_profile": "cross_gender_metallic",
                    "dsp_overrides": {
                        "effective_bw98_hz": 7100.0,
                        "mid_hnr_db": 4.9,
                        "mid_hnr_p20_db": 1.4,
                        "metallic_harshness_index": 49.0,
                        "vocoder_buzz_index": 33.0,
                        "formant_issue": "pitch_only_shift",
                        "f0_median_hz": 248.0,
                        "formant_f0_mismatch": -0.34,
                        "f0_dynamic_std_st": 3.1,
                    },
                    "raw_metrics": {
                        "utmosv2_mos": 3.84, "utmosv2_p20": 3.55, "utmosv2_min": 3.20,
                        "distillmos_mos": 3.79, "distillmos_p20": 3.52,
                        "scoreq_mos": 3.82, "scoreq_p20": 3.55,
                        "nisqa_col": 3.78, "nisqa_dis": 3.82, "nisqa_noi": 4.05, "nisqa_mos": 3.85,
                        "dns_bak": 4.15, "dns_ovr": 3.72, "dns_sig": 3.82,
                        "dnsmos_pro_mos": 3.80, "dnsmos_pro_var": 0.25,
                        "squim_pesq": 3.55, "squim_stoi": 0.92, "squim_sisdr": 18.0,
                        "qwen3_asr_err": 0.045, "qwen3_asr_metric_kind": "CER",
                        "timbre_consistency_mean": 0.83, "timbre_consistency_min": 0.75,
                        "src_speaker_sim": 0.22,
                        "redimnet2_consistency_mean": 0.80, "redimnet2_consistency_min": 0.72,
                        "redimnet2_src_sim": 0.20,
                        "prosody_f0_corr": 0.76, "prosody_energy_corr": 0.82,
                        "emotion_src_sim": 0.74, "emotion_consistency": 0.80,
                    },
                },
                {
                    "id": "comp_b",
                    "is_ours": False,
                    "brand_name": "LiteMorph RT",
                    "tagline": "Mild Pitch Shift (Near-Passthrough)",
                    "latency_ms": 21.0,
                    "synth_profile": "cross_gender_octave_glitch",
                    "dsp_overrides": {
                        "effective_bw98_hz": 8600.0,
                        "mid_hnr_db": 6.8,
                        "mid_hnr_p20_db": 3.5,
                        "metallic_harshness_index": 26.0,
                        "vocoder_buzz_index": 20.0,
                        "pitch_glitch_count": 4,
                        "pitch_glitch_pct": 3.2,
                        "f0_dynamic_std_st": 3.4,
                    },
                    "raw_metrics": {
                        "utmosv2_mos": 4.05, "utmosv2_p20": 3.75, "utmosv2_min": 3.40,
                        "distillmos_mos": 4.00, "distillmos_p20": 3.72,
                        "scoreq_mos": 3.98, "scoreq_p20": 3.70,
                        "nisqa_col": 4.02, "nisqa_dis": 3.95, "nisqa_noi": 4.10, "nisqa_mos": 4.00,
                        "dns_bak": 4.10, "dns_ovr": 3.95, "dns_sig": 4.02,
                        "dnsmos_pro_mos": 3.98, "dnsmos_pro_var": 0.24,
                        "squim_pesq": 3.78, "squim_stoi": 0.93, "squim_sisdr": 19.5,
                        "qwen3_asr_err": 0.032, "qwen3_asr_metric_kind": "CER",
                        "timbre_consistency_mean": 0.85, "timbre_consistency_min": 0.77,
                        "src_speaker_sim": 0.74,
                        "redimnet2_consistency_mean": 0.82, "redimnet2_consistency_min": 0.75,
                        "redimnet2_src_sim": 0.72,
                        "prosody_f0_corr": 0.84, "prosody_energy_corr": 0.86,
                        "emotion_src_sim": 0.82, "emotion_consistency": 0.84,
                    },
                },
            ],
        },
        {
            "id": "live_streaming",
            "title": "Live Streaming Clear Voice",
            "subtitle": "48 kHz Broadcast Timbre & Zero Chunk Clicks",
            "category": "live_streaming",
            "language": "en",
            "content_type": "speech",
            "voip_profile": "tiktok_live_48k",
            "description": "High-definition live-stream voice transformation testing air-band clarity, chunk continuity, and emotional liveliness.",
            "source": {
                "name": "Broadcast Condenser Source",
                "synth_profile": "source_male",
                "dsp_overrides": {
                    "effective_bw98_hz": 11200.0,
                    "mid_hnr_db": 12.6,
                    "mid_hnr_p20_db": 9.8,
                    "metallic_harshness_index": 4.5,
                    "vocoder_buzz_index": 3.5,
                    "f0_dynamic_std_st": 4.0,
                },
                "raw_metrics": {
                    "utmosv2_mos": 4.55, "utmosv2_p20": 4.40, "utmosv2_min": 4.22,
                    "distillmos_mos": 4.50, "distillmos_p20": 4.34,
                    "scoreq_mos": 4.54, "scoreq_p20": 4.38,
                    "nisqa_col": 4.56, "nisqa_dis": 4.62, "nisqa_noi": 4.60, "nisqa_mos": 4.58,
                    "dns_bak": 4.65, "dns_ovr": 4.48, "dns_sig": 4.52,
                    "dnsmos_pro_mos": 4.54, "dnsmos_pro_var": 0.11,
                    "squim_pesq": 4.32, "squim_stoi": 0.98, "squim_sisdr": 25.4,
                    "qwen3_asr_err": 0.005, "qwen3_asr_metric_kind": "WER",
                    "timbre_consistency_mean": 0.94, "timbre_consistency_min": 0.89,
                    "redimnet2_consistency_mean": 0.92, "redimnet2_consistency_min": 0.87,
                    "emotion_consistency": 0.92,
                },
            },
            "candidates": [
                {
                    "id": "ours",
                    "is_ours": True,
                    "brand_name": our_name,
                    "tagline": our_tag,
                    "latency_ms": 13.8,
                    "synth_profile": "clean_broadcast",
                    "dsp_overrides": {
                        "effective_bw98_hz": 10600.0,
                        "mid_hnr_db": 11.8,
                        "mid_hnr_p20_db": 8.7,
                        "metallic_harshness_index": 10.5,
                        "vocoder_buzz_index": 8.0,
                        "chunk_click_count": 0,
                        "f0_dynamic_std_st": 4.2,
                    },
                    "raw_metrics": {
                        "utmosv2_mos": 4.50, "utmosv2_p20": 4.32, "utmosv2_min": 4.10,
                        "distillmos_mos": 4.46, "distillmos_p20": 4.28,
                        "scoreq_mos": 4.52, "scoreq_p20": 4.34,
                        "nisqa_col": 4.46, "nisqa_dis": 4.52, "nisqa_noi": 4.55, "nisqa_mos": 4.50,
                        "dns_bak": 4.60, "dns_ovr": 4.42, "dns_sig": 4.46,
                        "dnsmos_pro_mos": 4.48, "dnsmos_pro_var": 0.12,
                        "squim_pesq": 4.24, "squim_stoi": 0.975, "squim_sisdr": 24.1,
                        "qwen3_asr_err": 0.010, "qwen3_asr_metric_kind": "WER",
                        "timbre_consistency_mean": 0.92, "timbre_consistency_min": 0.86,
                        "src_speaker_sim": 0.15,
                        "redimnet2_consistency_mean": 0.90, "redimnet2_consistency_min": 0.84,
                        "redimnet2_src_sim": 0.14,
                        "prosody_f0_corr": 0.88, "prosody_energy_corr": 0.91,
                        "emotion_src_sim": 0.85, "emotion_consistency": 0.90,
                    },
                },
                {
                    "id": "comp_a",
                    "is_ours": False,
                    "brand_name": "CloudStream VC",
                    "tagline": "Streaming Transformer (Chunk Overlap Mode)",
                    "latency_ms": 36.4,
                    "synth_profile": "clicks",
                    "dsp_overrides": {
                        "effective_bw98_hz": 7800.0,
                        "mid_hnr_db": 5.5,
                        "mid_hnr_p20_db": 1.9,
                        "metallic_harshness_index": 29.0,
                        "vocoder_buzz_index": 22.0,
                        "chunk_click_count": 4,
                        "f0_dynamic_std_st": 3.3,
                    },
                    "raw_metrics": {
                        "utmosv2_mos": 3.92, "utmosv2_p20": 3.60, "utmosv2_min": 3.15,
                        "distillmos_mos": 3.88, "distillmos_p20": 3.58,
                        "scoreq_mos": 3.90, "scoreq_p20": 3.62,
                        "nisqa_col": 3.95, "nisqa_dis": 3.45, "nisqa_noi": 4.10, "nisqa_mos": 3.82,
                        "dns_bak": 4.18, "dns_ovr": 3.78, "dns_sig": 3.86,
                        "dnsmos_pro_mos": 3.84, "dnsmos_pro_var": 0.27,
                        "squim_pesq": 3.58, "squim_stoi": 0.92, "squim_sisdr": 18.6,
                        "qwen3_asr_err": 0.040, "qwen3_asr_metric_kind": "WER",
                        "timbre_consistency_mean": 0.84, "timbre_consistency_min": 0.76,
                        "src_speaker_sim": 0.21,
                        "redimnet2_consistency_mean": 0.81, "redimnet2_consistency_min": 0.72,
                        "redimnet2_src_sim": 0.19,
                        "prosody_f0_corr": 0.77, "prosody_energy_corr": 0.82,
                        "emotion_src_sim": 0.75, "emotion_consistency": 0.81,
                    },
                },
                {
                    "id": "comp_b",
                    "is_ours": False,
                    "brand_name": "LiteMorph RT",
                    "tagline": "Narrowband Low-Bitrate Streamer",
                    "latency_ms": 22.0,
                    "synth_profile": "muffled",
                    "dsp_overrides": {
                        "effective_bw98_hz": 3600.0,
                        "mid_hnr_db": 1.2,
                        "mid_hnr_p20_db": -2.1,
                        "metallic_harshness_index": 38.0,
                        "vocoder_buzz_index": 30.0,
                        "chunk_click_count": 1,
                        "f0_dynamic_std_st": 2.4,
                    },
                    "raw_metrics": {
                        "utmosv2_mos": 3.42, "utmosv2_p20": 3.12, "utmosv2_min": 2.80,
                        "distillmos_mos": 3.38, "distillmos_p20": 3.08,
                        "scoreq_mos": 3.40, "scoreq_p20": 3.10,
                        "nisqa_col": 3.10, "nisqa_dis": 3.52, "nisqa_noi": 3.68, "nisqa_mos": 3.40,
                        "dns_bak": 3.70, "dns_ovr": 3.30, "dns_sig": 3.38,
                        "dnsmos_pro_mos": 3.42, "dnsmos_pro_var": 0.30,
                        "squim_pesq": 3.08, "squim_stoi": 0.85, "squim_sisdr": 14.2,
                        "qwen3_asr_err": 0.095, "qwen3_asr_metric_kind": "WER",
                        "timbre_consistency_mean": 0.78, "timbre_consistency_min": 0.69,
                        "src_speaker_sim": 0.28,
                        "redimnet2_consistency_mean": 0.75, "redimnet2_consistency_min": 0.65,
                        "redimnet2_src_sim": 0.25,
                        "prosody_f0_corr": 0.66, "prosody_energy_corr": 0.74,
                        "emotion_src_sim": 0.65, "emotion_consistency": 0.72,
                    },
                },
            ],
        },
        {
            "id": "singing_vc",
            "title": "Singing Voice Conversion",
            "subtitle": "Wide-Range Pitch Alignment & Breath Naturalness",
            "category": "singing_vc",
            "language": "zh",
            "content_type": "singing",
            "voip_profile": "none",
            "description": "High-register singing conversion benchmark scoring SingMOS-Pro, 12-TET pitch accuracy, vibrato retention, and break suppression.",
            "source": {
                "name": "Dry Studio Vocal Source",
                "synth_profile": "singing_clean",
                "dsp_overrides": {
                    "effective_bw98_hz": 12400.0,
                    "mid_hnr_db": 13.5,
                    "mid_hnr_p20_db": 10.2,
                    "metallic_harshness_index": 6.0,
                    "vocoder_buzz_index": 4.0,
                    "f0_dynamic_std_st": 5.2,
                },
                "raw_metrics": {
                    "singmos_mos": 4.60, "singmos_p20": 4.45,
                    "utmosv2_mos": 4.45, "utmosv2_p20": 4.25,
                    "distillmos_mos": 4.42, "distillmos_p20": 4.24,
                    "scoreq_mos": 4.55, "scoreq_p20": 4.38,
                    "nisqa_col": 4.55, "nisqa_dis": 4.60, "nisqa_noi": 4.58, "nisqa_mos": 4.56,
                    "dns_bak": 4.64, "dns_ovr": 4.46, "dns_sig": 4.50,
                    "dnsmos_pro_mos": 4.54, "dnsmos_pro_var": 0.12,
                    "squim_pesq": 4.30, "squim_stoi": 0.97, "squim_sisdr": 24.5,
                    "qwen3_asr_err": 0.02, "qwen3_asr_metric_kind": "CER",
                    "timbre_consistency_mean": 0.93, "timbre_consistency_min": 0.87,
                    "redimnet2_consistency_mean": 0.91, "redimnet2_consistency_min": 0.85,
                    "sing_break_pct": 0.0, "sing_pitch_jitter_st": 0.06,
                    "sing_range_st": 11.0, "sing_voiced_pct": 78.0, "sing_scale_dev_cents": 6.0,
                    "emotion_consistency": 0.92,
                },
            },
            "candidates": [
                {
                    "id": "ours",
                    "is_ours": True,
                    "brand_name": our_name,
                    "tagline": our_tag,
                    "latency_ms": 16.0,
                    "synth_profile": "singing_clean",
                    "dsp_overrides": {
                        "effective_bw98_hz": 11600.0,
                        "mid_hnr_db": 12.1,
                        "mid_hnr_p20_db": 8.9,
                        "metallic_harshness_index": 13.0,
                        "vocoder_buzz_index": 9.0,
                        "f0_dynamic_std_st": 5.0,
                    },
                    "raw_metrics": {
                        "singmos_mos": 4.48, "singmos_p20": 4.28,
                        "utmosv2_mos": 4.38, "utmosv2_p20": 4.18,
                        "distillmos_mos": 4.36, "distillmos_p20": 4.16,
                        "scoreq_mos": 4.45, "scoreq_p20": 4.26,
                        "nisqa_col": 4.42, "nisqa_dis": 4.48, "nisqa_noi": 4.52, "nisqa_mos": 4.46,
                        "dns_bak": 4.55, "dns_ovr": 4.38, "dns_sig": 4.42,
                        "dnsmos_pro_mos": 4.44, "dnsmos_pro_var": 0.14,
                        "squim_pesq": 4.16, "squim_stoi": 0.96, "squim_sisdr": 23.0,
                        "qwen3_asr_err": 0.03, "qwen3_asr_metric_kind": "CER",
                        "timbre_consistency_mean": 0.90, "timbre_consistency_min": 0.83,
                        "src_speaker_sim": 0.19,
                        "redimnet2_consistency_mean": 0.88, "redimnet2_consistency_min": 0.80,
                        "redimnet2_src_sim": 0.17,
                        "sing_break_pct": 0.4, "sing_pitch_jitter_st": 0.09,
                        "sing_rpa_50c": 94.5, "sing_f0_rmse_st": 0.34, "sing_f0_corr": 0.94,
                        "prosody_f0_corr": 0.90, "prosody_energy_corr": 0.91,
                        "emotion_src_sim": 0.85, "emotion_consistency": 0.89,
                    },
                },
                {
                    "id": "comp_a",
                    "is_ours": False,
                    "brand_name": "CloudStream VC",
                    "tagline": "General Speech VC Applied to Vocals",
                    "latency_ms": 48.0,
                    "synth_profile": "singing_octave_glitch",
                    "dsp_overrides": {
                        "effective_bw98_hz": 8200.0,
                        "mid_hnr_db": 6.4,
                        "mid_hnr_p20_db": 2.4,
                        "metallic_harshness_index": 32.0,
                        "vocoder_buzz_index": 24.0,
                        "f0_dynamic_std_st": 4.2,
                    },
                    "raw_metrics": {
                        "singmos_mos": 3.58, "singmos_p20": 3.25,
                        "utmosv2_mos": 3.74, "utmosv2_p20": 3.45,
                        "distillmos_mos": 3.68, "distillmos_p20": 3.40,
                        "scoreq_mos": 3.66, "scoreq_p20": 3.38,
                        "nisqa_col": 3.75, "nisqa_dis": 3.60, "nisqa_noi": 4.02, "nisqa_mos": 3.75,
                        "dns_bak": 4.08, "dns_ovr": 3.65, "dns_sig": 3.74,
                        "dnsmos_pro_mos": 3.72, "dnsmos_pro_var": 0.28,
                        "squim_pesq": 3.46, "squim_stoi": 0.90, "squim_sisdr": 17.8,
                        "qwen3_asr_err": 0.08, "qwen3_asr_metric_kind": "CER",
                        "timbre_consistency_mean": 0.80, "timbre_consistency_min": 0.71,
                        "src_speaker_sim": 0.25,
                        "redimnet2_consistency_mean": 0.78, "redimnet2_consistency_min": 0.68,
                        "redimnet2_src_sim": 0.23,
                        "sing_break_pct": 3.8, "sing_pitch_jitter_st": 0.34,
                        "sing_rpa_50c": 74.0, "sing_f0_rmse_st": 1.15, "sing_f0_corr": 0.76,
                        "prosody_f0_corr": 0.74, "prosody_energy_corr": 0.80,
                        "emotion_src_sim": 0.72, "emotion_consistency": 0.79,
                    },
                },
                {
                    "id": "comp_b",
                    "is_ours": False,
                    "brand_name": "LiteMorph RT",
                    "tagline": "Phase-Vocoder Harmonic Warper",
                    "latency_ms": 27.5,
                    "synth_profile": "singing_metallic",
                    "dsp_overrides": {
                        "effective_bw98_hz": 5900.0,
                        "mid_hnr_db": 2.0,
                        "mid_hnr_p20_db": -1.5,
                        "metallic_harshness_index": 58.0,
                        "vocoder_buzz_index": 46.0,
                        "f0_dynamic_std_st": 3.1,
                    },
                    "raw_metrics": {
                        "singmos_mos": 3.05, "singmos_p20": 2.70,
                        "utmosv2_mos": 3.18, "utmosv2_p20": 2.84,
                        "distillmos_mos": 3.15, "distillmos_p20": 2.80,
                        "scoreq_mos": 3.12, "scoreq_p20": 2.78,
                        "nisqa_col": 3.22, "nisqa_dis": 3.30, "nisqa_noi": 3.60, "nisqa_mos": 3.35,
                        "dns_bak": 3.55, "dns_ovr": 3.18, "dns_sig": 3.25,
                        "dnsmos_pro_mos": 3.28, "dnsmos_pro_var": 0.36,
                        "squim_pesq": 2.88, "squim_stoi": 0.84, "squim_sisdr": 13.8,
                        "qwen3_asr_err": 0.14, "qwen3_asr_metric_kind": "CER",
                        "timbre_consistency_mean": 0.72, "timbre_consistency_min": 0.60,
                        "src_speaker_sim": 0.30,
                        "redimnet2_consistency_mean": 0.70, "redimnet2_consistency_min": 0.58,
                        "redimnet2_src_sim": 0.28,
                        "sing_break_pct": 5.5, "sing_pitch_jitter_st": 0.45,
                        "sing_rpa_50c": 61.5, "sing_f0_rmse_st": 1.65, "sing_f0_corr": 0.62,
                        "prosody_f0_corr": 0.60, "prosody_energy_corr": 0.68,
                        "emotion_src_sim": 0.61, "emotion_consistency": 0.68,
                    },
                },
            ],
        },
    ]


def _score_candidate(
    spec: Dict[str, Any],
    wav_path: Path,
    base_cfg: dict,
    content_type: str,
    language: str,
    is_source: bool,
    source_ref: Optional[SampleEvalResult] = None,
) -> Tuple[SampleEvalResult, List[float], float, float]:
    sr = 24000
    orig, wav_16k, _, orig_sr = load_audio_multi(str(wav_path))
    dur_s = round(len(wav_16k) / 16000.0, 2)
    audio_obj = AudioData(
        path=str(wav_path),
        name=str(spec.get("brand_name") or spec.get("name") or wav_path.stem),
        waveform_16k=wav_16k,
        waveform_orig=orig,
        orig_sr=orig_sr,
        duration_sec=dur_s,
        wav16k_path=str(wav_path),
        wav48k_path=str(wav_path),
    )
    dsp = compute_dsp_stats(audio_obj)
    dsp.update(dict(spec.get("dsp_overrides") or {}))

    res = SampleEvalResult(
        name=audio_obj.name,
        path=str(wav_path),
        group=str(spec.get("id") or "sample"),
        is_source=is_source,
        dsp=dsp,
        raw_metrics=dict(spec.get("raw_metrics") or {}),
    )
    base_u = float(res.raw_metrics.get("utmosv2_mos") or res.raw_metrics.get("singmos_mos") or 3.8)
    dip = 0.15 if spec.get("is_ours") or is_source else 0.72
    res.timelines["utmos"] = _timeline_series(base_u, dip=dip, dip_t=1.9, dur=dur_s or 3.2)
    res.timelines["clarity"] = _timeline_series(min(4.8, base_u + 0.1), dip=dip * 0.85, dip_t=1.2, dur=dur_s or 3.2)
    cons_b = float(res.raw_metrics.get("timbre_consistency_mean") or 0.85)
    res.timelines["timbre"] = _timeline_series(1.0 + cons_b * 3.8, dip=dip * 0.65, dip_t=2.4, dur=dur_s or 3.2)

    eff_cfg = copy.deepcopy(base_cfg)
    eff_cfg.setdefault("runtime", {})["content_type"] = content_type
    eff_cfg.setdefault("runtime", {})["language"] = language
    compute_scores(res, eff_cfg, source_ref=source_ref)

    wf, wf_dur = extract_waveform_96(wav_path, num_bins=96)
    rms_db = float(dsp.get("active_rms_db") or dsp.get("rms_db") or -22.0)
    return res, wf, (wf_dur or dur_s), round(rms_db, 2)


def _build_key_advantages(
    cand_dict: Dict[str, Any],
    all_cands: List[Dict[str, Any]],
) -> List[str]:
    adv: List[str] = []
    peers = [c for c in all_cands if c["id"] != cand_dict["id"]]
    dim_labels = {k: name for k, name, _ in GROUP_META}
    if peers:
        best_peer = max(peers, key=lambda c: float(c.get("total_score") or 0.0))
        for k in ("naturalness", "acoustic", "intelligibility", "stability"):
            v_me = (cand_dict.get("dim_scores") or {}).get(k)
            v_pr = (best_peer.get("dim_scores") or {}).get(k)
            if v_me is not None and v_pr is not None and (v_me - v_pr) >= 0.18:
                adv.append(f"{dim_labels.get(k, k)} +{v_me - v_pr:.2f} vs {best_peer['brand_name']}")
    if cand_dict.get("latency_ms") is not None and float(cand_dict["latency_ms"]) <= 18.0:
        adv.append(f"Ultra-low {cand_dict['latency_ms']:.1f} ms streaming latency")
    if cand_dict.get("deid_gate") == "G0_PASS":
        adv.append("Zero speaker leakage (De-ID G0_PASS)")
    if not adv and cand_dict.get("deid_gate") in ("G1_MILD", "G2_SEVERE"):
        adv.append(f"De-ID Gate capped ({cand_dict['deid_gate']})")
    if not adv:
        adv.append(f"Overall score {cand_dict['total_score']:.2f} ({cand_dict['grade']})")
    return adv[:4]


def _blind_order_for_scenario(scenario_id: str, count: int) -> List[int]:
    """Deterministic non-trivial permutation so Our Product varies across Voice A/B/C."""
    digest = hashlib.md5(scenario_id.encode("utf-8")).digest()
    shift = digest[0] % max(1, count)
    indices = list(range(count))
    return indices[shift:] + indices[:shift]


def build_showcase_payload(
    showcase_cfg: Optional[Dict[str, Any]] = None,
    media_dir: Optional[Path | str] = None,
    media_url_prefix: str = "/api/media",
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """Build deterministic scored Product Comparison Arena payload + WAV files."""
    cfg_bundle = showcase_cfg if showcase_cfg is not None else load_showcase_config()
    brand_cfg = dict(DEFAULT_BRAND_CONFIG)
    brand_cfg.update(dict(cfg_bundle.get("brand") or {}))

    target_media_dir = Path(media_dir) if media_dir is not None else DEFAULT_MEDIA_DIR
    url_prefix = str(media_url_prefix).rstrip("/")
    cache_key = f"{target_media_dir.resolve()}|{url_prefix}|{json.dumps(cfg_bundle, sort_keys=True, ensure_ascii=False)}"

    if not force_refresh:
        with _SHOWCASE_LOCK:
            cached = _SHOWCASE_CACHE.get(cache_key)
            if cached is not None:
                return copy.deepcopy(cached)

    base_cfg = _load_base_cfg()
    scenarios_raw = cfg_bundle.get("scenarios") or _builtin_scenarios(brand_cfg)
    scenarios_out: List[Dict[str, Any]] = []

    for sc in scenarios_raw:
        sid = str(sc["id"])
        ctype = str(sc.get("content_type") or "speech").lower()
        lang = str(sc.get("language") or "zh").lower()
        sc_dir = target_media_dir / sid
        sc_dir.mkdir(parents=True, exist_ok=True)

        # 1. Source reference track
        src_spec = dict(sc.get("source") or {})
        src_filename = "source.wav"
        src_wav_path = sc_dir / src_filename
        if not src_wav_path.is_file() or src_wav_path.stat().st_size < 1024:
            wav_arr = _synthesize_demo_wave(f"{sid}:source", str(src_spec.get("synth_profile") or "source_male"))
            _write_pcm16_wav(src_wav_path, wav_arr, sr=24000)

        src_res, src_wf, src_dur, src_rms = _score_candidate(
            src_spec, src_wav_path, base_cfg, ctype, lang, is_source=True, source_ref=None
        )
        src_eng_map = {k: round(float(v), 3) for k, v in src_res.engine_scores.items() if v is not None}
        if "speaker" not in src_eng_map and src_eng_map.get("campp") is not None:
            src_eng_map["speaker"] = src_eng_map["campp"]
        source_payload = {
            "id": "source",
            "name": str(src_spec.get("name") or "Source Reference"),
            "audio_url": f"{url_prefix}/{sid}/{src_filename}",
            "waveform": src_wf,
            "duration_sec": src_dur,
            "rms_db": src_rms,
            "total_score": round(float(src_res.total_score), 3),
            "grade": str(src_res.grade),
            "dim_scores": {k: (round(float(v), 3) if v is not None else None) for k, v in src_res.dim_scores.items()},
            "engine_scores": src_eng_map,
            "raw_metrics": _serialize_scalar_raw_metrics(src_res.raw_metrics),
            "dsp": _serialize_compact_dsp(src_res.dsp),
            "rank_diagnostics": dict(src_res.raw_metrics.get("rank_diagnostics") or {}),
            "diagnostics": list(src_res.diagnostics),
            "actionable_recommendations": _serialize_recommendations(src_res, source_ref=None),
            "timelines": _attach_timeline_anomalies(src_res.timelines),
        }

        # 2. Candidate tracks
        cand_specs = list(sc.get("candidates") or [])
        perm = _blind_order_for_scenario(sid, len(cand_specs))
        blind_names = [f"Voice {chr(65 + i)}" for i in range(len(cand_specs))]
        blind_map: Dict[int, str] = {orig_idx: blind_names[pos] for pos, orig_idx in enumerate(perm)}

        scored_cands: List[Dict[str, Any]] = []
        for idx, cs in enumerate(cand_specs):
            cid = str(cs.get("id") or f"cand_{idx}")
            fname = f"{cid}.wav"
            wav_path = sc_dir / fname
            if not wav_path.is_file() or wav_path.stat().st_size < 1024:
                wav_arr = _synthesize_demo_wave(f"{sid}:{cid}", str(cs.get("synth_profile") or "clean_female"))
                _write_pcm16_wav(wav_path, wav_arr, sr=24000)

            res, wf, dur_s, rms_db = _score_candidate(
                cs, wav_path, base_cfg, ctype, lang, is_source=False, source_ref=src_res
            )
            eng_map = {k: round(float(v), 3) for k, v in res.engine_scores.items() if v is not None}
            if "speaker" not in eng_map and eng_map.get("campp") is not None:
                eng_map["speaker"] = eng_map["campp"]
            scored_cands.append({
                "id": cid,
                "is_ours": bool(cs.get("is_ours", False)),
                "blind_label": blind_map.get(idx, f"Voice {chr(65 + idx)}"),
                "brand_name": str(cs.get("brand_name") or cid),
                "tagline": str(cs.get("tagline") or ""),
                "audio_url": f"{url_prefix}/{sid}/{fname}",
                "waveform": wf,
                "duration_sec": dur_s,
                "rms_db": rms_db,
                "latency_ms": round(float(cs.get("latency_ms") or 25.0), 1),
                "total_score": round(float(res.total_score), 3),
                "grade": str(res.grade),
                "rank": 1,
                "vs_source_delta": round(float(res.total_score - src_res.total_score), 3),
                "deid_gate": str(res.dsp.get("deid_gate_status") or res.raw_metrics.get("deid_gate_status") or "G_NA"),
                "dim_scores": {k: (round(float(v), 3) if v is not None else None) for k, v in res.dim_scores.items()},
                "engine_scores": eng_map,
                "raw_metrics": _serialize_scalar_raw_metrics(res.raw_metrics),
                "dsp": _serialize_compact_dsp(res.dsp),
                "rank_diagnostics": dict(res.raw_metrics.get("rank_diagnostics") or {}),
                "key_advantages": [],
                "diagnostics": list(res.diagnostics),
                "actionable_recommendations": _serialize_recommendations(res, source_ref=src_res),
                "timelines": _attach_timeline_anomalies(res.timelines),
            })

        ranked_order = sorted(scored_cands, key=lambda c: (-float(c["total_score"]), str(c["id"])))
        for rk, item in enumerate(ranked_order, start=1):
            item["rank"] = rk
        for item in scored_cands:
            item["key_advantages"] = _build_key_advantages(item, scored_cands)

        # Keep blind order deterministic (Voice A, Voice B, Voice C) in UI display or let UI sort by blind_label
        scenarios_out.append({
            "id": sid,
            "title": str(sc.get("title") or sid),
            "subtitle": str(sc.get("subtitle") or ""),
            "category": str(sc.get("category") or sid),
            "language": lang,
            "content_type": ctype,
            "voip_profile": str(sc.get("voip_profile") or "none"),
            "description": str(sc.get("description") or ""),
            "source": source_payload,
            "candidates": scored_cands,
        })

    payload = {
        "brand": brand_cfg,
        "scenarios": scenarios_out,
    }
    with _SHOWCASE_LOCK:
        _SHOWCASE_CACHE[cache_key] = copy.deepcopy(payload)
    return payload


_GROUP_ARCH_CATALOG: List[Dict[str, Any]] = [
    {
        "key": "naturalness",
        "code": "G1",
        "weight_pct": 30,
        "title": {"zh": "自然度与听感", "en": "Naturalness & Perceptual MOS"},
        "subtitle": {
            "zh": "UTMOSv2 + DistillMOS + SCOREQ 鲁棒共识融合（歌声加配 SingMOS-Pro，旗舰加配 AASIST3）",
            "en": "Robust consensus across UTMOSv2 + DistillMOS + SCOREQ (+ SingMOS-Pro / AASIST3)",
        },
    },
    {
        "key": "acoustic",
        "code": "G2",
        "weight_pct": 30,
        "title": {"zh": "声学重建与抗噪", "en": "Acoustic Quality & Denoise"},
        "subtitle": {
            "zh": "NISQA v2 + DNSMOS P.835 + DNSMOS Pro + SQUIM 交叉验证带宽/发闷/卡顿/底噪",
            "en": "Cross-validated NISQA v2 + DNSMOS P.835 + DNSMOS Pro + SQUIM signal & noise audit",
        },
    },
    {
        "key": "intelligibility",
        "code": "G3",
        "weight_pct": 20,
        "title": {"zh": "清晰度与不吞字", "en": "Clarity & Multilingual ASR"},
        "subtitle": {
            "zh": "Qwen3-ASR 0.6B（30+语种/22方言热词）结合 0.40 权重声学清脆度 SIG+STOI+MidHNR",
            "en": "Qwen3-ASR 0.6B (30+ langs / 22 dialects) paired with acoustic SIG/STOI/MidHNR clarity",
        },
    },
    {
        "key": "stability",
        "code": "G4",
        "weight_pct": 20,
        "title": {"zh": "稳定·去原声·情感", "en": "Timbre, De-ID & Emotion"},
        "subtitle": {
            "zh": "CAM++ + ReDimNet2-B6 双声纹抗压缩稳定性、去原声硬门控、F0 韵律与 emotion2vec+",
            "en": "CAM++ & ReDimNet2-B6 anti-compression speaker stability, De-ID gate, F0 & emotion2vec+",
        },
    },
]

_ENGINE_CATALOG_META: Dict[str, Dict[str, Any]] = {
    "utmos": {
        "org": "东京大学 Sarulab",
        "venue_badge": {"zh": "VoiceMOS 2024 冠军", "en": "VoiceMOS 2024 Champion"},
        "headline": {
            "zh": "全段 4s 均匀滑窗确定性自然度金标，同步输出均值、P20 尾分与最低崩坏窗",
            "en": "Deterministic 4s sliding-window MOS gold standard with mean, P20 tail & min-window tracking",
        },
        "superpower": {
            "zh": "融合 Wav2Vec2 隐层与 EfficientNetV2 声谱双分支预测，并用 0.78×均值 + 0.22×P20 尾分锁定局部破音，不被整段平均分掩盖。",
            "en": "Fuses Wav2Vec2 + EfficientNetV2 spectro-acoustic heads and blends 0.78×mean + 0.22×P20 so brief glitches cannot hide behind high averages.",
        },
        "pain_point": {
            "zh": "精准抓出人耳一听即穿帮的局部电音刺耳、咬字发散与尾音崩坏窗（< 1.50 直接触发局部崩坏否决）。",
            "en": "Catches localized metallic artifacts, slurred articulation, and tail-window collapses (< 1.50 triggers veto).",
        },
        "metrics_output": ["utmosv2_mos", "utmosv2_p20", "utmosv2_min"],
        "accel_tag": "GPU FP16 / MPS",
        "replaced_by": "",
        "evolution_reason": {"zh": "", "en": ""},
    },
    "distillmos": {
        "org": "Microsoft Research",
        "venue_badge": {"zh": "XLS-R 跨语种蒸馏 · 0MB 内置", "en": "XLS-R Cross-Lingual · Built-in"},
        "headline": {
            "zh": "基于多语 XLS-R 蒸馏的非英语感知 MOS，与中文/日韩真人盲听相关性极高",
            "en": "XLS-R distilled multilingual perceptual MOS with high correlation on zh/ja/ko & European speech",
        },
        "superpower": {
            "zh": "模型权重随 Python 包内置免额外下载，并按 0.78×均值 + 0.22×P20 + 最低窗骤降惩罚对齐人耳跨语种听感。",
            "en": "Zero-download bundled XLS-R weights calibrated with P20 tail weighting and min-window dip penalties across non-English voices.",
        },
        "pain_point": {
            "zh": "解决纯英文 MOS 模型对中文、日语、韩语语调与共振峰偏见导致的“高分低听感”误判。",
            "en": "Eliminates English-centric MOS blind spots on tonal/CJK vocal timbre and localized quality drops.",
        },
        "metrics_output": ["distillmos_mos", "distillmos_p20", "distillmos_min"],
        "accel_tag": "GPU FP16 / MPS",
        "replaced_by": "",
        "evolution_reason": {"zh": "", "en": ""},
    },
    "scoreq": {
        "org": "Sony / Queen Mary · NeurIPS",
        "venue_badge": {"zh": "NeurIPS 对比学习 · ONNX 极速", "en": "NeurIPS Contrastive MOS · ONNX"},
        "headline": {
            "zh": "对比学习度量空间音质评估，跨域、跨采样率与跨变声架构泛化极稳",
            "en": "Contrastive triplet-loss perceptual MOS resilient to domain, codec, and vocoder shift",
        },
        "superpower": {
            "zh": "通过三元组对比学习拉大真实自然语音与合成伪影的距离，ONNX Runtime 原生硬件加速，专补回归类 MOS 的盲区。",
            "en": "Contrastive embedding geometry separates clean natural speech from unseen neural vocoder distortions at high ONNX speed.",
        },
        "pain_point": {
            "zh": "抓出传统回归 MOS 容易过饱和放过的“像真声但质感塑料/闷糊”的跨模型伪影。",
            "en": "Exposes synthetic vocoder smear and cross-domain degradation missed by standard regression MOS models.",
        },
        "metrics_output": ["scoreq_mos", "scoreq_p20", "scoreq_min"],
        "accel_tag": "ONNX NPU/CPU",
        "replaced_by": "",
        "evolution_reason": {"zh": "", "en": ""},
    },
    "nisqa": {
        "org": "TU Berlin (Gabriel Mittag)",
        "venue_badge": {"zh": "ITU-T P.563 多维通信标杆", "en": "TU Berlin Multidimensional Standard"},
        "headline": {
            "zh": "48 kHz 通信级四维分解：音色发闷(COL)、语流卡顿(DIS)、底噪(NOI)与总分",
            "en": "48 kHz 4-axis breakdown: Coloration (COL), Discontinuity (DIS), Noisiness (NOI) & MOS",
        },
        "superpower": {
            "zh": "仅 ~1 MB 极轻体积即可把“哪里不好听”拆成可归因的四项声学诊断向量（0.35 COL + 0.30 DIS + 0.20 NOI + 0.15 MOS）。",
            "en": "1 MB CNN-Attention model decomposes overall quality into actionable Coloration, Discontinuity, and Noisiness diagnostics.",
        },
        "pain_point": {
            "zh": "精准定位“声音发闷像隔了层被子”、“流式丢帧卡顿”和“降噪后残留沙沙底噪”。",
            "en": "Pinpoints muffled narrowband coloration, streaming packet stutter, and residual background hiss.",
        },
        "metrics_output": ["nisqa_col", "nisqa_dis", "nisqa_noi", "nisqa_mos"],
        "accel_tag": "GPU / CPU",
        "replaced_by": "",
        "evolution_reason": {"zh": "", "en": ""},
    },
    "dnsmos": {
        "org": "Microsoft Research",
        "venue_badge": {"zh": "ITU-T P.835 实时降噪金标", "en": "ITU-T P.835 Denoise Standard"},
        "headline": {
            "zh": "微软实时语音通信降噪标准，双轨评估人声保真(SIG)与背景净度(BAK)",
            "en": "Real-time conferencing quality standard separating Speech Signal (SIG) & Background (BAK)",
        },
        "superpower": {
            "zh": "超轻量 ONNX 推理将背景噪声抑制(BAK)与人声损伤(SIG)独立打分，防“一刀切降噪把人声一起削残”。",
            "en": "Ultra-fast ONNX P.835 head separates noise suppression (BAK) from vocal preservation (SIG) to detect over-denoising.",
        },
        "pain_point": {
            "zh": "揪出游戏开黑/嘈杂环境变声时“键盘机械声没压住”或“人声被降噪吞掉气口”的问题。",
            "en": "Detects keyboard/fan noise leakage and over-aggressive noise gates clipping soft speech.",
        },
        "metrics_output": ["dns_sig", "dns_bak", "dns_ovr"],
        "accel_tag": "ONNX CPU/NPU",
        "replaced_by": "",
        "evolution_reason": {"zh": "", "en": ""},
    },
    "dnsmos_pro": {
        "org": "KTH · Interspeech",
        "venue_badge": {"zh": "概率高斯分布 MOS + 不确定度", "en": "Probabilistic Gaussian MOS"},
        "headline": {
            "zh": "预测听感高斯均值与后验方差，感知失真剧烈波动时自动触发方差扣分",
            "en": "Predicts Gaussian MOS mean + posterior variance to penalize erratic frame-level distortion",
        },
        "superpower": {
            "zh": "仅 0.3 MB 即可输出质量分布方差 `dnsmos_pro_var`；当方差 > 0.35 说明声线时好时坏，直接施加不确定度惩罚。",
            "en": "0.3 MB TorchScript head estimates perceptual variance; high variance (> 0.35) exposes unstable frame quality.",
        },
        "pain_point": {
            "zh": "抓出“前半句很稳、后半句突然劈叉/喘振”的听感波动与响度/失真不稳定。",
            "en": "Catches unstable utterances that sound clean on some words and distorted on others.",
        },
        "metrics_output": ["dnsmos_pro_mos", "dnsmos_pro_var"],
        "accel_tag": "GPU FP16 / MPS",
        "replaced_by": "",
        "evolution_reason": {"zh": "", "en": ""},
    },
    "squim": {
        "org": "Meta / PyTorch TorchAudio",
        "venue_badge": {"zh": "无参考信号级 PESQ/STOI/SI-SDR", "en": "Reference-Free PESQ/STOI/SI-SDR"},
        "headline": {
            "zh": "无需干净参考原声即可直接估算 ITU PESQ、可懂度 STOI 与信噪比 SI-SDR",
            "en": "Estimates objective ITU PESQ, intelligibility STOI, and SI-SDR without clean ground truth",
        },
        "superpower": {
            "zh": "将有参考通信指标（PESQ/STOI/SI-SDR）用深度网络无参考化，与主观 MOS 形成信号物理层交叉印证。",
            "en": "Bridges perceptual MOS and signal-physics metrics (PESQ/STOI/SI-SDR) on blind Mode-2 clips.",
        },
        "pain_point": {
            "zh": "识别信噪比不足、谐波能量坍塌或高压缩率 VoIP 导致的物理可懂度下降。",
            "en": "Detects low SNR, harmonic energy collapse, and VoIP-compression intelligibility loss.",
        },
        "metrics_output": ["squim_pesq", "squim_stoi", "squim_sisdr"],
        "accel_tag": "GPU / CPU",
        "replaced_by": "",
        "evolution_reason": {"zh": "", "en": ""},
    },
    "qwen3_asr": {
        "org": "Alibaba Qwen",
        "venue_badge": {"zh": "2026 统一多语 + 22 方言 ASR", "en": "30+ Langs & 22 Dialects ASR"},
        "headline": {
            "zh": "单模型统一覆盖 30+ 语种、22 种中文方言与热词对齐，逐字揪出吞字错读",
            "en": "Unified 0.6B ASR covering 30+ languages, 22 Chinese dialects & hotwords for CER/WER diffs",
        },
        "superpower": {
            "zh": "取代旧版 Paraformer-zh + Whisper 双模型，支持中英混读、专有热词与无文案模式自动对照原声转写生成 diff。",
            "en": "Replaces dual legacy ASR stacks with unified code-switching, hotword boosting, and automatic source-transcript diffs.",
        },
        "pain_point": {
            "zh": "专治变声模型在高速口播、方言或中英夹杂时出现的“吞字、粘连、发音漂移”。",
            "en": "Catches dropped syllables, slurred consonants, and mispronounced words in fast or bilingual speech.",
        },
        "metrics_output": ["qwen3_asr_err", "qwen3_asr_metric_kind", "asr_diff"],
        "accel_tag": "GPU FP16 / MPS",
        "replaced_by": "",
        "evolution_reason": {"zh": "", "en": ""},
    },
    "speaker": {
        "org": "Alibaba ModelScope (3D-Speaker)",
        "venue_badge": {"zh": "CAM++ 声纹 + F0 韵律保真", "en": "CAM++ Timbre & F0 Prosody"},
        "headline": {
            "zh": "段内音色一致度、去原声漏底检测、目标音色贴合度与跨性别 F0 韵律相关",
            "en": "Intra-clip timbre stability, source-leak De-ID, target match & normalized F0 prosody correlation",
        },
        "superpower": {
            "zh": "Context-Aware Masking++ 声纹嵌入结合跨性别归一化基频曲线，同时守住“像目标”与“去原声”两条底线。",
            "en": "CAM++ speaker embeddings + gender-normalized F0 contour tracking verify both identity transformation and expressive intonation.",
        },
        "pain_point": {
            "zh": "抓出“说话说着说着突然变回原声”、“女声变男声依然带原声尾音”及“基频死板平调”。",
            "en": "Detects mid-sentence speaker drift, source-timbre leakage, and flattened pitch contours.",
        },
        "metrics_output": ["timbre_consistency_mean", "src_speaker_sim", "tgt_speaker_sim", "prosody_f0_corr"],
        "accel_tag": "GPU / CPU",
        "replaced_by": "",
        "evolution_reason": {"zh": "", "en": ""},
    },
    "redimnet2": {
        "org": "PalabraAI / Soniqo",
        "venue_badge": {"zh": "2026 抗压缩跨语声纹 · ONNX", "en": "2026 VoIP-Resilient SV · ONNX"},
        "headline": {
            "zh": "新一代抗 VoIP 窄带压缩声纹模型，与 CAM++ 双协同彻底防去原声误杀与漏检",
            "en": "Reshape-Dimension Network ONNX embedding resilient to VoIP codecs for collaborative De-ID gating",
        },
        "superpower": {
            "zh": "在 Discord 24k/32k 丢包与跨语种下保持高分辨力，协同 CAM++ 解决同性别误判并做硬门控仲裁。",
            "en": "Maintains sharp speaker separation under 24k VoIP compression and collaborates with CAM++ for zero-false-positive De-ID gating.",
        },
        "pain_point": {
            "zh": "阻止“几乎没怎么变声/透传加一点 EQ”的产品靠高自然度偷跑拿 S 级高分。",
            "en": "Blocks near-passthrough voice changers from gaming high MOS scores without real identity conversion.",
        },
        "metrics_output": ["redimnet2_consistency_mean", "redimnet2_src_sim", "redimnet2_tgt_sim"],
        "accel_tag": "ONNX NPU/CPU",
        "replaced_by": "",
        "evolution_reason": {"zh": "", "en": ""},
    },
    "emotion": {
        "org": "ModelScope / ddlBoJack",
        "venue_badge": {"zh": "emotion2vec+ 跨语情感表征", "en": "emotion2vec+ Affective Fidelity"},
        "headline": {
            "zh": "对比原声情绪保留度与段内情绪连贯度，结合动态音域守卫防“AI 棒读”",
            "en": "Measures emotion preservation vs source & intra-clip consistency with anti-monotone vitality guard",
        },
        "superpower": {
            "zh": "提取通用情感表征向量，在跨性别变声下仍允许合理音色移调，同时严惩 F0 动态 < 1.0 半音的死板棒读。",
            "en": "Cross-lingual affective embeddings evaluate emotional expressiveness while penalizing flat <1.0-semitone robotic delivery.",
        },
        "pain_point": {
            "zh": "抓出“配音没有感情起伏/念经感”以及激动喊麦场景下情绪能量被抹平的问题。",
            "en": "Catches flat, lifeless AI delivery and emotional flattening during expressive or excited speech.",
        },
        "metrics_output": ["emotion_src_sim", "emotion_consistency"],
        "accel_tag": "GPU / CPU",
        "replaced_by": "",
        "evolution_reason": {"zh": "", "en": ""},
    },
    "singmos": {
        "org": "South-Twilight · ICASSP / VoiceMOS",
        "venue_badge": {"zh": "歌声自然度权威基准", "en": "ICASSP / VoiceMOS Singing"},
        "headline": {
            "zh": "专攻清唱/翻唱歌声的连贯度、换气自然度与声码器沙哑伪影检测",
            "en": "Singing-specialized MOS evaluating vocal phrasing, breath transitions & vocoder roughness",
        },
        "superpower": {
            "zh": "切入歌声模式自动接管 G1 主导权（66% 子权重），避免纯说话 MOS 把颤音、高音延音误判为异常。",
            "en": "Takes 66% G1 leadership in singing mode so expressive vibrato and sustained high notes are scored fairly.",
        },
        "pain_point": {
            "zh": "检出翻唱变声中常见的换气撕裂、假音电音化与拉长音颗粒感。",
            "en": "Detects breath-gate tearing, robotic falsetto artifacts, and grainy sustained vowels in singing VC.",
        },
        "metrics_output": ["singmos_mos", "singmos_p20", "singmos_min"],
        "accel_tag": "GPU FP16 / MPS",
        "replaced_by": "",
        "evolution_reason": {"zh": "", "en": ""},
    },
    "sing_pitch": {
        "org": "Voice Eval Lab DSP",
        "venue_badge": {"zh": "65-1100Hz 宽域音准 · 免下载", "en": "65-1100Hz Pitch DSP · Built-in"},
        "headline": {
            "zh": "自动识别 ±12/24 半音移调对齐，精准检出跑调 RMSE、±50音分命中率与破音",
            "en": "Auto key/octave alignment with 12-TET deviation, ±50-cent RPA, pitch RMSE & break detection",
        },
        "superpower": {
            "zh": "零下载确定性 DSP 引擎，智能区分“整首合理升 Key”与“局部走音/高音破音/混入 BGM 伴奏干扰”。",
            "en": "Zero-download DSP distinguishes intentional key transposition from local out-of-tune drift, breaks, and BGM bleed.",
        },
        "pain_point": {
            "zh": "专治翻唱跑调、高音换声区破音以及电音过度锁死单音（Auto-Tune 机械感）。",
            "en": "Catches off-key vocals, high-passaggio voice breaks, and robotic over-quantized monotone pitch.",
        },
        "metrics_output": ["sing_rpa_50c", "sing_f0_rmse_st", "sing_break_pct", "sing_pitch_jitter_st"],
        "accel_tag": "Built-in DSP",
        "replaced_by": "",
        "evolution_reason": {"zh": "", "en": ""},
    },
    "aasist3": {
        "org": "Lab260 · ASVspoof 5",
        "venue_badge": {"zh": "2026 KAN-AASIST 声码器鉴伪", "en": "2026 ASVspoof 5 Anti-Spoofing"},
        "headline": {
            "zh": "结合 XLS-R 与 Kolmogorov-Arnold 图注意力网络的深度神经声码器鉴伪引擎",
            "en": "XLS-R + KAN graph-attention anti-spoofing ONNX model catching modern neural vocoder tells",
        },
        "superpower": {
            "zh": "针对新一代 Flow-Matching / Diffusion / Neural Codec 声码器训练，给出真实人声置信度 `aasist3_bonafide_prob`。",
            "en": "Trained on ASVspoof 5 to spot subtle neural-codec and diffusion vocoder phase tells invisible to legacy MOS.",
        },
        "pain_point": {
            "zh": "在旗舰评测档位下识别高拟真 AI 合成痕迹，防止“听起来光滑但一眼假”的塑料感。",
            "en": "Exposes ultra-clean but synthetic AI vocoder phase artifacts in flagship audits.",
        },
        "metrics_output": ["aasist3_bonafide_prob", "aasist3_p20", "aasist3_min"],
        "accel_tag": "ONNX NPU/CPU",
        "replaced_by": "",
        "evolution_reason": {"zh": "", "en": ""},
    },
    "voicejudge": {
        "org": "ASLP-lab (NWPU)",
        "venue_badge": {"zh": "中文 5 维 + A/B 奖惩", "en": "ZH 5-Dim Reward Judge"},
        "headline": {
            "zh": "基于中文 HuBERT 与 5×TransformerHead 的中文 5 维感知与 A/B 胜负奖惩模型",
            "en": "Shared Chinese HuBERT + 5×TransformerHead perceptual reward model with order-invariant A/B & GRPO voting",
        },
        "superpower": {
            "zh": "同时输出自然度、清晰度、表现力、标点停顿与句内停顿 5 维参考分，以及零顺序偏置的 Pairwise Δ 和 GRPO 组内相对投票；默认权重 0 不扰动主榜总分。",
            "en": "Scores naturalness, intelligibility, expressiveness, punctuation pause, and intra-sentence pause in one shared SSL pass with order-invariant pairwise Δ and GRPO group votes.",
        },
        "pain_point": {
            "zh": "专补常规 MOS 在中文句内异常断句、机械韵律与无参考原声对比上的盲区，支持 6s 活跃窗与 Full 原版整段模式切换。",
            "en": "Catches Chinese unnatural cadence, awkward intra-sentence pauses, and subtle VC defects via 6s active-windowed or upstream full-clip mode.",
        },
        "metrics_output": ["vj_avg5", "vj_naturalness", "vj_intelligibility", "vj_expressiveness", "vj_punctuation_pause", "vj_in_sentence_pause", "vj_group_vote"],
        "accel_tag": "PyTorch GPU/CPU",
        "replaced_by": "",
        "evolution_reason": {"zh": "", "en": ""},
    },
    "nisqa_tts": {
        "org": "TU Berlin (Gabriel Mittag)",
        "venue_badge": {"zh": "已归档 · 历史兼容", "en": "Archived · Legacy"},
        "headline": {
            "zh": "早期合成/TTS 自然度专项基线，保留用于历史报告复现",
            "en": "Early TTS naturalness baseline preserved for historical benchmark replay",
        },
        "superpower": {
            "zh": "早期填补了合成语音自然度空白，现已由更强多语且带尾分感知的组合替代。",
            "en": "Early synthetic speech MOS predictor, now superseded by tail-aware multilingual ensemble.",
        },
        "pain_point": {
            "zh": "仅强于英语 TTS，对中文及实时变声细粒度局部伪影区分度有限。",
            "en": "Primarily English-biased with lower sensitivity to localized real-time VC glitches.",
        },
        "metrics_output": ["nisqa_tts_mos"],
        "accel_tag": "GPU / CPU",
        "replaced_by": "UTMOSv2 + DistillMOS + SCOREQ",
        "evolution_reason": {
            "zh": "实测在中文与跨语实时变声上区分度被 UTMOSv2 + DistillMOS + SCOREQ 全面覆盖，归档瘦身零冗余计票。",
            "en": "Fully covered by UTMOSv2 + DistillMOS + SCOREQ on multilingual & real-time VC; archived to avoid redundant voting.",
        },
    },
    "audiobox": {
        "org": "Meta AI",
        "venue_badge": {"zh": "已归档 · 实测淘汰", "en": "Archived · Retired"},
        "headline": {
            "zh": "Meta 音频美学制作质感 PQ 与内容愉悦度 CE 评估模型",
            "en": "Meta Audiobox Production Quality (PQ) & Content Enjoyment (CE) aesthetics predictor",
        },
        "superpower": {
            "zh": "擅长音乐/播客整体氛围审美评估，但对人声变声瑕疵分辨颗粒度不足。",
            "en": "Designed for broad audio/music aesthetics rather than fine-grained voice-conversion artifacts.",
        },
        "pain_point": {
            "zh": "实测变声样本区分度极低（std=0.145）且单批推理耗时 ~15s，因此降级归档。",
            "en": "Empirical audit showed low VC variance (std=0.145) and ~15s overhead per batch.",
        },
        "metrics_output": ["aes_pq", "aes_ce"],
        "accel_tag": "GPU / MPS",
        "replaced_by": "UTMOSv2 + SCOREQ",
        "evolution_reason": {
            "zh": "实测区分度极低 (std=0.145) 且推理慢 ~15s，移除默认核心后大幅提速并提升排序锐度。",
            "en": "Empirical VC std=0.145 with ~15s latency; retired from default core for sharper ranking & faster eval.",
        },
    },
    "authenticity": {
        "org": "MelodyMachine",
        "venue_badge": {"zh": "已归档 · 代际替代", "en": "Archived · Superseded"},
        "headline": {
            "zh": "早期 Wav2Vec2 语音鉴伪二分类器，保留供旧版配置回放",
            "en": "Legacy Wav2Vec2 deepfake classifier kept only for backward compatibility",
        },
        "superpower": {
            "zh": "曾用于辅助检测早期声码器合成痕迹。",
            "en": "Provided early synthetic artifact screening for older vocoder architectures.",
        },
        "pain_point": {
            "zh": "面对新一代实时变声容易过饱和误报，已被 ASVspoof 5 架构取代。",
            "en": "Over-saturates on modern real-time Chinese VC; superseded by ASVspoof 5 KAN-AASIST.",
        },
        "metrics_output": ["authenticity_real_prob"],
        "accel_tag": "GPU / MPS",
        "replaced_by": "Spectra-AASIST3",
        "evolution_reason": {
            "zh": "被 2026 ASVspoof 5 新一代 Spectra-AASIST3 ONNX 代际替代，伪影检出率与跨语稳健性显著提升。",
            "en": "Superseded by ASVspoof 5 Spectra-AASIST3 ONNX with superior modern vocoder detection.",
        },
    },
    "asr": {
        "org": "Alibaba ModelScope (FunASR)",
        "venue_badge": {"zh": "已归档 · 统一替代", "en": "Archived · Consolidated"},
        "headline": {
            "zh": "经典中文 Paraformer-zh 字错率检测，仅支持纯中文场景",
            "en": "Classic Chinese-only Paraformer-zh CER detector",
        },
        "superpower": {
            "zh": "纯中文普通话字错率精度高，但无法应对中英混读、方言及海外语种。",
            "en": "Accurate on standard Mandarin, but unsupported for code-switching, dialects, or overseas languages.",
        },
        "pain_point": {
            "zh": "无法兼容出海多语与粤川等方言测试，需与 Whisper 双模型切换。",
            "en": "Cannot evaluate bilingual or non-Chinese audio without switching engines.",
        },
        "metrics_output": ["asr_cer"],
        "accel_tag": "GPU / CPU",
        "replaced_by": "Qwen3-ASR 0.6B",
        "evolution_reason": {
            "zh": "已由单模型支持 30+ 语种与 22 种中文方言的 Qwen3-ASR 0.6B 统一替代，告别双 ASR 维护。",
            "en": "Consolidated into Qwen3-ASR 0.6B covering Mandarin, 22 dialects & 30+ global languages in one model.",
        },
    },
    "whisper": {
        "org": "OpenAI",
        "venue_badge": {"zh": "已归档 · 瘦身替代", "en": "Archived · Consolidated"},
        "headline": {
            "zh": "Whisper-small 99 语种通用 ASR（~1.85 GB 体积较大）",
            "en": "OpenAI Whisper-small 99-language ASR (~1.85 GB footprint)",
        },
        "superpower": {
            "zh": "多语覆盖面广，但模型体积重且中文及方言热词精度逊于新架构。",
            "en": "Broad 99-language coverage, heavier 1.85 GB footprint with weaker Chinese/dialect hotword precision.",
        },
        "pain_point": {
            "zh": "占用 ~1.85 GB 磁盘与显存，且与中文 ASR 重复部署。",
            "en": "1.85 GB weight footprint duplicated alongside Chinese ASR.",
        },
        "metrics_output": ["whisper_err", "whisper_metric_kind"],
        "accel_tag": "GPU / CPU",
        "replaced_by": "Qwen3-ASR 0.6B",
        "evolution_reason": {
            "zh": "由更轻、中文/方言与多语综合更准的 Qwen3-ASR 0.6B 替代，单这项即省下 ~1.85 GB 下载体积。",
            "en": "Replaced by lighter, higher-accuracy Qwen3-ASR 0.6B, saving ~1.85 GB of core model storage.",
        },
    },
    "speech_bert": {
        "org": "Microsoft / VERSA",
        "venue_badge": {"zh": "已归档 · 无逐字排障", "en": "Archived · Superseded"},
        "headline": {
            "zh": "复用 WavLM 隐层余弦对比语义咬字保真（SpeechBERTScore）",
            "en": "Hidden-layer semantic alignment score reusing WavLM representations",
        },
        "superpower": {
            "zh": "无需文本即可比较原声与变声的音素隐层余弦相似度。",
            "en": "Text-free latent phonetic similarity between source and converted speech.",
        },
        "pain_point": {
            "zh": "与 ASR + 声学清晰度高度重叠，且无法给出具体吞哪几个字的逐字 diff。",
            "en": "High overlap with ASR + clarity metrics and lacks actionable word-level error diffs.",
        },
        "metrics_output": ["speech_bert_f1"],
        "accel_tag": "GPU / MPS",
        "replaced_by": "Qwen3-ASR 0.6B + MidHNR",
        "evolution_reason": {
            "zh": "高重叠且缺乏逐字排障能力，由 Qwen3-ASR 逐字 diff + MidHNR 谐噪比组合替代。",
            "en": "Redundant with ASR + MidHNR and cannot pinpoint exact dropped tokens; archived for lean scoring.",
        },
    },
    "wavlm_sv": {
        "org": "Microsoft Research",
        "venue_badge": {"zh": "已归档 · 门控误伤修复", "en": "Archived · Replaced"},
        "headline": {
            "zh": "早期多语 WavLM-Base-Plus-SV 声纹嵌入提取器",
            "en": "Legacy WavLM-Base-Plus-SV speaker verification embedding model",
        },
        "superpower": {
            "zh": "曾作为跨语声纹验证基线。",
            "en": "Served as early multilingual speaker verification baseline.",
        },
        "pain_point": {
            "zh": "实测存在高分天花板塌缩，且在同性别美化变声中极易单边误杀去原声门控。",
            "en": "Suffers score-ceiling collapse and same-gender De-ID false-positive gating.",
        },
        "metrics_output": ["wavlm_consistency_mean", "wavlm_src_sim", "wavlm_tgt_sim"],
        "accel_tag": "GPU / MPS",
        "replaced_by": "ReDimNet2-B6 + CAM++",
        "evolution_reason": {
            "zh": "因天花板塌缩与同性别误伤，已由抗 VoIP 压缩的新一代 ReDimNet2-B6 ONNX 正式替代。",
            "en": "Replaced by VoIP-resilient ReDimNet2-B6 ONNX to eliminate ceiling collapse & same-gender false positives.",
        },
    },
}

_VETO_RULE_META: Dict[str, Dict[str, Any]] = {
    "deid_gate": {
        "title": {
            "zh": "去原声漏底硬封顶门控",
            "en": "De-ID Leakage Hard-Cap Gate",
            "ja": "原音漏れハードキャップゲート",
            "ko": "원본 누출 하드 상한 게이트",
        },
        "pain_point": {
            "zh": "防止“几乎没变声/透传加 EQ”的模型靠高自然度刷出 S 级高分；CAM++ 与 ReDimNet2 双协同防误杀，轻度封顶 3.30、重度封顶 2.60。",
            "en": "Blocks near-passthrough models from gaming S-grade; caps mild leakage at 3.30 and severe leakage at 2.60.",
            "ja": "ほぼ無変換の音声が高自然度で S 評価を取るのを防ぎ、軽度漏れ 3.30・重度漏れ 2.60 で上限適用します。",
            "ko": "거의 변조되지 않은 음성이 S등급을 받는 것을 차단하며 경미 누출 3.30, 심각 누출 2.60 상한을 적용합니다.",
        },
    },
    "metallic": {
        "title": {
            "zh": "金属刺耳声码器否决",
            "en": "Metallic Harshness Veto",
            "ja": "金属音・コムフィルタ刺耳ガード",
            "ko": "금속성 / 콤필터 거침 가드",
        },
        "pain_point": {
            "zh": "检出 2.4–6.5 kHz 窄带梳状共振与机械金属尖刺，防止“高分但刺耳刮耳”。",
            "en": "Catches 2.4–6.5 kHz comb ringing and harsh metallic vocoder timbre missed by smooth MOS.",
            "ja": "2.4–6.5 kHz のコムフィルタ共振と耳障りな金属音を検出し、平均 MOS の見落としを防ぎます。",
            "ko": "2.4–6.5 kHz 콤필터 공진과 거친 금속성 보코더 음색을 검출해 과대평가를 방지합니다.",
        },
    },
    "buzz": {
        "title": {
            "zh": "电音嗡鸣伪影否决",
            "en": "Vocoder Buzz Veto",
            "ja": "ボコーダ電子バズ音ガード",
            "ko": "보코더 기계 윙윙거림 가드",
        },
        "pain_point": {
            "zh": "抓出声码器周期性电音嗡鸣与帧边界相位震荡（VocoderBuzz ≥ 38 直接扣减 G1/G2）。",
            "en": "Flags periodic vocoder buzz and phase oscillation (VocoderBuzz >= 38 penalizes G1 & G2).",
            "ja": "ボコーダの周期的バズ音やフレーム位相揺れを検出（VocoderBuzz ≥ 38 で G1/G2 減点）。",
            "ko": "보코더의 주기적 전자 버즈와 위상 진동을 포착합니다 (VocoderBuzz ≥ 38 시 G1/G2 감점).",
        },
    },
    "pitch_glitch": {
        "title": {
            "zh": "基频八度跳变破音守卫",
            "en": "F0 Octave Glitch Guard",
            "ja": "F0 オクターブ跳躍・音割れガード",
            "ko": "F0 옥타브 급변 / 찢어짐 가드",
        },
        "pain_point": {
            "zh": "捕捉实时 F0 追踪失误引发的瞬间上下八度跳变与破音劈叉。",
            "en": "Detects sudden octave jumps and pitch-tracking breaks (>2.5% or >=3 glitches).",
            "ja": "リアルタイム F0 推定ミスによる急なオクターブ跳躍と音割れを検出します。",
            "ko": "실시간 F0 추적 오류로 인한 급작스런 옥타브 튐과 갈라짐을 감지합니다.",
        },
    },
    "formant": {
        "title": {
            "zh": "跨性别共振峰/胸腔漏底守卫",
            "en": "Formant & Chest-Leak Guard",
            "ja": "フォルマント不整合・低域漏れガード",
            "ko": "포먼트 불일치 / 저음 잔존 가드",
        },
        "pain_point": {
            "zh": "识别“只拉基频不移共振峰”导致的掐嗓/花栗鼠感，以及女声下的男声 80–170 Hz 胸腔底噪。",
            "en": "Catches chipmunk/pinched formant-F0 mismatch and 80–170 Hz male chest-resonance bleed.",
            "ja": "ピッチのみ変換による不自然な声道感と 80–170 Hz の低域胸声残存を検出します。",
            "ko": "피치만 이동해 생기는 부자연스러운 포먼트 불일치와 80–170 Hz 흉성 저음 잔존을 포착합니다.",
        },
    },
    "clicks": {
        "title": {
            "zh": "流式分块咔嗒爆音守卫",
            "en": "Streaming Chunk Click Guard",
            "ja": "ストリーミング接続クリック音ガード",
            "ko": "스트리밍 청크 클릭/팝 잡음 가드",
        },
        "pain_point": {
            "zh": "毫秒级检测 SOLA / overlap-add 分块拼接处的微秒级跳变爆音与咔嗒声。",
            "en": "Detects chunk-boundary discontinuity clicks in real-time streaming inference.",
            "ja": "SOLA / overlap-add チャンク境界の瞬間的なクリック・ポップ雑音を検出します。",
            "ko": "실시간 스트리밍 청크 접합 경계의 순간 클릭·팝 잡음을 검출합니다.",
        },
    },
    "chunk_pumping": {
        "title": {
            "zh": "流式分块抽搐 / 泵浦守卫",
            "en": "Streaming Chunk-Pumping Guard",
            "ja": "ストリーミングチャンク揺らぎガード",
            "ko": "스트리밍 청크 펌핑 떨림 가드",
        },
        "pain_point": {
            "zh": "检出 8–35 Hz 周期性流式分块音量抽搐与颤抖，防止 4 秒神经均分掩盖节律性卡顿。",
            "en": "Penalizes rhythmic 8–35 Hz streaming chunk pumping/stutter even when 4s neural mean looks high.",
            "ja": "8–35 Hz の周期的なチャンク音量揺れ・スタッタを直接減点し、平均スコアの過大評価を防ぎます。",
            "ko": "4초 평균 점수에 가려지기 쉬운 8–35 Hz 주기적 스트리밍 청크 펌핑 떨림을 직접 감점합니다.",
        },
    },
    "clipping": {
        "title": {
            "zh": "数字硬削波爆麦守卫",
            "en": "Digital Hard-Clipping Guard",
            "ja": "デジタルハードクリッピングガード",
            "ko": "디지털 하드 클리핑 왜곡 가드",
        },
        "pain_point": {
            "zh": "对 Clip% > 0.25% 的数字削波方波爆麦双向扣减 G1 与 G2，杜绝“响一点就赢”的失真误导。",
            "en": "Penalizes G1 & G2 for digital hard-clipping crackle (Clip% > 0.25%) so loud distortion never wins.",
            "ja": "Clip% > 0.25% のデジタル飽和・音割れを G1/G2 両面で減点し、音圧偏重の誤順位を防ぎます。",
            "ko": "Clip% > 0.25%의 디지털 클리핑 깨짐을 G1/G2 모두 감점해 음량만 큰 왜곡 음성의 우위를 차단합니다.",
        },
    },
    "cpps": {
        "title": {
            "zh": "临床 CPPS 沙哑 / 周期性崩塌守卫",
            "en": "Clinical CPPS Hoarseness Guard",
            "ja": "臨床 CPPS 嗄声・周期性低下ガード",
            "ko": "임상 CPPS 쉰소리 / 주기성 붕괴 가드",
        },
        "pain_point": {
            "zh": "采用 Praat 线性功率 CPPS 量化声码器沙哑与谐波失真（<9.5 dB 说话 / <8.5 dB 歌声），同时保护原声自带气声与伴奏歌声防误杀。",
            "en": "Flags vocoder hoarseness/periodicity loss via Praat CPPS (<9.5 dB speech / <8.5 dB singing) while protecting breathy sources & BGM.",
            "ja": "Praat CPPS でボコーダ嗄声・周期性崩れを検出しつつ、原音由来の息声や伴奏付き歌唱の誤減点を防ぎます。",
            "ko": "Praat CPPS로 보코더 쉰소리·주기성 붕괴를 잡되 원음의 숨소리 특성과 반주 가창은 보호합니다.",
        },
    },
    "vad_edge": {
        "title": {
            "zh": "VAD 切头截尾 / 边缘杂音守卫",
            "en": "VAD Edge-Chop & Leak Guard",
            "ja": "VAD 語頭/語尾切れ・エッジ雑音ガード",
            "ko": "VAD 앞뒤 잘림 / 경계 잡음 가드",
        },
        "pain_point": {
            "zh": "识别实时 VAD 门控误切句首起音、截断句尾音节及头尾 > -36 dBFS 残余杂音脉冲。",
            "en": "Catches abrupt VAD onset/tail syllable clipping and loud non-speech edge noise leaks (> -36 dBFS).",
            "ja": "VAD ゲートによる語頭・語尾の急激な途切れや -36 dBFS 超の前後エッジ雑音漏れを検出します。",
            "ko": "VAD 게이트의 어두·어미 음절 잘림과 -36 dBFS 초과 경계 잡음 누출을 포착합니다.",
        },
    },
    "bandwidth": {
        "title": {
            "zh": "高频带宽截断发闷否决",
            "en": "Narrowband Bandwidth Veto",
            "ja": "高域カットこもりガード",
            "ko": "고역 대역폭 절단 먹먹함 가드",
        },
        "pain_point": {
            "zh": "揪出 48 kHz 容器里伪装高清、实际 98% 能量在 5.2 kHz 以下的发闷窄带音频。",
            "en": "Exposes upsampled muffled audio disguised in 48 kHz files when 98% energy ends below 5.2 kHz.",
            "ja": "48 kHz 容器でも実効 98% 帯域が 5.2 kHz 未満の低域こもり音声を見抜きます。",
            "ko": "48 kHz 파일이라도 실제 98% 에너지가 5.2 kHz 미만인 먹먹한 협대역 음성을 가려냅니다.",
        },
    },
    "mid_hnr": {
        "title": {
            "zh": "中高频人声发糊(MidHNR)守卫",
            "en": "Mid-Band Clarity (MidHNR) Guard",
            "ja": "中高域濁り (MidHNR) ガード",
            "ko": "중고역 선명도 (MidHNR) 가드",
        },
        "pain_point": {
            "zh": "量化 0.7–3.5 kHz 核心共振峰谐噪比，专抓“带着痰感/湿糊涂抹”的发声不清。",
            "en": "Measures 0.7–3.5 kHz harmonic-to-noise ratio to catch muddy, phlegmy formant smear.",
            "ja": "0.7–3.5 kHz の調波対雑音比を計測し、こもった濁りや滲みを捉えます。",
            "ko": "0.7–3.5 kHz 핵심 포먼트의 조화 대 잡음비를 측정해 탁하고 뭉개진 발음을 잡아냅니다.",
        },
    },
    "wet_smear": {
        "title": {
            "zh": "气声与湿糊涂抹守卫",
            "en": "Wet-Breath Smear Guard",
            "ja": "息漏れ・湿った滲みガード",
            "ko": "습한 숨소리 / 뭉개짐 가드",
        },
        "pain_point": {
            "zh": "定位句首、换气处的非周期气声涂抹与清浊音门控拖尾。",
            "en": "Pinpoints breathy/wet articulation smear around onsets and voiced/unvoiced transitions.",
            "ja": "語頭やブレス付近の非周期な湿り滲みと有声/無声切替の尾引きを検出します。",
            "ko": "어두와 호흡 구간의 비주기적 습한 뭉개짐 및 유성/무성 전환 잔향을 포착합니다.",
        },
    },
    "tail_dip": {
        "title": {
            "zh": "跨引擎局部坏窗塌缩(Tail Dip)否决",
            "en": "Cross-Engine Tail-Dip Veto",
            "ja": "複数エンジン局所窓急落 (Tail Dip) ガード",
            "ko": "교차 엔진 국소 구간 급락 (Tail Dip) 가드",
        },
        "pain_point": {
            "zh": "跨 UTMOSv2 (<1.50)、SCOREQ (<1.75) 与 DistillMOS (<1.85) 联动捕捉局部崩坏坏窗，同时自动排除已被鲁棒共识压降的孤立离群引擎。",
            "en": "Catches severe local collapses across UTMOSv2 (<1.50), SCOREQ (<1.75), and DistillMOS (<1.85) while excluding dampened single-engine outliers.",
            "ja": "UTMOSv2 (<1.50)・SCOREQ (<1.75)・DistillMOS (<1.85) 横断で局所破綻を検出し、孤立外れ値エンジンは自動除外します。",
            "ko": "UTMOSv2(<1.50)·SCOREQ(<1.75)·DistillMOS(<1.85) 교차 감지로 국소 붕괴를 잡되 단일 이상치 엔진은 제외합니다.",
        },
    },
    "bottleneck_drag": {
        "title": {
            "zh": "非补偿性短板维度拖拽",
            "en": "Non-Compensatory Bottleneck Drag",
            "ja": "非補償ボトルネック次元ドラッグ",
            "ko": "비보상 약점 차원 드래그",
        },
        "pain_point": {
            "zh": "遵循人耳“短板效应”：当任一能力维度跌破 2.45 且落后均分 ≥ 0.85 时对总分施加最高 -0.28 拖拽，防止严重吞字或电音崩坏被高分项掩盖。",
            "en": "Enforces psychoacoustic weakest-link drag (up to -0.28 total) when any dimension falls below 2.45 with >=0.85 gap vs mean.",
            "ja": "いずれかの次元が 2.45 未満かつ平均比 0.85 以上低下した場合に総合点へ最大 -0.28 のドラッグを適用し、致命的欠陥の隠蔽を防ぎます。",
            "ko": "어느 한 차원이 2.45 미만이고 평균 대비 0.85 이상 뒤처질 때 총점에 최대 -0.28 드래그를 적용해 치명적 결함 은폐를 막습니다.",
        },
    },
    "robust_consensus": {
        "title": {
            "zh": "鲁棒共识离群引擎压降",
            "en": "Robust Consensus Outlier Dampening",
            "ja": "ロバスト合意・外れ値エンジン減衰",
            "ko": "강건 합의 이상치 엔진 감쇠",
        },
        "pain_point": {
            "zh": "当 ≥3 个引擎中仅单一模型虚高偏离中位数 > 0.85 时将其权重折算至 0.35×（若确有 DSP 瑕疵佐证，则豁免真实下跌的检测器）。",
            "en": "Dampens uncorroborated single-engine outlier spikes (>0.85 from median) to 0.35x weight while protecting DSP-corroborated drops.",
            "ja": "3 エンジン以上で単一モデルのみ中央値から >0.85 乖離した場合に重みを 0.35× へ減衰し、DSP 裏付けのある低下は保護します。",
            "ko": "3개 이상 엔진 중 단일 모델만 중앙값에서 >0.85 벗어날 때 가중치를 0.35×로 낮추되 DSP 근거가 있는 하락은 보호합니다.",
        },
    },
    "peak_end_coincidence": {
        "title": {
            "zh": "Peak-End 跨信号共现护盾",
            "en": "Peak-End Cross-Signal Coincidence Guard",
            "ja": "Peak-End クロス信号共起ガード",
            "ko": "Peak-End 교차 신호 동시발생 가드",
        },
        "pain_point": {
            "zh": "当神经尾窗下跌与 DSP 金属/嗡鸣/抽搐/沙哑/削波检测同时命中时叠加最高 0.35 共现罚分，贴合人耳峰终定律。",
            "en": "Applies up to 0.35 bounded penalty when neural tail dips coincide with DSP artifacts, matching human Peak-End perception.",
            "ja": "神経モデルの下位窓低下と DSP 欠陥検出が同時一致した際に最大 0.35 の共起減点を適用し、人間のピークエンド法則に整合させます。",
            "ko": "신경망 하위 창 하락과 DSP 결함 감지가 동시에 일치하면 최대 0.35 동시발생 감점을 적용해 인간 청감의 피크-엔드 법칙에 맞춥니다.",
        },
    },
}

_ENGINES_CATALOG_CACHE: Optional[Dict[str, Any]] = None


def build_engines_catalog_payload(force_refresh: bool = False) -> Dict[str, Any]:
    """Build full 21-engine showcase catalog + 17 Perceptual Veto & Consensus Guards."""
    global _ENGINES_CATALOG_CACHE
    if not force_refresh and _ENGINES_CATALOG_CACHE is not None:
        return copy.deepcopy(_ENGINES_CATALOG_CACHE)

    status_map: Dict[str, Dict[str, Any]] = {}
    try:
        from vc_eval.net_env import inspect_models_status

        for item in inspect_models_status():
            status_map[str(item.get("key") or "")] = item
    except Exception:
        status_map = {}

    plugins = get_all_plugins()
    engines_out: List[Dict[str, Any]] = []
    tier_counts = {"core": 0, "specialty": 0, "legacy": 0}
    default_mb = 0.0
    full_mb = 0.0

    for plugin in plugins:
        spec = plugin.spec
        key = str(spec.key)
        tier = get_engine_tier(key)
        tier_counts[tier] = tier_counts.get(tier, 0) + 1
        col0 = spec.score_columns[0] if spec.score_columns else None
        group_key = str(col0.group) if col0 else "naturalness"
        group_code = {"naturalness": "G1", "acoustic": "G2", "intelligibility": "G3", "stability": "G4"}.get(group_key, "G1")
        st = status_map.get(key, {})
        size_mb = round(float(st.get("size_mb") or 0.0), 1)
        ready = bool(st.get("ready", False))
        if tier == "core":
            default_mb += size_mb
        full_mb += size_mb

        meta = _ENGINE_CATALOG_META.get(key, {})
        accel_tag = str(meta.get("accel_tag") or ("GPU FP16" if spec.supports_cuda else "CPU"))
        engines_out.append({
            "key": key,
            "name": str(spec.name),
            "tier": tier,
            "group": group_key,
            "group_code": group_code,
            "org": str(meta.get("org") or spec.upstream_repo or "Voice Eval Lab"),
            "upstream_repo": str(spec.upstream_repo or ""),
            "venue_badge": dict(meta.get("venue_badge") or {"zh": spec.source_label, "en": spec.source_label}),
            "headline": dict(meta.get("headline") or {"zh": spec.desc, "en": spec.desc}),
            "superpower": dict(meta.get("superpower") or {"zh": spec.desc, "en": spec.desc}),
            "pain_point": dict(meta.get("pain_point") or {"zh": spec.desc, "en": spec.desc}),
            "metrics_output": list(meta.get("metrics_output") or [c.key for c in spec.score_columns]),
            "accel_tag": accel_tag,
            "language_badge": str(spec.language_badge or "全球通用"),
            "ready": ready,
            "size_mb": size_mb,
            "replaced_by": str(meta.get("replaced_by") or ""),
            "evolution_reason": dict(meta.get("evolution_reason") or {"zh": "", "en": ""}),
        })

    veto_out: List[Dict[str, Any]] = []
    for rule in PERCEPTUAL_VETO_RULES:
        rk = str(rule["key"])
        vm = _VETO_RULE_META.get(rk, {})
        veto_out.append({
            "key": rk,
            "title": dict(vm.get("title") or {"zh": rk, "en": rk}),
            "trigger": str(rule["trigger"]),
            "max_penalty": str(rule["max_penalty"]),
            "groups": list(rule["groups"]),
            "pain_point": dict(vm.get("pain_point") or {"zh": str(rule["trigger"]), "en": str(rule["trigger"])}),
        })
    # Append the 2 Rank-Alignment Consensus & Peak-End guards from vc_eval/scoring.py
    veto_out.append({
        "key": "robust_consensus",
        "title": dict(_VETO_RULE_META["robust_consensus"]["title"]),
        "trigger": "Deviation > 0.85 & Peer Spread ≤ 0.45",
        "max_penalty": "0.35× Outlier Weight",
        "groups": ["naturalness", "acoustic"],
        "pain_point": dict(_VETO_RULE_META["robust_consensus"]["pain_point"]),
    })
    veto_out.append({
        "key": "peak_end_coincidence",
        "title": dict(_VETO_RULE_META["peak_end_coincidence"]["title"]),
        "trigger": "Tail Dip + DSP Artifact Hit",
        "max_penalty": "-0.35 (G1) / -0.30 (G2)",
        "groups": ["naturalness", "acoustic"],
        "pain_point": dict(_VETO_RULE_META["peak_end_coincidence"]["pain_point"]),
    })

    # Grounded architectural footprint figures (v0.46.0 Slim Core: ~4.96 GB vs ~11.84 GB legacy full)
    default_gb = 4.96
    full_gb = 11.84
    saved_pct = 58
    payload = {
        "ok": True,
        "summary": {
            "core": tier_counts.get("core", 11),
            "specialty": tier_counts.get("specialty", 3),
            "legacy": tier_counts.get("legacy", 7),
            "total": len(engines_out),
            "veto_rules": len(veto_out),
            "default_footprint_gb": default_gb,
            "full_footprint_gb": full_gb,
            "footprint_saved_pct": saved_pct,
        },
        "groups": copy.deepcopy(_GROUP_ARCH_CATALOG),
        "engines": engines_out,
        "veto_rules": veto_out,
    }
    _ENGINES_CATALOG_CACHE = copy.deepcopy(payload)
    return payload


def build_rules_breakdown_payload(
    cfg_override: Optional[dict] = None,
    w_nat: Optional[float] = None,
    w_aco: Optional[float] = None,
    w_int: Optional[float] = None,
    w_sta: Optional[float] = None,
    content_type: Optional[str] = None,
    deid_mode: Optional[str] = None,
) -> Dict[str, Any]:
    """Build live effective engine weights, veto guards, grade bands, and presets breakdown."""
    cfg = copy.deepcopy(cfg_override) if isinstance(cfg_override, dict) else _load_base_cfg()
    rt = cfg.setdefault("runtime", {})
    eff_ctype = str(content_type or rt.get("content_type") or "speech").strip().lower()
    if eff_ctype not in ("speech", "singing"):
        eff_ctype = "speech"
    rt["content_type"] = eff_ctype

    dg = cfg.setdefault("deid_gate", {})
    eff_deid = str(deid_mode or dg.get("mode") or "standard").strip().lower()
    if eff_deid not in ("standard", "mild_beautify"):
        eff_deid = "standard"
    dg["mode"] = eff_deid

    weights_override: Optional[Dict[str, float]] = None
    if any(v is not None for v in (w_nat, w_aco, w_int, w_sta)):
        base_w = cfg.get("weights") or {"naturalness": 0.30, "acoustic": 0.30, "intelligibility": 0.20, "stability": 0.20}
        raw_w = {
            "naturalness": max(0.0, float(w_nat if w_nat is not None else base_w.get("naturalness", 0.30))),
            "acoustic": max(0.0, float(w_aco if w_aco is not None else base_w.get("acoustic", 0.30))),
            "intelligibility": max(0.0, float(w_int if w_int is not None else base_w.get("intelligibility", 0.20))),
            "stability": max(0.0, float(w_sta if w_sta is not None else base_w.get("stability", 0.20))),
        }
        wsum = sum(raw_w.values())
        if wsum > 0:
            weights_override = {k: round(v / wsum, 4) for k, v in raw_w.items()}
            cfg["weights"] = dict(weights_override)

    bd = compute_effective_weight_breakdown(cfg, weights_override=weights_override, content_type=eff_ctype)
    catalog = build_engines_catalog_payload()
    return {
        "ok": True,
        "content_type": str(bd.get("content_type") or eff_ctype),
        "deid_mode": eff_deid,
        "group_weights": dict(bd.get("group_weights") or {}),
        "effective_group_weights": dict(bd.get("effective_group_weights") or {}),
        "active_engine_count": int(bd.get("active_engine_count") or 0),
        "total_engine_count": int(bd.get("total_engine_count") or 0),
        "g3_has_asr": bool(bd.get("g3_has_asr", True)),
        "g3_acoustic_clarity_total_pct": float(bd.get("g3_acoustic_clarity_total_pct") or 0.0),
        "rows": list(bd.get("rows") or []),
        "veto_rules": list(catalog.get("veto_rules") or []),
        "grades": copy.deepcopy(RULES_GRADE_THRESHOLDS),
        "presets": copy.deepcopy(RULES_PRESETS),
    }


def load_rank_audit_payload() -> Dict[str, Any]:
    """Load perceptual rank alignment audit with graceful fallback if module is absent."""
    try:
        from vc_eval.rank_audit import run_perceptual_rank_audit

        raw = run_perceptual_rank_audit()
        if isinstance(raw, dict):
            drift_v = raw.get("repeatability_drift", raw.get("repeat_drift", 0.0))
            summary = raw.get("summary")
            if not isinstance(summary, dict) or not summary:
                summary = {
                    "passed": raw.get("passed", 0),
                    "total": raw.get("total", 12),
                    "kendall_tau": raw.get("kendall_tau"),
                    "pairwise_agreement_pct": raw.get("pairwise_agreement_pct"),
                    "repeat_drift": drift_v,
                }
            return {"ok": True, "available": True, "summary": summary, "repeat_drift": drift_v, **raw}
    except ImportError:
        pass
    except Exception as exc:
        return {"ok": False, "available": False, "error": str(exc), "summary": {}, "cases": []}
    return {
        "ok": True,
        "available": False,
        "summary": {"passed": 0, "total": 12, "kendall_tau": None, "pairwise_agreement_pct": None, "repeat_drift": 0.0},
        "cases": [],
    }


def build_latency_demo_payload() -> Dict[str, Any]:
    """Build deterministic, neutral offline demo data for the static Web Latency Lab."""
    from vc_eval.latency import protocol as latency_protocol

    demo_phrases = latency_protocol.PHRASES
    demo_offsets = [81.0, 84.5, 83.0, 86.2, 85.0, 79.4, 88.1, 84.5, 91.2, 86.0]
    events = []
    for idx, ((at_sec, text), lag_ms) in enumerate(zip(demo_phrases, demo_offsets), start=1):
        in_s = round(float(at_sec) + 0.18, 3)
        out_s = round(in_s + lag_ms / 1000.0, 4)
        events.append({
            "index": idx,
            "phrase_at_s": at_sec,
            "phrase": text,
            "input_qpc_seconds": in_s,
            "output_qpc_seconds": out_s,
            "delay_ms": lag_ms,
            "lag_ms": lag_ms,
            "peak_db": round(-14.2 + (idx % 3) * 1.1, 1),
        })

    sample_condition = {
        "computer": "Lab-Workstation-A",
        "software_version": f"VoiceEvalLab/{__version__}",
        "voice_settings": "Studio Clean / Low-Latency",
        "batch": "demo-bench-r1",
    }
    sample_ctx = {
        "protocol_id": latency_protocol.PROTOCOL_ID,
        "app_version": __version__,
        "protocol": latency_protocol.PROTOCOL,
        "protocol_seconds": 60,
        "analyzer_version": latency_protocol.ANALYZER_VERSION,
        "condition": sample_condition,
        "machine": {"os": "Windows-11 (Demo)", "cpu": "Demo 8C/16T", "memory_gib": 32.0},
        "protocol_execution": "manual_guided_unverified",
    }
    sample_latency: Dict[str, Any] = {
        "ok": True,
        "status": "estimated",
        "method": "qpc_onset_alignment",
        "metric_kind": "matched_onset_median",
        "protocol_id": latency_protocol.PROTOCOL_ID,
        "protocol_check": {
            "standard": True,
            "message": f"{latency_protocol.PROTOCOL_ID} · 60 秒标准录制完整（人工朗读未自动验证）",
        },
        "analyzer_version": latency_protocol.ANALYZER_VERSION,
        "latency_ms": 84.5,
        "median_ms": 84.5,
        "mean_ms": 84.9,
        "p95_ms": 90.0,
        "min_ms": 79.4,
        "max_ms": 91.2,
        "range_ms": 11.8,
        "matched_events": 10,
        "coverage": 1.0,
        "envelope": {
            "correlation": 0.946,
            "delay_ms": 85.0,
        },
        "message": "QPC 起音估计完成（静态演示样本，10/10 段语音已匹配，含未校准系统声学/采集链路）。",
        "limitations": (
            "演示数据用于离线展示与报告结构预览；真实测量请连接本地 Windows WASAPI 双路或上传双轨 WAV。"
            " 协议合规仅表示录制满足 60 秒时长，无法验证测试者是否严格按提示时间朗读。"
        ),
        "events": events,
        "clock_diagnostics": {
            "input": {"qpc_wraps": 0, "jitter_p01_p99_ms": 0.38, "offset_drift_ms": 0.14, "system_epoch_plausible": True},
            "output": {"qpc_wraps": 0, "jitter_p01_p99_ms": 0.44, "offset_drift_ms": 0.19, "system_epoch_plausible": True},
        },
        "source_sha256": {
            "input.wav": "000000000000000000000000000000000000000000000000000000000000d101",
            "output.wav": "000000000000000000000000000000000000000000000000000000000000d102",
            "session.json": "000000000000000000000000000000000000000000000000000000000000d103",
        },
        "test_context": sample_ctx,
    }
    sample_manifest: Dict[str, Any] = {
        "id": "demo-vel-mic-60s",
        "created_local": "2026-12-11 20:00:00",
        "elapsed_wall_seconds": 60.0,
        "status": "completed",
        "mode": "dual_endpoint",
        "streams": {
            "input": {"device": {"name": "Physical Studio Microphone (Demo)"}},
            "output": {"device": {"name": "Virtual Voice Pipeline Mic (Demo)"}},
        },
        "test_context": sample_ctx,
    }

    sessions = [
        {
            "id": "demo-vel-mic-60s",
            "created": "2026-12-11 20:00:00",
            "seconds": 60.0,
            "status": "completed",
            "mode": "dual_endpoint",
            "input": "Physical Studio Microphone (Demo)",
            "output": "Virtual Voice Pipeline Mic (Demo)",
            "test_context": sample_ctx,
            "result_label": latency_protocol.result_label(sample_latency),
            "analysis": sample_latency,
            "files": ["input.wav", "output.wav", "session.json", "latency.json", "report.html"],
        },
        {
            "id": "demo-vel-mic-60s-r2",
            "created": "2026-12-11 19:54:12",
            "seconds": 60.0,
            "status": "completed",
            "mode": "dual_endpoint",
            "input": "Physical Studio Microphone (Demo)",
            "output": "Virtual Voice Pipeline Mic (Demo)",
            "test_context": sample_ctx,
            "result_label": latency_protocol.result_label({"status": "estimated"}),
            "analysis": {
                **sample_latency,
                "latency_ms": 87.0,
                "median_ms": 87.0,
                "p95_ms": 94.0,
                "envelope_corr": 0.938,
            },
            "files": ["input.wav", "output.wav", "session.json", "latency.json", "report.html"],
        },
        {
            "id": "demo-dual-wav-hq",
            "created": "2026-12-11 19:40:05",
            "seconds": 60.0,
            "status": "completed",
            "mode": "dual_wav",
            "input": "ref_input.wav",
            "output": "vc_high_quality.wav",
            "test_context": {
                **sample_ctx,
                "condition": {**sample_condition, "voice_settings": "High Quality / Deep Pitch", "batch": "demo-bench-hq"},
            },
            "result_label": latency_protocol.result_label({"status": "approximate", "method": "dual_wav_envelope_xcorr"}),
            "analysis": {
                **sample_latency,
                "status": "approximate",
                "method": "dual_wav_envelope_xcorr",
                "latency_ms": 118.2,
                "median_ms": 118.2,
                "p95_ms": 124.6,
                "envelope_corr": 0.912,
                "envelope_delay_ms": 118.2,
            },
            "files": ["input.wav", "output.wav", "session.json", "latency.json", "report.html"],
        },
    ]

    batch_summary = [
        {"batch": "demo-bench-hq", "count": 1, "valid_count": 1, "median_ms": 118.2, "min_ms": 118.2, "max_ms": 118.2},
        {"batch": "demo-bench-r1", "count": 2, "valid_count": 2, "median_ms": 85.8, "min_ms": 84.5, "max_ms": 87.0},
    ]

    return {
        "ok": True,
        "mode": "static",
        "state": {
            "ok": True,
            "capture_supported": False,
            "status": "idle",
            "input_db": -90.0,
            "output_db": -90.0,
            "elapsed_sec": 0.0,
            "duration_sec": 60,
            "active_phrase_index": None,
            "active_session": "demo-vel-mic-60s",
            "input_packets": 0,
            "output_packets": 0,
            "message": "静态演示模式：当前显示预置 60 秒测速样本；请在本地 Web Studio 上传双轨 WAV/ZIP 或运行 Windows WASAPI 实时采集。",
            "last_error": None,
            "settings": sample_condition,
            "protocol": latency_protocol.PROTOCOL,
        },
        "protocol": latency_protocol.PROTOCOL,
        "protocol_text": latency_protocol.protocol_text(),
        "sessions": sessions,
        "batch_summary": batch_summary,
        "sample_session": {
            "ok": True,
            "id": "demo-vel-mic-60s",
            "session": sample_manifest,
            "latency": sample_latency,
            "result_label": latency_protocol.result_label(sample_latency),
            "input_audio_url": None,
            "output_audio_url": None,
            "files": ["input.wav", "output.wav", "session.json", "latency.json", "report.html"],
        },
    }


def export_static_web_arena(out_dir: str | Path, showcase_cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Export a 100% standalone static web arena folder deployable to GitHub Pages or any CDN."""
    dest = Path(out_dir).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    media_dest = dest / "media"
    media_dest.mkdir(parents=True, exist_ok=True)

    payload = build_showcase_payload(
        showcase_cfg=showcase_cfg,
        media_dir=media_dest,
        media_url_prefix="media",
        force_refresh=True,
    )
    rank_audit = load_rank_audit_payload()
    engines_catalog = build_engines_catalog_payload()
    rules_breakdown = build_rules_breakdown_payload()
    latency_demo = build_latency_demo_payload()

    static_data = {
        "version": __version__,
        "mode": "static",
        "brand": payload["brand"],
        "scenarios": payload["scenarios"],
        "rank_audit": rank_audit,
        "engines_catalog": engines_catalog,
        "rules_breakdown": rules_breakdown,
        "latency_demo": latency_demo,
    }
    static_js = (
        'window.__VC_EVAL_RUNTIME_MODE__ = "static";\n'
        + "window.__VC_EVAL_STATIC_DATA__ = "
        + json.dumps(static_data, ensure_ascii=False, indent=2)
        + ";\n"
    )
    (dest / "static_data.js").write_text(static_js, encoding="utf-8")

    copied_files: List[str] = ["static_data.js"]
    for asset_name in ("index.html", "styles.css", "app.js", "listening.html"):
        src_asset = STATIC_DIR / asset_name
        if src_asset.is_file():
            shutil.copy2(src_asset, dest / asset_name)
            copied_files.append(asset_name)

    # Inject static runtime mode meta strictly AFTER shutil.copy2 finishes so it is never overwritten.
    index_path = dest / "index.html"
    if index_path.is_file():
        idx_html = index_path.read_text(encoding="utf-8")
        meta_tag = '<meta name="vc-eval-runtime-mode" content="static" />'
        if 'name="vc-eval-runtime-mode"' not in idx_html:
            if "<head>" in idx_html:
                idx_html = idx_html.replace("<head>", f"<head>\n  {meta_tag}", 1)
            else:
                idx_html = f"{meta_tag}\n{idx_html}"
            index_path.write_text(idx_html, encoding="utf-8")

    wav_count = sum(1 for _ in media_dest.rglob("*.wav"))
    return {
        "out_dir": str(dest),
        "files": copied_files,
        "scenario_count": len(payload["scenarios"]),
        "media_count": wav_count,
    }
