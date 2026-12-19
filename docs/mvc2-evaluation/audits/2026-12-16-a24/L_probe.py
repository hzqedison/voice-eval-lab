"""Offline isolation audit. Run with python -B. All media and SQLite rows are synthetic, in memory."""
import contextlib
import copy
import hashlib
import io
import json
import logging
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import threading
import time
import types
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
os.environ.pop("LIBROSA_CACHE_DIR", None)
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["GIT_OPTIONAL_LOCKS"] = "0"
os.environ["GIT_NO_LAZY_FETCH"] = "1"
BASE = "e0713e116cbfdb7d3ef19642b65277cd4d8370c3"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def fingerprint():
    omit = ":(exclude)docs/mvc2-evaluation/audits"
    names = set()
    for cmd in (("diff", "--name-only", "-z", BASE), ("ls-files", "--others", "--exclude-standard", "-z")):
        names.update(git(*cmd, "--", ".", omit).split(b"\0"))
    names.discard(b"")
    h = hashlib.sha256()
    for name in sorted(names):
        path = ROOT / name.decode()
        h.update(name + b"\0" + (hashlib.sha256(path.read_bytes()).digest() if path.is_file() else b"-"))
    return len(names), h.hexdigest()


print("HEAD", git("rev-parse", "HEAD").decode().strip(), "delta", fingerprint(), flush=True)
from numba.core.caching import Cache as JitCache
JitCache.save_overload = lambda *a, **kw: None  # no JIT cache files
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
import yaml
from vc_eval import diagnostics_ai as da, voice_diagnostics as vd, metrics_sing_pitch as sp, scoring
from vc_eval.workbench import analysis, dry
from vc_eval.workbench.listening import events
from vc_eval.workbench.listening.service import Listening
from vc_eval.workbench.listening.acoustic_params import resolve
from vc_eval.workbench.store import Store, digest, encode

cfg = yaml.safe_load((ROOT / "config.yaml").read_bytes())
for file in ("config.yaml", "vc_eval/scoring.py", "vc_eval/audio_io.py"):
    assert git("show", BASE + ":" + file).replace(b"\r\n", b"\n") == (ROOT / file).read_bytes().replace(b"\r\n", b"\n")


@contextlib.contextmanager
def baseline():
    # Load the original modules in dependency order, including lazy imports in dry.analyze.
    with contextlib.ExitStack() as stack:
        for mod in (da, vd, sp, analysis, dry):
            name = mod.__name__
            file = name.replace(".", "/") + ".py"
            original = types.ModuleType(name)
            original.__package__, attr = name.rsplit(".", 1)
            original.__file__ = str(ROOT / file)
            stack.enter_context(patch.object(sys.modules[original.__package__], attr, original))
            sys.modules[name] = original
            stack.callback(sys.modules.__setitem__, name, mod)
            exec(compile(git("show", BASE + ":" + file), BASE[:7] + ":" + file, "exec"), vars(original))
        yield [sys.modules[m.__name__] for m in (da, vd, sp, analysis, dry)]


def audio(x, fmt):
    buf = io.BytesIO()
    sf.write(buf, x, 48000, format=fmt)
    return buf.getvalue()


def pair(amp):
    t = np.arange(48000*3)/48000
    x = amp*np.sin(2*np.pi*230*t)
    for i in range(1, 10):
        x[14400*i:14400*i+24] += np.sin(2*np.pi*6000*t[:24])*(i+.4)/40
    return audio(.4*np.sin(2*np.pi*230*t), "WAV"), audio(x.clip(-1, 1), "MP3")


def score(a, p, media, scene, reference=True):
    r, wav = a.measurements(media[1], False)
    ref, src = a.measurements(media[0], True)
    # Constant model outputs, no model inference. Exercise actual G1-G4 and penalty code.
    for item in (ref, r):
        item.raw_metrics.update(dns_ovr=3.8, dns_sig=3.9, dns_bak=4.)
    if scene == "singing":
        r.raw_metrics.update(p.compute_singing_pitch_metrics(wav, src, pitch_align_mode="auto"))
    settings = dict(cfg, runtime=dict(content_type=scene, language="zh"))
    scoring.compute_scores(ref, settings)
    scoring.compute_scores(r, settings, source_ref=ref if reference else None)
    return r.total_score, r.dim_scores, r.dsp["penalty_breakdown"], r.grade


