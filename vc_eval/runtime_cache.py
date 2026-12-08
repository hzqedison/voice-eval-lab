"""VRAM-aware resident LRU model cache & persistent content-hash evaluation cache.

Speeds up repeated Voice Eval Lab evaluations dramatically while protecting 6GB/8GB/12GB+ GPUs
against OOM:
  1. `ModelResidentCache`: keeps loaded PyTorch/ONNX/FunASR model objects warm in VRAM/RAM
     within an automatic memory budget (`>=10GB` -> 4500MB/6 GPU models; `6-10GB` -> 2000MB/3 GPU
     models; `<6GB` -> GPU models released immediately while lightweight CPU ONNX models stay cached).
     Includes automatic CUDA OOM eviction + retry.
  2. `EvalResultHashCache`: persistent SHA-256 content-hash cache stored in
     `results/.eval_cache/eval_cache_v1.json`. When comparing a newly trained VC model against
     already-evaluated source/competitor clips, cached clips finish in ~0ms.
"""

from __future__ import annotations

import gc
import hashlib
import json
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

import numpy as np
import torch

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_EVAL_CACHE_DIR = ROOT_DIR / "results" / ".eval_cache"
DEFAULT_EVAL_CACHE_FILE = DEFAULT_EVAL_CACHE_DIR / "eval_cache_v1.json"

# Reference-free plugins depend ONLY on (audio_digest, voip_profile, plugin_key)
REFERENCE_FREE_PLUGINS = frozenset({
    "utmos",
    "nisqa",
    "nisqa_tts",
    "audiobox",
    "authenticity",
    "scoreq",
    "dnsmos",
    "dnsmos_pro",
    "distillmos",
    "squim",
    "singmos",
    "sing_pitch",
})


def _clear_torch_cache() -> None:
    gc.collect()
    try:
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass
    try:
        if hasattr(torch, "mps") and hasattr(torch.mps, "empty_cache"):
            torch.mps.empty_cache()
    except Exception:
        pass


def detect_gpu_vram_gb() -> float:
    try:
        if torch.cuda.is_available():
            props = torch.cuda.get_device_properties(0)
            return float(props.total_memory) / (1024.0 ** 3)
    except Exception:
        pass
    return 0.0


def get_resident_budget(mode: str = "auto", vram_gb: Optional[float] = None) -> Dict[str, Any]:
    """Compute safe resident GPU & CPU model budgets for the active hardware & mode."""
    m = (mode or "auto").strip().lower()
    if m == "off":
        return {"mode": "off", "max_gpu_mb": 0, "max_gpu_models": 0, "max_cpu_mb": 0, "max_cpu_models": 0}
    if m == "aggressive":
        return {"mode": "aggressive", "max_gpu_mb": 6500, "max_gpu_models": 10, "max_cpu_mb": 2000, "max_cpu_models": 8}

    vg = float(vram_gb if vram_gb is not None else detect_gpu_vram_gb())
    if vg >= 10.0:
        return {"mode": "auto", "vram_gb": round(vg, 2), "max_gpu_mb": 4500, "max_gpu_models": 6, "max_cpu_mb": 1200, "max_cpu_models": 6}
    if vg >= 6.0:
        return {"mode": "auto", "vram_gb": round(vg, 2), "max_gpu_mb": 2000, "max_gpu_models": 3, "max_cpu_mb": 1000, "max_cpu_models": 5}
    return {"mode": "auto", "vram_gb": round(vg, 2), "max_gpu_mb": 0, "max_gpu_models": 0, "max_cpu_mb": 800, "max_cpu_models": 4}


class _CacheEntry:
    __slots__ = ("key", "model", "est_mb", "on_gpu", "hits", "last_used")

    def __init__(self, key: str, model: Any, est_mb: int, on_gpu: bool) -> None:
        self.key = key
        self.model = model
        self.est_mb = max(1, int(est_mb))
        self.on_gpu = bool(on_gpu)
        self.hits = 0
        self.last_used = time.monotonic()


