"""Compare single changes to balanced in RAM on the reviewed singing pairs. No persistent writes."""
from D_probe import snapshot, root, sha, J, json, acoustic, encode, P, E, windows
from collections import Counter

def compare():
    db=snapshot()
    run,cfg=db.execute("select id,config from dry_runs").fetchone()
    assert json.loads(cfg)['scene']=='singing'
    knobs=[('base',0),('duration',100),('duration',80),('duration',140),
           ('period',.95),('period',.84),('contrast',.75),('high',3),('hf',.75),('click',4)]
    stats={k:Counter() for k in knobs}
    for job,result in db.execute("select id,result from dry_jobs where state='done' and run=? order by json_extract(result,'$.output_sha')",(run,)):
        saved=json.loads(result)
        path,=[p for p in root.rglob('output.mp3') if p.parent.name==job]
        pair=[path.with_name('dry.wav').read_bytes(),path.read_bytes()]
        assert all(sha(b)==saved[k+'_sha'] for k,b in zip(J.TRACKS,pair))
        tracks=json.loads(encode({k:acoustic.measure(b,k) for k,b in zip(J.TRACKS,pair)}))
        cache={}
        def memo(part,dep,fn):
            key=(part,encode(dep))
            if key not in cache:
                cache[key]=encode(fn())
            return json.loads(cache[key])
        for k,value in knobs:
            cfg=P.resolve(dict(preset='balanced',overrides={} if k=='base' else {k:value}))
            rows=E.analyse(pair,tracks,saved,True,cfg['values'],memo)['events']
            rough=[r for r in rows if r['kind']=='rough']
            visible=[r for r in rough if r['level']<2]
            counts=stats[k,value]
            counts.update(dict(pairs=1,all_rows=len(rows),rough=len(rough),visible=len(visible),
                               high=sum(bool(r.get('high')) for r in visible),
                               unknown=sum(r['origin']=='unknown' for r in visible)))
            if saved['output_sha'].startswith('4584f52e'):
                # Compare on the reviewed time axis, never charge overlapping feedback twice.
                print(k,value,[(r['start'],r['end'],r['level'],r['origin']) for r in rough
                     if any(r['start']<end and r['end']>start for start,end in windows)])
    for knob,counts in stats.items():
        print(knob,dict(counts))

if __name__=='__main__':
    compare()
