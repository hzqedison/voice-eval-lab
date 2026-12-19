"""Offline K audit. Run from repository root with -B. All media stay in memory."""
import hashlib
import io
from pathlib import Path
import subprocess
import sys

import librosa
import numpy as np
import scipy
import soundfile as sf
from scipy.signal import resample_poly

sys.path.insert(0, str(Path.cwd()))
from vc_eval.metrics_sing_pitch import extract_singing_frames
from vc_eval.workbench.listening import acoustic, events
from vc_eval.workbench.listening.analysis import decode


def fingerprint():
    def git(*args):
        return subprocess.check_output(["git", *args])
    pathspec = ("--", ".", ":(exclude)docs/mvc2-evaluation/audits/**")
    names = set(git("diff", "--name-only", "-z", "e0713e1", *pathspec).split(b"\0"))
    names.update(git("ls-files", "-z", "--others", "--exclude-standard", *pathspec).split(b"\0"))
    h = hashlib.sha256()
    for name in sorted(names - {b""}):
        p = Path(name.decode())
        h.update(name + b"\0" + (hashlib.sha256(p.read_bytes()).digest() if p.exists() else b"deleted"))
    print(git("rev-parse", "HEAD").decode().strip(), len(names)-1, h.hexdigest())
    print(sys.version.split()[0], np.__version__, scipy.__version__, librosa.__version__,
          sf.__version__, sf.__libsndfile_version__)


def measure(signal, track, rate=48000):
    data = io.BytesIO()
    sf.write(data, signal, rate, format="MP3" if track == "output" else "WAV",
             subtype="MPEG_LAYER_III" if track == "output" else "FLOAT")
    data = data.getvalue()
    curve = acoustic.measure(data, track)
    x, sr = decode(data, track == "output")
    mono = resample_poly(x.mean(axis=1), 16000, sr)
    full = extract_singing_frames(mono)
    level = curve["level"]
    n = len(level)
    reference = [None]*n
    for i in np.flatnonzero(full["voiced"][:n]):
        if level[i] is not None:
            reference[i] = round(float(440 * 2**((full["midi"][i]-69)/12)), 2)
    return data, curve, reference, mono, full


def stats(record, a, b):
    _, curve, ref, mono, full = record
    chunk = curve["pitch"]
    n = len(chunk)
    c, f = (np.asarray(p, float) for p in (chunk, ref))
    vc, vf = np.isfinite(c), np.isfinite(f)
    both = vc & vf
    print(curve["track"], "bins/raw/level-veto", n, len(full["rms"]),
          int(full["voiced"][:n].sum()-vf.sum()), "chunk-only/full-only/both/maxHz",
          sum(vc & ~vf), sum(vf & ~vc), sum(both), max(abs(c[both]-f[both]), default=None))
    sl = slice(a//20, (b+19)//20)
    print("  target ms", a, b, "C/F valid", sum(vc[sl]), sum(vf[sl]),
          "of", len(vc[sl]), "C/F high", *[[(r["start"], r["end"]) for r in events.high_notes(p)
                                            if r["end"] > a and r["start"] < b] for p in (chunk, ref)])

    def cut(r):
        return max(np.percentile(r, 15), .06*np.percentile(r, 80), .002)
    cuts = []
    unexplained = []
    whole_cut = cut(full["rms"])
    for i in range(0, n, 500):
        lo = max(0, i-10)
        block = extract_singing_frames(mono[lo*320:(i+510)*320])
        cuts_exact = cut(block["rms"])
        cuts.append(round(float(cuts_exact), 7))
        for j in range(i, min(n, i+500)):
            k = j-lo
            assert block["rms"][k] == full["rms"][j]
            assert np.isclose(block["nacf"][k], full["nacf"][j], atol=1e-12, rtol=0)
            if vc[j] != vf[j]:
                rms = full["rms"][j]
                if (vc[j], vf[j]) != (rms > cuts_exact, rms > whole_cut):
                    unexplained.append(j)
    print("  cut F/C", round(float(whole_cut), 7), cuts, "unexplained", unexplained)
    if a == 10000:
        print("  last C/F", chunk[-1], ref[-1])


def pair_case(pad=0, buzz=False, shared=False, early=False, end=10160):
    # Move silence from end to start. The source body stays sample-identical.
    t = np.arange(10800*48) / 48000
    env = np.repeat(np.random.default_rng(24).uniform(.12, .48, 270), 1920)
    for j in [6, 23, 64, 95, 120, 163, 180, 219]:
        env[j*1920:(j+2)*1920] = 0
    high = (t >= 9.68) & (t < end/1000)
    env[high] *= .15
    left, right = (9.76, 10.10) if early else (10.06, 10.32)
    line = .24 * np.sin(2*np.pi*4120*t) * ((t >= left) & (t < right))
    def make(out):
        hz = np.where(high & out, 500, 250)
        x = env * (np.sin(2*np.pi*hz*t) + (line if buzz and (out or shared) else 0))
        return np.pad(x, (pad*48, (2400-pad)*48))
    print("CASE pad/buzz/shared/early/end", pad, buzz, shared, early, end)
    dry = measure(make(False), "dry")
    out = measure(make(True), "output")
    for r in dry, out:
        stats(r, 9680+pad, end+pad)
    print("alignment", events.mapping(dry[3], out[3]))
    if not pad and not buzz and end == 10160:
        print("missing mapping", events.intonation(dry[2], out[2], {"segments": []}))
        print("missing dry F0", events.intonation([None]*len(dry[2]), out[2], events.mapping(dry[3], out[3])))
    # CC is production. FF replaces only both pitch arrays. Order is dry, output.
    for mode in (("CC", "FC", "CF", "FF") if early else ("CC", "FF")):
        tracks = {key: dict(r[1], pitch=r[2] if m=="F" else r[1]["pitch"])
                  for key, r, m in zip(("dry","output"), (dry,out), mode)}
        result = events.analyse((dry[0], out[0]), tracks, {}, True)
        print(mode, result["coverage"]["dual"], result["coverage"]["intonation"])
        for row in result["events"]:
            if row["kind"] in ("intonation","buzz","backing"):
                print(row)


def tails():
    for ms in (10000, 10001, 10020, 10021, 10180, 10400):
        x = .2*np.sin(2*np.pi*500*np.arange(ms*48)/48000)
        x[:3*48000] = 0
        print("TAIL", ms)
        stats(measure(x, "dry"), 10000, ms)
    print("TAIL 10400 plus 1200 ms of silence")
    stats(measure(np.pad(x, (0, 1200*48)), "dry"), 10000, 10400)
    for extra in (0, 1200):
        t = np.arange(10400*48)/48000
        x = np.where(t < 9.6, .3, .03)*np.sin(2*np.pi*500*t)
        print("APPEND silent ms", extra)
        stats(measure(np.pad(x, (0, extra*48)), "dry"), 10000, 10400)


if __name__ == "__main__":
    fingerprint()
    pair_case()
    pair_case(480)
    pair_case(buzz=True)
    pair_case(buzz=True, shared=True, early=True)
    pair_case(end=10200)
    tails()
    fingerprint()
