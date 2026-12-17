"""Offline A2 diagnostics. Never modify source recordings, votes or workbench scores."""
import argparse
import base64
import csv
import hashlib
import io
import json
from pathlib import Path
import sys

import numpy as np
from scipy.signal import butter, sosfilt
import soundfile as sf

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from vc_eval.audio_io import resample_deterministic
from vc_eval.voice_diagnostics import compute_streaming_glitch_profile
from vc_eval.workbench.listening import events
from vc_eval.workbench.listening.acoustic_params import PRESETS, VERSION

SEED = 20261216
POINT_MS = 80
MIN_IOU = .30


def clicks(signal, params):
    _, rows = compute_streaming_glitch_profile(signal, click_ratio=params["click"])
    return [events.event("click", round(r["start"]*1000), round(r["end"]*1000), "offline") for r in rows]


def synthetic():
    """Known F0, offset, unitless additive amplitude. Keep off-target detections too."""
    t = np.arange(48000)/16000
    x = .15*np.sin(400*np.pi*t) + .03*np.sin(800*np.pi*t)
    noise = np.random.default_rng(SEED).normal(size=len(t))
    start = 1360
    pitch = [200]*150
    aligned = dict(offset=0, segments=[[[0,0],[3000,3000]]])
    cases = [(None, 0, 0), ("click", .85, 1), ("crackle", .85, 2401)]
    cases += [(kind, amplitude, 4800) for kind,amplitude in
              (("rough",.065), ("buzz",.06), ("hiss",.055))]
    rows = []
    for kind, amplitude, length in cases:
        for gain in ([1, .05] if kind else [0]):
            y = x.copy()
            a = start*16
            if kind in ("click","crackle"):
                y[a:a+length:800] += gain*amplitude
            elif kind:
                if kind == "buzz":
                    addition = np.sin(2*np.pi*4110*t)
                else:
                    band = (500,2750) if kind == "rough" else (3400,6750)
                    addition = sosfilt(butter(4, band, btype="bandpass", fs=16000, output="sos"), noise)
                    addition /= np.std(addition)
                y[a:a+length] += gain*amplitude*addition[a:a+length]
            for name, params in PRESETS.items():
                found = clicks(y, params) + events.textures(x,y,pitch,pitch,aligned,params)
                end = start + length/16
                matches = [r for r in found if r["kind"] == kind and r["start"] < end and r["end"] > start]
                hit = min(matches, key=lambda r:abs(r["start"]-start), default=None)
                rows.append(dict(preset=name, kind=kind, amplitude=gain*amplitude,
                                 start_ms=start if kind else None, duration_ms=length/16,
                                 candidates=[(r["kind"],r["start"],r["end"]) for r in found],
                                 start_error_ms=hit["start"]-start if hit else None,
                                 end_error_ms=hit["end"]-end if hit else None))
    return rows


