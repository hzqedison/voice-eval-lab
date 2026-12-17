"""Local, staged full-track evaluation. Keep digests and split keys away from listeners."""
from collections import defaultdict
import hashlib
import soundfile as sf
import json
from pathlib import Path
import re
import unicodedata

from vc_eval.workbench.listening import acoustic, events
from vc_eval.workbench.listening.acoustic_jobs import analysis_versions
from vc_eval.workbench.listening.acoustic_params import PRESETS, VERSION
from vc_eval.workbench.rendering import MAX_BYTES, MAX_SECONDS


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, ensure_ascii=False,
                      separators=(",", ":")).encode()


def read(path):
    def unique(pairs):
        obj = dict(pairs)
        check(len(obj) == len(pairs), "重复 JSON 键")
        return obj
    data = json.loads(Path(path).read_text("utf-8-sig"), object_pairs_hook=unique)
    canonical(data)
    return data


def write(path, obj):
    raw = canonical(obj)
    with path.open("xb") as f:
        f.write(raw)
    return digest(raw)


def verify(path, expected):
    data = read(path)
    check(digest(canonical(data)) == expected, "冻结摘要不匹配")
    return data


def manifest(records, seed):
    check(isinstance(records,list) and records, "清单为空")
    seen, parents, exposed, key = set(), {}, set(), []
    for row in records:
        check(isinstance(row,dict) and set(row)=={"source","dry","output","duration","exposed","scene"},
              "清单必须包含父组、双轨 SHA256、时长、场景及已暴露标记")
        check(isinstance(row["source"],str), "父组必须为字符串")
        source = unicodedata.normalize("NFKC",row["source"]).strip().casefold()
        check(source and type(row["exposed"]) is bool and row["scene"] in ("singing","speech")
              and type(row["duration"]) is int and 0 < row["duration"] <= MAX_SECONDS*1000,
              "父组、场景、暴露状态或时长无效")
        for k in ("dry","output"):
            check(isinstance(row[k],str) and re.fullmatch("[0-9a-fA-F]{64}",row[k].strip()), "需完整 SHA256")
        dry, output = (row[k].strip().lower() for k in ("dry","output"))
        check(output not in seen and output != dry, "重复成品或双轨相同")
        check(parents.setdefault(dry,source)==source, "同一干声分配给多个父组")
        seen.add(output)
        if row["exposed"]:
            exposed.add(source)
        key.append(dict(row,source=source,dry=dry,output=output,
                        id=digest(canonical([seed,source,dry,output,row["scene"],row["duration"]]))[:24]))
    check(not seen.intersection(parents), "同一摘要混用干声与成品")
    key.sort(key=lambda r:r["id"])
    for r in key:
        bucket = int(digest(f"{seed}/source/{r['source']}".encode()),16)%10
        r["split"] = ("development" if r["source"] in exposed or bucket < 6 else
                      "validation" if bucket < 8 else "holdout")
    return dict(key=key,blind=[dict(id=r["id"],start=0,end=r["duration"]) for r in key])


def policy():
    from .acoustic_calibration import SEED, POINT_MS, MIN_IOU, KINDS
    _, version, dependencies = analysis_versions()
    return dict(seed=SEED,version=VERSION,algorithm=version,dependencies=dependencies,
                presets=PRESETS,point_ms=POINT_MS,min_iou=MIN_IOU,kinds=list(KINDS),
                evaluator=[digest(p.read_bytes()) for p in (Path(__file__),Path(__file__).with_name("acoustic_calibration.py"))])


def media(path, expected):
    path = Path(path)
    check(path.is_file() and path.stat().st_size <= MAX_BYTES, "素材超过限制或丢失")
    data = path.read_bytes()
    check(digest(data)==expected.strip().lower(), "素材摘要不符")
    return data


def files(root, r):
    for k in ("dry","output"):
        media(root/"blind"/(r["id"]+"-"+k+".wav"), r["listen_"+k])
    return [media(root/"private"/(r["id"]+ext),r[k]) for k,ext in (("dry",".wav"),("output",".mp3"))]


def inapplicable(scene):
    return {"pitch"} if scene=="singing" else {"intonation","backing"}


