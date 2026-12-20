"""Cross-platform low-latency stereo PCM audio player (PortAudio primary, headless-safe)."""

from __future__ import annotations

import os
import sys
import threading
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from .audio_io import load_audio_single, resample_deterministic


@dataclass
class AudioOutputDevice:
    """Normalized physical/virtual output endpoint exposed by PortAudio."""

    id: str
    name: str
    hostapi: str
    default_sr: int
    max_channels: int
    is_default: bool
    portaudio_index: Optional[int]


@dataclass
class DecodedTrack:
    """Cached mono/stereo float32 audio track metadata and precomputed active loudness."""

    path: str
    sample_rate: int
    stereo_f32: np.ndarray
    duration_ms: int
    active_rms_db: float
    cache_key: str = ""


_PORTAUDIO_LOCK = threading.RLock()
_ACTIVE_STREAMS = 0


def _preferred_hostapi_order() -> Tuple[str, ...]:
    if sys.platform == "win32":
        return ("Windows WASAPI", "Windows DirectSound", "MME")
    if sys.platform == "darwin":
        return ("Core Audio",)
    return ()


def list_audio_output_devices(refresh: bool = False) -> List[AudioOutputDevice]:
    """Enumerate safe output devices on the preferred host API (filtering out WDM-KS on Windows)."""
    try:
        import sounddevice as sd
    except Exception:
        return []

    with _PORTAUDIO_LOCK:
        if refresh and _ACTIVE_STREAMS == 0:
            try:
                sd._terminate()
                sd._initialize()
            except Exception:
                pass
        try:
            hostapis = list(sd.query_hostapis())
            devices = list(sd.query_devices())
        except Exception:
            return []

    if not hostapis or not devices:
        return []

    pref_order = _preferred_hostapi_order()
    by_name = {str(h.get("name", "")): (idx, h) for idx, h in enumerate(hostapis)}

    chosen_idx: Optional[int] = None
    chosen_api: Optional[dict] = None
    for api_name in pref_order:
        if api_name in by_name:
            cand_idx, cand_api = by_name[api_name]
            cand_outs = [
                d
                for d in devices
                if int(d.get("hostapi", -1)) == cand_idx and int(d.get("max_output_channels", 0) or 0) > 0
            ]
            if cand_outs:
                chosen_idx, chosen_api = cand_idx, cand_api
                break

    if chosen_idx is None:
        try:
            def_api_idx = int(getattr(sd.default, "hostapi", 0) or 0)
        except Exception:
            def_api_idx = 0
        if 0 <= def_api_idx < len(hostapis) and "WDM-KS" not in str(hostapis[def_api_idx].get("name", "")):
            chosen_idx = def_api_idx
            chosen_api = hostapis[def_api_idx]
        else:
            for idx, h in enumerate(hostapis):
                if "WDM-KS" in str(h.get("name", "")):
                    continue
                if any(int(d.get("hostapi", -1)) == idx and int(d.get("max_output_channels", 0) or 0) > 0 for d in devices):
                    chosen_idx = idx
                    chosen_api = h
                    break

    if chosen_idx is None or chosen_api is None:
        return []

    host_name = str(chosen_api.get("name", "Default"))
    if "WDM-KS" in host_name:
        return []
    def_out_idx = int(chosen_api.get("default_output_device", -1) or -1)

    seen_names: set[str] = set()
    out: List[AudioOutputDevice] = []
    for idx, dev in enumerate(devices):
        if int(dev.get("hostapi", -1)) != chosen_idx:
            continue
        max_ch = int(dev.get("max_output_channels", 0) or 0)
        if max_ch <= 0:
            continue
        name = str(dev.get("name", "")).replace("\r", " ").replace("\n", " ").strip()
        if not name:
            continue
        key_name = name.lower()
        if key_name in seen_names:
            continue
        seen_names.add(key_name)
        sr = int(round(float(dev.get("default_samplerate", 48000) or 48000)))
        if sr < 8000:
            sr = 48000
        out.append(
            AudioOutputDevice(
                id=f"{host_name}::{name}",
                name=name,
                hostapi=host_name,
                default_sr=sr,
                max_channels=max_ch,
                is_default=(idx == def_out_idx),
                portaudio_index=idx,
            )
        )

    out.sort(key=lambda d: (not d.is_default, d.name.lower()))
    return out


