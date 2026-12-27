"""Deterministic audio loading (PyAV for compressed formats, soundfile for lossless) & DSP health checks."""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
from dataclasses import dataclass
from math import gcd
from pathlib import Path
from typing import Any, Callable, Dict, List, Sequence, Tuple

import numpy as np
import soundfile as sf


LOSSLESS_EXTS = {".wav", ".flac", ".aiff", ".aif"}
AUDIO_ONLY_EXTS = {".wav", ".mp3", ".flac", ".m4a", ".ogg", ".aac", ".opus", ".wma", ".aiff", ".aif"}
VIDEO_EXTS = {".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".flv", ".ts", ".3gp", ".wmv"}
MEDIA_EXTS = AUDIO_ONLY_EXTS | VIDEO_EXTS
AUDIO_EXTS = MEDIA_EXTS


def is_video_file(path: str | Path) -> bool:
    """Return True when the file extension belongs to a video container."""
    return Path(path).suffix.lower() in VIDEO_EXTS


@dataclass
class AudioData:
    path: str
    name: str
    waveform_16k: np.ndarray  # float32 mono [-1, 1] @ 16kHz
    waveform_orig: np.ndarray  # float32 mono [-1, 1] @ orig_sr
    orig_sr: int
    duration_sec: float
    wav16k_path: str  # canonical PCM16 16kHz wav for deterministic model I/O
    wav48k_path: str  # canonical PCM16 48kHz wav for NISQA
    media_info: Dict[str, Any] | None = None


def probe_media_info(path: str) -> Dict[str, Any]:
    """Inspect container & first audio stream metadata safely via PyAV without decoding video."""
    p = Path(path)
    ext_upper = p.suffix.lstrip(".").upper() or "UNKNOWN"
    info: Dict[str, Any] = {
        "is_video": is_video_file(p),
        "container": ext_upper,
        "audio_codec": ext_upper,
        "audio_streams": 1,
        "has_video_stream": is_video_file(p),
        "channels": 1,
        "sample_rate": 0,
        "bit_rate_kbps": None,
        "multi_track_note": "",
    }
    try:
        import av

        with av.open(str(p)) as container:
            n_audio = len(container.streams.audio)
            has_vid = len(container.streams.video) > 0
            fmt_name = str(getattr(container.format, "name", "") or ext_upper).split(",")[0].strip().upper()
            info["container"] = ext_upper if ext_upper in {"MP4", "MOV", "MKV", "WEBM", "AVI", "FLV", "TS", "M4V", "M4A", "WAV", "FLAC"} else fmt_name
            info["audio_streams"] = int(n_audio)
            info["has_video_stream"] = bool(has_vid)
            info["is_video"] = bool(is_video_file(p) or (p.suffix.lower() not in AUDIO_ONLY_EXTS and has_vid))
            if n_audio > 0:
                a0 = container.streams.audio[0]
                codec_name = str(getattr(a0.codec_context, "name", "") or ext_upper).upper()
                info["audio_codec"] = codec_name
                info["channels"] = int(getattr(a0, "channels", None) or 1)
                info["sample_rate"] = int(getattr(a0, "rate", None) or 0)
                br = getattr(a0, "bit_rate", None) or getattr(container, "bit_rate", None)
                if br and br > 0:
                    info["bit_rate_kbps"] = round(float(br) / 1000.0, 1)
            if n_audio > 1:
                info["multi_track_note"] = f"检测到 {n_audio} 条音轨，已默认使用第 1 条音轨"
    except Exception:
        pass
    return info


def _decode_with_pyav(path: str, target_sr: int | None = None) -> Tuple[np.ndarray, int]:
    """Full-fidelity deterministic decoding via FFmpeg (PyAV); demuxes audio-only & skips video frames."""
    import av

    with av.open(str(path)) as container:
        if not container.streams.audio:
            raise ValueError(f"该视频/媒体文件不包含有效音轨: {path}")
        stream = container.streams.audio[0]
        orig_sr = int(stream.rate or 48000)
        out_sr = int(target_sr or orig_sr)
        resampler = av.AudioResampler(format="flt", layout="mono", rate=out_sr)

        chunks = []
        for packet in container.demux(stream):
            try:
                frames = packet.decode()
            except av.error.InvalidDataError:
                continue
            except Exception:
                continue
            for frame in frames:
                for rf in resampler.resample(frame):
                    chunks.append(rf.to_ndarray().reshape(-1))
        # Flush internal codec & resampler buffers safely
        try:
            for frame in stream.decode(None):
                for rf in resampler.resample(frame):
                    chunks.append(rf.to_ndarray().reshape(-1))
        except Exception:
            pass
        for rf in resampler.resample(None):
            chunks.append(rf.to_ndarray().reshape(-1))

    if not chunks:
        raise ValueError(f"无法从媒体中解码有效音频帧: {path}")
    wav = np.nan_to_num(np.concatenate(chunks).astype(np.float32), nan=0.0, posinf=1.0, neginf=-1.0)
    return np.clip(wav, -1.0, 1.0), orig_sr


LOSSY_PLAYBACK_EXTS = {".mp3", ".m4a", ".aac", ".ogg", ".opus", ".wma"}


def ensure_playable_audio_path(path: str) -> str:
    """Return a canonical PCM16 stereo/mono WAV path for QMediaPlayer; skips bypass for float/exotic WAVs."""
    p = Path(path).resolve()
    if not p.is_file():
        return str(p)
    if p.suffix.lower() == ".wav" and not is_video_file(p):
        try:
            info = sf.info(str(p))
            if (
                str(getattr(info, "subtype", "")).upper() == "PCM_16"
                and 16000 <= int(getattr(info, "samplerate", 0) or 0) <= 48000
                and int(getattr(info, "channels", 0) or 0) in (1, 2)
            ):
                return str(p)
        except Exception:
            pass
    st = p.stat()
    cache_dir = Path(tempfile.gettempdir()) / "vc_eval_audition_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = hashlib.md5(f"{p}|{st.st_mtime_ns}|{st.st_size}".encode("utf-8")).hexdigest()[:16]
    cached_wav = cache_dir / f"v2_st_{key}.wav"
    if cached_wav.is_file() and cached_wav.stat().st_size > 44:
        return str(cached_wav)
    orig, orig_sr = load_audio_single(str(p), target_sr=None)
    play_sr = orig_sr if 16000 <= orig_sr <= 48000 else 48000
    wav_play = orig if play_sr == orig_sr else resample_deterministic(orig, orig_sr, play_sr)
    stereo = np.column_stack([wav_play, wav_play]).astype(np.float32, copy=False)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=cache_dir, prefix=f".v2_st_{key}_", suffix=".wav", delete=False
        ) as tf:
            tmp_path = Path(tf.name)
        sf.write(str(tmp_path), stereo, play_sr, subtype="PCM_16")
        try:
            os.replace(str(tmp_path), str(cached_wav))
            tmp_path = None
        except PermissionError:
            # Concurrent Windows reader/writer already populated cached_wav
            if not (cached_wav.is_file() and cached_wav.stat().st_size > 44):
                raise
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
    return str(cached_wav)


