"""Offline reviewer A. Synthetic waveforms, feature vectors and in-memory DB only."""
import sys, io, sqlite3, subprocess, threading, time, json, hashlib
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
from contextlib import ExitStack
from collections import Counter
sys.dont_write_bytecode = True
root = Path(__file__).resolve().parents[4]
assert Path.cwd().resolve() == root
sys.path.insert(0, str(root))
def git(*args):
    return subprocess.check_output(["git", *args])
base = "e0713e1"
def fingerprint():
    pathspec = ["--", ".", ":(exclude)docs/mvc2-evaluation/audits"]
    changed = git("diff","--name-only","-z",base,*pathspec).split(b"\0")[:-1]
    other = git("ls-files","-o","--exclude-standard","-z",*pathspec).split(b"\0")[:-1]
    h = hashlib.sha256()
    for name in sorted(changed + other + [b"docs/mvc2-evaluation/audits/2026-12-16-a24/scope.md"]):
        f = Path(name.decode())
        h.update(name+b"\0"+(hashlib.sha256(f.read_bytes()).digest() if f.exists() else b"-"))
    print("HEAD",git("rev-parse","HEAD").decode().strip(),len(changed),len(other),h.hexdigest())
fingerprint()
if "--hash" in sys.argv:
    sys.exit()
import numpy as np
import soundfile as sf
from vc_eval.workbench.listening import events as e, acoustic as a, acoustic_jobs as j
from vc_eval.workbench.listening.acoustic_params import resolve, DEFAULT, PRESETS
from vc_eval.workbench import dry
from vc_eval.workbench.store import encode, digest
from vc_eval import metrics_sing_pitch as m, diagnostics_ai as d, voice_diagnostics as vd
from scripts.tools import acoustic_calibration as cal

def compact(rows):
    return [(r["kind"],r["start"],r["end"],r.get("origin"),r["level"]) for r in rows]
def full(ms):
    return dict(offset=0,segments=[[[0,0],[ms,ms]]])
# Interference affects shift and stability before the local veto.
x = np.full(500,200.)
for semis in [0,7]:
    y = x.copy()
    y[:400] *= 2**(semis/12)
    rows,c = e.intonation(x,y,full(10000),interference=[dict(start=0,end=8000)])
    print("backing", semis,c,compact(rows),[r["evidence"]["deviation"] for r in rows])
for width in [11,12]:
    y = x.copy()
    y[100:100+width] = 100.
    for error in [0,99]:
        s = dict(metrics=dict(sing_timeline=dict(schema=1,windows=[dict(start=2,end=3,rmse_st=error)])))
        rows,c = e.intonation(x,y,full(10000),s)
        print("window",width,error,compact(rows),rows[0]["evidence"])
