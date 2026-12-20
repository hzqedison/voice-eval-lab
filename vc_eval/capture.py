"""Virtual audio loopback capture, envelope cross-correlation latency & CPU/GPU performance monitor."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import librosa
import numpy as np
import soundfile as sf
from scipy.signal import correlate

from .audio_io import load_audio_multi

VIRTUAL_DEVICE_KEYWORDS: Tuple[str, ...] = (
    "cable",
    "vb-audio",
    "blackhole",
    "voicemod",
    "voicewave",
    "magicmic",
    "voice.ai",
    "virtual",
    "loopback",
)


def _is_virtual_name(name: str) -> bool:
    low = (name or "").lower()
    return any(k in low for k in VIRTUAL_DEVICE_KEYWORDS)


def list_audio_devices() -> Dict[str, List[Dict[str, Any]]]:
    """Enumerate all audio input/output devices with Host API metadata and virtual-cable detection."""
    import sounddevice as sd

    hostapis = list(sd.query_hostapis())
    devices = list(sd.query_devices())
    inputs: List[Dict[str, Any]] = []
    outputs: List[Dict[str, Any]] = []

    for idx, d in enumerate(devices):
        ha_idx = int(d.get("hostapi", 0))
        ha_name = str(hostapis[ha_idx]["name"]) if 0 <= ha_idx < len(hostapis) else "Unknown"
        name = str(d.get("name", ""))
        base = {
            "index": idx,
            "name": name,
            "hostapi": ha_name,
            "default_sr": float(d.get("default_samplerate", 48000.0)),
            "is_virtual": _is_virtual_name(name),
        }
        in_ch = int(d.get("max_input_channels", 0))
        out_ch = int(d.get("max_output_channels", 0))
        if in_ch > 0:
            inputs.append({**base, "channels": in_ch})
        if out_ch > 0:
            outputs.append({**base, "channels": out_ch})

    return {"inputs": inputs, "outputs": outputs}


def _hostapi_rank(hostapi: str) -> int:
    low = (hostapi or "").lower()
    if sys.platform == "win32":
        if "wasapi" in low:
            return 0
        if "directsound" in low:
            return 1
        if "mme" in low:
            return 2
        if "wdm" in low:
            return 3
        return 4
    if sys.platform == "darwin":
        return 0 if "core audio" in low else 1
    return 0


def resolve_device_index(spec: Union[str, int], kind: str) -> Tuple[int, Dict[str, Any]]:
    """Resolve a numeric index or case-insensitive substring to an audio device dict."""
    if kind not in ("input", "output"):
        raise ValueError(f"kind must be 'input' or 'output', got {kind!r}")
    catalog = list_audio_devices()["inputs" if kind == "input" else "outputs"]
    if not catalog:
        raise RuntimeError(f"No audio {kind} devices found on this system.")

    s = str(spec).strip()
    if s.isdigit():
        idx = int(s)
        for item in catalog:
            if item["index"] == idx:
                return idx, item
        raise ValueError(f"Audio {kind} device index {idx} not found. Run `devices` to inspect valid indices.")

    low = s.lower()
    exact = [d for d in catalog if d["name"].lower() == low]
    matches = exact or [d for d in catalog if low in d["name"].lower()]
    if not matches:
        avail = ", ".join(f"[{d['index']}] {d['name']} ({d['hostapi']})" for d in catalog[:8])
        raise ValueError(f"No audio {kind} device matches {spec!r}. Sample available: {avail}")

    matches.sort(key=lambda d: (_hostapi_rank(d["hostapi"]), d["index"]))
    best = matches[0]
    return int(best["index"]), best


def compute_rms_envelope(
    wav: np.ndarray,
    sr: int,
    hop_ms: float = 2.0,
    win_ms: float = 12.0,
) -> np.ndarray:
    """Compute normalized short-time RMS speech envelope (invariant to pitch shift & vocoder phase)."""
    arr = np.asarray(wav, dtype=np.float64).reshape(-1)
    hop = max(1, int(round(sr * hop_ms / 1000.0)))
    win = max(hop, int(round(sr * win_ms / 1000.0)))
    if len(arr) < win:
        arr = np.pad(arr, (0, win - len(arr)))
    sq = arr * arr
    csum = np.concatenate([[0.0], np.cumsum(sq)])
    starts = np.arange(0, len(arr) - win + 1, hop)
    env = np.sqrt(np.maximum(0.0, (csum[starts + win] - csum[starts]) / float(win)))
    peak = float(np.max(env))
    if peak > 1e-8:
        env = env / peak
    return env.astype(np.float64)


def estimate_envelope_latency_ms(
    src_wav: np.ndarray,
    rec_wav: np.ndarray,
    sr: int,
    lead_pad_sec: float = 0.5,
    max_latency_ms: float = 800.0,
) -> Tuple[float, float]:
    """Estimate end-to-end voice-changer latency (ms) via zero-mean Pearson RMS-envelope correlation.

    Returns `(latency_ms, peak_corr)` where `peak_corr` is in `[0.0, 1.0]`.
    Returns `(0.0, 0.0)` safely when `rec_wav` is silent or mismatched.
    """
    src = np.asarray(src_wav, dtype=np.float32).reshape(-1)
    rec = np.asarray(rec_wav, dtype=np.float32).reshape(-1)
    if len(src) < int(0.05 * sr) or len(rec) < int(0.05 * sr):
        return 0.0, 0.0
    if float(np.max(np.abs(rec))) < 1e-4 or float(np.max(np.abs(src))) < 1e-4:
        return 0.0, 0.0

    hop_ms = 2.0
    win_ms = 12.0
    e_src = compute_rms_envelope(src, sr=sr, hop_ms=hop_ms, win_ms=win_ms)
    e_rec = compute_rms_envelope(rec, sr=sr, hop_ms=hop_ms, win_ms=win_ms)
    m = len(e_src)
    if m < 5 or len(e_rec) < m:
        return 0.0, 0.0

    e_src_zm = e_src - float(np.mean(e_src))
    src_norm = float(np.linalg.norm(e_src_zm))
    if src_norm < 1e-8:
        # Pure flat steady tone: fallback to uncentered energy norm
        e_src_zm = e_src
        src_norm = float(np.linalg.norm(e_src_zm))
        use_pearson = False
    else:
        use_pearson = True

    lead_frames = (lead_pad_sec * 1000.0) / hop_ms
    k_min = max(0, int(np.floor(lead_frames - 25.0 / hop_ms)))
    k_max = min(len(e_rec) - m, int(np.ceil(lead_frames + max_latency_ms / hop_ms)))
    if k_max < k_min:
        k_min = 0
        k_max = len(e_rec) - m

    raw_corr = correlate(e_rec, e_src_zm, mode="valid", method="auto")
    sub_corr = raw_corr[k_min : k_max + 1]
    if len(sub_corr) == 0:
        return 0.0, 0.0

    cs_rec = np.concatenate([[0.0], np.cumsum(e_rec)])
    cs_sq = np.concatenate([[0.0], np.cumsum(e_rec * e_rec)])
    ks = np.arange(k_min, k_min + len(sub_corr))
    win_sum_sq = cs_sq[ks + m] - cs_sq[ks]
    if use_pearson:
        win_sum = cs_rec[ks + m] - cs_rec[ks]
        win_var = np.maximum(1e-12, win_sum_sq - (win_sum * win_sum) / float(m))
        win_norms = np.sqrt(win_var)
    else:
        win_norms = np.sqrt(np.maximum(1e-12, win_sum_sq))

    norm_corr = sub_corr / (src_norm * win_norms)
    local_best = int(np.argmax(norm_corr))
    peak_corr = float(np.clip(norm_corr[local_best], 0.0, 1.0))

    delta = 0.0
    if 0 < local_best < len(norm_corr) - 1:
        y0, y1, y2 = float(norm_corr[local_best - 1]), float(norm_corr[local_best]), float(norm_corr[local_best + 1])
        denom = y0 - 2.0 * y1 + y2
        if abs(denom) > 1e-12:
            delta = float(np.clip(0.5 * (y0 - y2) / denom, -0.5, 0.5))

    best_frame = float(k_min + local_best) + delta
    latency_ms = max(0.0, (best_frame - lead_frames) * hop_ms)
    return round(float(latency_ms), 2), round(peak_corr, 4)


def align_and_trim_recording(
    rec_wav: np.ndarray,
    sr: int,
    src_duration_sec: float,
    lead_pad_sec: float,
    latency_ms: float,
    pre_margin_sec: float = 0.10,
    post_margin_sec: float = 0.25,
) -> np.ndarray:
    """Slice recorded loopback audio cleanly around the aligned transformed speech."""
    rec = np.asarray(rec_wav, dtype=np.float32).reshape(-1)
    start_sec = max(0.0, lead_pad_sec + latency_ms / 1000.0 - pre_margin_sec)
    end_sec = lead_pad_sec + latency_ms / 1000.0 + src_duration_sec + post_margin_sec
    st = max(0, min(len(rec), int(round(start_sec * sr))))
    ed = max(st, min(len(rec), int(round(end_sec * sr))))
    if ed <= st:
        return rec
    return rec[st:ed].copy()


def classify_latency_grade(latency_ms: float) -> Tuple[str, str]:
    """Classify end-to-end gaming voice latency into S/A/B/C tiers."""
    ms = float(latency_ms)
    if ms < 60.0:
        return "S", "Ultra-Low (<60ms)"
    if ms < 110.0:
        return "A", "Good Gaming (<110ms)"
    if ms < 160.0:
        return "B", "Noticeable (110-160ms)"
    return "C", "High Lag (>=160ms)"


def _active_rms_db(wav: np.ndarray, sr: int) -> float:
    arr = np.asarray(wav, dtype=np.float32).reshape(-1)
    frame_len = max(1, int(0.025 * sr))
    n_f = len(arr) // frame_len
    if n_f > 0:
        f_rms = np.sqrt(np.mean(arr[: n_f * frame_len].reshape(n_f, frame_len) ** 2, axis=1) + 1e-10)
        act = f_rms[f_rms > 0.01]
        rms = float(np.sqrt(np.mean((act if len(act) else f_rms) ** 2) + 1e-10))
    else:
        rms = float(np.sqrt(np.mean(arr * arr) + 1e-10))
    return round(float(20.0 * np.log10(rms + 1e-10)), 2)


def _query_nvidia_smi(target_pids: Sequence[int]) -> Tuple[Optional[float], Optional[float]]:
    """Query GPU utilization (%) and VRAM (MB) via `nvidia-smi` if present, else (None, None)."""
    try:
        gpu_res = subprocess.run(
            ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=1.0,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if gpu_res.returncode != 0 or not gpu_res.stdout.strip():
            return None, None
        first_line = gpu_res.stdout.strip().splitlines()[0]
        parts = [p.strip() for p in first_line.split(",")]
        gpu_pct = float(parts[0])
        sys_vram_mb = float(parts[1]) if len(parts) > 1 else None

        proc_vram_mb: Optional[float] = None
        if target_pids:
            app_res = subprocess.run(
                ["nvidia-smi", "--query-compute-apps=pid,used_gpu_memory", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                timeout=1.0,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if app_res.returncode == 0 and app_res.stdout.strip():
                pid_set = {int(p) for p in target_pids}
                total_vram = 0.0
                matched_any = False
                for line in app_res.stdout.strip().splitlines():
                    cols = [c.strip() for c in line.split(",")]
                    if len(cols) >= 2 and cols[0].isdigit() and int(cols[0]) in pid_set:
                        matched_any = True
                        try:
                            total_vram += float(cols[1])
                        except ValueError:
                            pass
                if matched_any:
                    proc_vram_mb = total_vram

        return gpu_pct, (proc_vram_mb if proc_vram_mb is not None else sys_vram_mb)
    except Exception:
        return None, None


class ProcessPerfMonitor:
    """Background 0.5s process-group CPU / RAM / NVIDIA GPU & VRAM sampler."""

    def __init__(
        self,
        process_keyword: Optional[str] = None,
        pids: Optional[Sequence[int]] = None,
        interval_sec: float = 0.5,
    ) -> None:
        self.process_keyword = (process_keyword or "").strip().lower() or None
        self.explicit_pids = [int(p) for p in pids] if pids else None
        self.interval_sec = max(0.15, float(interval_sec))
        self._stop_evt = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._procs: Dict[int, Any] = {}
        self._samples: List[Dict[str, Any]] = []
        self._cpu_count = max(1, os.cpu_count() or 1)
        self._matched_pids: set[int] = set()

    def _refresh_target_procs(self) -> List[Any]:
        import psutil

        active: List[Any] = []
        if self.explicit_pids is not None:
            wanted = set(self.explicit_pids)
            for pid in wanted:
                proc = self._procs.get(pid)
                if proc is None:
                    try:
                        proc = psutil.Process(pid)
                        proc.cpu_percent(interval=None)
                        self._procs[pid] = proc
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        continue
                if proc.is_running():
                    active.append(proc)
                    self._matched_pids.add(pid)
            return active

        if not self.process_keyword:
            return active

        for proc in psutil.process_iter(["pid", "name"]):
            try:
                pid = int(proc.info["pid"])
                name = str(proc.info.get("name") or "").lower()
                if self.process_keyword not in name:
                    continue
                if pid not in self._procs:
                    proc.cpu_percent(interval=None)
                    self._procs[pid] = proc
                cached = self._procs[pid]
                if cached.is_running():
                    active.append(cached)
                    self._matched_pids.add(pid)
            except Exception:
                continue
        return active

    def _sample_once(self) -> None:
        import psutil

        procs = self._refresh_target_procs()
        cpu_total = 0.0
        ram_bytes = 0
        pids_now: List[int] = []
        for p in procs:
            try:
                cpu_total += float(p.cpu_percent(interval=None))
                ram_bytes += int(p.memory_info().rss)
                pids_now.append(int(p.pid))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        if not procs and not self.process_keyword and self.explicit_pids is None:
            return

        gpu_pct, vram_mb = _query_nvidia_smi(pids_now)
        self._samples.append(
            {
                "t": round(time.monotonic(), 3),
                "pids": pids_now,
                "cpu_pct_total": round(cpu_total, 2),
                "cpu_pct_norm": round(cpu_total / self._cpu_count, 2),
                "ram_mb": round(ram_bytes / (1024.0 * 1024.0), 2),
                "gpu_pct": gpu_pct,
                "vram_mb": vram_mb,
            }
        )

    def _run_loop(self) -> None:
        self._refresh_target_procs()
        # Brief initial prime interval so the very first sample produces meaningful CPU%
        if self._stop_evt.wait(min(0.2, self.interval_sec)):
            self._sample_once()
            return
        while not self._stop_evt.is_set():
            self._sample_once()
            if self._stop_evt.wait(self.interval_sec):
                break

    def start(self) -> "ProcessPerfMonitor":
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._run_loop, name="vc_perf_monitor", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> Dict[str, Any]:
        self._stop_evt.set()
        if self._thread is not None:
            self._thread.join(timeout=2.5)
            self._thread = None
        if not self._samples:
            self._sample_once()
        return self.summary()

    def summary(self) -> Dict[str, Any]:
        if not self._samples:
            return {
                "matched_pids": sorted(self._matched_pids),
                "samples": 0,
                "cpu_avg_pct": None,
                "cpu_p95_pct": None,
                "cpu_total_avg_pct": None,
                "ram_peak_mb": None,
                "gpu_avg_pct": None,
                "vram_peak_mb": None,
            }
        cpus_norm = [float(s["cpu_pct_norm"]) for s in self._samples]
        cpus_tot = [float(s["cpu_pct_total"]) for s in self._samples]
        rams = [float(s["ram_mb"]) for s in self._samples]
        gpus = [float(s["gpu_pct"]) for s in self._samples if s["gpu_pct"] is not None]
        vrams = [float(s["vram_mb"]) for s in self._samples if s["vram_mb"] is not None]
        return {
            "matched_pids": sorted(self._matched_pids),
            "samples": len(self._samples),
            "cpu_avg_pct": round(float(np.mean(cpus_norm)), 2),
            "cpu_p95_pct": round(float(np.percentile(cpus_norm, 95)), 2),
            "cpu_total_avg_pct": round(float(np.mean(cpus_tot)), 2),
            "ram_peak_mb": round(float(np.max(rams)), 2),
            "gpu_avg_pct": round(float(np.mean(gpus)), 2) if gpus else None,
            "vram_peak_mb": round(float(np.max(vrams)), 2) if vrams else None,
        }

    def __enter__(self) -> "ProcessPerfMonitor":
        return self.start()

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.stop()


def _load_source_mono(src_path: Union[str, Path], sr: int) -> np.ndarray:
    wav_orig, wav_16k, wav_48k, orig_sr = load_audio_multi(str(src_path))
    if sr == 48000:
        return np.asarray(wav_48k, dtype=np.float32).reshape(-1)
    if sr == 16000:
        return np.asarray(wav_16k, dtype=np.float32).reshape(-1)
    if orig_sr == sr:
        return np.asarray(wav_orig, dtype=np.float32).reshape(-1)
    return librosa.resample(np.asarray(wav_orig, dtype=np.float32), orig_sr=orig_sr, target_sr=sr).astype(np.float32)


def _negotiate_channels(dev_idx: int, max_ch: int, sr: int, is_output: bool) -> int:
    """Find a PortAudio-supported channel count (1 -> 2 -> native max_ch) for Windows WASAPI / macOS."""
    import sounddevice as sd

    seen = set()
    for ch in (1, 2, max_ch):
        if ch <= 0 or ch > max_ch or ch in seen:
            continue
        seen.add(ch)
        try:
            if is_output:
                sd.check_output_settings(device=dev_idx, samplerate=sr, channels=ch, dtype="float32")
            else:
                sd.check_input_settings(device=dev_idx, samplerate=sr, channels=ch, dtype="float32")
            return ch
        except Exception:
            continue
    return max(1, max_ch)


def run_loopback_clip(
    src_path: Union[str, Path],
    play_dev: Union[str, int],
    rec_dev: Union[str, int],
    sr: int = 48000,
    lead_pad_sec: float = 0.5,
    tail_pad_sec: float = 1.5,
    wire_baseline_ms: float = 0.0,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Play one frozen source clip into `play_dev` while recording `rec_dev`, measure latency & trim cleanly."""
    import sounddevice as sd

    play_idx, play_info = resolve_device_index(play_dev, "output")
    rec_idx, rec_info = resolve_device_index(rec_dev, "input")

    out_ch = _negotiate_channels(play_idx, int(play_info["channels"]), sr, is_output=True)
    in_ch = _negotiate_channels(rec_idx, int(rec_info["channels"]), sr, is_output=False)

    src_wav = _load_source_mono(src_path, sr=sr)
    src_dur = len(src_wav) / float(sr)
    lead_n = max(0, int(round(lead_pad_sec * sr)))
    tail_n = max(0, int(round(tail_pad_sec * sr)))
    out_mono = np.concatenate([np.zeros(lead_n, dtype=np.float32), src_wav, np.zeros(tail_n, dtype=np.float32)])
    total_n = len(out_mono)

    # Place mono speech on standard L/R front channels (0..min(2, out_ch)) so 8ch/16ch virtual cables don't 4x-sum
    out_buf = np.zeros((total_n, out_ch), dtype=np.float32)
    active_out_cols = min(2, out_ch)
    out_buf[:, :active_out_cols] = out_mono[:, None]

    stream_offset_ms = 0.0
    xrun_count = 0
    same_hostapi = play_info["hostapi"] == rec_info["hostapi"]
    if same_hostapi and out_ch == in_ch:
        rec_mat = sd.playrec(
            out_buf,
            samplerate=sr,
            channels=out_ch,
            dtype="float32",
            device=(rec_idx, play_idx),
            blocking=True,
        )
        if rec_mat.ndim == 2:
            rec_raw = rec_mat[:, 0].copy() if in_ch == 1 else np.mean(rec_mat[:, : min(2, in_ch)], axis=1).astype(np.float32)
        else:
            rec_raw = rec_mat.reshape(-1)
    else:
        rec_chunks: List[np.ndarray] = []
        rec_t0: List[float] = []
        play_t0: List[float] = []
        barrier = threading.Barrier(2)
        err_box: List[BaseException] = []

        def _rec_worker() -> None:
            nonlocal xrun_count
            try:
                rec_frames = np.zeros(total_n, dtype=np.float32)
                pos = 0
                with sd.InputStream(device=rec_idx, samplerate=sr, channels=in_ch, dtype="float32") as istream:
                    barrier.wait(timeout=5.0)
                    rec_t0.append(time.perf_counter())
                    while pos < total_n:
                        need = min(1024, total_n - pos)
                        data, overflowed = istream.read(need)
                        if overflowed:
                            xrun_count += 1
                        mono_blk = data[:, 0] if in_ch == 1 else np.mean(data[:, : min(2, in_ch)], axis=1)
                        rec_frames[pos : pos + len(mono_blk)] = mono_blk
                        pos += len(mono_blk)
                rec_chunks.append(rec_frames)
            except BaseException as exc:
                err_box.append(exc)
                barrier.abort()

        def _play_worker() -> None:
            try:
                with sd.OutputStream(device=play_idx, samplerate=sr, channels=out_ch, dtype="float32") as ostream:
                    barrier.wait(timeout=5.0)
                    play_t0.append(time.perf_counter())
                    for st in range(0, total_n, 1024):
                        ostream.write(out_buf[st : st + 1024])
            except BaseException as exc:
                err_box.append(exc)
                barrier.abort()

        t_r = threading.Thread(target=_rec_worker, daemon=True)
        t_p = threading.Thread(target=_play_worker, daemon=True)
        t_r.start()
        t_p.start()
        t_r.join()
        t_p.join()
        if err_box:
            raise RuntimeError(f"Dual-stream loopback failed: {err_box[0]}") from err_box[0]
        rec_raw = rec_chunks[0] if rec_chunks else np.zeros(total_n, dtype=np.float32)
        if play_t0 and rec_t0:
            stream_offset_ms = (play_t0[0] - rec_t0[0]) * 1000.0

    raw_lat_ms, corr = estimate_envelope_latency_ms(src_wav, rec_raw, sr=sr, lead_pad_sec=lead_pad_sec)
    latency_ms = round(max(0.0, raw_lat_ms - stream_offset_ms - float(wire_baseline_ms or 0.0)), 2) if corr > 0.0 else 0.0
    grade, grade_desc = classify_latency_grade(latency_ms)

    trimmed = align_and_trim_recording(
        rec_raw,
        sr=sr,
        src_duration_sec=src_dur,
        lead_pad_sec=lead_pad_sec,
        latency_ms=raw_lat_ms,
    )
    active_db = _active_rms_db(trimmed, sr=sr)
    peak_amp = float(np.max(np.abs(trimmed))) if len(trimmed) else 0.0
    clipped = peak_amp >= 0.99

    warning = ""
    if corr < 0.35 or active_db < -55.0:
        warning = "Low correlation or near-silence captured: verify virtual cable routing and voice-changer input/output."

    meta = {
        "file": Path(src_path).name,
        "source_duration_sec": round(src_dur, 3),
        "captured_duration_sec": round(len(trimmed) / float(sr), 3),
        "sample_rate": sr,
        "latency_ms": latency_ms,
        "latency_grade": grade,
        "latency_tier": grade_desc,
        "envelope_corr": corr,
        "active_rms_db": active_db,
        "peak_amp": round(peak_amp, 4),
        "clipped": clipped,
        "xrun_count": xrun_count,
        "wire_baseline_ms": round(float(wire_baseline_ms or 0.0), 2),
        "play_device": f"[{play_idx}] {play_info['name']} ({play_info['hostapi']})",
        "rec_device": f"[{rec_idx}] {rec_info['name']} ({rec_info['hostapi']})",
        "warning": warning,
    }
    return trimmed, meta


