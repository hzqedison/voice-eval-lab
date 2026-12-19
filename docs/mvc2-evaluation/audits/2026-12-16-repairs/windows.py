"""Read-only, local development check. Never load answers or write audio."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / '2026-12-16-a24'))
from D_probe import snapshot, root, sha, J, acoustic, encode, P, E, windows
from collections import Counter
from scipy.signal import resample_poly
import numpy as np


def pairs():
    db = snapshot()
    for job, raw in db.execute("select id,result from dry_jobs where state='done' order by json_extract(result,'$.output_sha')"):
        saved = json.loads(raw)
        path, = [p for p in root.rglob("output.mp3") if p.parent.name == job]
        pair = [path.with_name('dry.wav').read_bytes(), path.read_bytes()]
        assert all(sha(b) == saved[k+'_sha'] for k,b in zip(J.TRACKS,pair))
        yield saved, pair


def check():
    for saved, pair in pairs():
        tracks = {k:acoustic.measure(b,k) for k,b in zip(J.TRACKS,pair)}
        cfg = P.resolve(dict(preset='balanced'))
        result = E.analyse(pair, tracks, saved, True, cfg['values'])
        rows = result['events']
        print(saved['output_sha'][:8], len(rows), sum(r['level']<2 for r in rows),
              Counter(r['level'] for r in rows if r['kind']=='rough'), result['coverage'].get('intonation'))
        if saved['output_sha'].startswith('4584f52e'):
            for a,b in windows:
                print(a,b,[(r["start"],r["end"],r["level"],r["origin"]) for r in rows
                      if r['kind']=='rough' and a<r['end'] and b>r['start']])
            if '--detail' in sys.argv:
                samples = []
                for i,b in enumerate(pair):
                    y,rate = E.decode(b,i==1)
                    samples.append(resample_poly(y.mean(axis=1),16000,rate))
                out = tracks['output']
                for r in E.candidates(acoustic.texture(samples[1],out['pitch']),dict(cfg['values'],duration=80),["rough"]):
                    if any(a<r['end'] and b>r['start'] for a,b in windows):
                        a,b=r['start'],r['end']
                        r['dry']=[a+result['offset'],b+result['offset']]
                        print(a,b,E.rough_context(*samples,out,r),out['pitch'][a//20:b//20])
                        print('near',E.local_clarity(samples[1],max(0,a-360),a-60),E.local_clarity(samples[1],b+60,b+360))


if __name__=='__main__':
    check()