def history(root):
    """Selected intervals only, permanently pinned to the reviewed full outputs."""
    base = "p02-rerender-a2e565e/"
    pins = {
        "mixed-r1/types-review.json": "2b6221442b385d26584bf9f5197ee588d323ca807d63cbab8c35382b3e54d970",
        "recordings/new3/dafeng_hutao.wav": "47a4713f9e70adb98a8fb64092aaff69dc4851c781ae6631f483ca08b7afe87f",
        "recordings/new4/long_ruinaleina.wav": "a4b3727e98bcc816b0ecf6ea9afa7f64cc285d0cc02642a702f77ff53322f7a3",
    }
    with (root/"inventory.csv").open(encoding="utf-8-sig", newline="") as f:
        inventory = {row["path"]: row["sha256"] for row in csv.DictReader(f)}

    def verified(name):
        data = (root/base/name).read_bytes()
        if not hashlib.sha256(data).hexdigest() == pins[name] == inventory[base+name]:
            raise ValueError("Different audio or annotation revision")
        return data

    report = json.loads(verified("mixed-r1/types-review.json"))
    labels = report["rows"]
    results = []
    for name in pins:
        if not name.endswith(".wav"):
            continue
        signal, rate = sf.read(io.BytesIO(verified(name)), dtype="float32", always_2d=True)
        output = resample_deterministic(signal.mean(axis=1), rate, 16000)
        for preset, params in PRESETS.items():
            found = clicks(output, params)
            for row in labels:
                if row["g"] != name.split("/")[1]:
                    continue
                a,b = (round(row[key]*1000) for key in ("start","end"))
                hits = [r["start"] for r in found if r["start"] < b and r["end"] > a]
                results.append(dict(preset=preset, n=row["n"], interval=[a,b], prompts=hits,
                                    status=("disputed" if "click" not in row["types"] else
                                            "prompt" if hits else "none")))
    # Match the exact clips heard by the listener, including their original edges.
    page = (root/base/"unseen-r5/listen.html").read_text(encoding="utf-8")
    pack = json.loads(page.split('id="pack">',1)[1].split("</script>",1)[0])
    controls = {f"prior-{n}":base64.b64decode(pack["items"][n-1]["audio"][0])
                for n in (4,8,9,11)}
    for n, file in enumerate(("2-1","10-1","12-1","12-2","12-3","14-1","20-1"),1):
        controls[f"cal-{n}"] = (root/base/f"aligned-r5/risk/{file}-output.wav").read_bytes()
    for name, audio in controls.items():
        pcm, sr = sf.read(io.BytesIO(audio), dtype="float64")
        if (sr != 16000 or pcm.ndim != 1 or hashlib.sha256(pcm.tobytes()).hexdigest()
                != report["stimuli"][name]["decoded_pcm_sha256"]):
            raise ValueError("Different control recording " + name)
        for preset, params in PRESETS.items():
            results.append(dict(preset=preset, control=name, status="normal",
                                prompts=[r["start"] for r in clicks(pcm, params)]))
    return results



def sha(data):
    return hashlib.sha256(data.encode()).hexdigest()


def manifest(records):
    from scripts.tools.acoustic_blind import manifest as build
    return build(records, SEED)



def cost(rows, duration):
    """Playback time with 2 s context, including overlap between separate plays."""
    _duration_ms(duration)
    return _playback(_events(rows, prediction=True, require_level=False), duration)["replay_ms"]


KINDS = ("click", "clip", "level", "metallic", "pitch", "intonation", "backing",
         "breath", "tail_burst", "rebound", "extra_voicing", "rough", "hiss", "buzz", "crackle")
_POINT_KINDS = ("click", "level")
_MAX_ROWS = 20000
_MAX_CELLS = 1000000


def _duration_ms(duration):
    if type(duration) is not int or not 0 < duration <= 2**53 - 1:
        raise ValueError("Invalid integer duration")


def _events(rows, prediction, require_level=True):
    if not isinstance(rows, (list, tuple)) or len(rows) > _MAX_ROWS:
        raise ValueError("Invalid or oversized event list")
    ids, coordinates, result = set(), set(), []
    for row in rows:
        if not isinstance(row, dict) or row.get("track", "output") != "output":
            raise ValueError("Expected an output event")
        kind, a, b = row.get("kind"), row.get("start"), row.get("end")
        if (kind not in KINDS or type(a) is not int
                or (b is not None and (type(b) is not int or b <= a))):
            raise ValueError("Invalid event kind or time")
        if kind not in _POINT_KINDS and b is None:
            raise ValueError("Interval event needs an end")
        if b is not None and (kind == "level" or (kind == "click" and not prediction)):
            raise ValueError("Expected a point event")
        if prediction and (require_level or "level" in row):
            if type(row.get("level")) is not int or row["level"] not in (0, 1, 2):
                raise ValueError("Invalid prediction level")
        identity = row.get("id", f"{kind}-{a}-{b}")
        if (not isinstance(identity, str) or not 1 <= len(identity) <= 128
                or not identity.isascii() or not all(c.isalnum() or c in "_-:." for c in identity)):
            raise ValueError("Invalid event ID")
        coord = (kind, a, None if kind in _POINT_KINDS else b)
        if identity in ids or (not prediction and coord in coordinates):
            raise ValueError("Duplicate event ID or coordinates")
        ids.add(identity)
        coordinates.add(coord)
        result.append(dict(row, id=identity, end=b))
    return result


_ID_PUNCTUATION = str.maketrans("_-:.", " !#$")


def _timeline_order(row):
    # localeCompare on the accepted ASCII alphabet: punctuation, digits,
    # then letters with lowercase first for otherwise identical strings.
    identity = row["id"]
    return (row["start"], identity.lower().translate(_ID_PUNCTUATION),
            identity.swapcase())


