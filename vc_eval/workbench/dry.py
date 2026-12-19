"""Durable single-worker dry evaluations. Never auto-resume external calls."""
import io
import json
import logging
from pathlib import Path
import shutil
import subprocess
import threading
import time

from .store import bounded, digest, encode, label, uid
from .queue import plain
from .rendering import MAX_SECONDS, inside, check_output

MODEL = "gemini-4-neon-high"


def timeline_summary(metrics, duration=None):
    """Use only self-consistent components. Legacy positions are for preview."""
    def valid(items):
        return isinstance(items, list) and all(
            isinstance(item, dict) and all(type(item.get(k)) in (int, float)
                                          and 0 <= item[k] <= MAX_SECONDS + 1 for k in ("start", "end"))
            and 0 <= item["start"] < item["end"]
            and (duration is None or item["start"] < duration and item["end"] <= duration+.001)
            for item in items)

    parts = {k: dict(coverage="missing", events=[]) for k in ("clicks", "metallic", "pitch_glitches")}
    snapshot = metrics.get("acoustic")
    if isinstance(snapshot, dict) and snapshot.get("schema") == 1:
        stored = snapshot.get("parts")
        for name in parts:
            part = stored.get(name) if isinstance(stored, dict) else None
            if not isinstance(part, dict) or not valid(part.get("events")):
                continue
            n = len(part["events"])
            if (part.get("coverage") in ("complete", "unavailable", "truncated")
                    and part.get("count", n) == n and (not n or part["coverage"] != "unavailable")):
                parts[name] = part
        if parts["clicks"]["coverage"] != "missing":
            return parts
    clicks = metrics.get("clicks")
    if valid(clicks):
        count = metrics.get("chunk_click_count")
        if type(count) not in (int, float) or not 0 <= count <= 2**53 or int(count) != count:
            count = None
        coverage = "complete"
        if count is not None and count > len(clicks):
            coverage = "truncated"
        elif len(clicks) == 50 and count is None:
            coverage = "possibly_truncated"
        parts["clicks"] = dict(coverage=coverage, count=count, events=clicks, preview=True)
    return parts


def analyze(analyzer, config, dry, output):
    from .analysis import measurements, waveform, timeline_snapshot

    result, x = measurements(output, False)
    data = {k: result.dsp.get(k) for k in ("rms_db", "peak_db", "clip_pct",
                                            "chunk_click_count", "pitch_glitch_count")}
    data["clicks"] = result.timelines.get("clicks", [])[:50]
    try:
        snapshot = timeline_snapshot(result, len(x))
        encode(snapshot)
        data["acoustic"] = snapshot
    except Exception:
        logging.warning("未保存完整时间线，保留原评测指标", exc_info=True)
    errors = []
    if config["pitch"]:
        try:
            from vc_eval.metrics_sing_pitch import compute_singing_pitch_metrics

            m = compute_singing_pitch_metrics(x, waveform(dry)[2], pitch_align_mode="auto")
            data.update({k: v for k, v in m.items() if k.startswith("sing_")})
            if m.get("_timeline"):
                timeline = dict(schema=1, mode="auto", windows=m["_timeline"])
                try:
                    encode(timeline)
                    data["sing_timeline"] = timeline
                except (TypeError, ValueError):
                    logging.warning("未保存歌声音准窗口，保留原评分", exc_info=True)
            if m["sing_rpa_50c"] is None:
                errors.append("缺少可对齐的有声帧，音准不可用")
        except Exception:
            logging.exception("歌声音准分析失败")
            errors.append("歌声音准分析失败")
    if config["dns"]:
        try:
            meta, model = analyzer.snapshot(True)
            data["model"] = meta["model"]
            if model is None:
                errors.append("本机 DNSMOS 权重缺失或不可用")
            else:
                data.update(model.evaluate(x))
        except Exception:
            logging.exception("DNSMOS 分析失败")
            errors.append("DNSMOS 分析失败")
    return plain(data), errors


def merge_metrics(saved, metrics, code):
    """Keep complete metric groups from earlier passes, with their original provenance."""
    old = saved.get("metrics", {})
    versions = dict(saved.get("versions", {}))
    def group(k):
        if k == "model" or k.startswith("dns_"):
            return "dns"
        return "pitch" if k.startswith("sing_") else "dsp"

    combined = {}
    for g, key in (("pitch", "sing_rpa_50c"), ("dns", "dns_ovr"), ("dsp", "rms_db")):
        keep = old.get(key) is not None or (metrics.get(key) is None and key in old)
        values = old if keep else metrics
        subset = {k: v for k, v in values.items() if group(k) == g}
        if subset:
            combined.update(subset)
            versions[g] = versions.get(g, saved["analysis"]) if keep else code
    return combined, versions


