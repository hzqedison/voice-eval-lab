"""End-to-End Voice Latency Testbench (WASAPI QPC capture, analyzer, Dual-WAV estimator, and session manager)."""

from __future__ import annotations

from .analyzer import analyze, analyze_and_save, analyze_dual_wav_pair
from .protocol import (
    ANALYZER_VERSION,
    APP_VERSION,
    COMPAT_PROTOCOL_IDS,
    PHRASES,
    PROTOCOL,
    PROTOCOL_ID,
    VALID_STATUSES,
    result_label,
)
from .recorder import IS_WINDOWS, is_capture_supported, list_capture_devices, peak_db
from .service import LatencySessionManager

__all__ = [
    "ANALYZER_VERSION",
    "APP_VERSION",
    "COMPAT_PROTOCOL_IDS",
    "IS_WINDOWS",
    "LatencySessionManager",
    "PHRASES",
    "PROTOCOL",
    "PROTOCOL_ID",
    "VALID_STATUSES",
    "analyze",
    "analyze_and_save",
    "analyze_dual_wav_pair",
    "is_capture_supported",
    "list_capture_devices",
    "peak_db",
    "result_label",
]
