"""Workspace-local bounded acoustic cache and cooperative single-worker queue."""
import json
import logging
import soundfile
import threading
import time
from importlib.metadata import version
from pathlib import Path

from ..rendering import MAX_SECONDS
from ..store import digest, encode, uid
from .acoustic import measure
from . import events
from .acoustic_params import resolve

TRACKS = ("dry", "output")
IDENTITY = {"run", "job", "dry_sha", "output_sha"}


def _report_fields(saved):
    duration = saved.get("length")
    if type(duration) not in (int, float) or not 0 < duration <= MAX_SECONDS + 1:
        raise ValueError("报告时长格式无效")
    for field in ("metrics", "versions"):
        if not isinstance(saved.get(field, {}), dict):
            raise ValueError(f"报告字段 {field} 格式无效，请检查报告")
    return saved.get("metrics", {}), saved.get("versions", {})


def analysis_versions():
    here = Path(__file__).parent
    files = [here / "acoustic.py", here / "analysis.py", here.parents[1] / "metrics_sing_pitch.py"]
    dependencies = {pkg:version(pkg) for pkg in ("numpy", "scipy", "soundfile", "librosa")}
    dependencies["libsndfile"] = soundfile.__libsndfile_version__
    deps = list(dependencies.values())
    version_hash = digest(encode(deps).encode() + b"".join(f.read_bytes() for f in files))
    event_files = [here / "acoustic_jobs.py", here / "acoustic_params.py", here / "events.py", here / "pulse_matching.py", here / "alignment.py", here.parents[1] / "voice_diagnostics.py",
                   here.parents[1] / "diagnostics_ai.py",
                   here.parents[1] / "audio_io.py", here.parents[1] / "ai_judge/risk.py", here.parent / "analysis.py", here.parent / "dry.py"]
    event_version = digest(version_hash.encode() + b"".join(f.read_bytes() for f in event_files))
    return version_hash, event_version, dependencies