def compute_equal_loudness_gain(
    active_rms_db: Optional[float],
    enabled: bool,
    target_db: float = -22.0,
) -> float:
    """Compute bidirectional equal-loudness linear multiplier in [0.20, 3.0] for perceptual A/B matching."""
    if not enabled or active_rms_db is None:
        return 0.90
    rms_f = float(active_rms_db)
    if not np.isfinite(rms_f):
        return 0.90
    gain_db = float(target_db) - rms_f
    linear = 0.85 * (10.0 ** (gain_db / 20.0))
    return float(np.clip(linear, 0.20, 3.0))


def _estimate_active_rms_db_from_mono(wav: np.ndarray, sr: int) -> float:
    arr = np.asarray(wav, dtype=np.float32).reshape(-1)
    if arr.size == 0:
        return -100.0
    frame_len = max(1, int(round(0.025 * max(1, int(sr)))))
    n_f = len(arr) // frame_len
    if n_f > 0:
        f_rms = np.sqrt(np.mean(arr[: n_f * frame_len].reshape(n_f, frame_len) ** 2, axis=1) + 1e-10)
        act = f_rms[f_rms > 0.01]
        rms = float(np.sqrt(np.mean((act if len(act) else f_rms) ** 2) + 1e-10))
    else:
        rms = float(np.sqrt(np.mean(arr ** 2) + 1e-10))
    return float(20.0 * np.log10(rms + 1e-10))


def _soft_limit_stereo(arr: np.ndarray, knee: float = 0.88, ceil_span: float = 0.09) -> np.ndarray:
    """Soft-knee limiter: untouched below knee, smoothly compressed below knee + ceil_span (<0.98)."""
    abs_x = np.abs(arr)
    over = abs_x > knee
    if np.any(over):
        out = arr.copy()
        excess = abs_x[over] - knee
        out[over] = np.sign(arr[over]) * (knee + ceil_span * np.tanh(excess / max(0.01, ceil_span * 1.2)))
        return out
    return arr


