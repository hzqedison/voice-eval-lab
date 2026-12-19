"""Local, time-addressable listening evidence. All event coordinates are output ms."""
import io
import math

import numpy as np
import soundfile as sf

from .acoustic_params import DEFAULT
from .alignment import mapping
from .analysis import decode

BASIC = {"clicks": "click", "metallic": "metallic", "pitch_glitches": "pitch"}
PRIORITY = {"click": 0, "clip": 0, "extra_voicing": 0, "metallic": 2, "pitch": 2,
            "intonation": 2, "backing": 2}


def event(kind, start, end, source, *, evidence=None, coverage="complete", confidence=None):
    level = PRIORITY.get(kind, 1)
    # Strength of the observed cue, independent of playback policy.
    reason = {
        "clip": "连续近满幅采样，不能单凭峰值认定削波",
        "click": "局部瞬态峰", "pitch": "短时音高跳变", "metallic": "窄带能量线索",
        "level": "稳定邻域电平阶跃", "intonation": "移调后局部偏差，仅作参考",
        "backing": "局部背景干扰线索", "crackle": "密集脉冲簇",
        "rough": "中频非谐波能量及周期性变化", "hiss": "高频宽带残差",
        "buzz": "持续窄带残差", "extra_voicing": "双轨周期性对照",
    }.get(kind, "双轨局部包络对照")
    return dict(id=f"{kind}-{start}-{end}", kind=kind, start=start, end=end, track="output",
                dry=None, source=source, evidence=evidence or {}, coverage=coverage,
                level=level, confidence_reason=reason,
                confidence=confidence or ("低" if kind in ("backing", "intonation") or coverage != "complete" else "中"))


def project(alignment, start, end):
    """Only use the validated, constant-offset A1 segments, never player estimates."""
    for left, right in alignment["segments"]:
        if left[0] <= start < right[0] and (end is None or start < end <= right[0]):
            return [start + alignment["offset"], None if end is None else end + alignment["offset"]]
    return None


def basic(parts, duration, source):
    rows = []
    for name, kind in BASIC.items():
        part = parts.get(name, {})
        for item in part.get("events", []):
            a = round(item["start"] * 1000)
            b = min(duration, round(item["end"] * 1000))
            if 0 <= a < b:
                values = {k: v for k, v in item.items() if k not in ("start", "end")}
                rows.append(event(kind, a, b, source, coverage=part["coverage"], evidence=values))
    return rows


def baseline(output, saved, *, only_clicks=False, click_ratio=9.5, singing=False):
    from vc_eval import voice_diagnostics as vd
    from ..analysis import timeline_snapshot
    from ..dry import timeline_summary
    from types import SimpleNamespace

    metrics = saved.get("metrics", {})
    parts = timeline_summary(metrics, len(output)/16000)
    snapshot = metrics.get("acoustic")
    current = isinstance(snapshot, dict) and snapshot.get("schema") == 1
    source = saved.get("versions", {}).get("dsp", saved.get("analysis")) or "历史报告"
    rows, coverage = [], {}
    for name, fn in zip(BASIC, (vd.compute_streaming_glitch_profile,
                                vd.compute_metallic_vocoder_profile, vd.compute_pitch_and_formant_profile)):
        if (name == "clicks") != only_clicks:
            continue
        if singing and name == "pitch_glitches":
            continue
        part = parts[name]
        origin = source
        if (not current or part.get("preview") or (only_clicks and click_ratio != DEFAULT["click"])
                or part["coverage"] not in ("complete", "unavailable")):
            stats, items = fn(output, click_ratio=click_ratio) if only_clicks else fn(output)
            result = SimpleNamespace(timelines={name: items}, dsp=stats)
            part = timeline_snapshot(result, len(output))["parts"][name]
            origin = "本机补算"
        rows.extend(basic({name: part}, round(len(output) / 16), origin))
        coverage[name] = part["coverage"]
    return rows, coverage


def clips(samples, rate):
    """Decoder full-scale runs are candidates only, especially for MP3."""
    from vc_eval.ai_judge.risk import _runs

    hits = []
    for channel in samples.T:
        for a, b in _runs(np.abs(channel) >= .999, 4):
            hits.append((a, b))
    merged = []
    for a, b in sorted(hits):
        if merged and a - merged[-1][1] <= rate * .03:
            merged[-1][1] = max(b, merged[-1][1])
        else:
            merged.append([a, b])
    return [event("clip", int(1000*a/rate), math.ceil(1000*b/rate), "解码原始采样",
                  evidence={"threshold": .999}) for a, b in merged]


def jumps(level):
    # Require stable, audible neighbours. Reject silence, isolated peaks and ramps.
    x = np.asarray(level, dtype=float)
    if len(x) < 8:
        return []
    windows = np.lib.stride_tricks.sliding_window_view(x, 8)
    left, right = windows[:, :4], windows[:, 4:]
    delta = np.median(right, axis=1) - np.median(left, axis=1)
    mask = ((windows.min(axis=1) > -55) & (np.ptp(left, axis=1) < 6)
            & (np.ptp(right, axis=1) < 6) & (np.abs(delta) >= 12))
    return [event("level", (int(i)+4)*20, None, "短时电平",
                  evidence={"change_db": round(float(delta[i]), 1)}) for i in np.flatnonzero(mask)]


def overlap_window(windows, a, b, key):
    """Original report windows give context only. Never project them onto dry audio."""
    if not isinstance(windows, list):
        return None
    choices = [w for w in windows if isinstance(w, dict) and
               all(type(w.get(k)) in (int, float) and math.isfinite(w[k]) for k in ("start", "end", key)) and
               w["start"]*1000 < b and w["end"]*1000 > a]
    return min(choices, key=lambda w:abs((w["start"]+w["end"])*1000-a-b), default=None)


