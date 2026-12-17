"""Reviewer C. Synthetic memory-only experiments. Run from repository root with -B."""
import hashlib
import io
import subprocess
import sys
from pathlib import Path
from copy import deepcopy
from importlib.metadata import version

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True


def fingerprint():
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT).decode().splitlines()
    # Whitelist project paths and never enumerate other reviewers' output.
    paths = [".", ":(exclude)docs/mvc2-evaluation/audits"]
    old = git("diff", "--name-only", "e0713e1", "--", *paths)
    new = git("ls-files", "--others", "--exclude-standard", "--", *paths)
    files = sorted(set(old + new))
    digest = hashlib.sha256()
    for f in files:
        p = ROOT / f
        assert p.suffix in (".py", ".md", ".js", ".cjs", ".css", ".html", ".yaml"), f
        digest.update(f.encode() + b"\0" + (hashlib.sha256(p.read_bytes()).digest() if p.exists() else b"-"))
    print("tree", git("rev-parse", "HEAD")[0], len(old), len(new), digest.hexdigest())
    print(sys.version.split()[0], *(version(k) for k in ("numpy", "scipy", "soundfile", "librosa")))


fingerprint()
if sys.argv[1:] == ["stamp"]:
    sys.exit()
import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt, resample_poly
from vc_eval.workbench.listening import acoustic as A, events as E, acoustic_params as P
from vc_eval import voice_diagnostics as V, metrics_sing_pitch as S
from vc_eval.ai_judge import risk
from scripts.tools import acoustic_calibration as K

T = np.arange(64000) / 16000
F = [200.] * 200
def sin(f):
    return np.sin(2*np.pi*f*T)
def gate(a=1600, b=2000):
    return (T >= a/1000) & (T < b/1000)
X = .15*sin(200) + .03*sin(400)
W = np.random.default_rng(240316).normal(size=T.size)
def band(a,b):
    z = sosfilt(butter(5,[a,b],btype="bandpass",fs=16000,output="sos"), W)
    return z/np.std(z)
M,H,B = band(600,2600),band(3700,6900),sin(4100)
FULL = dict(offset=0,segments=[[[0,0],[4000,4000]]])
EMPTY = dict(segments=[])
def cfg(**kw):
    return P.resolve(dict(overrides=kw))["values"]
def brief(rows):
    return " ".join(f"{r['kind']}@{r['start']}-{r['end']}:{r.get('origin','')}{r['level']}" +
                    ("/"+r['high']['track'] if r.get("high") else "") for r in rows) or "-"
def texture(y,x=X,fp=F,fx=F,align=FULL,params=P.DEFAULT):
    return E.textures(x,y,fx,fp,align,params)
def encode(z,fmt):
    buf = io.BytesIO()
    sf.write(buf,resample_poly(z,3,1,axis=0),48000,format=fmt)
    return buf.getvalue()
