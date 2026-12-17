"""From the repository root, run with -B. No service, file-backed DB or feature cache."""
import hashlib
import json
from math import gcd
import os
from pathlib import Path
import sqlite3
import struct
import sys
from importlib.metadata import version
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, os.curdir)
os.environ.pop("LIBROSA_CACHE_DIR", None)


def readonly(event, args):
    if (event == "open" and args[2] & (os.O_CREAT | os.O_WRONLY | os.O_RDWR | os.O_TRUNC)) or event in (
        "os.mkdir", "os.remove", "os.rename", "socket.connect", "socket.getaddrinfo", "subprocess.Popen"
    ):
        raise PermissionError(event)


sys.addaudithook(readonly)
from numba.core.caching import NullCache
from numba.np.ufunc import wrappers
from numba.core.dispatcher import Dispatcher
from numba.np.ufunc.ufuncbuilder import UFuncDispatcher
wrappers.GufWrapperCache = lambda **kwargs: NullCache()
Dispatcher.enable_caching = UFuncDispatcher.enable_caching = lambda self: None
import numpy as np
from scipy.signal import resample_poly
from vc_eval import metrics_sing_pitch as core
from vc_eval.workbench.listening import acoustic, events, acoustic_params

ROOT = Path("results/a24-reuse")
TRACKS = ("dry", "output")
WINDOWS = [(640, 4760), (56160, 65320), (62740, 66860), (66900, 71020)]
PARAMS = acoustic_params.resolve({"preset": "balanced"})["values"]


def records(image):
    # Use a private in-memory copy in rollback format. Never open the source via SQLite.
    db = sqlite3.connect(":memory:")
    db.deserialize(image[:18] + b"\x01\x01" + image[20:])
    db.execute("PRAGMA query_only=ON")
    rows = db.execute("SELECT j.result, r.config FROM dry_jobs j JOIN dry_runs r ON r.id=j.run "
                      "WHERE j.state='done' ORDER BY j.id").fetchall()
    db.close()
    return rows


def pairs():
    path, = ROOT.rglob("*.sqlite")
    data = bytearray(path.read_bytes())
    rows = records(data)
    # Check the report and scene are identical after overlaying this copy's committed WAL pages.
    wal = path.with_suffix(".sqlite-wal").read_bytes()
    size = int.from_bytes(wal[8:12], "big")
    assert size == 4096
    pages = []
    for i in range(32, len(wal)-size-23, size+24):
        if wal[i+8:i+16] != wal[16:24]:
            break
        page, count = struct.unpack_from(">II", wal, i)
        pages.append((page, i))
        if count:
            for p, j in pages:
                data[(p-1)*size:p*size] = wal[j+24:j+24+size]
            del data[count*size:]
            pages.clear()
    assert records(data) == rows and len(rows) == 3
    audio = {}
    for ext in ("*.wav", "*.mp3"):
        for f in ROOT.rglob(ext):
            buf = f.read_bytes()
            audio[hashlib.sha256(buf).hexdigest()] = buf
    assert len(audio) == 6
    for saved, cfg in sorted([(json.loads(r), json.loads(c)) for r, c in rows],
                             key=lambda t: t[0]["output_sha"]):
        assert cfg["scene"] == "singing"
        keys = [saved[t+"_sha"] for t in TRACKS]
        yield saved, tuple(audio.pop(k) for k in keys)
    assert not audio


def cut(frames):
    r = frames["rms"]
    return max(np.percentile(r, 15), .06*np.percentile(r, 80), .002)


