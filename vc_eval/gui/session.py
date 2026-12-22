"""Centralized UI session state, weight scenario presets, and safe config persistence helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml


VALID_UI_LANG_PREFS: Tuple[str, ...] = ("auto", "en", "zh", "ja", "ko")
VALID_UI_MODES: Tuple[str, ...] = ("pro", "guided")
VALID_UI_THEMES: Tuple[str, ...] = ("light", "dark")


def load_user_theme_pref(prefs_path: Path) -> str:
    """Load local machine UI color theme preference (`light` | `dark`, default `light`)."""
    if not prefs_path.is_file():
        return "light"
    try:
        raw = json.loads(prefs_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            theme = str(raw.get("ui_theme", "")).strip().lower()
            if theme in VALID_UI_THEMES:
                return theme
    except Exception:
        pass
    return "light"


def save_user_theme_pref(prefs_path: Path, theme: str) -> None:
    """Persist user UI color theme (`light` | `dark`) into local prefs JSON without overwriting other keys."""
    clean = "dark" if str(theme or "").strip().lower() == "dark" else "light"
    data: dict = {}
    if prefs_path.is_file():
        try:
            loaded = json.loads(prefs_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            data = {}
    data["ui_theme"] = clean
    prefs_path.parent.mkdir(parents=True, exist_ok=True)
    prefs_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_user_ui_mode_pref(prefs_path: Path) -> Optional[str]:
    """Load local machine UI workbench mode preference (`pro` | `guided`)."""
    if not prefs_path.is_file():
        return None
    try:
        raw = json.loads(prefs_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            mode = str(raw.get("ui_mode", "")).strip().lower()
            if mode in VALID_UI_MODES:
                return mode
    except Exception:
        pass
    return None


def save_user_ui_mode_pref(prefs_path: Path, mode: str) -> None:
    """Persist user UI workbench mode (`pro` | `guided`) into local prefs JSON without overwriting other keys."""
    clean = str(mode or "pro").strip().lower()
    if clean not in VALID_UI_MODES:
        clean = "pro"
    data: dict = {}
    if prefs_path.is_file():
        try:
            loaded = json.loads(prefs_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            data = {}
    data["ui_mode"] = clean
    prefs_path.parent.mkdir(parents=True, exist_ok=True)
    prefs_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_user_ui_language_pref(prefs_path: Path) -> Optional[str]:
    """Load local machine UI language preference (`auto` | `en` | `zh` | `ja` | `ko`) without modifying config.yaml."""
    if not prefs_path.is_file():
        return None
    try:
        raw = json.loads(prefs_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            pref = str(raw.get("ui_language", "")).strip().lower()
            if pref in VALID_UI_LANG_PREFS:
                return pref
    except Exception:
        pass
    return None


def save_user_ui_language_pref(prefs_path: Path, pref: str) -> None:
    """Persist user UI language preference into untracked local prefs JSON file."""
    clean = str(pref or "auto").strip().lower()
    if clean not in VALID_UI_LANG_PREFS:
        clean = "auto"
    data: dict = {}
    if prefs_path.is_file():
        try:
            loaded = json.loads(prefs_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            data = {}
    data["ui_language"] = clean
    prefs_path.parent.mkdir(parents=True, exist_ok=True)
    prefs_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


DEFAULT_WEIGHTS: Dict[str, float] = {
    "naturalness": 0.30,
    "acoustic": 0.30,
    "intelligibility": 0.20,
    "stability": 0.20,
}

DEFAULT_SINGING_WEIGHTS: Dict[str, float] = {
    "naturalness": 0.35,
    "acoustic": 0.25,
    "intelligibility": 0.10,
    "stability": 0.30,
}

WEIGHT_PRESETS: List[Tuple[str, Dict[str, float]]] = [
    ("balanced", {"naturalness": 0.30, "acoustic": 0.30, "intelligibility": 0.20, "stability": 0.20}),
    ("entertainment", {"naturalness": 0.40, "acoustic": 0.20, "intelligibility": 0.15, "stability": 0.25}),
    ("gaming", {"naturalness": 0.25, "acoustic": 0.30, "intelligibility": 0.25, "stability": 0.20}),
    ("singing", {"naturalness": 0.35, "acoustic": 0.25, "intelligibility": 0.10, "stability": 0.30}),
]

REGIONAL_WEIGHT_PRESETS: List[Tuple[str, Dict[str, float]]] = [
    ("us_eu_gaming", {"naturalness": 0.28, "acoustic": 0.32, "intelligibility": 0.22, "stability": 0.18}),
    ("jp_kr_vtuber", {"naturalness": 0.42, "acoustic": 0.18, "intelligibility": 0.12, "stability": 0.28}),
    ("cn_voiceroom", {"naturalness": 0.34, "acoustic": 0.28, "intelligibility": 0.18, "stability": 0.20}),
    ("sea_mobile_voip", {"naturalness": 0.22, "acoustic": 0.34, "intelligibility": 0.28, "stability": 0.16}),
]

WEIGHT_PRESET_MAP: Dict[str, Dict[str, float]] = {
    k: dict(v) for k, v in (WEIGHT_PRESETS + REGIONAL_WEIGHT_PRESETS)
}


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
    active_singing_weights: Dict[str, float] = field(default_factory=lambda: dict(DEFAULT_SINGING_WEIGHTS))
    singing_weight_source: str = "preset:singing"
    output_device_id: Optional[str] = None
    blind_trials: List[dict] = field(default_factory=list)
    blind_cur_idx: int = 0
    blind_eval_cache: Dict[str, dict] = field(default_factory=dict)
    blind_last_fit: Optional[dict] = None