def extract_audio_tracks_to_wav(
    inputs: str | Path | Sequence[str | Path],
    out_dir: str | Path,
    target_sr: int = 48000,
    on_progress: Callable[[int, str], None] | None = None,
) -> Dict[str, Any]:
    """Batch-extract first audio tracks from video/media files into canonical PCM16 WAV files."""
    if isinstance(inputs, (str, Path)):
        src_p = Path(inputs)
        if src_p.is_dir():
            files = sorted(f for f in src_p.rglob("*") if f.is_file() and is_video_file(f))
        elif src_p.is_file():
            files = [src_p]
        else:
            files = []
    else:
        files = [Path(x) for x in inputs if Path(x).is_file()]

    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    extracted: List[Dict[str, Any]] = []
    failed: List[Dict[str, str]] = []
    multi_track_notes: List[str] = []

    total = max(1, len(files))
    for idx, fp in enumerate(files, start=1):
        pct = int(idx * 100 / total)
        try:
            info = probe_media_info(str(fp))
            wav_out, orig_sr = load_audio_single(str(fp), target_sr=int(target_sr))
            dest = out_path / f"{fp.stem}.wav"
            suffix_i = 2
            while dest.exists():
                dest = out_path / f"{fp.stem}_{suffix_i}.wav"
                suffix_i += 1
            sf.write(str(dest), wav_out, int(target_sr), subtype="PCM_16")
            if info.get("multi_track_note"):
                multi_track_notes.append(f"{fp.name}: {info['multi_track_note']}")
            extracted.append(
                {
                    "source": str(fp),
                    "wav": str(dest),
                    "orig_sr": orig_sr,
                    "duration_sec": round(len(wav_out) / float(target_sr), 2),
                    "codec": info.get("audio_codec"),
                    "multi_track_note": info.get("multi_track_note", ""),
                }
            )
            if on_progress:
                on_progress(pct, f"已提取 [{idx}/{len(files)}] {fp.name} -> {dest.name}")
        except Exception as exc:
            failed.append({"path": str(fp), "error": str(exc)})
            if on_progress:
                on_progress(pct, f"跳过 [{idx}/{len(files)}] {fp.name}: {exc}")

    return {
        "out_dir": str(out_path.resolve()),
        "extracted": extracted,
        "failed": failed,
        "multi_track_notes": multi_track_notes,
    }