def core():
    media = pair(1.6)
    u = np.arange(144000)/48000
    damaged = .20*np.sin(2*np.pi*np.where(u < 1.5,220.,310.)*u)
    damaged += np.random.default_rng(24).normal(0, .13, len(u))
    noisy = media[0], audio(damaged, "MP3")
    t = np.arange(48000)/16000
    src = .2*np.sin(2*np.pi*220*t) + .04*np.sin(2*np.pi*880*t)
    gap = src.copy()
    gap[8000:16000] = 0
    noise = np.random.default_rng(24).normal(0, .08, t.shape)
    pitch = [src, gap, src+noise, src*0, .2*np.sin(2*np.pi*220*2**(4/12)*t),
             np.where(t < 2, src, .2*np.sin(2*np.pi*110*t))]
    clips = pitch + [noise, src[:879], src[:880], src[:1039], src[:1040], src[:6399], src[:6400]]
    clips.append(analysis.waveform(media[1])[2])
    modes = ("octave_only", "auto", "semitone")
    scenes = ("speech", "singing")
    opts = dict(pitch=True, dns=False)
    with baseline() as (d, v, p, a, dr):
        assert a.compute_vocal_clarity_profile is d.compute_vocal_clarity_profile
        clarity = [d.compute_vocal_clarity_profile(x) for x in clips]
        clicks = [v.compute_streaming_glitch_profile(x) for x in clips]
        songs = [p.compute_singing_pitch_metrics(x, src, pitch_align_mode=m) for x in pitch for m in modes]
        scores = [score(a, p, media, scene) for scene in scenes]
        noisy_scores = [score(a, p, noisy, scene) for scene in scenes]
        solo = score(a, p, noisy, "speech", False)
        old, err = dr.analyze(None, opts, *media)
    for x, expected, spikes in zip(clips, clarity, clicks):
        assert da.compute_vocal_clarity_profile(x) == expected
        assert da.compute_vocal_clarity_profile(x, frame_evidence={}) == expected
        assert vd.compute_streaming_glitch_profile(x) == spikes
    assert songs == [sp.compute_singing_pitch_metrics(x, src, pitch_align_mode=m) for x in pitch for m in modes]
    assert scores == [score(analysis, sp, media, scene) for scene in scenes]
    assert noisy_scores == [score(analysis, sp, noisy, scene) for scene in scenes]
    assert solo == score(analysis, sp, noisy, "speech", False)
    print("noisy solo speech",solo[0],solo[2]["cpps_pen"],"CPPS dry/out",
          [analysis.measurements(b,i==0)[0].dsp.get("cpps_db") for i,b in enumerate(noisy)])
    print("exact clarity x2 / clicks", len(clips), "pitch", len(songs), "windows", sum(len(z[1]) for z in clarity))
    print("gap", clarity[1][0], "auto +4", songs[13]["sing_octave_shift_st"])
    for scene, (total, dims, pen, grade) in zip(scenes + scenes, scores + noisy_scores):
        print(scene, total, dims, grade, "click/CPPS/sing", *(pen[k] for k in ("click_pen", "cpps_pen", "sing_pen")))
    new, err2 = dry.analyze(None, opts, *media)
    assert not err and not err2 and old == {k:v for k,v in new.items() if k not in ("acoustic","sing_timeline")}
    assert new["acoustic"]["clarity"]["windows"] == clarity[-1][1]
    print("dry old keys", len(old), "new windows", len(new["acoustic"]["clarity"]["windows"]), len(new["sing_timeline"]["windows"]))
    with patch.object(analysis, "timeline_snapshot", side_effect=ValueError), logging_guard():
        fallback, errors = dry.analyze(None, opts, *media)
    assert errors == err and fallback == dict(old, sing_timeline=new["sing_timeline"])
    return media, old, new, scores


@contextlib.contextmanager
def logging_guard():
    before = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        yield
    finally:
        logging.disable(before)