def _playback(rows, duration):
    segments = []
    for row in sorted(rows, key=_timeline_order):
        if not 0 <= row["start"] < duration or (row["end"] is not None and row["end"] > duration):
            continue
        a = max(0, row["start"] - 2000)
        b = min(duration, (row["end"] if row["end"] is not None else row["start"]) + 2000)
        if a >= b:
            continue
        last = segments[-1] if segments else None
        if last and a < last["end"] and max(b, last["end"]) - last["start"] <= 10000:
            last["end"] = max(last["end"], b)
            last["ids"].append(row["id"])
        else:
            segments.append(dict(start=a, end=b, ids=[row["id"]]))
    replay = union = right = 0
    for segment in segments:
        a, b = segment["start"], segment["end"]
        replay += b - a
        union += max(0, b - max(right, a))
        right = max(right, b)
    return dict(segments=segments, replay_ms=replay, union_ms=union,
                seconds_per_min=60 * replay / duration)


def _merged(spans, duration):
    if not isinstance(spans, (list, tuple)) or len(spans) > _MAX_ROWS:
        raise ValueError("Invalid or oversized unknown list")
    checked = []
    for span in spans:
        if not isinstance(span, (list, tuple)) or len(span) != 2:
            raise ValueError("Invalid unknown span")
        a, b = span
        if type(a) is not int or type(b) is not int or not 0 <= a < b <= duration:
            raise ValueError("Invalid unknown bounds")
        checked.append((a, b))
    merged = []
    for a, b in sorted(checked):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return merged


def _coverage(spans, duration):
    missing = sum(b - a for a, b in spans)
    return dict(valid_ms=duration - missing, unknown_ms=missing,
                unknown_ratio=missing / duration, unknown=spans)


def _partition(rows, duration, spans):
    from bisect import bisect_right

    ends = [b for a, b in spans]
    eligible, excluded = [], []
    for row in rows:
        a, b = row["start"], row["end"]
        block = bisect_right(ends, a)
        # A click cluster's end extends playback only. Its anchor is a point.
        stop = a + 1 if row["kind"] in _POINT_KINDS else b
        if a < 0 or a >= duration or (b is not None and b > duration):
            excluded.append(dict(id=row["id"], reason="out_of_bounds"))
        elif block < len(spans) and stop > spans[block][0]:
            excluded.append(dict(id=row["id"], reason="unknown"))
        else:
            eligible.append(dict(row, block=block))
    return eligible, excluded


def _ordered(rows, prediction):
    return sorted(_events(rows, prediction),
                  key=lambda r: (r["start"], r["end"] or r["start"], r["id"]))


def match(truth, candidates, valid_ms):
    """Match a single continuous region without externally supplied block labels."""
    human = _ordered(truth, False)
    detected = _ordered(candidates, True)
    for row in human + detected:
        row.pop("block", None)
    return _solve(human, detected, valid_ms)


def _iou(t, r):
    common = min(t["end"], r["end"]) - max(t["start"], r["start"])
    union = max(t["end"], r["end"]) - min(t["start"], r["start"])
    return max(0, common) / union


def _solve(truth, candidates, valid_ms):
    """Maximum cardinality, then minimum point error or maximum total IoU.

    Canonical ordering fixes the SciPy solver input even for tied optima.
    Invalid edges have zero weight before optimization, including across gaps.
    """
    from scipy.optimize import linear_sum_assignment
    nt, nc = len(truth), len(candidates)
    if max(nt, nc) > _MAX_ROWS or nt * nc > _MAX_CELLS:
        raise ValueError("Event matching budget exceeded")
    weights = np.zeros((nt, nc))
    base = min(nt, nc) + 1
    for i, t in enumerate(truth):
        for j, r in enumerate(candidates):
            if t["kind"] != r["kind"] or t.get("block") != r.get("block"):
                continue
            if t["kind"] in _POINT_KINDS:
                error = abs(t["start"] - r["start"])
                if error <= POINT_MS:
                    weights[i, j] = base - error / POINT_MS
            else:
                overlap = _iou(t, r)
                if overlap >= MIN_IOU:
                    weights[i, j] = base - 1 + overlap

    points, boundaries, pairs = [], [], []
    used_t, used_c = set(), set()
    for i, j in zip(*linear_sum_assignment(weights, maximize=True)):
        if not weights[i, j]:
            continue
        t, r = truth[i], candidates[j]
        used_t.add(i)
        used_c.add(j)
        delta = r["start"] - t["start"]
        pair = dict(truth_id=t["id"], candidate_id=r["id"], delta_ms=delta)
        if t["kind"] in _POINT_KINDS:
            points.append(abs(delta))
        else:
            boundaries.append([delta, r["end"] - t["end"]])
            pair.update(boundary_ms=boundaries[-1], iou=_iou(t, r))
        pairs.append(pair)
    n = len(pairs)
    return dict(matched=n, truth=nt, candidates=nc, fp=nc - n, fn=nt - n,
                recall=n / nt if nt else None, precision=n / nc if nc else None,
                fp_min=(nc - n) * 60000 / valid_ms if valid_ms else None,
                point_abs_ms=points, boundary_ms=boundaries, pairs=pairs,
                unmatched_truth=[t["id"] for i, t in enumerate(truth) if i not in used_t],
                unmatched_candidates=[r["id"] for j, r in enumerate(candidates) if j not in used_c])


