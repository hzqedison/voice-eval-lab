"""Auto-discovering N-engine plugin registry for Voice Eval Lab."""

from __future__ import annotations

import importlib
import importlib.metadata
import inspect
import pkgutil
import platform
import re
import sys
from typing import Dict, List, Optional, Tuple

from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, LANGUAGE_LABELS, LANGUAGE_PROFILES, ScoreColumn

_PLUGINS_CACHE: Optional[List[BaseEnginePlugin]] = None

# v0.68.0 Clean 3-Tier Engine Architecture (11 Core Elite + 4 On-Demand Specialty + 7 Archived Legacy = 22)
CORE_ENGINE_KEYS = frozenset({
    "utmos",
    "distillmos",
    "scoreq",
    "nisqa",
    "dnsmos",
    "dnsmos_pro",
    "squim",
    "qwen3_asr",
    "speaker",
    "redimnet2",
    "emotion",
})
SPECIALTY_ENGINE_KEYS = frozenset({
    "singmos",
    "sing_pitch",
    "aasist3",
    "voicejudge",
})
LEGACY_ENGINE_KEYS = frozenset({
    "wavlm_sv",
    "audiobox",
    "whisper",
    "authenticity",
    "nisqa_tts",
    "speech_bert",
    "asr",
})


def get_engine_tier(key: str) -> str:
    """Return canonical tier for an engine key: 'core' | 'specialty' | 'legacy'."""
    k = str(key or "").strip().lower()
    if k in CORE_ENGINE_KEYS:
        return "core"
    if k in SPECIALTY_ENGINE_KEYS:
        return "specialty"
    if k in LEGACY_ENGINE_KEYS:
        return "legacy"
    return "core"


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


def _is_qwen3_asr_supported_no_torch() -> bool:
    """Pure-stdlib Qwen3-ASR capability check used when torch import is blocked or absent."""
    if sys.platform == "darwin" and platform.machine().lower() == "x86_64":
        return False
    for pkg, min_ver in (("transformers", (5, 27)), ("torch", (2, 6))):
        try:
            raw = importlib.metadata.version(pkg).split("+", 1)[0]
            nums = tuple(int(n) for n in re.findall(r"\d+", raw)[:3])
            if nums and nums < min_ver:
                return False
        except importlib.metadata.PackageNotFoundError:
            pass
        except Exception:
            pass
    return True


def get_default_engines_for_language(
    language: str,
    preset: str = "all",
    content_type: str = "speech",
) -> Dict[str, bool]:
    """Compute recommended engine checkboxes for a given Language Profile, Preset, and Content Type.

    v0.46.0 Slim Core Architecture:
      - `all` / `standard` (Speech): 11 Core Elite engines (~4.96 GB total, unified Qwen3-ASR 0.6B across 30+ langs & 22 dialects)
      - `singing`: 11 Singing-specialized engines (SingMOS-Pro + SingPitch + clean acoustic/speaker core; zero Audiobox/WavLM/legacy bloat)
      - `flagship`: 12 engines (11 Core Elite + Spectra-AASIST3 deep vocoder anti-spoofing)
      - `fast`: 5 ultra-fast screening engines (~4s)
      - 7 retired legacy engines stay registered for historical replay & explicit opt-in, never auto-selected or auto-downloaded.
    """
    lang = (language or "zh").lower()
    ctype = (content_type or "speech").lower()
    is_singing = (preset == "singing") or (ctype == "singing" and preset in ("all", "flagship", "standard"))
    out: Dict[str, bool] = {}
    for p in get_all_plugins():
        k = p.spec.key
        if is_singing:
            in_preset = k in {
                "singmos",
                "sing_pitch",
                "utmos",
                "scoreq",
                "nisqa",
                "dnsmos",
                "squim",
                "qwen3_asr",
                "speaker",
                "redimnet2",
                "emotion",
            }
            if preset == "flagship" and k == "aasist3":
                in_preset = True
        elif preset == "flagship":
            in_preset = (k in CORE_ENGINE_KEYS) or (k == "aasist3")
        elif preset == "fast":
            in_preset = k in {"nisqa", "distillmos", "dnsmos_pro", "squim", "speaker"}
        elif preset == "standard":
            in_preset = k in {
                "utmos",
                "nisqa",
                "distillmos",
                "scoreq",
                "dnsmos_pro",
                "squim",
                "qwen3_asr",
                "speaker",
            }
        else:
            # Default recommended ("all") -> 11 Core Elite engines
            in_preset = k in CORE_ENGINE_KEYS

        if k == "asr":
            lang_ok = lang in ("zh", "zh-tw")
        else:
            lang_ok = p.spec.supports_language(lang)
        # Fast screen preset skips slow ASR models to guarantee ~3-5s turnaround
        if preset == "fast" and k in {"asr", "whisper", "qwen3_asr"}:
            in_preset = False
        out[k] = bool(in_preset and lang_ok)

    if out.get("qwen3_asr"):
        try:
            from ..accelerator import is_qwen3_asr_supported

            qwen3_ok = is_qwen3_asr_supported()
        except ImportError:
            qwen3_ok = _is_qwen3_asr_supported_no_torch()
        if not qwen3_ok:
            out["qwen3_asr"] = False
            if lang in ("zh", "zh-tw"):
                out["asr"] = True
            else:
                out["whisper"] = True
    return out


__all__ = [
    "BaseEnginePlugin",
    "CORE_ENGINE_KEYS",
    "EngineSpec",
    "EvalStageContext",
    "LANGUAGE_LABELS",
    "LANGUAGE_PROFILES",
    "LEGACY_ENGINE_KEYS",
    "SPECIALTY_ENGINE_KEYS",
    "ScoreColumn",
    "get_all_plugins",
    "get_default_engines_for_language",
    "get_engine_catalog",
    "get_engine_tier",
    "get_plugin",
    "get_score_columns",
]