def prepare(root, records, registry):
    spec = policy()
    pairs = {}
    rows = []
    for record in records:
        r = record.copy()
        paths = [r.pop(k+"_path") for k in ("dry","output")]
        rows.append(r)
        pairs[r["output"].strip().lower()] = paths
    data = manifest(rows,spec["seed"])
    check(canonical(manifest(registry,spec["seed"]))==canonical(data),
          "双轨或父组与独立任务清单不符")
    root.mkdir(parents=True,exist_ok=False)
    (root/"private").mkdir()
    folder = root/"blind"
    folder.mkdir()
    parents, renders = {}, set()
    for r in data["key"]:
        for k,ext,path in zip(("dry","output"),(".wav",".mp3"),pairs[r["output"]]):
            raw = media(path,r[k])
            x, rate = acoustic.decode(raw,k=="output")
            pcm = hashlib.sha256(canonical([rate,x.shape]))
            pcm.update(memoryview(x).cast("B"))
            content = pcm.hexdigest()
            r["pcm_"+k] = content
            if k=="dry":
                check(parents.setdefault(content,r["source"])==r["source"],"相同干声采样不能拆分父组")
            else:
                check(content not in renders,"重复成品采样")
                renders.add(content)
                check(round(1000*len(x)/rate)==r["duration"],"成品时长不符")
            # Keep the actual decoder input private. Re-encode just the
            # decoded float samples, so source tags cannot identify a take.
            with (root/"private"/(r["id"]+ext)).open("xb") as f:
                f.write(raw)
            target = folder/(r["id"]+"-"+k+".wav")
            sf.write(target,x,rate,format="WAV",subtype="FLOAT")
            r["listen_"+k] = digest(target.read_bytes())
    token = write(root/"plan.json",dict(policy=spec,**data))
    blank = [dict(b,plan=token,track="output",unit="event",reviewed=False,adjudicator="",events=[],
                  unknown={k:None for k in spec["kinds"] if k not in inapplicable(r["scene"])})
             for b,r in zip(data["blind"],data["key"])]
    write(folder/"labels.json",blank)
    return token


def validate_labels(plan, labels):
    from .acoustic_calibration import evaluate
    check(isinstance(labels,list) and len(labels)==len(plan["key"]),"需逐首完整标注")
    index = {r["id"]:r for r in labels}
    token = digest(canonical(plan))
    for b,identity in zip(plan["blind"],plan["key"]):
        disabled = inapplicable(identity["scene"])
        r = index.get(b["id"])
        check(r and r.get("plan")==token and set(r)==set(b)|{"plan","track","unit","reviewed","adjudicator","events","unknown"}
              and all(canonical(r[k])==canonical(v) for k,v in b.items()) and r["reviewed"] is True
              and r["track"]=="output" and r["unit"]=="event" and isinstance(r["adjudicator"],str)
              and r["adjudicator"].strip(), "缺少全程复听或仲裁，禁止使用复听窗")
        check(isinstance(r["unknown"],dict) and set(r["unknown"])==set(plan["policy"]["kinds"])-disabled
              and all(isinstance(v,list) for v in r["unknown"].values()),"逐类确认未知区，空数组代表完整可判")
        check(isinstance(r["events"],list),"事件列表无效")
        for e in r["events"]:
            check(isinstance(e,dict) and set(e)=={"kind","start","end","id","track"} and e["track"]=="output"
                  and isinstance(e["id"],str) and e["id"].strip() and e["kind"] in r["unknown"]
                  and (e["end"] is None)==(e["kind"] in ("click","level")), "仅接受成品轴原始事件")
        masks = dict(r["unknown"], **{k:[[0,b["end"]]] for k in disabled})
        valid = evaluate(b["end"],r["events"],[],masks)
        check(not any(v["excluded_truth"] for v in valid["all"]["types"].values()),
              "人工事件越界或落入未知区")
        for e in r["events"]:
            check(not any(e["start"]<y and (e["end"] or e["start"]+1)>x
                          for x,y in r["unknown"][e["kind"]]),"人工真值与不可判区相交")
        index[b["id"]] = dict(r,unknown=masks)
    return index


def seal(root, plan_digest):
    plan = verify(root/"plan.json",plan_digest)
    check(plan["policy"]==policy(),"计划版本漂移")
    for r in plan["key"]:
        files(root,r)
    labels = read(root/"blind"/"labels.json")
    validate_labels(plan,labels)
    return write(root/"truth.json",dict(plan=plan_digest,labels=labels))


def load_truth(root, expected):
    sealed = verify(root/"truth.json",expected)
    plan = verify(root/"plan.json",sealed["plan"])
    check(plan["policy"]==policy(),"计划版本漂移")
    return plan,validate_labels(plan,sealed["labels"])


