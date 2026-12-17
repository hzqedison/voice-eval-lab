"""Offline M review. Synthetic signals and codecs in memory only. Run from repo root with -B."""
import hashlib
from io import BytesIO
from pathlib import Path
import subprocess
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
import numpy as np
import scipy
from scipy.signal import resample_poly, butter, sosfilt
import soundfile as sf
from vc_eval.workbench import rendering
from vc_eval.workbench.listening import acoustic as A, events as E, acoustic_params as P
from vc_eval.workbench.listening.analysis import decode

def fingerprint():
    files = set()
    for args in (["diff","--name-only","-z","e0713e1"],["ls-files","-oz","--exclude-standard"]):
        files.update(subprocess.check_output(["git",*args,"--",".",":!docs/mvc2-evaluation/audits"]).split(b"\0")[:-1])
    h = hashlib.sha256()
    for f in sorted(files):
        p = Path(f.decode())
        h.update(f+b"\0"+(hashlib.sha256(p.read_bytes()).digest() if p.exists() else b"deleted"))
    print("delta",len(files),h.hexdigest(),sys.version.split()[0],np.__version__,scipy.__version__,sf.__version__,sf.__libsndfile_version__)

def constructed():
    for k in ("rough","hiss","buzz"):
        n=60
        out={s:np.zeros(n) for s in ("rough","hiss","buzz","period","modulation","rms","tonal","frequency")}
        out.update(valid=np.ones(n,bool),lines=np.zeros((n,4)),line_power=np.zeros((n,4)))
        out["rms"][:]=out["tonal"][:]=.1
        out["frequency"][:]=4000
        out["lines"][:,0]=4000
        sl=slice(20,32)
        out[k][sl]=.08
        for scale in (0,1,1.45,1.451):
            d={a:b.copy() for a,b in out.items()}
            d[k][sl]*=scale
            if k=="rough":
                d["period"][:]=.95
            elif k=="hiss":
                d["hiss"][[23,24,29,30]]=0
            else:
                d["line_power"][:,0]=d[k]
                d[k][:]=0
            row=E.candidates(out,kinds=[k])[0]
            row["origin"]="unknown"
            kept=E.compare_texture(row,out,d,[400,640])
            print("array",k,scale,len(E.candidates(d,kinds=[k])),row["origin"] if kept else "drop")

def signal(rate, f, kind, amp, mode="mono", gate=False, line=4000):
    t=np.arange(6*rate)/rate
    def sine(hz):
        return np.sin(2*np.pi*hz*t)
    env=np.interp(t,np.arange(61)/10,np.random.default_rng(11).uniform(.11,1,61))
    env=np.where((t>1.9)&(t<3.6),.55+.45*env,env)
    base=sine(f)+.22*sine(f*2)
    if kind=="hiss" or (kind=="rough" and not gate):
        z=sosfilt(butter(5,[3400,6800] if kind=="hiss" else [600,2700],fs=rate,btype="band",output="sos"),np.random.default_rng(22).normal(size=len(t)))
        z=z/z.std()/np.sqrt(2)
    else:
        z=sine(line if kind=="buzz" else 1041)
    z*=amp*((t>=2.4)&(t<3.0))
    if gate and kind=="hiss":
        z*=((np.arange(len(t))%int(.12*rate))<int(.066*rate))
    left=.24*env*(base+z)
    if mode=="mono":
        return left
    right={"dual":left,"anti":-left,"side":.24*env*(base-z),"left":.24*env*base}[mode]
    return np.column_stack([left,right])

def encode(x,rate,output):
    b=BytesIO()
    sf.write(b,x,rate,format="MP3" if output else "WAV")
    return b.getvalue()

def inspect(data,output):
    track=A.measure(data,"output" if output else "dry")
    x,sr=decode(data,output)
    y=resample_poly(x.mean(axis=1),16000,sr)
    p=A.texture(y,track["pitch"])
    return track,x,p

def wav():
    for mode in ("mono","dual","anti","side"):
        data=encode(signal(44100,260,"buzz",.26,mode),44100,False)
        tr,x,p=inspect(data,False)
        try:
            rendering.audio_check(data)
            accepted=True
        except ValueError:
            accepted=False
        print("WAV44100",mode,x.shape,accepted,tr["level"][135],tr["pitch"][135],p["buzz"][135],len(E.candidates(p,kinds=["buzz"])))

