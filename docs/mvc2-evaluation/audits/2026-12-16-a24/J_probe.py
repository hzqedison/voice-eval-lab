"""Offline reviewer J. In-memory synthetic signals only. Invoke from project root."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import soundfile as sf
import scipy
from scipy.signal import resample_poly

sys.path.insert(0, str(Path.cwd()))
from vc_eval.ai_judge import risk
from vc_eval.workbench.listening import events, acoustic
from vc_eval.workbench.listening.analysis import decode
from scripts.tools.acoustic_calibration import evaluate


def stamp():
    paths = ['--', '.', ':(exclude)docs/mvc2-evaluation/audits']
    def files(*args):
        return subprocess.check_output(['git', *args, '-z', *paths]).split(b'\0')[:-1]
    changed = files('diff','--name-only','e0713e1')
    new = files('ls-files','-o','--exclude-standard')
    h = hashlib.sha256()
    for p in sorted(changed+new+[b'vc_eval/ai_judge/risk.py']):
        h.update(p+b'\0'+hashlib.sha256(Path(p.decode()).read_bytes()).digest())
    print('stamp',len(changed),len(new),h.hexdigest())
    print(sys.version.split()[0], np.__version__, scipy.__version__, sf.__version__, sf.__libsndfile_version__)


def encode(x, rate=16000, mp3=False):
    f = io.BytesIO()
    sf.write(f, x, rate, format='MP3' if mp3 else 'WAV', subtype=None if mp3 else 'FLOAT')
    return f.getvalue()


def span(m):
    return [(a[0],b[0]) for a,b in m['segments']]


def size(m):
    return sum(b-a for a,b in span(m))


def render(data):
    # Exercise the actual empty-list branch with a minimal element adapter.
    js = r"""
