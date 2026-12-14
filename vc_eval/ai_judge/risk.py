"""Local, post-listening dual-track screening. Events request review, never votes."""
import hashlib
import io

import numpy as np
import soundfile as sf
from scipy import signal
from scipy.ndimage import convolve1d, maximum_filter1d, minimum_filter1d

from vc_eval.audio_io import resample_deterministic

VERSION = "dual-track-3.1"
RATE = 16000
HOP = 160  # 10 ms


def decode(data):
    x, sr = sf.read(io.BytesIO(data))
    if sr < RATE:
        raise ValueError("bandwidth")
    return resample_deterministic(x, sr, RATE).astype(np.float64)


def _db(x):
    return 10 * np.log10(np.mean(x**2, axis=1) + 1e-11)


def _energy(x):
    return _db(x[: len(x) // HOP * HOP].reshape(-1, HOP))


def _overlap(a, b, lag):
    i, j = max(0, -lag), max(0, lag)
    n = max(0, min(len(a) - i, len(b) - j))
    return a[i : i + n], b[j : j + n]


def _correlations(a, b, limit, minimum=80):
    # Positive lag means the output follows the source. Penalize short overlaps.
    required = max(minimum, int(0.8 * max(len(a), len(b))))
    for lag in range(-limit, limit + 1):
        left, right = _overlap(a, b, lag)
        if min(len(left), len(right)) < required:
            continue
        left = left - left.mean()
        right = right - right.mean()
        scale = np.linalg.norm(left) * np.linalg.norm(right)
        if scale > 1e-6:
            yield float(left @ right / scale) * len(left) / min(len(a), len(b)), lag


def _align(a, b, coverage=None):
    if min(len(a), len(b)) < 120:
        raise ValueError("short")
    if min(a.std(), b.std()) < 3:
        raise ValueError("flat")
    scores = sorted(_correlations(a, b, 450), reverse=True)
    if not scores or scores[0][0] < 0.60:
        raise ValueError("mismatch")
    corr, lag = scores[0]
    if any(abs(k - lag) > 5 and r > corr - 0.05 for r, k in scores):
        raise ValueError("ambiguous")
    # A good overlap alone can mask loss of the first/last syllable.
    length = min(len(a) - max(-lag, 0), len(b) - max(lag, 0))
    for env, begin in ((a, max(-lag, 0)), (b, max(lag, 0))):
        threshold = np.percentile(env, 90) - 10
        for edge in (env[:begin], env[begin + length :]):
            if any(_runs(edge > threshold, 8)):
                raise ValueError("truncated")
    a, b = _overlap(a, b, lag)
    # A missing source syllable is not a clean result. The opposite direction
    # can be an inserted sound, precisely what we want to inspect.
    strong = a > np.percentile(a, 90) - 9
    quiet = maximum_filter1d(b, 9) < np.percentile(b, 90) - 19
    gaps = list(_runs(strong & quiet, 8))
    if gaps:
        if coverage is None:
            raise ValueError("coverage")
        coverage.update(lag=lag, corr=round(corr, 3), length=len(a), gaps=gaps, excluded=list(gaps))
    # Seek an independent local lag on short windows as well. A single
    # inserted gap can shift a syllable while the rest of a long file matches.
    for start in range(0, len(a) - 79, 40):
        left, right = a[start : start + 80], b[start : start + 80]
        if min(left.std(), right.std()) < 5:
            if gaps:
                coverage["excluded"].append((start, start + 80))
            continue
        local = list(_correlations(left, right, 20, minimum=60))
        best, shift = max(local, default=(-1, 0))
        current = next((r for r, k in local if k == 0), -1)
        # A louder shared syllable can conceal a local shift in the longer window.
        if gaps and current < 0.42:
            coverage["excluded"].append((start, start + 80))
        if abs(shift) > 3 and best > 0.70 and best > current + 0.22:
            raise ValueError("drift")
    width = min(200, len(a))
    active = np.percentile(b, 90) - 18
    for start in np.linspace(0, len(a) - width, int(np.ceil(len(a) / width)), dtype=int):
        left, right = a[start : start + width], b[start : start + width]
        # A suppressed lead-in has no timing landmarks. Still reject a
        # measurable shift, even in a relatively quiet passage.
        if max(left.std(), right.std()) < 3:
            if gaps:
                coverage["excluded"].append((int(start), int(start + width)))
            continue
        local = list(_correlations(left, right, 20))
        best, shift = max(local, default=(-1, 0))
        current = next((r for r, k in local if k == 0), -1)
        if abs(shift) > 3 and best > max(0.55, current + 0.07):
            raise ValueError("drift")
        if gaps and (current < 0.42 or min(left.std(), right.std()) < 3):
            # Low activity may hide a shifted syllable. Require positive evidence
            # for every local window even if the legacy whole-track check skips it.
            coverage["excluded"].append((int(start), int(start + width)))
        if current < 0.42 and np.percentile(right, 95) > active:
            # A weak window spanning a known gap is excluded in full. Independent
            # timing shifts or unrelated failures still invalidate the entire track.
            if not any(i < start + width and j > start for i, j in gaps):
                raise ValueError("drift")
    return lag, round(corr, 3)


def _periodicity(x):
    # Normalized autocorrelation of the voiced band, 40 ms windows, ~70–350 Hz.
    low = signal.sosfilt(signal.butter(3, 1100, fs=RATE, output="sos"), x)
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(low, 320), 640)[::HOP][:-1]
    result = []
    for pos in range(0, len(frames), 256):
        y = frames[pos : pos + 256]
        y = y - y.mean(axis=1, keepdims=True)
        ac = np.fft.irfft(abs(np.fft.rfft(y, 1280)) ** 2)[:, 46:230]
        e = np.cumsum(y**2, axis=1)
        norm = np.sqrt((e[:, -47:-231:-1] + 1e-12) * (e[:, [-1]] - e[:, 45:229] + 1e-12))
        result.append((ac / norm).max(axis=1))
    return np.concatenate(result)


def _features(x):
    level = _energy(x)
    high = signal.sosfilt(signal.butter(4, 3000, fs=RATE, btype="highpass", output="sos"), x)
    return np.stack(
        [level - np.percentile(level, 90), _energy(high) - level, _periodicity(x)], axis=1
    )


def _runs(mask, minimum):
    edges = np.flatnonzero(np.diff(np.r_[False, mask, False].astype(int)))
    for i, j in edges.reshape(-1, 2):
        if j - i >= minimum:
            yield int(i), int(j)


def _attacks(level, share):
    """High-band envelope rise from a trailing 40 ms valley, on a 10 ms grid."""
    high = convolve1d(level + share, [0.25, 0.5, 0.25], mode="nearest")
    return high - minimum_filter1d(high, 5, origin=2, mode="nearest")


def _screen_attack(src, out, i, j):
    # The level mask can start slightly after the transient. Compare only
    # nearby rises in the dry track, allowing for residual alignment error.
    begin = max(0, i - 3)
    candidates = out[begin:j]
    # A common attack may be stronger than a later output-only attack.
    # Consider independent local peaks, not the shoulders of the same rise.
    peaks = signal.find_peaks(np.r_[-np.inf, candidates, -np.inf], distance=4)[0] - 1 + begin
    strongest = None
    for peak in sorted(peaks, key=out.__getitem__, reverse=True):
        rise = float(out[peak])
        shared = float(np.max(src[max(0, peak - 3) : peak + 4]))
        if rise < 4:
            screen = "no_attack"
        elif shared >= 9 or rise - shared < 3:
            screen = "shared_attack"
        else:
            screen = "added_attack"
        evidence = dict(
            screen=screen, hf_rise_db=round(rise, 1), source_hf_rise_db=round(shared, 1)
        )
        if screen == "added_attack":
            return evidence
        if strongest is None:
            strongest = evidence
    return strongest


def _events(source, output, lag):
    a, b = _overlap(_features(source), _features(output), lag)
    s, sh, sp = a.T
    y, yh, yp = b.T
    # Tail context is a strong vowel in the preceding 160 ms.
    voiced = (y > -12) & (yp > 0.65) & (yh < -3)
    recent = maximum_filter1d(voiced, 16, origin=7, mode="constant")
    # A disproportionate noise band is different from a genuine, shared breath.
    excess = yh - sh
    gain = (y + yh) - (s + sh)
    burst = (
        (yh > -8)
        & ((excess > 7) | (gain > 15))
        & (y + yh > -29)
        & ((yp < 0.60) | (yh > -1))
        & (s < -5)
    )
    # Require a valley before a new periodic component so ordinary sustained
    # vowel decay or a weak source vowel cannot alone generate an event.
    valley = minimum_filter1d(y, 12, origin=5, mode="nearest")
    rise = y - valley
    periodic = (yp > 0.77) & (sp < 0.53) & (s < -13) & (y > -32) & (yh < -10)
    # The earlier voiced peak must precede the valley, which must itself
    # precede this frame. Do not count the leading edge as its own decay.
    prior = maximum_filter1d(
        np.where(voiced, y, -np.inf), 18, origin=8, mode="constant", cval=-np.inf
    )
    dip = np.where(prior - y > 9, y, np.inf)
    falling = minimum_filter1d(dip, 12, origin=5, mode="constant", cval=np.inf) < y - 9
    masks = [
        ("breath", burst & ~recent & (s < -10) & (gain > 2), 4),
        ("tail_burst", burst & recent, 3),
        ("extra_voicing", periodic & (rise > 6), 3),
        (
            "rebound",
            falling & (rise > 9) & (s < -14) & (y > -29) & (sp < 0.5) & ((yp > 0.72) | burst),
            3,
        ),
    ]
    src_attack = _attacks(s, sh)
    out_attack = _attacks(y, yh)
    events, deferred = [], []
    for kind, mask, width in masks:
        for i, j in _runs(mask, width):
            src, dst = i + max(-lag, 0), i + max(lag, 0)
            # Only high-band triggers are gated. A simultaneous periodic
            # rebound remains actionable even if the high onset was shared.
            hf_only = kind in ("tail_burst", "breath") or (
                kind == "rebound" and np.count_nonzero(yp[i:j] > 0.72) < 3
            )
            evidence = _screen_attack(src_attack, out_attack, i, j) if hf_only else {}
            selected = (
                deferred if evidence.get("screen") in ("no_attack", "shared_attack") else events
            )
            selected.append(
                dict(
                    **evidence,
                    kind=kind,
                    start=dst / 100,
                    end=(dst + j - i) / 100,
                    source_start=src / 100,
                    source_end=(src + j - i) / 100,
                    hf_gain_db=round(float(np.median(gain[i:j])), 1),
                    hf_share_delta_db=round(float(np.median(excess[i:j])), 1),
                    rise_db=round(float(max(rise[i:j])), 1),
                    periodicity=round(float(np.median(yp[i:j])), 2),
                    source_periodicity=round(float(np.median(sp[i:j])), 2),
                )
            )
    for section in (events, deferred):
        section.sort(key=lambda ev: ev["start"])
    return events, deferred


def _local_evidence(x, y, coverage, blocked=False):
    lag = coverage["lag"]

    def intervals(runs):
        return [
            dict(
                start=(i + max(lag, 0)) / 100,
                end=(j + max(lag, 0)) / 100,
                source_start=(i + max(-lag, 0)) / 100,
                source_end=(j + max(-lag, 0)) / 100,
            )
            for i, j in runs
        ]

    partial = dict(gaps=intervals(coverage["gaps"]), valid=[], events=[], deferred=[])
    if blocked:
        partial["blocked"] = "drift"
        return partial

    # 32 hops guard the longest event dependency (prior voice, dip, periodicity
    # and attack context). Never cut a crossing event into a shorter new event.
    valid = np.ones(coverage["length"], dtype=bool)
    for i, j in coverage["excluded"]:
        valid[max(i - 32, 0) : j + 32] = False
    partial["valid"] = intervals(_runs(valid, 1))
    if partial["valid"]:
        for key, items in zip(("events", "deferred"), _events(x, y, lag)):
            partial[key] = [
                e
                for e in items
                if any(s["start"] <= e["start"] and e["end"] <= s["end"] for s in partial["valid"])
            ]
    return partial


def assess(source, output, *, local_evidence=False):
    """Accept prepared mono WAV bytes. Never turn missing evidence into a pass."""
    row = dict(
        version=VERSION,
        sha256=hashlib.sha256(output).hexdigest() if output else None,
        source_sha256=hashlib.sha256(source).hexdigest() if source else None,
    )
    if not output:
        return dict(row, status="unknown", events=None, reason="invalid_candidate")
    if not source:
        return dict(
            row,
            status="unknown",
            events=None,
            reason="invalid_source" if source is not None else "no_source",
        )
    coverage = {} if local_evidence else None
    try:
        x, y = decode(source), decode(output)
        lag, corr = _align(_energy(x), _energy(y), coverage)
    except ValueError as exc:
        if not coverage or str(exc) != "drift":
            return dict(row, status="unknown", events=None, reason=str(exc))
        coverage["blocked"] = True
    if coverage:
        return dict(
            row,
            status="unknown",
            events=None,
            reason="coverage",
            offset_sec=coverage["lag"] / 100,
            correlation=coverage["corr"],
            partial=_local_evidence(x, y, coverage, coverage.get("blocked", False)),
        )
    events, deferred = _events(x, y, lag)
    return dict(
        row,
        status="review" if events else ("deferred" if deferred else "clear"),
        deferred=deferred,
        events=events,
        offset_sec=lag / 100,
        correlation=corr,
    )