y = x.copy()
y[93:119] = 165
y[100:112] = 100
print("shoulders",compact(e.intonation(x,y,full(10000))[0]))
for dur in [200,220]:
    for cp,hn in [(None,None),(0.,0.),(0.,30.),(30.,30.)]:
        r = dict(e.event("rough",100,100+dur,"probe"),origin="unknown")
        ctx = dict(voiced=7,frames=dur//20,swing_db=8,weak_start=False)
        if cp is not None:
            ctx.update(cpps_db=cp,hnr_db=hn)
        e.rank_rough(r,ctx)
        print("clarity",dur,cp,hn,r["level"])
# Profiles at function boundary only.
def prof(strength=.08,period=.8):
    p = {k:np.full(40,v) for k,v in dict(tonal=.2,period=period,modulation=.1,
        valid=True,rms=.1,rough=0.,hiss=0.,buzz=0.,frequency=4200.).items()}
    p["rough"][15:21] = strength
    return p
for val,period in [(0,.8),(.03,.8),(.08,.8),(.08,.99),(.12,.8)]:
    ori, out = prof(val,period),prof()
    r = dict(e.candidates(out,kinds=["rough"])[0],origin="unknown")
    kept = e.compare_texture(r,out,ori,[300,420])
    print("source",val,period,len(e.candidates(ori,kinds=["rough"])),kept,r["origin"],r["level"])
for ratio in [.5,1.,2.]:
    r = dict(e.event("rough",300,420,"probe"),origin="unknown")
    e.classify(r,[300,420],.08,.06,.02,ratio)
    print("contrast",ratio,r["origin"],r["level"])
for high in [3.,4.,6.]:
    notes = e.high_notes([200]*25+[265]*12+[200]*25,high)
    print("notes",high,[bool(e.preceding(notes,t)) for t in (699,700,1740,1741)])
print("clip", [compact(e.clips(np.ones((n,1)),48000)) for n in (3,4)],
      "level",[compact(e.jumps([-30.]*4+[k]*4)) for k in (-18.01,-18.)])
for count in [None,50,51]:
    print("old",count,dry.timeline_summary(dict(clicks=[{}]*50,chunk_click_count=count))["clicks"]["coverage"])
for snap in [None,dict(schema=2),dict(schema=1,parts=dict(clicks=dict(coverage="unavailable",events=[])))]:
    saved = dict(analysis="old",metrics=dict(clicks=[dict(start=.1,end=.15)],acoustic=snap))
    print("schema",snap and snap["schema"],e.baseline(np.zeros(16000),saved,only_clicks=True))
for end in [1079,1081]:
    point = dict(kind="click",start=1000)
    det = dict(kind="click",start=end,end=end+50,level=0)
    print("point",end,cal.evaluate(5000,[point],[det],[])["visible"]["types"])
det = dict(kind="click",start=1000,end=1050,level=0)
print("unknown",cal.evaluate(5000,[dict(kind="click",start=1000)],[det],[(1049,1050)])["visible"])
# Compare old functions directly. No history/sample/fixture files.
t = np.arange(48000)/16000
src = (.15*np.sin(400*np.pi*t)*(.7+.3*np.sin(11*t))).astype("float32")
test = (.15*np.sin(500*np.pi*t)*(.7+.3*np.sin(11*t))).astype("float32")
for module,func,args,kwargs in [(m,"compute_singing_pitch_metrics",(test,src),dict(pitch_align_mode="auto")),
                                (d,"compute_vocal_clarity_profile",(src,),{}),
                                (vd,"compute_streaming_glitch_profile",(src,),{})]:
    filename = Path(module.__file__).relative_to(root).as_posix()
    namespace = dict(__package__="vc_eval",__name__="vc_eval.old")
    exec(compile(git("show",base+":"+filename),filename,"exec"),namespace)
    print("baseline",func,namespace[func](*args,**kwargs)==getattr(module,func)(*args,**kwargs))
with patch.object(d,"_cpps_frames",wraps=d._cpps_frames) as cp:
    print("cpps passes",e.local_clarity(src,800,980),cp.call_count)
# Synthetic 48k pair and real Jobs API. Stub only report/file identity and run data.
def audio(samples,fmt):
    b = io.BytesIO()
    sf.write(b,samples,48000,format=fmt)
    return b.getvalue()
rng = np.random.default_rng(31)
t = np.arange(6*48000)/48000
env = np.interp(t,np.arange(0,6.1,.1),10**rng.uniform(-1.8,-.6,61))
src = env*np.sin(400*np.pi*t)
out = src.copy()
out[72000:82000] += .04*np.sin(8220*np.pi*t[72000:82000])
out[120000] = .98
out[168000:175201:2400] += .9
pair = audio(src,"WAV"),audio(out,"MP3")
report,errors = dry.analyze(None,dict(pitch=True,dns=False),*pair)
print("dry",errors,list(report),len(report.get("sing_timeline",{}).get("windows",[])))
saved = dict(analysis="a",versions=dict(dsp="d1",pitch="p1"),metrics=report,length=6)
db = NS(conn=sqlite3.connect(":memory:",check_same_thread=False),lock=threading.RLock(),
        query=lambda *args:[dict(config=encode(dict(scene="singing")))])
owner = NS(db=db,pair=lambda row:pair,check_job=lambda row:json.loads(encode(saved)))
row = dict(run="r",job="j",dry_sha=digest(pair[0]),output_sha=digest(pair[1]))
jobs = j.Jobs(owner)
try:
    print("versions",jobs.cache.dependencies,sf.__libsndfile_version__,jobs.cache.version,jobs.cache.event_version)
    with ExitStack() as stack:
        calls = {mod.__name__.split(".")[-1]+"."+k:stack.enter_context(patch.object(mod,k,wraps=getattr(mod,k)))
                 for mod,k in [(a,"decode"),(e,"decode"),(j,"measure"),(e,"dual"),(m,"extract_singing_frames"),
                 (a,"texture"),(e,"compare_texture"),(e,"high_notes"),(e,"rough_context"),(vd,"compute_streaming_glitch_profile")]}
        def run(config):
            req = dict(row,config=config,events=True)
            for fn in calls.values():
                fn.reset_mock()
            before = db.conn.execute("select count(*) from acoustic_cache").fetchone()[0]
            token = jobs.request(dict(req,op="start"))["token"]
            for _ in range(3000):
                status = jobs.poll(row,token)
                if status["state"] not in jobs.active:
                    break
                time.sleep(.02)
            assert status["state"]=="done",status
            result = jobs.request(dict(req,op="lookup"))["review"]
            added = db.conn.execute("select part from acoustic_cache where rowid>? order by rowid",(before,)).fetchall()
            print("job",config,",".join(r[0] for r in added),{k:v.call_count for k,v in calls.items() if v.call_count})
            return result
        first = run({})
        print("full",first["coverage"],compact(first["events"]))
        for k,v in dict(click=4,hf=.75,period=.95,duration=80,high=3,contrast=.75).items():
            run(dict(overrides={k:v}))
        for p in ["sensitive","conservative","balanced"]:
            result = run(dict(preset=p))
            print(p,Counter(r["kind"] for r in result["events"]))
        print("restored",first==result)
        saved["versions"]["pitch"]="p2"
        run({})
finally:
    jobs.close()
    db.conn.close()

# Positive and negative signal cases for A2 (supplied pitch/constant alignment).
t = np.arange(32000)/16000
def tone(f):
    return .15*np.sin(2*np.pi*f*t)
def plus(f):
    z = tone(200)
    z[11200:19200] += .30*tone(f)[11200:19200]
    return z
pitch=[200.]*100
for f in [650,700]:
    z=plus(f)
    p=a.texture(z,pitch)
    print("tone",f,round(p["rough"][48],4),round(p["period"][48],4),compact(e.candidates(p)))
print("pair",compact(e.textures(plus(650),plus(700),pitch,pitch,full(2000))))
print("no support",compact(e.textures(plus(650),plus(700),pitch,pitch,dict(segments=[]))))
for kind in ["hiss","buzz","rough"]:
    p=prof(0.)
    p[kind][15:21]=dict(hiss=.05,buzz=.02,rough=.08)[kind]
    print("preset",kind,{name:len(e.candidates(p,v,[kind])) for name,v in PRESETS.items()})
print("low bass",compact(e.backing(tone(55))))
# Exercise actual risk masks on constructed feature vectors. No claim re alignment accuracy.
from vc_eval.ai_judge import risk
for k in ["breath","tail_burst","extra_voicing","rebound"]:
    source = np.tile([-40.,-30.,.1],(150,1))
    output = source.copy()
    if k in ["tail_burst","rebound"]:
        output[48:55] = [-5.,-20.,.9]
    output[60:66]=[-10.,-2.,.1] if k in ["breath","tail_burst"] else [-10.,-20.,.9]
    for shared in [False,True]:
        with patch.object(risk,"_features",side_effect=[output if shared else source,output]):
            hits,later = risk._events(None,None,0)
        print("risk",k,shared,[r["kind"] for r in hits],[r["kind"] for r in later])
# Front-end pure functions, no server. Expose the closure's queue in memory only.
js = """
const fs=require('fs'),read=k=>fs.readFileSync('vc_eval/workbench/static/'+k+'.js','utf8')
const Timeline=require('./vc_eval/workbench/static/timeline.js')
const {Queue,issue}=new Function('Timeline',read('listening').replace('return { open };','return { open, Queue, issue };')+';return ListeningUI')(Timeline)
const j={result:{metrics:{pitch_glitch_count:3}}}
console.log('legacy',issue(j))
Queue.prototype.evidence.call({},j,{events:[{level:2}],coverage:{dual:'complete'}},false)
console.log('ref',issue(j))
const rows=[5000,7500,10000].map((start,i)=>({id:String(i),level:[0,2,1][i],start,track:'output'}))
for (const all of [false,true]) console.log('group',all,Timeline.groupEvents(rows,16000,2000,all,'').map(g=>[g.a,g.b]))
"""
subprocess.run(["node","-e",js],check=True)
fingerprint()

# Inspect how far the roughness counterexample travels without injecting pitch.
def real_pitch(z):
    fr=m.extract_singing_frames(z)
    return [round(float(440*2**((v-69)/12)),2) if ok else None for v,ok in zip(fr["midi"][:100],fr["voiced"][:100])]
p0,p1=real_pitch(plus(650)),real_pitch(plus(700))
print("measured pitch",p0[48],p1[48],compact(e.textures(plus(650),plus(700),p0,p1,full(2000))))
print("speech",compact(e.baseline(np.r_[tone(200),tone(460)],{},singing=False)[0]))
print("song",compact(e.baseline(np.r_[tone(200),tone(460)],{},singing=True)[0]))
# Partial or differently versioned snapshots.
for part in [dict(schema=1,parts={}),dict(schema=2,clarity=dict(windows=[dict(start=0,end=1,mid_hnr=88)]))]:
    try:
        print("partial",e.baseline(np.zeros(16000),dict(metrics=dict(acoustic=part)),only_clicks=True))
    except KeyError as err:
        print("partial",type(err).__name__,str(err))
# Only change validity in the supplied output profile.
for valid in [True,False]:
    q=prof()
    q["valid"][16]=valid
    row0=dict(e.candidates(q,kinds=["rough"])[0],origin="unknown")
    e.compare_texture(row0,q,prof(0.),[300,420])
    print("missing",valid,row0["origin"],row0["level"])
print("cal",cal.evaluate(6000,[],first["events"],[])["visible"])
fingerprint()

# End-to-end attempt for the backing veto. No patched acoustic functions.
def encoded(z,fmt):
    b=io.BytesIO()
    sf.write(b,z.astype("float32"),48000,format=fmt)
    return b.getvalue()
def trial(f,bass):
    t = np.arange(480000)/48000
    env = 10**np.interp(t,np.arange(101)*.1,np.random.default_rng(302).uniform(-1.75,-.48,101))
    x = env*np.sin(2*np.pi*f*t)
    y = np.where(t<8,env*(np.sin(2*np.pi*f*2**(7/12)*t)+bass*np.sin(2*np.pi*55*t)),x)
    pair = encoded(x,"WAV"),encoded(y,"MP3")
    curves = {k:a.measure(z,k) for k,z in zip(("dry","output"),pair)}
    result = e.analyse(pair,curves,{},True)
    print("trial",f,bass,result["coverage"],[(r["kind"],r["start"],r["end"],r["level"],r["evidence"].get("deviation")) for r in result["events"] if r["kind"] in ["backing","intonation"]])
trial(220,.33)
trial(300,.34)
trial(160,.33)
def rough_trial():
    t=np.arange(6*48000)/48000
    env=10**np.interp(t,np.arange(61)*.1,np.random.default_rng(302).uniform(-1.75,-.48,61))
    region=(t>=2.9)&(t<=4.5)
    env[region]=.11*(1+.38*np.sin(55*t[region])+.17*np.cos(24*t[region]))
    def mix(freq):
        return env*(np.sin(2*np.pi*200*t)+.30*((t>3.0)&(t<4.4))*np.sin(2*np.pi*freq*t))
    for f in [1280,2680,2670]:
        pair=encoded(mix(f-30),"WAV"),encoded(mix(f),"MP3")
        curves = {k:a.measure(z,k) for k,z in zip(("dry","output"),pair)}
        result = e.analyse(pair,curves,{},True)
        from scipy.signal import resample_poly
        both=[]
        for i,name in enumerate(("dry","output")):
            samples,rate=a.decode(pair[i],bool(i))
            prof=a.texture(resample_poly(samples.mean(axis=1),1,3),curves[name]["pitch"])
            both.append((curves[name]["pitch"][160],round(prof["period"][160],3),round(prof["rough"][160],3),len(e.candidates(prof,kinds=["rough"]))))
        print("rough_trial",f,both,result["coverage"]["dual"],[(r["start"],r["end"],r["origin"],r["level"]) for r in result["events"] if r["kind"]=="rough"])
rough_trial()
fingerprint()