def resample_deterministic(wav: np.ndarray, orig_sr: int, target_sr: int) -> np.ndarray:
    """Deterministic polyphase resampling via scipy."""
    arr = np.asarray(wav, dtype=np.float32).reshape(-1)
    if orig_sr <= 0 or target_sr <= 0:
        raise ValueError(f"Invalid sample rate for resampling: {orig_sr} -> {target_sr}")
    if arr.size == 0 or orig_sr == target_sr:
        return arr.astype(np.float32, copy=False)
    from scipy.signal import resample_poly

    g = gcd(int(orig_sr), int(target_sr))
    up = int(target_sr) // g
    down = int(orig_sr) // g
    out = resample_poly(arr.astype(np.float64), up, down).astype(np.float32)
    return np.clip(out, -1.0, 1.0)


def load_audio_single(path: str, target_sr: int | None = None) -> Tuple[np.ndarray, int]:
    """Decode audio once and optionally resample to a single target_sr (avoids wasted 16k+48k resampling)."""
    p = Path(path)
    orig: np.ndarray | None = None
    orig_sr = 0
    if p.suffix.lower() in LOSSLESS_EXTS:
        try:
            data, sr = sf.read(str(p), dtype="float32", always_2d=True)
            orig = np.clip(
                np.nan_to_num(data.mean(axis=1).astype(np.float32), nan=0.0, posinf=1.0, neginf=-1.0),
                -1.0,
                1.0,
            )
            orig_sr = int(sr)
        except Exception:
            orig = None
    if orig is None:
        orig, orig_sr = _decode_with_pyav(str(p), target_sr=None)
    if target_sr is not None and int(target_sr) != orig_sr:
        return resample_deterministic(orig, orig_sr, int(target_sr)), orig_sr
    return orig, orig_sr


def load_audio_multi(path: str) -> Tuple[np.ndarray, np.ndarray, np.ndarray, int]:
    """Return (orig_mono, wav_16k, wav_48k, orig_sr) deterministically without VBR MP3 truncation."""
    orig, orig_sr = load_audio_single(path, target_sr=None)
    wav_16k = resample_deterministic(orig, orig_sr, 16000)
    wav_48k = resample_deterministic(orig, orig_sr, 48000)
    return orig, wav_16k, wav_48k, orig_sr