def preprocess():
    for amp in (.8, 1.6):
        z = sf.read(io.BytesIO(pair(amp)[1]), dtype="float32")[0]
        for pre, post, fp64 in [(0,0,0),(1,0,0),(0,1,0),(1,1,0),(1,1,1)]:
            x = z.clip(-1,1) if pre else z
            x = resample_poly(x.astype(float) if fp64 else x, 1, 3).astype(np.float32)
            rows = vd.compute_streaming_glitch_profile(x.clip(-1,1) if post else x)[1]
            print("peak", round(float(z.max()),6), "pre/post/f64",pre,post,fp64, [r["start"] for r in rows])


def coverage():
    for n, count in [(None,3), (49,None), (50,None), (50,50), (50,51), (50,51.0)]:
        m = dict(chunk_click_count=count)
        if n is not None:
            m["clicks"] = [dict(start=.1, end=.2)]*n
        print("legacy",n,count,dry.timeline_summary(m)["clicks"]["coverage"])
    full = dict(offset=0, segments=[[[0,0],[3000,3000]]])
    x = np.full(150,300.)
    y = x.copy()
    y[100:115] = 150.
    for schema in (1,2):
        window = dict(start=1.5,end=2.5,rmse_st=0.)
        m = dict(sing_timeline=dict(schema=schema, mode="auto", windows=[window]))
        row = events.intonation(x,y,full,dict(metrics=m))[0][0]
        print("schema",schema,row["level"],row["evidence"])


