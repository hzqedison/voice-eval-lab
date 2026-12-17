"""I: run at repository root, no listener. All DB/audio writes are temporary."""
import os, sys, tempfile, time, logging, threading, hashlib, subprocess
from pathlib import Path
from unittest.mock import patch, Mock
from contextlib import contextmanager
from types import SimpleNamespace

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]


def fingerprint():
    paths = [".", ":(exclude)docs/mvc2-evaluation/audits/**"]
    def names(*args):
        return subprocess.check_output(["git", *args, "-z", "--", *paths]).split(b"\0")[:-1]
    files = sorted(set(names("diff", "--name-only", "e0713e1") +
                       names("ls-files", "-o", "--exclude-standard")))
    h = hashlib.sha256()
    for name in files:
        p = ROOT / name.decode()
        h.update(name + b"\0" + (hashlib.sha256(p.read_bytes()).digest() if p.is_file() else b"-"))
    print("tree", len(files), h.hexdigest())


@contextmanager
def hold(obj, attr, number=1):
    # Run the original function, pause immediately before return to the real worker.
    original = getattr(obj, attr)
    entered, release = threading.Event(), threading.Event()
    n = 0
    def f(*args, **kwargs):
        nonlocal n
        result = original(*args, **kwargs)
        n += 1
        if n == number:
            entered.set()
            if not release.wait(90):
                raise TimeoutError(attr)
        return result
    def wait():
        if not entered.wait(90):
            raise TimeoutError(attr)
    with patch.object(obj, attr, f):
        try:
            yield wait, release.set
        finally:
            release.set()