def chain(k, dryamp, amp, mode="mono", rate=44100, gate=True, settings=None, line=4000, dryrate=48000):
    params=P.resolve(settings or {})["values"]
    xd=signal(dryrate,250,k,dryamp,gate=gate)
    yo=signal(rate,260 if k=="buzz" else 250,k,amp,mode,line=line)
    pair=encode(xd,dryrate,False),encode(yo,rate,True)
    try:
        seconds=rendering.audio_check(pair[0])
        rendering.check_output(pair[1],seconds,rendering.digest(pair[0]),"")
        ok=True
    except ValueError as e:
        ok=str(e)
    td,x,d=inspect(pair[0],False)
    to,y,o=inspect(pair[1],True)
    foundation={}
    def observe(part, deps, compute):
        value=compute()
        if part=="foundation":
            foundation.update(value[1])
        return value
    result=E.analyse(pair,dict(dry=td,output=to),{},True,params,observe)
    cov=result["coverage"]
    def raw(p):
        return [(r["start"],r["end"]) for r in E.candidates(p,params,[k])]
    def med(x):
        return round(float(np.median(x)),5)
    sl=slice(121,150)
    print(k,dryamp,amp,mode,dryrate,rate,line,gate,settings,ok,"map",result["offset"],cov["mapped_ms"],cov["dual"],"dry/out",raw(d),raw(o),"final",
          [(r["start"],r["end"],r["origin"],r["level"],r["evidence"]) for r in result["events"] if r["kind"]==k])
    if k=="rough":
        print("  dry period, modulation (inner)",med(d["period"][sl]),med(d["modulation"][sl]))
    print("  td/to",td["pitch"][135],to["pitch"][135],to["level"][135],"period",med(d["period"][sl]),med(o["period"][sl]),"raw",med(d[k][sl]),med(o[k][sl]),"valid",d["valid"][sl].sum(),o["valid"][sl].sum(),"ptp",round(float(np.ptp(y.mean(axis=1))),6))
    if k=="buzz":
        print("  line amplitude",*[round(2*abs(np.mean(v*np.exp(2j*np.pi*line*np.arange(len(v))/rate))),5) for v in y[rate*25//10:rate*29//10].T])
    for start,end in raw(o):
        a,b=start//20,end//20
        ref=d[k] if k!="buzz" else np.where(abs(d["lines"]-med(o["frequency"][a:b]))<48,d["line_power"],0).max(axis=1)
        pos=E.project(foundation,start,end)
        row=next(r for r in E.candidates(o,params,[k]) if r["start"]==start)
        row["origin"]="unknown"
        supported=E.project(foundation,start-100,end+100)
        assert pos==[start,end] and supported
        kept=E.compare_texture(row,o,d,pos,params["contrast"])
        print("  comparison",med(ref[a:b]),med(o[k][a:b]),"valid",d["valid"][a:b].sum(),o["valid"][a:b].sum(),b-a,
              "support",supported,"decision",row["origin"] if kept else "drop")

if __name__=="__main__":
    fingerprint()
    constructed()
    wav()
    tr,_,p=inspect(encode(signal(44100,250,"buzz",.32,line=1125),44100,True),True)
    print("1125 Hz control",tr["pitch"][135],np.median(p["rough"][121:150]),E.candidates(p,kinds=["rough"]))
    for k,amp,amps in (("rough",.45,[0,.46,.64]),("hiss",.42,[0,.52,.67]),("buzz",.26,[0,.26,.38])):
        for d in amps:
            chain(k,d,amp)
    for mode in ("dual","left","side","anti"):
        chain("buzz",0,.26,mode)
    chain("buzz",0,.26,dryrate=44100)
    chain("buzz",.15,.26)
    for line in (4031.25,4062.5):
        chain("buzz",.38,.26,line=line)
    chain("buzz",0,.26,rate=48000)
    for settings in (dict(preset="sensitive"),dict(preset="conservative"),dict(overrides={"duration":60})):
        chain("hiss",.67,.42,settings=settings)
    chain("rough",.46,.45,gate=False)
    chain("hiss",.52,.42,gate=False)

