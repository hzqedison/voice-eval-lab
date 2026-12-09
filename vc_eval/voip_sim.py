"""Real-time VoIP / Discord / Game-chat Opus compression simulator via PyAV (`libopus`).

Allows R&D teams to measure how well a voice-changer output survives real-world platform compression
(Discord 32k/64k, In-Game VoIP 24k, TikTok/Douyu Live 48k) vs offline clean studio WAV playback.
"""

from __future__ import annotations

import io
from typing import Any, Dict, Optional, Tuple

import av
import librosa
import numpy as np
from scipy import signal as sps

from .audio_io import resample_deterministic

VOIP_PROFILES: Dict[str, Dict[str, Any]] = {
    "none": {"bitrate": 0, "bandlimit_hz": None, "target_rms_db": None, "application": "audio", "loss_pct": 0.0},
    "discord_32k": {"bitrate": 32000, "bandlimit_hz": None, "target_rms_db": None, "application": "voip", "loss_pct": 0.0},
    "discord_64k": {"bitrate": 64000, "bandlimit_hz": None, "target_rms_db": None, "application": "audio", "loss_pct": 0.0},
    "game_voip_24k": {"bitrate": 24000, "bandlimit_hz": (240.0, 6800.0), "target_rms_db": None, "application": "voip", "loss_pct": 0.0},
    "tiktok_live_48k": {"bitrate": 48000, "bandlimit_hz": None, "target_rms_db": -16.0, "application": "audio", "loss_pct": 0.0},
    "discord_32k_loss5": {"bitrate": 32000, "bandlimit_hz": None, "target_rms_db": None, "application": "voip", "loss_pct": 5.0},
    "game_voip_24k_loss10": {"bitrate": 24000, "bandlimit_hz": (240.0, 6800.0), "target_rms_db": None, "application": "voip", "loss_pct": 10.0},
}


def _apply_burst_packet_loss_plc(wav_48k: np.ndarray, loss_pct: float, seed: int = 42) -> np.ndarray:
    """Apply Gilbert-Elliott 20ms frame packet loss + smooth PLC attenuation/decay concealment."""
    pct = float(loss_pct or 0.0)
    if pct <= 0.0 or len(wav_48k) < 960:
        return wav_48k
    frame_len = 960  # 20ms @ 48kHz
    n_f = len(wav_48k) // frame_len
    if n_f < 2:
        return wav_48k
    out = np.array(wav_48k, dtype=np.float32, copy=True)
    p_target = min(0.50, max(0.0, pct / 100.0))
    # Gilbert-Elliott bursty transition probs: p_gb (enter loss burst), p_bg (exit loss burst, mean burst ~1.6 frames)
    p_bg = 0.62
    p_gb = (p_target * p_bg) / max(1e-6, 1.0 - p_target)
    rng = np.random.default_rng(int(seed))
    in_bad = False
    fade = np.linspace(1.0, 0.08, frame_len, dtype=np.float32)
    for fi in range(n_f):
        u = float(rng.random())
        if in_bad:
            in_bad = u >= p_bg
        else:
            in_bad = u < p_gb
        if in_bad and fi >= 1:
            st = fi * frame_len
            ed = st + frame_len
            prev_blk = out[(fi - 1) * frame_len : st]
            out[st:ed] = prev_blk * fade * 0.65
    return out


def _apply_bandlimit_and_gain(wav_48k: np.ndarray, profile_cfg: Dict[str, Any]) -> np.ndarray:
    y = np.asarray(wav_48k, dtype=np.float64).reshape(-1)
    bl = profile_cfg.get("bandlimit_hz")
    if bl and len(bl) == 2:
        lo, hi = float(bl[0]), float(bl[1])
        sos = sps.butter(4, [lo, min(hi, 22000.0)], btype="bandpass", fs=48000, output="sos")
        y = sps.sosfiltfilt(sos, y)

    t_db = profile_cfg.get("target_rms_db")
    if t_db is not None and len(y) > 480:
        cur_rms = float(np.sqrt(np.mean(y ** 2) + 1e-12))
        if cur_rms > 1e-5:
            tgt_rms = 10.0 ** (float(t_db) / 20.0)
            gain = min(4.0, tgt_rms / cur_rms)
            y = np.tanh(y * gain * 0.92) / 0.92
    return np.clip(y, -0.98, 0.98).astype(np.float32)