def run_multimic_recording(
    rec_devices: Sequence[Union[str, int]],
    names: Sequence[str],
    out_dir: Union[str, Path],
    sr: int = 48000,
    duration_sec: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """Record 2+ input microphones simultaneously into synchronized 48 kHz WAV tracks."""
    import sounddevice as sd

    if len(rec_devices) != len(names):
        raise ValueError("rec_devices and names must have the same length.")
    if len(rec_devices) < 1:
        raise ValueError("Provide at least 1 recording device.")

    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    resolved = [resolve_device_index(d, "input") for d in rec_devices]

    stop_evt = threading.Event()
    barrier = threading.Barrier(len(resolved))
    buffers: List[List[np.ndarray]] = [[] for _ in resolved]
    post_counts = [0 for _ in resolved]
    pre_samples = [0 for _ in resolved]
    post_started = [False for _ in resolved]
    xruns = [0 for _ in resolved]
    errors: List[BaseException] = []

    def _worker(slot: int, dev_idx: int, max_ch: int) -> None:
        try:
            in_ch = _negotiate_channels(dev_idx, max_ch, sr, is_output=False)

            def _cb(indata, frames, time_info, status) -> None:
                if status:
                    xruns[slot] += 1
                mono = indata[:, 0].copy() if in_ch == 1 else np.mean(indata[:, : min(2, in_ch)], axis=1)
                arr = mono.astype(np.float32)
                buffers[slot].append(arr)
                if post_started[slot]:
                    post_counts[slot] += len(arr)
                else:
                    pre_samples[slot] += len(arr)

            with sd.InputStream(device=dev_idx, samplerate=sr, channels=in_ch, dtype="float32", callback=_cb):
                barrier.wait(timeout=5.0)
                post_started[slot] = True
                while not stop_evt.is_set():
                    stop_evt.wait(0.05)
        except BaseException as exc:
            errors.append(exc)
            barrier.abort()

    threads = [
        threading.Thread(target=_worker, args=(i, idx, int(info["channels"])), daemon=True)
        for i, (idx, info) in enumerate(resolved)
    ]
    for t in threads:
        t.start()

    if duration_sec is not None and duration_sec > 0:
        time.sleep(float(duration_sec))
    else:
        input()  # Wait for user pressing Enter
    stop_evt.set()
    for t in threads:
        t.join(timeout=3.0)

    if errors:
        raise RuntimeError(f"Multi-mic recording error: {errors[0]}") from errors[0]

    has_post = all(pc > 0 for pc in post_counts)
    tracks = []
    for slot_i, bufs in enumerate(buffers):
        full = np.concatenate(bufs) if bufs else np.zeros(0, dtype=np.float32)
        if has_post and pre_samples[slot_i] > 0:
            full = full[pre_samples[slot_i] :]
        tracks.append(full)
    min_len = min((len(t) for t in tracks), default=0)
    summaries: List[Dict[str, Any]] = []

    for (dev_idx, dev_info), name, wav in zip(resolved, names, tracks):
        aligned = wav[:min_len] if min_len > 0 else wav
        safe_name = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in name).strip("_") or f"track_{dev_idx}"
        fp = out_path / f"{safe_name}.wav"
        sf.write(str(fp), aligned, sr, subtype="PCM_16")
        peak_amp = float(np.max(np.abs(aligned))) if len(aligned) else 0.0
        summaries.append(
            {
                "name": name,
                "path": str(fp),
                "device": f"[{dev_idx}] {dev_info['name']} ({dev_info['hostapi']})",
                "duration_sec": round(len(aligned) / float(sr), 3),
                "active_rms_db": _active_rms_db(aligned, sr=sr) if len(aligned) else -100.0,
                "peak_amp": round(peak_amp, 4),
            }
        )
    return summaries


