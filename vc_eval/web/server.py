"""Zero-dependency Python 3.12 stdlib HTTP/SSE server for Voice Eval Lab Web Arena & Online Eval Lab."""

from __future__ import annotations

import copy
import hmac
import json
import math
import mimetypes
import numbers
import os
import re
import shutil
import socket
import threading
import time
import uuid
from collections import OrderedDict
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
from vc_eval.latency import LatencySessionManager, protocol as latency_protocol
from vc_eval.net_env import inspect_models_status
from vc_eval.runtime_cache import detect_gpu_free_vram_gb, get_model_cache
from vc_eval.scoring import (
    SampleEvalResult,
    are_results_comparable,
    display_grade,
    display_total_score,
    generate_plain_summary,
    get_result_content_type,
    get_result_eval_coverage,
    is_result_rank_eligible,
    recompute_all,
    sort_results_for_display,
)

from .showcase import (
    DEFAULT_MEDIA_DIR,
    DEFAULT_WEB_CACHE_DIR,
    ROOT_DIR,
    STATIC_DIR,
    _attach_timeline_anomalies,
    _serialize_compact_dsp,
    _serialize_recommendations,
    _serialize_scalar_raw_metrics,
    build_engines_catalog_payload,
    build_rules_breakdown_payload,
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
_VOIP_ALLOWLIST = frozenset({
    "none",
    "discord_32k",
    "discord_32k_loss5",
    "discord_64k",
    "game_voip_24k",
    "game_voip_24k_loss10",
    "tiktok_live_48k",
})
_MUSHRA_CACHE_MAX = 64

DEFAULT_BLIND_VOTES_PATH = DEFAULT_WEB_CACHE_DIR / "blind_votes.jsonl"
DEFAULT_JOBS_DIR = DEFAULT_WEB_CACHE_DIR / "uploads"
DEFAULT_LATENCY_DIR = DEFAULT_WEB_CACHE_DIR / "latency"
MAX_LATENCY_IMPORT_BYTES = 160 * 1024 * 1024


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

    def prune_old_jobs(
        self,
        jobs_dir: Path,
        max_age_sec: float = 3600.0,
        max_jobs: int = 30,
        keep_dirs: Optional[set[str]] = None,
    ) -> int:
        """Remove expired or overflow completed/failed jobs and their temp directories safely."""
        now = time.time()
        removed_ids: List[str] = []
        protected_dirs: set[str] = set(keep_dirs or ())
        with self._lock:
            for jid, j in list(self._jobs.items()):
                if j["status"] in ("queued", "running"):
                    protected_dirs.add(jid)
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
            known_ids = set(self._jobs.keys())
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
                if child.name in protected_dirs or child.name in known_ids:
                    continue
                try:
                    mtime = child.stat().st_mtime
                except OSError:
                    continue
                if (now - mtime) > max_age_sec:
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


def _normalize_weights_dict(raw_w: Optional[Dict[str, Any]], fallback: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    base = fallback or {"naturalness": 0.30, "acoustic": 0.30, "intelligibility": 0.20, "stability": 0.20}
    if not isinstance(raw_w, dict):
        return dict(base)
    keys = ("naturalness", "acoustic", "intelligibility", "stability")
    cleaned: Dict[str, float] = {}
    for k in keys:
        try:
            fv = float(raw_w.get(k, base.get(k, 0.25)))
            cleaned[k] = max(0.0, fv) if math.isfinite(fv) else float(base.get(k, 0.25))
        except (TypeError, ValueError):
            cleaned[k] = float(base.get(k, 0.25))
    total = sum(cleaned.values())
    if total <= 0.0:
        return dict(base)
    return {k: round(cleaned[k] / total, 4) for k in keys}


def _serialize_eval_results(
    results: List[SampleEvalResult],
    cfg: dict,
    job_id: str,
    eff_lang: str,
    content_type: str,
    preset: str,
    accel_info: Dict[str, Any],
    engines_used: List[str],
    voip_profile: str = "none",
    deid_mode: str = "standard",
) -> Dict[str, Any]:
    srcs = [r for r in results if r.is_source]
    vcs = [r for r in results if not r.is_source]
    src_by_ct = {get_result_content_type(r, cfg): r for r in srcs}

    ranked_vcs = sort_results_for_display(vcs if vcs else results, cfg)
    summary = generate_plain_summary(results, cfg)
    is_mixed_srv = bool(summary.get("is_mixed_domains"))
    rank_by_id: Dict[int, Optional[int]] = {}
    dom_seq: Dict[str, int] = {}
    for r in ranked_vcs:
        if r.is_source or not is_result_rank_eligible(r, cfg):
            rank_by_id[id(r)] = None
            continue
        dom_k = get_result_content_type(r, cfg) if is_mixed_srv else "all"
        dom_seq[dom_k] = dom_seq.get(dom_k, 0) + 1
        rank_by_id[id(r)] = dom_seq[dom_k]

    samples_out: List[Dict[str, Any]] = []
    for idx, r in enumerate(results):
        wf, dur_s = extract_waveform_96(r.path, num_bins=96)
        dur_val = float(r.dsp.get("duration_sec") or dur_s or 0.0)
        rms_val = float(r.dsp.get("active_rms_db") or r.dsp.get("rms_db") or -22.0)
        r_ct = get_result_content_type(r, cfg)
        cov_r = get_result_eval_coverage(r, cfg)
        disp_tot = display_total_score(r, cfg)
        disp_grd = display_grade(r, cfg)
        same_src = src_by_ct.get(r_ct)
        vs_delta: Optional[float] = None
        if same_src is not None and not r.is_source and disp_tot is not None and are_results_comparable(r, same_src, cfg):
            vs_delta = round(float(disp_tot - float(same_src.total_score)), 3)
        fname = Path(str(r.path)).name
        eng_map = {k: round(float(v), 3) for k, v in (r.engine_scores or {}).items() if v is not None}
        if "speaker" not in eng_map and eng_map.get("campp") is not None:
            eng_map["speaker"] = eng_map["campp"]
        samples_out.append({
            "id": f"sample_{idx}",
            "name": str(r.name),
            "is_source": bool(r.is_source),
            "content_type": r_ct,
            "audio_url": f"/api/job-media/{job_id}/{fname}",
            "total_score": round(float(disp_tot), 3) if disp_tot is not None else None,
            "grade": disp_grd,
            "rank": None if r.is_source else rank_by_id.get(id(r)),
            "score_valid": bool(cov_r["score_valid"]),
            "rank_eligible": bool(cov_r["rank_eligible"]),
            "eval_coverage": cov_r,
            "vs_source_delta": vs_delta,
            "deid_gate": str(r.dsp.get("deid_gate_status") or r.raw_metrics.get("deid_gate_status") or "G_NA"),
            "dim_scores": {k: (round(float(v), 3) if v is not None else None) for k, v in (r.dim_scores or {}).items()},
            "engine_scores": eng_map,
            "raw_metrics": _serialize_scalar_raw_metrics(r.raw_metrics),
            "dsp": _serialize_compact_dsp(r.dsp),
            "rank_diagnostics": dict((r.raw_metrics or {}).get("rank_diagnostics") or {}),
            "waveform": wf,
            "duration_sec": round(dur_val, 2),
            "rms_db": round(rms_val, 2),
            "diagnostics": list(r.diagnostics or []),
            "actionable_recommendations": _serialize_recommendations(r, source_ref=same_src),
            "timelines": _attach_timeline_anomalies(r.timelines),
        })

    eligible_vcs = [r for r in ranked_vcs if not r.is_source and is_result_rank_eligible(r, cfg)]
    winner = eligible_vcs[0] if (eligible_vcs and not is_mixed_srv) else None
    eff_weights = _normalize_weights_dict(cfg.get("singing_weights") if content_type == "singing" else cfg.get("weights"))
    cert = {
        "certificate_id": f"VEL-{job_id[:8].upper()}",
        "evaluated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "version": __version__,
        "language": eff_lang,
        "content_type": content_type,
        "preset": preset,
        "voip_profile": voip_profile,
        "deid_mode": deid_mode,
        "weights": eff_weights,
        "accel": str(accel_info.get("summary_badge") or "CPU"),
        "engines_used": list(engines_used),
        "winner_name": str(winner.name) if winner else "",
        "winner_score": round(float(winner.total_score), 3) if (winner and winner.total_score is not None) else None,
        "winner_grade": display_grade(winner, cfg) if winner else "N/A",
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
        latency_dir: Optional[Path] = None,
        cache_dir: Optional[Path | str] = None,
        evaluator_factory: Optional[Callable[..., Any]] = None,
        access_token: Optional[str] = None,
        idle_vram_release_sec: Optional[float] = None,
    ) -> None:
        self.showcase_cfg = showcase_cfg if showcase_cfg is not None else load_showcase_config()
        raw_cache = cache_dir if cache_dir is not None else os.environ.get("VC_EVAL_WEB_CACHE_DIR", "")
        base_cache = Path(str(raw_cache).strip()) if str(raw_cache or "").strip() else DEFAULT_WEB_CACHE_DIR
        self.cache_dir = base_cache
        self.media_dir = Path(media_dir) if media_dir is not None else (base_cache / "demo_media")
        self.static_dir = Path(static_dir) if static_dir is not None else STATIC_DIR
        self.votes_path = Path(votes_path) if votes_path is not None else (base_cache / "blind_votes.jsonl")
        self.jobs_dir = Path(jobs_dir) if jobs_dir is not None else (base_cache / "uploads")
        self.latency_dir = Path(latency_dir) if latency_dir is not None else (base_cache / "latency")
        self.evaluator_factory = evaluator_factory
        raw_tok = os.environ.get("VC_EVAL_WEB_TOKEN", "") if access_token is None else access_token
        self.access_token = str(raw_tok or "").strip()
        if idle_vram_release_sec is None:
            raw_idle = str(os.environ.get("VC_EVAL_WEB_IDLE_VRAM_SEC", "60")).strip()
            try:
                idle_sec = float(raw_idle)
            except ValueError:
                idle_sec = 60.0
        else:
            idle_sec = float(idle_vram_release_sec)
        self.idle_vram_release_sec: float = max(0.0, idle_sec)
        self.jobs = JobStore()
        self.latency = LatencySessionManager(self.latency_dir)
        self.vote_lock = threading.Lock()
        self._eval_sem = threading.Semaphore(1)
        self._queue_lock = threading.Lock()
        self._queued_ids: List[str] = []
        self._idle_vram_lock = threading.Lock()
        self._idle_vram_timer: Optional[threading.Timer] = None
        self._last_vram_release_ts: Optional[float] = None
        self._mushra_lock = threading.Lock()
        self.mushra_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        super().__init__(server_address, WebEvalRequestHandler)

    def _cancel_idle_vram_timer(self) -> None:
        with self._idle_vram_lock:
            tm = self._idle_vram_timer
            self._idle_vram_timer = None
        if tm is not None:
            try:
                tm.cancel()
            except Exception:
                pass

    def _schedule_idle_vram_release(self) -> None:
        if self.idle_vram_release_sec <= 0.0:
            return
        with self._idle_vram_lock:
            old_tm = self._idle_vram_timer
            if old_tm is not None:
                try:
                    old_tm.cancel()
                except Exception:
                    pass
            tm = threading.Timer(self.idle_vram_release_sec, self._release_idle_vram_if_idle)
            tm.daemon = True
            self._idle_vram_timer = tm
            tm.start()

    def _release_idle_vram_if_idle(self) -> None:
        with self._idle_vram_lock:
            self._idle_vram_timer = None
        if not self._eval_sem.acquire(blocking=False):
            return
        try:
            with self._queue_lock:
                has_queued = bool(self._queued_ids)
            if has_queued:
                return
            get_model_cache().release_idle_gpu_models(keep_in_ram=False)
            self._last_vram_release_ts = time.time()
        finally:
            self._eval_sem.release()

    def server_close(self) -> None:
        self._cancel_idle_vram_timer()
        try:
            self.latency.close()
        except Exception:
            pass
        super().server_close()

    def _prune_old_jobs(self, max_age_sec: float = 3600.0, max_jobs: int = 30) -> int:
        with self._mushra_lock:
            active_mushra_dirs = {f"mushra_{tid}" for tid in self.mushra_cache.keys()}
        return self.jobs.prune_old_jobs(
            self.jobs_dir,
            max_age_sec=max_age_sec,
            max_jobs=max_jobs,
            keep_dirs=active_mushra_dirs,
        )

    def shutdown_request(self, request: Any) -> None:
        import sys

        if sys.platform == "win32":
            # On Windows loopback, calling SHUT_WR immediately after a multi-KB Content-Length
            # write with Connection: close can trigger WSAECONNRESET (10054) before the client
            # drains the receive buffer; briefly wait for client EOF first.
            try:
                request.settimeout(0.15)
                while request.recv(4096):
                    pass
            except OSError:
                pass
        super().shutdown_request(request)

    def handle_error(self, request: Any, client_address: Any) -> None:
        import sys

        exc = sys.exc_info()[1]
        if isinstance(exc, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)


_LOOPBACK_IPS = frozenset({"127.0.0.1", "::1", "::ffff:127.0.0.1"})


class WebEvalRequestHandler(BaseHTTPRequestHandler):
    """HTTP/1.1 + SSE request handler for Voice Eval Lab Web UI & API."""

    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        # Keep stdout/stderr clean during CLI runs & unit tests
        return

    def send_response(self, code: int, message: Optional[str] = None) -> None:
        self._headers_sent = True
        super().send_response(code, message)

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
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            self.close_connection = True

    @staticmethod
    def _sanitize_json(obj: Any) -> Any:
        if obj is None or isinstance(obj, (bool, int, str)):
            return obj
        if isinstance(obj, float):
            return obj if math.isfinite(obj) else None
        if isinstance(obj, dict):
            return {k: WebEvalRequestHandler._sanitize_json(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [WebEvalRequestHandler._sanitize_json(v) for v in obj]
        if isinstance(obj, numbers.Integral):
            return int(obj)
        if isinstance(obj, numbers.Real):
            fv = float(obj)
            return fv if math.isfinite(fv) else None
        if type(obj).__module__ == "numpy" and hasattr(obj, "item"):
            val = obj.item()
            if isinstance(val, float):
                return val if math.isfinite(val) else None
            return val
        return obj

    def _send_json(self, status: int, payload: Any) -> None:
        raw = json.dumps(self._sanitize_json(payload), ensure_ascii=False, allow_nan=False).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", raw)

    def _is_loopback_client(self) -> bool:
        peer = ""
        if isinstance(self.client_address, (tuple, list)) and self.client_address:
            peer = str(self.client_address[0] or "").strip().strip("[]").lower()
        if peer not in _LOOPBACK_IPS:
            return False
        for hdr in ("X-Forwarded-For", "X-Real-IP", "CF-Connecting-IP"):
            raw = self.headers.get(hdr)
            if raw:
                first_ip = str(raw).split(",", 1)[0].strip().strip("[]").lower()
                if first_ip not in _LOOPBACK_IPS:
                    return False
        return True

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
            self.close_connection = True
            return None, (HTTPStatus.BAD_REQUEST, "Invalid Content-Length")
        if cl <= 0:
            return None, (HTTPStatus.BAD_REQUEST, "Request body missing or too large")
        if cl > max_bytes:
            self.close_connection = True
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
                b'window.__VC_EVAL_RUNTIME_MODE__ = "server";\nwindow.__VC_EVAL_STATIC_DATA__ = null;\n',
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
        self._send_file_with_range(resolved)

    def _send_file_with_range(self, resolved: Path, content_type: Optional[str] = None) -> None:
        total = resolved.stat().st_size
        ctype = content_type
        if not ctype:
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
            self._stream_file_slice(
                resolved,
                status=HTTPStatus.PARTIAL_CONTENT,
                content_type=ctype,
                start=start,
                length=length,
                extra_headers={
                    "Content-Range": f"bytes {start}-{end}/{total}",
                    "Accept-Ranges": "bytes",
                },
            )
            return

        self._stream_file_slice(
            resolved,
            status=HTTPStatus.OK,
            content_type=ctype,
            start=0,
            length=total,
            extra_headers={"Accept-Ranges": "bytes"},
        )

    def _stream_file_slice(
        self,
        resolved: Path,
        *,
        status: int,
        content_type: str,
        start: int,
        length: int,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        fh = None
        if self.command != "HEAD" and length > 0:
            try:
                fh = open(resolved, "rb")
                if start > 0:
                    fh.seek(start)
            except OSError:
                if fh is not None:
                    try:
                        fh.close()
                    except OSError:
                        pass
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Media file not found"})
                return
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Access-Token")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            if fh is None:
                return
            remaining = length
            while remaining > 0:
                chunk = fh.read(min(65536, remaining))
                if not chunk:
                    # File truncated mid-stream: close keep-alive socket so client does not stall
                    self.close_connection = True
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            self.close_connection = True
        finally:
            if fh is not None:
                try:
                    fh.close()
                except OSError:
                    pass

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
                "web_cache_dir": str(self.server.cache_dir),
                "accel": accel,
                "gpu_free_vram_gb": detect_gpu_free_vram_gb(),
                "idle_vram_release_sec": self.server.idle_vram_release_sec,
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

    def _handle_rules(self, query_str: str = "") -> None:
        qs = parse_qs(query_str)

        def _opt_float(key: str) -> Optional[float]:
            vals = qs.get(key)
            if not vals:
                return None
            try:
                fv = float(vals[0])
                return fv if math.isfinite(fv) else None
            except (TypeError, ValueError):
                return None

        ctype = (qs.get("content_type") or [None])[0]
        dmode = (qs.get("deid_mode") or [None])[0]
        payload = build_rules_breakdown_payload(
            w_nat=_opt_float("w_nat"),
            w_aco=_opt_float("w_aco"),
            w_int=_opt_float("w_int"),
            w_sta=_opt_float("w_sta"),
            content_type=ctype,
            deid_mode=dmode,
        )
        self._send_json(HTTPStatus.OK, payload)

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
                    safe_ev = self._sanitize_json(ev_data)
                    chunk = (
                        f"event: {ev_name}\n"
                        f"data: {json.dumps(safe_ev, ensure_ascii=False, allow_nan=False)}\n\n"
                    ).encode("utf-8")
                    self.wfile.write(chunk)
                    self.wfile.flush()
                if terminal:
                    break
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            try:
                self.wfile.flush()
            except Exception:
                pass
            try:
                self.connection.settimeout(0.25)
                while self.connection.recv(1024):
                    pass
            except OSError:
                pass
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
            self._drain_small_body()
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
            self.close_connection = True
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
        voip_profile = str(fields.get("voip_profile") or "none").strip().lower()
        if voip_profile not in _VOIP_ALLOWLIST:
            voip_profile = "none"
        deid_mode = str(fields.get("deid_mode") or "standard").strip().lower()
        if deid_mode not in ("standard", "mild_beautify"):
            deid_mode = "standard"
        weights_override: Optional[Dict[str, float]] = None
        if fields.get("weights_json"):
            try:
                parsed_w = json.loads(str(fields["weights_json"]))
                if isinstance(parsed_w, dict):
                    weights_override = _normalize_weights_dict(parsed_w)
            except Exception:
                weights_override = None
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

        self.server._cancel_idle_vram_timer()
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
                cfg.setdefault("runtime", {})["voip_profile"] = voip_profile
                cfg.setdefault("deid_gate", {})["mode"] = deid_mode
                if weights_override is not None:
                    if content_type == "singing":
                        cfg["singing_weights"] = dict(weights_override)
                    else:
                        cfg["weights"] = dict(weights_override)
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
                    voip_profile=voip_profile,
                    deid_mode=deid_mode,
                )
                server_ref.jobs.finish(job_id, done_payload)
            except Exception as exc:
                server_ref.jobs.fail(job_id, str(exc))
            finally:
                with server_ref._queue_lock:
                    if job_id in server_ref._queued_ids:
                        server_ref._queued_ids.remove(job_id)
                    no_more_jobs = not server_ref._queued_ids
                server_ref._eval_sem.release()
                if no_more_jobs:
                    server_ref._schedule_idle_vram_release()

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

    def _handle_recompute_post(self) -> None:
        obj, err = self._read_json_body(max_bytes=8 * 1024 * 1024)
        if err is not None:
            self._send_json(err[0], {"ok": False, "error": err[1]})
            return
        assert obj is not None

        in_samples = obj.get("samples")
        if not isinstance(in_samples, list) or not in_samples:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "samples list is required"})
            return

        cfg = _load_eval_cfg()
        ctype = str(obj.get("content_type") or cfg.get("runtime", {}).get("content_type") or "speech").strip().lower()
        if ctype not in ("speech", "singing"):
            ctype = "speech"
        cfg.setdefault("runtime", {})["content_type"] = ctype

        deid_mode = str(obj.get("deid_mode") or cfg.get("deid_gate", {}).get("mode") or "standard").strip().lower()
        if deid_mode not in ("standard", "mild_beautify"):
            deid_mode = "standard"
        cfg.setdefault("deid_gate", {})["mode"] = deid_mode

        weights_override: Optional[Dict[str, float]] = None
        if isinstance(obj.get("weights"), dict):
            fallback_w = cfg.get("singing_weights") if ctype == "singing" else cfg.get("weights")
            weights_override = _normalize_weights_dict(obj["weights"], fallback=fallback_w)
            if ctype == "singing":
                cfg["singing_weights"] = dict(weights_override)
            else:
                cfg["weights"] = dict(weights_override)

        objs: List[SampleEvalResult] = []
        valid_in_samples: List[Dict[str, Any]] = []
        for idx, s in enumerate(in_samples):
            if not isinstance(s, dict):
                continue
            dsp_in = s.get("dsp")
            raw_in = s.get("raw_metrics")
            eng_in = s.get("engine_scores")
            dim_in = s.get("dim_scores")
            tl_in = s.get("timelines")
            r = SampleEvalResult(
                name=str(s.get("name") or s.get("brand_name") or f"Sample {idx+1}"),
                path=str(s.get("audio_url") or s.get("path") or f"sample_{idx}"),
                group=str(s.get("id") or f"sample_{idx}"),
                is_source=bool(s.get("is_source", False)),
                content_type=str(s.get("content_type") or ""),
                dsp=dict(dsp_in) if isinstance(dsp_in, dict) else {},
                raw_metrics=dict(raw_in) if isinstance(raw_in, dict) else {},
                engine_scores=dict(eng_in) if isinstance(eng_in, dict) else {},
                dim_scores=dict(dim_in) if isinstance(dim_in, dict) else {},
                timelines={
                    k: list(v)
                    for k, v in (tl_in.items() if isinstance(tl_in, dict) else ())
                    if k != "anomalies" and isinstance(v, list)
                },
            )
            if isinstance(s.get("eval_coverage"), dict) and "eval_coverage" not in r.dsp:
                r.dsp["eval_coverage"] = dict(s["eval_coverage"])
            objs.append(r)
            valid_in_samples.append(s)

        if not objs:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "No valid sample objects provided"})
            return

        recompute_all(
            objs,
            cfg,
            weights_override=(None if ctype == "singing" else weights_override),
            singing_weights_override=(weights_override if ctype == "singing" else None),
        )
        src_by_ct = {get_result_content_type(o, cfg): o for o in objs if o.is_source}
        vcs = [o for o in objs if not o.is_source]
        ranked_vcs = sort_results_for_display(vcs if vcs else objs, cfg)
        summary_rec = generate_plain_summary(objs, cfg)
        is_mixed_rec = bool(summary_rec.get("is_mixed_domains"))
        rank_by_id: Dict[int, Optional[int]] = {}
        dom_seq_rec: Dict[str, int] = {}
        for r in ranked_vcs:
            if r.is_source or not is_result_rank_eligible(r, cfg):
                rank_by_id[id(r)] = None
                continue
            dom_k = get_result_content_type(r, cfg) if is_mixed_rec else "all"
            dom_seq_rec[dom_k] = dom_seq_rec.get(dom_k, 0) + 1
            rank_by_id[id(r)] = dom_seq_rec[dom_k]

        updated_samples: List[Dict[str, Any]] = []
        for orig_s, r in zip(valid_in_samples, objs):
            merged = dict(orig_s)
            eng_map = {k: round(float(v), 3) for k, v in (r.engine_scores or {}).items() if v is not None}
            if "speaker" not in eng_map and eng_map.get("campp") is not None:
                eng_map["speaker"] = eng_map["campp"]
            r_ct = get_result_content_type(r, cfg)
            cov_r = get_result_eval_coverage(r, cfg)
            disp_tot = display_total_score(r, cfg)
            disp_grd = display_grade(r, cfg)
            same_src = src_by_ct.get(r_ct)
            vs_delta: Optional[float] = None
            if same_src is not None and not r.is_source and disp_tot is not None and are_results_comparable(r, same_src, cfg):
                vs_delta = round(float(disp_tot - float(same_src.total_score)), 3)
            merged.update({
                "content_type": r_ct,
                "total_score": round(float(disp_tot), 3) if disp_tot is not None else None,
                "grade": disp_grd,
                "rank": None if r.is_source else rank_by_id.get(id(r)),
                "score_valid": bool(cov_r["score_valid"]),
                "rank_eligible": bool(cov_r["rank_eligible"]),
                "eval_coverage": cov_r,
                "vs_source_delta": vs_delta,
                "deid_gate": str(r.dsp.get("deid_gate_status") or r.raw_metrics.get("deid_gate_status") or "G_NA"),
                "dim_scores": {k: (round(float(v), 3) if v is not None else None) for k, v in (r.dim_scores or {}).items()},
                "engine_scores": eng_map,
                "raw_metrics": _serialize_scalar_raw_metrics(r.raw_metrics),
                "dsp": _serialize_compact_dsp(r.dsp),
                "rank_diagnostics": dict((r.raw_metrics or {}).get("rank_diagnostics") or {}),
                "diagnostics": list(r.diagnostics or []),
                "actionable_recommendations": _serialize_recommendations(r, source_ref=same_src),
                "timelines": _attach_timeline_anomalies(r.timelines),
            })
            updated_samples.append(merged)

        summary = generate_plain_summary(objs, cfg)
        eff_w = _normalize_weights_dict(cfg.get("singing_weights") if ctype == "singing" else cfg.get("weights"))
        rules_bd = build_rules_breakdown_payload(
            cfg_override=cfg,
            w_nat=eff_w["naturalness"],
            w_aco=eff_w["acoustic"],
            w_int=eff_w["intelligibility"],
            w_sta=eff_w["stability"],
            content_type=ctype,
            deid_mode=deid_mode,
        )
        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "samples": updated_samples,
                "summary": summary,
                "rules_breakdown": rules_bd,
            },
        )

    def _path_to_media_url(self, file_path: Path) -> str:
        res = file_path.resolve()
        media_root = self.server.media_dir.resolve()
        jobs_root = self.server.jobs_dir.resolve()
        if res.is_relative_to(media_root):
            rel = res.relative_to(media_root).as_posix()
            return f"/api/media/{rel}"
        if res.is_relative_to(jobs_root):
            rel = res.relative_to(jobs_root).as_posix()
            return f"/api/job-media/{rel}"
        return ""

    def _handle_mushra_trial_post(self) -> None:
        # Allow empty body defaulting to {}
        try:
            cl = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            cl = 0
        if cl == 0:
            obj: Dict[str, Any] = {}
        else:
            parsed_obj, err = self._read_json_body()
            if err is not None:
                self._send_json(err[0], {"ok": False, "error": err[1]})
                return
            assert parsed_obj is not None
            obj = parsed_obj

        from vc_eval.mushra import build_mushra_trial

        job_id = str(obj.get("job_id") or "").strip()
        scenario_id = str(obj.get("scenario_id") or "").strip()
        include_hidden_anchor = bool(obj.get("include_hidden_anchor", True))
        include_hidden_ref = bool(obj.get("include_hidden_ref", True))
        include_mid_anchor = bool(obj.get("include_mid_anchor", False))
        seed = obj.get("seed", 42)
        try:
            seed_int = int(seed) if seed is not None else None
        except (TypeError, ValueError):
            seed_int = 42

        items: List[Tuple[str, str]] = []
        source_path: Optional[str] = None
        source_name = "Reference Source"
        source_audio_url = ""
        eval_records_snap: List[Dict[str, Any]] = []

        if job_id:
            if not _is_safe_segment(job_id):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid job_id"})
                return
            job = self.server.jobs.get(job_id)
            if not job or not job.get("result"):
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Evaluated job not found"})
                return
            samples = job["result"].get("samples") or []
            for s in samples:
                a_url = str(s.get("audio_url") or "")
                fname = Path(a_url).name
                resolved = _resolve_safe_child(self.server.jobs_dir, [job_id, fname]) if fname else None
                if resolved is None or not resolved.is_file():
                    continue
                if s.get("is_source"):
                    source_path = str(resolved)
                    source_name = str(s.get("name") or "Source Reference")
                    source_audio_url = a_url
                else:
                    items.append((str(resolved), str(s.get("name") or resolved.stem)))
                    eval_records_snap.append(dict(s))
        else:
            showcase = build_showcase_payload(
                showcase_cfg=self.server.showcase_cfg,
                media_dir=self.server.media_dir,
                media_url_prefix="/api/media",
            )
            scenarios = showcase.get("scenarios") or []
            sc = next((s for s in scenarios if s["id"] == scenario_id), None) if scenario_id else (scenarios[0] if scenarios else None)
            if sc is None:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": f"Unknown scenario_id: {scenario_id}"})
                return
            scenario_id = str(sc["id"])
            src_info = sc.get("source") or {}
            src_fname = Path(str(src_info.get("audio_url") or "source.wav")).name
            src_resolved = _resolve_safe_child(self.server.media_dir, [scenario_id, src_fname])
            if src_resolved is not None and src_resolved.is_file():
                source_path = str(src_resolved)
                source_name = str(src_info.get("name") or "Source Reference")
                source_audio_url = str(src_info.get("audio_url") or "")
            for c in sc.get("candidates") or []:
                c_fname = Path(str(c.get("audio_url") or f"{c['id']}.wav")).name
                c_resolved = _resolve_safe_child(self.server.media_dir, [scenario_id, c_fname])
                if c_resolved is not None and c_resolved.is_file():
                    disp_name = str(c.get("brand_name") or c.get("name") or c["id"])
                    items.append((str(c_resolved), disp_name))
                    cand_rec = dict(c)
                    cand_rec["name"] = disp_name
                    eval_records_snap.append(cand_rec)

        if not items:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "No audio stimuli available for MUSHRA trial"})
            return

        trial_id = "M" + uuid.uuid4().hex[:10].upper()
        work_dir = (self.server.jobs_dir / f"mushra_{trial_id}").resolve()
        trial = build_mushra_trial(
            items=items,
            source_path=source_path,
            work_dir=str(work_dir),
            seed=seed_int,
            trial_id=trial_id,
            include_hidden_anchor=include_hidden_anchor,
            include_hidden_ref=include_hidden_ref,
            include_mid_anchor=include_mid_anchor,
        )

        # Store full ground truth server-side (LRU capped at 64 entries) and clean evicted anchor dirs
        evicted_tids: List[str] = []
        with self.server._mushra_lock:
            self.server.mushra_cache[trial_id] = {
                "trial": copy.deepcopy(trial),
                "scenario_id": scenario_id,
                "job_id": job_id,
                "eval_records": eval_records_snap,
            }
            self.server.mushra_cache.move_to_end(trial_id)
            while len(self.server.mushra_cache) > _MUSHRA_CACHE_MAX:
                old_tid, _ = self.server.mushra_cache.popitem(last=False)
                evicted_tids.append(old_tid)
        for old_tid in evicted_tids:
            old_dir = self.server.jobs_dir / f"mushra_{old_tid}"
            if old_dir.is_dir():
                shutil.rmtree(old_dir, ignore_errors=True)

        src_wf: List[float] = [0.0] * 96
        src_dur = 0.0
        if source_path and Path(source_path).is_file():
            src_wf, src_dur = extract_waveform_96(source_path, num_bins=96)

        rms_by_name = {
            str(r.get("name") or r.get("brand_name") or ""): float(r.get("rms_db") or -22.0)
            for r in eval_records_snap
        }
        blind_stimuli: List[Dict[str, Any]] = []
        for st in trial.get("stimuli") or []:
            st_path = Path(str(st["path"]))
            wf, dur_s = extract_waveform_96(st_path, num_bins=96)
            blind_stimuli.append({
                "id": str(st["id"]),
                "blind_label": str(st["blind_label"]),
                "audio_url": self._path_to_media_url(st_path),
                "waveform": wf,
                "duration_sec": dur_s,
                "rms_db": round(rms_by_name.get(str(st.get("true_name") or ""), -22.0), 2),
            })

        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "trial_id": trial_id,
                "scenario_id": scenario_id,
                "source_name": source_name,
                "source_audio_url": source_audio_url,
                "source_waveform": src_wf,
                "duration_sec": src_dur,
                "stimuli": blind_stimuli,
            },
        )

    @staticmethod
    def _to_aligner_record(raw: Dict[str, Any]) -> Dict[str, Any]:
        dims = raw.get("dim_scores") or {}
        dsp = raw.get("dsp") or {}
        engs = raw.get("engine_scores") or {}
        name = str(raw.get("name") or raw.get("brand_name") or raw.get("id") or "sample")
        rec: Dict[str, Any] = {
            "name": name,
            "path": str(raw.get("path") or raw.get("audio_url") or name),
            "is_source": bool(raw.get("is_source", False)),
            "total_score": raw.get("total_score"),
            "dim_naturalness": raw.get("dim_naturalness", dims.get("naturalness")),
            "dim_acoustic": raw.get("dim_acoustic", dims.get("acoustic")),
            "dim_intelligibility": raw.get("dim_intelligibility", dims.get("intelligibility")),
            "dim_stability": raw.get("dim_stability", dims.get("stability")),
            "dsp_metallic_harshness_index": dsp.get("metallic_harshness_index"),
            "dsp_penalty_breakdown": dsp.get("penalty_breakdown") or {},
            "dsp_deid_gate_cap": dsp.get("deid_gate_cap"),
        }
        for ek, ev in engs.items():
            rec[f"eng_{ek}"] = ev
        for k, v in raw.items():
            if k.startswith("eng_") and k not in rec:
                rec[k] = v
        return rec

    @staticmethod
    def _score_record_with_weights(rec: Dict[str, Any], weights: Dict[str, float]) -> float:
        dim_map = {
            "naturalness": rec.get("dim_naturalness"),
            "acoustic": rec.get("dim_acoustic"),
            "intelligibility": rec.get("dim_intelligibility"),
            "stability": rec.get("dim_stability"),
        }
        active = [(float(weights.get(g, 0.25)), float(v)) for g, v in dim_map.items() if v is not None]
        if not active or sum(w for w, _ in active) <= 0.0:
            return round(float(rec.get("total_score") or 3.0), 3)
        tot = sum(w * v for w, v in active) / sum(w for w, _ in active)
        cap = rec.get("dsp_deid_gate_cap")
        if cap is not None:
            tot = min(tot, float(cap))
        return round(float(tot), 3)

    def _handle_blind_calibrate_post(self) -> None:
        obj, err = self._read_json_body(max_bytes=8 * 1024 * 1024)
        if err is not None:
            self._send_json(err[0], {"ok": False, "error": err[1]})
            return
        assert obj is not None

        from vc_eval.human_aligner import diagnose_rank_disagreements, fit_bradley_terry_elo, fit_weights_from_votes
        from vc_eval.mushra import mushra_to_votes_and_mos, screen_mushra_assessor

        mode = str(obj.get("mode") or "ab").strip().lower()
        rating_style = str(obj.get("rating_style") or "slider100").strip().lower()
        orthogonal_2d = bool(obj.get("orthogonal_2d", False))
        trial_id = str(obj.get("trial_id") or "").strip()
        scenario_id = str(obj.get("scenario_id") or "").strip()

        eff_cfg = _load_eval_cfg()
        req_ct_raw = str(obj.get("content_type") or "").strip().lower()
        if req_ct_raw == "mixed":
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "Mixed speech and singing samples cannot be calibrated together; please evaluate by content type."},
            )
            return

        cached_entry: Optional[Dict[str, Any]] = None
        if trial_id:
            with self.server._mushra_lock:
                cached_entry = copy.deepcopy(self.server.mushra_cache.get(trial_id))

        if not scenario_id and cached_entry:
            scenario_id = str(cached_entry.get("scenario_id") or "")

        revealed_stimuli: List[Dict[str, Any]] = []
        screening: Optional[Dict[str, Any]] = None
        mushra_leaderboard: List[Dict[str, Any]] = []
        timbre_leaderboard: List[Dict[str, Any]] = []
        has_orthogonal_2d = False
        timbre_bias_alerts: List[Dict[str, Any]] = []
        votes_by_system: List[Tuple[str, str, str]] = []

        if mode == "mushra":
            scores_map = obj.get("scores") if isinstance(obj.get("scores"), dict) else {}
            timbre_map = obj.get("timbre_scores") if isinstance(obj.get("timbre_scores"), dict) else {}
            if cached_entry and isinstance(cached_entry.get("trial"), dict):
                trial_obj = copy.deepcopy(cached_entry["trial"])
            else:
                stim_in = obj.get("stimuli") if isinstance(obj.get("stimuli"), list) else []
                trial_obj = {
                    "trial_id": trial_id or "MUSHRA",
                    "stimuli": [
                        {
                            "id": str(st.get("id") or st.get("blind_label") or f"S{i+1}"),
                            "blind_label": str(st.get("blind_label") or f"S{i+1}"),
                            "true_name": str(st.get("true_name") or st.get("name") or st.get("blind_label") or f"S{i+1}"),
                            "system": str(st.get("system") or st.get("true_name") or st.get("name") or f"S{i+1}"),
                            "path": str(st.get("path") or st.get("true_name") or f"S{i+1}"),
                            "is_anchor": bool(st.get("is_anchor", False)),
                            "is_reference": bool(st.get("is_reference", False)),
                        }
                        for i, st in enumerate(stim_in)
                        if isinstance(st, dict)
                    ],
                }

            trial_rec = {
                "trial_id": trial_obj.get("trial_id", "MUSHRA"),
                "stimuli": trial_obj.get("stimuli") or [],
                "scores": scores_map,
                "timbre_scores": timbre_map if (orthogonal_2d or timbre_map) else {},
            }
            screening = screen_mushra_assessor([trial_rec], five_level_mode=(rating_style == "5level"))
            if isinstance(screening, dict):
                screening = {
                    **screening,
                    "passed": bool(screening.get("accepted", False)),
                    "status": "PASS" if screening.get("accepted") else "HOLD",
                }
            conv = mushra_to_votes_and_mos([trial_rec], tie_margin=5.0)
            mushra_leaderboard = list(conv.get("leaderboard") or [])
            timbre_leaderboard = list(conv.get("timbre_leaderboard") or [])
            has_orthogonal_2d = bool(conv.get("has_orthogonal_2d", False))
            votes_by_system = list(conv.get("votes_by_system") or [])

            for row in mushra_leaderboard:
                delta = row.get("timbre_bias_delta")
                if delta is not None and abs(float(delta)) >= 12.0:
                    timbre_bias_alerts.append({
                        "name": row["name"],
                        "mushra_mean": row["mushra_mean"],
                        "timbre_mean": row.get("timbre_mean"),
                        "timbre_bias_delta": delta,
                    })

            def _safe_opt_float(v: Any) -> Optional[float]:
                if v is None:
                    return None
                try:
                    fv = float(v)
                    return fv if math.isfinite(fv) else None
                except (TypeError, ValueError):
                    return None

            for st in trial_rec["stimuli"]:
                sid = str(st.get("id") or "")
                bl = str(st.get("blind_label") or "")
                sc_v = scores_map.get(sid, scores_map.get(bl))
                tb_v = timbre_map.get(sid, timbre_map.get(bl)) if timbre_map else None
                revealed_stimuli.append({
                    "id": sid,
                    "blind_label": bl,
                    "true_name": str(st.get("true_name") or st.get("system") or sid),
                    "is_anchor": bool(st.get("is_anchor", False)),
                    "is_reference": bool(st.get("is_reference", False)),
                    "score": _safe_opt_float(sc_v),
                    "timbre_score": _safe_opt_float(tb_v),
                })
        else:
            raw_votes = obj.get("votes") if isinstance(obj.get("votes"), list) else []
            for v in raw_votes:
                if isinstance(v, (list, tuple)) and len(v) >= 3:
                    la, rb, ch = str(v[0]).strip(), str(v[1]).strip(), str(v[2]).strip().upper()
                elif isinstance(v, dict):
                    la = str(v.get("left_name") or v.get("left") or "").strip()
                    rb = str(v.get("right_name") or v.get("right") or "").strip()
                    ch_raw = str(v.get("choice") or v.get("winner") or "TIE").strip()
                    ch_up = ch_raw.upper()
                    if ch_up in ("A", "LEFT"):
                        ch = "A"
                    elif ch_up in ("B", "RIGHT"):
                        ch = "B"
                    elif ch_raw == la:
                        ch = "A"
                    elif ch_raw == rb:
                        ch = "B"
                    else:
                        ch = "TIE"
                else:
                    continue
                if la and rb and la != rb:
                    votes_by_system.append((la, rb, ch))

        # Build normalized eval_records
        raw_eval = obj.get("eval_records") if isinstance(obj.get("eval_records"), list) else None
        if raw_eval is None and isinstance(obj.get("samples"), list):
            raw_eval = obj.get("samples")
        if raw_eval is None and cached_entry and cached_entry.get("eval_records"):
            raw_eval = cached_entry["eval_records"]

        showcase_payload = build_showcase_payload(
            showcase_cfg=self.server.showcase_cfg,
            media_dir=self.server.media_dir,
            media_url_prefix="/api/media",
        )
        matched_sc = next(
            (s for s in showcase_payload.get("scenarios", []) if s["id"] == scenario_id),
            None,
        )
        if raw_eval is None:
            sc_fallback = matched_sc or (showcase_payload.get("scenarios") or [None])[0]
            if sc_fallback:
                raw_eval = []
                for c in sc_fallback.get("candidates") or []:
                    cd = dict(c)
                    cd["name"] = str(c.get("brand_name") or c.get("name") or c["id"])
                    raw_eval.append(cd)
                if not scenario_id:
                    scenario_id = str(sc_fallback["id"])
                    matched_sc = sc_fallback

        # Validate domain consistency on raw_eval BEFORE _to_aligner_record strips content_type
        raw_cts = {
            str(r.get("content_type") or "").strip().lower()
            for r in (raw_eval or [])
            if isinstance(r, dict) and not r.get("is_source")
        }
        raw_cts = {ct for ct in raw_cts if ct in ("speech", "singing")}
        if len(raw_cts) > 1:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "Mixed speech and singing samples cannot be calibrated together; please evaluate by content type."},
            )
            return
        sc_ct = str((matched_sc or {}).get("content_type") or "").strip().lower()
        if len(raw_cts) == 1:
            eff_ct = next(iter(raw_cts))
        elif req_ct_raw in ("speech", "singing"):
            eff_ct = req_ct_raw
        elif sc_ct in ("speech", "singing"):
            eff_ct = sc_ct
        else:
            eff_ct = "speech"
        eff_cfg.setdefault("runtime", {})["content_type"] = eff_ct
        domain_default_w = eff_cfg.get("singing_weights") if eff_ct == "singing" else eff_cfg.get("weights")
        if isinstance(obj.get("current_weights"), dict):
            eff_w = _normalize_weights_dict(obj["current_weights"], fallback=domain_default_w)
        else:
            eff_w = _normalize_weights_dict(domain_default_w)
        eff_cfg["weights"] = eff_w
        if eff_ct == "singing":
            eff_cfg["singing_weights"] = dict(eff_w)

        norm_records = [self._to_aligner_record(r) for r in (raw_eval or []) if isinstance(r, dict) and not r.get("is_source")]

        # Align vote names with eval_records when showcase id vs brand_name alias used
        if matched_sc:
            id_to_brand = {
                str(c["id"]): str(c.get("brand_name") or c["id"])
                for c in matched_sc.get("candidates") or []
            }
            votes_by_system = [
                (id_to_brand.get(a, a), id_to_brand.get(b, b), w)
                for a, b, w in votes_by_system
            ]

        bt_res: Dict[str, Any] = {"elo_ranking": [], "connected_components": 0, "is_connected": False}
        fit_res: Dict[str, Any] = {
            "matched_pairs": 0,
            "old_weights": _normalize_weights_dict(eff_cfg.get("weights")),
            "new_weights": _normalize_weights_dict(eff_cfg.get("weights")),
            "promoted": False,
            "before_acc": 0.0,
            "after_acc": 0.0,
            "cv_before_acc": 0.0,
            "cv_after_acc": 0.0,
            "srcc_before": 0.0,
            "srcc_after": 0.0,
            "ktau_before": 0.0,
            "ktau_after": 0.0,
            "engine_correlations": [],
            "flagged_engines": [],
            "elo_ranking": [],
        }
        diag_res: Dict[str, Any] = {
            "ok": True,
            "matched_pairs": 0,
            "inversion_count": 0,
            "inversions": [],
            "dimension_attribution_summary": {},
            "penalty_attribution_summary": {},
            "leave_one_engine_out": [],
            "harmful_engines": [],
        }

        if votes_by_system:
            try:
                bt_res = fit_bradley_terry_elo(votes_by_system, n_bootstrap=60, seed=42)
            except Exception:
                pass
            if len(norm_records) >= 2:
                try:
                    fit_res = fit_weights_from_votes(norm_records, votes_by_system, eff_cfg, region="global", persist=False)
                except Exception:
                    pass
                try:
                    diag_res = diagnose_rank_disagreements(votes_by_system, norm_records, eff_cfg)
                except Exception:
                    pass

        old_w = _normalize_weights_dict(fit_res.get("old_weights") or eff_cfg.get("weights"))
        new_w = _normalize_weights_dict(fit_res.get("new_weights") or old_w)

        # Before vs After score & rank preview
        before_scored = [(rec["name"], self._score_record_with_weights(rec, old_w)) for rec in norm_records]
        after_scored = [(rec["name"], self._score_record_with_weights(rec, new_w)) for rec in norm_records]
        before_order = {nm: rk for rk, (nm, _) in enumerate(sorted(before_scored, key=lambda x: (-x[1], x[0])), start=1)}
        after_order = {nm: rk for rk, (nm, _) in enumerate(sorted(after_scored, key=lambda x: (-x[1], x[0])), start=1)}
        after_map = dict(after_scored)

        preview_rows: List[Dict[str, Any]] = []
        for nm, b_sc in before_scored:
            a_sc = after_map[nm]
            b_rk = before_order[nm]
            a_rk = after_order[nm]
            preview_rows.append({
                "name": nm,
                "before_score": b_sc,
                "before_rank": b_rk,
                "after_score": a_sc,
                "after_rank": a_rk,
                "delta": round(a_sc - b_sc, 3),
                "rank_shift": b_rk - a_rk,
            })
        preview_rows.sort(key=lambda x: (x["after_rank"], x["name"]))

        # Record top-pair summary into web_blind_votes.jsonl when scenario matches showcase
        vote_stats: Optional[Dict[str, Any]] = None
        if matched_sc and votes_by_system:
            cands = matched_sc.get("candidates") or []
            cand_by_name = {str(c.get("brand_name") or c["id"]): c for c in cands}
            top_name: Optional[str] = None
            if mushra_leaderboard:
                for row in mushra_leaderboard:
                    if row["name"] in cand_by_name:
                        top_name = row["name"]
                        break
            elif bt_res.get("elo_ranking"):
                for row in bt_res["elo_ranking"]:
                    nm = str(row.get("name") or row.get("system") or "")
                    if nm in cand_by_name:
                        top_name = nm
                        break
            elif votes_by_system:
                a0, b0, w0 = votes_by_system[0]
                if w0 == "A" and a0 in cand_by_name:
                    top_name = a0
                elif w0 == "B" and b0 in cand_by_name:
                    top_name = b0
            if top_name and top_name in cand_by_name:
                chosen = cand_by_name[top_name]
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
                    "source_mode": mode,
                }
                with self.server.vote_lock:
                    self.server.votes_path.parent.mkdir(parents=True, exist_ok=True)
                    with open(self.server.votes_path, "a", encoding="utf-8") as fh:
                        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
                    vote_stats = _compute_vote_aggregate(self.server.votes_path, showcase_payload=showcase_payload)

        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "mode": mode,
                "content_type": eff_ct,
                "scenario_id": scenario_id,
                "trial_id": trial_id,
                "revealed_stimuli": revealed_stimuli,
                "screening": screening,
                "mushra_leaderboard": mushra_leaderboard,
                "timbre_leaderboard": timbre_leaderboard,
                "has_orthogonal_2d": has_orthogonal_2d,
                "timbre_bias_alerts": timbre_bias_alerts,
                "elo_ranking": fit_res.get("elo_ranking") or bt_res.get("elo_ranking") or [],
                "calibration": {
                    "matched_pairs": int(fit_res.get("matched_pairs") or 0),
                    "promoted": bool(fit_res.get("promoted", False)),
                    "promotion_blocked_reason": fit_res.get("promotion_blocked_reason"),
                    "before_acc": fit_res.get("before_acc", 0.0),
                    "after_acc": fit_res.get("after_acc", 0.0),
                    "cv_before_acc": fit_res.get("cv_before_acc", 0.0),
                    "cv_after_acc": fit_res.get("cv_after_acc", 0.0),
                    "srcc_before": fit_res.get("srcc_before", 0.0),
                    "srcc_after": fit_res.get("srcc_after", 0.0),
                    "ktau_before": fit_res.get("ktau_before", 0.0),
                    "ktau_after": fit_res.get("ktau_after", 0.0),
                    "old_weights": old_w,
                    "new_weights": new_w,
                    "engine_correlations": fit_res.get("engine_correlations") or [],
                    "flagged_engines": fit_res.get("flagged_engines") or [],
                },
                "diagnosis": diag_res,
                "preview_rows": preview_rows,
                "vote_stats": vote_stats,
            },
        )

    def do_OPTIONS(self) -> None:
        self._send_bytes(HTTPStatus.NO_CONTENT, "text/plain; charset=utf-8", b"")

    def do_HEAD(self) -> None:
        self.do_GET()

    def _handle_latency_error(self, exc: Exception) -> None:
        if isinstance(exc, PermissionError):
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": str(exc)})
        elif isinstance(exc, FileNotFoundError):
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": str(exc)})
        elif isinstance(exc, ValueError):
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        else:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_latency_get(self, raw_path: str, query_str: str = "") -> None:
        sub = raw_path[len("/api/latency/") :]
        if any(bad in sub for bad in ("..", "\\", "\x00")) or any(
            bad in sub.lower() for bad in ("%2e", "%5c", "%00")
        ):
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Path traversal forbidden"})
            return

        if sub == "state":
            is_local = self._is_loopback_client()
            raw = dict(self.server.latency.get_state())
            host_avail = bool(raw.get("capture_supported"))
            raw["is_local_client"] = is_local
            raw["host_wasapi_available"] = host_avail
            if not is_local:
                raw["capture_supported"] = False
                settings = dict(raw.get("settings") or {})
                for key in ("computer", "input_device", "output_device"):
                    settings[key] = ""
                raw["settings"] = settings
            self._send_json(HTTPStatus.OK, raw)
            return
        if sub == "devices":
            if not self._is_loopback_client():
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "is_local_client": False,
                        "capture_supported": False,
                        "devices": [],
                        "suggested_input": None,
                        "suggested_output": None,
                        "suggested_input_id": None,
                        "suggested_output_id": None,
                    },
                )
                return
            devs = dict(self.server.latency.list_devices())
            devs["is_local_client"] = True
            self._send_json(HTTPStatus.OK, devs)
            return
        if sub == "history":
            qs = parse_qs(query_str)
            limit = 200
            if qs.get("limit"):
                try:
                    limit = max(1, min(500, int(qs["limit"][0])))
                except (TypeError, ValueError):
                    limit = 200
            self._send_json(HTTPStatus.OK, self.server.latency.list_history(limit=limit))
            return
        if sub == "summary.csv":
            data = self.server.latency.export_summary_csv()
            self._send_bytes(
                HTTPStatus.OK,
                "text/csv; charset=utf-8",
                data,
                extra_headers={"Content-Disposition": 'attachment; filename="latency_summary.csv"'},
            )
            return
        if sub == "protocol.txt":
            self._send_bytes(
                HTTPStatus.OK,
                "text/plain; charset=utf-8",
                latency_protocol.protocol_text().encode("utf-8"),
            )
            return

        if sub.startswith("session/"):
            rest = unquote(sub[len("session/") :])
            parts = [p for p in rest.split("/") if p]
            if not parts:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Missing latency session name"})
                return
            sess_name = parts[0]
            try:
                if len(parts) == 1:
                    self._send_json(HTTPStatus.OK, self.server.latency.get_session(sess_name))
                    return
                if len(parts) == 2 and parts[1] == "report.html":
                    resolved = self.server.latency.get_session_file(sess_name, "report.html")
                    self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", resolved.read_bytes())
                    return
                if len(parts) == 2 and parts[1] == "export.zip":
                    zip_bytes = self.server.latency.export_recording_zip(sess_name)
                    self._send_bytes(
                        HTTPStatus.OK,
                        "application/zip",
                        zip_bytes,
                        extra_headers={"Content-Disposition": f'attachment; filename="{sess_name}.zip"'},
                    )
                    return
                if len(parts) == 3 and parts[1] == "media":
                    fname = parts[2]
                    if fname not in ("input.wav", "output.wav"):
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Only input.wav or output.wav allowed"})
                        return
                    resolved = self.server.latency.get_session_file(sess_name, fname)
                    self._send_file_with_range(resolved, content_type="audio/wav")
                    return
            except Exception as exc:
                self._handle_latency_error(exc)
                return

        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Latency API endpoint not found"})

    def _handle_latency_post(self, raw_path: str) -> None:
        if not self._check_access_token():
            self._drain_small_body()
            self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Access token required"})
            return

        sub = raw_path[len("/api/latency/") :]
        if sub in ("start", "stop", "reset") and not self._is_loopback_client():
            self._drain_small_body()
            self._send_json(
                HTTPStatus.FORBIDDEN,
                {
                    "ok": False,
                    "error": (
                        "Host WASAPI capture is restricted to localhost (127.0.0.1). "
                        "Remote visitors should use Browser Dual-Mic mode over HTTPS or upload Dual-WAV / ZIP."
                    ),
                },
            )
            return
        try:
            if sub == "start":
                obj, err = self._read_json_body(max_bytes=128 * 1024)
                if err:
                    self._send_json(err[0], {"ok": False, "error": err[1]})
                    return
                self._send_json(HTTPStatus.OK, self.server.latency.start_recording(obj or {}))
                return

            if sub == "stop":
                self._drain_small_body()
                self._send_json(HTTPStatus.OK, self.server.latency.stop_recording())
                return

            if sub == "reset":
                self._drain_small_body()
                self._send_json(HTTPStatus.OK, self.server.latency.reset_state())
                return

            if sub == "analyze":
                obj, err = self._read_json_body(max_bytes=128 * 1024)
                if err:
                    self._send_json(err[0], {"ok": False, "error": err[1]})
                    return
                sess_name = str((obj or {}).get("session") or (obj or {}).get("name") or (obj or {}).get("id") or "").strip()
                if not sess_name:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Missing session name"})
                    return
                self._send_json(HTTPStatus.OK, self.server.latency.reanalyze(sess_name))
                return

            if sub == "import":
                try:
                    cl = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid Content-Length"})
                    return
                if cl <= 0:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Empty latency import body"})
                    return
                if cl > MAX_LATENCY_IMPORT_BYTES:
                    self.close_connection = True
                    self._send_json(
                        HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                        {"ok": False, "error": "Latency import exceeds 160 MB limit"},
                    )
                    return

                raw_body = self.rfile.read(cl)
                ct = str(self.headers.get("Content-Type") or "").lower()
                if "multipart/form-data" in ct:
                    fields, files = _parse_multipart_form(str(self.headers.get("Content-Type") or ""), raw_body)
                    zip_entries = files.get("zip_file") or []
                    if not zip_entries and files.get("file"):
                        cand_name, cand_bytes = files["file"][0]
                        if str(cand_name).lower().endswith(".zip") or cand_bytes[:2] == b"PK":
                            zip_entries = [(cand_name, cand_bytes)]
                    if zip_entries:
                        _, zip_bytes = zip_entries[0]
                        self._send_json(HTTPStatus.OK, self.server.latency.import_recording_zip(zip_bytes))
                        return

                    in_entries = files.get("input_wav") or files.get("input") or []
                    out_entries = files.get("output_wav") or files.get("output") or []
                    if in_entries and out_entries:
                        in_name, in_bytes = in_entries[0]
                        out_name, out_bytes = out_entries[0]
                        cond: Dict[str, Any] = {}
                        if fields.get("condition"):
                            try:
                                parsed_cond = json.loads(fields["condition"])
                                if isinstance(parsed_cond, dict):
                                    cond.update(parsed_cond)
                            except Exception:
                                raise ValueError("Invalid condition JSON field")
                        for k in ("computer", "software_version", "voice_settings", "batch"):
                            if k in fields and fields[k]:
                                cond[k] = fields[k]
                        res = self.server.latency.import_dual_wav(
                            in_bytes,
                            in_name,
                            out_bytes,
                            out_name,
                            condition=cond or None,
                        )
                        self._send_json(HTTPStatus.OK, res)
                        return

                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"ok": False, "error": "请上传记录 ZIP (zip_file) 或双轨 WAV (input_wav + output_wav)。"},
                    )
                    return

                # Raw binary ZIP upload (application/zip or application/octet-stream)
                self._send_json(HTTPStatus.OK, self.server.latency.import_recording_zip(raw_body))
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Latency API endpoint not found"})
        except Exception as exc:
            self._handle_latency_error(exc)

    def do_GET(self) -> None:
        self._headers_sent = False
        parsed = urlparse(self.path)
        raw_path = parsed.path

        try:
            if raw_path == "/api/health":
                self._handle_health()
            elif raw_path == "/api/showcase":
                self._handle_showcase()
            elif raw_path == "/api/rank-audit":
                self._handle_rank_audit()
            elif raw_path == "/api/engines":
                self._handle_engines()
            elif raw_path == "/api/rules":
                self._handle_rules(parsed.query)
            elif raw_path.startswith("/api/latency/"):
                self._handle_latency_get(raw_path, parsed.query)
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
        except Exception as exc:
            if getattr(self, "_headers_sent", False):
                self.close_connection = True
            else:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def do_POST(self) -> None:
        self._headers_sent = False
        parsed = urlparse(self.path)
        raw_path = parsed.path
        try:
            if raw_path == "/api/evaluate":
                self._handle_evaluate_post()
            elif raw_path == "/api/recompute":
                self._handle_recompute_post()
            elif raw_path == "/api/blind/vote":
                self._handle_blind_vote_post()
            elif raw_path == "/api/blind/mushra-trial":
                self._handle_mushra_trial_post()
            elif raw_path == "/api/blind/calibrate":
                self._handle_blind_calibrate_post()
            elif raw_path.startswith("/api/latency/"):
                self._handle_latency_post(raw_path)
            else:
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "API endpoint not found"})
        except ValueError as exc:
            if getattr(self, "_headers_sent", False):
                self.close_connection = True
            else:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:
            if getattr(self, "_headers_sent", False):
                self.close_connection = True
            else:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})


