"""Local, append-only human judgments. Never update a dry report."""
import json
import time

from ..store import encode, uid
from .service import identifier, require

DIMENSIONS = "自然度 音色表现 清晰度 韵律 音高 动态 稳定性 综合听感".split()
MODES = ("debug", "independent", "review")
PAIR = ("run", "job", "dry_sha", "output_sha")
FEEDBACK = ("确认异常", "听感正常", "类型错误", "位置不准", "无法判断")


def text(value, limit):
    return isinstance(value, str) and len(value) <= limit


def rating(value):
    return type(value) is int and 1 <= value <= 5


def settings(value):
    require(isinstance(value, dict) and set(value) == {"alignment", "speed", "gains", "offset"})
    require(value["alignment"] in ("raw", "global", "manual", "dynamic"))
    require(type(value["speed"]) in (float, int) and .5 <= value["speed"] <= 2)
    require(value["offset"] is None or type(value["offset"]) is int and abs(value["offset"]) <= 3600000)
    gains = value["gains"]
    require(isinstance(gains, list) and len(gains) == 2 and
            all(type(x) in (float, int) and abs(x) <= 150 for x in gains))
    return value


def validate(data, result):
    require(isinstance(data, dict) and data.keys() <= {"note", "dims", "stars", "verdict", "marks"})
    require(len(encode(data).encode()) <= 512 * 1024, "本轮记录过大，请另开一轮")
    require(text(data.get("note", ""), 4000))
    require(data.get("verdict") in (None, "正常", "有异常", "无法判断"))
    require("stars" not in data or rating(data["stars"]))
    dims = data.get("dims", {})
    require(isinstance(dims, dict) and dims.keys() <= set(DIMENSIONS))
    require(all(rating(v) or v in ("无法判断", "不适用") for v in dims.values()))
    marks = data.get("marks", [])
    require(isinstance(marks, list) and len(marks) <= 300, "每轮最多保存 300 个标注")
    seen = set()
    for m in marks:
        require(isinstance(m, dict) and m.keys() <= {
            "id", "track", "start", "end", "tags", "severity", "impact", "shared", "note",
            "feedback", "detection", "merged", "basis", "captured"})
        if "captured" in m:
            settings(m["captured"])
        require(identifier(m["id"]) and m["id"] not in seen)
        seen.add(m["id"])
        require(m["track"] in ("dry", "output"))
        length = round(1000 * result["seconds" if m["track"] == "dry" else "length"])
        a, b = m["start"], m["end"]
        require(type(a) is int and 0 <= a <= length and
                (b is None or type(b) is int and a < b <= length), "标注超出音轨范围")
        require(text(m.get("note", ""), 2000) and m.get("severity", "") in ("", "轻微", "明显", "严重"))
        require(all(m.get(k, "") in ("", "是", "否", "无法判断") for k in ("shared", "impact")))
        tags = m.get("tags", [])
        require(isinstance(tags, list) and len(tags) <= 24 and all(text(v, 60) for v in tags))
        merged = m.get("merged", [])
        require(isinstance(merged, list) and len(merged) <= 300 and all(map(identifier, merged)))
        require(m.get("feedback", "") in ("", *FEEDBACK))
        if "detection" in m:
            snapshot = m["detection"]
            require(isinstance(snapshot, dict) and text(snapshot["version"], 128) and snapshot["version"])
            e = snapshot["event"]
            require(isinstance(e, dict) and text(e["kind"], 80) and e["track"] == "output"
                    and type(e["start"]) is int and 0 <= e["start"] <= round(result["length"] * 1000)
                    and (e["end"] is None or type(e["end"]) is int
                         and e["start"] <= e["end"] <= round(result["length"] * 1000)+1))
        else:
            require(not m.get("feedback"))


def coverage(data):
    values = list(data.get("dims", {}).values())
    return dict(filled=sum(map(rating, values)), missing=8-len(values),
                unknown=values.count("无法判断"), na=values.count("不适用"))


