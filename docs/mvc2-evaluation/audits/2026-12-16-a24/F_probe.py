"""Offline synthetic F review. Run with -B, optionally name one or more tasks below.
All WAV/MP3 buffers are in memory. No sample inputs or report files.
"""
from pathlib import Path
import sys, io, hashlib, subprocess, math
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
import numpy as np
import soundfile as sf
import scipy, librosa
from scipy import signal
from vc_eval.ai_judge import risk
from vc_eval.workbench.listening import events as E, acoustic, acoustic_params as P
from vc_eval.metrics_sing_pitch import detect_singing_accompaniment_or_reverb as detect
from vc_eval import voice_diagnostics as vd

def fingerprint():
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=ROOT)
    scope = ['--', '.', ':!docs/mvc2-evaluation/audits']
    files = git('diff', '--name-only', '-z', 'e0713e1', *scope)
    extra = git('ls-files', '-o', '--exclude-standard', '-z', *scope)
    h = hashlib.sha256()
    for name in sorted(set((files+extra).split(b'\0')) - {b''}):
        path = ROOT/name.decode()
        h.update(name+b'\0'+(hashlib.sha256(path.read_bytes()).digest() if path.exists() else b'-'))
    print('TREE',git('rev-parse','HEAD').strip().decode(), files.count(b'\0'),extra.count(b'\0'),h.hexdigest())
    print('ENV',sys.version.split()[0],np.__version__,scipy.__version__,sf.__version__,sf.__libsndfile_version__,librosa.__version__,risk.VERSION)

def encode(x, sr=16000, out=False):
    f = io.BytesIO()
    sf.write(f,x,sr,format='MP3' if out else 'WAV',subtype='MPEG_LAYER_III' if out else 'FLOAT')
    return f.getvalue()

def bounds(*ranges, off=0):
    return dict(offset=off,segments=[[[a,a+off],[b,b+off]] for a,b in ranges])

def brief(rows):
    return [(r['kind'],r['start'],r['end'],r['dry'],r['level'],r['confidence'],r['evidence']) for r in rows]

def paircase(tag,x,y,guard=False):
    x,y=x.astype('f'),y.astype('f')
    r=risk.assess(encode(x),encode(y),local_evidence=True)
    z=r.get('partial',r)
    a=E.mapping(x,y)
    c=dict(segments=[])
    rows,state=E.dual(x,y,a,comparable=c)
    print(tag,r['status'],r.get('reason'),r.get('correlation'),r.get('offset_sec'),
          [(e['kind'],e['start'],e['end'],e.get('screen')) for e in z['events'] or []],
          [(e['kind'],e['start'],e['end'],e.get('screen')) for e in z.get('deferred',[])],
          'A1',a.get('segments'),'dual',state,brief(rows))
    if 'partial' in r:
        print('partial',z,'intersection',c)
    if guard:
        for e in z['events'] or []:
            k=e['kind']
            i,j=[round(e[t]*1000) for t in ('start','end')]
            L=i-dict(breath=180,tail_burst=180,extra_voicing=140,rebound=320)[k]
            R=j+50
            maps=[bounds((L,R)),bounds((L+10,R)),bounds((L,R-10)),bounds((0,i),(i+10,6000)),
                  bounds((10,6000),off=-10),bounds()]
            print('GUARD',k,L,R,[(st,any(u['kind']==k for u in hits))
                  for hits,st in (E.dual(x,y,m) for m in maps)])
        print('raw',z['events'])

t=np.arange(96000)/16000
def tone(f):
    return np.sin(2*np.pi*f*t)

def base():
    rng=np.random.default_rng(710)
    amp=np.repeat(rng.choice([.025,.07,.13,.2],60),1600)
    amp[(t>=2)&(t<2.55)]=0
    amp[(t>=1.8)&(t<2)]=.2
    return amp*tone(200)+rng.normal(0,.0006,len(t))

def pulse(ms,n,f):
    return tone(f)*((t>=ms/1000)&(t<(ms+n)/1000))

def duals():
    x=base()
    paircase('gain',x,x*.4)
    for ms,f in [(2280,4400),(2090,4400),(2280,200),(2090,200)]:
        q=pulse(ms,80,f)
        y=x+.032*q
        paircase(f'{ms}/{f}',x,y,True)
        paircase('shared',x+.004*q,y)
        for n in [20,30,40,50]:
            paircase('len'+str(n),x,x+.032*pulse(ms,n,f))
        for amp in [.06,.08]:
            paircase('amp'+str(amp),x,x+amp*q)
    y=x+.032*(pulse(2090,80,200)+pulse(2280,80,4400))
    paircase('delay',x,np.pad(y,(1120,0)))
    paircase('advance',np.pad(x,(1120,0)),y)
    y[(t>=4.4)&(t<4.8)]*=.001
    paircase('lost',x,y)