class PortAudioPlayer:
    """Thread-safe real-time stereo PCM player using sounddevice/PortAudio with soft limiter & A-B loop."""

    def __init__(self, max_cached_tracks: int = 12) -> None:
        self._lock = threading.RLock()
        self._max_cached = max(2, int(max_cached_tracks))
        self._track_cache: OrderedDict[str, DecodedTrack] = OrderedDict()
        self._resampled_cache: Dict[Tuple[str, int], np.ndarray] = {}
        self._loudness_db_cache: OrderedDict[str, float] = OrderedDict()

        self._device_id: Optional[str] = None
        self._resolved_device_name: str = ""
        self._resolved_hostapi: str = ""
        self._stream = None
        self._stream_sr: int = 48000
        self._active_pcm: Optional[np.ndarray] = None  # shape (N, 2), float32 at _stream_sr
        self._active_rms_db: Optional[float] = None
        self._current_path: Optional[str] = None

        self._frame_pos: int = 0
        self._playing: bool = False
        self._paused: bool = False
        self._equal_loudness: bool = True
        self._loop_range_ms: Optional[Tuple[int, int]] = None
        self._fade_samples: int = 0
        self._fade_pos: int = 0
        self._last_error: str = ""
        self._notice: str = ""

    @property
    def is_playing(self) -> bool:
        with self._lock:
            return bool(self._playing)

    @property
    def is_paused(self) -> bool:
        with self._lock:
            return bool(self._paused)

    @property
    def current_path(self) -> Optional[str]:
        with self._lock:
            return self._current_path

    @property
    def duration_ms(self) -> int:
        with self._lock:
            if self._active_pcm is None or self._stream_sr <= 0:
                return 0
            return int(round(len(self._active_pcm) * 1000.0 / float(self._stream_sr)))

    @property
    def position_ms(self) -> int:
        with self._lock:
            if self._active_pcm is None or self._stream_sr <= 0:
                return 0
            return int(round(self._frame_pos * 1000.0 / float(self._stream_sr)))

    @property
    def last_error(self) -> str:
        with self._lock:
            return self._last_error

    @property
    def active_backend_label(self) -> str:
        with self._lock:
            if self._resolved_hostapi:
                return f"PortAudio ({self._resolved_hostapi})"
            return "PortAudio"

    def get_diagnostics(self) -> dict:
        with self._lock:
            gain = compute_equal_loudness_gain(self._active_rms_db, self._equal_loudness)
            return {
                "backend": self.active_backend_label,
                "device_id": self._device_id or "",
                "device_name": self._resolved_device_name or "System Default",
                "hostapi": self._resolved_hostapi or "-",
                "sample_rate": self._stream_sr,
                "gain": round(gain, 3),
                "active_rms_db": self._active_rms_db,
                "last_error": self._last_error,
                "notice": self._notice,
            }

    def register_loudness(self, path: str, active_rms_db: float) -> None:
        try:
            rp = str(Path(path).resolve())
        except Exception:
            rp = str(path)
        with self._lock:
            val = float(active_rms_db)
            if not np.isfinite(val):
                return
            self._loudness_db_cache[rp] = val
            self._loudness_db_cache.move_to_end(rp)
            while len(self._loudness_db_cache) > 512:
                self._loudness_db_cache.popitem(last=False)
            if self._current_path == rp:
                self._active_rms_db = val

    def set_equal_loudness(self, enabled: bool) -> None:
        with self._lock:
            self._equal_loudness = bool(enabled)

    def set_output_device(self, device_id: Optional[str]) -> None:
        with self._lock:
            self._device_id = device_id or None

    def set_loop_range_ms(self, loop_range: Optional[Tuple[int, int]]) -> None:
        with self._lock:
            self._loop_range_ms = loop_range
            if loop_range is not None and self._playing and self._stream_sr > 0:
                lo_f = max(0, int(round(loop_range[0] * self._stream_sr / 1000.0)))
                hi_f = max(lo_f + 1, int(round(loop_range[1] * self._stream_sr / 1000.0)))
                if self._frame_pos < lo_f or self._frame_pos >= hi_f:
                    self._frame_pos = lo_f
                    self._trigger_fade()

    def refresh_devices(self) -> List[AudioOutputDevice]:
        return list_audio_output_devices(refresh=True)

    def _trigger_fade(self) -> None:
        self._fade_samples = max(16, int(round(0.005 * max(8000, self._stream_sr))))
        self._fade_pos = 0

    def _get_or_load_track(self, resolved_path: str) -> DecodedTrack:
        p = Path(resolved_path)
        st = p.stat()
        cache_key = f"{resolved_path}|{st.st_mtime_ns}|{st.st_size}"
        with self._lock:
            if cache_key in self._track_cache:
                self._track_cache.move_to_end(cache_key)
                return self._track_cache[cache_key]

        orig_mono, orig_sr = load_audio_single(resolved_path, target_sr=None)
        with self._lock:
            rms_db = self._loudness_db_cache.get(resolved_path)
        if rms_db is None:
            rms_db = _estimate_active_rms_db_from_mono(orig_mono, orig_sr)
            with self._lock:
                self._loudness_db_cache[resolved_path] = rms_db
                self._loudness_db_cache.move_to_end(resolved_path)
                while len(self._loudness_db_cache) > 512:
                    self._loudness_db_cache.popitem(last=False)

        stereo = np.ascontiguousarray(np.column_stack([orig_mono, orig_mono]), dtype=np.float32)
        dur_ms = int(round(len(orig_mono) * 1000.0 / float(max(1, orig_sr))))
        track = DecodedTrack(
            path=resolved_path,
            sample_rate=int(orig_sr),
            stereo_f32=stereo,
            duration_ms=dur_ms,
            active_rms_db=rms_db,
            cache_key=cache_key,
        )
        with self._lock:
            self._track_cache[cache_key] = track
            self._track_cache.move_to_end(cache_key)
            while len(self._track_cache) > self._max_cached:
                old_k, _ = self._track_cache.popitem(last=False)
                for rk in [k for k in self._resampled_cache if k[0] == old_k]:
                    self._resampled_cache.pop(rk, None)
        return track

    def _pcm_for_sr(self, track: DecodedTrack, target_sr: int) -> np.ndarray:
        if track.sample_rate == target_sr:
            return track.stereo_f32
        c_key = track.cache_key
        if not c_key:
            try:
                st = Path(track.path).stat()
                c_key = f"{track.path}|{st.st_mtime_ns}|{st.st_size}"
            except OSError:
                c_key = track.path
        with self._lock:
            cached = self._resampled_cache.get((c_key, target_sr))
            if cached is not None:
                return cached
        mono = track.stereo_f32[:, 0]
        res = resample_deterministic(mono, track.sample_rate, target_sr)
        stereo = np.ascontiguousarray(np.column_stack([res, res]), dtype=np.float32)
        with self._lock:
            if c_key in self._track_cache:
                self._resampled_cache[(c_key, target_sr)] = stereo
        return stereo

    def _close_stream_only(self) -> None:
        global _ACTIVE_STREAMS
        with self._lock:
            st = self._stream
            self._stream = None
        if st is not None:
            try:
                st.stop()
            except Exception:
                pass
            try:
                st.close()
            except Exception:
                pass
            with _PORTAUDIO_LOCK:
                _ACTIVE_STREAMS = max(0, _ACTIVE_STREAMS - 1)

    def _pick_target_devices(self) -> Tuple[Optional[AudioOutputDevice], Optional[AudioOutputDevice]]:
        devs = list_audio_output_devices(refresh=False)
        default_dev = next((d for d in devs if d.is_default), devs[0] if devs else None)
        if not self._device_id:
            return default_dev, None
        chosen = next((d for d in devs if d.id == self._device_id), None)
        if chosen is not None:
            return chosen, default_dev
        # Exact ID gone (unplugged?); try prefix/substring match before fallback
        partial = next((d for d in devs if self._device_id.split("::")[-1].lower() in d.name.lower()), None)
        if partial is not None:
            return partial, default_dev
        return default_dev, None

    def _open_stream_for_device(self, dev: Optional[AudioOutputDevice], track: DecodedTrack) -> bool:
        global _ACTIVE_STREAMS
        import sounddevice as sd

        cand_srs: List[int] = []
        if dev is not None and dev.default_sr >= 8000:
            cand_srs.append(int(dev.default_sr))
        for sr in (48000, 44100):
            if sr not in cand_srs:
                cand_srs.append(sr)

        last_exc: Optional[Exception] = None
        for sr in cand_srs:
            pcm = self._pcm_for_sr(track, sr)
            pa_idx = dev.portaudio_index if dev is not None else None

            def _cb(outdata, frames, _time_info, _status) -> None:
                rendered = self.render_frames(frames)
                outdata[:, :2] = rendered
                if outdata.shape[1] > 2:
                    outdata[:, 2:].fill(0.0)

            stream = None
            try:
                with self._lock:
                    cur_ms = self.position_ms if self._current_path == track.path else 0
                    self._stream_sr = sr
                    self._active_pcm = pcm
                    self._frame_pos = min(
                        max(0, int(round(cur_ms * sr / 1000.0))),
                        max(0, len(pcm) - 1) if len(pcm) else 0,
                    )
                stream = sd.OutputStream(
                    device=pa_idx,
                    samplerate=sr,
                    channels=2,
                    dtype="float32",
                    callback=_cb,
                )
                stream.start()
                with _PORTAUDIO_LOCK:
                    _ACTIVE_STREAMS += 1
                with self._lock:
                    self._stream = stream
                    self._resolved_device_name = dev.name if dev else "System Default"
                    self._resolved_hostapi = dev.hostapi if dev else ""
                    self._last_error = ""
                return True
            except Exception as exc:
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        pass
                last_exc = exc
        if last_exc is not None:
            with self._lock:
                self._last_error = str(last_exc)
        return False

    def load_and_play(self, path: str, start_sec: float = 0.0) -> Tuple[bool, str]:
        """Load audio into bounded cache, open preferred host API stereo stream, and play from start_sec."""
        if (
            os.environ.get("VC_EVAL_AUDIO_BACKEND", "").lower() == "qt"
            or os.environ.get("QT_QPA_PLATFORM", "").lower() == "offscreen"
        ):
            return False, "qt_forced_or_offscreen"

        try:
            rp = str(Path(path).resolve())
            track = self._get_or_load_track(rp)
        except Exception as exc:
            with self._lock:
                self._last_error = str(exc)
            return False, str(exc)

        self._close_stream_only()
        primary_dev, fallback_dev = self._pick_target_devices()

        with self._lock:
            self._current_path = rp
            self._active_rms_db = self._loudness_db_cache.get(rp, track.active_rms_db)
            self._playing = False
            self._paused = False
            self._notice = ""

        # Initialize frame position at requested offset before opening stream (resample outside lock)
        init_sr = primary_dev.default_sr if primary_dev is not None else 48000
        init_pcm = self._pcm_for_sr(track, init_sr)
        with self._lock:
            self._stream_sr = init_sr
            self._active_pcm = init_pcm
            self._frame_pos = min(
                max(0, int(round(max(0.0, float(start_sec)) * init_sr))),
                max(0, len(init_pcm) - 1) if len(init_pcm) else 0,
            )

        ok = self._open_stream_for_device(primary_dev, track)
        if not ok and fallback_dev is not None and (primary_dev is None or fallback_dev.id != primary_dev.id):
            ok = self._open_stream_for_device(fallback_dev, track)
            if ok:
                with self._lock:
                    self._notice = f"fallback->{fallback_dev.name}"
        if not ok:
            with self._lock:
                err = self._last_error or "portaudio_open_failed"
                self._playing = False
                self._paused = False
            return False, err

        with self._lock:
            # Re-apply exact start frame for actual opened stream_sr
            self._frame_pos = min(
                max(0, int(round(max(0.0, float(start_sec)) * self._stream_sr))),
                max(0, len(self._active_pcm) - 1) if self._active_pcm is not None and len(self._active_pcm) else 0,
            )
            self._playing = True
            self._paused = False
            self._trigger_fade()
        return True, ""

    def load_decoded_for_render(self, stereo_f32: np.ndarray, sample_rate: int, path: str = "mem.wav", rms_db: float = -22.0) -> None:
        """Load in-memory stereo float32 buffer directly for deterministic callback/render testing."""
        arr = np.ascontiguousarray(stereo_f32, dtype=np.float32)
        if arr.ndim == 1:
            arr = np.ascontiguousarray(np.column_stack([arr, arr]), dtype=np.float32)
        with self._lock:
            self._current_path = path
            self._stream_sr = int(sample_rate)
            self._active_pcm = arr
            self._active_rms_db = float(rms_db)
            self._frame_pos = 0
            self._playing = True
            self._paused = False
            self._trigger_fade()

    def pause(self) -> None:
        with self._lock:
            if self._playing:
                self._playing = False
                self._paused = True

    def resume(self) -> Tuple[bool, str]:
        with self._lock:
            if not self._current_path:
                return False, "no_track"
            if self._stream is not None:
                if self._active_pcm is not None and self._frame_pos >= len(self._active_pcm):
                    self._frame_pos = 0
                self._playing = True
                self._paused = False
                self._trigger_fade()
                return True, ""
            sec = float(self.position_ms) / 1000.0
            rp = self._current_path
        return self.load_and_play(rp, start_sec=sec)

    def stop(self) -> None:
        with self._lock:
            self._playing = False
            self._paused = False
            self._frame_pos = 0
        self._close_stream_only()

    def seek_ms(self, ms: int) -> None:
        with self._lock:
            if self._active_pcm is None or self._stream_sr <= 0:
                return
            frame = int(round(max(0, int(ms)) * float(self._stream_sr) / 1000.0))
            self._frame_pos = min(max(0, frame), max(0, len(self._active_pcm) - 1) if len(self._active_pcm) else 0)
            self._trigger_fade()

    def close(self) -> None:
        self.stop()
        with self._lock:
            self._active_pcm = None
            self._current_path = None

    def render_frames(self, n_frames: int) -> np.ndarray:
        """Pure PCM render callback: copies active slice, handles A-B loop wrap, gain, soft limiter, and fade."""
        out = np.zeros((max(0, int(n_frames)), 2), dtype=np.float32)
        if n_frames <= 0:
            return out

        with self._lock:
            pcm = self._active_pcm
            if pcm is None or not self._playing or len(pcm) == 0:
                return out

            total = len(pcm)
            sr = max(8000, int(self._stream_sr))
            gain = compute_equal_loudness_gain(self._active_rms_db, self._equal_loudness)

            loop_bounds: Optional[Tuple[int, int]] = None
            if self._loop_range_ms is not None:
                lo_f = min(max(0, int(round(self._loop_range_ms[0] * sr / 1000.0))), max(0, total - 1))
                hi_f = min(total, max(lo_f + 1, int(round(self._loop_range_ms[1] * sr / 1000.0))))
                loop_bounds = (lo_f, hi_f)
                if self._frame_pos < lo_f or self._frame_pos >= hi_f:
                    self._frame_pos = lo_f
                    self._trigger_fade()

            written = 0
            while written < n_frames:
                limit = loop_bounds[1] if loop_bounds is not None else total
                avail = limit - self._frame_pos
                if avail <= 0:
                    if loop_bounds is not None:
                        self._frame_pos = loop_bounds[0]
                        self._trigger_fade()
                        avail = loop_bounds[1] - self._frame_pos
                        if avail <= 0:
                            break
                    else:
                        self._frame_pos = total
                        self._playing = False
                        self._paused = False
                        break

                take = min(n_frames - written, avail)
                seg = pcm[self._frame_pos : self._frame_pos + take] * gain
                seg = _soft_limit_stereo(seg)

                if self._fade_samples > 0 and self._fade_pos < self._fade_samples:
                    ramp_len = min(take, self._fade_samples - self._fade_pos)
                    ramp = np.linspace(
                        float(self._fade_pos) / float(self._fade_samples),
                        float(self._fade_pos + ramp_len) / float(self._fade_samples),
                        ramp_len,
                        endpoint=True,
                        dtype=np.float32,
                    )
                    seg[:ramp_len] *= ramp[:, None]
                    self._fade_pos += ramp_len

                out[written : written + take] = seg
                written += take
                self._frame_pos += take

                if loop_bounds is not None and self._frame_pos >= loop_bounds[1]:
                    self._frame_pos = loop_bounds[0]
                    self._trigger_fade()
                elif loop_bounds is None and self._frame_pos >= total:
                    self._frame_pos = total
                    self._playing = False
                    self._paused = False
                    break

        return out
