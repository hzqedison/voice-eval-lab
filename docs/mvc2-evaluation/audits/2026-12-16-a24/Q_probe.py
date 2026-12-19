"""Q: run with python -B from the repo. Only synthetic records in temp storage."""
import os
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "NUMBA_NUM_THREADS"):
    os.environ[key] = "1"


def reject(fn):
    try:
        fn()
    except ValueError as error:
        print("rejected", error)
        return
    raise AssertionError("unexpected success")


def real(tmp):
    import psutil
    from vc_eval.workbench.dry import DryRuns
    from vc_eval.workbench.listening.service import Listening
    from vc_eval.workbench.rendering import audio_check, check_output
    from vc_eval.workbench.listening.analysis import decode

    run, job = "a"*32, "b"*32
    home = tmp / "work"
    folder = home / "dry" / job
    folder.mkdir(parents=True)
    wav, mp3 = folder / "dry.wav", folder / "output.mp3"
    rate = 48000
    t = np.arange(rate*120) / rate
    phase = 2*np.pi*220*t + 12*np.sin(2*np.pi*0.37*t)
    x = ((.32 + .12*np.sin(4.1*t) + .07*np.sin(1.37*t)) *
         (np.sin(phase) + .21*np.sin(2*phase))).astype("float32")
    del t, phase
    sf.write(wav, x, rate, subtype="PCM_16")
    sf.write(mp3, x*.9, rate, format="MP3", subtype="MPEG_LAYER_III")
    extra = tmp / "extra.wav"
    sf.write(extra, np.append(x, 0), rate, subtype="PCM_16")
    del x
    reject(lambda: decode(extra.read_bytes(), False))
    a, b = wav.read_bytes(), mp3.read_bytes()
    row = dict(run=run, job=job, dry_sha=digest(a), output_sha=digest(b))
    secs = audio_check(a)
    length = check_output(b, secs, digest(a), digest(a))
    for i, data in enumerate((a, b)):
        samples, sr = decode(data, bool(i))
        print("audio", len(data), sr, samples.shape, digest(data))
        assert samples.shape == (120*sr, 1)
        del samples
    assert secs == length == 120
    del a, b
    report = encode(dict(row, seconds=secs, length=length, metrics={}, analysis="Q"))
    with closing(Store(home, tmp)) as db:
        dry = DryRuns(db, None, None)
        with db.conn as c:
            c.execute("INSERT INTO dry_runs VALUES(?,?,?,?)", (run,"Q",0,encode(dict(scene="singing"))))
            c.execute("INSERT INTO dry_jobs(id,run,state,result) VALUES(?,?,?,?)", (job,run,"done",report))
        with closing(Listening(dry)) as owner:
            q = owner.acoustic
            print("versions", sys.version.split()[0], q.cache.dependencies, q.cache.event_version)
            proc = psutil.Process()
            before = proc.memory_info()
            start, cpu = time.perf_counter(), time.process_time()
            ticket = q.request(dict(row, op="start", events=True))
            while True:
                status = q.request(dict(row, op="status", **ticket))
                if status["state"] not in q.active:
                    break
                time.sleep(.05)
            print(status, "wall/cpu",time.perf_counter()-start,time.process_time()-cpu,
                  "rss/peak_before/peak_after", before.rss, before.peak_wset, proc.memory_info().peak_wset)
            print("disk", {p.name:p.stat().st_size for p in home.glob("workbench.sqlite*")})
            entries = db.query("SELECT part,size,length(cast(payload as blob)) AS n FROM acoustic_cache")
            print("cache", [(v["part"],v["size"]) for v in entries], sum(v["size"] for v in entries))
            assert all(v["size"] == v["n"] for v in entries)
            view = q.request(dict(row, op="lookup", events=True))
            print("full", view["missing"], len(view["review"]["events"]), view["review"]["coverage"])
            print([(k,v["duration"],len(v["level"]),len(v["pitch"])) for k,v in view["tracks"].items()])
            tail = q.request(dict(row, op="lookup", start=119999,end=120000))
            print("tail",tail["tracks"])
            reject(lambda: q.request(dict(row, op="lookup", end=120001)))
            assert status["state"] == "done" and not view["missing"]
            for k, v in view["tracks"].items():
                assert len(v["level"]) == len(v["pitch"]) == 6000
                assert tail["tracks"][k]["start"] == 119980
                assert tail["tracks"][k]["level"] == v["level"][-1:]
    with closing(Store(home, tmp)) as db, closing(Listening(DryRuns(db,None,None))) as owner:
        again = owner.acoustic.request(dict(row, op="lookup", events=True))
        print("reopen", again == view)
        assert again == view


def payload(n, part="dry"):
    frame = dict(track=part, pad="界")
    frame["pad"] += "x"*(n-len(encode(frame).encode()))
    assert len(encode(frame).encode()) == n
    return frame


def limits(tmp):
    from vc_eval.workbench.listening.events import clips
    with closing(Store(tmp/"limits", tmp)) as db:
        cache = Cache(db)
        assert cache.budget == 67108864
        for part, cap in [("dry",524288), ("events",524288), ("profile-output",4194304)]:
            for n in (cap-1, cap):
                cache.put(part, payload(n,part))
                assert cache.read(part) == payload(n,part)
            reject(lambda: cache.put(part, payload(cap+1,part)))
            assert cache.read(part) == payload(cap,part)
            print(part, cap, "old intact")
        # At the detector boundary only. No second encoded pair or Jobs run.
        block = np.zeros((1920,1), dtype="float32")
        block[:8] = 1
        hits = clips(np.tile(block, (3000,1)), 48000)
        frame = dict(track="events", events=hits)
        print("clip fixture",len(hits),len(encode(frame).encode()))
        reject(lambda: cache.put("events", frame))
        assert cache.read("events") == payload(524288,"events")

    with closing(Store(tmp/"small", tmp)) as db:
        cache = Cache(db)
        cache.budget //= 1024
        def total():
            return db.query("SELECT sum(size) AS n FROM acoustic_cache")[0]["n"]
        # Scale the item sizes too. 126 ordinary + 2 ordinary = 64 KiB.
        for i in range(128):
            cache.put(str(i),payload(512))
        assert total() == 65536
        time.sleep(.03)
        assert cache.read("0") == payload(512)
        cache.put("next",payload(512))
        assert cache.read("1") is None and cache.read("0") and total() == 65536
        cache.put("1",payload(512))
        assert cache.read("1") and cache.read("2") is None
        cache.put("profile",payload(4096,"profile-dry"))
        missing = [i for i in range(128) if cache.read(str(i)) is None]
        print("LRU",total(),missing)
        assert missing == list(range(2,11)) and total() == 65536


if __name__ == "__main__":
    with TemporaryDirectory(prefix="Q_") as directory:
        root = Path(directory)
        os.environ["NUMBA_CACHE_DIR"] = str(root/"numba")
        os.environ["MPLCONFIGDIR"] = str(root/"mpl")
        import numpy as np
        import soundfile as sf
        from vc_eval.workbench.store import Store, digest, encode
        from vc_eval.workbench.listening.acoustic_jobs import Cache
        real(root)
        limits(root)
    print("PASS", not root.exists())