def exercise(media, old, new, scores):
    db = Store.__new__(Store)
    db.lock = threading.RLock()
    db.conn = conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE dry_runs(id TEXT,config TEXT);
        CREATE TABLE dry_jobs(id TEXT,run TEXT,spec TEXT,state TEXT,result TEXT,error TEXT,ai TEXT);
        CREATE TABLE cache(key TEXT,result TEXT);
        INSERT INTO cache VALUES('original','unchanged');
    """)
    rid, jid = "a"*32, "b"*32
    config = dict(scene="singing", pitch=True, dns=False)
    hashes = dict(dry_sha=digest(media[0]),output_sha=digest(media[1]))
    ident = dict(run=rid,job=jid,**hashes)
    original = dict(**hashes, seconds=3.,length=3.,analysis="v0",metrics=old,versions=dict(dsp="v0",pitch="v0"))
    with conn:
        conn.execute("INSERT INTO dry_runs VALUES(?,?)",(rid,encode(config)))
        conn.execute("INSERT INTO dry_jobs VALUES(?,?,?,?,?,?,?)",
                     (jid,rid,encode(dict(source_sha="0"*64)),"done",encode(original),None,'{"value":4}'))
    runs = dry.DryRuns.__new__(dry.DryRuns)
    runs.db = db
    runs.analyzer = types.SimpleNamespace(identity=dict(code="v1"))

    def read(job, kind, sha):
        data = media[("dry","output").index(kind)]
        assert job == jid and digest(data) == sha
        return data

    runs.audio = read
    service = Listening(runs)
    q = service.acoustic

    def seed(doc, state="done"):
        with conn:
            conn.execute("UPDATE dry_jobs SET result=?,state=?", (encode(doc),state))

    def check(doc):
        assert db.query("SELECT result,ai FROM dry_jobs") == [dict(result=encode(doc),ai='{"value":4}')]
        assert db.query("SELECT * FROM cache") == [dict(key="original",result="unchanged")]

    def lookup(params):
        return q.request(dict(ident,op="lookup",events=True,config=params))

    def run(params, fail=False):
        token = q.request(dict(ident,op="start",events=True,config=params))["token"]
        deadline = time.monotonic()+90
        while True:
            status = q.request(dict(ident,op="status",token=token))
            if status["state"] not in q.active:
                break
            assert time.monotonic() < deadline
            time.sleep(.02)
        assert status["state"] == ("failed" if fail else "done"), status
        return lookup(params)["review"]

    def starts(review):
        return [(e["start"], e["source"]) for e in review["events"] if e["kind"] == "click"]

    try:
        print(sys.version.split()[0],q.cache.dependencies, "libsndfile", sf.__libsndfile_version__, "event",q.cache.event_version)
        print("preliminary", starts(lookup({})["review"]))
        with patch.object(scoring, "compute_scores", side_effect=AssertionError) as sc, \
                patch.object(analysis,"compute_scores",side_effect=AssertionError) as ac, \
                patch.object(dry, "analyze",side_effect=AssertionError) as dr, \
                patch.object(sp, "compute_singing_pitch_metrics",side_effect=AssertionError) as dtw, \
                patch.object(runs,"listen",side_effect=AssertionError) as ai:
            for params in ({},dict(preset="conservative"),dict(preset="sensitive"),dict(overrides=dict(click=2))):
                review = run(params)
                print(params, len(review["events"]), starts(review))
                check(original)
            with patch.object(events,"analyse",side_effect=AssertionError) as calc:
                assert not lookup({})["missing"]
                run({})
                calc.assert_not_called()
            manual = dict(overrides=dict(click=4,hf=.75,period=.95,high=3,duration=80,contrast=.75))
            equivalent = lookup(manual)
            print("manual sensitive",equivalent["missing"],equivalent["review"]["config"])
            assert equivalent["review"]["events"] == lookup(dict(preset="sensitive"))["review"]["events"]
            with logging_guard(), patch.object(events,"analyse",side_effect=ValueError("probe")):
                assert run(dict(overrides=dict(click=3)),True)["preliminary"]
            check(original)
            for fn in (sc,ac,dr,dtw,ai):
                fn.assert_not_called()
        saved = dict(original,metrics=new,versions=dict(dsp="v1",pitch="v1"))
        seed(saved)
        assert lookup({})["missing"] == ["events"]
        print("snapshot",starts(run({})))
        check(saved)
        for field in ("pitch","dsp"):
            seed(dict(saved, versions=dict(saved["versions"], **{field:"v2"})))
            assert lookup({})["missing"] == ["events"]
        changed = copy.deepcopy(saved)
        changed["metrics"]["sing_timeline"]["windows"][0]["score"] = -10
        seed(changed)
        assert lookup({})["missing"] == ["events"]
        with patch.object(q.cache, "event_version", "next"):
            seed(saved)
            assert lookup({})["missing"] == ["events"]
        assert not lookup({})["missing"]
        print("invalidation: pitch/dsp/window/algorithm OK")
        partial = dict(original,metrics={k:v for k,v in old.items() if not k.startswith("sing_")},versions=dict(dsp="v0"))
        seed(partial,"partial")
        runs.retry(rid)
        assert runs.tick()
        job = db.query("SELECT * FROM dry_jobs")[0]
        merged = json.loads(job["result"])
        assert job["state"] == "done" and merged["versions"] == dict(dsp="v0",pitch="v1")
        assert merged["metrics"] == dict(old,sing_timeline=new["sing_timeline"])
        print("explicit retry", merged["analysis"],merged["versions"],"snapshot", "acoustic" in merged["metrics"])
        check(merged)
        assert [score(analysis,sp,media,s) for s in ("speech","singing")] == scores
        print("post scores unchanged")
        # Compatibility stress cases, not asserted to come from e0713e1.
        future = dict(original, metrics=dict(old,acoustic={"schema":2}))
        seed(future)
        key = q.context(ident,resolve({}))[0]
        print("unknown schema A",starts(run({})))
        future2 = dict(original,metrics=dict(future["metrics"],clicks=[],chunk_click_count=0))
        seed(future2)
        view = lookup({})
        print("unknown schema B",q.context(ident,resolve({}))[0] == key,
              len(view["basic"]["clicks"]["events"]),starts(view["review"]))
        check(future2)
        broken = copy.deepcopy(saved)
        del broken["metrics"]["acoustic"]["parts"]["metallic"]
        seed(broken)
        try:
            events.baseline(analysis.waveform(media[1])[2],broken,singing=True)
        except KeyError as exc:
            print("partial schema1 baseline",type(exc).__name__,str(exc))
        with logging_guard():
            print("partial schema1 fallback",run({},True)["preliminary"])
        check(broken)
    finally:
        service.close()
        conn.close()


if __name__ == "__main__":
    inputs = core()
    preprocess()
    coverage()
    exercise(*inputs)
    print("finished",fingerprint())
