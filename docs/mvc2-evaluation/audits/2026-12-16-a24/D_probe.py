"""Offline reviewer D. Run with -B at repo root. No service or persistent cache."""
import base64, csv, hashlib, io, json, math, sqlite3, struct, subprocess, sys, threading
from pathlib import Path
from types import SimpleNamespace
from collections import Counter
sys.path.insert(0,str(Path.cwd()))
import numpy as np
from scipy.signal import resample_poly, butter, sosfiltfilt
from scipy.ndimage import median_filter
from scripts.tools import acoustic_calibration as cal
from vc_eval.workbench.listening import acoustic, events as E, acoustic_jobs as J, acoustic_params as P
from vc_eval.workbench.store import encode,digest
from vc_eval.ai_judge.risk import _runs
sha=lambda b: hashlib.sha256(b).hexdigest()
root=Path('results/a24-reuse')
history=Path('results/mvc2-p0-evidence')
kinds="click clip level metallic pitch intonation backing breath tail_burst rebound extra_voicing rough hiss buzz crackle".split()
windows=[(640,4760),(56160,65320),(62740,66860),(66900,71020)]
def fingerprint():
    def git(*a):
        return subprocess.check_output(['git','--no-optional-locks',*a])
    paths=['--','.',':!docs/mvc2-evaluation/audits']
    files=set(git('diff','--name-only','-z','e0713e1',*paths).split(b'\0')+git('ls-files','-o','--exclude-standard','-z',*paths).split(b'\0'))-{b''}
    print('git',git('rev-parse','HEAD').decode().strip(),len(files),sha(b''.join(p+b'\0'+(sha(Path(p.decode()).read_bytes()).encode() if Path(p.decode()).exists() else b'-') for p in sorted(files))))
    print('scope',sha(Path(__file__).with_name('scope.md').read_bytes()))
def snapshot():
    # Replay the valid committed prefix in RAM. Never open source sqlite with write or shared-memory access.
    f,=root.rglob('*.sqlite')
    w=Path(str(f)+'-wal')
    data=bytearray(f.read_bytes())
    wal=w.read_bytes() if w.exists() else b''
    if wal:
        magic,_,size=struct.unpack_from('>III',wal)
        order='<' if magic==0x377f0682 else '>'
        a=b=0
        def check(blob,ref):
            nonlocal a,b
            for x,y in struct.iter_unpack(order+'II',blob):
                a=(a+x+b)&0xffffffff
                b=(b+y+a)&0xffffffff
            return (a,b)==struct.unpack('>II',ref)
        assert check(wal[:24],wal[24:32])
        frames=[]
        last=0
        for i in range(32,len(wal)-size-23,size+24):
            r=wal[i:i+size+24]
            if r[8:16]!=wal[16:24]: break
            assert check(r[:8]+r[24:],r[16:24])
            pg,n=struct.unpack_from('>II',r)
            frames.append((pg,r[24:]))
            if n: last=len(frames); pages=n
        if last:
            data.extend(bytes(max(0,pages*size-len(data))))
            for pg,blob in frames[:last]:
                if pg<=pages: data[(pg-1)*size:pg*size]=blob
            del data[pages*size:]
        print('WAL committed frames',last)
        assert wal==w.read_bytes()
    data[18:20]=b'\1\1'
    db=sqlite3.connect(':memory:')
    db.deserialize(bytes(data))
    assert db.execute('pragma integrity_check').fetchone()==('ok',)
    return db
def groups(rows,duration):
    js="""let [r,d]=JSON.parse(require('fs').readFileSync(0,'utf8'));let t=require('./vc_eval/workbench/static/timeline.js');console.log(JSON.stringify([false,true].map(ref=>t.groupEvents(r,d,2000,ref).map(({a,b})=>[a,b]))))"""
    both=json.loads(subprocess.check_output(['node','-e',js],input=json.dumps([rows,duration]).encode()))
    for refs,g in enumerate(both):
        total=sum(b-a for a,b in g)
        assert total==cal.cost([r for r in rows if refs or r['level']<2],duration)
        mask=np.zeros(duration,bool)
        for a,b in g: mask[a:b]=True
        print('all' if refs else 'default',len(g),total,mask.sum(),'outside',list(_runs(~mask,1)) if not refs else '',g if not refs else '')
def intersects(r,a,b):
    return r['start']<b and (r['end'] or r['start']+1)>a
