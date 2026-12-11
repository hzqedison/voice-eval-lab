"""Zero-dependency Python 3.12 stdlib HTTP/SSE server for Voice Eval Lab Web Arena & Online Eval Lab."""

from __future__ import annotations

import copy
import hmac
import json
import mimetypes
import os
import re
import shutil
import threading
import time
import uuid
from datetime import datetime, timezone
from email.parser import BytesParser
from email.policy import default as email_default_policy
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlparse

import yaml

from vc_eval import __version__
from vc_eval.accelerator import detect_accelerators
from vc_eval.engines import get_default_engines_for_language
from vc_eval.i18n import resolve_speech_language
from vc_eval.net_env import inspect_models_status
from vc_eval.scoring import SampleEvalResult, generate_plain_summary

from .showcase import (
    DEFAULT_MEDIA_DIR,
    ROOT_DIR,
    STATIC_DIR,
    build_engines_catalog_payload,
    build_showcase_payload,
    extract_waveform_96,
    load_rank_audit_payload,
    load_showcase_config,
)

MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB total upload limit
ALLOWED_AUDIO_EXTS = frozenset({".wav", ".mp3", ".flac", ".ogg", ".m4a", ".mp4", ".mov"})
_SAFE_TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_UI_PRESET_MAP = {
    "balanced": "standard",
    "strict_naturalness": "flagship",
    "voip_comm": "fast",
    "singing_pro": "singing",
}
_CANONICAL_PRESETS = frozenset({"fast", "standard", "all", "flagship", "singing"})

DEFAULT_BLIND_VOTES_PATH = ROOT_DIR / "results" / "web_blind_votes.jsonl"
DEFAULT_JOBS_DIR = ROOT_DIR / "results" / "web_jobs"


def _load_eval_cfg() -> dict:
    cfg_path = ROOT_DIR / "config.yaml"
    if cfg_path.is_file():
        try:
            loaded = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                return loaded
        except Exception:
            pass
    return {
        "runtime": {"language": "auto", "content_type": "speech", "device": "auto"},
        "weights": {"naturalness": 0.30, "acoustic": 0.30, "intelligibility": 0.20, "stability": 0.20},
        "sub_weights": {},
        "deid_gate": {"enabled": True, "mode": "standard"},
        "penalties": {"enabled": True},
    }


def _safe_filename(raw_name: str, fallback_stem: str = "clip") -> str:
    base = Path(str(raw_name or "")).name
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(base).stem).strip("_") or fallback_stem
    ext = Path(base).suffix.lower()
    if ext not in ALLOWED_AUDIO_EXTS:
        ext = ".wav"
    return f"{stem[:48]}{ext}"


def _is_safe_segment(raw_seg: str) -> bool:
    if not raw_seg or raw_seg in (".", ".."):
        return False
    if any(tok in raw_seg for tok in ("/", "\\", "\x00", "..")):
        return False
    return bool(_SAFE_TOKEN_RE.match(raw_seg))


def _resolve_safe_child(base_dir: Path, raw_parts: List[str]) -> Optional[Path]:
    """Resolve child path under base_dir strictly rejecting traversal, symlinks outside root, or encoded dots."""
    base_res = base_dir.resolve()
    clean_parts: List[str] = []
    for part in raw_parts:
        if "%" in part:
            decoded = unquote(part)
            if ".." in decoded or "/" in decoded or "\\" in decoded or "\x00" in decoded:
                return None
            part = decoded
        if not _is_safe_segment(part):
            return None
        clean_parts.append(part)
    candidate = base_res.joinpath(*clean_parts).resolve()
    try:
        if not candidate.is_relative_to(base_res):
            return None
    except Exception:
        return None
    return candidate


def _parse_range_header(range_hdr: str, total_size: int) -> Optional[Tuple[int, int]]:
    """Parse HTTP Range header ('bytes=start-end') into inclusive (start, end) or None if invalid."""
    if not range_hdr or total_size <= 0:
        return None
    m = re.match(r"^\s*bytes=(\d*)-(\d*)\s*$", range_hdr, re.IGNORECASE)
    if not m:
        return None
    s_raw, e_raw = m.group(1), m.group(2)
    if not s_raw and not e_raw:
        return None
    if not s_raw:
        suffix = int(e_raw)
        if suffix <= 0:
            return None
        start = max(0, total_size - suffix)
        end = total_size - 1
    elif not e_raw:
        start = int(s_raw)
        end = total_size - 1
    else:
        start = int(s_raw)
        end = min(int(e_raw), total_size - 1)
    if start < 0 or start >= total_size or end < start:
        return None
    return start, end


