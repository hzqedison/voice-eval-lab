"""Centralized UI session state, weight scenario presets, and safe config persistence helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml


DEFAULT_WEIGHTS: Dict[str, float] = {
    "naturalness": 0.30,
    "acoustic": 0.30,
    "intelligibility": 0.20,
    "stability": 0.20,
}

WEIGHT_PRESETS: List[Tuple[str, Dict[str, float]]] = [
    ("balanced", {"naturalness": 0.30, "acoustic": 0.30, "intelligibility": 0.20, "stability": 0.20}),
    ("entertainment", {"naturalness": 0.40, "acoustic": 0.20, "intelligibility": 0.15, "stability": 0.25}),
    ("gaming", {"naturalness": 0.25, "acoustic": 0.30, "intelligibility": 0.25, "stability": 0.20}),
    ("singing", {"naturalness": 0.35, "acoustic": 0.25, "intelligibility": 0.10, "stability": 0.30}),
]

WEIGHT_PRESET_MAP: Dict[str, Dict[str, float]] = {k: dict(v) for k, v in WEIGHT_PRESETS}


def save_ui_language_only(cfg_path: Path, lang: str) -> None:
    """Persist ONLY runtime.ui_language into config.yaml so temporary session weights never overwrite defaults."""
    data: dict = {}
    if cfg_path.is_file():
        try:
            loaded = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            data = {}
    rt = data.setdefault("runtime", {})
    if isinstance(rt, dict):
        rt["ui_language"] = str(lang)
    else:
        data["runtime"] = {"ui_language": str(lang)}
    cfg_path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")


@dataclass
class AppSessionState:
    """Single source of truth for transient UI/session state across tabs and language rebuilds."""

    active_weights: Dict[str, float] = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))
    weight_source: str = "default"  # default | preset:balanced | preset:entertainment | preset:gaming | manual | blind | saved
    output_device_id: Optional[str] = None
    blind_trials: List[dict] = field(default_factory=list)
    blind_cur_idx: int = 0
    blind_eval_cache: Dict[str, dict] = field(default_factory=dict)
    blind_last_fit: Optional[dict] = None