def prepare_audio(path: str, work_dir: str, alias: str | None = None) -> AudioData:
    """Load audio and write canonical 16kHz & 48kHz PCM16 wav files for deterministic inference."""
    p = Path(path).resolve()
    if not p.exists():
        raise FileNotFoundError(f"音频文件不存在: {p}")

    orig_wav, wav_16k, wav_48k, orig_sr = load_audio_multi(str(p))
    media_info = probe_media_info(str(p))

    os.makedirs(work_dir, exist_ok=True)
    raw_stem = alias or p.stem
    safe_stem = re.sub(r'[\\/:*?"<>|\s]+', "_", raw_stem).strip("_")[:60] or "clip"
    h = hashlib.md5(str(p).encode("utf-8")).hexdigest()[:8]
    wav16k_path = os.path.join(work_dir, f"{safe_stem}_{h}_16k.wav")
    wav48k_path = os.path.join(work_dir, f"{safe_stem}_{h}_48k.wav")

    sf.write(wav16k_path, wav_16k, 16000, subtype="PCM_16")
    sf.write(wav48k_path, wav_48k, 48000, subtype="PCM_16")

    return AudioData(
        path=str(p),
        name=alias or p.name,
        waveform_16k=wav_16k,
        waveform_orig=orig_wav,
        orig_sr=orig_sr,
        duration_sec=round(len(wav_16k) / 16000.0, 2),
        wav16k_path=wav16k_path,
        wav48k_path=wav48k_path,
        media_info=media_info,
    )


def chunk_active_ratio(chunk: np.ndarray, sr: int = 16000, rms_thresh: float = 0.01) -> float:
    """Fraction of 25ms frames inside a waveform chunk with active speech energy (> -40 dBFS).

    Used by sliding-window neural quality/emotion/speaker engines so leading/trailing recording
    silence never creates fake low-MOS or broken-emotion penalties.
    """
    wav = np.asarray(chunk, dtype=np.float32).reshape(-1)
    frame_len = max(1, int(0.025 * sr))
    n_frames = len(wav) // frame_len
    if n_frames <= 0:
        return 1.0 if float(np.sqrt(np.mean(wav ** 2) + 1e-10)) >= rms_thresh else 0.0
    frames = wav[: n_frames * frame_len].reshape(n_frames, frame_len)
    f_rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-10)
    return float(np.mean(f_rms >= rms_thresh))


def select_active_window_starts(
    wav: np.ndarray,
    sr: int = 16000,
    win_samples: int = 64000,
    hop_samples: int = 32000,
    max_windows: int = 16,
    active_thresh: float = 0.25,
    rms_thresh: float = 0.01,
    include_tail: bool = True,
    fallback_loudest: bool = True,
) -> List[int]:
    """Select up to `max_windows` active-speech window starts without jumping over sparse speech.

    Filters ALL candidate sliding windows for active speech BEFORE uniformly subsampling down
    to `max_windows`, so long silence with short isolated speech bursts is never skipped.
    When no window passes `active_thresh` and `fallback_loudest` is True, picks the loudest
    window across ALL candidate positions rather than a pre-subsampled subset.
    """
    arr = np.asarray(wav, dtype=np.float32).reshape(-1)
    n = int(arr.size)
    if n <= 0:
        return []
    win = max(1, int(win_samples))
    hop = max(1, int(hop_samples))
    if n <= win:
        return [0]

    all_starts = list(range(0, n - win + 1, hop))
    if include_tail and (all_starts[-1] + win < n):
        tail_st = max(0, n - win)
        if tail_st != all_starts[-1]:
            all_starts.append(tail_st)

    active_starts = [
        st
        for st in all_starts
        if chunk_active_ratio(arr[st : st + win], sr=sr, rms_thresh=rms_thresh) >= active_thresh
    ]
    cap = max(1, int(max_windows))
    if len(active_starts) > cap:
        idxs = np.linspace(0, len(active_starts) - 1, cap, dtype=int)
        return [active_starts[int(i)] for i in idxs]
    if active_starts:
        return active_starts
    if fallback_loudest:
        best_st = max(all_starts, key=lambda s: float(np.mean(arr[s : s + win] ** 2)))
        return [int(best_st)]
    return []


