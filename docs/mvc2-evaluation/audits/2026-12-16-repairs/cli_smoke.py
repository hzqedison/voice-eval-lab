"""A synthetic-only CLI round trip. No development/holdout labels are created."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
import soundfile as sf

sys.path.insert(0,str(Path(__file__).resolve().parents[4]))
from scripts.tools import acoustic_blind as blind


def run(*args, reject=False):
    p=subprocess.run([sys.executable,"-B","-m","scripts.tools.acoustic_calibration",*args],
                     capture_output=True,encoding="utf-8")
    if reject:
        assert p.returncode and "ValueError" in p.stderr, p.stderr
        return
    assert p.returncode==0,p.stderr
    return json.loads(p.stdout)["result"]


with TemporaryDirectory() as d:
    base=Path(d)
    root=base/"round"
    registry, records=[],[]
    for i in range(2):
        r=dict(source="synth",scene="singing",duration=2000,exposed=True)
        paths={}
        for k,ext in (("dry","wav"),("output","mp3")):
            f=base/f"{i}-{k}.{ext}"
            sf.write(f,.08*np.sin(np.arange(96000)*(.03+(.004*i if k=="output" else 0))),48000)
            r[k]=blind.digest(f.read_bytes())
            paths[k+"_path"]=str(f)
        registry.append(r)
        records.append(dict(r,**paths))
    digest=blind.write(base/"registry.json",registry)
    blind.write(base/"records.json",records)
    p=run("prepare",base/"records.json","--registry",base/"registry.json","--registry-digest",digest,"--root",root)
    file=root/"blind"/"labels.json"
    run("seal","--root",root,"--plan",p["plan"],reject=True)
    rows=blind.read(file)
    for r in rows:
        r.update(reviewed=True,adjudicator="synthetic")
        r["unknown"]={k:[] for k in r["unknown"]}
    rows[0]["events"]=[dict(id="synthetic",track="output",kind="rough",start=600,end=800)]
    file.write_bytes(blind.canonical(rows))
    truth=run("seal","--root",root,"--plan",p["plan"])["truth"]
    pred=run("predict","--root",root,"--truth",truth)["predictions"]
    args=["evaluate","--root",root,"--truth",truth,"--predictions"]
    run(*args,"0"*64,reject=True)
    report=run(*args,pred)
    assert len(report["groups"])==3
    for group in report["groups"]:
        for arm in ("all","visible"):
            data=group["summary"][arm]["types"]
            assert data["rough"]["truth"]==1 and data["rough"]["valid_ms"]==4000
            assert data["pitch"]["applicable"] is False
    print("Synthetic CLI: 2 tracks x 3 presets x 2 arms. Empty truth and mismatched digest rejected.")
