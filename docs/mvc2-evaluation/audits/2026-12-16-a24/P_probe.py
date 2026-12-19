"""P: offline Windows, python -B P_probe.py. All audio and DBs are temporary."""
import gc
import io
import logging
import os
from pathlib import Path
import sys
import tempfile
import time
from collections import Counter
from types import SimpleNamespace

root = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(root))


def signal(sec, dense):
    t = np.arange(48000 * sec) / 48000
    env = np.interp(t, np.arange(sec * 5 + 1) / 5,
                    np.random.default_rng(24).uniform(-38, -10, sec * 5 + 1))
    x = (10**(env/20) * np.sin(2*np.pi*220*t)).astype('float32')
    y = x.copy()
    if dense:
        # A deliberately overdriven synthetic output, never played.
        i = np.arange(len(y))
        y += .25*np.sin(2*np.pi*3810*t) * (i % 9600 < 6720)
        y[i % 1536 < 48] = 1.5
    def pack(a, fmt):
        buf = io.BytesIO()
        sf.write(buf, a, 48000, format=fmt)
        return buf.getvalue()
    pair = pack(x, 'WAV'), pack(y, 'MP3')
    assert audio_check(pair[0]) == check_output(pair[1], sec, digest(pair[0]), '') == sec
    return pair


def run(sec, dense, folder):
    pair = signal(sec, dense)
    row = dict(run="r", job="j", dry_sha=digest(pair[0]), output_sha=digest(pair[1]))
    db = Store(folder, Path.cwd() / 'source')
    db.conn.executescript("""CREATE TABLE dry_runs(id TEXT, config TEXT);
        INSERT INTO dry_runs VALUES('r','{"scene":"singing"}');""")
    owner = SimpleNamespace(db=db, pair=lambda _: pair, check_job=lambda _: dict(length=sec))
    jobs = Jobs(owner)
    def rss():
        return proc.memory_info().rss
    def disk():
        return sum(p.stat().st_size for p in folder.glob("workbench.sqlite*"))
    try:
        before = disk()
        print("input", sec, dense, *map(len, pair), "disk0", before)
        for op in ('start', 'retry'):
            gc.collect()
            base = peak = rss()
            t = time.perf_counter()
            token = jobs.request(dict(row, op=op, events=True))['token']
            while True:
                state = jobs.poll(row, token)
                peak = max(peak, rss())
                if state['state'] not in jobs.active:
                    break
                time.sleep(.005)
            elapsed = time.perf_counter() - t
            footprint = disk()
            sizes = db.conn.execute("SELECT part,sum(size) FROM acoustic_cache GROUP BY part").fetchall()
            print(op, round(elapsed, 3), 'RSS MiB start/peak/end',
                  *[round(k/2**20, 2) for k in (base, peak, rss())], state['state'],
                  state['finished'], state['errors'], 'disk', footprint, 'payload',
                  sum(dict(sizes).values()), dict(sizes))
            t = time.perf_counter()
            result = jobs.request(dict(row, op="lookup", events=True))
            print('lookup ms', round((time.perf_counter()-t)*1000, 2), result["missing"],
                  result["review"].get("preliminary", False),
                  Counter(r['kind'] for r in result["review"]["events"]))
            del result
            if state["state"] == "done":
                break
    finally:
        jobs.close()
        db.close()


if __name__ == '__main__':
    old = Path.cwd()
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            Path("source").mkdir()
            os.environ.update(NUMBA_CACHE_DIR=tmp, MPLCONFIGDIR=tmp, OPENBLAS_NUM_THREADS='1',
                              MKL_NUM_THREADS='1', OMP_NUM_THREADS='1', NUMBA_NUM_THREADS='1')
            import psutil
            import numpy as np
            import soundfile as sf
            from vc_eval.workbench.store import Store, digest, encode
            from vc_eval.workbench.rendering import audio_check, check_output
            from vc_eval.workbench.listening.acoustic_jobs import Jobs, Cache, measure
            proc = psutil.Process()
            print(sys.version.split()[0], np.__version__, sf.__version__, sf.__libsndfile_version__)
            # Instrument rejected writes only. Re-raise the production exception.
            put = Cache.put
            def trace(self, key, data):
                try:
                    return put(self, key, data)
                except ValueError:
                    print("rejected", data["track"], len(encode(data).encode()),
                          Counter(r["kind"] for r in data.get("events", [])))
                    raise
            Cache.put = trace
            # Suppress local paths in expected failure tracebacks.
            logging.basicConfig(level=logging.ERROR)
            from vc_eval.workbench.listening.events import event
            clips = [event("clip", i, i+1, "解码原始采样", evidence={"threshold": .999})
                     for i in range(0, 120000, 40)]
            print("static 120s clip list, bytes", len(encode(clips).encode()))
            del clips
            measure(signal(1, False)[0], "dry")  # warm YIN
            for index, (sec, dense) in enumerate(((8, False), (8, False), (60, False), (60, True))):
                run(sec, dense, Path(tmp) / f"db{index}")
        finally:
            os.chdir(old)

