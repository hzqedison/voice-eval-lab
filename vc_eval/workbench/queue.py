"""A single local dispatcher. Only committed jobs survive an interrupted run."""
import json
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from .store import digest, encode


def capacity(profile, workers):
    cpu = os.cpu_count() or 1
    cap = {
        "eco": 1,
        "balanced": min(3, max(1, cpu // 4)),
        "fast": min(6, max(1, cpu // 2)),
        "manual": workers,
    }[profile]
    try:
        import psutil

        memory = max(1, (psutil.virtual_memory().available - 512 * 1024**2) // (768 * 1024**2))
    except (ImportError, OSError):
        memory = 2
    return min(cpu, cap, memory)


def plain(x):
    return json.loads(json.dumps(x, default=lambda n: n.item(), allow_nan=False))


class Queue:
    def __init__(self, db, analyzer):
        self.db, self.analyzer = db, analyzer
        self.halt = threading.Event()
        self.pool = ThreadPoolExecutor(max_workers=8)
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.locks = [threading.Lock() for _ in range(64)]
        self.active = set()

    def start(self):
        self.thread.start()

    def stop(self):
        self.halt.set()
        if self.thread.is_alive():
            self.thread.join()
        self.pool.shutdown(wait=True)

    def run(self):
        while not self.halt.is_set():
            try:
                if self.tick():
                    continue
            except Exception:
                logging.exception("评测调度失败")
            self.halt.wait(0.3)

    def drain(self):
        while self.tick() or self.active:
            time.sleep(0.01)

    def tick(self):
        for future in tuple(self.active):
            if future.done():
                self.active.remove(future)
                future.result()
        db = self.db
        with db.lock, db.conn:
            # Also finalise a resumed run whose last worker finished while paused.
            db.conn.execute(
                """UPDATE runs SET state=CASE
                WHEN NOT EXISTS(SELECT 1 FROM jobs WHERE run=runs.id AND state!='failed') THEN 'failed'
                WHEN EXISTS(SELECT 1 FROM jobs WHERE run=runs.id AND state IN ('failed','partial')) THEN 'partial'
                ELSE 'done' END WHERE state IN ('running','queued')
                AND NOT EXISTS(SELECT 1 FROM jobs WHERE run=runs.id AND state IN ('pending','running'))"""
            )
            rows = db.query(
                """SELECT id,config FROM runs WHERE state IN ('running','queued')
                ORDER BY priority DESC,created LIMIT 1"""
            )
            if not rows:
                return False
            rid = rows[0]["id"]
            cfg = json.loads(rows[0]["config"])
            free = capacity(cfg["schedule"], cfg["workers"]) - len(self.active)
            if free <= 0:
                return False
            tasks = db.query(
                "SELECT * FROM jobs WHERE run=? AND state='pending' ORDER BY rowid LIMIT ?",
                rid,
                free,
            )
            if not tasks:
                return False
            db.conn.execute("UPDATE runs SET state='running' WHERE id=?", (rid,))
            db.conn.executemany(
                "UPDATE jobs SET state='running',attempts=attempts+1 WHERE id=?",
                [(t["id"],) for t in tasks],
            )
        for t in tasks:
            self.active.add(self.pool.submit(self.work, cfg, t))
        return True

    def analyze(self, cfg, t):
        row = cfg["groups"][t["idx"]]
        candidate = self.db.read(row["clips"][t["version"]])
        dry = None
        issue = None
        if row["dry"]:
            try:
                dry = self.db.read(row["dry"])
            except (OSError, ValueError) as exc:
                issue = "干声不可用 · " + str(exc)
        if row["target"]:
            try:
                self.db.read(row["target"])
            except (OSError, ValueError):
                issue = (issue or "") + " 音色参考不可用"
        model = self.analyzer.snapshot(cfg["objective"])
        parts = [
            digest(candidate),
            digest(dry) if dry else None,
            cfg["objective"],
            cfg["risk"],
            cfg["level"],
            model[0],
        ]
        key = digest(encode(parts).encode())
        with self.locks[int(key[:4], 16) % len(self.locks)]:
            cache = self.db.query("SELECT result FROM cache WHERE key=?", key)
            if cache and not issue:
                return dict(json.loads(cache[0]["result"]), cached=True)
            result = plain(
                self.analyzer.evaluate(
                    candidate, dry, cfg["objective"], cfg["risk"], cfg["level"], model
                )
            )
            result["cache_key"] = key
            result.setdefault("reference", bool(dry))
            if issue:
                result["errors"].append(issue)
            if not result["errors"]:
                with self.db.lock, self.db.conn:
                    self.db.conn.execute(
                        "INSERT OR REPLACE INTO cache VALUES (?,?)", (key, encode(result))
                    )
            return dict(result, cached=False)

    def work(self, cfg, t):
        result = None
        try:
            result = self.analyze(cfg, t)
            error = " · ".join(result["errors"])
            state = "partial" if error else "done"
        except Exception as exc:
            logging.exception("候选评测失败 %s", t["id"])
            state = "failed"
            error = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
        with self.db.lock, self.db.conn:
            self.db.conn.execute(
                "UPDATE jobs SET state=?,result=?,error=? WHERE id=?",
                (state, encode(result) if result else None, error, t["id"]),
            )