def run_multi_loopback_clip(
    src_path: Union[str, Path],
    play_dev: Union[str, int],
    rec_devices: Sequence[Union[str, int]],
    sr: int = 48000,
    lead_pad_sec: float = 0.5,
    tail_pad_sec: float = 1.5,
) -> List[Tuple[np.ndarray, Dict[str, Any]]]:
    """Play one frozen source clip into `play_dev` while recording N virtual-cable inputs synchronously."""
    devs = list(rec_devices)
    if not devs:
        raise ValueError("Provide at least 1 recording device.")
    if len(devs) == 1:
        trimmed, meta = run_loopback_clip(
            src_path=src_path,
            play_dev=play_dev,
            rec_dev=devs[0],
            sr=sr,
            lead_pad_sec=lead_pad_sec,
            tail_pad_sec=tail_pad_sec,
        )
        return [(trimmed, meta)]

    import sounddevice as sd

    play_idx, play_info = resolve_device_index(play_dev, "output")
    resolved_recs = [resolve_device_index(d, "input") for d in devs]
    out_ch = _negotiate_channels(play_idx, int(play_info["channels"]), sr, is_output=True)
    rec_chs = [_negotiate_channels(r_idx, int(r_info["channels"]), sr, is_output=False) for r_idx, r_info in resolved_recs]

    src_wav = _load_source_mono(src_path, sr=sr)
    src_dur = len(src_wav) / float(sr)
    lead_n = max(0, int(round(lead_pad_sec * sr)))
    tail_n = max(0, int(round(tail_pad_sec * sr)))
    out_mono = np.concatenate([np.zeros(lead_n, dtype=np.float32), src_wav, np.zeros(tail_n, dtype=np.float32)])
    total_n = len(out_mono)

    out_buf = np.zeros((total_n, out_ch), dtype=np.float32)
    out_buf[:, : min(2, out_ch)] = out_mono[:, None]

    n_rec = len(resolved_recs)
    barrier = threading.Barrier(n_rec + 1)
    rec_bufs: List[np.ndarray] = [np.zeros(total_n, dtype=np.float32) for _ in range(n_rec)]
    rec_t0: List[float] = [0.0 for _ in range(n_rec)]
    play_t0: List[float] = []
    errors: List[BaseException] = []

    def _rec_worker(slot: int, r_idx: int, in_ch: int) -> None:
        try:
            pos = 0
            arr = rec_bufs[slot]
            with sd.InputStream(device=r_idx, samplerate=sr, channels=in_ch, dtype="float32") as istream:
                barrier.wait(timeout=5.0)
                rec_t0[slot] = time.perf_counter()
                while pos < total_n:
                    need = min(1024, total_n - pos)
                    data, _ = istream.read(need)
                    mono_blk = data[:, 0] if in_ch == 1 else np.mean(data[:, : min(2, in_ch)], axis=1)
                    take = min(len(mono_blk), total_n - pos)
                    arr[pos : pos + take] = mono_blk[:take]
                    pos += take
        except BaseException as exc:
            errors.append(exc)
            barrier.abort()

    def _play_worker() -> None:
        try:
            with sd.OutputStream(device=play_idx, samplerate=sr, channels=out_ch, dtype="float32") as ostream:
                barrier.wait(timeout=5.0)
                play_t0.append(time.perf_counter())
                for st in range(0, total_n, 1024):
                    ostream.write(out_buf[st : st + 1024])
        except BaseException as exc:
            errors.append(exc)
            barrier.abort()

    threads = [
        threading.Thread(target=_rec_worker, args=(i, r_idx, ch), daemon=True)
        for i, ((r_idx, _info), ch) in enumerate(zip(resolved_recs, rec_chs))
    ]
    t_play = threading.Thread(target=_play_worker, daemon=True)
    for t in threads:
        t.start()
    t_play.start()
    for t in threads:
        t.join()
    t_play.join()

    if errors:
        raise RuntimeError(f"Multi-track loopback failed: {errors[0]}") from errors[0]

    pt0 = play_t0[0] if play_t0 else 0.0
    outputs: List[Tuple[np.ndarray, Dict[str, Any]]] = []
    for slot, ((r_idx, r_info), rec_raw) in enumerate(zip(resolved_recs, rec_bufs)):
        raw_lat_ms, corr = estimate_envelope_latency_ms(src_wav, rec_raw, sr=sr, lead_pad_sec=lead_pad_sec)
        stream_offset_ms = ((pt0 - rec_t0[slot]) * 1000.0) if (pt0 > 0 and rec_t0[slot] > 0) else 0.0
        latency_ms = round(max(0.0, raw_lat_ms - stream_offset_ms), 2) if corr > 0.0 else 0.0
        grade, grade_desc = classify_latency_grade(latency_ms)

        trimmed = align_and_trim_recording(
            rec_raw,
            sr=sr,
            src_duration_sec=src_dur,
            lead_pad_sec=lead_pad_sec,
            latency_ms=raw_lat_ms,
        )
        active_db = _active_rms_db(trimmed, sr=sr)
        peak_amp = float(np.max(np.abs(trimmed))) if len(trimmed) else 0.0
        clipped = peak_amp >= 0.99
        warning = ""
        if corr < 0.35 or active_db < -55.0:
            warning = "Low correlation or near-silence captured: verify virtual cable routing and voice-changer input/output."
        meta = {
            "file": Path(src_path).name,
            "source_duration_sec": round(src_dur, 3),
            "captured_duration_sec": round(len(trimmed) / float(sr), 3),
            "sample_rate": sr,
            "latency_ms": latency_ms,
            "latency_grade": grade,
            "latency_tier": grade_desc,
            "envelope_corr": corr,
            "active_rms_db": active_db,
            "peak_amp": round(peak_amp, 4),
            "clipped": clipped,
            "play_device": f"[{play_idx}] {play_info['name']} ({play_info['hostapi']})",
            "rec_device": f"[{r_idx}] {r_info['name']} ({r_info['hostapi']})",
            "warning": warning,
        }
        outputs.append((trimmed, meta))
    return outputs


