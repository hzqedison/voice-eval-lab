"""Per-workspace read-only playback and versioned bookmarks."""
import io
import json
import re
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version
from pathlib import Path

import soundfile as sf

from ..store import digest, encode
from .analysis import analyze, decode
from .acoustic_jobs import Jobs


def require(ok, message="复听参数无效"):
    if not ok:
        raise ValueError(message)


def identifier(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{32}", value)


def valid_position(pos, result):
    return (isinstance(pos, dict) and result
            and set(pos) == {"track", "ms", "played", "dry_sha", "output_sha"}
            and pos["track"] in ("dry", "output") and type(pos["played"]) is bool
            and pos["dry_sha"] == result.get("dry_sha")
            and pos["output_sha"] == result.get("output_sha")
            and type(pos["ms"]) is int
            and 0 <= pos["ms"] <= round(result["seconds" if pos["track"] == "dry" else "length"] * 1000))


class Listening:
    def __init__(self, dry):
        self.dry, self.db = dry, dry.db
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="listening")
        self.lock = threading.Lock()
        self.pending = {}
        self.preview_lock = threading.Lock()
        self.version = digest(b"".join(p.read_bytes() for p in sorted(Path(__file__).parent.glob("*.py")))
                              + encode([version(k) for k in ("numpy", "scipy", "soundfile")]).encode()
                              + (Path(__file__).parents[2] / "ai_judge" / "risk.py").read_bytes())
        with self.db.lock, self.db.conn as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS listening_state(
                    run TEXT PRIMARY KEY, revision INTEGER, payload TEXT);
                CREATE TABLE IF NOT EXISTS listening_writer(
                    run TEXT PRIMARY KEY, token TEXT);
                CREATE TABLE IF NOT EXISTS listening_cache(
                    key TEXT PRIMARY KEY, payload TEXT, accessed REAL);
            """)

        from .reviews import Reviews
        self.reviews = Reviews(self)
        self.acoustic = Jobs(self)

    def close(self):
        self.acoustic.close()
        self.pool.shutdown(wait=True, cancel_futures=True)

    def check_job(self, request):
        run, job = request["run"], request["job"]
        require(identifier(run) and identifier(job))
        rows = self.db.query("SELECT state, CAST(result AS BLOB) AS result FROM dry_jobs WHERE id=? AND run=?", job, run)
        require(rows and rows[0]["state"] in ("done", "partial"), "当前实验没有此可用任务，请刷新报告")
        try:
            result = json.loads(rows[0]["result"] or "{}")
        except (ValueError, TypeError, RecursionError):
            result = None
        require(isinstance(result, dict), "报告版本已过期，请刷新")
        require(all(isinstance(request[k], str) and re.fullmatch("[a-f0-9]{64}", request[k])
                    and request[k] == result.get(k) for k in ("dry_sha", "output_sha")),
                "报告版本已过期，请刷新")

        return result

    def pair(self, request):
        self.check_job(request)
        job = request["job"]
        return tuple(self.dry.audio(job, k, request[k + "_sha"]) for k in ("dry", "output"))

    def preview(self, body):
        """Decode only the requested, verified output for sample-addressable playback."""
        require(set(body) == {"run", "job", "dry_sha", "output_sha"})
        with self.preview_lock:
            self.check_job(body)
            audio = self.dry.audio(body["job"], "output", body["output_sha"])
            x, rate = decode(audio, True)
            stream = io.BytesIO()
            sf.write(stream, x, rate, format="WAV", subtype="FLOAT")
            return stream.getvalue()

    def state(self, body):
        run, op = body["run"], body["op"]
        require(identifier(run) and op in ("read", "save"))
        expected = {"run", "op"} if op == "read" else {"run", "op", "revision", "payload"}
        # Allow a final keepalive snapshot to supersede only the exact write
        # still in flight from this page. Other tabs never receive this token.
        extra = set(body) - expected
        require(expected <= body.keys() and (not extra or
                (op == "save" and extra in ({"write"}, {"replaces"}) and identifier(body[next(iter(extra))]))))
        with self.db.lock, self.db.conn as conn:
            rows = conn.execute("SELECT id, state, result FROM dry_jobs WHERE run=?", (run,)).fetchall()
            playable = {r["id"] for r in rows if r["state"] in ("done", "partial")}
            jobs = {r["id"]: json.loads(r["result"]) if r["result"] else None for r in rows}
            require(jobs, "未找到干声实验")
            saved = conn.execute("SELECT revision, payload FROM listening_state WHERE run=?", (run,)).fetchone()
            revision = saved["revision"] if saved else 0
            if op == "read":
                payload = json.loads(saved["payload"]) if saved else {}
                if payload:
                    payload["positions"] = {k: v for k, v in payload["positions"].items()
                                            if valid_position(v, jobs.get(k))}
                    payload["order"] = [k for k in payload["order"] if k in jobs]
                    if payload["current"] not in playable or payload["current"] not in payload["positions"]:
                        payload["current"] = None
                from .acoustic_params import SCHEMA
                return dict(revision=revision, payload=payload, reviewIndex=True, acousticSchema=SCHEMA)
            require(type(body["revision"]) is int)
            if body["revision"] != revision:
                writer = conn.execute("SELECT token FROM listening_writer WHERE run=?", (run,)).fetchone()
                if not (revision == body["revision"] + 1 and writer and writer[0]
                        and writer[0] == body.get("replaces")):
                    return dict(conflict=True, revision=revision)
            p = body["payload"]
            require(isinstance(p, dict) and set(p) == {"current", "positions", "order", "filters"})
            text = encode(p)
            require(len(text.encode()) <= 65536)
            positions, order, filters = p["positions"], p["order"], p["filters"]
            require(isinstance(positions, dict) and p["current"] in playable and p["current"] in positions)
            require(all(valid_position(v, jobs.get(k)) for k, v in positions.items()))
            require(isinstance(order, list) and len(order) == len(set(order)) and set(order) <= jobs.keys())
            fields = {"group", "query", "voice", "scene", "tier", "played", "issue", "metric", "min", "max"}
            require(isinstance(filters, dict) and filters.keys() <= fields)
            require(all(isinstance(v, str) and len(v) <= 512 for v in filters.values()))
            conn.execute("INSERT OR REPLACE INTO listening_writer VALUES(?,?)", (run, body.get("write")))
            conn.execute("INSERT OR REPLACE INTO listening_state VALUES(?,?,?)", (run, revision + 1, text))
            return dict(revision=revision + 1)

    def _compute(self, key, request):
        pair = self.pair(request)
        data = analyze(pair, request["part"])
        value = encode(data)
        require(len(value) < 2_000_000, "分析数据过大")
        with self.db.lock, self.db.conn as conn:
            conn.execute("INSERT OR REPLACE INTO listening_cache VALUES(?,?,?)",
                         (key, value, time.time()))
            conn.execute("DELETE FROM listening_cache WHERE key IN (SELECT key FROM listening_cache "
                         "ORDER BY accessed DESC LIMIT -1 OFFSET 100)")

    def analysis(self, body):
        require(set(body) == {"run", "job", "dry_sha", "output_sha", "part"})
        self.check_job(body)
        part = body["part"]
        require(part in ("base", "dynamic", "levels"))
        tool = shutil.which("ffmpeg") if part == "levels" else None
        try:
            stamp = (tool, Path(tool).stat().st_mtime_ns) if tool else None
        except OSError:
            stamp = None  # Tool availability is not an audio validation failure.
        key = digest(encode([self.version, part, body["dry_sha"], body["output_sha"], stamp]).encode())
        response = dict(body, version=self.version)
        with self.lock:
            job = self.pending.get(key)
            if job and not job.done():
                self.check_job(body)
                return dict(response, state="pending")
            # A failed worker can be shared by jobs with identical hashes.
            # Validate this request's files before treating it as an analysis-only failure.
            self.pair(body)
            if job:
                self.pending.pop(key)
                try:
                    job.result()
                except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                    reason = str(exc) if type(exc) is ValueError else "文件不可读或分析超时"
                    return dict(response, state="unavailable", reason=reason)
                except Exception:
                    return dict(response, state="failed", reason="分析中断，请重试")
            with self.db.lock, self.db.conn as conn:
                row = conn.execute("SELECT payload FROM listening_cache WHERE key=?", (key,)).fetchone()
                if row:
                    conn.execute("UPDATE listening_cache SET accessed=? WHERE key=?", (time.time(), key))
                    return dict(response, state="ready", data=json.loads(row[0]))
            for k, task in list(self.pending.items()):
                if task.done() or (len(self.pending) >= 4 and task.cancel()):
                    del self.pending[k]
            self.pending[key] = self.pool.submit(self._compute, key, body)
            return dict(response, state="pending")
