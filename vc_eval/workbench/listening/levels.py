"""Offline listening gain inputs. No file names, model calls or score writes."""
import re
import shutil
import subprocess

import numpy as np


def measure(samples, rate):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise ValueError("缺少 FFmpeg，暂不可测量响度")
    channels = 1 if samples.ndim == 1 else samples.shape[1]
    cmd = [ffmpeg, "-nostdin", "-hide_banner", "-nostats", "-f", "f32le",
           "-ar", str(rate), "-ac", str(channels), "-i", "pipe:0",
           "-af", "ebur128=peak=true:framelog=verbose", "-f", "null", "-"]
    proc = subprocess.run(cmd, input=samples.astype("<f4", copy=False).tobytes(),
                          stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=20,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    summary = proc.stderr.decode("utf-8", "replace").split("Summary:")[-1]
    level = re.search(r"I:\s+(-?[\d.]+) LUFS", summary)
    peak = re.search(r"Peak:\s+(-?[\d.]+) dBFS", summary)
    if proc.returncode or not peak:
        raise ValueError("无法测量真峰值，保留原始响度")
    return dict(lufs=float(level[1]) if level and float(level[1]) > -70 else None,
                peak=float(peak[1]))


def active_level(dry, output, offset, segments=None):
    """Joint activity estimate, over aligned 40ms windows of 16k mono signals."""
    start = offset * 16
    a, b = dry[max(0, start):], output[max(0, -start):]
    n = min(len(a), len(b)) // 640
    if n < 10:
        return None
    power = np.array([(x[:n*640].reshape(n, 640)**2).mean(axis=1) for x in (a, b)])
    threshold = np.maximum(1e-7, np.percentile(power, 90, axis=1) * .01)
    keep = (power > threshold[:, None]).all(axis=0)
    if segments is not None:
        times = np.arange(n)*40 + max(0, -offset)
        valid = np.zeros(n, dtype=bool)
        for seg in segments:
            valid |= (times >= seg[0][0]) & (times + 40 <= seg[-1][0])
        keep &= valid
    if keep.sum() < 10:
        return None
    return np.round(10 * np.log10(power[:, keep].mean(axis=1)), 2).tolist()
