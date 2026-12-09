"""Auto-discovering N-engine plugin registry for Voice Eval Lab."""

from __future__ import annotations

import importlib
import inspect
import pkgutil
from typing import Dict, List, Optional, Tuple

from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, LANGUAGE_LABELS, LANGUAGE_PROFILES, ScoreColumn

_PLUGINS_CACHE: Optional[List[BaseEnginePlugin]] = None


def get_all_plugins(force_reload: bool = False) -> List[BaseEnginePlugin]:
    """Auto-discover every `BaseEnginePlugin` subclass in `vc_eval/engines/p*.py`, sorted by `spec.order`."""
    global _PLUGINS_CACHE
    if _PLUGINS_CACHE is not None and not force_reload:
        return list(_PLUGINS_CACHE)

    found: List[BaseEnginePlugin] = []
    pkg = importlib.import_module(__name__)
    for modinfo in pkgutil.iter_modules(pkg.__path__):
        if modinfo.name in ("base", "__init__") or modinfo.name.startswith("_"):
            continue
        mod = importlib.import_module(f"{__name__}.{modinfo.name}")
        for _, obj in inspect.getmembers(mod, inspect.isclass):
            if issubclass(obj, BaseEnginePlugin) and obj is not BaseEnginePlugin and hasattr(obj, "spec"):
                found.append(obj())

    found.sort(key=lambda p: (p.spec.order, p.spec.key))
    _PLUGINS_CACHE = found
    return list(found)


def get_plugin(key: str) -> Optional[BaseEnginePlugin]:
    for p in get_all_plugins():
        if p.spec.key == key:
            return p
    return None


def get_engine_catalog() -> List[Tuple[str, str, str, bool]]:
    """Backward-compatible catalog tuples `(key, name, desc, default_enabled)`."""
    return [(p.spec.key, p.spec.name, p.spec.desc, p.spec.default_enabled) for p in get_all_plugins()]


def get_score_columns() -> List[ScoreColumn]:
    """Flatten all normalized [1, 5] engine score columns in display order."""
    cols: List[ScoreColumn] = []
    for p in get_all_plugins():
        cols.extend(p.spec.score_columns)
    return cols


def get_default_engines_for_language(
    language: str,
    preset: str = "all",
    content_type: str = "speech",
) -> Dict[str, bool]:
    """Compute recommended engine checkboxes for a given Language Profile, Preset, and Content Type."""
    lang = (language or "zh").lower()
    ctype = (content_type or "speech").lower()
    is_singing = (preset == "singing") or (ctype == "singing" and preset == "all")
    out: Dict[str, bool] = {}
    for p in get_all_plugins():
        k = p.spec.key
        if is_singing:
            in_preset = k not in {"nisqa_tts", "authenticity", "aasist3", "distillmos", "dnsmos_pro", "speech_bert", "qwen3_asr"}
        elif preset == "flagship":
            in_preset = p.spec.presets != ("singing",)
        elif preset == "fast":
            in_preset = "fast" in p.spec.presets
        elif preset == "standard":
            in_preset = "standard" in p.spec.presets
        else:
            if p.spec.presets == ("singing",) or p.spec.presets == ("flagship",):
                in_preset = False
            else:
                in_preset = True

        # Language-specific ASR routing:
        # - zh uses FunASR Paraformer-zh by default (whisper optional / off by default to avoid double ASR)
        # - non-zh (en/ja/ko/global) disables Chinese-only Paraformer-zh and enables Whisper multilingual ASR!
        if k == "asr":
            lang_ok = lang == "zh"
        elif k == "whisper":
            lang_ok = lang != "zh"
        else:
            lang_ok = p.spec.supports_language(lang)
        # Fast screen preset skips slow ASR models to guarantee ~3-5s turnaround
        if preset == "fast" and k in {"asr", "whisper", "qwen3_asr"}:
            in_preset = False
        out[k] = bool(in_preset and lang_ok)
    return out


__all__ = [
    "BaseEnginePlugin",
    "EngineSpec",
    "EvalStageContext",
    "LANGUAGE_LABELS",
    "LANGUAGE_PROFILES",
    "ScoreColumn",
    "get_all_plugins",
    "get_default_engines_for_language",
    "get_engine_catalog",
    "get_plugin",
    "get_score_columns",
]
