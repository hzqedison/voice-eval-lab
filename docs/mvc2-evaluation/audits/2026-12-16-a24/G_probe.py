"""G, offline audit. Run with -B from the repo root. No recordings/files needed."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from contextlib import redirect_stdout
from importlib.metadata import version
from itertools import permutations, product
from unittest.mock import patch
import hashlib
import io
import json
import subprocess
import numpy as np
from scripts.tools import acoustic_calibration as cal
from vc_eval.workbench.listening import events


def emit(tag, data):
    print(tag, json.dumps(data, ensure_ascii=True, sort_keys=True, allow_nan=False))


def snapshot():
    def files(*args):
        data = subprocess.check_output(["git", *args, "-z", "--", ".",
            ":(exclude)docs/mvc2-evaluation/audits/**"], cwd=ROOT)
        return set(data.decode().split("\0")) - {""}
    changed = files("diff", "--name-only", "e0713e1")
    other = files("ls-files", "-o", "--exclude-standard")
    # Only hash the expected source/doc files. Never scan personal data.
    material = []
    for name in sorted(changed | other):
        if Path(name).suffix not in {".js",".py",".md",".html",".css",".cjs",".yaml"}:
            raise ValueError("unexpected file type in worktree")
        material.append(name+" "+hashlib.sha256((ROOT/name).read_bytes()).hexdigest()+"\n")
    emit("snapshot", [len(changed), len(other), cal.sha("".join(material))])
    emit("runtime", [sys.version.split()[0], *[version(k) for k in
        ("numpy","scipy","soundfile","librosa")], subprocess.check_output(["node","-v"]).decode().strip()])


def ev(a, b=None, kind="click", level=0, **meta):
    return dict(events.event(kind,a,b,"G"), level=level, **meta)


def stat(t, c, u=(), kind="click", d=10000, arm="all"):
    row = cal.evaluate(d,t,c,u)[arm]["types"].get(kind)
    if row is None:
        return None
    return [row[k] for k in ("truth","candidates","matched","recall","precision",
                              "fp_min","point_abs_ms","boundary_ms")]


def identity():
    out = cal.sha("G-synthetic")
    rows = [dict(source="parent"+suffix, output=x, duration=5000, seen=True)
            for suffix,x in [("",out),(" ",out.upper()),("","not-a-digest")]]
    m = cal.manifest(rows)
    emit("blind", [list(m),m["blind"][0],[(r["source"],r["split"],len(r["output"])) for r in m["key"]]])
    emit("source_alias", [(i,[cal.manifest([dict(rows[0],source=str(i)+s)])["key"][0]["split"]
                            for s in (""," ")]) for i in range(6)])
    emit("same_blind", m["blind"] == cal.manifest([dict(r,source="changed") for r in rows])["blind"])
    try:
        cal.manifest(rows+[rows[0]])
    except ValueError:
        emit("exact_duplicate","rejected")
    def cli(**overrides):
        item = dict(duration=5000, truth=[ev(100)], unknown=[],
                    predictions={"balanced":[ev(100)],"wrong":[]})
        item.update(overrides)
        f = io.StringIO()
        # Use the actual main() parser and serializer, replace just the JSON read.
        with patch.object(sys,"argv",["cal","evaluate","fake.json"]), \
             patch.object(Path,"read_text",return_value=json.dumps(item)),redirect_stdout(f):
            cal.main()
        return json.loads(f.getvalue())
    a = cli()
    b = cli(id="other", source="B", output=cal.sha("wrong"), split="development",
            version="old", params={"click":4}, point_ms=0, preliminary=True,
            dependencies={"scipy":"0"}, coverage="failed", scene="singing")
    emit("cli", [a==b, sorted(a),a["version"],a["point_ms"],list(a["result"]),
                 b["result"]["balanced"]["visible"]["types"]["click"]["recall"],
                 cli(predictions={})["result"]])


def scores():
    p = ev(100)
    emit("ms79_80_81",[stat([p],[ev(i)]) for i in (179,180,181)])
    r = ev(100,1100,"rough")
    emit("iou", [stat([r],[ev(100,b,"rough")],kind="rough") for b in (399,400,401)])
    emit("point_interval", [stat([x],[y],kind="rough") for x,y in
                           [(ev(100,None,"rough"),r),(r,ev(100,None,"rough"))]])
    emit("assignment",stat([p,ev(200)],[ev(150),ev(220)]))
    emit("tie_error",stat([p,ev(150)],[ev(155),ev(170)]))
    emit("repeat", [stat(t,[p,p]) for t in ([p],[p,p])])
    emit("empty", [stat([],[]),stat([],[p]),stat([p],[]),stat([p],[p],[(0,10000)])])
    emit("cross_gap",stat([ev(100,None,"level")],[ev(180,None,"level")],[(101,180)],"level"))
    emit("edge", [stat([p],[p],[(x,x+1)]) for x in (99,100,101)])
    t = [p,ev(5000)]
    for tag,u in [("full",[]),("one_ms",[(5000,5001)]),("only_alert",[(200,10000)]),
                  ("nested",[(4000,6000),(4900,5100),(6000,7000)])]:
        z = cal.evaluate(10000,t,[p],u)
        emit(tag,[z["valid_ms"],z["unknown_ratio"],stat(t,[p],u)])
    emit("scope", [stat(t,[p],[(5000,5001)]),stat(t,[p]),stat([],[],d=90000)])
    emit("zero_valid",cal.evaluate(10000,[p],[p],[(0,10000)])["all"])
    emit("origin", [stat([dict(r,origin="added",high=True)],
          [dict(r,origin="shared",high=None,level=2)],kind="rough",arm=arm) for arm in ("all","visible")])
    emit("play_window", [stat([ev(1000,5000,k)],[ev(1000,5000,k)],kind=k) for k in ("rough","click")])
    emit("duration_mix",[stat([ev(1000,b,"rough")],[ev(1000,1300,"rough")],kind="rough")
                         for b in (None,2000,2001)])
    emit("bad_levels",[cal.evaluate(10000,[p],[dict(p,level=k)],[])["visible"]["count"]
                       for k in (-1, False, 1.5, 3)])
    for bad in (ev(-1),ev(0,10001),ev(400,400),ev(10000),ev(1.5)):
        try:
            cal.evaluate(10000,[],[bad],[])
        except ValueError:
            continue
        raise AssertionError(bad)
    emit("invalid_times","5 rejected")
    silent = stat([],[],d=90000)
    emit("pool_fp", [silent, stat([],[p])[5],60000/100000])


def clicks():
    for locations in ([1360],[1360,1560],[1360,1600],[2990]):
        x = np.zeros(48000)
        x[np.array(locations)*16] = .85
        raw = cal.clicks(x,cal.PRESETS["balanced"])
        prod,_ = events.baseline(x,{},only_clicks=True)
        human = [ev(a) for a in locations]
        emit("click"+str(locations), [[[r["start"],r["end"]] for r in rows] for rows in (raw,prod)]
             + [stat(human,prod,d=3000)])
        if locations == [1360]:
            emit("click_mask",[stat(human,prod,u,d=3000) for u in ([],[(1340,1341)])])
        if len(locations)==2:
            emit("click_history", [any(r["start"] < y and r["end"] > x for r in raw)
                                   for x,y in [(1420,1520),(locations[1]-5,locations[1]+5)]])
    rows = cal.synthetic()
    for name in cal.PRESETS:
        emit(name,[[r["kind"],r["amplitude"],r["start_error_ms"],r["end_error_ms"],r["candidates"]]
                   for r in rows if r["preset"]==name])
    emit("ratios", [round(60*x/143.952,5) for x in (81.34,97.38,133.44,91.636,99.356,136.376)])


def timeline():
    tied = [ev(2000,4000,"hiss"),ev(5000,9000,"rough"),ev(5000,5500,"buzz")]
    bridge = [ev(5000),ev(7500,level=2),ev(10000,level=1)]
    cases = []
    def compare(tag, rows, duration=12000, refs=False):
        selected = rows if refs else [r for r in rows if r["level"]<2]
        cases.append([tag,rows,duration,refs,cal.cost(selected,round(duration))])
    for perm in permutations(tied):
        compare("tied",perm)
        bare = [{k:r[k] for k in ("kind","start","end","level")} for r in perm]
        assert cal.cost(bare,12000)==15500
        compare("duplicate_id",[dict(r,id="same") for r in perm])
    for refs in (False,True):
        compare("bridge"+str(refs),bridge,15000,refs)
    compare("tracks",[ev(5000),ev(5000,track="dry")])
    compare("custom_id",[tied[0],dict(tied[1],id="A"),dict(tied[2],id="a")])
    compare("invalid_level",[ev(5000,level=3)])
    compare("touching",[ev(0),ev(4000)])
    compare("cap",[ev(t) for t in (2000,5000,8000,11000)],13000)
    compare("long",[ev(2000,14000,"rough")],16000)
    for d in (12000,12000.25):
        compare("tail"+str(d),[ev(4000,None,"level"),ev(7900,None,"level"),ev(10500,None,"level")],d)
    kinds="click clip level metallic pitch intonation backing breath tail_burst rebound extra_voicing rough hiss buzz crackle".split()
    for k,j in product(kinds,repeat=2):
        compare("matrix",[tied[0],ev(5000,9000,k),ev(5000,5500,j)])
    js = """