def compare(buf, track, focus):
    # Observe the exact production inputs, then join only their non-overlapping cores.
    parts, local = [], []
    extract = core.extract_singing_frames

    def observe(x):
        k = len(parts)
        left = 10 if k else 0
        parts.append(x[left*320:(left+500)*320])
        f = extract(x)
        local.append((left, f))
        return f

    with patch.object(core, "extract_singing_frames", observe):
        chunk = acoustic.measure(buf, track)
    x, rate = acoustic.decode(buf, track == "output")
    d = gcd(rate, 16000)
    mono = resample_poly(x.mean(axis=1), 16000//d, rate//d)
    np.testing.assert_array_equal(mono, np.concatenate(parts))
    full = extract(mono)
    n = len(chunk["pitch"])
    whole = [None]*n
    for i in np.flatnonzero(full["voiced"][:n]):
        if chunk["level"][i] is not None:
            whole[i] = round(float(440*2**((full["midi"][i]-69)/12)), 2)
    local_voiced = np.zeros(n, dtype=bool)
    for k, (left, f) in enumerate(local):
        a = slice(500*k, min(n, 500*k+500))
        b = slice(left, left + a.stop-a.start)
        for key in ("rms", "nacf"):
            np.testing.assert_array_equal(f[key][b], full[key][a])
        # For every frame voiced on either side, check both RMS predicates explain the masks.
        v, w = f["voiced"][b], full["voiced"][a]
        local_voiced[a] = v
        either = v | w
        assert np.array_equal(v, either & (f["rms"][b] > cut(f)))
        assert np.array_equal(w, either & (full["rms"][a] > cut(full)))
    x, y = (np.asarray(p, float) for p in (chunk["pitch"], whole))
    u, v = np.isfinite(x), np.isfinite(y)
    both = u & v
    delta = u ^ v
    assert np.array_equal(delta, local_voiced ^ full["voiced"][:n])
    t = np.arange(n)*20
    print(track, "n C W onlyC onlyW joint diffHz", n, u.sum(), v.sum(), (u & ~v).sum(),
          (v & ~u).sum(), both.sum(), (x[both] != y[both]).sum())
    if focus:
        print("cut50 60 70 whole", [round(float(cut(f)), 7) for _, f in local[5:]], round(float(cut(full)), 7))
        print("native +/-200 ms", t[delta & (t >= 59800) & (t < 60200)].tolist())
        if track == "dry":
            print("dry xor projected at -40", [int((delta & (t >= a-40) & (t < b-40)).sum()) for a,b in WINDOWS])
        if track == "output":
            print("onset RMS", [(i, round(float(full["rms"][i//20]), 7)) for i in (68900, 68920)])
            for a, b in WINDOWS:
                r = (t >= a) & (t < b)
                print(a, "n C W xor", r.sum(), (r & u).sum(), (r & v).sum(), (r & delta).sum(),
                      "changed ms", t[r & delta].tolist())
    return chunk, dict(chunk, pitch=whole)


def analyse(saved, pair, tracks):
    raw = []
    candidates = events.candidates

    def observe(*args):
        rows = candidates(*args)
        raw.extend((r["start"], r["end"]) for r in rows if r["kind"] == "rough")
        return rows

    with patch.object(events, "candidates", observe):
        result = events.analyse(pair, tracks, saved, True, PARAMS)
    rough = [r for r in result["events"] if r["kind"] == "rough"]
    print("offset dual raw", result["offset"], result["coverage"]["dual"], raw)
    print("rough", [(r["start"], r["end"], r["level"], r["origin"]) for r in rough])
    return raw, rough


def main():
    print(sys.version.split()[0], {p: version(p) for p in ("numpy", "scipy", "librosa", "numba", "soundfile")}, PARAMS)
    found = 0
    for saved, pair in pairs():
        focus = saved["output_sha"].startswith("4584f52e")
        found += focus
        if focus:
            assert saved["dry_sha"].startswith("c21791f1")
        print("SHA OK", saved["dry_sha"][:8], saved["output_sha"][:8])
        curves = {t: compare(buf, t, focus) for t, buf in zip(TRACKS, pair)}
        c, w = [analyse(saved, pair, {t: curves[t][i] for t in TRACKS}) for i in (0, 1)]
        print("same raw / complete rough", c[0] == w[0], c[1] == w[1])
        if c[0] == w[0]:
            for r, s in zip(c[1], w[1]):
                if r != s:
                    print("diff", r["start"], [k for k in r if r[k] != s[k]],
                          sorted(k for k in set(r["evidence"]) | set(s["evidence"])
                                 if r["evidence"].get(k) != s["evidence"].get(k)))
                    if r["high"] != s["high"]:
                        print("high", r["high"], s["high"])
        if focus:
            for label, (_, rows) in zip(("C", "W"), (c, w)):
                for a, b in WINDOWS:
                    hits = [r for r in rows if r["start"] < b and r["end"] > a]
                    print(label, a, "all visible", len(hits), sum(r["level"] < 2 for r in hits))
                for r in rows:
                    ev = r["evidence"]
                    print(label, r["start"], {k: ev.get(k) for k in (
                        "voiced", "frames", "swing_db", "weak_start", "weak_transition", "cpps_db", "hnr_db")})
    assert found == 1


if __name__ == "__main__":
    main()
