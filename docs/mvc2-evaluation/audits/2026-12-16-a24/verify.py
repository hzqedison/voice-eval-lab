import hashlib,json,sys,subprocess,platform
from pathlib import Path
from importlib.metadata import version
files=sorted(x for x in subprocess.check_output(["git","ls-files","--cached","--others","--exclude-standard","--","vc_eval","tests","scripts/local_run.py","scripts/tools/acoustic_calibration.py","openspec/changes/add-acoustic-timeline-analysis"],text=True).splitlines() if x.endswith((".py",".cjs",".js",".css",".html",".md",".yaml")) and Path(x).is_file())
table={p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in files}
digest=hashlib.sha256(json.dumps(table,sort_keys=True).encode()).hexdigest()
payload=dict(head=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),digest=digest,python=platform.python_version(),dependencies={p:version(p) for p in ["numpy","scipy","librosa","soundfile"]},files=table)
dest=Path("docs/mvc2-evaluation/audits/2026-12-16-a24/baseline.json")
old=json.loads(dest.read_text("utf-8"))
if old!=payload:
 print("Different fields", [k for k in payload if payload[k]!=old.get(k)])
 print("Different files", [k for k in sorted(set(table)|set(old["files"])) if table.get(k)!=old['files'].get(k)])
 sys.exit(1)
print(len(files),digest, payload["dependencies"])

delta=json.loads(dest.with_name("delta.json").read_text("utf8"))
names=set()
for args in [["diff","--name-only","-z",delta["base"]],["ls-files","--others","--exclude-standard","-z"]]:
 names.update(subprocess.check_output(["git",*args,"--",".",":(exclude)docs/mvc2-evaluation/audits"]).split(b"\0"))
names.discard(b"")
h=hashlib.sha256()
actual={}
for name in sorted(names):
 path=Path(name.decode())
 raw=hashlib.sha256(path.read_bytes()).digest() if path.is_file() else b"-"
 actual[path.as_posix()]=raw.hex()
 h.update(name+b"\0"+raw)
if actual!=delta["files"] or h.hexdigest()!=delta["digest"]:
 print("Delta changed:", sorted(k for k in set(actual)|set(delta["files"]) if actual.get(k)!=delta["files"].get(k)))
 sys.exit(1)
print("Delta OK",len(names),h.hexdigest())