class DryRuns:
    def __init__(self, store, renderer, analyzer, agy="agy"):
        self.agy = shutil.which(agy)
        self.db, self.renderer, self.analyzer = store, renderer, analyzer
        self.home = store.home / "dry"
        self.home.mkdir(exist_ok=True)
        self.halt = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)
        with store.lock, store.conn:
            store.conn.executescript("""
                CREATE TABLE IF NOT EXISTS dry_runs(
                    id TEXT PRIMARY KEY, name TEXT, created REAL, config TEXT);
                CREATE TABLE IF NOT EXISTS dry_jobs(
                    id TEXT PRIMARY KEY, run TEXT, spec TEXT, state TEXT, result TEXT,
                    error TEXT, ai TEXT);
                CREATE INDEX IF NOT EXISTS dry_by_run ON dry_jobs(run);
                UPDATE dry_jobs SET state='pending' WHERE state IN ('rendering','analyzing');
                UPDATE dry_jobs SET ai=NULL WHERE ai='running';
            """)

    def options(self):
        r = self.renderer
        voices, skipped = r.voices()
        error = ""
        try:
            engine = r.engine()
        except ValueError as exc:
            engine, error = "", str(exc)
        return dict(root=str(r.root), voices=voices, skipped=skipped,
                    engine=engine, error=error, ai=bool(self.agy), model=MODEL)

    def create(self, body):
        r = self.renderer
        name = label(body["name"])
        scene, voices, files = body["scene"], body["voices"], body["files"]
        if (scene not in ("speech", "singing")
                or any(type(body[k]) is not bool for k in ("pitch", "dns", "calibrate"))
                or (scene != "singing" and body["pitch"])):
            raise ValueError("请检查场景与分析项")
        if (not isinstance(files, list) or not isinstance(voices, list)
                or not 1 <= len(files) * len(voices) <= 100
                or len(set(files)) != len(files) or len(set(voices)) != len(voices)):
            raise ValueError("请选择干声与音色，单次最多 100 项且不可重复")
        scan = r.scan(body["folder"])
        options = self.options()
        if options["error"] or body["engine"] != options["engine"]:
            raise ValueError(options["error"] or "引擎已更新，请刷新")
        if not set(files) <= set(scan["files"]) or not set(voices) <= options["voices"].keys():
            raise ValueError("请重新核对干声和音色")
        config = {k: body[k] for k in ("scene", "engine", "pitch", "dns", "calibrate")}
        config.update(folder=scan["folder"], analysis=self.analyzer.identity["code"])
        presets = {v: r.preset(inside(r.base, v), scene) for v in voices}
        memo = {}
        resources = {v: r.resources(presets[v], memo) for v in voices}
        rid, jobs = uid(), []
        for f in files:
            src = (Path(scan["folder"]) / f).as_posix()
            sha = digest(r.source(src))
            for v in voices:
                spec = dict(source=src, source_sha=sha, voice=v, title=options["voices"][v],
                            preset_sha=digest(presets[v]), resources=resources[v])
                jobs.append((uid(), rid, encode(spec), "pending"))
        with self.db.lock, self.db.conn as conn:
            conn.execute("INSERT INTO dry_runs VALUES(?,?,?,?)", (rid, name, time.time(), encode(config)))
            conn.executemany("INSERT INTO dry_jobs(id,run,spec,state) VALUES(?,?,?,?)", jobs)
        return dict(id=rid)

    def history(self):
        return self.db.query("""SELECT r.id,r.name,r.created,count(*) total,
            sum(j.state IN ('done','failed','partial')) finished,
            sum(j.state IN ('failed','partial')) failed FROM dry_runs r
            JOIN dry_jobs j ON r.id=j.run GROUP BY r.id ORDER BY r.created DESC""")

    def detail(self, rid):
        with self.db.lock:
            rows = self.db.query("SELECT * FROM dry_runs WHERE id=?", rid)
            if not rows:
                raise ValueError("未找到干声实验")
            run = rows[0]
            run["config"] = json.loads(run["config"])
            jobs = self.db.query("SELECT * FROM dry_jobs WHERE run=? ORDER BY rowid", rid)
        for item in jobs:
            for key in ("spec", "result", "ai"):
                if item[key] and item[key] != "running":
                    item[key] = json.loads(item[key])
        return dict(**run, jobs=jobs)

    def retry(self, rid):
        with self.db.lock, self.db.conn as conn:
            changed = conn.execute("""UPDATE dry_jobs SET state='pending'
                WHERE run=? AND state IN ('failed','partial') AND coalesce(ai,'')!='running'""", (rid,))
            if not changed.rowcount:
                raise ValueError("没有可以重试的任务")
        return {}

    def audio(self, jid, kind, sha):
        if kind not in ("dry", "output"):
            raise ValueError("无效轨道")
        with self.db.lock:
            rows = self.db.query("SELECT result FROM dry_jobs WHERE id=?", jid)
            if not rows or not rows[0]["result"]:
                raise ValueError("暂无可试听产物")
            expected = json.loads(rows[0]["result"])[kind + "_sha"]
            if sha != expected:
                raise ValueError("报告版本已过期，请刷新")
        # Do not hold the shared DB lock during a large read. Reject a replaced
        # file before allocating its full size and always check the digest.
        path = self.home / jid / ("dry.wav" if kind == "dry" else "output.mp3")
        data = bounded(inside(self.home.resolve(), path.resolve()))
        if digest(data) != expected:
            raise ValueError("音频已变更")
        return data

    def listen(self, body):
        jid = body["job"]
        if body.get("allow_upload") is not True or body.get("model") != MODEL:
            raise ValueError("请单独确认成品外发授权")
        if not self.agy:
            raise ValueError("请在启动服务时指定 --agy 路径")
        with self.db.lock, self.db.conn as conn:
            data = self.audio(jid, "output", body["sha"])
            record = self.db.query("SELECT result,ai,spec FROM dry_jobs WHERE id=?", jid)[0]
            stored = json.loads(record["result"])
            if (record["ai"] or stored["length"] > 60
                    or check_output(data, stored["seconds"], stored["dry_sha"], json.loads(record["spec"])["source_sha"]) > 60):
                raise ValueError("成品变更、已送评或超过 60 秒")
            conn.execute("UPDATE dry_jobs SET ai='running' WHERE id=?", (jid,))
        prepared = False
        try:
            from vc_eval.ai_judge.protocol import prepare, score
            from vc_eval.ai_judge.providers.antigravity_acp import ACP

            clip = prepare(io.BytesIO(data), "matched")
            prepared = True
            response = ACP(self.agy, MODEL, True).judge("single", [clip])
            value, weight = score(response["scores"])
            result = dict(**response, value=value, weight=weight)
        except Exception as exc:
            with self.db.lock, self.db.conn as conn:
                conn.execute("UPDATE dry_jobs SET ai=NULL WHERE id=?", (jid,))
            if not prepared:
                raise ValueError("本机音频预处理失败，请检查成品时长、峰值和有效电平，未外发") from exc
            raise ValueError("AI 听评未完成，请检查 agy、授权或额度") from exc
        with self.db.lock, self.db.conn as conn:
            conn.execute("UPDATE dry_jobs SET ai=? WHERE id=?", (encode(result), jid))
        return result

    def run(self):
        while not self.halt.is_set():
            try:
                if self.tick():
                    continue
            except Exception:
                logging.exception("干声任务调度异常")
            self.halt.wait(0.5)

    def stop(self):
        self.halt.set()
        if self.thread.is_alive():
            self.thread.join()

    def tick(self):
        with self.db.lock, self.db.conn as conn:
            jobs = self.db.query("""SELECT j.id,j.spec,j.result,r.config FROM dry_jobs j
                JOIN dry_runs r ON j.run=r.id WHERE j.state='pending' ORDER BY j.rowid LIMIT 1""")
            if not jobs:
                return False
            jid = jobs[0]["id"]
            previous = jobs[0]["result"]
            conn.execute("UPDATE dry_jobs SET state=? WHERE id=?",
                         ("analyzing" if previous else "rendering", jid))
        try:
            config, job = (json.loads(jobs[0][k]) for k in ("config", "spec"))
            if previous:
                saved = json.loads(previous)
                dry = self.audio(jid, "dry", saved["dry_sha"])
                output = self.audio(jid, "output", saved["output_sha"])
                seconds = saved["seconds"]
                length = check_output(output, seconds, saved["dry_sha"], job["source_sha"])
            else:
                dry, output, seconds, length = self.renderer.render(config, job, self.home)
                folder = self.home / jid
                folder.mkdir(exist_ok=True)
                (folder / "dry.wav").write_bytes(dry)
                (folder / "output.mp3").write_bytes(output)
                with self.db.lock, self.db.conn as conn:
                    conn.execute("UPDATE dry_jobs SET state='analyzing' WHERE id=?", (jid,))
            try:
                requested = dict(config)
                if previous:
                    for flag, metric in (("pitch", "sing_rpa_50c"), ("dns", "dns_ovr")):
                        if saved["metrics"].get(metric) is not None:
                            requested[flag] = False
                metrics, errors = analyze(self.analyzer, requested, dry, output)
                encode(metrics)
            except Exception:
                logging.exception("声学分析失败")
                metrics, errors = {}, ["声学分析失败"]
            code = self.analyzer.identity["code"]
            if previous and not metrics and errors:
                result = previous
                errors.append("补评未完成，保留上次报告")
            else:
                metrics, versions = merge_metrics(saved if previous else {}, metrics, code)
                result = encode(dict(dry_sha=digest(dry), output_sha=digest(output),
                                     seconds=seconds, length=length, metrics=metrics,
                                     analysis=code, versions=versions))
            state, error = ("partial" if errors else "done"), " · ".join(errors)
        except Exception as exc:
            logging.exception("干声任务未完成 %s", jid)
            state, result = ("partial" if previous else "failed"), previous
            error = "渲染超时" if isinstance(exc, subprocess.TimeoutExpired) else "渲染失败，请检查本机日志"
            if type(exc) is ValueError:
                error = str(exc)
        with self.db.lock, self.db.conn as conn:
            conn.execute("UPDATE dry_jobs SET state=?,result=?,error=? WHERE id=?",
                         (state, result, error, jid))
        return True