def chain(tag,x,y,sing=True):
    pair = encode(x,"WAV"),encode(y,"MP3")
    curves = {k:A.measure(z,k) for k,z in zip(("dry","output"),pair)}
    r = E.analyse(pair,curves,{},sing)
    print(tag,r["offset"],r["coverage"],brief(r["events"]))
    if tag in ("stereo","anti"):
        samples,_=A.decode(pair[1],True)
        print("channel peak; mono peak; level",np.max(abs(samples),axis=0),np.max(abs(samples.mean(axis=1))),
              curves["output"]["level"][82:92])
    if tag.startswith("overlay"):
        ref=deepcopy(curves["dry"]["pitch"])
        for row in r["events"]:
            if row["kind"]=="backing":
                ref[row["start"]//20:row["end"]//20]=[None]*((row["end"]-row["start"])//20)
            elif row["kind"]=="intonation":
                print("deviation",row["evidence"])
        masked=E.intonation(ref,curves["output"]["pitch"],dict(offset=0,segments=[[[0,0],[8000,8000]]]))
        print("exclude backing",masked[1],brief(masked[0]))
    for e in r["events"]:
        if "origin" in e:
            print("  ", e["kind"],e["evidence"],e["dry"],e["high"])
    return r
def impulses(x,ms,amp=.8):
    z = x.copy()
    z[np.rint(np.array(ms)*16).astype(int)] += amp
    return z
def delay(x,n):
    return np.roll(x,n) if not n else np.r_[np.zeros(n),x[:-n]]

def encoded():
    print("== encoded ==")
    env = np.interp(T,np.linspace(0,4,51),np.random.default_rng(12).uniform(.07,1,51))
    env[gate(1580,2040)] = .68
    z = X*env
    clicks = impulses(z,[1650,1710,1770,1830],.68)
    for n in (0,48,76,80,88,160):
        chain("shift_samples_"+str(n),clicks,delay(clicks,n))
    for kind,add in [("blank",0),("R",.052*M),("H",.05*H),("B",.045*B),
                     ("oct",(.15*sin(400)-X)*env)]:
        chain(kind,z,z+add*gate())
    pitch = np.where(gate(920,1580),360,200)
    v = .15*np.sin(np.cumsum(pitch)*np.pi/8000)*env
    chain("after",v,v+.055*B*gate(1640,2000))
    chain("shared_step",z*(1+5*gate()),z*(1+5*gate()))
    chain("anti",z,np.column_stack([clicks,-clicks]))
    chain("common_harm",z,z+.055*sin(4000)*gate())
    chain("single_line",z,z+.038*sin(1100)*gate())
    chain("mixed_lines",z+.056*B*gate(),z+(.056*B+.036*sin(4300))*gate())
    chain("solo_line",z,z+.036*sin(4300)*gate())
    chain("stereo",z,np.column_stack([clicks,clicks]))
if __name__=="__main__" and (len(sys.argv)==1 or "enc" in sys.argv):
    encoded()

def waves():
    print("== wave+oracle F0 ==")
    for tag,add in [("clean",0),("rough",.06*M),("hiss",.06*H),("buzz",.06*B),
                    ("offharmMid",.067*sin(1100)),("harm",.06*sin(4000)),
                    ("AM",X*.85*sin(72)),("lowBuzz",.06*sin(900)),
                    ("HF",.06*sin(7500)),("mixed",.06*M+.06*B+.06*H)]:
        y = X+add*gate()
        profile = A.texture(y,F)
        print(tag,brief(texture(y)), "R H B p mod",*[round(float(np.median(profile[k][83:97])),4)
                                                    for k in ("rough","hiss","buzz","period","modulation")])
    for kind,add in [("R",M),("H",H),("B",B)]:
        for a in (.025,.035,.045,.06):
            y=X+a*add*gate()
            print(kind,a,*(brief(texture(y,params=p)) for p in P.PRESETS.values()))
        for d in (40,60,80,100,119,120,121,140):
            print(kind,"width",d,brief(texture(X+.06*add*gate(1600,1600+d))))
        for gap in (0,10,20,40,60):
            print(kind,"gap",gap,brief(texture(X+.06*add*(gate(1600,1680)|gate(1680+gap,1760+gap)))))
        for a in (0,.04,.06,.09,.13):
            print(kind,"dry",a,brief(texture(X+.06*add*gate(),X+a*add*gate())))
        y=X+.06*add*gate()
        print(kind,"mask",brief(texture(y,fp=F[:90]+[None]+F[91:])),brief(texture(y,align=EMPTY)),
              brief(texture(y,align=dict(offset=0,segments=[[[0,0],[1550,1550]],[[1560,1560],[4000,4000]]]))))
    print("coexist",brief(texture(X+(.06*M+.06*B)*gate(),X+.06*M*gate())))
    print("hiss only",brief(texture(.06*H*gate(),fp=[None]*200)))
    for k in (0,1,2,3,4):
        print("pulses",k, brief(texture(impulses(X,[1600,1660,1720,1780]),impulses(X,[1600,1660,1720,1780][:k]))))
    for d in (4,5,10,99,100,101):
        print("spacing",d,brief(texture(impulses(X,[1600,1600+d,1600+2*d]))))
    for a in (.07,.15,.3,.6):
        print("edge amplitude",a,brief(texture(impulses(X,[1600,1660,1720],a),impulses(X,[1600,1660,1720],.15))))
    for f in (4100,4300):
        first = .085*sin(4100)*gate()
        second = .055*sin(f)*gate()
        print("twoLines",f, brief(texture(X+first+second,X+first)),brief(texture(X+second)))
    for slope in (0,180,300,400):
        chirp=np.sin(2*np.pi*(4050*T+slope*(T-1.6)**2/2))
        print("sweep",slope,brief(texture(X+.06*chirp*gate())))
    for v in (0,1,2,4,6,8):
        p=200+v*sin(5)
        phase=np.cumsum(p)*np.pi/8000
        z=sum(.16/k*np.sin(k*phase) for k in range(1,15))
        print("vibrato",v,brief(texture(z,fp=p[::320])))
    for hz in (100,125,200,220,250,440,500):
        z=.125*sin(hz)
        f=S.extract_singing_frames(z)
        print("pure",hz,int(sum(f["voiced"])),len(f["voiced"]),round(np.percentile(f["rms"],15),6),
              E.local_clarity(z,1600,2000))

def gates():
    print("== gates ==")
    for key,values in [("rough",[.05499,.055]),("rms",[.003,.00301]),("tonal",[.065,.06501]),
                       ("period",[.859,.86,.909,.91]),("modulation",[.05,.0501]),
                       ("hiss",[.04499,.045]),("buzz",[.01599,.016])]:
        for val in values:
            p=A.texture(X,F)
            for k,v in dict(period=.89,rough=.07,hiss=.05,buzz=.02,modulation=.051,frequency=4100).items():
                p[k][:]=v
            if key=="period": p["modulation"][:]=.05
            p[key][:]=val
            print(key,val,brief(E.candidates(p)))
    for kind in ("rough","hiss","buzz"):
        for gap in (0,1,2):
            p=A.texture(X,F)
            p[kind][:]=0
            p[kind][80:84]=p[kind][84+gap:88+gap]=.08
            p["period"][:]=.65
            p["frequency"][:]=4100
            print("maskGap",kind,gap,brief(E.candidates(p,kinds=[kind])))
    for step in (47,48,49):
        for top in (95,96):
            p=A.texture(X,F)
            p["buzz"][:]=.05
            p["frequency"][:]=4100+np.minimum(np.arange(200)*step,top)
            print("buzz delta",step,top,brief(E.candidates(p,kinds=["buzz"])))
    for kind in E.TEXTURE_MIN:
        for q in (.499,.5,.69,1.,1.45,1.451):
            r=E.event(kind,0,120,"test")
            r["origin"]="unknown"
            m=E.TEXTURE_MIN[kind]
            kept=E.classify(r,[0,120],m,q*m,(1-q)*m)
            print("ratio",kind,q,brief([r] if kept else []))
    for key,vals,y in [("period",[.6,.84,.91,.99],X+.04*M*gate()),
                       ("hf",[.5,1.,2.],X+.035*H*gate()),
                       ("hf",[.5,1.,2.],X+.03*B*gate()),
                       ("duration",[60,120,140,400],X+.06*M*gate(1600,1720)),
                       ("high",[2,4,6,12],X+.06*B*gate()),
                       ("contrast",[.5,1,1.5,2],X+.06*M*gate())]:
        for v in vals:
            x=X+.045*M*gate() if key=="contrast" else X
            pitch=F[:55]+[250.]*20+F[75:] if key=="high" else F
            print("manual",key,v,brief(texture(y,x,fp=pitch,params=cfg(**{key:v}))))
    for bad in (dict(period=.605),dict(click=float("inf")),dict(hf=float("nan")),
                dict(duration=121),dict(high=True),dict(contrast=3),dict(other=1)):
        try: cfg(**bad)
        except ValueError: print("rejected",bad)
        else: print("accepted",bad)
    for d in (9,10,14,15):
        for hz in (250,260,440):
            notes=E.high_notes(F[:50]+[None]+[hz]*d+[None]+F[52+d:])
            print("hole",hz,d,notes)
    note=E.high_notes(F[:50]+[260]*15+F[65:])
    print("preceding",note,[(i,bool(E.preceding(note,i))) for i in (1199,1200,1300,2300,2301)])
    print("constant440",E.high_notes([440]*200,12))
    high=F[:50]+[260]*15+F[65:]
    z=X+.06*B*gate()
    print("dryHigh",brief(texture(z,fx=high)),brief(texture(z,fx=high,align=EMPTY)),
          brief(texture(z,fx=high,fp=high,align=EMPTY)))
    for n in (26,27,101,102):
        f=[200]*n+[None]*100
        print("support",n,E.intonation(f,f,dict(offset=0,segments=[[[0,0],[4000,4000]]]))[1])
    for st in (-7,-6,2,5.99,6,6.01,7):
        for n in (7,8,11,12,13):
            g=F.copy()
            g[70:70+n]=[200*2**(st/12)]*n
            hits,info=E.intonation(F,g,FULL)
            print("st",st,n,brief(hits))
    g=F.copy()
    g[70:82]=[320]*12
    print("interference",brief(E.intonation(F,g,FULL,interference=[dict(start=1500,end=1501)])[0]),
          brief(E.intonation(F,g,dict(offset=0,segments=[[[0,0],[1510,1510]],[[1520,1520],[4000,4000]]]))[0]))
if __name__=="__main__" and (len(sys.argv)==1 or "waves" in sys.argv):
    waves()
    gates()

def core():
    print("== clarity ==")
    for length in (120,200,220):
        for voice,sw,weak in ((4,14.99,False),(4,15,False),(5,15,True),(6,15,False),(0,0,True)):
            n=length//20
            # "added" is a branch-control intervention, not necessarily reachable with missing F0.
            for origin in ("unknown","added"):
                levels=[]
                for extra in ({},{"hnr_db":30},{"cpps_db":0},{"cpps_db":4,"hnr_db":0},
                              {"cpps_db":24,"hnr_db":0},{"cpps_db":4,"hnr_db":33},
                              {"dry_cpps_db":5,"dry_hnr_db":2},{"report_mid_hnr":2}):
                    r=E.event("rough",1600,1600+length,"sample")
                    r.update(origin=origin,level=1 if origin=="unknown" else 0)
                    E.rank_rough(r,dict(voiced=voice,frames=n,swing_db=sw,weak_start=weak,**extra))
                    levels.append(r["level"])
                print("CP",length,voice,sw,weak,origin,*levels)
    for dur in (180,200,220):
        y=X+.06*M*gate(1600,1600+dur)
        for missing in (0,1,3,10):
            pitch=F.copy()
            pitch[80:80+missing]=[None]*missing
            for r in texture(y,fp=pitch):
                context=E.rough_context(X,y,dict(pitch=pitch,level=[-20]*200),r)
                E.rank_rough(r,context)
                print("realCP",dur,missing,brief([r]),context)
    print("== click level clip metallic pitch backing ==")
    for v in (2,4,9.5,12,16):
        print("click",v,*[brief(K.clicks(impulses(X+.006*H,[1601],a),cfg(click=v))) for a in (.1,.2,.3,.4,.6,.8)])
    for d in (1,2,3,4,5,6,8,10,20):
        y=X+.08*H*gate(1600,1600+d)
        print("click_H",d,brief(K.clicks(y,P.DEFAULT)))
    for n in (6399,6400):
        print("short",n,E.baseline(impulses(X,[200])[:n],{},only_clicks=True))
    for name,p in P.PRESETS.items():
        print("click preset",name,brief(K.clicks(impulses(X+.006*H,[1601],.3),p)))
    for a in (.99899,.999,1.0):
        for n in (1,3,4,5):
            z=np.zeros((48000,2))
            z[4800:4800+n,1]=a*(-1.)**np.arange(n)
            print("clip",a,n,brief(E.clips(z,48000)))
    for gap in (1440,1441):
        z=np.zeros((48000,2))
        z[4800:4804,0]=1
        z[4804+gap:4808+gap,1]=-1
        print("clip gap",gap,brief(E.clips(z,48000)))
    for a in (100,440,1000):
        print("sinClip",a,len(E.clips(np.sin(2*np.pi*a*np.arange(48000)/48000)[:,None],48000)))
    for jump in (11.99,12,12.01):
        print("level",jump,brief(E.jumps([-40]*4+[-40+jump]*4)))
    for floor in (-55,-54.99):
        print("floor",floor,brief(E.jumps([floor]*4+[floor+15]*4)))
    for d in (0,2,4,6,8,10,12,14,16,18,20):
        z=X*(1+5*(T>=(1600+d)/1000))
        levels=10*np.log10((z.reshape(-1,320)**2).mean(axis=1))
        print("levelPhase",d,brief(E.jumps(levels)))
    for y in (X,X+.05*sin(4000)*gate(),X+.05*sin(4100)*gate(),X+.05*sin(1100)*gate(),
              X+.05*H*gate(),X*(1+.8*sin(72)),.15*sin(400)+.05*sin(4000)*gate()):
        stats,rows=V.compute_metallic_vocoder_profile(y)
        print("metal",stats,rows)
    for k in (1,1.5,2,2.5):
        z=.15*np.sin(np.cumsum(np.where(gate(),200*k,200))*np.pi/8000)
        print("pitch",k,V.compute_pitch_and_formant_profile(z)[1])
    for y in (X,.15*sin(75),X+.06*sin(60),X+.06*sin(60)*gate(3900,4000),.12*W):
        print("backing",brief(E.backing(y)))
    print("== risk ==")
    env=np.interp(T,np.linspace(0,4,51),np.random.default_rng(12).uniform(.07,1,51))
    z=X*env
    z[gate(1400,1600)] = X[gate(1400,1600)]
    z[gate(1600,2500)] = 0
    for start in (1660,2000):
        for label,add in (("HF",.045*H),("tone",.065*sin(200))):
            for w in (20,30,40,80,120):
                y=z+add*gate(start,start+w)
                hits,defer=risk._events(z,y,0)
                mapping=E.mapping(z,y)
                rows,status=E.dual(z,y,mapping)
                print("risk",label,start,w,[(r["kind"],r["start"],r["end"]) for r in hits],len(defer),
                      "A1",status,mapping.get("segments"),brief(rows),"shared",len(risk._events(y,y,0)[0]))
    print("== calibration ==")
    def row(t,kind="click",d=None,level=0):
        return dict(start=t,end=t+d if d else None,kind=kind,level=level)
    for a in (79,80,81):
        print("point",a,K.evaluate(10000,[row(1000)],[row(1000+a),row(1000+a,level=2)],[])["all"])
    for d in (299,300):
        print("interval",d,K.evaluate(10000,[row(1000,"rough",1000)],[row(1000,"rough",d)],[])["all"])
    rows=[row(5000),row(7500,level=2),row(10000)]
    print("cost",K.evaluate(15000,[],rows,[]))
    print("zero",K.evaluate(15000,[],rows,[[0,15000]]))
    print("excluded",K.evaluate(15000,[row(5000)],[row(4980,d=50)],[[4980,4981]]))
    for d in (0,1):
        truth=[row(1600)]
        test=K.clicks(impulses(X,[1400,1600] if d else [1600]),P.DEFAULT)
        print("cluster",brief(test),K.evaluate(4000,truth,test,[])["all"])

if __name__=="__main__" and (len(sys.argv)==1 or "core" in sys.argv):
    core()

def cross():
    print("== quantization ==")
    c=impulses(X,[1650,1710,1770,1830],.68)
    for n in (63,64,65,76,80):
        print("offset0",n,brief(texture(delay(c,n),c)))
    print("== contaminated shift ==")
    f=[200]*300
    g=[100]*200+[200]*100
    a=dict(offset=0,segments=[[[0,0],[6000,6000]]])
    for mask in (False,True):
        print("frame",mask,E.intonation([None]*200+f[200:] if mask else f,g,a,
                                         interference=[dict(start=0,end=4000)]))
    t=np.arange(128000)/16000
    env=np.interp(t,np.linspace(0,8,101),np.random.default_rng(12).uniform(.12,1,101))
    x=.13*env*np.sin(2*np.pi*160*t)
    for amp in (0,.105,.18):
        y=x+amp*env*np.sin(2*np.pi*80*t)*(t<6)
        chain("overlay"+str(amp),x,y)
    for f0 in (200,220):
        f=[f0]*200
        for h in (-6.,6.):
            for digits in (None,2):
                value=f0*2**(h/12)
                if digits: value=round(value,digits)
                g=f[:70]+[value]*12+f[82:]
                print("quantized",f0,h,value,12*np.log2(value/f0),brief(E.intonation(f,g,FULL)[0]))
    for hz in (250,260):
        for d in (14,15):
            print("hole",hz,d,E.high_notes(F[:50]+[None]+[hz]*d+[None]+F[52+d:]))
    for n in (26,27,101,102):
        f=[200]*n+[None]*100
        print("support",n,E.intonation(f,f,FULL)[1])
if __name__=="__main__" and (len(sys.argv)==1 or "cross" in sys.argv):
    cross()