def intonation(dry, output, aligned, saved=None, interference=()):
    from vc_eval.ai_judge.risk import _runs
    from vc_eval.metrics_sing_pitch import singing_shift

    shifts = np.full(len(output), np.nan)
    for i, hz in enumerate(output):
        t = i * 20
        pos = project(aligned, t, t+20)
        if not hz or not pos:
            continue
        j = pos[0] // 20
        # Both 1024-sample YIN windows must fit, including dry-frame rounding.
        if 0 <= j < len(dry) and dry[j] and project(aligned, t - pos[0] % 20 - 32, t+32):
            shifts[i] = 12 * math.log2(hz / dry[j])
    # A pitch estimate uses a centered 64 ms analysis window. Keep the
    # surrounding frames out of the baseline even at a segment boundary.
    clean = np.isfinite(shifts)
    for r in interference:
        clean[max(0, (r["start"]-32)//20+1):(r["end"]+32+19)//20] = False
    valid = shifts[clean]
    stats = dict(shift=None, valid_ms=int(np.isfinite(shifts).sum())*20,
                 fit_ms=len(valid)*20, stable=False)
    if len(valid) < 25:
        return [], dict(stats, reason="insufficient_clean_pitch")
    # Pitch intervals in semitones are invariant to the MIDI origin.
    shift, _ = singing_shift(valid, np.zeros_like(valid), "auto")
    stable = len(valid) >= 100 and np.mean(abs(valid-shift) < 2) >= .6
    # A long competing unshifted section can be an octave tracker error,
    # even when neither channel meets the background detector threshold.
    near_octave = abs(abs(shifts-shift)-12) < 1
    octave_conflict = abs(shift) >= 11 and (
        np.mean(abs(abs(valid-shift)-12) < 1) >= .2
        or any(_runs(clean & near_octave, 12)))
    stable = stable and not octave_conflict
    timeline = (saved or {}).get("metrics", {}).get("sing_timeline", {})
    windows = timeline.get("windows", []) if isinstance(timeline, dict) and timeline.get("schema") == 1 else []
    rows = []
    eligible = clean & stable

    def emit(i, j, priority):
        a, b = i*20, j*20
        if not project(aligned, a, b):
            return
        diff = round(float(np.median(shifts[i:j])) - shift, 2)
        evidence = dict(shift=shift, deviation=diff, valid_ms=b-a, fit_ms=stats["fit_ms"],
                        clean_ms=int(clean[i:j].sum())*20, stable=bool(stable))
        window = overlap_window(windows, a, b, "rmse_st")
        if window:
            evidence.update(rmse_st=window["rmse_st"], window=[window["start"], window["end"]])
        row = event("intonation", a, b, "双轨可信有声帧", evidence=evidence)
        if priority:
            row.update(level=0, confidence="中", confidence_reason="基准稳定，干净有声帧持续偏移")
        rows.append(row)

    for sign in (1, -1):
        delta = (shifts-shift)*sign
        for i, j in _runs(delta >= 2, 8):
            cursor = i
            for left, right in _runs((delta[i:j] >= 6) & eligible[i:j], 12):
                if i+left-cursor >= 8:
                    emit(cursor, i+left, False)
                emit(i+left, i+right, True)
                cursor = i+right
            if j-cursor >= 8:
                emit(cursor, j, False)
    return rows, dict(stats, shift=shift, stable=bool(stable),
                      reason="octave_conflict" if octave_conflict else None if stable else "unstable_clean_pitch")


def backing(y):
    from vc_eval.metrics_sing_pitch import detect_singing_accompaniment_or_reverb

    rows = []
    for a in range(0, len(y), 32000):
        start = min(a, max(0, len(y)-16000))
        part = y[start:a+32000]
        stats = detect_singing_accompaniment_or_reverb(part, explain=True)
        if stats["singing_bgm_suspected"] or stats["singing_heavy_reverb"]:
            rows.append(event("backing", start//16, (start+len(part)+15)//16, "成品局部窗口",
                              evidence=dict(bass_pct=stats["sing_subbass_pct"], reverb=stats["singing_heavy_reverb"],
                                            nonperiodic_ratio=stats.get("sing_bgm_unvoiced_ratio"),
                                            pause_db=stats.get("sing_pause_contrast_db"), branch=stats.get("branch"))))
    return rows


def dual(x, y, aligned, *, comparable=None, coverage=None):
    from vc_eval.ai_judge import risk

    def mono(signal):
        f = io.BytesIO()
        sf.write(f, signal, 16000, format="WAV", subtype="FLOAT")
        return f.getvalue()

    def voicing_ambiguity(source, output, evidence):
        # Compare the same spectral line regardless of phase. Use only the
        # validated event span, excluding the Hann main lobe from both floors.
        n = len(output)
        if n < 480 or len(source) != n:
            return "双轨同频对照时长不足"
        hz = np.fft.rfftfreq(n, 1/16000)
        band = (hz >= 65) & (hz <= 1100)
        power = np.abs(np.fft.rfft(np.stack((source, output))*np.hanning(n)))**2
        peak = np.argmax(np.where(band, power[1], -1))
        background = band & (np.abs(np.arange(len(hz))-peak) > 2)
        floor = np.median(power[:, background], axis=1)
        # Relative to each track's local noise floor, not absolute dBFS.
        source_db, output_db = 10*np.log10((power[:, peak]+1e-20)/(floor+1e-20))
        evidence.update(line_hz=round(float(hz[peak]), 1),
                        source_line_db=round(float(source_db), 1),
                        output_line_db=round(float(output_db), 1))
        in_power = float(power[0,band].sum())
        out_power = float(power[1,band].sum())
        evidence["band_change_db"] = round(10*math.log10((out_power+1e-20)/(in_power+1e-20)),1)
        if in_power >= out_power:
            return "干声同频带能量未低于成品，无法排除去噪显声"
        if output_db < 10:
            return "成品周期峰与噪底区分不足"
        if source_db >= 9:
            return "干声已有同频峰，可能是原有分量增强"
        if evidence["hf_gain_db"] <= -10:
            return "高频背景明显减弱，干声同频分量可能被掩蔽"
        return None

    if coverage is None:
        coverage = {}
    before = {"breath": 180, "tail_burst": 180, "extra_voicing": 140, "rebound": 320}
    coverage.update(dual_ms=0, dual_ranges=[], dual_deferred=0, deferred_ranges=[], dual_reason="",
                    mapped_ranges=[[a[0], b[0]] for a,b in aligned["segments"]],
                    dual_support={k: [] for k in before}, dual_rejected=[])
    if comparable is None:
        comparable = dict(segments=[])
    if not aligned["segments"]:
        coverage["dual_reason"] = "no_mapping"
        return [], "unavailable"
    result = risk.assess(mono(x), mono(y), local_evidence=True)
    if "offset_sec" not in result:
        coverage["dual_reason"] = result.get("reason", "missing_offset")
        return [], "unavailable"
    if round(result["offset_sec"] * 1000) != -aligned["offset"]:
        coverage["dual_reason"] = "offset_conflict"
        return [], "conflict"
    area = result.get("partial", result)
    if area.get("blocked") or area.get("events") is None:
        coverage["dual_reason"] = area.get("blocked") or result.get("reason", "no_evidence")
        return [], "unavailable"
    # Share the intersection, never the union, of the two validators.
    comparable["offset"] = aligned["offset"]
    for left_edge, right_edge in aligned["segments"]:
        if "partial" not in result:
            comparable["segments"].append([left_edge, right_edge])
            continue
        for region in area["valid"]:
            a = max(left_edge[0], round(region["start"]*1000))
            b = min(right_edge[0], round(region["end"]*1000))
            if a < b:
                comparable["segments"].append([[a,a+aligned["offset"]],[b,b+aligned["offset"]]])
    ranges = [[a[0], b[0]] for a, b in comparable["segments"]]
    coverage.update(dual_ms=sum(b-a for a, b in ranges), dual_ranges=ranges)
    if not any(b-a >= 30 for a, b in ranges):
        coverage["dual_reason"] = "insufficient_support" if ranges else "no_intersection"
        return [], "unavailable"
    # risk._events uses 10 ms steps. The longest dependency is the
    # 18-frame peak followed by a 12-frame dip plus the periodicity window.
    # High-band onset comparison can look ahead by another four frames.
    left = max(0, -aligned["offset"])
    right = min(len(y)//160*10, len(x)//160*10 - aligned["offset"])
    partial = "partial" in result or project(aligned, left, right) is None
    rows = []
    # Only A1 needs a context margin. The risk intervals already exclude 32 hops.
    for kind, lookback in before.items():
        minimum = 40 if kind == "breath" else 30
        for lo, hi in coverage["mapped_ranges"]:
            start = lo+lookback if lo > left else left
            end = hi-50 if hi < right else right
            for a,b in ranges:
                u,v = max(start,a), min(end,b)
                if v-u >= minimum:
                    coverage["dual_support"][kind].append([u,v])
    for item in area.get("deferred", []):
        start, end = (round(item[k]*1000) for k in ("start", "end"))
        if any(a <= start < end <= b for a,b in coverage["dual_support"][item["kind"]]):
            coverage["deferred_ranges"].append([item["kind"], start, end, item.get("screen")])
        else:
            coverage["dual_rejected"].append([item["kind"],start,end,"context"])
    coverage["dual_deferred"] = len(coverage["deferred_ranges"])
    for candidate in area["events"]:
        start, end = (round(candidate[k] * 1000) for k in ("start", "end"))
        if not any(a <= start < end <= b for a,b in coverage["dual_support"][candidate["kind"]]):
            coverage["dual_rejected"].append([candidate["kind"],start,end,"context"])
            continue
        # risk._local_evidence already guards its own gaps by 32 hops.
        # Only the independent A1 alignment needs a context check here.
        dry = project(aligned, start, end)
        if dry is None or dry != [round(candidate[k]*1000) for k in ("source_start", "source_end")]:
            coverage["dual_rejected"].append([candidate["kind"],start,end,"projection"])
            continue
        evidence = {k: candidate[k] for k in ("rise_db", "hf_gain_db", "periodicity", "source_periodicity")}
        row = event(candidate["kind"], start, end, risk.VERSION, evidence=evidence)
        row["dry"] = dry
        if candidate["kind"] == "extra_voicing":
            reason = voicing_ambiguity(x[dry[0]*16:dry[1]*16], y[start*16:end*16], evidence)
            if reason:
                evidence["reason"] = reason
                row.update(origin="unknown", level=2, confidence="低", origin_confidence="低",
                           confidence_reason="双轨周期性有差异，新增依据不足")
            else:
                row.update(origin="added", origin_confidence="中",
                           confidence_reason="成品周期峰明显，干声未见突出同频峰")
        rows.append(row)
    if partial or len(rows) < len(area["events"]):
        coverage["dual_reason"] = "coverage_gap"
        return rows, "partial"
    return rows, "deferred" if coverage["dual_deferred"] else "complete"


def direct(part, dependencies, compute):
    return compute()


def analyse(pair, tracks, saved, singing, params=DEFAULT, memo=direct):
    from scipy.signal import resample_poly
    from ..queue import plain

    phase_warning = []

    def read(i):
        samples, rate = decode(pair[i], i == 1)
        mono = samples.mean(axis=1)
        if samples.shape[1] > 1:
            cancelled = np.mean(mono**2) < .01 * np.mean(samples**2)
            # A common vocal can hide opposite-polarity clicks or tones.
            # Compare mid/side power by band in bounded batches of 20 ms.
            hop = rate // 50

            def spectrum(x):
                frames = np.pad(x, (0, -len(x) % hop)).reshape(-1, hop)
                return abs(np.fft.rfft(frames))**2 / hop**2

            for start in range(0, len(mono), 128*hop):
                if cancelled:
                    break
                mid = mono[start:start+128*hop]
                side = samples[start:start+len(mid), 0] - mid
                if not np.any(side):
                    continue
                # 50 Hz bins, split at 3 kHz through the 7.4 kHz texture limit.
                m, s = spectrum(mid), spectrum(side)
                for band in (slice(0, 60), slice(60, 149)):
                    loss = s[:,band].sum(axis=1)
                    if np.any((loss > .003**2 / 2) & (loss > 9*m[:,band].sum(axis=1))):
                        cancelled = True
                        break
            if cancelled:
                phase_warning.append(("dry", "output")[i])
        divisor = math.gcd(rate, 16000)
        return resample_poly(mono, 16000//divisor, rate//divisor), samples, rate

    x = read(0)[0]
    y, samples, rate = read(1)

    # Match the original report's pre/post resampling limiter for baseline detectors.
    # Keep native samples and the risk/texture branch independent of this limiter.
    from vc_eval.audio_io import resample_deterministic
    report_signal = resample_deterministic(np.clip(samples.mean(axis=1), -1, 1), rate, 16000)

    def foundation():
        aligned = mapping(x, y)
        rows, coverage = baseline(report_signal, saved, singing=singing)
        coverage["phase_warning"] = phase_warning
        rows.extend(clips(samples, rate))
        rows.extend(jumps(tracks["output"]["level"]))
        comparable = dict(segments=[])
        extra, coverage["dual"] = dual(x, y, aligned, comparable=comparable, coverage=coverage)
        if singing:
            interference = backing(y)
            rows.extend(interference)
            # Dry-side interference affects the baseline too. Project only the
            # overlapping reliable segments and keep the display on output time.
            interference = list(interference)
            coverage["dry_interference"] = []
            for source in backing(x):
                for left, right in comparable["segments"]:
                    a, b = max(left[1], source["start"]), min(right[1], source["end"])
                    if a < b:
                        span = dict(start=a-comparable["offset"], end=b-comparable["offset"])
                        interference.append(span)
                        coverage["dry_interference"].append(dict(span, dry=[a,b], **source["evidence"]))
            pitch, coverage["intonation"] = intonation(tracks["dry"]["pitch"], tracks["output"]["pitch"],
                                                      comparable, saved, interference)
            rows.extend(pitch)
        return plain([aligned, comparable, rows + extra, coverage])

    aligned, comparable, rows, coverage = memo("foundation", [], foundation)
    del samples
    clicks, status = memo("clicks", [params["click"]],
                          lambda: baseline(report_signal, saved, only_clicks=True, click_ratio=params["click"]))
    rows.extend(clicks)
    coverage.update(status)
    if "output" in coverage["phase_warning"]:
        for key in ("clicks", "pitch_glitches", "metallic"):
            if coverage.get(key) == "complete":
                coverage[key] = "partial"

    def compare():
        suppressed = []
        kept = textures(x, y, tracks["dry"]["pitch"], tracks["output"]["pitch"],
                        comparable, params, memo, suppressed=suppressed)
        return [kept, suppressed]

    kept, suppressed = memo("textures", {k:v for k,v in params.items() if k != "click"}, compare)
    rows.extend(kept)
    snapshot = saved.get("metrics", {}).get("acoustic")
    clarity = (snapshot.get("clarity") or {}) if isinstance(snapshot, dict) and snapshot.get("schema") == 1 else {}
    if not isinstance(clarity, dict):
        clarity = {}
    for row in rows:
        if row["kind"] != "rough":
            continue
        context = memo("clarity", [row["start"], row["end"], row["dry"]],
                       lambda: rough_context(x, y, tracks["output"], row))
        rank_rough(row, context)
        window = overlap_window(clarity.get("windows", []), row["start"], row["end"], "mid_hnr")
        if window:
            row["evidence"]["report_mid_hnr"] = window["mid_hnr"]
    duration = tracks["output"]["duration"]
    rows = [r for r in rows if 0 <= r["start"] < duration]
    for r in rows:
        if r["end"] is not None:
            r["end"] = min(r["end"], duration)
        if "origin" not in r:
            r["dry"] = project(aligned, r["start"], r["end"])
    coverage["mapped_ms"] = sum(end[0]-start[0] for start,end in aligned["segments"])
    return plain(dict(track="events", events=sorted(rows, key=lambda r: (r["start"], r["id"])),
                      coverage=coverage, suppressed=suppressed, offset=aligned.get("offset"), duration=duration))



def high_notes(pitch, high=4):
    """Per-track context only. A high F0 is never evidence of a defect."""
    from vc_eval.ai_judge.risk import _runs

    hz = np.asarray(pitch, dtype=float)
    voiced = np.isfinite(hz) & (hz > 0)
    if not voiced.any():
        return []
    floor, upper = np.percentile(hz[voiced], [20, 75])
    relative = max(floor * 2**(high/12), upper * 2**(-1/12))
    notes = []
    for a, b in _runs(voiced & (hz >= min(relative, 440)), 10):
        middle = float(np.median(hz[a:b]))

        def contrast(x):
            # Avoid manufacturing a transition across an F0 hole.
            if not len(x) or not np.all(np.isfinite(x)) or np.min(x) <= 0:
                return None
            return round(12 * math.log2(middle / np.median(x)), 1)

        rise = contrast(hz[max(0, a-12):a])
        fall = contrast(hz[b:b+12])
        if middle < 440 and max(rise or 0, fall or 0) < 2 and b-a < 15:
            continue
        notes.append(dict(start=a*20, end=b*20, median_hz=round(middle, 1), peak_hz=round(float(hz[a:b].max()), 1),
                          relative_st=round(12*math.log2(middle/floor), 1), rise_st=rise, fall_st=fall))
    return notes


# Initial development thresholds. Ratios are fractions of frame power.
TEXTURE_MIN = {"rough": .055, "hiss": .045, "buzz": .016, "crackle": 8.0}


def _buzz_runs(p, mask, minimum, frames):
    """Follow simultaneous peaks by frequency even when their power ranks swap."""
    from vc_eval.ai_judge.risk import _runs

    freq = p["frequency"]
    extra = None
    if "off_harmonic" in p:
        extra = (p["off_harmonic"] & (p["line_power"] >= minimum)
                 & (abs(p["lines"]-freq[:, None]) >= 96))
    for start, end in _runs(mask, frames):
        if extra is None or not extra[start:end].any():
            stable = np.r_[start == 0 or abs(freq[start]-freq[start-1]) < 48,
                           abs(np.diff(freq[start:end])) < 48]
            for i, j in _runs(stable, frames):
                a, b = start+i, start+j
                if np.ptp(freq[a:b]) <= 95:
                    yield a, b, np.median(p["buzz"][a:b]), dict(frequency=round(float(np.median(freq[a:b]))))
            continue

        # Each observation extends at most one track from the preceding frame.
        tracks, active = [], {}
        for i in range(start, end):
            peaks = {freq[i]: p["buzz"][i]}
            peaks.update(zip(p["lines"][i, extra[i]], p["line_power"][i, extra[i]]))
            previous, active = active, {}
            for f, power in peaks.items():
                nearest = min(previous, key=lambda g: abs(g-f), default=None)
                if nearest is not None and abs(nearest-f) < 48:
                    track = previous.pop(nearest)
                else:
                    track = (i, [], [])
                    tracks.append(track)
                track[1].append(f)
                track[2].append(power)
                active[f] = track

        sustained = [(a, a+len(fs), float(np.median(ws)), round(float(np.median(fs))))
                     for a, fs, ws in tracks if len(fs) >= frames and np.ptp(fs) <= 95]
        # Keep one playback item for nested lines. Never add the lengths of
        # disconnected bursts or cut off a line extending beyond its neighbour.
        sustained.sort(key=lambda t: (t[0], -t[1], -t[2]))
        last = None
        for u, v, strength, hz in sustained:
            if last is None or v > last:
                if last is not None:
                    yield a, last, power, info
                a, last, power, f = u, v, strength, hz
                info = dict(frequency=f)
                best = 0
            elif abs(hz-f) >= 96:
                segment = dict(hz=hz, start=u*20, end=v*20, strength=round(strength,4))
                info.setdefault("secondary_lines", []).append(segment)
                if v-u > best:
                    best = v-u
                    info.update({"secondary_"+k: value for k,value in segment.items()})
        if last is not None:
            yield a, last, power, info


def candidates(profile, params=DEFAULT, kinds=("rough", "hiss", "buzz", "crackle")):
    """Independent output candidates. An isolated pulse stays on the click path."""
    from vc_eval.ai_judge.risk import _runs
    p = profile
    audible = p["rms"] > .003
    voice = audible & (p["tonal"] > .065)
    rows = []

    def add(kind, a, b, strength, line=None):
        evidence = dict(strength=round(float(strength), 4),
                        period=round(float(np.median(p["period"][a:b])), 2),
                        modulation=round(float(np.median(p["modulation"][a:b])), 2))
        if kind == "rough" and "rough_concentration" in p:
            evidence["line_share"] = round(float(np.median(p["rough_concentration"][a:b])),4)
        if kind == "buzz":
            evidence.update(line)
            if "octave_masked" in p and p["octave_masked"][a:b].any():
                evidence["octave_masked_ms"] = int(p["octave_masked"][a:b].sum())*20
        rows.append(event(kind, a*20, b*20, "局部声学分析", evidence=evidence))

    from scipy.ndimage import median_filter
    for kind in kinds:
        if kind == "crackle":
            continue
        minimum = TEXTURE_MIN[kind] * (1 if kind == "rough" else params["hf"])
        score = p[kind] if kind == "buzz" else median_filter(p[kind],3,mode="nearest")
        mask = voice & (score >= minimum)
        if kind == "rough":
            mask &= (p["period"] < params["period"]) & ((p["modulation"] > .05) | (p["period"] < params["period"] - .05))
        minimum_frames = int(params["duration"] / 20)
        if kind == "buzz":
            for a, b, strength, line in _buzz_runs(p, audible & (score >= minimum), minimum, minimum_frames):
                add(kind, a, b, strength, line)
            continue
        if kind == "rough":
            # Retain individual bounds. A pair of brief bouts does not make
            # the gap between them a continuous event.
            short = list(_runs(mask, max(4, math.ceil(minimum_frames*2/3))))
            for i,(a,b) in enumerate(short):
                if b-a >= minimum_frames:
                    continue
                neighbours = short[max(0,i-1):i] + short[i+1:i+2]
                gaps = [max(a-v,u-b) for u,v in neighbours if max(a-v,u-b) <= 50]
                if gaps:
                    add(kind,a,b,np.median(score[a:b]))
                    rows[-1]["evidence"].update(cluster=True, cluster_gap_ms=min(gaps)*20)
        for a,b in _runs(mask, minimum_frames):
            add(kind, a, b, np.median(score[a:b]))

    if "crackle" not in kinds:
        return rows
    spikes = np.flatnonzero((p["strength"] >= TEXTURE_MIN["crackle"]) & audible[p["pulses"]//320])
    for group in np.split(spikes, np.flatnonzero(np.diff(p["pulses"][spikes]) > 1600)+1):
        if len(group) >= 3:
            start,end = p["pulses"][group[[0,-1]]]
            add("crackle", int(start//320), int(end//320)+1, np.median(p["strength"][group]))
            rows[-1].update(start=int(start//16), end=int(end//16)+1)
            rows[-1]["evidence"]["pulses"] = len(group)
    return rows


def preceding(notes, at):
    # The note must already have been sustained before the sound starts.
    return next((note for note in reversed(notes)
                 if note["start"] + 200 <= at <= note["end"] + 1000), None)


def textures(x, y, dry_pitch, out_pitch, aligned, params=DEFAULT, memo=direct, suppressed=None):
    import base64
    from .acoustic import texture

    def profile(name, samples, pitch):
        if memo is direct:
            return texture(samples, pitch)

        def pack():
            buffer = io.BytesIO()
            np.savez_compressed(buffer, **texture(samples, pitch))
            return base64.b64encode(buffer.getvalue()).decode("ascii")

        data = memo("profile-" + name, [], pack)
        with np.load(io.BytesIO(base64.b64decode(data)), allow_pickle=False) as arrays:
            return dict(arrays)

    out = profile("output", y, out_pitch)
    hits = []
    for kind, keys in (("rough", ["duration", "period"]), ("hiss", ["duration", "hf"]),
                       ("buzz", ["duration", "hf"]), ("crackle", [])):
        hits.extend(memo(kind, [params[k] for k in keys], lambda: candidates(out, params, [kind])))
    if not hits:
        return []
    dry = profile("dry", x, dry_pitch) if aligned["segments"] else None
    dry_hits = {}
    if dry is not None:
        for kind in {hit["kind"] for hit in hits}:
            dry_hits[kind] = sorted(candidates(dry, params, [kind]), key=lambda r:r["start"])
    high = params["high"]
    out_notes, dry_notes = memo("notes", [high], lambda: [high_notes(out_pitch, high), high_notes(dry_pitch, high)])
    rows = []
    for row in hits:
        start, end = row["start"], row["end"]
        high = preceding(out_notes, start)
        row["high"] = dict(high, track="output", output_start=high["start"],
                           output_end=high["end"]) if high else None
        row.update(origin="unknown", origin_confidence="低", level=1, dry=None)
        e = row["evidence"]
        e.update(reason=f"缺少覆盖事件及前后各 {101 if row['kind'] == 'crackle' else 100} 毫秒的可靠双轨映射", same_kind=False,
                 current_strength=e["strength"], dry_strength=None, contrast=None, support_ms=0)
        # FFT half width (32 ms), neighbouring frame statistics and rounding
        # to the nearest dry frame must all have alignment support.
        # Extra sample quantization room for the 100 ms pulse-train veto.
        pad = 101 if row["kind"] == "crackle" else 100
        support = project(aligned, start-pad, end+pad)
        pos = project(aligned, start, end)
        if (dry is not None and support and pos and start >= pad and end+pad <= len(y)//16
                and support[0] >= 0 and support[1] <= len(x)//16):
            if not row["high"]:
                note = preceding(dry_notes, pos[0])
                if note:
                    a, b = note["start"]-aligned["offset"], note["end"]-aligned["offset"]
                    if project(aligned, a, max(b, end)):
                        row["high"] = dict(note, track="dry", output_start=a, output_end=b)
            if not compare_texture(row, out, dry, pos, params["contrast"], dry_hits[row["kind"]]):
                if suppressed is not None:
                    suppressed.append(row)
                continue
            if row["origin"] == "unknown" and row["high"] and row["high"]["track"] == "dry":
                row["high"] = None
        rows.append(row)
    return rows


def _buzz_samples(p, window, hz):
    """Read one line, not the instantaneous winner of a two-line mixture."""
    freq = p["frequency"][window]
    primary = np.where(abs(freq-hz) < 48, p["buzz"][window], 0)
    if "off_harmonic" not in p:
        return freq, primary
    lines = p["lines"][window]
    near = p["off_harmonic"][window] & (abs(lines-hz) < 48)
    power = np.where(near, p["line_power"][window], 0)
    idx = (np.arange(len(freq)), power.argmax(axis=1))
    return np.where(power[idx] > primary, lines[idx], freq), np.maximum(primary, power[idx])


def _match_buzz(out, dry, hits, offset, start, end, hz):
    """Require dry duration, frame agreement and comparable power per line."""
    a, b = start//20, end//20
    u, v = a+offset, b+offset
    f, power = _buzz_samples(out, slice(a, b), hz)
    g, ref = _buzz_samples(dry, slice(u, v), hz)
    close = (abs(f-g) <= 16) & (power > 0) & (ref > 0)
    for hit in hits:
        h = hit["evidence"]
        if h.get("octave_masked_ms"):
            continue
        lines = [(hit["start"], hit["end"], h["frequency"])]
        lines.extend((s["start"],s["end"],s["hz"]) for s in h.get("secondary_lines", []))
        for start, end, frequency in lines:
            left, right = max(u, start//20), min(v, end//20)
            if (abs(frequency-hz) <= 16 and right > left
                    and close[left-u:right-u].sum() >= .6*(b-a)):
                return dict(same_kind=True, dry_candidate=[start, end], overlap_ms=(right-left)*20,
                            dry_strength=round(float(np.median(ref)), 4))
    return dict(same_kind=False)


def compare_texture(row, out, dry, pos, factor=1., dry_hits=None):
    """Compare the same feature and its local contrast, independent of overall gain."""
    from bisect import bisect_right

    kind = row["kind"]
    e = row["evidence"]
    row.update(origin="unknown", origin_confidence="低", level=1, dry=None)
    e.update(same_kind=False, support_ms=0, current_strength=e.get("strength"),
             dry_strength=None, contrast=None)

    def uncertain(reason):
        e["reason"] = reason
        return True

    def overlapping(margin=0):
        hits = dry_hits
        if hits is None:
            # Standalone pulse comparisons may supply just peak and RMS arrays.
            profile = dry
            if kind == "crackle" and "tonal" not in dry:
                empty = np.zeros_like(dry["rms"])
                profile = dict(dry, tonal=empty, period=empty, modulation=empty)
            hits = [r for r in candidates(profile, DEFAULT, [kind]) if not r["evidence"].get("cluster")]
        # Candidate ends are ordered too, including overlapping buzz lines.
        first = bisect_right(hits, pos[0]-margin, key=lambda h: h["end"])
        for index in range(first, len(hits)):
            hit = hits[index]
            if hit["start"] >= pos[1]+margin:
                break
            yield hit

    if kind == "crackle":
        from .pulse_matching import PRIMARY, match_pulses, ordered_pairs

        lo, hi = np.searchsorted(out["pulses"], [row["start"]*16, row["end"]*16])
        samples = out["pulses"][lo:hi]
        strengths = out["strength"][lo:hi]
        mask = strengths >= TEXTURE_MIN["crackle"]
        if "rms" in out:
            mask &= out["rms"][samples//320] > .003
        targets = samples[mask] + (pos[0]-row["start"])*16
        matched = match_pulses(targets, dry, e)
        if not matched:
            return uncertain("成品毛刺簇缺少可配对峰")
        current = float(np.median(strengths[mask]))
        original = float(np.median(matched))
        if pos[1] > len(dry["rms"])*20 or not np.all(dry["rms"][pos[0]//20:(pos[1]+19)//20] > .003):
            return uncertain("干声毛刺区间电平不足或缺帧")
        if e["pulse_ambiguity"]:
            return uncertain("毛刺配对存在时差、平局或部分缺峰，来源待核实")
        # Only peaks belonging to one independently detected dry cluster count.
        if e["matched_pulses"] >= 3:
            for hit in overlapping(PRIMARY//16):
                lo, hi = np.searchsorted(dry["pulses"], [hit["start"]*16, hit["end"]*16])
                peaks = dry["pulses"][lo:hi]
                strong = (dry["strength"][lo:hi] >= TEXTURE_MIN[kind]) & (dry["rms"][peaks//320] > .003)
                peaks = peaks[strong]
                pairs, tied = ordered_pairs(targets, peaks, PRIMARY)
                cost = sum(abs(int(targets[i])-int(peaks[j])) for i,j in pairs)
                if (not tied and len(pairs) == e["matched_pulses"]
                        and cost == e["residual_abs_sum_samples"]):
                    e.update(same_kind=True, dry_candidate=[hit["start"], hit["end"]])
                    break
        return classify(row,pos,current,original,current-original,factor)

    key = kind
    a, b = row["start"]//20, row["end"]//20
    u = (pos[0]+10)//20
    v = u + b-a
    current = e["strength"] if kind == "buzz" else float(np.median(out[key][a:b]))
    if kind in ("rough", "hiss"):
        e["smoothed_strength"] = e["strength"]
    e.update(strength=round(current, 4), current_strength=round(current, 4))
    if u < 0 or v > len(dry[key]) or np.mean(dry["rms"][u:v] > .003) < .8:
        return uncertain("干声缺帧或可听电平不足")
    if np.mean(dry["tonal"][u:v] > .065) < .6:
        return uncertain("干声音调支持不足")
    if not np.all(dry["valid"][u:v]) or not np.all(out["valid"][a:b]):
        return uncertain("事件内双轨有效音高帧不完整")
    # Matched neighbouring frames, with both FFT windows inside support.
    i = np.array([a-2, b+1])
    j = i + (u-a)
    if min(i[0], j[0]) < 0 or i[-1] >= len(out[key]) or j[-1] >= len(dry[key]):
        return uncertain("双轨邻域超出可比范围")
    valid = out["valid"][i] & dry["valid"][j]
    if not valid.any():
        return uncertain("邻域缺少双轨有效音高帧")
    if kind == "buzz":
        hits = list(overlapping())
        _, output_line = _buzz_samples(out, slice(a-2, b+2), e["frequency"])
        current = float(np.median(output_line[2:-2]))
        e.update(_match_buzz(out, dry, hits, u-a, row["start"], row["end"], e["frequency"]))
        if "secondary_hz" in e:
            for segment in e["secondary_lines"]:
                segment.update(_match_buzz(out, dry, hits, u-a, segment["start"], segment["end"], segment["hz"]))
            # A shared earlier burst cannot cover an unmatched later one.
            focus = max(e["secondary_lines"],key=lambda s: (not s["same_kind"],s["end"]-s["start"]))
            e.update({"secondary_"+k: value for k,value in focus.items()})
        window = slice(u-2, v+2)
        _, reference = _buzz_samples(dry, window, e["frequency"])
        if not e["same_kind"]:
            # Even a masked harmonic can veto addition, never prove sharing.
            near = abs(dry["lines"][window] - e["frequency"]) < 48
            reference = np.maximum(reference, np.where(near, dry["line_power"][window], 0).max(axis=1))
        original = float(np.median(reference[2:-2]))
        contrast = current - original - float(np.median((output_line-reference)[[0, -1]][valid]))
        return classify(row, pos, current, original, contrast, factor)

    duration = pos[1]-pos[0]
    for hit in overlapping():
        left, right = max(pos[0], hit["start"]), min(pos[1], hit["end"])
        if right-left < .6*duration:
            continue
        if hit["evidence"].get("cluster"):
            if e.get("cluster"):
                e["dry_cluster"] = True
            # Brief dry evidence can veto addition but never prove sharing.
            continue
        e.update(same_kind=True, dry_candidate=[hit["start"], hit["end"]], overlap_ms=right-left)
        break
    reference = dry[key]
    original = float(np.median(reference[u:v]))
    contrast = current - original - float(np.median(out[key][i[valid]] - reference[j[valid]]))
    return classify(row,pos,current,original,contrast,factor)


def classify(row, pos, current, original, contrast, factor=1.):
    delta = current - original
    minimum = TEXTURE_MIN[row["kind"]]
    e = row["evidence"]
    same = bool(e.get("same_kind"))
    e.update(strength=round(current, 4), current_strength=round(current, 4),
             dry_strength=round(original, 4), contrast=round(contrast, 4),
             same_kind=same, support_ms=pos[1]-pos[0], contrast_factor=factor)
    row.update(origin="unknown", origin_confidence="低", level=1, dry=pos)
    if e.get("secondary_hz"):
        # A reduced primary must not suppress a new or stronger secondary.
        def comparable(output_power, dry_power):
            return dry_power >= .5*minimum and dry_power <= 1.45*output_power and output_power <= 1.5*dry_power

        if (same and e.get("secondary_same_kind") and not e.get("octave_masked_ms")
                and comparable(current, original)
                and all(s["same_kind"] and comparable(s["strength"],s["dry_strength"])
                        for s in e["secondary_lines"])):
            row.update(origin="shared", level=2, origin_confidence="中")
            e["reason"] = "双轨两条窄带线均有同频持续候选，逐峰强度相近"
            return True
        main = "主峰有同类证据" if same else "主峰缺少同类支持"
        e["reason"] = f"{main}，另有 {e['secondary_hz']} Hz 残差线未独立归因"
    elif e.get("octave_masked_ms"):
        e["reason"] = "同频窄带线持续，但部分帧存在倍频歧义，来源待核实"
    elif not same and original >= .5*minimum:
        e["reason"] = "干声有明显能量，但缺少充分重叠的同档同类候选" + {
            "buzz": "或频率不符", "crackle": "或峰不属于同一簇"}.get(row["kind"], "")
    elif same and original > current * 1.45 and not math.isclose(original, current * 1.45, rel_tol=1e-12):
        row.update(origin="reduced", origin_confidence="高", level=2)
        e["reason"] = "干声同类强度超过成品的 1.45 倍，疑似减轻，已抑制"
        return False
    elif delta > factor*max(.45*minimum, .5*original) and contrast > factor*.4*minimum:
        row.update(origin="stronger" if same else "added", level=0, origin_confidence="高")
        e["reason"] = ("干声同类候选较弱" if same else "干声对应特征弱") + "，强度差和局部对比均过门限"
    elif same and original >= .5*minimum and abs(delta) <= .5*original:
        row.update(origin="shared", level=2, origin_confidence="中")
        e["reason"] = "干声有重叠的同类候选，双轨强度相近"
    else:
        e["reason"] = "强度差或局部对比不足，来源待核实"
    return True


def local_clarity(signal, start, end):
    """Use core 45 ms frames with 10 ms hops, bounded working set for long events."""
    from vc_eval.diagnostics_ai import compute_vocal_clarity_profile

    values, ratios = [], []
    for t in range(start, end, 2000):
        stop = min(t+2000, end)
        a, b = max(0, t-100), min(len(signal)//16, stop+100)
        frames = {}
        compute_vocal_clarity_profile(signal[a*16:b*16], frame_evidence=frames)
        if not frames:
            continue
        centers = a+22.5+np.arange(len(frames["voiced"]))*10
        use = (centers >= t) & (centers < stop) & frames["voiced"] & np.isfinite(frames["cpps_db"])
        values.extend(frames["cpps_db"][use])
        ratios.extend(frames["hnr_db"][use])
    if len(values) < 3:
        return {}
    return dict(cpps_db=round(float(np.median(values)),2), hnr_db=round(float(np.median(ratios)),2))


def rough_context(x, y, out, row):
    a,b = row["start"],row["end"]
    sl = slice(a//20,b//20)
    pitch = out["pitch"][sl]
    levels = [v if v is not None else -120 for v in out["level"][sl]]
    evidence = local_clarity(y,a,b)
    evidence.update(voiced=sum(bool(hz) for hz in pitch), frames=len(pitch),
                    swing_db=round(max(levels)-min(levels),2),
                    weak_start=not pitch[0] and max(levels)-levels[0] >= 15)
    voiced = [p for p in pitch if p]
    if len(voiced) >= 2:
        evidence["pitch_change_st"] = round(12*math.log2(max(voiced)/min(voiced)),2)
    if "hnr_db" in evidence:
        sides = [local_clarity(y, lo, hi) for lo,hi in ((max(0,a-360),a-60),(b+60,min(len(y)//16,b+360)))
                 if hi-lo >= 160]
        if len(sides) == 2 and all(sides):
            for key in ("cpps","hnr"):
                metric = key+"_db"
                evidence[key+"_drop_db"] = round(min(s[metric] for s in sides)-evidence[metric],2)
    if row.get("dry"):
        u,v = row["dry"]
        for k,value in local_clarity(x,u,v).items():
            evidence["dry_"+k] = value
    return evidence


def rank_rough(row, context):
    """Unstable short onsets are poor roughness evidence even at high residual power."""
    e = row["evidence"]
    e.update(context)
    short = row["end"]-row["start"] <= 200
    moving = e.get("pitch_change_st",0) >= 2
    missing = e["voiced"] < .8*e["frames"]
    # Spectral residuals alone cannot disambiguate modulation from
    # independently generated noise, even with stable frame-level pitch.
    if row["origin"] in ("added", "stronger"):
        row["origin_confidence"] = "低"
        if e.get("pitch_change_st",0) >= .25:
            row["level"] = max(1,row["level"])
        if e.get("pitch_change_st",0) >= 1:
            moving = True
        else:
            e["reason"] = e.get("reason","") + "。只能比较粗糙线索，不能排除调频或窄带干扰"
    weak_transition = short and (
        (e["swing_db"] >= 15 and (missing or moving or e.get("weak_start")))
        or (missing and ("cpps_db" not in e or not e["voiced"])))
    if e.get("line_share",0) >= .40:
        row.update(level=max(1,row["level"]),confidence="低",
                   confidence_reason="中频残余集中于窄线，不能单独确认粗糙声")
        if row["origin"] != "shared":
            row.update(origin="unknown",origin_confidence="低")
            e["reason"] = "可能为单频干扰，粗糙来源待核实"
        if e.get("cluster") or weak_transition:
            row["level"] = 2
        if weak_transition:
            e["weak_transition"] = True
            row["confidence_reason"] = "窄线伴随短时过渡，粗糙声证据不足"
        return
    if e.get("cluster"):
        # A secondary cue only. Require a decline from both flanks in
        # periodicity, without a contradictory gain in cepstral prominence.
        corroborated = e.get("hnr_drop_db",0) >= 3 and e.get("cpps_drop_db",-99) >= -1
        show = (corroborated and not (moving or missing or e.get("weak_start"))
                and not e.get("dry_cluster") and row["origin"] != "shared")
        if e.get("dry_cluster"):
            e["reason"] = "干声也有短段重复，无法确认来源"
        row.update(level=1 if show else 2, confidence="低",
                   confidence_reason="短段重复且两侧谐噪比更高" if show else "短段重复，音高或清晰度证据不足")
        if row["origin"] != "shared":
            row.update(origin="unknown", origin_confidence="低")
        return
    if weak_transition and row["origin"] == "unknown":
        e["weak_transition"] = True
        row.update(level=2, confidence="低", confidence_reason="短时电平起落、音高移动或有声支持不足")
    elif moving or missing:
        row.update(level=max(row["level"],1), confidence="低",
                   confidence_reason="音高移动或有声缺口也可造成粗糙线索")
        if row["origin"] in ("added","stronger"):
            row.update(origin="unknown", origin_confidence="低")
            e["reason"] = "无法区分调频、跟踪缺口和独立新增粗糙声"