class LiveMultiMicSession:
    """Non-blocking synchronized multi-microphone live capture session for beginner GUI workflows."""

    def __init__(
        self,
        tracks: Sequence[Tuple[str, Union[str, int], bool]],
        sr: int = 48000,
    ) -> None:
        if not tracks:
            raise ValueError("Provide at least 1 recording track.")
        self.tracks: List[Tuple[str, Union[str, int], bool]] = [
            (str(name).strip() or f"track_{i + 1}", dev, bool(is_src))
            for i, (name, dev, is_src) in enumerate(tracks)
        ]
        self.sr = int(sr)
        self._stop_evt = threading.Event()
        self._lock = threading.Lock()
        self._buffers: List[List[np.ndarray]] = [[] for _ in self.tracks]
        self._pre_samples: List[int] = [0 for _ in self.tracks]
        self._post_samples: List[int] = [0 for _ in self.tracks]
        self._post_started: List[bool] = [False for _ in self.tracks]
        self._xruns: List[int] = [0 for _ in self.tracks]
        self._errors: List[BaseException] = []
        self._threads: List[threading.Thread] = []
        self._resolved: List[Tuple[int, Dict[str, Any]]] = []
        self._start_ts: float = 0.0
        self._running: bool = False

    @property
    def is_running(self) -> bool:
        return bool(self._running)

    def elapsed_sec(self) -> float:
        if not self._running or self._start_ts <= 0.0:
            return 0.0
        return max(0.0, time.monotonic() - self._start_ts)

    def start(self) -> "LiveMultiMicSession":
        import sounddevice as sd

        if self._running:
            return self
        self._stop_evt.clear()
        self._errors.clear()
        self._buffers = [[] for _ in self.tracks]
        self._pre_samples = [0 for _ in self.tracks]
        self._post_samples = [0 for _ in self.tracks]
        self._post_started = [False for _ in self.tracks]
        self._xruns = [0 for _ in self.tracks]
        self._resolved = [resolve_device_index(dev, "input") for _nm, dev, _is_src in self.tracks]

        barrier = threading.Barrier(len(self._resolved))
        ready_evt = threading.Event()
        ready_cnt = [0]

        def _worker(slot: int, dev_idx: int, max_ch: int) -> None:
            try:
                in_ch = _negotiate_channels(dev_idx, max_ch, self.sr, is_output=False)

                def _cb(indata, frames, time_info, status) -> None:
                    mono = indata[:, 0].copy() if in_ch == 1 else np.mean(indata[:, : min(2, in_ch)], axis=1)
                    arr = mono.astype(np.float32)
                    with self._lock:
                        if status:
                            self._xruns[slot] += 1
                        self._buffers[slot].append(arr)
                        if self._post_started[slot]:
                            self._post_samples[slot] += len(arr)
                        else:
                            self._pre_samples[slot] += len(arr)

                with sd.InputStream(device=dev_idx, samplerate=self.sr, channels=in_ch, dtype="float32", callback=_cb):
                    barrier.wait(timeout=5.0)
                    with self._lock:
                        self._post_started[slot] = True
                        ready_cnt[0] += 1
                        if ready_cnt[0] >= len(self._resolved):
                            ready_evt.set()
                    while not self._stop_evt.is_set():
                        self._stop_evt.wait(0.05)
            except BaseException as exc:
                with self._lock:
                    self._errors.append(exc)
                    ready_evt.set()
                barrier.abort()

        self._threads = [
            threading.Thread(target=_worker, args=(i, idx, int(info["channels"])), daemon=True)
            for i, (idx, info) in enumerate(self._resolved)
        ]
        self._start_ts = time.monotonic()
        self._running = True
        for t in self._threads:
            t.start()

        ready_evt.wait(timeout=4.0)
        if self._errors:
            err = self._errors[0]
            self.abort()
            raise RuntimeError(f"Live multi-mic start failed: {err}") from err
        self._start_ts = time.monotonic()
        return self

    def abort(self) -> None:
        self._stop_evt.set()
        for t in self._threads:
            t.join(timeout=2.5)
        self._threads.clear()
        with self._lock:
            self._buffers = [[] for _ in self.tracks]
        self._running = False

    def stop_and_save(self, session_dir: Union[str, Path], clip_stem: str = "take_01") -> Dict[str, Any]:
        self._stop_evt.set()
        for t in self._threads:
            t.join(timeout=3.0)
        self._threads.clear()
        self._running = False

        if self._errors:
            with self._lock:
                self._buffers = [[] for _ in self.tracks]
            raise RuntimeError(f"Live multi-mic error: {self._errors[0]}") from self._errors[0]

        out_root = Path(session_dir)
        out_root.mkdir(parents=True, exist_ok=True)

        with self._lock:
            has_post = all(ps > 0 for ps in self._post_samples)
            raw_tracks = []
            for s_i, bufs in enumerate(self._buffers):
                full = np.concatenate(bufs) if bufs else np.zeros(0, dtype=np.float32)
                if has_post and self._pre_samples[s_i] > 0:
                    full = full[self._pre_samples[s_i] :]
                raw_tracks.append(full)
            self._buffers = [[] for _ in self.tracks]

        non_empty = [len(t) for t in raw_tracks if len(t) > 0]
        if not non_empty:
            return {
                "clip_stem": clip_stem,
                "tracks": [],
                "source_dir": None,
                "source_path": None,
                "vc_dirs": [],
            }

        min_len = min(non_empty) if len(non_empty) == len(raw_tracks) else max(non_empty)
        used_folders = {"_source"}
        saved_tracks: List[Dict[str, Any]] = []
        source_dir: Optional[str] = None
        source_path: Optional[str] = None
        vc_dirs: List[Dict[str, Any]] = []

        for idx, ((name, _dev, is_src), (dev_idx, dev_info), wav) in enumerate(
            zip(self.tracks, self._resolved, raw_tracks)
        ):
            aligned = wav[:min_len] if len(wav) >= min_len else np.pad(wav, (0, min_len - len(wav)))
            if is_src:
                sub_dir = out_root / "_source"
            else:
                safe = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in name).strip("_") or f"vc_{idx}"
                base_safe = safe
                suffix_n = 2
                while safe in used_folders:
                    safe = f"{base_safe}_{suffix_n}"
                    suffix_n += 1
                used_folders.add(safe)
                sub_dir = out_root / safe

            sub_dir.mkdir(parents=True, exist_ok=True)
            fp = sub_dir / f"{clip_stem}.wav"
            sf.write(str(fp), aligned, self.sr, subtype="PCM_16")

            dur_s = round(len(aligned) / float(self.sr), 3)
            rms_db = _active_rms_db(aligned, sr=self.sr) if len(aligned) else -100.0
            peak_amp = round(float(np.max(np.abs(aligned))) if len(aligned) else 0.0, 4)
            silent = bool(rms_db < -55.0 or peak_amp < 0.002)

            rec_meta = {
                "name": name,
                "path": str(fp),
                "dir": str(sub_dir),
                "device": f"[{dev_idx}] {dev_info['name']} ({dev_info['hostapi']})",
                "is_source": bool(is_src),
                "duration_sec": dur_s,
                "active_rms_db": rms_db,
                "peak_amp": peak_amp,
                "silent": silent,
            }
            saved_tracks.append(rec_meta)
            if is_src and source_path is None:
                source_dir = str(sub_dir)
                source_path = str(fp)
            elif not is_src:
                vc_dirs.append(rec_meta)

        return {
            "clip_stem": clip_stem,
            "tracks": saved_tracks,
            "source_dir": source_dir,
            "source_path": source_path,
            "vc_dirs": vc_dirs,
        }