def adversarial():
    x=base()
    for f in (3100,3600,4400):
        q=pulse(2090,80,f)
        paircase('sharedHF'+str(f),x+.003*q,x+.06*q)
    paircase('mixed',x+.004*pulse(2280,80,4400),x+.032*(pulse(2280,80,4400)+pulse(2090,80,200)))
    for n in [60,70,80]:
        paircase('strong'+str(n),x,x+.08*pulse(2280,n,200))
    for start in [2140,2150,2160]:
        paircase('timing'+str(start),x,x+.032*pulse(start,40,4400))
    for scale in [.0009,.0012,.0015]:
        q=pulse(2280,80,200)
        paircase('weak'+str(scale),x+scale*q,x+.032*q)
    ramp=np.clip((t-2.01)/.45,0,1)*((t>=2.01)&(t<2.50))
    paircase('gradual',x,x+(.0006*50**ramp)*tone(4400))
    a=x.copy()
    m=(t>=4.4)&(t<4.6)
    a[m]=.2*tone(200)[m]
    b=a+.032*pulse(2280,80,200)
    b[m]=.001*tone(200)[m]
    paircase('partial',a,b)
    b[1600:27200]=np.roll(b[1600:27200],1600)
    paircase('drift',a,b)

def interval():
    def check(tag,s,aligned=None,inter=(),saved=None):
        d=np.full(len(s),200.)
        out=d*2**(np.asarray(s)/12)
        rows,c=E.intonation(d,out,aligned or bounds((0,len(s)*20)),saved,inter)
        print('I',tag,c,brief(rows))
    def seq(st,n=12,size=150):
        a=np.zeros(size)
        a[40:40+n]=st
        return a
    for n in [27,28,102,103]:
        a=np.zeros(n)
        a[6:6+(8 if n<100 else 12)]=7
        check('count'+str(n),a)
    for s,n in [(1.99,8),(2,7),(2,8),(5.99,12),(6,11),(6,12),(-6,12),(-7,12),(12,12)]:
        check((s,n),seq(s,n))
    for s in [-12,-6,-4,-1,1,4,6,12]:
        check('global'+str(s),np.full(150,s))
    for n in [77,78,79]:
        check('lock'+str(n),np.r_[0,0,[4]*n,[-3]*(100-n),0])
    for n in [59,60]:
        check('stable'+str(n),np.r_[0,0,[0]*n,[7]*(100-n),0])
    for tag,win in [('touch',1040),('cross',1039),('window',1050)]:
        check(tag,seq(7),inter=[dict(start=win,end=2000)])
    check('gap',seq(7),bounds((0,900),(910,3000)))
    for k in [768,769]:
        check('start'+str(k),seq(7),bounds((k,3000)))
    check('nan',np.r_[np.zeros(40),[7]*6,np.nan,[7]*6,np.zeros(97)])
    check('alternating',np.tile([0,0,0,7,-7],30))
    check('opposite',np.r_[np.zeros(80),[7]*8,[-7]*8,np.zeros(54)])
    check('contaminated',np.r_[np.zeros(2),[12]*100,np.zeros(48)],inter=[dict(start=0,end=2040)])
    check('context',seq(-8),saved=dict(metrics=dict(sing_timeline=dict(schema=1,
          windows=[dict(start=.2,end=1.3,rmse_st=3.25)]))))
    check('split',np.r_[np.zeros(40),[3]*7,[7]*12,[3]*7,np.zeros(84)])
    check('offset',seq(7),bounds((0,2990),off=10))

def pitches():
    for st in [0,8.99,9,9.01,12,15]:
        x=.2*np.where(t<.5,tone(180),tone(180*2**(st/12)))[:16000]
        stats,rows=vd.compute_pitch_and_formant_profile(x)
        print('P',st,stats['pitch_glitch_count'],rows)
        if st==12:
            for sing in [False,True]:
                b,c=E.baseline(x,{},singing=sing)
                print('scene',sing,c,brief([r for r in b if r['kind']=='pitch']))
    from unittest.mock import patch
    for st,skip in [(8.99,0),(9,0),(9.01,1),(9.01,2)]:
        fake=np.r_[[180.]*30,[0.]*skip,[180*2**(st/12)]*30]
        with patch.object(librosa,'yin',return_value=fake):
            print('injected F0',st,skip,vd.compute_pitch_and_formant_profile(.2*tone(180)[:16000])[1])
    for name,x in [('silence',np.zeros(16000)),('white',np.random.default_rng(77).normal(0,.04,16000)),
                   ('steps',.2*np.where(t<.5,tone(160),np.where(t<.7,tone(320),tone(100)))[:16000])]:
        rows,c=E.baseline(x,{},singing=False)
        print('P',name,c,brief([r for r in rows if r['kind']=='pitch']))

def backs():
    for name,x in [('clean',.15*tone(200)),('low',.15*tone(80)),('white',np.random.default_rng(51).normal(0,.04,len(t))),
                   ('mix',.15*tone(200)+.06*tone(60)),('two',.15*tone(200)+.20*tone(300)),
                   ('echo',base()+.6*np.roll(base(),1600))]:
        print('B',name,detect(x[:32000]),brief(E.backing(x[:32000])))
    for n in [2047,2048,3519,3520,32000,32001,44800]:
        print('B tail',n,brief(E.backing(.2*tone(60)[:n])))
    for amp in [.043,.044,.045,.046]:
        x=(.15*tone(200)+amp*tone(60))[:32000]
        print('B threshold',amp,detect(x),len(E.backing(x)))
    for n in [4,5,6,7,8,9,10]:
        x=.15*tone(200)[:32000]
        rng=np.random.default_rng(44)
        x[6400:6400+320*n]=rng.normal(0,.006,320*n)
        x[16000:17600]=rng.normal(0,.06,1600)
        print('B noise',n,detect(x),brief(E.backing(x)))

