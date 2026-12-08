"""Privacy-sanitized persistent model download diagnostics and live network telemetry."""

from __future__ import annotations

import os
import platform
import re
import threading
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from . import __version__
from .net_env import (
    LAST_ENDPOINT_BENCHMARK,
    ROOT_DIR,
    _probe_stream_speed,
    benchmark_hf_endpoints,
    sanitize_dead_local_proxies,
)

DIAG_LOG_PATH = ROOT_DIR / "results" / "model_sync_diag.log"


def sanitize_diag_text(text: str) -> str:
    """Scrub local machine roots, home directories, and OS usernames before logging/sharing."""
    out = str(text or "")
    for raw, token in (
        (str(ROOT_DIR), "<APP_ROOT>"),
        (str(ROOT_DIR).replace("\\", "/"), "<APP_ROOT>"),
        (str(Path.home()), "<USER_HOME>"),
        (str(Path.home()).replace("\\", "/"), "<USER_HOME>"),
    ):
        if raw and len(raw) > 2:
            out = re.sub(re.escape(raw), token, out, flags=re.IGNORECASE)

    user_name = (os.environ.get("USERNAME") or os.environ.get("USER") or "").strip()
    if user_name and len(user_name) >= 2:
        out = re.sub(
            rf"(?<=[/\\]){re.escape(user_name)}(?=[/\\]|$)",
            "<USER>",
            out,
            flags=re.IGNORECASE,
        )
    return out


def _get_proxy_snapshot() -> Dict[str, Any]:
    proxy_keys = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "all_proxy", "no_proxy")
    env_map = {k: os.environ[k] for k in proxy_keys if os.environ.get(k)}
    try:
        sys_proxies = urllib.request.getproxies() or {}
    except Exception:
        sys_proxies = {}
    return {
        "proxy_env": {k: sanitize_diag_text(v) for k, v in env_map.items()},
        "sys_proxies": {str(k): sanitize_diag_text(str(v)) for k, v in sys_proxies.items()},
    }


def collect_network_diag_snapshot(run_probe: bool = True) -> Dict[str, Any]:
    """Collect runtime proxy, HF XET status, and real CDN throughput telemetry."""
    dead_note = sanitize_dead_local_proxies()
    try:
        import huggingface_hub

        hf_ver = getattr(huggingface_hub, "__version__", "unknown")
    except Exception:
        hf_ver = "unavailable"
    try:
        import hf_xet  # noqa: F401

        xet_installed = True
    except Exception:
        xet_installed = False

    snap: Dict[str, Any] = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "app_version": __version__,
        "os": platform.platform(),
        "python": platform.python_version(),
        "hf_hub_version": hf_ver,
        "hf_xet_installed": xet_installed,
        "hf_disable_xet": os.environ.get("HF_HUB_DISABLE_XET", ""),
        "hf_endpoint": os.environ.get("HF_ENDPOINT") or "https://huggingface.co",
        "dead_proxy_note": sanitize_diag_text(dead_note),
        **_get_proxy_snapshot(),
    }

    if run_probe:
        hf_bench = benchmark_hf_endpoints(timeout=4.0)
        ms_probe = _probe_stream_speed(
            "https://modelscope.cn/api/v1/models/iic/speech_campplus_sv_zh-cn_16k-common",
            max_bytes=16384,
            timeout=3.5,
        )
        gh_probe = _probe_stream_speed(
            "https://ghfast.top/https://raw.githubusercontent.com/microsoft/DNS-Challenge/master/DNSMOS/DNSMOS/sig_bak_ovr.onnx",
            max_bytes=65536,
            timeout=3.5,
        )
        snap["probes"] = {
            "hf": hf_bench,
            "modelscope": ms_probe,
            "ghfast": gh_probe,
        }
    elif LAST_ENDPOINT_BENCHMARK:
        snap["probes"] = {"hf": LAST_ENDPOINT_BENCHMARK}
    return snap


