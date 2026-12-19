"""A2 native track measurements. No alignment, playback gain or score interpolation."""
from math import gcd

import numpy as np
from scipy.signal import resample_poly

from .analysis import decode

STEP_MS = 20


def measure(data, track):
    from vc_eval.metrics_sing_pitch import extract_singing_frames, review_rms_cut

    x, rate = decode(data, track == "output")
    duration = round(1000 * len(x) / rate)
    hop = rate * STEP_MS // 1000
    # Channel power avoids cancellation for opposite-polarity stereo.
    start = np.arange(0, len(x), hop)
    power = np.add.reduceat(np.mean(x**2, axis=1, dtype=np.float64), start)
    power /= np.diff(np.append(start, len(x)))
    level = [round(10 * np.log10(v), 2) if v > 0 else None for v in power]
    divisor = gcd(rate, 16000)
    mono = resample_poly(x.mean(axis=1), 16000 // divisor, rate // divisor)
    del x
    pitch = [None] * len(level)
    track_cut = review_rms_cut(mono)
    # Limit intermediate YIN matrices. Include neighbouring frames at chunk edges.
    for first in range(0, len(level), 500):
        begin = max(0, first - 10)
        frames = extract_singing_frames(
            mono[begin*320:(first+510)*320], review=True, track_rms_cut=track_cut,
        )
        for idx in np.flatnonzero(frames["voiced"]):
            pos = begin + int(idx)
            if first <= pos < min(first + 500, len(pitch)) and level[pos] is not None:
                hz = 440 * 2 ** ((frames["midi"][idx] - 69) / 12)
                pitch[pos] = round(float(hz), 2)
    return dict(track=track, duration=duration, step=STEP_MS, pitch=pitch, level=level)


def texture(signal, pitch):
    """Local 16 kHz texture on the native 20 ms grid. No playback gain or alignment."""
    from scipy.ndimage import uniform_filter1d

    names = ("period", "rough", "hiss", "buzz", "frequency", "modulation", "tonal", "rms", "rough_concentration")
    n = min(len(pitch), (len(signal)+319)//320)
    out = {k: np.zeros(n) for k in names}
    out["lines"] = np.zeros((n,4))
    out["line_power"] = np.zeros((n,4))
    out["off_harmonic"] = np.zeros((n,4),dtype=bool)
    out["octave_masked"] = np.zeros(n, dtype=bool)
    alternate = np.zeros(n)
    lower_supported = np.zeros(n, dtype=bool)
    out["valid"] = np.isfinite(np.asarray(pitch[:n],dtype=float))
    out["pulses"] = np.array([], dtype=int)
    out["strength"] = np.zeros(0)
    if not n:
        return out
    x = np.pad(signal, (512, 512))
    frames = np.lib.stride_tricks.sliding_window_view(x, 1024)[::320][:n]
    win = np.hanning(1024)
    freq = np.fft.rfftfreq(1024, 1/16000)
    low, middle, high = (freq >= 65) & (freq < 1300), (freq >= 420) & (freq < 3000), (freq >= 3000) & (freq < 7400)
    # Keep FFT working memory independent of the recording length.
    for i in range(0,n,128):
        sl = slice(i,i+128)
        frame = frames[sl].astype(float)
        rms = np.sqrt(np.mean(frame**2, axis=1))
        power = abs(np.fft.rfft(frame*win))**2
        total = power.sum(axis=1) + 1e-14
        low_peak = power[:,low].argmax(axis=1)
        tonal = power[:,low].max(axis=1)/total
        hz = np.asarray(pitch[sl], dtype=float)
        # A dominant low peak may support texture screening during an F0
        # dropout. Never write it back into the high-note or pitch evidence.
        hz = np.where(np.isfinite(hz) & (hz >= 65), hz, freq[low][low_peak])
        # A loud extra line can pull YIN toward a submultiple of that
        # very line. Refine only a nearby dominant fundamental for masking.
        idx = low_peak + np.flatnonzero(low)[0]
        l,m,r = np.log(power[np.arange(len(frame))[:,None],idx[:,None]+[-1,0,1]]+1e-15).T
        # At the edge of the search band the adjacent out-of-band
        # bin may be larger. Never extrapolate a non-local maximum.
        delta = .5*(l-r)/np.minimum(l-2*m+r,-1e-8)
        delta = np.where((m >= l) & (m >= r), np.clip(delta,-.5,.5),0.)
        peak_hz = (idx + delta) * 16000/1024
        hz = np.where((abs(peak_hz-hz) < .06*hz) & (tonal > .18), peak_hz, hz)
        distance = abs(freq - np.rint(freq/hz[:,None])*hz[:,None])
        # At low F0 the harmonic masks would otherwise cover the full
        # high band. Leave at least 40% of each harmonic interval measurable.
        radius = np.minimum(np.maximum(34, freq*.012), hz[:,None]*.30)
        residual = distance > radius
        ac = np.fft.irfft(abs(np.fft.rfft(frame, n=2048))**2, n=2048)
        lag = np.rint(16000/hz).astype(int)
        period = ac[np.arange(len(frame)),lag]/(ac[:,0]+1e-14) * 1024/(1024-lag)
        # Keep unmasked narrow peaks for cross-track checks. A harmonic
        # on one track can be between harmonics on a transposed track.
        from scipy.ndimage import maximum_filter1d
        maxima = (power == maximum_filter1d(power,7,axis=1)) & high
        raw = np.where(maxima,power,0)
        bins = np.argpartition(raw,-4,axis=1)[:,-4:]
        out["lines"][sl] = freq[bins]
        out["off_harmonic"][sl] = np.take_along_axis(residual,bins,axis=1)
        out["line_power"][sl] = np.take_along_axis(raw,bins,axis=1)/total[:,None]
        band = np.where(residual & high, power, 0)
        peak = np.argmax(band,axis=1)
        narrow = band.max(axis=1)
        # Concentrated off-harmonic lines and broadband hiss are independent.
        out["frequency"][sl] = freq[peak]
        out["buzz"][sl] = np.where(narrow > .10*band.sum(axis=1), narrow/total, 0)
        # A suboctave F0 can mask the same narrow peak intermittently.
        # Keep its measured power only if the dominant low peak supports
        # the octave and the line is off that alternative harmonic grid.
        strongest = raw.argmax(axis=1)
        f = freq[strongest]
        strength = raw.max(axis=1)
        # A distinct low peak supports a genuine lower note even during a
        # brief change. Use the same tonal power floor as voice screening.
        lower_bin = np.rint(peak_hz/2 / (16000/1024)).astype(int)
        lower_supported[sl] = power[np.arange(len(frame)), lower_bin] > .065*total
        octave = (tonal > .18) & (abs(peak_hz-2*hz) < .06*peak_hz)
        off = abs(f - np.rint(f/peak_hz)*peak_hz) > np.minimum(.012*f, .30*peak_hz)
        masked = ~residual[np.arange(len(frame)), strongest]
        alternate[sl] = np.where(octave & off & masked & (strength > .10*power[:,high].sum(axis=1)),
                                 f, 0)
        # Subtract all strong lines, including simultaneous tones. Estimate
        # the noise floor from the median so a second line cannot hide.
        floor = np.median(power[:,high],axis=1)
        strong = maxima & (power > np.maximum(24*floor,.002*total)[:,None])
        line = maximum_filter1d(strong,7,axis=1)
        removed = (power*line).sum(axis=1)
        out["hiss"][sl] = (band*~line).sum(axis=1)/np.maximum(total-removed,1e-14)
        mid_residual = power * (residual & middle)
        mid_total = mid_residual.sum(axis=1)
        out["rough"][sl] = mid_total/total
        # A single narrow line can dominate the residual without
        # establishing broadband roughness. Keep it as competing evidence.
        out["rough_concentration"][sl] = mid_residual.max(axis=1)/(mid_total+1e-14)
        out["period"][sl] = np.clip(period,0,1)
        out["tonal"][sl] = tonal
        out["rms"][sl] = rms
        envelope = np.sqrt(np.mean(frame.reshape(-1,16,64)**2,axis=2))
        out["modulation"][sl] = envelope.std(axis=1)/(rms+1e-10)
    # Require unmasked observations on both sides. A persistent harmonic
    # alone cannot start a candidate, and no missing power is interpolated.
    edges = np.flatnonzero(np.diff(np.r_[False, alternate > 0, False]))
    for a, b in edges.reshape(-1, 2):
        # Only bridge brief octave flips (<120 ms, the balanced duration).
        # A sustained lower F0 may be a real note with its own harmonics.
        if (b-a)*STEP_MS >= 120 or lower_supported[a:b].any():
            continue
        if not a or b == n or min(out["buzz"][a-1], out["buzz"][b]) <= 0:
            continue
        if np.ptp(np.r_[out["frequency"][a-1], alternate[a:b], out["frequency"][b]]) >= 48:
            continue
        out["frequency"][a:b] = alternate[a:b]
        out["buzz"][a:b] = out["line_power"][a:b].max(axis=1)
        out["octave_masked"][a:b] = True
    # Detect each physical edge once on the native sample grid. Adjacent
    # positive/negative edges of one impulse must not count as two clicks.
    from scipy.signal import find_peaks
    delta = np.abs(np.diff(np.asarray(signal,dtype=float)))
    if len(delta):
        baseline = np.sqrt(np.maximum(uniform_filter1d(delta**2,320),0))
        ratio = delta/(baseline+1e-7)
        peaks = find_peaks(ratio, height=6, distance=80)[0]
        keep = peaks < n*320
        out["pulses"] = peaks[keep]
        out["strength"] = ratio[peaks[keep]]
    out["modulation"] = uniform_filter1d(out["modulation"],3,mode="nearest")
    return out