def _parse_multipart_form(content_type: str, body: bytes) -> Tuple[Dict[str, str], Dict[str, List[Tuple[str, bytes]]]]:
    """Parse multipart/form-data cleanly using Python 3.12 stdlib email.parser.BytesParser."""
    header_bytes = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8", errors="replace")
    msg = BytesParser(policy=email_default_policy).parsebytes(header_bytes + body)
    if not msg.is_multipart():
        raise ValueError("Expected multipart/form-data payload")

    fields: Dict[str, str] = {}
    files: Dict[str, List[Tuple[str, bytes]]] = {}
    for part in msg.iter_parts():
        field_name = part.get_param("name", header="content-disposition")
        if not field_name:
            continue
        filename = part.get_filename()
        payload = part.get_payload(decode=True)
        if payload is None:
            raw_str = part.get_payload()
            payload = raw_str.encode("utf-8") if isinstance(raw_str, str) else b""
        if filename is not None:
            files.setdefault(str(field_name), []).append((str(filename), bytes(payload)))
        else:
            fields[str(field_name)] = bytes(payload).decode("utf-8", errors="replace").strip()
    return fields, files


class JobStore:
    """Thread-safe evaluation job state, queue tracking, pruning & SSE event buffer."""

    def __init__(self) -> None:
        self._lock = threading.Condition()
        self._jobs: Dict[str, Dict[str, Any]] = {}

    def create(self, job_id: str, meta: Optional[Dict[str, Any]] = None, queue_position: Optional[int] = None) -> None:
        now = time.time()
        with self._lock:
            self._jobs[job_id] = {
                "job_id": job_id,
                "status": "queued",
                "queue_position": queue_position,
                "pct": 0,
                "message": "Queued",
                "events": [],
                "result": None,
                "error": None,
                "meta": dict(meta or {}),
                "created_at": now,
                "updated_at": now,
            }
            self._lock.notify_all()

    def set_queued(self, job_id: str, queue_position: int) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job["status"] in ("done", "error"):
                return
            changed = job.get("queue_position") != int(queue_position) or not job["events"]
            job["status"] = "queued"
            job["queue_position"] = int(queue_position)
            job["pct"] = 0
            msg = f"Queued at position #{int(queue_position)} (waiting for GPU)..."
            job["message"] = msg
            job["updated_at"] = time.time()
            if changed:
                job["events"].append((
                    "progress",
                    {
                        "type": "progress",
                        "job_id": job_id,
                        "status": "queued",
                        "queue_position": int(queue_position),
                        "pct": 0,
                        "message": msg,
                    },
                ))
            self._lock.notify_all()

    def set_running(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job["status"] in ("done", "error"):
                return
            job["status"] = "running"
            job["queue_position"] = None
            job["updated_at"] = time.time()
            self._lock.notify_all()

    def push_progress(self, job_id: str, pct: int, message: str, extra: Optional[Dict[str, Any]] = None) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            job["status"] = "running"
            job["queue_position"] = None
            job["pct"] = int(pct)
            job["message"] = str(message)
            job["updated_at"] = time.time()
            ev: Dict[str, Any] = {
                "type": "progress",
                "job_id": job_id,
                "status": "running",
                "queue_position": None,
                "pct": int(pct),
                "message": str(message),
            }
            if extra:
                ev.update(extra)
            job["events"].append(("progress", ev))
            self._lock.notify_all()

    def finish(self, job_id: str, result: Dict[str, Any]) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            job["status"] = "done"
            job["queue_position"] = None
            job["pct"] = 100
            job["message"] = "Completed"
            job["result"] = result
            job["updated_at"] = time.time()
            job["events"].append(("done", result))
            self._lock.notify_all()

    def fail(self, job_id: str, error_msg: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            job["status"] = "error"
            job["queue_position"] = None
            job["error"] = str(error_msg)
            job["message"] = str(error_msg)
            job["updated_at"] = time.time()
            job["events"].append(("error", {"ok": False, "job_id": job_id, "error": str(error_msg)}))
            self._lock.notify_all()

    def get(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return None
            return {
                "ok": True,
                "job_id": job["job_id"],
                "status": job["status"],
                "queue_position": job.get("queue_position"),
                "pct": job["pct"],
                "message": job["message"],
                "result": copy.deepcopy(job["result"]),
                "error": job["error"],
            }

    def prune_old_jobs(self, jobs_dir: Path, max_age_sec: float = 3600.0, max_jobs: int = 30) -> int:
        """Remove expired or overflow completed/failed jobs and their temp directories safely."""
        now = time.time()
        removed_ids: List[str] = []
        active_ids: set[str] = set()
        with self._lock:
            for jid, j in list(self._jobs.items()):
                if j["status"] in ("queued", "running"):
                    active_ids.add(jid)
                    continue
                if (now - float(j.get("updated_at") or j.get("created_at") or now)) > max_age_sec:
                    removed_ids.append(jid)
                    self._jobs.pop(jid, None)

            if len(self._jobs) > max_jobs:
                terminal_jobs = sorted(
                    (
                        (float(j.get("updated_at") or j.get("created_at") or 0.0), jid)
                        for jid, j in self._jobs.items()
                        if j["status"] in ("done", "error")
                    ),
                    key=lambda x: x[0],
                )
                overflow = len(self._jobs) - max_jobs
                for _ts, jid in terminal_jobs[:overflow]:
                    removed_ids.append(jid)
                    self._jobs.pop(jid, None)
            self._lock.notify_all()

        pruned = 0
        for jid in removed_ids:
            d = jobs_dir / jid
            if d.is_dir():
                shutil.rmtree(d, ignore_errors=True)
                pruned += 1

        if jobs_dir.is_dir():
            for child in list(jobs_dir.iterdir()):
                if not child.is_dir():
                    continue
                if child.name in active_ids:
                    continue
                try:
                    mtime = child.stat().st_mtime
                except OSError:
                    continue
                if child.name not in self._jobs and (now - mtime) > max_age_sec:
                    shutil.rmtree(child, ignore_errors=True)
                    pruned += 1
        return pruned

    def wait_events(self, job_id: str, offset: int, timeout: float = 15.0) -> Tuple[List[Tuple[str, Dict[str, Any]]], bool, bool]:
        """Return (new_events, terminal_reached, exists)."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return [], True, False
            if len(job["events"]) <= offset and job["status"] not in ("done", "error"):
                self._lock.wait(timeout=timeout)
                job = self._jobs.get(job_id)
                if job is None:
                    return [], True, False
            evs = list(job["events"][offset:])
            terminal = job["status"] in ("done", "error") and (offset + len(evs) >= len(job["events"]))
            return evs, terminal, True


def _serialize_eval_results(
    results: List[SampleEvalResult],
    cfg: dict,
    job_id: str,
    eff_lang: str,
    content_type: str,
    preset: str,
    accel_info: Dict[str, Any],
    engines_used: List[str],
) -> Dict[str, Any]:
    srcs = [r for r in results if r.is_source]
    vcs = [r for r in results if not r.is_source]
    src_ref = srcs[0] if srcs else None

    ranked_vcs = sorted(vcs if vcs else results, key=lambda x: (-float(x.total_score), str(x.name)))
    rank_by_id = {id(r): idx for idx, r in enumerate(ranked_vcs, start=1)}

    samples_out: List[Dict[str, Any]] = []
    for idx, r in enumerate(results):
        wf, dur_s = extract_waveform_96(r.path, num_bins=96)
        dur_val = float(r.dsp.get("duration_sec") or dur_s or 0.0)
        rms_val = float(r.dsp.get("active_rms_db") or r.dsp.get("rms_db") or -22.0)
        vs_delta: Optional[float] = None
        if src_ref is not None and not r.is_source:
            vs_delta = round(float(r.total_score - src_ref.total_score), 3)
        fname = Path(str(r.path)).name
        samples_out.append({
            "id": f"sample_{idx}",
            "name": str(r.name),
            "is_source": bool(r.is_source),
            "audio_url": f"/api/job-media/{job_id}/{fname}",
            "total_score": round(float(r.total_score), 3),
            "grade": str(r.grade),
            "rank": None if r.is_source else rank_by_id.get(id(r), 1),
            "vs_source_delta": vs_delta,
            "deid_gate": str(r.dsp.get("deid_gate_status") or r.raw_metrics.get("deid_gate_status") or "G_NA"),
            "dim_scores": {k: (round(float(v), 3) if v is not None else None) for k, v in (r.dim_scores or {}).items()},
            "engine_scores": {k: (round(float(v), 3) if v is not None else None) for k, v in (r.engine_scores or {}).items() if v is not None},
            "waveform": wf,
            "duration_sec": round(dur_val, 2),
            "rms_db": round(rms_val, 2),
            "diagnostics": list(r.diagnostics or []),
            "timelines": dict(r.timelines or {}),
        })

    summary = generate_plain_summary(results, cfg)
    winner = ranked_vcs[0] if ranked_vcs else None
    cert = {
        "certificate_id": f"VEL-{job_id[:8].upper()}",
        "evaluated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "version": __version__,
        "language": eff_lang,
        "content_type": content_type,
        "preset": preset,
        "accel": str(accel_info.get("summary_badge") or "CPU"),
        "engines_used": list(engines_used),
        "winner_name": str(winner.name) if winner else "",
        "winner_score": round(float(winner.total_score), 3) if winner else 0.0,
        "winner_grade": str(winner.grade) if winner else "C",
    }
    return {
        "ok": True,
        "job_id": job_id,
        "status": "done",
        "samples": samples_out,
        "summary": summary,
        "certificate": cert,
    }


def _compute_vote_aggregate(votes_path: Path, showcase_payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    if votes_path.is_file():
        for ln in votes_path.read_text(encoding="utf-8", errors="replace").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                rec = json.loads(ln)
                if isinstance(rec, dict):
                    rows.append(rec)
            except Exception:
                continue

    total = len(rows)
    if total == 0:
        return {
            "total_votes": 0,
            "our_wins": 0,
            "our_win_pct": 0.0,
            "agreed_with_machine_pct": 0.0,
            "disagreement_diagnosis": "No blind votes recorded yet.",
        }

    our_wins = sum(1 for r in rows if bool(r.get("is_ours")))
    agreed = sum(1 for r in rows if bool(r.get("agreed_with_machine")))
    disagreements = [r for r in rows if not bool(r.get("agreed_with_machine"))]

    our_pct = round(our_wins / total * 100.0, 1)
    agree_pct = round(agreed / total * 100.0, 1)

    if not disagreements:
        diag = f"100% ear-vs-machine alignment across {total} blind vote(s)."
    else:
        cats: Dict[str, int] = {}
        for d in disagreements:
            sc = str(d.get("scenario_id") or "general")
            cats[sc] = cats.get(sc, 0) + 1
        top_sc = max(cats.items(), key=lambda x: x[1])[0]
        diag = (
            f"{len(disagreements)}/{total} blind vote(s) diverged from machine rank "
            f"(most frequent in '{top_sc}'); inspect perceptual weights or warm timbre preference."
        )
        # Enhance with vc_eval.human_aligner.diagnose_rank_disagreements when available
        try:
            from vc_eval import human_aligner as ha

            fn = getattr(ha, "diagnose_rank_disagreements", None)
            if callable(fn) and showcase_payload:
                eval_recs: List[Dict[str, Any]] = []
                for sc_item in showcase_payload.get("scenarios", []):
                    sid = sc_item["id"]
                    for c in sc_item.get("candidates", []):
                        dims = c.get("dim_scores") or {}
                        rec_d: Dict[str, Any] = {
                            "name": f"{sid}:{c['id']}",
                            "total_score": c.get("total_score"),
                            "dim_naturalness": dims.get("naturalness"),
                            "dim_acoustic": dims.get("acoustic"),
                            "dim_intelligibility": dims.get("intelligibility"),
                            "dim_stability": dims.get("stability"),
                        }
                        for ek, ev in (c.get("engine_scores") or {}).items():
                            rec_d[f"eng_{ek}"] = ev
                        eval_recs.append(rec_d)
                vote_tuples = [
                    (f"{r.get('scenario_id')}:{r.get('chosen_candidate_id')}", f"{r.get('scenario_id')}:{r.get('machine_winner_id')}", "A")
                    for r in rows
                    if r.get("scenario_id") and r.get("chosen_candidate_id") and r.get("machine_winner_id")
                    and r.get("chosen_candidate_id") != r.get("machine_winner_id")
                ]
                if vote_tuples and eval_recs:
                    d_res = fn(vote_tuples, eval_recs, _load_eval_cfg())
                    dim_sum = d_res.get("dimension_attribution_summary") or {}
                    if dim_sum:
                        top_dim = max(dim_sum.items(), key=lambda x: x[1])[0]
                        diag = f"{len(disagreements)}/{total} divergence(s) in '{top_sc}'; primary driver: {top_dim}."
        except Exception:
            pass

    return {
        "total_votes": total,
        "our_wins": our_wins,
        "our_win_pct": our_pct,
        "agreed_with_machine_pct": agree_pct,
        "disagreement_diagnosis": diag,
    }


class WebEvalServer(ThreadingHTTPServer):
    """Threaded stdlib HTTP server holding showcase config, job store, GPU queue, and vote storage."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: Tuple[str, int],
        showcase_cfg: Optional[Dict[str, Any]] = None,
        media_dir: Optional[Path] = None,
        static_dir: Optional[Path] = None,
        votes_path: Optional[Path] = None,
        jobs_dir: Optional[Path] = None,
        evaluator_factory: Optional[Callable[..., Any]] = None,
        access_token: Optional[str] = None,
    ) -> None:
        self.showcase_cfg = showcase_cfg if showcase_cfg is not None else load_showcase_config()
        self.media_dir = Path(media_dir) if media_dir is not None else DEFAULT_MEDIA_DIR
        self.static_dir = Path(static_dir) if static_dir is not None else STATIC_DIR
        self.votes_path = Path(votes_path) if votes_path is not None else DEFAULT_BLIND_VOTES_PATH
        self.jobs_dir = Path(jobs_dir) if jobs_dir is not None else DEFAULT_JOBS_DIR
        self.evaluator_factory = evaluator_factory
        raw_tok = os.environ.get("VC_EVAL_WEB_TOKEN", "") if access_token is None else access_token
        self.access_token = str(raw_tok or "").strip()
        self.jobs = JobStore()
        self.vote_lock = threading.Lock()
        self._eval_sem = threading.Semaphore(1)
        self._queue_lock = threading.Lock()
        self._queued_ids: List[str] = []
        super().__init__(server_address, WebEvalRequestHandler)

    def _prune_old_jobs(self, max_age_sec: float = 3600.0, max_jobs: int = 30) -> int:
        return self.jobs.prune_old_jobs(self.jobs_dir, max_age_sec=max_age_sec, max_jobs=max_jobs)

    def handle_error(self, request: Any, client_address: Any) -> None:
        import sys

        exc = sys.exc_info()[1]
        if isinstance(exc, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)


class WebEvalRequestHandler(BaseHTTPRequestHandler):
    """HTTP/1.1 + SSE request handler for Voice Eval Lab Web UI & API."""

    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        # Keep stdout/stderr clean during CLI runs & unit tests
        return

    def _send_bytes(self, status: int, content_type: str, data: bytes, extra_headers: Optional[Dict[str, str]] = None) -> None:
        try:
            self.send_response(status)
            if status != HTTPStatus.NO_CONTENT:
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Access-Token")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD" and status != HTTPStatus.NO_CONTENT and data:
                self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    def _send_json(self, status: int, payload: Any) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", raw)

    def _check_access_token(self) -> bool:
        expected = getattr(self.server, "access_token", "")
        if not expected:
            return True
        provided = str(self.headers.get("X-Access-Token") or "").strip()
        if not provided:
            qs = parse_qs(urlparse(self.path).query)
            provided = str((qs.get("token") or [""])[0]).strip()
        return bool(provided) and hmac.compare_digest(provided, expected)

    def _read_json_body(self, max_bytes: int = 1024 * 1024) -> Tuple[Optional[dict], Optional[Tuple[int, str]]]:
        try:
            cl = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None, (HTTPStatus.BAD_REQUEST, "Invalid Content-Length")
        if cl <= 0 or cl > max_bytes:
            return None, (HTTPStatus.BAD_REQUEST, "Request body missing or too large")
        raw = self.rfile.read(cl)
        try:
            obj = json.loads(raw.decode("utf-8"))
        except Exception:
            return None, (HTTPStatus.BAD_REQUEST, "Invalid JSON payload")
        if not isinstance(obj, dict):
            return None, (HTTPStatus.BAD_REQUEST, "JSON body must be an object")
        return obj, None

    def _serve_static_file(self, rel_path: str) -> None:
        if rel_path in ("", "/"):
            target = "index.html"
        else:
            target = rel_path.lstrip("/")

        if target == "static_data.js":
            self._send_bytes(
                HTTPStatus.OK,
                "application/javascript; charset=utf-8",
                b"window.__VC_EVAL_STATIC_DATA__ = null;\n",
            )
            return

        if target == "favicon.ico":
            self._send_bytes(HTTPStatus.NO_CONTENT, "image/x-icon", b"")
            return

        parts = [p for p in target.split("/") if p]
        resolved = _resolve_safe_child(self.server.static_dir, parts)
        if resolved is None or not resolved.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Static asset not found"})
            return

        ctype, _ = mimetypes.guess_type(str(resolved))
        if resolved.suffix.lower() == ".js":
            ctype = "application/javascript; charset=utf-8"
        elif resolved.suffix.lower() == ".css":
            ctype = "text/css; charset=utf-8"
        elif resolved.suffix.lower() == ".html":
            ctype = "text/html; charset=utf-8"
        elif not ctype:
            ctype = "application/octet-stream"
        data = resolved.read_bytes()
        self._send_bytes(HTTPStatus.OK, ctype, data)

    def _serve_media_file(self, base_dir: Path, raw_rel: str) -> None:
        # Reject raw traversal patterns before decoding or normalizing
        if any(bad in raw_rel for bad in ("..", "\\", "\x00")) or any(
            bad in raw_rel.lower() for bad in ("%2e", "%5c", "%00")
        ):
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Path traversal forbidden"})
            return
        parts = [p for p in raw_rel.split("/") if p]
        if len(parts) != 2:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid media path"})
            return
        resolved = _resolve_safe_child(base_dir, parts)
        if resolved is None:
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Invalid media path"})
            return
        if not resolved.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Media file not found"})
            return

        total = resolved.stat().st_size
        ctype, _ = mimetypes.guess_type(str(resolved))
        if not ctype:
            ctype = "audio/wav"

        range_hdr = self.headers.get("Range")
        if range_hdr:
            parsed = _parse_range_header(range_hdr, total)
            if parsed is None:
                self._send_bytes(
                    HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE,
                    "application/json; charset=utf-8",
                    json.dumps({"ok": False, "error": "Invalid Range"}).encode("utf-8"),
                    extra_headers={"Content-Range": f"bytes */{total}", "Accept-Ranges": "bytes"},
                )
                return
            start, end = parsed
            length = end - start + 1
            with open(resolved, "rb") as fh:
                fh.seek(start)
                chunk = fh.read(length)
            self._send_bytes(
                HTTPStatus.PARTIAL_CONTENT,
                ctype,
                chunk,
                extra_headers={
                    "Content-Range": f"bytes {start}-{end}/{total}",
                    "Accept-Ranges": "bytes",
                },
            )
            return

        data = resolved.read_bytes()
        self._send_bytes(HTTPStatus.OK, ctype, data, extra_headers={"Accept-Ranges": "bytes"})

    def _handle_health(self) -> None:
        accel = detect_accelerators()
        statuses = inspect_models_status()
        engines_total = len(statuses)
        engines_ready = sum(1 for s in statuses if s.get("ready"))
        rank_audit = load_rank_audit_payload()
        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "version": __version__,
                "mode": "server",
                "auth_required": bool(getattr(self.server, "access_token", "")),
                "accel": accel,
                "engines_ready": engines_ready,
                "engines_total": engines_total,
                "rank_audit_summary": rank_audit.get("summary") or {},
            },
        )

    def _handle_showcase(self) -> None:
        payload = build_showcase_payload(
            showcase_cfg=self.server.showcase_cfg,
            media_dir=self.server.media_dir,
            media_url_prefix="/api/media",
        )
        self._send_json(HTTPStatus.OK, payload)

    def _handle_rank_audit(self) -> None:
        self._send_json(HTTPStatus.OK, load_rank_audit_payload())

    def _handle_engines(self) -> None:
        self._send_json(HTTPStatus.OK, build_engines_catalog_payload())

    def _handle_job_poll(self, job_id: str) -> None:
        if not _is_safe_segment(job_id):
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid job_id"})
            return
        job = self.server.jobs.get(job_id)
        if job is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Job not found"})
            return
        self._send_json(HTTPStatus.OK, job)

    def _handle_job_events(self, job_id: str) -> None:
        if not _is_safe_segment(job_id):
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid job_id"})
            return
        if self.server.jobs.get(job_id) is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Job not found"})
            return

        try:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Access-Token")
            self.end_headers()

            offset = 0
            while True:
                evs, terminal, exists = self.server.jobs.wait_events(job_id, offset, timeout=15.0)
                if not exists:
                    break
                if not evs:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
                    if terminal:
                        break
                    continue
                for ev_name, ev_data in evs:
                    offset += 1
                    chunk = (
                        f"event: {ev_name}\n"
                        f"data: {json.dumps(ev_data, ensure_ascii=False)}\n\n"
                    ).encode("utf-8")
                    self.wfile.write(chunk)
                    self.wfile.flush()
                if terminal:
                    break
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            self.close_connection = True

    def _drain_small_body(self, max_drain: int = 1024 * 1024) -> None:
        try:
            cl = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            cl = 0
        if 0 < cl <= max_drain:
            try:
                self.rfile.read(cl)
            except Exception:
                pass
        elif cl > max_drain:
            self.close_connection = True

    def _handle_evaluate_post(self) -> None:
        if not self._check_access_token():
            self._drain_small_body()
            self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Access token required"})
            return

        ct = str(self.headers.get("Content-Type") or "")
        if "multipart/form-data" not in ct.lower():
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Content-Type must be multipart/form-data"})
            return

        try:
            cl = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid Content-Length"})
            return
        if cl <= 0:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Empty upload body"})
            return
        if cl > MAX_UPLOAD_BYTES:
            self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"ok": False, "error": "Upload exceeds 50 MB limit"})
            return

        raw_body = self.rfile.read(cl)
        if len(raw_body) > MAX_UPLOAD_BYTES:
            self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"ok": False, "error": "Upload exceeds 50 MB limit"})
            return

        try:
            fields, files = _parse_multipart_form(ct, raw_body)
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": f"Multipart parse failed: {exc}"})
            return

        # Collect source (optional) & 1..6 samples
        src_entries = files.get("source") or []
        sample_entries: List[Tuple[str, bytes]] = []
        for k in sorted(files.keys()):
            if k in ("samples", "samples[]") or k.startswith("sample_"):
                sample_entries.extend(files[k])

        if not sample_entries:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Please upload 1 to 6 audio samples"})
            return
        if len(sample_entries) > 6:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "At most 6 audio samples are allowed"})
            return

        total_file_bytes = sum(len(b) for _, b in src_entries) + sum(len(b) for _, b in sample_entries)
        if total_file_bytes > MAX_UPLOAD_BYTES:
            self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"ok": False, "error": "Total uploaded audio exceeds 50 MB"})
            return

        for fname, fbytes in src_entries + sample_entries:
            ext = Path(fname).suffix.lower()
            if ext not in ALLOWED_AUDIO_EXTS:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": f"Unsupported file extension '{ext}'. Allowed: {sorted(ALLOWED_AUDIO_EXTS)}"},
                )
                return
            if not fbytes:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": f"Uploaded file '{fname}' is empty"})
                return

        language = str(fields.get("language") or "auto").strip().lower()
        content_type = str(fields.get("content_type") or "speech").strip().lower()
        if content_type not in ("speech", "singing"):
            content_type = "speech"
        raw_preset = str(fields.get("preset") or "fast").strip().lower()
        preset = _UI_PRESET_MAP.get(raw_preset, raw_preset)
        if preset not in _CANONICAL_PRESETS:
            preset = "fast"
        if preset == "singing":
            content_type = "singing"
        ref_text = fields.get("ref_text") or None

        job_id = uuid.uuid4().hex[:16]
        job_dir = self.server.jobs_dir / job_id
        job_dir.mkdir(parents=True, exist_ok=True)

        source_path: Optional[Path] = None
        if src_entries:
            s_fname, s_bytes = src_entries[0]
            source_path = job_dir / ("source_" + _safe_filename(s_fname, "source"))
            source_path.write_bytes(s_bytes)

        eval_items: List[Dict[str, Optional[str]]] = []
        for idx, (fname, fbytes) in enumerate(sample_entries):
            safe_name = f"s{idx+1}_" + _safe_filename(fname, f"sample_{idx+1}")
            dest_p = job_dir / safe_name
            dest_p.write_bytes(fbytes)
            eval_items.append({
                "path": str(dest_p),
                "name": Path(fname).stem or f"Sample {idx+1}",
                "group": f"Sample {idx+1}",
                "ref_text": ref_text,
                "hotwords": None,
                "source_path": str(source_path) if source_path else None,
                "target_path": None,
                "is_source": False,
            })

        self.server._prune_old_jobs()
        server_ref = self.server
        with server_ref._queue_lock:
            server_ref._queued_ids.append(job_id)
            initial_pos = len(server_ref._queued_ids)
        self.server.jobs.create(
            job_id,
            meta={"language": language, "content_type": content_type, "preset": preset},
            queue_position=initial_pos,
        )

        def _worker() -> None:
            acquired = server_ref._eval_sem.acquire(blocking=False)
            if not acquired:
                with server_ref._queue_lock:
                    cur_pos = (
                        server_ref._queued_ids.index(job_id) + 1
                        if job_id in server_ref._queued_ids
                        else 1
                    )
                server_ref.jobs.set_queued(job_id, cur_pos)
                server_ref._eval_sem.acquire()

            try:
                with server_ref._queue_lock:
                    if job_id in server_ref._queued_ids:
                        server_ref._queued_ids.remove(job_id)
                    waiting_ids = list(server_ref._queued_ids)
                for q_idx, qid in enumerate(waiting_ids, start=1):
                    server_ref.jobs.set_queued(qid, q_idx)
                server_ref.jobs.set_running(job_id)

                cfg = _load_eval_cfg()
                cfg.setdefault("runtime", {})["language"] = language
                cfg.setdefault("runtime", {})["content_type"] = content_type
                eff_lang = resolve_speech_language(language)
                sel_engines = get_default_engines_for_language(eff_lang, preset=preset, content_type=content_type)
                engines_used = [k for k, v in sel_engines.items() if v]

                def _prog(pct: int, msg: str) -> None:
                    server_ref.jobs.push_progress(job_id, pct, msg)

                def _ev(ev_payload: Dict[str, object]) -> None:
                    if ev_payload.get("type") in ("engine_start", "engine_done"):
                        pct_v = int(ev_payload.get("pct") or 0)
                        eng_name = str(ev_payload.get("name") or ev_payload.get("key") or "")
                        status_v = str(ev_payload.get("status") or ev_payload.get("type") or "")
                        server_ref.jobs.push_progress(
                            job_id,
                            pct_v,
                            f"{eng_name} ({status_v})",
                            extra={"engine_event": ev_payload},
                        )

                if server_ref.evaluator_factory is not None:
                    evaluator = server_ref.evaluator_factory(cfg, selected_engines=sel_engines, language=eff_lang)
                else:
                    import vc_eval.engine as eng_mod

                    evaluator = eng_mod.SerialMultiEngineEvaluator(cfg, selected_engines=sel_engines, language=eff_lang)

                server_ref.jobs.push_progress(job_id, 2, f"Starting evaluation ({preset} / {eff_lang})...")
                results = evaluator.evaluate_items(
                    eval_items,
                    progress_cb=_prog,
                    include_source_baseline=bool(source_path),
                    event_cb=_ev,
                )
                accel_info = getattr(evaluator, "accel_info", None) or detect_accelerators()
                done_payload = _serialize_eval_results(
                    results=results,
                    cfg=cfg,
                    job_id=job_id,
                    eff_lang=eff_lang,
                    content_type=content_type,
                    preset=preset,
                    accel_info=accel_info,
                    engines_used=engines_used,
                )
                server_ref.jobs.finish(job_id, done_payload)
            except Exception as exc:
                server_ref.jobs.fail(job_id, str(exc))
            finally:
                with server_ref._queue_lock:
                    if job_id in server_ref._queued_ids:
                        server_ref._queued_ids.remove(job_id)
                server_ref._eval_sem.release()

        t = threading.Thread(target=_worker, name=f"web-eval-{job_id[:8]}", daemon=True)
        t.start()
        self._send_json(HTTPStatus.OK, {"ok": True, "job_id": job_id})

    def _handle_blind_vote_post(self) -> None:
        obj, err = self._read_json_body()
        if err is not None:
            self._send_json(err[0], {"ok": False, "error": err[1]})
            return
        assert obj is not None

        scenario_id = str(obj.get("scenario_id") or "").strip()
        chosen_raw = str(obj.get("chosen_candidate_id") or obj.get("winner_id") or obj.get("choice") or "").strip()
        if not scenario_id or not chosen_raw:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "scenario_id and chosen_candidate_id are required"})
            return

        showcase = build_showcase_payload(
            showcase_cfg=self.server.showcase_cfg,
            media_dir=self.server.media_dir,
            media_url_prefix="/api/media",
        )
        sc = next((s for s in showcase.get("scenarios", []) if s["id"] == scenario_id), None)
        if sc is None:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": f"Unknown scenario_id: {scenario_id}"})
            return

        cands = sc.get("candidates", [])
        chosen = next(
            (c for c in cands if c["id"] == chosen_raw or c.get("blind_label") == chosen_raw),
            None,
        )
        if chosen is None:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": f"Unknown candidate '{chosen_raw}' in scenario '{scenario_id}'"})
            return

        machine_best = min(cands, key=lambda c: int(c.get("rank") or 99))
        agreed = bool(chosen["id"] == machine_best["id"])

        record = {
            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "scenario_id": scenario_id,
            "chosen_candidate_id": chosen["id"],
            "chosen_blind_label": chosen.get("blind_label"),
            "chosen_brand": chosen.get("brand_name"),
            "is_ours": bool(chosen.get("is_ours")),
            "machine_winner_id": machine_best["id"],
            "agreed_with_machine": agreed,
        }

        votes_path = self.server.votes_path
        with self.server.vote_lock:
            votes_path.parent.mkdir(parents=True, exist_ok=True)
            with open(votes_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
            agg = _compute_vote_aggregate(votes_path, showcase_payload=showcase)

        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                **agg,
                "chosen_candidate_id": chosen["id"],
                "is_ours": bool(chosen.get("is_ours")),
                "machine_winner_id": machine_best["id"],
                "agreed_with_machine": agreed,
            },
        )

    def do_OPTIONS(self) -> None:
        self._send_bytes(HTTPStatus.NO_CONTENT, "text/plain; charset=utf-8", b"")

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        raw_path = parsed.path

        if raw_path == "/api/health":
            self._handle_health()
        elif raw_path == "/api/showcase":
            self._handle_showcase()
        elif raw_path == "/api/rank-audit":
            self._handle_rank_audit()
        elif raw_path == "/api/engines":
            self._handle_engines()
        elif raw_path == "/api/blind/vote":
            with self.server.vote_lock:
                agg = _compute_vote_aggregate(self.server.votes_path)
            self._send_json(HTTPStatus.OK, {"ok": True, **agg})
        elif raw_path.startswith("/api/media/"):
            self._serve_media_file(self.server.media_dir, raw_path[len("/api/media/") :])
        elif raw_path.startswith("/api/job-media/"):
            self._serve_media_file(self.server.jobs_dir, raw_path[len("/api/job-media/") :])
        elif raw_path.startswith("/api/jobs/") and raw_path.endswith("/events"):
            jid = raw_path[len("/api/jobs/") : -len("/events")].strip("/")
            self._handle_job_events(jid)
        elif raw_path.startswith("/api/jobs/"):
            jid = raw_path[len("/api/jobs/") :].strip("/")
            self._handle_job_poll(jid)
        elif raw_path.startswith("/api/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "API endpoint not found"})
        else:
            self._serve_static_file(raw_path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        raw_path = parsed.path
        if raw_path == "/api/evaluate":
            self._handle_evaluate_post()
        elif raw_path == "/api/blind/vote":
            self._handle_blind_vote_post()
        else:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "API endpoint not found"})