def _opus_roundtrip_48k(wav_48k: np.ndarray, bitrate: int, application: str = "voip") -> np.ndarray:
    """In-memory OGG/Opus encode + decode at 48 kHz using exact 960-sample (20ms) frames."""
    n_orig = len(wav_48k)
    if n_orig == 0:
        return wav_48k
    frame_samples = 960
    pad_tail = (frame_samples - (n_orig % frame_samples)) % frame_samples
    # Append extra trailing frame to ensure flush never drops final active speech
    wav_padded = np.pad(wav_48k, (0, pad_tail + frame_samples))
    pcm16 = np.clip(wav_padded * 32767.0, -32768.0, 32767.0).astype(np.int16)

    buf = io.BytesIO()
    with av.open(buf, mode="w", format="ogg") as container:
        stream = container.add_stream("libopus", rate=48000)
        stream.layout = "mono"
        stream.bit_rate = int(bitrate)
        if hasattr(stream, "options") and isinstance(stream.options, dict):
            try:
                stream.options = {"application": application}
            except Exception:
                pass
        for st in range(0, len(pcm16), frame_samples):
            blk = pcm16[st : st + frame_samples][None, :]
            frame = av.AudioFrame.from_ndarray(blk, format="s16", layout="mono")
            frame.sample_rate = 48000
            for pkt in stream.encode(frame):
                container.mux(pkt)
        for pkt in stream.encode(None):
            container.mux(pkt)

    buf.seek(0)
    chunks = []
    with av.open(buf, mode="r", format="ogg") as container:
        dec_stream = container.streams.audio[0]
        resampler = av.AudioResampler(format="flt", layout="mono", rate=48000)
        for pkt in container.demux(dec_stream):
            for frame in pkt.decode():
                for rf in resampler.resample(frame):
                    chunks.append(rf.to_ndarray().reshape(-1))
        try:
            for frame in dec_stream.decode(None):
                for rf in resampler.resample(frame):
                    chunks.append(rf.to_ndarray().reshape(-1))
        except Exception:
            pass
        try:
            for rf in resampler.resample(None):
                chunks.append(rf.to_ndarray().reshape(-1))
        except Exception:
            pass

    if not chunks:
        return wav_48k
    dec = np.concatenate(chunks).astype(np.float32)

    # Align Opus pre-skip / codec lookahead delay against reference using active-speech window if leading silence exists
    probe_n = min(len(wav_48k), len(dec), 48000 * 3)
    if probe_n >= 2048:
        abs_ref = np.abs(wav_48k)
        pk_pos = int(np.argmax(abs_ref)) if len(abs_ref) else 0
        win_st = max(0, min(len(wav_48k) - probe_n, pk_pos - probe_n // 3))
        ref_seg = wav_48k[win_st : win_st + probe_n].astype(np.float64)
        dec_seg = dec[win_st : min(len(dec), win_st + probe_n + 1024)].astype(np.float64)
        if len(dec_seg) >= len(ref_seg) and np.std(ref_seg) > 1e-6:
            xc = sps.correlate(dec_seg, ref_seg, mode="valid")
            if len(xc) > 0:
                lag = int(np.argmax(xc))
                if 0 <= lag < len(dec):
                    dec = dec[lag:]

    if len(dec) >= n_orig:
        return np.clip(dec[:n_orig], -1.0, 1.0).astype(np.float32)
    return np.clip(np.pad(dec, (0, n_orig - len(dec))), -1.0, 1.0).astype(np.float32)


def simulate_voip_chain(
    wav: np.ndarray,
    sr: int,
    profile: str = "discord_32k",
    packet_loss_pct: Optional[float] = None,
    seed: int = 42,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Apply real-time VoIP codec roundtrip (+ optional Gilbert-Elliott packet loss) and return `(processed_wav_at_sr, metrics_dict)`."""
    prof = str(profile or "none").strip().lower()
    if prof not in VOIP_PROFILES or prof == "none":
        return np.asarray(wav, dtype=np.float32), {"voip_profile": "none"}

    pcfg = VOIP_PROFILES[prof]
    loss_pct = float(packet_loss_pct if packet_loss_pct is not None else pcfg.get("loss_pct", 0.0))
    orig = np.asarray(wav, dtype=np.float32).reshape(-1)
    wav_48k = orig if int(sr) == 48000 else resample_deterministic(orig, int(sr), 48000)

    pre = _apply_bandlimit_and_gain(wav_48k, pcfg)
    post_48k = _opus_roundtrip_48k(pre, bitrate=int(pcfg["bitrate"]), application=str(pcfg["application"]))
    if loss_pct > 0.0:
        post_48k = _apply_burst_packet_loss_plc(post_48k, loss_pct=loss_pct, seed=seed)

    # Compute HF retention (3-8 kHz) and coding SNR proxy after codec roundtrip
    hf_ret_pct = 100.0
    coding_snr_db = 40.0
    if len(wav_48k) >= 2048 and len(post_48k) == len(wav_48k):
        S_ref = np.abs(librosa.stft(wav_48k, n_fft=2048, hop_length=512)) ** 2
        S_pst = np.abs(librosa.stft(post_48k, n_fft=2048, hop_length=512)) ** 2
        f = librosa.fft_frequencies(sr=48000, n_fft=2048)
        hf_m = (f >= 3000.0) & (f <= 8000.0)
        e_ref = float(np.sum(S_ref[hf_m, :]) + 1e-12)
        e_pst = float(np.sum(S_pst[hf_m, :]))
        hf_ret_pct = round(float(np.clip(e_pst / e_ref * 100.0, 0.0, 130.0)), 1)

        sig_pow = float(np.sum(pre.astype(np.float64) ** 2) + 1e-12)
        err_pow = float(np.sum((pre.astype(np.float64) - post_48k.astype(np.float64)) ** 2) + 1e-12)
        coding_snr_db = round(float(np.clip(10.0 * np.log10(sig_pow / err_pow), -10.0, 45.0)), 2)

    out_wav = post_48k if int(sr) == 48000 else resample_deterministic(post_48k, 48000, int(sr))
    if len(out_wav) >= len(orig):
        out_wav = out_wav[: len(orig)]
    else:
        out_wav = np.pad(out_wav, (0, len(orig) - len(out_wav)))

    return out_wav.astype(np.float32), {
        "voip_profile": prof,
        "voip_bitrate_kbps": int(pcfg["bitrate"]) // 1000,
        "voip_packet_loss_pct": round(loss_pct, 1),
        "voip_codec": "opus",
        "voip_hf_retention_pct": hf_ret_pct,
        "voip_coding_snr_db": coding_snr_db,
    }
