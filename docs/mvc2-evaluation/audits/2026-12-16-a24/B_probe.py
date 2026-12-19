"""B audit. Run from repository root. All audio is synthetic, in memory."""
from pathlib import Path
from hashlib import sha256
import subprocess, sys, io
sys.path.insert(0, str(Path.cwd()))
def git(*args):
    return subprocess.check_output(["git", *args]).decode().splitlines()
files = sorted(set(git("diff","--name-only","e0713e1","--",".",":!docs/mvc2-evaluation/audits")
                   +git("ls-files","-o","--exclude-standard","--",".",":!docs/mvc2-evaluation/audits")
                   +["docs/mvc2-evaluation/audits/2026-12-16-a24/scope.md"]))
assert all(Path(p).suffix in {".md",".yaml",".py",".js",".cjs",".css",".html"} for p in files)
print("tree",len(files),sha256(b"".join(p.encode()+b"\0"+sha256(Path(p).read_bytes()).digest() for p in files)).hexdigest())
import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt, resample_poly
from vc_eval.workbench.listening import events as E, acoustic as A, acoustic_params as P
from vc_eval import voice_diagnostics as V, metrics_sing_pitch as S
from vc_eval.ai_judge import risk as R
from scripts.tools import acoustic_calibration as C
t = np.arange(48000)/16000
tone = lambda f: np.sin(2*np.pi*f*t)
x = .15*tone(200)+.035*tone(400)
mid = (t>=1.2)&(t<1.6)
f = [200]*150
full = dict(offset=0,segments=[[[0,0],[3000,3000]]])
def brief(rows):
    return [(r["kind"],r["start"],r["end"],r["level"],r.get("origin","-")) for r in rows]