def create_web_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    showcase_config: Optional[Path | str] = None,
    media_dir: Optional[Path] = None,
    static_dir: Optional[Path] = None,
    votes_path: Optional[Path] = None,
    jobs_dir: Optional[Path] = None,
    evaluator_factory: Optional[Callable[..., Any]] = None,
    access_token: Optional[str] = None,
) -> WebEvalServer:
    """Create configured WebEvalServer (use port=0 for ephemeral OS-assigned port in tests)."""
    sc_cfg = load_showcase_config(showcase_config)
    return WebEvalServer(
        (str(host), int(port)),
        showcase_cfg=sc_cfg,
        media_dir=media_dir,
        static_dir=static_dir,
        votes_path=votes_path,
        jobs_dir=jobs_dir,
        evaluator_factory=evaluator_factory,
        access_token=access_token,
    )


def run_web_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    showcase_config: Optional[Path | str] = None,
    open_browser: bool = False,
    access_token: Optional[str] = None,
) -> None:
    """Start blocking WebEvalServer and pre-warm showcase assets."""
    srv = create_web_server(
        host=host,
        port=port,
        showcase_config=showcase_config,
        access_token=access_token,
    )
    build_showcase_payload(showcase_cfg=srv.showcase_cfg, media_dir=srv.media_dir, media_url_prefix="/api/media")
    actual_port = srv.server_address[1]
    disp_host = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host
    url = f"http://{disp_host}:{actual_port}/"
    auth_note = " [access-token protected]" if srv.access_token else ""
    print(f"Voice Eval Lab Web Arena v{__version__} listening on {host}:{actual_port} ({url}){auth_note}")
    if host in ("0.0.0.0", "::"):
        try:
            import socket

            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.connect(("8.8.8.8", 80))
                lan_ip = s.getsockname()[0]
                print(f"LAN share URL: http://{lan_ip}:{actual_port}/")
            finally:
                s.close()
        except Exception:
            pass
    if open_browser:
        import webbrowser

        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