class Reviews:
    def __init__(self, service):
        self.service, self.db = service, service.db
        with self.db.lock, self.db.conn as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS human_round(
                  id TEXT PRIMARY KEY, run TEXT, job TEXT, dry_sha TEXT, output_sha TEXT,
                  author TEXT, isolated INTEGER, created REAL, mode TEXT);
                CREATE INDEX IF NOT EXISTS human_scope ON human_round(run,author,isolated,job);
                CREATE TABLE IF NOT EXISTS human_version(
                  round TEXT, revision INTEGER, created REAL, mode TEXT, settings TEXT,
                  data TEXT, restored INTEGER, filled INTEGER, PRIMARY KEY(round,revision));
                CREATE TABLE IF NOT EXISTS human_exposure(
                  run TEXT, job TEXT, dry_sha TEXT, output_sha TEXT, source TEXT, created REAL,
                  PRIMARY KEY(run,job,dry_sha,output_sha,source));
            """)

    def expose(self, pair, source):
        # This workstation may have multiple listeners. Conservatively retain first
        # known display on the workstation, without claiming who actually saw it.
        self.db.conn.execute("INSERT OR IGNORE INTO human_exposure VALUES(?,?,?,?,?,?)",
                             (*pair, source, time.time()))

    def file_stamp(self, job):
        base = self.service.dry.home / job
        def stamp(path):
            stat = path.stat()
            return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns
        return tuple(stamp(base / name) for name in ("dry.wav", "output.mp3"))

    def request(self, body):
        op = body["op"]
        if op in ("save", "restore"):
            # Keep file reads and any uncached alignment out of the DB transaction.
            with self.service.preview_lock:
                pair = self.service.pair(body)
                if op == "save":
                    from .evidence import capture_basis
                    settings(body["settings"])
                    data = json.loads(encode(body["data"]))
                    validate(data, self.service.check_job(body))
                    prev = {}
                    if body.get("id"):
                        current = self.request(dict(body, op="read"))
                        require(current["revision"] == body["revision"], "评价版本冲突，请刷新后再编辑")
                        prev = {m["id"]: m for m in current["data"].get("marks", [])}
                    if body.get("origin") is not None:
                        origin = body["origin"]
                        require(body.get("id") and body["revision"] == 0 and isinstance(origin, dict)
                                and identifier(origin.get("id")) and type(origin.get("revision")) is int
                                and origin["revision"] > 0)
                        # Validate author, pair and mode before retrieving the exact
                        # superseded revision. Don't trust projection data from JS.
                        self.request(dict(body, op="read", id=origin["id"]))
                        old = self.version(origin["id"], origin["revision"])
                        prev = {m["id"]:m for m in old["data"].get("marks", [])}
                    capture_basis(self.service, pair, body, data, prev)
                    body = dict(body, data=data)
                del pair
                # Initial alignment can take seconds. Verify again after it, then
                # check the file metadata immediately before inserting the row.
                stamp = self.file_stamp(body["job"])
                self.service.pair(body)
        with self.db.lock, self.db.conn as conn:
            if op == "report":
                require(identifier(body["run"]))
                for row in self.db.query("SELECT id,result FROM dry_jobs WHERE run=? AND result IS NOT NULL",
                                         body["run"]):
                    item = json.loads(row["result"])
                    if item.get("dry_sha") and item.get("output_sha"):
                        self.expose((body["run"], row["id"], item["dry_sha"], item["output_sha"]), "report")
                return {}
            result = self.service.check_job(body)
            pair = tuple(body[k] for k in PAIR)
            mode, author = body["mode"], body["author"]
            require(mode in MODES and text(author, 48) and author.strip() == author and author, "请填写评价人")
            isolated = mode == "independent"
            scope = (*pair, author, isolated)
            if op == "expose":
                require(body["source"] in ("diagnostics", "reveal", "history"))
                self.expose(pair, body["source"])
                return {}
            require(op in ("enter", "read", "new", "save", "restore"))
            rounds = self.db.query("""SELECT id,created,mode FROM human_round
                WHERE run=? AND job=? AND dry_sha=? AND output_sha=? AND author=? AND isolated=?
                ORDER BY rowid DESC""", *scope)
            if op == "enter":
                require(isolated)
                if rounds:
                    return {"choose": True}
                op = "read"
            rid = body.get("id")
            if rid is not None:
                require(identifier(rid) and any(r["id"] == rid for r in rounds), "评价轮次已变化")
            if op == "save" and not rid:
                require(not rounds, "评价版本冲突，请刷新后再编辑")
            if op == "new" or (op == "save" and not rid):
                rid = uid()
                created = time.time()
                conn.execute("INSERT INTO human_round VALUES(?,?,?,?,?,?,?,?,?)", (rid, *scope, created, mode))
                rounds.insert(0, dict(id=rid, created=created, mode=mode))
            elif op == "read" and not rid and rounds:
                rid = rounds[0]["id"]
            if op in ("save", "restore"):
                require(rid and type(body["revision"]) is int)
                last = conn.execute("SELECT COALESCE(MAX(revision),0) FROM human_version WHERE round=?",
                                    (rid,)).fetchone()[0]
                require(last == body["revision"], "评价版本冲突，请刷新后再编辑")
                target = None
                if op == "restore":
                    target = body["target"]
                    require(type(target) is int and 0 <= target <= last)
                    data = self.version(rid, target)["data"] if target else {}
                else:
                    data = body["data"]
                validate(data, result)
                if op == "save" and last:
                    before = self.version(rid, last)["data"]
                    prior = {m["id"]: m.get("detection") for m in before.get("marks", [])}
                    for m in data.get("marks", []):
                        require(m["id"] not in prior or prior[m["id"]] == m.get("detection"),
                                "原始检测快照不能修改")
                require(stamp == self.file_stamp(body["job"]), "音频已变更")
                conn.execute("INSERT INTO human_version VALUES(?,?,?,?,?,?,?,?)",
                             (rid, last+1, time.time(), mode, encode(settings(body["settings"])),
                              encode(data), target, int(any(data.values()))))
                require(stamp == self.file_stamp(body["job"]), "音频已变更")
            history = self.db.query("""SELECT revision,revision-1 AS previous,created,mode,restored
                FROM human_version WHERE round=? ORDER BY revision DESC""", rid)
            rev = history[0]["revision"] if history else 0
            data = self.version(rid, rev)["data"] if rev else {}
            exposures = self.db.query("""SELECT source,created FROM human_exposure
                WHERE run=? AND job=? AND dry_sha=? AND output_sha=? ORDER BY created""", *pair)
            progress = {}
            for row in self.db.query("""SELECT r.job,r.dry_sha,r.output_sha,v.filled
                FROM human_round r JOIN human_version v ON r.id=v.round
                WHERE r.run=? AND r.author=? AND r.isolated=? AND v.revision=(
                  SELECT MAX(revision) FROM human_version WHERE round=r.id)""", pair[0], author, isolated):
                if row["filled"]:
                    progress[row["job"]] = [row["dry_sha"], row["output_sha"]]
            return dict(id=rid, revision=rev, data=data, coverage=coverage(data), rounds=rounds,
                        history=history, exposures=exposures, progress=progress, version=self.service.version,
                        settings=self.version(rid, rev)["settings"] if rev else None)

    def version(self, rid, rev):
        row = self.db.query("SELECT * FROM human_version WHERE round=? AND revision=?", rid, rev)
        require(row, "未找到此版本")
        value = row[0]
        for k in ("settings", "data"):
            value[k] = json.loads(value[k])
        return value