def format_snapshot_report(snap: Dict[str, Any]) -> str:
    lines = [
        "=== Voice Eval Lab Model Download Diagnostic Telemetry ===",
        f"Time: {snap.get('timestamp', '-')} | Version: v{snap.get('app_version', '-')}",
        f"OS: {snap.get('os', '-')} | Python: {snap.get('python', '-')}",
        f"hf_hub: {snap.get('hf_hub_version', '-')} | hf_xet_installed: {snap.get('hf_xet_installed')} | HF_HUB_DISABLE_XET: {snap.get('hf_disable_xet') or '0/unset'}",
        f"Active HF_ENDPOINT: {snap.get('hf_endpoint', '-')}",
        f"Proxy Env: {snap.get('proxy_env') or {}} | System Proxies: {snap.get('sys_proxies') or {}}",
    ]
    if snap.get("dead_proxy_note"):
        lines.append(f"Dead Proxy Bypass: {snap['dead_proxy_note']}")

    probes = snap.get("probes") or {}
    hf_p = probes.get("hf") or {}
    if hf_p:
        off = hf_p.get("official") or {}
        mir = hf_p.get("mirror") or {}
        lines.append(
            f"Probe HF Official: ok={off.get('ok')} kbps={off.get('kbps', 0)} ttfb={off.get('ttfb_ms', -1)}ms err={sanitize_diag_text(off.get('error', ''))}"
        )
        lines.append(
            f"Probe HF Mirror:   ok={mir.get('ok')} kbps={mir.get('kbps', 0)} ttfb={mir.get('ttfb_ms', -1)}ms err={sanitize_diag_text(mir.get('error', ''))} | rec={hf_p.get('recommended', '-')}"
        )
    if probes.get("modelscope"):
        ms = probes["modelscope"]
        lines.append(
            f"Probe ModelScope:  ok={ms.get('ok')} kbps={ms.get('kbps', 0)} ttfb={ms.get('ttfb_ms', -1)}ms err={sanitize_diag_text(ms.get('error', ''))}"
        )
    if probes.get("ghfast"):
        gh = probes["ghfast"]
        lines.append(
            f"Probe GH Mirror:   ok={gh.get('ok')} kbps={gh.get('kbps', 0)} ttfb={gh.get('ttfb_ms', -1)}ms err={sanitize_diag_text(gh.get('error', ''))}"
        )
    return sanitize_diag_text("\n".join(lines))


class SyncDiagRecorder:
    """Thread-safe recorder writing structured sync timings, speeds, and errors to disk."""

    def __init__(
        self,
        mirror_mode: str,
        target_keys: List[str],
        proxy_note: str = "",
        endpoint_desc: str = "",
    ) -> None:
        self._lock = threading.Lock()
        self.started_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.mirror_mode = mirror_mode
        self.target_keys = list(target_keys)
        self.proxy_note = sanitize_diag_text(proxy_note)
        self.endpoint_desc = sanitize_diag_text(endpoint_desc)
        self.snap = collect_network_diag_snapshot(run_probe=False)
        self.records: List[Dict[str, Any]] = []
        self.warnings: List[str] = []

    def record_engine(
        self,
        key: str,
        source_type: str,
        endpoint: str,
        elapsed_sec: float,
        delta_mb: float,
        status: str,
        detail: str = "",
    ) -> None:
        speed_mbps = round(delta_mb / max(elapsed_sec, 0.05), 3) if delta_mb > 0 else 0.0
        with self._lock:
            self.records.append(
                {
                    "key": key,
                    "source_type": source_type,
                    "endpoint": sanitize_diag_text(endpoint),
                    "elapsed_sec": round(elapsed_sec, 2),
                    "delta_mb": round(delta_mb, 2),
                    "speed_mb_s": speed_mbps,
                    "status": status,
                    "detail": sanitize_diag_text(detail)[:320],
                }
            )

    def record_warning(self, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        with self._lock:
            self.warnings.append(f"[{ts}] {sanitize_diag_text(msg)}")

    def finish_and_save(self, total_elapsed_sec: float, total_delta_mb: float) -> Path:
        lines = [
            format_snapshot_report(self.snap),
            f"Sync Start: {self.started_at} | Mode: {self.mirror_mode} | Endpoint: {self.endpoint_desc}",
            f"Targets ({len(self.target_keys)}): {', '.join(self.target_keys)}",
        ]
        if self.proxy_note:
            lines.append(f"Proxy Action: {self.proxy_note}")
        lines.append("--- Per-Engine Results ---")
        with self._lock:
            for rec in self.records:
                lines.append(
                    f"  [{rec['status'].upper()}] {rec['key']} ({rec['source_type']}) | "
                    f"endpoint={rec['endpoint']} | time={rec['elapsed_sec']:.2f}s | "
                    f"+{rec['delta_mb']:.1f} MB | avg={rec['speed_mb_s']:.2f} MB/s | {rec['detail']}"
                )
            if self.warnings:
                lines.append("--- Warnings ---")
                lines.extend(f"  {w}" for w in self.warnings)
        avg_total = round(total_delta_mb / max(total_elapsed_sec, 0.05), 2)
        lines.append(
            f"Total Elapsed: {total_elapsed_sec:.2f}s | Total Written: +{total_delta_mb:.1f} MB | Avg Throughput: {avg_total:.2f} MB/s"
        )
        content = sanitize_diag_text("\n".join(lines)) + "\n"
        DIAG_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        DIAG_LOG_PATH.write_text(content, encoding="utf-8")
        return DIAG_LOG_PATH


def read_or_generate_diag_report(run_probe: bool = True) -> str:
    """Return latest sanitized sync log + live CDN probe footer (or generate fresh report)."""
    snap = collect_network_diag_snapshot(run_probe=run_probe)
    live_block = format_snapshot_report(snap)
    if DIAG_LOG_PATH.is_file():
        saved = DIAG_LOG_PATH.read_text(encoding="utf-8", errors="ignore").strip()
        if saved:
            return sanitize_diag_text(f"{saved}\n\n{live_block}\n")
    DIAG_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    DIAG_LOG_PATH.write_text(live_block + "\n", encoding="utf-8")
    return live_block + "\n"