class Cache:
    budget = 64 * 1024**2
    # Count corrupt rows until they are invalidated or evicted, without decoding TEXT.
    _stored_size = "coalesce(length(CAST(payload AS BLOB)),0)"

    def __init__(self, db):
        self.db = db
        self.invalid = {}
        self.version, self.event_version, self.dependencies = analysis_versions()
        with db.lock, db.conn as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS acoustic_cache(
                key TEXT PRIMARY KEY, part TEXT, version TEXT, checksum TEXT,
                payload TEXT, size INTEGER, accessed REAL)""")

    def key(self, row, part, mapping=None):
        inputs = [row[part + "_sha"]] if part in TRACKS else [row["dry_sha"], row["output_sha"], mapping]
        return digest(encode([self.version, part, inputs]).encode())

    def _checksum(self, key, part, raw):
        return digest(encode([key, part, self.version]).encode() + raw)

    def read(self, key, expected=None, invalidated=None):
        with self.db.lock, self.db.conn as conn:
            # SQLite can contain invalid UTF-8 even in a TEXT column.
            row = conn.execute("""SELECT CAST(payload AS BLOB), CAST(part AS BLOB),
                                  CASE WHEN typeof(size)='integer' THEN size END,
                                  CAST(version AS BLOB), CAST(checksum AS BLOB)
                                  FROM acoustic_cache WHERE key=?""", (key,)).fetchone()
            if row:
                raw, part, size, version, checksum = row
                try:
                    name = part.decode()
                    if (version != self.version.encode() or size != len(raw)
                            or checksum != self._checksum(key, name, raw).encode()
                            or expected is not None and name != expected):
                        raise ValueError
                    frames = json.loads(raw.decode())
                    if frames["track"] != name:
                        raise ValueError
                except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
                    conn.execute("DELETE FROM acoustic_cache WHERE key=?", (key,))
                    # An index scan can discover corruption before the first lookup.
                    self.invalid[key] = True
                    if len(self.invalid) > 512:
                        del self.invalid[next(iter(self.invalid))]
                else:
                    conn.execute("UPDATE acoustic_cache SET accessed=? WHERE key=?", (time.time(), key))
                    return frames
            if invalidated is not None and key in self.invalid:
                invalidated.append(expected)
            return None

    def put(self, key, frames):
        data = encode(frames)
        raw = data.encode()
        part = frames["track"]
        limit = min(self.budget, (4096 if part.startswith("profile-") else 512) * 1024)
        if len(raw) > limit:
            label = {"dry": "干声曲线", "output": "成品曲线"}.get(part, "事件")
            raise ValueError(f"{label}超出缓存限制（{part}，{len(raw)} 字节，上限 {limit} 字节），请缩短音频后重试")
        with self.db.lock, self.db.conn as conn:
            conn.execute("INSERT OR REPLACE INTO acoustic_cache VALUES(?,?,?,?,?,?,?)",
                         (key, part, self.version, self._checksum(key, part, raw), data, len(raw), time.time()))
            self.invalid.pop(key, None)
            used = conn.execute(f"SELECT SUM({self._stored_size}) FROM acoustic_cache").fetchone()[0]
            if used > self.budget:
                for old, size in conn.execute(
                    f"SELECT key, {self._stored_size} FROM acoustic_cache WHERE key!=? ORDER BY accessed,rowid",
                    (key,)
                ).fetchall():
                    conn.execute("DELETE FROM acoustic_cache WHERE key=?", (old,))
                    used -= size
                    if used <= self.budget:
                        break


class _SubscriptionError(ValueError):
    """The input failed revalidation for this subscriber only."""


class Jobs:
    """Each subscription owns a verified identity. Work is shared by track digest."""
    priorities = {"current": 0, "batch": 1, "background": 2}
    active = ("queued", "running")

    def __init__(self, owner):
        self.owner = owner
        self.cache = Cache(owner.db)
        self.cv = threading.Condition()
        self.subs = {}
        self.closed = False
        self.worker = threading.Thread(target=self._run, daemon=True, name="acoustic")
        self.worker.start()

    def close(self):
        with self.cv:
            self.closed = True
            self.cv.notify_all()
        self.worker.join()

    def context(self, row, settings):
        from ..dry import timeline_summary

        saved = self.owner.check_job(row)
        config = self.owner.db.query("SELECT config FROM dry_runs WHERE id=?", row["run"])[0]
        singing = json.loads(config["config"]).get("scene") == "singing"
        metrics, versions = _report_fields(saved)
        source = versions.get("dsp", saved.get("analysis"))
        snapshot = [metrics.get("acoustic"), timeline_summary(metrics, saved.get("length"))]
        pitch = metrics.get("sing_timeline") if singing else None
        version = versions.get("pitch", saved.get("analysis")) if pitch else None
        stamp = [self.cache.event_version, singing, source, version, digest(encode([snapshot, pitch]).encode())]
        return self.cache.key(row, "events", [stamp, settings["values"]]), saved, singing, stamp

    def start(self, row, priority, include_events=False, settings=None):
        if priority not in self.priorities:
            raise ValueError("分析优先级无效")
        self.owner.check_job(row)
        parts = {k: self.cache.key(row, k) for k in TRACKS}
        if include_events:
            settings = settings or resolve({})
            parts["events"] = self.context(row, settings)[0]
        with self.cv:
            if self.closed:
                raise ValueError("分析服务已关闭")
            if len(self.subs) >= 512:
                retired = next((k for k, v in self.subs.items() if v["state"] not in self.active), None)
                if retired is None:
                    raise ValueError("分析队列已满，请稍后重试")
                del self.subs[retired]
            token = uid()
            self.subs[token] = dict(row=row.copy(), parts=parts, priority=self.priorities[priority],
                                    settings=settings, state="queued", finished=[], errors={})
            self.cv.notify()
            return token

    def _check_version(self, sub):
        if "events" in sub["parts"]:
            current = self.context(sub["row"], sub["settings"])[0]
            if current != sub["parts"]["events"]:
                raise ValueError("报告已更新，请刷新")

    def poll(self, row, token, cancel=False):
        self.owner.check_job(row)
        with self.cv:
            sub = self.subs.get(token)
            if not sub or sub["row"] != row:
                raise ValueError("分析订阅已过期")
            if cancel and sub["state"] in self.active:
                sub["state"] = "cancelled"
            cur_state = sub["state"]
        if cur_state != "cancelled":
            try:
                self._check_version(sub)
            except ValueError as exc:
                with self.cv:
                    if sub["state"] != "cancelled":
                        sub["state"] = "failed"
                        sub["errors"]["events"] = str(exc)
                        if "events" in sub["finished"]:
                            sub["finished"].remove("events")
        with self.cv:
            return dict(state=sub["state"], finished=list(sub["finished"]),
                        errors=dict(sub["errors"]), total=len(sub["parts"]), version=self.cache.version)

    def _publish(self, sub, track, key, pending, frames):
        # Revalidate after computation. A peer can still own this key if the
        # original subscriber was cancelled or its report changed.
        with self.cv:
            if self.closed:
                return
            peers = [s for s in self.subs.values() if s is not sub and
                     s["state"] in self.active and s["parts"].get(track) == key]
        rejected = None
        for target in [sub, *peers]:
            try:
                self.owner.pair(target["row"])
                if track == "events":
                    self._check_version(target)
            except (ValueError, OSError) as exc:
                if target is sub:
                    rejected = str(exc) if isinstance(exc, ValueError) else "音频校验失败，请刷新"
                continue

            # Completed intermediates survive cancellation, but never stand
            # in for a final. Attempt every write even if one exceeds budget.
            failure = None
            for k, snapshot in pending.items():
                try:
                    self.cache.put(k, json.loads(snapshot))
                except Exception as exc:
                    failure = failure or exc
            if failure:
                raise failure
            pending.clear()
            with self.cv:
                if self.closed or frames is None:
                    break
                if target["state"] not in self.active:
                    continue
                # Publication starts here, after the last cancellation check.
            self.cache.put(key, frames)
            break
        if rejected:
            raise _SubscriptionError(rejected)

    def _run(self):
        while True:
            with self.cv:
                if self.closed:
                    return
                sub = min((s for s in self.subs.values() if s["state"] == "queued"),
                          key=lambda s: s["priority"], default=None)
                if sub is None:
                    self.cv.wait()
                    continue
                row = sub["row"]
                track = next(k for k in sub["parts"] if k not in sub["finished"] and k not in sub["errors"])
                sub["state"] = "running"
            error = None
            shared_stage = False
            key = sub["parts"][track]
            try:
                pending = {}
                pair = self.owner.pair(row)
                shared_stage = True
                if self.cache.read(key, track) is None:
                    if track == "events":
                        shared_stage = False
                        settings = sub["settings"]
                        actual, saved, singing, stamp = self.context(row, settings)
                        if actual != key:
                            raise ValueError("报告已更新，请刷新")
                        curves = {k: self.cache.read(sub["parts"][k], k) for k in TRACKS}
                        if not all(curves.values()):
                            raise ValueError("缺少双轨曲线，请重试")
                        shared_stage = True

                        def memo(part, dependencies, compute):
                            k = self.cache.key(row, part, [stamp, dependencies])
                            cached = self.cache.read(k, part)
                            if cached is not None:
                                return cached["data"]
                            value = compute()
                            # Snapshot before the final assembly adds mapping and attribution.
                            pending[k] = encode(dict(track=part, data=value))
                            return value

                        try:
                            frames = events.analyse(pair, curves, saved, singing, settings["values"], memo)
                        except Exception:
                            del pair
                            if pending:
                                self._publish(sub, track, key, pending, None)
                            raise
                        frames.update(version=self.cache.event_version, config=settings,
                                      dependencies=self.cache.dependencies)
                    else:
                        frames = measure(pair[TRACKS.index(track)], track)
                    del pair
                    self._publish(sub, track, key, pending, frames)
                if track == "events":
                    shared_stage = False
                    self._check_version(sub)
            except _SubscriptionError as exc:
                shared_stage = False
                error = str(exc)
            except Exception as exc:
                logging.warning("声学分析失败", exc_info=True)
                error = (str(exc) if isinstance(exc, ValueError) else "") or "分析失败，请重试"
            finally:
                pending.clear()
                pair = None
            with self.cv:
                # Share measurement and cache failures, never a per-job access
                # error. Successful subscribers still verify their own files.
                shared_error = shared_stage and error is not None
                for target in self.subs.values() if shared_error else (sub,):
                    if target["state"] not in self.active or track in target["finished"]:
                        continue
                    if target["parts"].get(track) != key:
                        continue
                    if error:
                        target["errors"][track] = error
                    else:
                        target["finished"].append(track)
                    if len(target["errors"]) + len(target["finished"]) == len(target["parts"]):
                        target["state"] = "failed" if target["errors"] else "done"
                    else:
                        target["state"] = "queued"

    def request(self, body):
        from ..dry import timeline_summary

        if body.get("op") == "validate" and set(body) == {"op","config"}:
            return resolve(body["config"])
        settings = None
        if body.get("op") == "index" or (body.get("events") and body.get("op") in ("start", "retry", "lookup")):
            body = dict(body)
            settings = resolve(body.pop("config", {}))
        if body.get("op") == "index":
            # Cache hits only. Verify both files for each hit without decoding
            # or scheduling analysis. Never trust a stored queue badge.
            if (set(body) != {"items", "run", "op"} or not isinstance(body["items"], list)
                    or not 1 <= len(body["items"]) <= 100):
                raise ValueError("疑点索引请求无效")
            items = {}
            for item in body["items"]:
                if not isinstance(item, dict) or set(item) != IDENTITY or item["run"] != body["run"]:
                    continue
                try:
                    key = self.context(item, settings)[0]
                    cached = self.cache.read(key, "events")
                    if cached is not None:
                        self.owner.pair(item)
                        if key != self.context(item, settings)[0]:
                            continue
                        items[item["job"]] = dict(count=len(cached["events"]), coverage=cached["coverage"])
                except (ValueError, KeyError, TypeError, OSError):
                    continue
            return dict(items=items)

        include_events = body.get("events", False)
        if type(include_events) is not bool:
            raise ValueError("疑点选项无效")
        body = {k:v for k,v in body.items() if k != "events"}
        op = body.get("op")
        priority = body.get("priority", "current")
        if "items" in body:
            if (set(body) != {"items", "run", "op", "priority"} or op != "start"
                    or priority not in ("batch", "background") or not isinstance(body["items"], list)
                    or not 1 <= len(body["items"]) <= 100):
                raise ValueError("批量请求无效")
            results = []
            for row in body["items"]:
                try:
                    if not isinstance(row, dict) or set(row) != IDENTITY or row["run"] != body["run"]:
                        raise ValueError("实验或任务无效")
                    results.append(dict(token=self.start(row, priority, include_events, settings)))
                except ValueError as exc:
                    results.append(dict(error=str(exc)))
            return dict(items=results)

        row = {k: body[k] for k in IDENTITY}
        extra = set(body) - IDENTITY - {"op"}
        if op in ("start", "retry") and extra <= {"priority"}:
            return dict(token=self.start(row, priority, include_events, settings))
        if op in ("status", "cancel") and extra == {"token"} and isinstance(body["token"], str):
            return self.poll(row, body["token"], op == "cancel")
        if op != "lookup" or not extra <= {"start", "end"}:
            raise ValueError("分析操作无效")
        start, end = body.get("start", 0), body.get("end", 120000)
        if type(start) != int or type(end) != int or not 0 <= start < end <= 120000:
            raise ValueError("时间范围无效")
        self.owner.pair(row)
        if include_events:
            key, saved, singing, _ = self.context(row, settings)
        else:
            saved = self.owner.check_job(row)
        metrics, versions = _report_fields(saved)
        basic = timeline_summary(metrics, saved.get("length"))
        source = versions.get("dsp", saved.get("analysis"))
        tracks, missing, invalidated = {}, [], []
        for track in TRACKS:
            frames = self.cache.read(self.cache.key(row, track), track, invalidated)
            if frames is None:
                missing.append(track)
                continue
            step = frames["step"]
            lo, hi = start // step, (end + step - 1) // step
            tracks[track] = dict(frames, start=lo * step, pitch=frames["pitch"][lo:hi],
                                 level=frames["level"][lo:hi])
        review = None
        if include_events:
            review = self.cache.read(key, "events", invalidated)
            if review is not None and self.context(row, settings)[0] != key:
                raise ValueError("报告已更新，请刷新")
            if review is None:
                missing.append("events")
                parts = basic
                if singing:
                    parts = {k:v for k,v in parts.items() if k != "pitch_glitches"}
                if settings["values"]["click"] != 9.5:
                    parts = {k:v for k,v in parts.items() if k != "clicks"}
                review = dict(events=events.basic(parts, round(saved["length"]*1000), source or "历史报告"),
                              coverage={}, preliminary=True)
            review.update(version=self.cache.event_version, config=settings)
        return dict(version=self.cache.version, tracks=tracks, missing=missing, invalidated=invalidated, review=review,
                    basic=basic, source=source)