def evaluate(duration, truth, candidates, unknown):
    """One output recording and preset. Only predeclared human masks affect exposure."""
    _duration_ms(duration)
    if isinstance(unknown, dict):
        if set(unknown) != set(KINDS):
            raise ValueError("Expected exactly one unknown list per kind")
        masks = {k: _merged(unknown[k], duration) for k in KINDS}
        # The legacy overall valid time is the intersection of all valid ranges.
        combined = _merged([span for spans in masks.values() for span in spans], duration)
    else:
        combined = _merged(unknown, duration)
        masks = dict.fromkeys(KINDS, combined)

    human = _ordered(truth, False)
    predictions = _ordered(candidates, True)
    result = dict(duration=duration, **_coverage(combined, duration))
    for label, rows in (("all", predictions), ("visible", [r for r in predictions if r["level"] < 2])):
        stats = {}
        for kind, spans in masks.items():
            actual = [r for r in human if r["kind"] == kind]
            detected = [r for r in rows if r["kind"] == kind]
            t, excluded_t = _partition(actual, duration, spans)
            c, excluded_c = _partition(detected, duration, spans)
            coverage = _coverage(spans, duration)
            stats[kind] = dict(**coverage, **_solve(t, c, coverage["valid_ms"]),
                               excluded_truth=excluded_t, excluded_candidates=excluded_c,
                               count=len(detected), **_playback(detected, duration))
        result[label] = dict(count=len(rows), types=stats, **_playback(rows, duration))
    return result


def main():
    from scripts.tools import acoustic_blind as blind
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["synthetic","history","manifest","prepare","seal","predict","evaluate"])
    parser.add_argument("input", nargs="?", type=Path)
    parser.add_argument("--root",type=Path)
    parser.add_argument("--registry",type=Path)
    parser.add_argument("--registry-digest")
    parser.add_argument("--plan")
    parser.add_argument("--truth")
    parser.add_argument("--predictions")
    args = parser.parse_args()
    if args.mode == "synthetic":
        result = synthetic()
    elif args.mode == "history":
        result = history(args.input or Path("results/mvc2-p0-evidence"))
    elif args.mode == "manifest" and args.input:
        result = manifest(blind.read(args.input))
    elif args.mode == "prepare" and args.input and args.root and args.registry and args.registry_digest:
        result = dict(plan=blind.prepare(args.root,blind.read(args.input),
                                         blind.verify(args.registry,args.registry_digest)))
    elif args.mode == "seal" and args.root and args.plan:
        result = dict(truth=blind.seal(args.root,args.plan))
    elif args.mode == "predict" and args.root and args.truth:
        result = dict(predictions=blind.predict(args.root,args.truth))
    elif args.mode == "evaluate" and args.root and args.truth and args.predictions:
        result = blind.evaluate_frozen(args.root,args.truth,args.predictions)
    else:
        parser.error("Missing input, root or separately recorded digest")
    print(json.dumps(dict(seed=SEED, version=VERSION, presets=PRESETS, point_ms=POINT_MS,
                          min_iou=MIN_IOU, result=result),ensure_ascii=False,allow_nan=False,indent=2))


if __name__ == "__main__":
    main()
