"""Content-checked local WAV library and durable experiment records."""
from __future__ import annotations

import hashlib
import io
import itertools
import json
import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path

import soundfile as sf


def uid():
    return uuid.uuid4().hex


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False)


def label(s, limit=180):
    if not isinstance(s, str) or not s.strip() or len(s) > limit or any(ord(c) < 32 for c in s):
        raise ValueError("请检查名称或标签长度")
    return s.strip()


def pairs(versions, mode, base, selected):
    if not 2 <= len(versions) <= 32 or len(set(versions)) != len(versions) or base not in versions:
        raise ValueError("请提供 2–32 个不同版本，并选取基线")
    if mode == "base":
        return [[base, v] for v in versions if v != base]
    if mode == "all":
        return [list(p) for p in itertools.combinations(versions, 2)]
    if mode != "custom" or not isinstance(selected, list) or not selected:
        raise ValueError("至少选择一对版本")
    seen = set()
    for pair in selected:
        if not isinstance(pair, list) or len(pair) != 2 or any(v not in versions for v in pair):
            raise ValueError("未知的对比版本")
        key = frozenset(pair)
        if len(key) != 2 or key in seen:
            raise ValueError("对比组合重复")
        seen.add(key)
    return selected


def _lock(home):
    handle = (home / "owner.lock").open("a+b")
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        handle.close()
        raise RuntimeError("该工作区已有服务运行") from exc
    return handle


def bounded(path):
    if not path.is_file() or path.stat().st_size > 64 * 1024**2:
        raise ValueError("不是普通文件或超过 64 MiB")
    with path.open("rb") as f:
        data = f.read(64 * 1024**2 + 1)
    if len(data) > 64 * 1024**2:
        raise ValueError("文件过大")
    return data


def asset_info(path, layout, role, version):
    parts = path.parts
    if layout == "versions" and len(parts) >= 2:
        key = parts[0]
        sample = Path(*parts[1:]).with_suffix("").as_posix()
    elif layout == "materials" and len(parts) >= 2:
        key = path.stem
        sample = path.parent.as_posix()
    elif layout == "single":
        return path.with_suffix("").as_posix(), role, version if role == "output" else role
    else:
        raise ValueError("目录层级不足，请选择单目录导入或检查根目录")
    role = {
        "dry": "dry",
        "source": "dry",
        "干声": "dry",
        "原声": "dry",
        "target": "target",
        "参考": "target",
        "音色参考": "target",
    }.get(key.lower(), "output")
    return sample, role, key if role == "output" else role