def create_web_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    showcase_config: Optional[Path | str] = None,
    media_dir: Optional[Path] = None,
    static_dir: Optional[Path] = None,
    votes_path: Optional[Path] = None,
    jobs_dir: Optional[Path] = None,
    latency_dir: Optional[Path] = None,
    cache_dir: Optional[Path | str] = None,
    evaluator_factory: Optional[Callable[..., Any]] = None,
    access_token: Optional[str] = None,
    idle_vram_release_sec: Optional[float] = None,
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
        latency_dir=latency_dir,
        cache_dir=cache_dir,
        evaluator_factory=evaluator_factory,
        access_token=access_token,
        idle_vram_release_sec=idle_vram_release_sec,
    )


def run_web_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    showcase_config: Optional[Path | str] = None,
    open_browser: bool = False,
    access_token: Optional[str] = None,
    cache_dir: Optional[Path | str] = None,
) -> None:
    """Start blocking WebEvalServer and pre-warm showcase assets."""
    srv = create_web_server(
        host=host,
        port=port,
        showcase_config=showcase_config,
        cache_dir=cache_dir,
        access_token=access_token,
    )
    build_showcase_payload(showcase_cfg=srv.showcase_cfg, media_dir=srv.media_dir, media_url_prefix="/api/media")
    actual_port = srv.server_address[1]
    disp_host = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host
    url = f"http://{disp_host}:{actual_port}/"
    auth_note = " [access-token protected]" if srv.access_token else ""
    print(f"Voice Eval Lab Web Arena v{__version__} listening on {host}:{actual_port} ({url}){auth_note}")
    print(f"Web cache directory: {srv.cache_dir.resolve()}")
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
