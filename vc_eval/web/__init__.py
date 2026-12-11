"""Web Product Comparison Arena, Online Evaluation Server, and Static Exporter."""

from __future__ import annotations

from typing import Any

from .showcase import (
    DEFAULT_BRAND_CONFIG,
    build_engines_catalog_payload,
    build_latency_demo_payload,
    build_rules_breakdown_payload,
    build_showcase_payload,
    export_static_web_arena,
    extract_waveform_96,
    load_showcase_config,
)

__all__ = [
    "DEFAULT_BRAND_CONFIG",
    "WebEvalServer",
    "build_engines_catalog_payload",
    "build_latency_demo_payload",
    "build_rules_breakdown_payload",
    "build_showcase_payload",
    "create_web_server",
    "export_static_web_arena",
    "extract_waveform_96",
    "load_showcase_config",
    "run_web_server",
]


def __getattr__(name: str) -> Any:
    if name in ("WebEvalServer", "create_web_server", "run_web_server"):
        from . import server as _server

        return getattr(_server, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