def predict(root, truth_digest):
    plan,_ = load_truth(root,truth_digest)
    results = []
    for r in plan["key"]:
        pair = files(root,r)
        tracks = {k:acoustic.measure(raw,k) for k,raw in zip(("dry","output"),pair)}
        cache = {}

        def memo(key,args,compute):
            token = (key,canonical(args))
            if token not in cache:
                cache[token] = canonical(compute())
            return json.loads(cache[token])

        for name,params in PRESETS.items():
            report = events.analyse(pair,tracks,{},r["scene"]=="singing",params,memo)
            check(report["duration"]==r["duration"],"时间轴不符")
            rows = [dict(id=e["id"],kind=e["kind"],start=e["start"],end=e["end"],
                         level=e["level"],track=e["track"]) for e in report["events"]]
            results.append(dict(identity=r,preset=name,params=params,events=rows,coverage=report["coverage"]))
    check(plan["policy"]==policy(),"计算期间版本漂移")
    return write(root/"predictions.json",dict(truth=truth_digest,results=results))


def summarize(records):
    """Micro-average within a split, scene, preset and event type only."""
    from .acoustic_calibration import KINDS
    duration = sum(r["duration"] for r in records)
    result = dict(recordings=len(records),duration=duration)
    for arm in ("all","visible"):
        data = [r[arm] for r in records]
        stats = {}
        for kind in KINDS:
            values = [d["types"][kind] for d in data]
            if not values[0].get("applicable",True):
                stats[kind] = dict(applicable=False,valid_ms=0,recall=None,precision=None,fp_min=None)
                continue
            row = {k:sum(v[k] for v in values) for k in (
                "valid_ms","unknown_ms","truth","candidates","matched","fp","fn","replay_ms","union_ms")}
            n = row["matched"]
            row.update(valid_minutes=row["valid_ms"]/60000,unknown_ratio=row["unknown_ms"]/duration,
                       recall=n/row["truth"] if row["truth"] else None,
                       precision=n/row["candidates"] if row["candidates"] else None,
                       fp_min=row["fp"]*60000/row["valid_ms"] if row["valid_ms"] else None,
                       point_abs_ms=[p for v in values for p in v["point_abs_ms"]],
                       boundary_ms=[p for v in values for p in v["boundary_ms"]])
            stats[kind] = row
        played = sum(d["replay_ms"] for d in data)
        result[arm] = dict(types=stats,replay_ms=played,union_ms=sum(d["union_ms"] for d in data),
                           seconds_per_min=60*played/duration)
    return result


def evaluate_frozen(root, truth_digest, predictions_digest):
    from .acoustic_calibration import evaluate
    plan, labels = load_truth(root, truth_digest)
    frozen = verify(root/"predictions.json",predictions_digest)
    check(frozen["truth"]==truth_digest, "预测对应另一真值版本")
    rows = frozen["results"]
    check(len(rows)==len(plan["key"])*len(PRESETS),"预设或录音不完整")
    groups = defaultdict(list)
    for i,r in enumerate(plan["key"]):
        files(root,r)
        truth = labels[r["id"]]
        for j,(name,params) in enumerate(PRESETS.items()):
            row = rows[i*len(PRESETS)+j]
            check(row["identity"]==r and row["preset"]==name and canonical(row["params"])==canonical(params)
                  and isinstance(row["coverage"],dict) and "dual" in row["coverage"],"预测身份、档位或覆盖不匹配")
            check(all(set(e)=={"kind","id","start","end","level","track"} for e in row["events"]),
                  "预测事件缺少身份或时间轴")
            stats = evaluate(r["duration"],truth["events"],row["events"],truth["unknown"])
            check(not any(x["reason"]=="out_of_bounds"
                          for v in stats["all"]["types"].values() for x in v["excluded_candidates"]),
                  "预测越界")
            for arm in ("all","visible"):
                for k in inapplicable(r["scene"]):
                    check(stats[arm]["types"][k]["count"]==0,"场景不适用事件")
                    stats[arm]["types"][k] = dict(applicable=False, valid_ms=0)
            stats.pop("valid_ms",None)
            stats.pop("unknown",None)
            stats.pop("unknown_ms",None)
            stats.pop("unknown_ratio",None)
            stats.update(id=r["id"],coverage=row["coverage"])
            groups[(r["split"],r["scene"],name)].append(stats)
    return dict(truth=truth_digest,predictions=predictions_digest,policy=plan["policy"],
                groups=[dict(split=k[0],scene=k[1],preset=k[2],summary=summarize(v),tracks=v)
                        for k,v in sorted(groups.items())])
