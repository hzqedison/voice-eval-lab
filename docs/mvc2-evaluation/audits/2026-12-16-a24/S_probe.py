"""Offline audit. Run from repository root with -B -X utf8. No audio files."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from vc_eval.workbench.listening import events as E
from vc_eval.metrics_sing_pitch import detect_singing_accompaniment_or_reverb as check, extract_singing_frames

roots = ["vc_eval", "tests", "scripts", "openspec/changes/add-acoustic-timeline-analysis"]
def git(*args):
    return subprocess.check_output(["git", *args, "--", *roots], text=True).splitlines()

files = sorted(set(git("diff", "--name-only", "e0713e1") + git("ls-files", "-o", "--exclude-standard")))
h = hashlib.sha256()
for f in files:
    if Path(f).suffix in {".py", ".js", ".cjs", ".html", ".css", ".md", ".yaml"}:
        h.update(f.encode() + b"\0" + hashlib.sha256(Path(f).read_bytes()).digest())
print("delta", len(files), h.hexdigest())

def label(r):
    return str(r["level"]) + r["confidence"]

kinds = "click clip level metallic pitch intonation backing breath tail_burst rebound extra_voicing rough hiss buzz crackle".split()
print("factory", {k: label(E.event(k, 0, 20, "probe")) for k in kinds})
# Counterfactual only; override the in-memory priority table, never detector inputs.
for level in range(3):
    with patch.dict(E.PRIORITY, dict.fromkeys(kinds, level)):
        print("level only", level, {label(E.event(k, 0, 20, "probe")) for k in kinds})
for k, minimum in E.TEXTURE_MIN.items():
    base = E.event(k, 400, 520, "probe", evidence=dict(strength=2*minimum, period=.6, modulation=.2))
    base["origin"] = "unknown"
    for ratio in (None, 0, 1, 2, 3):
        row = dict(base, evidence=base["evidence"].copy())
        keep = ratio is None or E.classify(row, [400,520], 2*minimum, ratio*minimum, (2-ratio)*minimum)
        print(k, ratio, (row["origin"], label(row)) if keep else "drop")
weak = E.event("rough", 400, 520, "probe", evidence=dict(strength=.11, period=.6, modulation=.2))
weak["origin"] = "unknown"
for c in ({}, dict(cpps_db=7, hnr_db=9)):
    r = dict(weak, evidence=weak["evidence"].copy())
    E.rank_rough(r, dict(voiced=5, frames=6, weak_start=True, swing_db=15, **c))
    print("rough clarity", c, label(r))
    if not c:
        weak_display = r

t = np.arange(32000)/16000
tone = .08*np.sin(2*np.pi*440*t)
noise = np.random.default_rng(24).normal(0, .05, len(t))
display = []
for name, y in [("tone", tone), ("short", noise[:1600]), ("bass", .08*np.sin(2*np.pi*60*t)),
                ("mix", np.where(t<.28, noise*np.where(t<.06, 1, .1), tone)), ("noise", noise)]:
    stats = check(y)
    rows = E.backing(y)
    print(name, "low_per", int(sum(extract_singing_frames(y)["nacf"] < .30)) if len(y) >= 2048 else None,
          stats, [(label(r), r["evidence"]) for r in rows])
    display.extend(rows)

dry = np.full(200, 220.)
out = dry.copy()
out[40:52] *= 2**(7/12)
for interference in ([], rows):
    result, meta = E.intonation(dry, out, dict(segments=[[[0,0],[4000,4000]]], offset=0), interference=interference)
    print("interference", bool(interference), meta, [(label(r), r["evidence"]) for r in result])

# Execute the shipped filtering and detail functions, substituting only DOM, playback and layer changes.
js = r"""
const fs=require("fs"), dir="vc_eval/workbench/static/";
const Timeline=require("./"+dir+"timeline.js");
const document={createElement:()=>({append(...xs){this.parts=xs},replaceChildren(){}})};
const Review=new Function("document","Timeline",fs.readFileSync(dir+"acoustic.js","utf8")+"\nreturn ReviewList")(document,Timeline);
const detail={append(p){if(p.parts)console.log(p.parts.map(x=>x.textContent??x).join(" | "))},replaceChildren(){}};
const rows=JSON.parse(fs.readFileSync(0,"utf8"));
for(const r of rows){
  const group=all=>Timeline.groupEvents([r],4000,2000,all,"");
  console.log("default",group(false).length);
  Review.prototype.select.call({get:()=>detail,panel:{follow(){}},play(){}},group(true)[0]);
}
"""
display += [dict(display[-1], confidence="高"), weak_display]
print(subprocess.check_output(["node", "-e", js], input=json.dumps(display), encoding="utf8"))