def brief(r):
    return (r['id'],r['level'],r.get('origin'),(r.get('high') or {}).get('track'))
def songs():
    db=snapshot()
    cache=J.Cache(SimpleNamespace(lock=threading.Lock(),conn=sqlite3.connect(':memory:')))
    print('versions',cache.version,cache.event_version,cache.dependencies)
    run,cfg=db.execute('select id,config from dry_runs').fetchone()
    assert json.loads(cfg)['scene']=='singing'
    totals={k:Counter() for k in P.PRESETS}
    for job,spec,result in db.execute("select id,spec,result from dry_jobs where state='done' and run=? order by json_extract(result,'$.output_sha')",(run,)):
        saved=json.loads(result)
        assert 'shaonvyin-2_out' in json.loads(spec)['voice']
        assert not {'acoustic','sing_timeline'}.intersection(saved['metrics'])
        path,=[p for p in root.rglob('output.mp3') if p.parent.name==job]
        pair=[path.with_name('dry.wav').read_bytes(),path.read_bytes()]
        assert all(sha(b)==saved[k+'_sha'] for k,b in zip(J.TRACKS,pair))
        print('identity',*[sha(b) for b in pair],sha(result.encode()),set(saved['versions'].values()),saved['analysis'])
        tracks=json.loads(encode({k:acoustic.measure(b,k) for k,b in zip(J.TRACKS,pair)}))
        print('duration',*[t['duration'] for t in tracks.values()])
        memoized={}
        def memo(part,dep,fn):
            key=(part,encode(dep))
            if key not in memoized: memoized[key]=encode(fn())
            return json.loads(memoized[key])
        for name,p in P.PRESETS.items():
            doc=E.analyse(pair,tracks,saved,True,p,memo)
            rows=doc['events']
            stamp=[cache.event_version,True,saved['versions']['dsp'],None,digest(encode([None,None]).encode())]
            key=cache.key(saved,'events',[stamp,p])
            item=db.execute('select payload,checksum from acoustic_cache where key=?',(key,)).fetchone()
            if item:
                payload,ch=item
                assert digest(payload.encode())==ch
                old=json.loads(payload)
                assert all(old[k]==v for k,v in doc.items()) and old['version']==cache.event_version and old['config']['values']==p
            counts=Counter((r['kind'],r['level']) for r in rows)
            totals[name]+=counts
            print(name,'cache=',bool(item),doc['offset'],doc['coverage'],len(rows),sum(r['level']<2 for r in rows))
            print('types',[(k,[counts[k,i] for i in range(3)]) for k in kinds if any(counts[k,i] for i in range(3))])
            print('texture',Counter((r['kind'],r['origin'],(r['high'] or {}).get('track'),r['level']) for r in rows if 'origin' in r))
            groups(rows,doc['duration'])
            if saved['output_sha'].startswith('4584f52e'):
                for a,b in windows: print(a,[brief(r) for r in rows if intersects(r,a,b)])
                for r in rows:
                    if any(intersects(r,a,b) for a,b in windows) and (r['kind']=='rough' or name=='balanced'):print(r['id'],r['evidence'])
            elif name=='balanced':
                print([brief(r) for r in rows if r['kind']=='rough'])
        aligned,comp,_,_=memo('foundation',[],None)
        print('mapped',comp.get('offset'),[(a[0],b[0]) for a,b in comp['segments']])
        if saved['output_sha'].startswith('4584f52e') and 'deep' in sys.argv: detail(pair,tracks,comp,saved,memo)
    for name,c in totals.items():print(name,[tuple(c[k,i] for i in range(3)) for k in kinds],sum(c.values()),sum(c[k,i] for k in kinds for i in range(2)))
if __name__=='__main__' and 'deep' not in sys.argv and 'history' not in sys.argv:
    fingerprint()
    songs()