def probe_loopback_signal(
    play_dev: Union[str, int],
    rec_devices: Sequence[Union[str, int]],
    src_path: Optional[Union[str, Path]] = None,
    sr: int = 48000,
) -> List[Dict[str, Any]]:
    """Run a quick ~2s signal probe through virtual cable(s) to verify wiring and capture levels."""
    with tempfile.TemporaryDirectory(prefix="vc_probe_") as td:
        probe_wav = Path(td) / "probe.wav"
        loaded = False
        if src_path and Path(src_path).is_file():
            try:
                wav_src = _load_source_mono(src_path, sr=sr)
                if len(wav_src) >= int(0.3 * sr):
                    sf.write(str(probe_wav), wav_src[: int(2.2 * sr)], sr, subtype="PCM_16")
                    loaded = True
            except Exception:
                loaded = False
        if not loaded:
            dur = 1.8
            t = np.arange(int(dur * sr), dtype=np.float32) / float(sr)
            env = 0.55 + 0.45 * np.sin(2.0 * np.pi * 3.5 * t)
            tone = (
                0.55 * np.sin(2.0 * np.pi * 220.0 * t)
                + 0.30 * np.sin(2.0 * np.pi * 660.0 * t)
                + 0.15 * np.sin(2.0 * np.pi * 1320.0 * t)
            ) * env
            fade = min(int(0.03 * sr), len(tone) // 4)
            if fade > 0:
                ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
                tone[:fade] *= ramp
                tone[-fade:] *= ramp[::-1]
            sf.write(str(probe_wav), (0.35 * tone).astype(np.float32), sr, subtype="PCM_16")

        pairs = run_multi_loopback_clip(
            src_path=probe_wav,
            play_dev=play_dev,
            rec_devices=rec_devices,
            sr=sr,
            lead_pad_sec=0.3,
            tail_pad_sec=0.7,
        )
        results: List[Dict[str, Any]] = []
        for _wav, meta in pairs:
            rms_db = float(meta.get("active_rms_db", -100.0))
            corr = float(meta.get("envelope_corr", 0.0))
            ok = bool(rms_db >= -50.0 and corr >= 0.30)
            results.append(
                {
                    "rec_device": meta.get("rec_device", ""),
                    "ok": ok,
                    "active_rms_db": rms_db,
                    "peak_amp": float(meta.get("peak_amp", 0.0)),
                    "latency_ms": float(meta.get("latency_ms", 0.0)),
                    "envelope_corr": corr,
                    "warning": meta.get("warning", ""),
                }
            )
        return results