def compute_dsp_stats(audio: AudioData, edge_window_sec: float = 1.5) -> dict:
    """Compute 100% deterministic acoustic DSP diagnostics (loudness, clipping, head/tail noise)."""
    wav = np.asarray(audio.waveform_16k, dtype=np.float32).reshape(-1)
    if wav.size == 0:
        return {
            "orig_sr": int(audio.orig_sr),
            "duration_sec": float(audio.duration_sec),
            "rms_db": -100.0,
            "active_rms_db": -100.0,
            "peak_db": -100.0,
            "clip_pct": 0.0,
            "noise_floor_db": -100.0,
            "speech_ratio_pct": 0.0,
            "hf_glitch_per_10s": 0.0,
            "head_lead_sec": 0.0,
            "head_noise_peak_db": -90.0,
            "tail_trail_sec": 0.0,
            "tail_noise_peak_db": -90.0,
            "edge_flags": [],
        }
    sr = 16000
    eps = 1e-10

    rms = float(np.sqrt(np.mean(wav ** 2) + eps))
    rms_db = float(round(20.0 * np.log10(rms + eps), 2))
    peak = float(np.max(np.abs(wav)) + eps)
    peak_db = float(round(20.0 * np.log10(peak + eps), 2))
    clip_ratio = float(round(float(np.mean(np.abs(wav) >= 0.995)) * 100.0, 4))

    # Frame energy (25ms frame, 10ms hop) for VAD ratio and noise floor estimation (zero-copy view)
    frame_len = int(0.025 * sr)
    hop = int(0.010 * sr)
    if len(wav) >= frame_len:
        frames = np.lib.stride_tricks.sliding_window_view(wav, frame_len)[::hop]
        n_frames = frames.shape[0]
        frame_rms = np.empty(n_frames, dtype=np.float32)
        chunk_sz = 4096
        for c0 in range(0, n_frames, chunk_sz):
            blk = frames[c0 : c0 + chunk_sz]
            frame_rms[c0 : c0 + blk.shape[0]] = np.sqrt(np.mean(blk * blk, axis=1, dtype=np.float64) + eps).astype(np.float32)
        frame_db = 20.0 * np.log10(frame_rms + eps)
    else:
        frame_rms = np.array([rms], dtype=np.float32)
        frame_db = np.array([rms_db], dtype=np.float32)

    noise_floor_db = float(round(float(np.percentile(frame_db, 10)), 2))
    speech_thresh_db = max(noise_floor_db + 12.0, -40.0)
    speech_mask = frame_db > speech_thresh_db
    speech_ratio = float(round(float(np.mean(speech_mask)) * 100.0, 1))
    if np.any(speech_mask):
        active_rms = float(np.sqrt(np.mean(frame_rms[speech_mask] ** 2) + eps))
        active_rms_db = float(round(20.0 * np.log10(active_rms + eps), 2))
    else:
        active_rms_db = rms_db

    head_noise_db = -90.0
    tail_noise_db = -90.0
    head_lead_sec = 0.0
    tail_trail_sec = 0.0

    # Contiguous speech runs >= 120ms (12 frames) so isolated clicks/taps stay outside active bounds
    runs = _find_speech_bounds(speech_mask, min_frames=12)
    if runs is not None:
        first_sp, last_sp = runs
        head_lead_sec = float(round(first_sp * 0.01, 2))
        tail_trail_sec = float(round((len(frame_db) - 1 - last_sp) * 0.01, 2))
        if first_sp > 8:
            head_noise_db = float(round(float(np.max(frame_db[: max(1, first_sp - 4)])), 2))
        if last_sp < len(frame_db) - 9:
            tail_noise_db = float(round(float(np.max(frame_db[last_sp + 5 :])), 2))

    edge_flags = []
    if head_lead_sec >= 0.25 and head_noise_db > -45.0:
        edge_flags.append(f"句首前 {head_lead_sec:.2f}s 存在底噪/唇齿杂音峰值 ({head_noise_db:.1f} dBFS)")
    if tail_trail_sec >= 0.20 and tail_noise_db > -45.0:
        edge_flags.append(f"句尾后 {tail_trail_sec:.2f}s 存在按键/环境杂音峰值 ({tail_noise_db:.1f} dBFS)")

    # 4kHz-8kHz high-frequency impulse/crackle glitch density (spikes >10 dB above 9-frame local median)
    # Uses zero-copy sliding_window_view + chunked FFT so 30-min+ clips stay under ~15 MB RAM.
    hf_glitch_per_10s = 0.0
    if len(wav) >= 512:
        n_fft_g, hop_g = 512, 128
        n_fg = 1 + (len(wav) - n_fft_g) // hop_g
        if n_fg >= 9:
            g_freqs = np.fft.rfftfreq(n_fft_g, 1.0 / sr)
            hf_mask = g_freqs >= 4000.0
            if np.any(hf_mask):
                from scipy.ndimage import median_filter

                g_frames_view = np.lib.stride_tricks.sliding_window_view(wav, n_fft_g)[::hop_g]
                g_win = np.hanning(n_fft_g).astype(np.float32)
                hf_e = np.empty(n_fg, dtype=np.float64)
                f_g_rms = np.empty(n_fg, dtype=np.float64)
                chunk_sz = 4096
                for c0 in range(0, n_fg, chunk_sz):
                    c1 = min(n_fg, c0 + chunk_sz)
                    blk = g_frames_view[c0:c1]
                    f_g_rms[c0:c1] = np.sqrt(np.mean(blk * blk, axis=1, dtype=np.float64) + eps)
                    g_spec = np.abs(np.fft.rfft(blk * g_win[None, :], axis=1))
                    hf_e[c0:c1] = np.mean(g_spec[:, hf_mask], axis=1) + 1e-8
                hf_db = 20.0 * np.log10(hf_e)
                med_local = median_filter(hf_db, size=9, mode="nearest")
                non_silent = f_g_rms > max(rms * 0.05, 1e-4)
                hf_spikes = int(np.sum(((hf_db - med_local) > 10.0) & non_silent))
                active_dur_sec = max(1.0, (speech_ratio / 100.0) * (len(wav) / float(sr)))
                hf_glitch_per_10s = float(round((hf_spikes / active_dur_sec) * 10.0, 1))

    stats = {
        "orig_sr": int(audio.orig_sr),
        "duration_sec": float(audio.duration_sec),
        "rms_db": rms_db,
        "active_rms_db": active_rms_db,
        "peak_db": peak_db,
        "clip_pct": clip_ratio,
        "noise_floor_db": noise_floor_db,
        "speech_ratio_pct": speech_ratio,
        "hf_glitch_per_10s": hf_glitch_per_10s,
        "head_lead_sec": head_lead_sec,
        "head_noise_peak_db": head_noise_db,
        "tail_trail_sec": tail_trail_sec,
        "tail_noise_peak_db": tail_noise_db,
        "edge_flags": edge_flags,
    }
    if audio.media_info:
        mi = audio.media_info
        stats["source_is_video"] = bool(mi.get("is_video", False))
        stats["source_container"] = mi.get("container")
        stats["source_codec"] = mi.get("audio_codec")
        stats["source_audio_streams"] = int(mi.get("audio_streams", 1))
        if mi.get("bit_rate_kbps") is not None:
            stats["source_bit_rate_kbps"] = mi.get("bit_rate_kbps")
        if mi.get("multi_track_note"):
            stats["multi_track_note"] = str(mi["multi_track_note"])
    return stats