def past():
    base=history/'p02-rerender-a2e565e'
    inv={r['path']:r['sha256'] for r in csv.DictReader((history/'inventory.csv').open(encoding='utf-8-sig'))}
    def verified(p):
        b=p.read_bytes()
        assert sha(b)==inv[p.relative_to(history).as_posix()]
        return b
    for path,prefix,report,vote in [('unseen-r5','listen','human-review','review'),('mixed-r1','types','types-review','types')]:
        folder=base/path
        resp=verified(folder/(report+'.json'))
        data=json.loads(resp)
        page=verified(folder/(prefix+'.html'))
        key=verified(folder/(prefix+'-key.json'))
        votes=verified(history/'votes'/f"{vote}-{data['batch']}.json")
        print(report,sha(resp),[sha(obj)==data[t+'_sha256'] for obj,t in zip((page,key,votes),('page','key','votes'))])
        pack=json.loads(page.decode().split('id="pack">',1)[1].split('</script>',1)[0])
        answers=json.loads(votes)['answers']
        assert json.loads(key)['batch']==data['batch']==pack['batch']
        for i,(q,k) in enumerate(zip(pack['items'],json.loads(key)['items'],strict=True)):
            assert q['id']==k['id']
            assert [sha(base64.b64decode(s)) for s in q['audio']]==k['wav_sha256']
            if vote=='review':assert data['answers'][q['id']]==answers[q['id']]
            else:
                row=data['rows'][i]
                assert row['id']==q['id'] and row['types']==answers[q['id']]['types']
                assert all(row[x]==v for x,v in k.items())
                assert any(all(row[x]==v for x,v in a.items()) for a in intervals)
        if vote=='review':
            intervals=data['intervals']
            print('prior',Counter(answers.values()),intervals)
    for n,q in enumerate(pack['items'],1):
        pcm,sr=cal.sf.read(io.BytesIO(base64.b64decode(q['audio'][0])))
        assert sr==16000 and sha(pcm.tobytes())==data['stimuli']['type-'+str(n)]['decoded_pcm_sha256']
        print('clip',n,[[(r['start'],r['end']) for r in cal.clicks(pcm,p)] for p in P.PRESETS.values()])
    results=cal.history(history)
    for preset in P.PRESETS:
        cases=[r for r in results if r['preset']==preset]
        print(preset,[(r['n'],r['prompts']) for r in cases if 'n' in r],Counter(bool(r['prompts']) for r in cases if 'control' in r))
    for group in ['new3','new4']:
        source,output=sorted((base/'recordings'/group).glob('*.wav'),key=lambda p:len(p.name))
        x,y=[verified(p) for p in (source,output)]
        print(group,sha(x),sha(y))
        signal,sr=cal.sf.read(io.BytesIO(y),dtype='float32',always_2d=True)
        signal=cal.resample_deterministic(signal.mean(axis=1),sr,16000)
        hp=sosfiltfilt(butter(4,3500,fs=16000,btype='highpass',output='sos'),signal.astype('float32').astype(float))
        rms=np.sqrt(np.mean(hp[:len(hp)//32*32].reshape(-1,32)**2,axis=1)+1e-12)
        floor=np.clip(np.percentile(rms,80)*2.2,.015,.085)
        ratio=rms/median_filter(rms,21,mode='nearest')
        def mono(raw):
            v,s=cal.sf.read(io.BytesIO(raw),dtype='float32',always_2d=True)
            print('input',s,v.shape)
            buf=io.BytesIO()
            cal.sf.write(buf,cal.resample_deterministic(v.mean(axis=1),s,16000),16000,format='WAV',subtype='FLOAT')
            return buf.getvalue()
        risk=__import__('vc_eval.ai_judge.risk',fromlist=['assess']).assess(mono(x),mono(y),local_evidence=True)
        print('reason',risk.get('reason'))
        print('floor',floor,'risk',risk.get('status'),risk.get('offset_sec'))
        area=risk.get('partial',risk)
        full=[cal.clicks(signal,p) for p in P.PRESETS.values()]
        for z in intervals:
            if z['g']==group and z['vote']!='issue':
                print('other',z['questions'],z['vote'],[[r['start'] for r in rr if intersects(r,z['start']*1000,z['end']*1000)] for rr in full])
        from vc_eval.ai_judge.risk import decode
        sx=decode(mono(x))
        sy=decode(mono(y))
        aligned=E.mapping(sx,sy)
        dual,status=E.dual(sx,sy,aligned)
        print('projection',E.project(aligned,1390,1420),E.project(aligned,1210,1470),[(a[0],b[0]) for a,b in aligned['segments'] if a[0]<3000])
        print('A1+dual on mono proxy',aligned.get('offset'),status,[brief(r) for r in dual])
        for row in data['rows']:
            if row['g']!=group:continue
            a,b=[round(row[t]*1000) for t in ['start','end']]
            cut=cal.sf.read(io.BytesIO(base64.b64decode(pack['items'][row['n']-1]['audio'][0])))[0]
            part=signal[a*16:b*16]
            n=min(len(part),len(cut))
            print('zero lag sample correlation',row['n'],len(cut),len(part),float(np.corrcoef(cut[:n],part[:n])[0,1]))
            mask=(np.arange(len(rms))*2>=a)&(np.arange(len(rms))*2<b)&(rms>floor)
            print(row['n'],row['types'],int(mask.sum()),round(float(max(ratio[mask],default=0)),3),
                  [(i*2,j*2) for i,j in _runs((ratio>4)&(rms>floor),1) if i*2<b and j*2>a],
                  [(k,r['kind'],r['start'],r['end'],r.get('screen')) for k in ['events','deferred'] for r in (area.get(k) or []) if r['start']*1000<b and r['end']*1000>a])
if __name__=='__main__' and 'history' in sys.argv: past()

def detail(pair,tracks,comp,saved,memo):
    def read(i):
        data,sr=E.decode(pair[i],i==1)
        return resample_poly(data.mean(axis=1),16000,sr)
    x,y=read(0),read(1)
    d,o=tracks['dry'],tracks['output']
    pp=acoustic.texture(y,o['pitch'])
    dd=acoustic.texture(x,d['pitch'])
    score=median_filter(pp['rough'],3,mode='nearest')
    base=(pp['tonal']>.065)&(pp['rms']>.003)&(score>=.055)
    m=base&(pp['period']<.91)&((pp['period']<.86)|(pp['modulation']>.05))
    inside=lambda a,b:any(a<v and b>u for u,v in windows)
    print('runs >=3 frames',[(i*20,j*20) for i,j in _runs(m,3) if inside(i*20,j*20)])
    print('window gates')
    for a,b in windows+[(56160,62740),(62740,65320)]:
        s=slice(a//20,b//20)
        print(a,b,[int(v[s].sum()) for v in (pp['rms']>.003,(pp['rms']>.003)&(pp['tonal']>.065),base,base&(pp['period']<.91),m)])
    for a,b in [(1200,1280),(2620,2760),(60260,60400),(61220,61300),(64740,64860),(68900,69020)]:
        print('gate',a,b,'mapped',E.project(comp,a-100,b+100),'dry strength median',np.median(dd['rough'][a//20-2:b//20-2]))
        for i in range(a//20-1,b//20+1):
            j=i-2
            print(i*20,*[round(z,4) for z in (pp['rms'][i],pp['tonal'][i],score[i],pp['period'][i],pp['modulation'][i])],int(m[i]),o['pitch'][i],d['pitch'][j],round(dd['tonal'][j],3),round(dd['rms'][j],4))
    for overrides in [{},{'duration':100},{'duration':80},{'duration':60},{'period':.95},{'period':.94},{'contrast':.75},{'high':3},{'hf':.75},{'click':4},{'period':.95,'duration':80}]:
        p=P.resolve(dict(overrides=overrides))['values']
        rows=E.analyse(pair,tracks,saved,True,p,memo)['events']
        print('ablate',overrides,len(rows),sum(r['level']<2 for r in rows),[brief(r) for r in rows if r['kind']=='rough' and inside(r['start'],r['end'])])
        if not overrides:
            print('all rough',[(brief(r),r['evidence']) for r in rows if r['kind']=='rough'])
            for a,b in [(640,4760),(56160,62740),(62740,65320),(62740,66860),(66900,71020)]:
                print('event coverage',a,b,[(len(v),sum(any(intersects(r,t,t+1) for r in v) for t in range(a,b))) for v in [[r for r in rows if r['level']<=l and intersects(r,a,b)] for l in (1,2)]])
    print('pair statistics')
    for a,b in [(64300,64760),(64820,65280),(68980,69220),(64740,64860),(68900,69020),(0,71136)]:
        pairs=np.array([(d['pitch'][i-2],o['pitch'][i]) for i in range(max(2,a//20),b//20) if d['pitch'][i-2] and o['pitch'][i] and E.project(comp,i*20-32,i*20+32)])
        print(a,b,len(pairs),np.median(pairs,axis=0),np.median(12*np.log2(pairs[:,1]/pairs[:,0])))
if __name__=='__main__' and 'deep' in sys.argv:
    fingerprint()
    songs()
    fingerprint()
