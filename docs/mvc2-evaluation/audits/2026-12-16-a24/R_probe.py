"""R: offline crackle attribution probe. Run with -B. No audio files or cache DB."""
import hashlib
import subprocess
from functools import lru_cache
from importlib.metadata import version
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from vc_eval.workbench.listening import events as E, acoustic as A
from vc_eval.workbench.listening.acoustic_params import PRESETS, resolve

def synth(gap, keep=(0,1,2,3)):
    t = np.arange(64000)/16000
    env = np.interp(t,np.arange(51)*.08,np.random.default_rng(24).uniform(-40,-20,51))
    x = 10**(env/20)*np.sin(2*np.pi*150*t)
    idx = np.array([1650,1650+gap,1710,1710+gap])*16
    x[idx[list(keep)]] += .85
    return x

def encode(x,fmt):
    buf=io.BytesIO()
    kw = dict(subtype="PCM_16") if fmt=="WAV" else dict(compression_level=0.)
    sf.write(buf,resample_poly(x,3,1),48000,format=fmt,**kw)
    return buf.getvalue()

def fingerprint():
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT)
    scope = ("--", ".", ":(exclude)docs/mvc2-evaluation/audits")
    changed = git("diff", "--name-only", "-z", "e0713e1", *scope)
    other = git("ls-files", "--others", "--exclude-standard", "-z", *scope)
    names = sorted(set((changed+other).split(b"\0"))-{b""})
    sha = hashlib.sha256()
    for name in names:
        path = ROOT / name.decode()
        sha.update(name+b"\0"+(hashlib.sha256(path.read_bytes()).digest() if path.exists() else b"-"))
    print("HEAD",git("rev-parse","HEAD").decode().strip(),"files",len(names),"sha256",sha.hexdigest())
    print(sys.version.split()[0],[(k,version(k)) for k in ("numpy","scipy","soundfile","librosa")],
          "libsndfile",sf.__libsndfile_version__)

def nearest(t, p):
    last = -1
    result = []
    for a in t:
        valid = [j for j in range(last+1,len(p)) if abs(a-p[j]) <= 64]
        if valid:
            last = min(valid,key=lambda j:abs(a-p[j]))
        result.append(last if valid else None)
    return tuple(result)

def best(t,p):
    # Exhaust skip-left / skip-right / pair. Maximise count, then minimise L1.
    @lru_cache(None)
    def solve(i,j):
        if i == len(t):
            return ()
        paths = [(None,)+solve(i+1,j)]
        if j < len(p):
            paths.append(solve(i,j+1))
            if abs(t[i]-p[j]) <= 64:
                paths.append((j,)+solve(i+1,j+1))
        def cost(s):
            return s.count(None), sum(abs(t[i+k]-p[q]) for k,q in enumerate(s) if q is not None)
        return min(paths,key=cost)
    return solve(0,0)

def show(s):
    return "".join("-" if j is None else str(j+1) for j in s)

def verdict(row):
    return (row["origin"],row["level"],row["confidence"],row["evidence"].get("dry_strength"),
            row["evidence"].get("contrast"))

def inspect_match(call):
    # Observe the production function's actual target vector and zero padding.
    captures = []
    def observe(frame,what,value):
        if what=="return" and frame.f_code is E.compare_texture.__code__:
            loc = frame.f_locals
            if "matched" in loc:
                captures.append(loc.copy())
    previous = sys.getprofile()
    sys.setprofile(observe)
    try:
        result=call()
    finally:
        sys.setprofile(previous)
    if not captures:
        return result,None
    u,=captures
    t,p = u["targets"],u["dry"]["pulses"]
    g,b = nearest(t,p),best(t,p)
    def strengths(s):
        return [0. if j is None else float(u["dry"]["strength"][j]) for j in s]
    assert strengths(g)==u["matched"]
    ref=float(np.median(strengths(b)))
    row=E.event("crackle",u["row"]["start"],u["row"]["end"],"R")
    row["origin"]="unknown"
    kept=E.classify(row,u["pos"],u["current"],ref,u["current"]-ref,u["factor"])
    return result,(u,g,b,verdict(row) if kept else "suppressed")

def pure():
    for gap in [6,9]:
        p=np.array([1650,1650+gap,1710,1710+gap])*16
        dry=dict(pulses=p,strength=np.full(4,9.),rms=np.ones(200))
        lost=[]
        for d in range(-65,66):
            out=dict(pulses=p+d,strength=np.full(4,9.))
            pos=[int(out["pulses"][0]//16),int(out["pulses"][-1]//16+1)]
            row=E.event("crackle",*pos,"R")
            row["origin"]="unknown"
            _,(_,g,b,alt)=inspect_match(lambda:E.compare_texture(row,out,dry,pos))
            if abs(d)<=64:
                assert b==(0,1,2,3)
            if g.count(None)>b.count(None):
                lost.append(d)
            if abs(d) in (0,48,49,56,64,65):
                print("pure",gap,d,show(g),show(b),verdict(row),alt)
        print("lost",gap,lost)

def shift(x,d):
    z=np.roll(x,d)
    if d>0:
        z[:d]=0
    elif d<0:
        z[d:]=0
    return z

@lru_cache(None)
def track(kind,gap,n,d):
    x=shift(synth(gap,range(n)),d)
    data=encode(x,"MP3" if kind=="output" else "WAV")
    return data,A.measure(data,kind)

def audio(gap,d,n=4,m=4,preset="balanced",overrides=None):
    pair,curves=zip(track("dry",gap,n,0),track("output",gap,m,d))
    tracks=dict(zip(("dry","output"),curves))
    params=resolve(dict(preset=preset,overrides=overrides or {}))["values"]
    def run():
        return E.analyse(pair,tracks,{},False,params)
    result,info=inspect_match(run)
    rows=[r for r in result["events"] if r["kind"]=="crackle"]
    c=result["coverage"]
    assert result["offset"]==0 and c["dual"]=="complete" and c["mapped_ms"]==4000
    print("codec",gap,d,n,m,preset,params["contrast"],"offset/dual/ms",
          result["offset"],c["dual"],c["mapped_ms"],end=" ")
    if info is None:
        assert not rows and m==0
        print("no comparison",rows)
        return
    r,=rows
    u,g,b,alt=info
    assert verdict(r)==verdict(u["row"])
    assert len(u["targets"])==m and len(u["dry"]["pulses"])==n
    assert np.isclose(np.median(u["matched"]),u["original"])
    print(show(g),show(b),r["start"],r["end"],r["evidence"]["strength"],verdict(r),alt)
    if d==56 and gap==6 and preset=="balanced" and not overrides:
        print("target",u["targets"],"dry",u["dry"]["pulses"],"matched",u["matched"])

if __name__=="__main__":
    fingerprint()
    pure()
    for gap in (6,9):
        for delay in (0,-48,48,-56,56,-64,64,-49,49,-65,65):
            audio(gap,delay)
    for n,m in ((4,3),(3,4),(2,4),(0,4),(0,0)):
        audio(6,0,n,m)
    for preset in PRESETS:
        if preset!="balanced":
            audio(6,56,preset=preset)
    for factor in (.5,2.):
        audio(6,56,overrides={"contrast":factor})
    fingerprint()