const fs = require('fs');
const code = ['timeline','acoustic'].map(n=>fs.readFileSync('vc_eval/workbench/static/'+n+'.js','utf8')).join('\n');
eval(code + `
const data = JSON.parse(fs.readFileSync(0,'utf8'));
console.log('rows', data.events.map(r=>r.kind+'@'+r.level).join(','));
for (const level of ['', '0','1','2','all']) {
    if (Timeline.groupEvents(data.events,data.duration,2000,level==='all'||level==='2','',level==='all'?'':level).length) continue;
    const els = {list:{replaceChildren(){}}, level:{value:level}, kind:{value:''}, pad:{value:'2'},
                 reference:{}, count:{}, coverage:{}};
    ReviewList.prototype.render.call({data, get:k=>els[k],panel:{view:{durations:[0,data.duration]}}});
    console.log('render',level||'default',els.coverage.textContent,els.list.textContent);
    break;
}
`);
"""
    print(subprocess.check_output(['node','-e',js],input=json.dumps(data).encode()).decode().strip())


def probe(name, dry, out, full=False):
    pair = encode(dry,48000), encode(out,48000,True)
    x,y = [resample_poly(decode(data,bool(i))[0].mean(axis=1),1,3) for i,data in enumerate(pair)]
    a = events.mapping(x,y)
    result = risk.assess(encode(x),encode(y),local_evidence=True)
    area = result.get('partial',result)
    c = dict(segments=[])
    rows,state = events.dual(x,y,a,comparable=c)
    print(name,'risk',result['status'],result.get('reason'),area.get('blocked'),result.get('offset_sec'),
          'risk_mask',[(i['start'],i['end']) for i in area['valid']] if 'valid' in area else None,
          'raw',[(i['kind'],i['start'],i['end']) for i in area.get('events') or []],
          'hold',[(i['kind'],i['start'],i['end'],i['screen']) for i in area.get('deferred',[])],
          'A1',a.get('reason',span(a)),size(a),'dual',state,[i['id'] for i in rows],span(c),size(c))
    if full:
        tracks = {k:acoustic.measure(v,k) for k,v in zip(('dry','output'),pair)}
        r = events.analyse(pair,tracks,{},True)
        print('analyse',r['duration'],r['coverage'],[i['id'] for i in r['events'] if i['source']==risk.VERSION])
        render(r)
    return x,y,a,c,rows


def phrase():
    t = np.arange(192000)/48000
    x = np.random.default_rng(7).normal(0,.0005,len(t))
    for start,end in [(.51,.81),(1.07,1.44),(1.61,1.78),(2.13,2.67),(3.16,3.37),(3.48,3.8)]:
        sel = (t>=start)&(t<end)
        x[sel] += .2*np.sin(2*np.pi*135*t[sel])*np.hanning(sel.sum())**.35
    return t,x



def status(src, out):
    try:
        r = risk.assess(src,out,local_evidence=True)
        print('direct', r['status'],r.get('reason'),r.get('events'))
    except Exception as exc:
        print('direct',type(exc).__name__)


def internal(t,x):
    good=encode(x,48000)
    for src,out in [(None,good),(b'',good),(good,b''),(b'bad',good),(good,b'bad'),(good,encode(x,8000))]:
        status(src,out)
    for i in [False,True]:
        try:
            decode(b'bad',i)
        except Exception as exc:
            print('A2 invalid',i,type(exc).__name__,str(exc))
    # Use a real risk result, substitute only A1.
    u=x.copy()
    u[(t>=.51)&(t<.81)]*=.003
    a,b,*_=probe('guard1600',x[:76800],u[:76800])
    for end in (1520,1530):
        fake=dict(offset=0,segments=[[[0,0],[end,end]]])
        c=dict(segments=[])
        print('forced-A1',end,events.dual(a,b,fake,comparable=c),span(c))
    u=x+.022*np.sin(2*np.pi*217*t)*((t>=2.75)&(t<2.82))
    a,b,m,_,_=probe('positive',x,u)
    for left in (2430,2440,2610,2620):
        fake=dict(offset=0,segments=[[[left,left],[4000,4000]]])
        rows,state=events.dual(a,b,fake)
        print('forced-context',left,state,[r['kind'] for r in rows])
    print('forced-offset',events.dual(a,b,dict(m,offset=90)))


def calibration():
    # Synthetic manual negatives. Unknown spans supplied explicitly, never inferred by evaluate.
    row = events.event('breath',900,960,'fixture')
    for skip in ([],[[1840,2960]],[[0,4000]]):
        r=evaluate(4000,[],[row],skip)
        print('cal',skip,r['valid_ms'],r['unknown_ratio'],r['all']['types']['breath'])



if __name__ == '__main__':
    t,x = phrase()
    tone = np.sin(2*np.pi*4700*t)*((t>=.21)&(t<.29))
    s = x+.004*tone
    z = x+.035*tone

    stamp()
    probe('flat',x*0,x*0,True)
    amb = np.tile(x[24000:28800],40)
    probe('ambiguous',amb,amb)
    probe('short',x[:57120],x[:57120])
    probe('truncated',x,x[:163200],True)
    for n in (7,8):
        u=x.copy()
        u[-480*n:]=.2*np.sin(2*np.pi*200*t[-480*n:])
        probe('edge'+str(n),u[:-480*n],u,True)
    y=x.copy()
    y[(t>=.51)&(t<.81)]*=.003
    for ms in (1300,1520,1530):
        probe('guard'+str(ms),x[:ms*48],y[:ms*48],ms==1520)
    probe('control',x,x)
    probe('shared',s,z,True)
    mask=(t>=2.13)&(t<2.67)
    y=z.copy()
    y[mask]*=.1
    probe('shared+gap',s,y,True)
    u=x.copy()
    u[mask]*=.1
    probe('gap',x,u,True)
    for delay in (50,60):
        u=x.copy()
        u[(t>=3.16)&(t<3.37)]*=.1
        u[48000:95000]=np.roll(u[48000:95000],48*delay)
        probe('shift'+str(delay),x,u)

    internal(t,x)
    calibration()
    stamp()