class Store:
    def __init__(self, home, root):
        self.root = Path(root).resolve(strict=True)
        self.home = Path(home).resolve()
        if not self.root.is_dir() or self.root.is_relative_to(self.home):
            raise ValueError("输入目录须独立于工作区")
        (self.home / "objects").mkdir(exist_ok=True, parents=True)
        self.owner = _lock(self.home)
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(self.home / "workbench.sqlite", check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            """
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS assets(id TEXT PRIMARY KEY, identity TEXT UNIQUE,
                path TEXT, sha TEXT, meta TEXT);
            CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, created REAL, name TEXT,
                config TEXT, state TEXT, priority INTEGER);
            CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, run TEXT, idx INTEGER,
                version TEXT, state TEXT, result TEXT, error TEXT, attempts INTEGER DEFAULT 0);
            CREATE INDEX IF NOT EXISTS queue ON jobs(run,state);
            CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY, result TEXT);
            CREATE TABLE IF NOT EXISTS previous(job TEXT, attempts INTEGER, state TEXT,
                result TEXT, error TEXT, PRIMARY KEY(job,attempts));
            UPDATE jobs SET state='cancelled' WHERE state IN ('running','pending')
                AND run IN (SELECT id FROM runs WHERE state='cancelled');
            UPDATE jobs SET state='pending' WHERE state='running';
            UPDATE runs SET state='queued' WHERE state='running';
        """
        )

    def close(self):
        self.conn.close()
        self.owner.close()

    def query(self, sql, *args):
        with self.lock:
            return [dict(row) for row in self.conn.execute(sql, args)]

    def resolve(self, relative):
        rel = Path(relative)
        if rel.anchor or ".." in rel.parts or ":" in str(rel):
            raise ValueError("仅允许输入根内的相对路径")
        path = (self.root / rel).resolve()
        if not path.is_relative_to(self.root) or path.is_relative_to(self.home):
            raise ValueError("路径超出素材区")
        return path

    def folders(self, relative):
        path = self.resolve(relative)
        dirs = []
        for item in path.iterdir():
            if item.is_dir() and not item.is_symlink():
                try:
                    self.resolve(item.relative_to(self.root))
                    dirs.append(item.name)
                except (OSError, ValueError):
                    continue
        return sorted(dirs, key=str.casefold)

    def assets(self):
        items = []
        for r in self.query("SELECT * FROM assets ORDER BY rowid"):
            meta = json.loads(r["meta"])
            # A relative filename can refer to another file after --root changes.
            if r["path"] and Path(r["path"]) != self.root / meta["file"]:
                continue
            items.append(dict(meta, id=r["id"], sha=r["sha"]))
        return items

    def read(self, asset_id):
        rows = self.query("SELECT * FROM assets WHERE id=?", asset_id)
        if not rows:
            raise ValueError("素材不存在")
        row = rows[0]
        if row["path"]:
            original = Path(row["path"])
            if not original.is_relative_to(self.root):
                raise ValueError("引用不属于当前输入根")
            path = self.resolve(original.relative_to(self.root))
        else:
            path = self.home / "objects" / (row["sha"] + ".wav")
        try:
            data = bounded(path)
        except OSError as exc:
            raise ValueError("引用丢失或不可读，请检查文件") from exc
        if digest(data) != row["sha"]:
            raise ValueError("素材已变化，请重新导入并复制实验")
        return data

    def import_files(self, options):
        folder = self.resolve(options["path"])
        if not folder.is_dir():
            raise ValueError("请选择素材目录")
        errors, ids = [], []
        for base, dirs, files in os.walk(folder, followlinks=False):
            parent = Path(base)
            dirs[:] = sorted(
                k
                for k in dirs
                if not (parent / k).is_symlink()
                and (parent / k).resolve().is_relative_to(self.root)
                and not (parent / k).resolve().is_relative_to(self.home)
                and (parent / k).resolve() == parent / k
            )
            for filename in sorted(files):
                if not filename.lower().endswith(".wav"):
                    continue
                path = parent / filename
                try:
                    item = self._import(
                        self.resolve(path.relative_to(self.root)), path.relative_to(folder), options
                    )
                    ids.append(item)
                except (ValueError, OSError, RuntimeError) as exc:
                    errors.append(
                        f"{path.relative_to(folder)} · "
                        + (str(exc) if isinstance(exc, ValueError) else "无法读取 WAV")
                    )
        selected = set(ids)
        return dict(assets=[a for a in self.assets() if a["id"] in selected], errors=errors)

    def _import(self, path, relative, options):
        sample, role, version = asset_info(
            relative, options["layout"], options.get("role"), options.get("version")
        )
        if role not in ("dry", "target", "output"):
            raise ValueError("请选择素材用途")
        data = bounded(path)
        info = sf.info(io.BytesIO(data))
        if (
            info.format not in ("WAV", "WAVEX")
            or info.channels not in (1, 2)
            or not 8000 <= info.samplerate <= 96000
            or not 0 < info.duration <= 60
        ):
            raise ValueError("仅支持 8–96 kHz、单/双声道、最长 60 秒的 WAV")
        storage = options.get("storage", "auto")
        if storage not in ("auto", "managed", "reference"):
            raise ValueError("存储策略错误")
        managed = role != "output" if storage == "auto" else storage == "managed"
        sha = digest(data)
        meta = dict(
            sample=label(sample),
            role=role,
            version=label(version),
            managed=managed,
            duration=round(info.duration, 3),
            hz=info.samplerate,
            file=path.relative_to(self.root).as_posix(),
            tags=options.get("tags", "").strip()[:240],
        )
        key = digest(encode([sha, meta, str(path)]).encode())
        with self.lock, self.conn:
            if managed:
                obj = self.home / "objects" / (sha + ".wav")
                if not obj.exists():
                    tmp = obj.with_suffix(".tmp")
                    tmp.write_bytes(data)
                    tmp.replace(obj)
                elif digest(bounded(obj)) != sha:
                    raise ValueError("托管内容受损")
            self.conn.execute(
                "INSERT OR IGNORE INTO assets VALUES (?,?,?,?,?)",
                (uid(), key, None if managed else str(path), sha, encode(meta)),
            )
            return self.query("SELECT id FROM assets WHERE identity=?", key)[0]["id"]

    def create(self, raw):
        name = label(raw["name"])
        versions = [label(v, 80) for v in raw["versions"]]
        mode, base = raw["mode"], raw["base"]
        combos = pairs(versions, mode, base, raw.get("pairs"))
        schedule = raw.get("schedule", "fast")
        limit = int(raw.get("workers", 2))
        if schedule not in ("fast", "balanced", "eco", "manual") or not 1 <= limit <= 8:
            raise ValueError("无效的资源设置")
        config = dict(
            name=name,
            versions=versions,
            mode=mode,
            base=base,
            pairs=combos,
            objective=bool(raw.get("objective", True)),
            risk=bool(raw.get("risk", True)),
            schedule=schedule,
            workers=limit,
            level=raw.get("level", "matched"),
            preset=str(raw.get("preset", ""))[:200],
            groups=[],
        )
        if not (config["objective"] or config["risk"]) or config["level"] not in ("matched", "raw"):
            raise ValueError("请选择评测模块与电平模式")
        if not 1 <= len(raw["groups"]) <= 5000:
            raise ValueError("每批需 1–5000 组")
        if len(raw["groups"]) * len(combos) > 20000:
            raise ValueError("每批最多 20000 个组与版本对组合，请分批提交")
        catalog = {r["id"]: r for r in self.assets()}
        used, keys = {}, set()

        def check(asset, role):
            if not asset and role != "output":
                return None
            if asset not in catalog or catalog[asset]["role"] != role:
                raise ValueError("请补齐配对并检查素材角色")
            used[asset] = catalog[asset]
            return asset

        for g in raw["groups"]:
            sample = label(g["sample"])
            voice = str(g.get("voice", "")).strip()[:120]
            tier = str(g.get("tier", "")).strip()[:80]
            key = (sample, voice, tier)
            if key in keys or set(g["clips"]) != set(versions):
                raise ValueError("分组重复或版本不完整")
            keys.add(key)
            config["groups"].append(
                dict(
                    sample=sample,
                    voice=voice,
                    tier=tier,
                    dry=check(g.get("dry"), "dry"),
                    target=check(g.get("target"), "target"),
                    clips={v: check(g["clips"][v], "output") for v in versions},
                )
            )
        config["assets"] = used
        rid = uid()
        with self.lock, self.conn:
            self.conn.execute(
                "INSERT INTO runs VALUES (?,?,?,?,'queued',0)",
                (rid, time.time(), name, encode(config)),
            )
            self.conn.executemany(
                "INSERT INTO jobs(id,run,idx,version,state) VALUES (?,?,?,?,'pending')",
                ((uid(), rid, i, v) for i in range(len(keys)) for v in versions),
            )
        return rid

    def labels(self):
        # Use committed experiment metadata only. No browser-local state or extra database.
        values = {"voice": {}, "tier": {}}
        with self.lock:
            for row in self.conn.execute("SELECT config FROM runs ORDER BY created DESC"):
                for group in json.loads(row[0])["groups"]:
                    for key in values:
                        if group.get(key):
                            values[key][group[key]] = None
        return {key: list(items) for key, items in values.items()}

    def history(self):
        return self.query(
            """SELECT r.id,r.created,r.name,r.state,r.priority,count(*) AS total,
             sum(j.state IN ('done','failed','partial')) AS finished,
             sum(j.state IN ('failed','partial')) AS failed
             FROM runs r JOIN jobs j ON j.run=r.id GROUP BY r.id ORDER BY r.created DESC"""
        )

    def detail(self, rid):
        with self.lock:
            rows = self.query("SELECT * FROM runs WHERE id=?", rid)
            if not rows:
                raise ValueError("实验不存在")
            run = rows[0]
            run["config"] = json.loads(run["config"])
            run["jobs"] = self.query("SELECT * FROM jobs WHERE run=? ORDER BY rowid", rid)
            by_id = {j["id"]: j for j in run["jobs"]}
            for old in self.query(
                """SELECT p.* FROM previous p JOIN jobs j ON p.job=j.id
                WHERE j.run=? ORDER BY p.attempts""",
                rid,
            ):
                if old["result"]:
                    old["result"] = json.loads(old["result"])
                by_id[old.pop("job")].setdefault("previous", []).append(old)
            for job in run["jobs"]:
                if job["result"]:
                    job["result"] = json.loads(job["result"])
            return run

    def action(self, rid, command, job_id=None):
        with self.lock, self.conn:
            runs = self.query("SELECT state FROM runs WHERE id=?", rid)
            if not runs:
                raise ValueError("实验不存在")
            state = runs[0]["state"]
            if command == "retry" and state in ("partial", "failed"):
                self.conn.execute(
                    """INSERT INTO previous(job,attempts,state,result,error)
                    SELECT id,attempts,state,result,error FROM jobs
                    WHERE run=? AND state IN ('failed','partial') AND (? IS NULL OR id=?)""",
                    (rid, job_id, job_id),
                )
                changed = self.conn.execute(
                    """UPDATE jobs SET state='pending',error=NULL,result=NULL
                    WHERE run=? AND state IN ('failed','partial') AND (? IS NULL OR id=?)""",
                    (rid, job_id, job_id),
                ).rowcount
                if not changed:
                    raise ValueError("没有可重试的任务")
                state = "queued"
            elif command == "pause" and state in ("running", "queued"):
                state = "paused"
            elif command == "resume" and state == "paused":
                state = "queued"
            elif command == "cancel" and state in ("running", "queued", "paused"):
                self.conn.execute(
                    "UPDATE jobs SET state='cancelled' WHERE run=? AND state='pending'", (rid,)
                )
                state = "cancelled"
            elif command == "first" and state in ("queued", "running"):
                self.conn.execute(
                    "UPDATE runs SET priority=(SELECT max(priority)+1 FROM runs) WHERE id=?", (rid,)
                )
                return
            else:
                raise ValueError("当前状态无法执行此操作")
            self.conn.execute("UPDATE runs SET state=? WHERE id=?", (state, rid))