class ModelResidentCache:
    """Thread-safe LRU model resident cache with separate GPU/CPU budgets & OOM recovery."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._entries: "OrderedDict[str, _CacheEntry]" = OrderedDict()
        self._hits = 0
        self._misses = 0

    def _evict_pool_until(self, on_gpu: bool, max_mb: int, max_count: int, reserve_mb: int = 0) -> None:
        def _pool():
            return [e for e in self._entries.values() if e.on_gpu == on_gpu]

        evicted = False
        while True:
            pool = _pool()
            cur_mb = sum(e.est_mb for e in pool)
            if not pool:
                break
            if len(pool) <= max_count and (cur_mb + reserve_mb) <= max_mb:
                break
            oldest = pool[0]
            self._entries.pop(oldest.key, None)
            try:
                del oldest.model
            except Exception:
                pass
            evicted = True
        if evicted:
            _clear_torch_cache()

    def evict_gpu_models(self) -> int:
        with self._lock:
            gpu_keys = [k for k, e in self._entries.items() if e.on_gpu]
            for k in gpu_keys:
                ent = self._entries.pop(k, None)
                if ent is not None:
                    try:
                        del ent.model
                    except Exception:
                        pass
            if gpu_keys:
                _clear_torch_cache()
            return len(gpu_keys)

    def get_or_load(
        self,
        cache_key: str,
        loader_fn: Callable[[], Any],
        est_mb: int = 400,
        on_gpu: bool = True,
        mode: str = "auto",
    ) -> Tuple[Any, bool]:
        """Return `(model, retained_by_cache)`.

        When `retained_by_cache` is False (budget=0 / `mode="off"`), caller should `del model`
        when finished; when True, caller MUST NOT delete `model` so subsequent runs reuse it.
        """
        budget = get_resident_budget(mode)
        if budget["mode"] == "off":
            return loader_fn(), False

        max_mb = int(budget["max_gpu_mb"] if on_gpu else budget["max_cpu_mb"])
        max_cnt = int(budget["max_gpu_models"] if on_gpu else budget["max_cpu_models"])
        if max_mb <= 0 or max_cnt <= 0 or est_mb > max_mb:
            # Make sure existing cached GPU models don't starve an uncached large model
            if on_gpu:
                self.evict_gpu_models()
            return loader_fn(), False

        with self._lock:
            ent = self._entries.get(cache_key)
            if ent is not None:
                self._entries.move_to_end(cache_key)
                ent.hits += 1
                ent.last_used = time.monotonic()
                self._hits += 1
                return ent.model, True

        # Load outside lock so CPU & GPU loaders never serialize unnecessarily
        self._evict_pool_with_lock(on_gpu=on_gpu, max_mb=max_mb, max_count=max_cnt - 1, reserve_mb=est_mb)
        try:
            model = loader_fn()
        except Exception as exc:
            if "out of memory" in str(exc).lower():
                self.evict_gpu_models()
                model = loader_fn()
            else:
                raise

        with self._lock:
            self._evict_pool_until(on_gpu=on_gpu, max_mb=max_mb, max_count=max_cnt - 1, reserve_mb=est_mb)
            self._entries[cache_key] = _CacheEntry(cache_key, model, est_mb=est_mb, on_gpu=on_gpu)
            self._misses += 1
            return model, True

    def _evict_pool_with_lock(self, on_gpu: bool, max_mb: int, max_count: int, reserve_mb: int) -> None:
        with self._lock:
            self._evict_pool_until(on_gpu=on_gpu, max_mb=max_mb, max_count=max_count, reserve_mb=reserve_mb)

    def clear(self) -> int:
        with self._lock:
            n = len(self._entries)
            for k in list(self._entries.keys()):
                ent = self._entries.pop(k)
                try:
                    del ent.model
                except Exception:
                    pass
            if n:
                _clear_torch_cache()
            return n

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            gpu_e = [e for e in self._entries.values() if e.on_gpu]
            cpu_e = [e for e in self._entries.values() if not e.on_gpu]
            return {
                "cached_count": len(self._entries),
                "gpu_count": len(gpu_e),
                "gpu_est_mb": sum(e.est_mb for e in gpu_e),
                "cpu_count": len(cpu_e),
                "cpu_est_mb": sum(e.est_mb for e in cpu_e),
                "hits": self._hits,
                "misses": self._misses,
                "keys": list(self._entries.keys()),
            }


_RESIDENT_CACHE = ModelResidentCache()


def get_or_load_model(
    cache_key: str,
    loader_fn: Callable[[], Any],
    est_mb: int = 400,
    on_gpu: bool = True,
    mode: str = "auto",
) -> Tuple[Any, bool]:
    """Convenience accessor around the singleton `ModelResidentCache`."""
    return _RESIDENT_CACHE.get_or_load(cache_key, loader_fn, est_mb=est_mb, on_gpu=on_gpu, mode=mode)


def get_cache_mode_from_ctx(ctx: Any) -> str:
    cfg = getattr(ctx, "cfg", None) or {}
    return str(cfg.get("runtime", {}).get("model_cache_mode", "auto")).strip().lower() or "auto"


def clear_model_cache() -> int:
    return _RESIDENT_CACHE.clear()


def evict_gpu_model_cache() -> int:
    return _RESIDENT_CACHE.evict_gpu_models()


def get_cache_stats() -> Dict[str, Any]:
    return _RESIDENT_CACHE.stats()


def compute_audio_digest(waveform_16k: Optional[np.ndarray], path: Optional[str | Path] = None) -> str:
    """Fast deterministic SHA-256 digest of decoded audio waveform (plus source path mtime/size guard)."""
    h = hashlib.sha256()
    if waveform_16k is not None:
        arr = np.ascontiguousarray(np.asarray(waveform_16k, dtype=np.float32).reshape(-1))
        h.update(len(arr).to_bytes(8, "little", signed=False))
        # Quantize lightly to int16 PCM bytes for exact bit-stability across temp WAV roundtrips
        pcm = np.clip(np.round(arr * 32767.0), -32768, 32767).astype(np.int16)
        h.update(pcm.tobytes())
        return h.hexdigest()[:24]
    if path:
        p = Path(path)
        if p.is_file():
            with open(p, "rb") as fp:
                for chunk in iter(lambda: fp.read(65536), b""):
                    h.update(chunk)
            return h.hexdigest()[:24]
    return "empty"


def build_eval_cache_key(
    plugin_key: str,
    audio_digest: str,
    voip_profile: str = "none",
    language: str = "zh",
    whisper_model: str = "small",
    ref_text: Optional[str] = None,
    hotwords: Optional[str] = None,
    source_digest: Optional[str] = None,
    target_digest: Optional[str] = None,
    is_source: bool = False,
) -> str:
    """Build deterministic content-addressed key for an engine result on a sample."""
    pk = str(plugin_key).strip().lower()
    vp = str(voip_profile or "none").strip().lower()
    if pk in REFERENCE_FREE_PLUGINS:
        raw = f"v1|{pk}|{audio_digest}|{vp}"
    else:
        raw = (
            f"v1|{pk}|{audio_digest}|{vp}|lang={language}|wm={whisper_model}"
            f"|src={source_digest or ''}|tgt={target_digest or ''}|is_src={int(bool(is_source))}"
            f"|ref={(ref_text or '').strip()}|hw={(hotwords or '').strip()}"
        )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _json_safe(obj: Any) -> Any:
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(x) for x in obj]
    return obj


class EvalResultHashCache:
    """Persistent + in-memory LRU cache for per-sample engine stage outputs."""

    def __init__(self, cache_file: Optional[Path] = None, max_entries: int = 800) -> None:
        self.cache_file = Path(cache_file or DEFAULT_EVAL_CACHE_FILE)
        self.max_entries = max(32, int(max_entries))
        self._lock = threading.RLock()
        self._data: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
        self._loaded = False

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        if self.cache_file.is_file():
            try:
                raw = json.loads(self.cache_file.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    for k, v in raw.items():
                        if isinstance(v, dict):
                            self._data[str(k)] = v
                    while len(self._data) > self.max_entries:
                        self._data.popitem(last=False)
            except Exception:
                self._data.clear()

    def lookup(self, key: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            self._ensure_loaded()
            val = self._data.get(key)
            if val is None:
                return None
            self._data.move_to_end(key)
            return json.loads(json.dumps(val))

    def store(self, key: str, payload: Dict[str, Any], flush: bool = False) -> None:
        with self._lock:
            self._ensure_loaded()
            self._data[key] = _json_safe(payload)
            self._data.move_to_end(key)
            while len(self._data) > self.max_entries:
                self._data.popitem(last=False)
            if flush:
                self.flush()

    def flush(self) -> None:
        with self._lock:
            self._ensure_loaded()
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.cache_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(self._data), ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.cache_file)

    def clear(self) -> int:
        with self._lock:
            n = len(self._data)
            self._data.clear()
            self._loaded = True
            if self.cache_file.is_file():
                try:
                    self.cache_file.unlink()
                except OSError:
                    pass
            return n


_GLOBAL_EVAL_CACHE = EvalResultHashCache()


def get_eval_cache() -> EvalResultHashCache:
    return _GLOBAL_EVAL_CACHE
