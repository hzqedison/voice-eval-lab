"""Projection coordinates are always (output_ms, dry_ms), never warped audio."""
import time

import numpy as np
from scipy.ndimage import maximum_filter1d, uniform_filter1d

from vc_eval.ai_judge.risk import _correlations, _energy, _overlap


def _coarse(a, b, dynamic):
    if min(len(a), len(b)) < 120:
        raise ValueError("片段太短")
    if min(a.std(), b.std()) < 3:
        raise ValueError("缺少可辨认的响度变化")
    scores = sorted(_correlations(a, b, 450), reverse=True)
    if not scores or scores[0][0] < (.43 if dynamic else .55):
        raise ValueError("找不到可靠的共同内容")
    score, lag = scores[0]
    if any(abs(k - lag) > 6 and r > score - .05 for r, k in scores):
        raise ValueError("重复片段，偏移存在歧义")
    return lag, round(score, 3)


def _gaps(a, b):
    # Mask sustained missing or inserted sound, allowing for changed noise floor.
    def missing(u, v):
        loud = u > np.percentile(u, 90) - 10
        quiet = maximum_filter1d(v, 7) < np.percentile(v, 90) - 24
        return maximum_filter1d(uniform_filter1d((loud & quiet).astype(float), 12) > .55, 24)
    return missing(a, b) | missing(b, a)


def _local_support(left, right, u, v):
    """Validate proposed anchors against unwarped local content.

    DTW can manufacture a good fit on unrelated fluctuating envelopes. Compare
    600 ms windows at the proposed lag, allowing only 10 ms quantization error.
    Use 2-frame blocks to avoid judging sub-frame differences in energy.
    """
    n = len(left)
    size = 60
    offsets = np.arange(size)
    # Use the same relative window on both sides, including near file edges.
    before = np.minimum(30, np.minimum(u, v))
    before = np.maximum(before, size - n + np.maximum(u, v))
    ok = before <= np.minimum(u, v)
    def normalized(x, centers):
        idx = centers[:, None] - before[:, None] + offsets
        windows = x[np.clip(idx, 0, n-1)].reshape(len(u), -1, 2).mean(axis=2)
        windows -= windows.mean(axis=1, keepdims=True)
        return windows / np.maximum(np.linalg.norm(windows, axis=1, keepdims=True), 1e-9)
    b = normalized(right, u)
    score = np.maximum.reduce([(normalized(left, v+d) * b).sum(axis=1) for d in (-1, 0, 1)])
    # Require sustained agreement in the neighborhood. Individual windows
    # overlap heavily: one coincidental match can otherwise survive 100+ ms.
    step = int(u[1] - u[0]) if len(u) > 1 else 1
    supported = ok & (score >= .50)
    return supported & (uniform_filter1d(supported.astype(float), max(3, 32 // step)) >= .75)


def _segments(points, valid, minimum):
    edges = np.flatnonzero(np.diff(np.r_[False, valid, False].astype(int)))
    return [points[i:j].tolist() for i, j in edges.reshape(-1, 2) if j - i >= minimum]


def mapping(dry, output, dynamic=False):
    try:
        a, b = (_energy(np.asarray(x, dtype=np.float64)) for x in (dry, output))
        lag, score = _coarse(a, b, dynamic)
        left, right = _overlap(a, b, lag)
        if dynamic:
            segments = _dynamic(dry, output, lag, left, right)
        else:
            axis = np.arange(len(left))
            invalid = _gaps(left, right) | ~_local_support(left, right, axis, axis)
            for start in range(0, len(left) - 79, 40):
                u, v = left[start:start+80], right[start:start+80]
                if min(u.std(), v.std()) < 4:
                    continue
                scores = dict((k, r) for r, k in _correlations(u, v, 16, minimum=60))
                best = max(scores, key=scores.get, default=0)
                if abs(best) > 3 and scores.get(best, 0) > max(.6, scores.get(0, 0) + .18):
                    invalid[start:start+80] = True
            axis = np.arange(len(left) + 1) * 10
            points = np.column_stack([axis + max(0, lag)*10, axis + max(0, -lag)*10])
            runs = _segments(points, np.r_[~invalid, not invalid[-1]], 32)
            segments = [[s[0], s[-1]] for s in runs]
        if not segments:
            raise ValueError("没有可映射的可靠区间")
        return dict(segments=segments, offset=-lag*10, confidence=score)
    except ValueError as error:
        return dict(segments=[], reason=str(error))


def _features(x, begin, n):
    frames = x[begin * 160:begin * 160 + n * 320].reshape(n, 320)
    energy = 10 * np.log10((frames**2).mean(axis=1) + 1e-10)
    spectrum = np.abs(np.fft.rfft(frames * np.hanning(320), axis=1))[:, :160]
    bands = np.log1p(spectrum.reshape(n, 8, 20).sum(axis=2))
    flux = np.diff(bands, axis=0, prepend=bands[:1])
    return np.column_stack([(energy - np.median(energy)) / max(energy.std(), 5),
                            .15 * flux / np.maximum(flux.std(axis=0), .5)])


def _dynamic(dry, output, lag, left, right):
    # Banded DTW on 20 ms frames. Two cost rows, 61 back pointers per frame.
    n, width = len(left) // 2, 30
    a = _features(dry, max(0, -lag), n)
    b = _features(output, max(0, lag), n)
    size = 2 * width + 1
    back = np.empty((n, size), dtype=np.int8)
    prev = np.full(size + 2, np.inf)
    prev[width + 1] = 0
    deadline = time.monotonic() + 8
    for i in range(n):
        if i % 64 == 0 and time.monotonic() > deadline:
            raise ValueError("动态对齐超时")
        row = np.full_like(prev, np.inf)
        lo, hi = max(i-width, 0), min(i+width+1, n)
        dist = np.linalg.norm(a[lo:hi] - b[i], axis=1)
        for k, cost in enumerate(dist, lo-i+width+1):
            options = (prev[k], prev[k+1] + .22, row[k-1] + .22)
            best = min(options)
            back[i, k-1] = options.index(best)
            row[k] = cost + best
        prev = row
    i = j = n - 1
    anchors = []
    while i >= 0 and j >= 0:
        direction = back[i, j-i+width]
        if direction == 0:
            anchors.append((i, j))
        i -= int(direction != 2)
        j -= int(direction != 1)
    indices = np.array(anchors[::-1])
    u, v = indices.T
    valid = np.abs(b[u, 0] - a[v, 0]) < 1.5
    valid = uniform_filter1d(valid.astype(float), 7) > .65
    # Do not bridge sustained horizontal/vertical runs or unsupported silence.
    gaps = np.diff(indices, axis=0).max(axis=1) > 4
    valid[1:] &= ~gaps
    valid[:-1] &= ~gaps
    valid &= _local_support(left, right, 2*u, 2*v)
    valid &= ~_gaps(left, right)[2*u]
    valid &= (maximum_filter1d(left, 41)[2*v] > np.percentile(left, 90)-30)
    valid &= (maximum_filter1d(right, 41)[2*u] > np.percentile(right, 90)-30)
    points = indices * 20 + [max(0, lag)*10, max(0, -lag)*10]
    return _segments(points, valid, 12)