def run(root):
    from test_listening import Store, Listening, DryRuns, seed, encode
    from vc_eval.workbench.listening import acoustic_jobs as aj, events
    from vc_eval.workbench.listening.acoustic_params import resolve
    (root / "input").mkdir()
    db = Store(root/"db", root/"input")
    dry = DryRuns(db, Mock(), SimpleNamespace(identity={"code":"I2"}), agy="")
    a,b = seed(dry, count=2)
    c = seed(dry, seconds=2)[0]
    with db.conn as sql:
        sql.execute("UPDATE dry_jobs SET spec=? WHERE id=?", (encode({"source_sha":"0"*64}), a["job"]))
    s = Listening(dry)
    q = s.acoustic
    cache = q.cache
    print("deps", cache.dependencies)
    def req(row, op, **kwargs):
        return q.request(dict(row, op=op, **kwargs))
    def start(row, op="start", **kw):
        return req(row,op,events=True,**kw)["token"]
    def wait(row,tok):
        deadline = time.monotonic()+90
        while time.monotonic()<deadline:
            r = req(row,"status",token=tok)
            if r["state"] not in q.active:
                return r["state"],r["finished"],r["errors"]
            time.sleep(.01)
        raise TimeoutError()
    def get(row, **kw):
        return req(row,"lookup",events=True,**kw)
    def key(row):
        return q.context(row,resolve({}))[0]
    def outcome(fn):
        try:
            return fn()
        except Exception as exc:
            return type(exc).__name__
    def edit(statement,*params):
        with db.lock, db.conn as sql:
            sql.execute(statement, params)
    def index():
        return len(q.request(dict(op="index",run=a["run"],items=[a,b]))["items"])
    try:
        print("cold",get(a)["missing"])
        with hold(aj,"measure") as (entered, release), patch.object(events,"analyse",wraps=events.analyse) as ev:
            t = start(a)
            entered()
            u,v = start(b),start(a)
            print("wrong token",outcome(lambda:req(b,"cancel",token=t)),
                  "cancel",req(a,"cancel",token=t)["state"])
            release()
            print("peers",wait(b,u),wait(a,v),"analysis calls",ev.call_count)
        print("warm",get(a)["missing"],"index",index())
        for preset in ("conservative","sensitive","balanced"):
            print(preset,get(b,config=dict(preset=preset))["missing"])
        print("override",get(b,config={"overrides":{"click":10}})["missing"])
        path = dry.home / b["job"] / "output.mp3"
        original = path.read_bytes()
        path.write_bytes(b"bad")
        print("replaced",outcome(lambda:get(b)),index(),get(a)["missing"])
        path.write_bytes(original)

        # Old event key is shared with B. Re-evaluate A between computation and publication.
        old = key(a)
        edit("DELETE FROM acoustic_cache WHERE key=?",old)
        with hold(events,"analyse") as (entered,release):
            t=start(a)
            entered()
            dry.retry(a["run"])
            print("pending poll",outcome(lambda:req(a,"status",token=t)))
            assert dry.tick()
            print("refreshed",s.check_job(a).get("versions"),key(a)!=old)
            release()
            print("publish",wait(a,t),"A missing",get(a)["missing"],"B missing",get(b)["missing"])
        print("retry A",wait(a,start(a,"retry")),get(a)["missing"])

        # Real cold events, one failing sub-detector. No simulated queue or cache.
        with patch.object(events,"backing",wraps=events.backing) as count:
            with patch.object(events,"textures",side_effect=RuntimeError("I injected failure")):
                print("textures fault",wait(c,start(c)),get(c)["missing"],"review coverage",get(c)["review"]["coverage"])
            print("retry C",wait(c,start(c,"retry")),"backing calls",count.call_count)
        bad = key(b)
        edit("UPDATE acoustic_cache SET payload='{}' WHERE key=?",bad)
        print("bad checksum",get(b)["missing"],wait(b,start(b,"retry")))
        edit("UPDATE acoustic_cache SET payload=CAST(X'FF' AS TEXT) WHERE key=?",bad)
        print("bad text","A",get(a)["missing"],"B",outcome(lambda:get(b)), "index",outcome(index),
              "retry",wait(b,start(b,"retry")), "again",outcome(lambda:get(b)))
        edit("DELETE FROM acoustic_cache WHERE key=?",bad)
        print("delete bad",wait(b,start(b,"retry")),index())

        # Last subscriber leaves during publication verification, after the need check.
        edit("DELETE FROM acoustic_cache WHERE key=?",bad)
        with hold(s,"pair",4) as (entered,release):
            t=start(b)
            entered()
            print("last",req(b,"cancel",token=t)["state"])
            release()
            wait(a,start(a))  # single-worker fence
            print("after cancel",get(b)["missing"])
        edit("DELETE FROM acoustic_cache WHERE key=?",bad)
        with hold(events,"analyse") as (entered,release):
            t=start(b)
            entered()
            print("earlier",req(b,"cancel",token=t)["state"])
            release()
            wait(a,start(a))
            print("earlier missing",get(b)["missing"])
        wait(b,start(b))
        # Force a coherent but misfiled record. Not an observed natural write.
        fields = "part,version,checksum,payload,size"
        edit(f"UPDATE acoustic_cache SET ({fields})=(SELECT {fields} FROM acoustic_cache WHERE key=?) WHERE key=?",
             key(c),bad)
        print("misfiled durations",get(b)["tracks"]["output"]["duration"],get(b)["review"]["duration"],
              get(b)["missing"])
        edit("DELETE FROM acoustic_cache WHERE key=?",bad)

        # Direct decoded-input boundary, not a claim about what MP3 will preserve.
        import numpy as np
        for seconds in (60,120):
            samples = np.zeros((48000*seconds,1),dtype="float32")
            samples.reshape(-1,1920)[:,0:4]=1.
            hits = events.clips(samples,48000)
            del samples
            payload = dict(track="events",events=hits)
            print("clip bound",seconds,len(hits),len(encode(payload).encode()),
                  outcome(lambda:cache.put("isolated",payload)))
        print("B metrics",s.check_job(b)["metrics"])
        with hold(events,"analyse") as (entered,release):
            t=start(b)
            entered()
            closer=threading.Thread(target=s.close)
            closer.start()
            with q.cv:
                assert q.cv.wait_for(lambda:q.closed, timeout=5)
            print("closing",closer.is_alive(),outcome(lambda:start(a)))
            release()
            closer.join(10)
            print("closed",closer.is_alive(),cache.read(bad) is None)
    finally:
        s.close()
        print("worker alive",q.worker.is_alive())
        db.close()


if __name__ == "__main__":
    fingerprint()
    logging.disable(logging.WARNING)
    with tempfile.TemporaryDirectory() as tmp:
        for key in ("NUMBA_CACHE_DIR","MPLCONFIGDIR","XDG_CACHE_HOME"):
            os.environ[key] = tmp
        for key in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"):
            os.environ[key] = "1"
        run(Path(tmp))
    fingerprint()