FOCUS={'pitch','backing','intonation','extra_voicing','rebound','breath','tail_burst'}
def actual(tag,x,y,sing,profiles=False,sr=48000):
    pair=[encode(signal.resample_poly(w,sr,16000),sr,bool(i)) for i,w in enumerate((x,y))]
    tracks={key:acoustic.measure(pair[i],key) for i,key in enumerate(['dry','output'])}
    for name in (['balanced','sensitive','conservative','manual'] if profiles else ['balanced']):
        config=P.resolve(dict(preset=name) if name!='manual' else dict(overrides=dict(
            click=6,hf=2,period=.7,high=9,duration=400,contrast=2)))
        result=E.analyse(pair,tracks,{},sing,config['values'])
        if tag.startswith('sub'):
            # Counterfactual: discard identified interference BEFORE estimating the key.
            pitches=[list(v['pitch']) for v in tracks.values()]
            spans=[(r['start'],r['end']) for r in result['events'] if r['kind']=='backing']
            for a,b in spans:
                for i in range(a//20,b//20):
                    pitches[1][i]=None
            print('exclude',tag, E.intonation(*pitches,bounds((0,6000))))
        print('codec',tag,name,sr,result['offset'],result['coverage'],
              brief([r for r in result['events'] if r['kind'] in FOCUS]))
    if tag in ('strong60','strong70','all','weak','denoise'):
        paircase('decoded',*[signal.resample_poly(E.decode(data,bool(i))[0][:,0],16000,sr)
                             for i,data in enumerate(pair)])

def codecs():
    x=base()
    for n in [60,70]:
        actual('strong'+str(n),x,x+.08*pulse(2280,n,200),False)
    actual('all',x,x+.032*(pulse(2090,80,4400)+pulse(2280,80,200)),False,True)
    actual('breath',x,x+.032*pulse(2280,80,4400),False,sr=44100)
    actual('weak',x+.0005*pulse(2280,80,200),x+.032*pulse(2280,80,200),False)
    amp=np.repeat(np.random.default_rng(17).uniform(.08,.2,60),1600)
    amp[16000:25600]=.17
    amp[64000:80000]=.19
    amp[32000:48000]*=.2
    x=amp*tone(200)
    def shifted(st):
        return amp*tone(200*2**(st/12))
    roi=(t>=1)&(t<1.6)
    for st in [0,4,12]:
        actual('global'+str(st),x,shifted(st),True)
    for st in [-7,7,12]:
        y=np.where(roi,shifted(st),x)
        actual('local'+str(st),x,y,True,st==-7)
        if st==12:
            actual('speech',x,y,False)
            actual('bass',x,y+.48*amp*tone(60)*(t<2),True)
            actual('duet',x,x+3*amp*tone(400)*roi,True)
            actual('gap',x,np.where((t>=1.2)&(t<1.4),.001*y,y),True)
    for f in [50,65]:
        actual('bias'+str(f),x,np.where(t<4,amp*(tone(400)+.36*tone(f)),x),True)
    actual('delay10',x,np.pad(x,(160,0)),True)

def isolate():
    amp=np.repeat(np.random.default_rng(17).uniform(.08,.2,60),1600)
    amp[16000:25600]=.17
    amp[64000:80000]=.19
    amp[32000:48000]*=.2
    x=amp*tone(160)
    for s in [0,.4,.6]:
        actual('sub'+str(s),x,x+s*amp*tone(80)*(t<4),True)
    x=amp*tone(200)*np.where(t<4,.15,1.)
    actual('unchanged',x,x+amp*(tone(400)+.36*tone(50))*(t<4),True)
    x=base()
    q=pulse(2280,80,200)
    for s in [.0003,.0004,.0005]:
        paircase('tiny'+str(s),x+s*q,x+.032*q)
    for amp in [.005,.01,.02]:
        noise=np.random.default_rng(33).normal(0,amp,len(t))*((t>=2.28)&(t<2.36))
        paircase('noisy'+str(amp),x+.005*q+noise,x+.005*q)
    actual('denoise',x+.005*q+noise,x+.005*q,False)
    actual('denoise',x+.008*q+noise,x+.008*q,False)
    for f in [200,4400]:
        q=pulse(2280,80,f)
        a=x+.08*q
        paircase('same',a,a)
    q=pulse(2280,80,200)
    paircase('short',x[:16000],x[:16000]+q[:16000])
    print('raw6',[(st,12*math.log2(200*2**(st/12)/200)) for st in [-6,6]])

if __name__=='__main__':
    fingerprint()
    for task in (duals,adversarial,interval,pitches,backs,codecs,isolate):
        if len(sys.argv)==1 or task.__name__ in sys.argv[1:]:
            task()