const {groupEvents}=require('./vc_eval/workbench/static/timeline.js');
const items=JSON.parse(require('fs').readFileSync(0,'utf8'));
console.log(JSON.stringify([Intl.Collator().resolvedOptions().locale,items.map(([tag,r,d,refs])=>{
 const g=groupEvents(r,d,2000,refs,"");return [g.length,g.reduce((n,x)=>n+x.b-x.a,0)];
})]));
"""
    locale, result = json.loads(subprocess.check_output(["node","-e",js],cwd=ROOT,
                                 input=json.dumps(cases).encode()))
    summary = {}
    for (tag,_,_,_,cost),(count,js_cost) in zip(cases,result):
        summary.setdefault(tag,set()).add((cost,count,js_cost))
    emit("timeline",[locale,len(cases),{k:sorted(v) for k,v in summary.items()}])
    emit("visible_bridge", [stat([bridge[1]],bridge,d=15000,arm=arm) for arm in ("all","visible")])


def more():
    # Enumerate partial matchings without scipy as an independent oracle.
    from itertools import combinations
    def best(a,b):
        if not a:
            return (0,0)
        opts = [best(a[1:],b)]
        for j,x in enumerate(b):
            err = abs(a[0]-x)
            if err<=80:
                n,s = best(a[1:],b[:j]+b[j+1:])
                opts.append((n+1,s-err))
        return max(opts)
    grid = [c for i in range(1,4) for c in combinations([0,20,79,80,81,160],i)]
    wrong = 0
    for a,b in product(grid,repeat=2):
        row = stat(list(map(ev,a)),list(map(ev,b)))
        wrong += (row[2],-sum(row[6])) != best(a,b)
    emit("oracle",[len(grid)**2,wrong])
    # Comparing known full coverage with a gap for only one task.
    t = [ev(100),ev(5000),ev(5000,5500,"intonation")]
    c = [ev(100)]
    for u in ([],[(4900,5600)]):
        emit("one_mask",[u,stat(t,c,u),stat(t,c,u,"intonation")])
    r = ev(1000,1400,"rough")
    emit("truth_shape",[stat([dict(r,end=b)],[ev(1000,1100,"rough")],kind="rough") for b in (1400,None)])
    emit("fake_click_window",stat([ev(1000,5000)],[ev(1000,1050)]))
    emit("wrong_track",stat([ev(100)],[ev(100,track="dry")]))
    emit("silent_types",cal.evaluate(90000,[],[],[])["all"])
    a,b = ev(5000),ev(5100,5200,"rough")
    emit("by_type_ms",[cal.cost(x,10000) for x in ([a],[b],[a,b])])
    m = cal.manifest([dict(source=s,output=h,duration=3000,seen=True) for s,h in
                      [("1",cal.sha("ab")),("1 ",cal.sha("ab").upper())]])
    emit("alias_joint",sorted([r["source"],r["split"]] for r in m["key"]))
    # One same-preset comparison of complete versus missing human truth.
    emit("miss_omitted",[stat(t,[ev(100)]) for t in ([ev(100),ev(5000)],[ev(100)])])
    emit("consensus",[stat([ev(100),ev(100)],[ev(100)])])
    try:
        cal.evaluate(12000.25,[],[],[])
    except ValueError:
        emit("fractional_duration","rejected")
    for a,b in [(-1,1),(1,1),(1,10001),(True,10),(0,0.5)]:
        try:
            cal.evaluate(10000,[],[],[(a,b)])
        except ValueError:
            continue
        raise AssertionError((a,b))
    emit("invalid_masks","5 rejected")


if __name__ == "__main__":
    snapshot()
    identity()
    scores()
    timeline()
    more()
    clicks()