def encode(z,fmt="WAV",sr=48000):
    b=io.BytesIO()
    sf.write(b,resample_poly(z,sr//100,160),sr,format=fmt)
    return b.getvalue()
def testpair(a,b,detail=False):
    pair=encode(a),encode(b,"MP3")
    tracks={k:A.measure(z,k) for k,z in zip(("dry","output"),pair)}
    ans=E.analyse(pair,tracks,{},True)
    print("pair",ans["coverage"],brief(ans["events"]))
    if detail:
        for r in ans["events"]:
            if r["kind"] in ("rough","buzz","crackle","intonation"): print(r)
    return tracks
rng=np.random.default_rng(42)
noise=rng.standard_normal(len(t))
for n in (1500,1663,1664):
    fr=S.extract_singing_frames(.05*noise[:n])
    print("noise",n,fr["nacf"].round(2),fr["voiced"].sum())
for freq in (200,201,250,440,500,501):
    z=.15*tone(freq)
    fr=S.extract_singing_frames(z)
    m=A.measure(encode(z),"dry")
    print("steady",freq,fr["voiced"].sum(),sum(bool(h) for h in m["pitch"]),E.high_notes(m["pitch"])[:1])
for freq in (0,50,1000,3000,4000,4040,4050,4100,7390,7420):
    z=x+.055*mid*tone(freq)
    q=A.texture(z,f)
    print("line",freq,round(q["buzz"][70],4),brief(E.textures(x,z,f,f,full)))
for freq in (200,300):
    for amp in (0,.04):
        z=.15*tone(freq)+.05*tone(freq*2)+amp*tone(freq*10)
        print("harmonics",freq,amp,V.compute_metallic_vocoder_profile(z),brief(E.candidates(A.texture(z,[freq]*150))))
am=(1+.65*tone(65))*.14*tone(400)
print("AM",V.compute_metallic_vocoder_profile(am),brief(E.candidates(A.texture(am,[400]*150))))
print("bass",E.backing(.2*tone(80)))
for length in (11,12):
    a=np.full(150,200.)
    b=a.copy()
    b[55:55+length]*=2
    print("pitch",length,E.intonation(a,b,full))
for n in (112,113,114,115,116):
    b=np.full(150,200.)
    b[2:n+2]*=2**(4/12)
    print("key",n,E.intonation([200]*150,b,full))
# no broadband component, all partials follow a single instantaneous frequency
env=np.interp(t,np.arange(0,3.1,.1),rng.uniform(.015,.21,31))
def vocal(rate=0,depth=0):
    hz=200*2**(depth*mid*np.sin(2*np.pi*rate*t)/12)
    phi=np.cumsum(hz)*2*np.pi/16000
    return env*(np.sin(phi)+.5*np.sin(2*phi)+.45*np.sin(6*phi)+.32*np.sin(9*phi))
for d in (0,1,2,3):
    print("FM",d)
    testpair(vocal(),vocal(5,d),d==2)

def band(lo,hi):
    n=sosfilt(butter(4,[lo,hi],btype="bandpass",fs=16000,output="sos"),noise)
    return n/n.std()
r,h=band(500,2750),band(3400,6750)
for label,component in (("line",.022*tone(4100)),("noise",.018*r),("air",.018*h)):
    a=x+component*mid
    b=x*(1-.72*mid)+component*mid
    print("unchanged",label,E.textures(a,b,f,f,full))
for d in (0,1,2,3,4):
    print("FM raw",d)
    for rate in (5,8,10):
        z=vocal(rate,d)
        Hz=S.extract_singing_frames(z)
        freq=np.where(Hz["voiced"],440*2**((Hz["midi"]-69)/12),np.nan)[:150]
        q=A.texture(z,freq)
        print(rate,brief(E.candidates(q)),np.round([np.median(q[k][62:79]) for k in ("rough","period","modulation")],3))
# pure harmonic, lower first partial only
a=env*(tone(200)+.8*tone(400)+.45*tone(800))
b=env*((1-.96*mid)*tone(200)+.8*tone(400)+.45*tone(800))
print("odd")
testpair(a,b,True)
print("delayed edges")
a=env*tone(200)
a[[20160,20960,21760,22560]]+=.76
for delay in (0,64,72,80):
    b=np.pad(a,(delay,0))[:len(a)]
    print(delay,brief(E.textures(a,b,f,f,full)))
    if delay==72:testpair(a,b,True)
# risk masks, constant-period source with an inter-phrase soft floor
for gap in (30,210):
    base=x.copy()
    base[(t>=1.2-gap/1000)&(t<1.9)]=.001*noise[(t>=1.2-gap/1000)&(t<1.9)]
    for label,add in (("hf",.035*h),("hf_slow",.035*h*np.clip((t-1.14)/.3,0,1)),("tone",.05*tone(4300)),("vowel",.04*tone(220))):
        gate=mid if label!="hf_slow" else (t>=1.14)&(t<1.6)
        for shared in (0,1):
            b=base+gate*add
            ev,de=R._events(b if shared else base,b,0)
            print("risk",gap,label,shared,[(q["kind"],q["start"],q["end"],q.get("screen")) for q in ev+de])
# controlled decision boundaries
for rate in (44100,48000):
    for n in (3,4):
        z=np.zeros((rate,2))
        z[100:100+n,0]=.999
        print("clip",rate,n,brief(E.clips(z,rate)))
for step in (11.99,12):
    print("jump",step,brief(E.jumps([-40]*4+[-40+step]*4)))
print("speech",V.compute_pitch_and_formant_profile(np.where(mid,tone(400),tone(200))*.1)[1])
for width in (9,10,15):
    notes=E.high_notes([180]*50+[240]*width+[180]*50)
    print("notes",width,notes,[bool(E.preceding(notes,v)) for v in (1199,1200,2200,2201)])
for key,params in list(P.PRESETS.items())+[(k,P.resolve({"overrides":{k:v}})["values"]) for k,v in dict(click=16,hf=2,period=.6,high=12,duration=400,contrast=2).items()]:
    z=x+(.046*r+.045*h+.038*tone(4100))*((t>=1.2)&(t<1.5))
    z[8300]+=.6
    print("settings",key,len(C.clicks(z,params)),brief(E.textures(x,z,f,f,full,params)),len(E.high_notes([180]*50+[240]*12+[180]*50,params["high"])))
for times in ([16000],[16000,18560]):
    z=x.copy()
    z[times]+=.8
    rows=C.clicks(z,P.DEFAULT)
    print("click",brief(rows),C.evaluate(3000,[dict(kind="click",start=1000,end=None)],rows,[])["all"])
for k in (10,11):
    row=E.event("rough",500,500+20*k,"B")
    row["origin"]="unknown"
    E.rank_rough(row,dict(voiced=0,frames=k,swing_db=18))
    print("weak",k,brief([row]))

print("FM8")
testpair(vocal(),vocal(8,2),True)
print("odd-long")
gate=(t>=.96)&(t<1.86)
a=env*(tone(200)+.8*tone(400)+.45*tone(800))
b=env*((1-.96*gate)*tone(200)+.8*tone(400)+.45*tone(800))
testpair(a,b,True)
print("fixed noise")
for comp in (r,h):
    a=(env+.07)*tone(200)
    testpair(a+.021*comp*mid,a*(1-.72*mid)+.021*comp*mid,True)
print("line in pause")
for gap in (90,210):
    a=(.2+env*3)*x
    q=(t>=1.2-gap/1000)&(t<1.9)
    a[q]=.002*noise[q]
    for amp in (.012,.025):
        b=a+amp*mid*tone(4300)
        print(gap,amp,[(e["kind"],e.get("screen")) for e in R._events(a,b,0)[0]])
        testpair(a,b)
print("boundary controls")
for c in (.5,1,2):
    a=x+.036*r*mid
    b=x+.052*r*mid
    print("contrast",c,brief(E.textures(a,b,f,f,full,dict(P.DEFAULT,contrast=c))))
for c in (4,9.5,16):
    a=x+.009*h
    a[16000]+=.42
    print("ratio",c,C.clicks(a,dict(click=c)))
for val in (0,.035,.065,.09):
    print("dryrough",val,brief(E.textures(x+val*r*mid,x+.055*r*mid,f,f,full)))
for freq in (200,400,500,800):
    print("clarity",freq,E.local_clarity(.1*tone(freq),1200,1600))
for z in (noise[:1500],noise[:1663],noise[:1664]):
    print("short-wav",len(z),A.measure(encode(.05*z),"dry")["pitch"])
print("end")
print("tight")
env=np.where((t>=1.1)&(t<1.7),.155,env)
testpair(vocal(),vocal(8,2),True)
for gap in (90,210):
    a=(.2+env*3)*x
    q=(t>=1.2-gap/1000)&(t<1.9)
    a[q]=.006*noise[q]
    for amp in (.022,.035):
        b=a+amp*mid*tone(4300)
        print("pause",gap,amp)
        testpair(a,b)
# Does backing set a key although it vetoes the alert?
a=np.full(160,200.)
b=a.copy()
b[:100]*=2
print("key-contaminated",E.intonation(a,b,dict(offset=0,segments=[[[0,0],[3200,3200]]]),interference=[dict(start=0,end=2000)]))
print("cross-gap",C.evaluate(3000,[dict(kind="click",start=1000,end=None)],[E.event("click",1070,1120,"B")],[[1010,1060]])["all"])
print("opposite",A.measure(encode(np.stack((x,-x),axis=1)),"dry")["level"][50],sum(bool(v) for v in A.measure(encode(np.stack((x,-x),axis=1)),"dry")["pitch"]))
print("probe finished")
print("last controls")
# preserve timing landmarks, keep the intermediate phrase audible on both sides
env=np.interp(t,np.arange(0,3.1,.1),[.02,.21,.03,.12,.17,.05,.11,.08,.19,.025,.05,.14,.21,.13,.19,.14,.20,.12,.08,.11,.03,.17,.07,.21,.1,.05,.19,.1,.06,.12,.03])
testpair(vocal(),vocal(8,2),True)
for amp in (.021,.03):
    a=env*tone(200)
    testpair(a+amp*r*mid,a*(1-.60*mid)+amp*r*mid,True)
for amp in (.016,.022):
    a=env*tone(200)
    q=(t>=.99)&(t<1.9)
    a[q]=.008*noise[q]*(env[q]/.15)
    b=a+amp*mid*tone(4300)*env/.15
    print("risk-through",R._events(a,b,0)[0])
    testpair(a,b)
print("done")