def _find_speech_bounds(mask: np.ndarray, min_frames: int = 12) -> Tuple[int, int] | None:
    """Find first and last frame index of contiguous speech runs >= min_frames."""
    n = len(mask)
    first_valid = None
    last_valid = None
    i = 0
    while i < n:
        if mask[i]:
            j = i
            while j < n and mask[j]:
                j += 1
            if (j - i) >= min_frames:
                if first_valid is None:
                    first_valid = i
                last_valid = j - 1
            i = j
        else:
            i += 1
    if first_valid is None or last_valid is None:
        return None
    return first_valid, last_valid


def extract_waveform_envelope(path: str, num_bins: int = 600) -> Tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Return compact downsampled (times_sec, min_env, max_env, duration_sec) for fast aligned scrubbing."""
    try:
        p = Path(path)
        if not path or not p.is_file():
            return np.zeros(0, dtype=np.float32), np.zeros(0, dtype=np.float32), np.zeros(0, dtype=np.float32), 0.0
        wav_16k, _ = load_audio_single(str(p), target_sr=16000)
        n = len(wav_16k)
        if n <= 0:
            return np.zeros(0, dtype=np.float32), np.zeros(0, dtype=np.float32), np.zeros(0, dtype=np.float32), 0.0
        dur = float(n) / 16000.0
        bins = max(1, min(int(num_bins), n))
        step = n // bins
        usable = bins * step
        chunks = wav_16k[:usable].reshape(bins, step)
        env_min = np.min(chunks, axis=1).astype(np.float32)
        env_max = np.max(chunks, axis=1).astype(np.float32)
        peak = float(max(np.max(np.abs(env_min)), np.max(np.abs(env_max)), 1e-4))
        env_min = np.clip(env_min / peak, -1.0, 1.0)
        env_max = np.clip(env_max / peak, -1.0, 1.0)
        times = ((np.arange(bins, dtype=np.float32) + 0.5) * (dur / float(bins))).astype(np.float32)
        return times, env_min, env_max, dur
    except Exception:
        return np.zeros(0, dtype=np.float32), np.zeros(0, dtype=np.float32), np.zeros(0, dtype=np.float32), 0.0


def _rms_envelope_10ms(path: str) -> np.ndarray | None:
    """Compute non-negative 10ms speech RMS energy above noise floor for silence-immune onset correlation."""
    try:
        p = Path(path)
        if not path or not p.is_file():
            return None
        wav_16k, _ = load_audio_single(str(p), target_sr=16000)
        frame_len, hop = 400, 160
        if len(wav_16k) < frame_len + hop * 20:
            return None
        frames_view = np.lib.stride_tricks.sliding_window_view(wav_16k, frame_len)[::hop]
        n_frames = frames_view.shape[0]
        rms = np.empty(n_frames, dtype=np.float64)
        for c0 in range(0, n_frames, 4096):
            blk = frames_view[c0 : c0 + 4096]
            rms[c0 : c0 + blk.shape[0]] = np.sqrt(np.mean(blk * blk, axis=1, dtype=np.float64) + 1e-10)
        floor = float(np.percentile(rms, 10))
        pos = np.maximum(0.0, rms - floor)
        if float(np.max(pos)) < 1e-5:
            return None
        return pos
    except Exception:
        return None


def compute_speech_onset_offsets(
    results: Sequence[Any],
    max_lag_sec: float = 4.5,
    key_fn: Optional[Any] = None,
) -> Dict[str, float]:
    """Estimate per-sample lead-in lag (seconds) relative to the source/first sample via 10ms energy cross-correlation."""
    offsets: Dict[str, float] = {}
    if not results:
        return offsets
    ref = next((r for r in results if getattr(r, "is_source", False)), results[0])
    ref_head = float(((getattr(ref, "dsp", None) or {}).get("head_lead_sec")) or 0.0)
    ref_env = _rms_envelope_10ms(str(getattr(ref, "path", "") or ""))
    ref_norm = float(np.linalg.norm(ref_env)) if ref_env is not None else 0.0
    max_k = max(10, int(round(float(max_lag_sec) * 100.0)))

    for r in results:
        key = str(key_fn(r)) if callable(key_fn) else str(getattr(r, "name", "") or "")
        if r is ref:
            offsets[key] = 0.0
            continue
        cand_head = float(((getattr(r, "dsp", None) or {}).get("head_lead_sec")) or 0.0)
        fallback = round(cand_head - ref_head, 3)
        cand_env = _rms_envelope_10ms(str(getattr(r, "path", "") or "")) if ref_env is not None else None
        if ref_env is None or cand_env is None or ref_norm <= 1e-8:
            offsets[key] = fallback
            continue

        cand_norm = float(np.linalg.norm(cand_env))
        global_denom = ref_norm * cand_norm
        if global_denom <= 1e-8:
            offsets[key] = fallback
            continue

        best_lag = 0
        best_corr = -1.0
        n_ref = len(ref_env)
        n_cand = len(cand_env)
        for lag in range(-max_k, max_k + 1):
            if lag >= 0:
                ov = min(n_ref, n_cand - lag)
                if ov < 80:
                    continue
                corr = float(np.dot(ref_env[:ov], cand_env[lag : lag + ov]) / global_denom)
            else:
                ov = min(n_cand, n_ref + lag)
                if ov < 80:
                    continue
                corr = float(np.dot(ref_env[-lag : -lag + ov], cand_env[:ov]) / global_denom)
            if corr > best_corr:
                best_corr = corr
                best_lag = lag

        offsets[key] = round(best_lag * 0.01, 3) if best_corr >= 0.25 else fallback
    return offsets
