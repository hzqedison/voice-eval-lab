"""Bounded per-pair preview derived only from verified bytes."""
import io
from math import gcd

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from ..rendering import MAX_BYTES, MAX_SECONDS


def decode(data, output):
    if len(data) > MAX_BYTES:
        raise ValueError("复听文件超过 64 MiB")
    try:
        with sf.SoundFile(io.BytesIO(data)) as f:
            rate = f.samplerate
            if (rate not in (44100, 48000) or f.channels not in (1, 2)
                    or f.format != ("MP3" if output else "WAV")
                    or (output and f.subtype != "MPEG_LAYER_III")):
                raise ValueError("复听音频格式不符")
            x = f.read(rate * MAX_SECONDS + 1, dtype="float32", always_2d=True)
    except sf.SoundFileError as exc:
        raise ValueError("复听音频解码失败") from exc
    if not 0 < len(x) <= MAX_SECONDS * rate or not np.isfinite(x).all():
        raise ValueError("音频为空、过长或样本异常")
    return x, rate


def peaks(x, rate):
    levels = []
    for step in (10, 50, 250):
        # Integer sample boundaries avoid 44.1 kHz cumulative drift.
        idx = np.arange(0, len(x), rate * step // 1000)
        bounds = np.column_stack([np.minimum.reduceat(x, idx), np.maximum.reduceat(x, idx)])
        values = np.rint(np.clip(bounds, -1, 1) * 127).astype(np.int8)
        levels.append(dict(step=step, values=values.ravel().tolist()))
    return dict(ms=round(1000 * len(x) / rate), levels=levels)


def analyze(pair, part):
    from .alignment import mapping
    from .levels import active_level, measure

    tracks, mono, readings = [], [], []
    for i, data in enumerate(pair):
        x, rate = decode(data, i == 1)
        y = x.mean(axis=1)
        if part == "base":
            tracks.append(peaks(y, rate))
        elif part == "levels":
            readings.append(measure(x, rate))
        divisor = gcd(rate, 16000)
        mono.append(resample_poly(y, 16000 // divisor, rate // divisor))
        del x, y
    result = mapping(*mono, dynamic=part == "dynamic")
    if part == "levels":
        active = active_level(*mono, result["offset"], result["segments"]) if result["segments"] else None
        return dict(readings=readings, active=active)
    return dict(tracks=tracks, mapping=result)
