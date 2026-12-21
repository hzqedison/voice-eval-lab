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

import contextlib
import gc
import hashlib
import json
import os
import tempfile
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, Optional, Tuple

import numpy as np
import torch

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_EVAL_CACHE_DIR = ROOT_DIR / "results" / ".eval_cache"
DEFAULT_EVAL_CACHE_FILE = DEFAULT_EVAL_CACHE_DIR / "eval_cache_v1.json"
CACHE_SCHEMA_VERSION = "v2"

# Reference-free plugins depend ONLY on decoded audio + codec + precision/backend + schema
REFERENCE_FREE_PLUGINS = frozenset({
    "utmos",
    "nisqa",
    "nisqa_tts",
    "audiobox",
    "authenticity",
    "aasist3",
    "voicejudge",
    "scoreq",
    "dnsmos",
    "dnsmos_pro",
    "distillmos",
    "squim",
    "singmos",
})


def _clear_torch_cache() -> None:
    gc.collect()
    try:
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass
    try:
        if hasattr(torch, "mps") and hasattr(torch.mps, "synchronize"):
            torch.mps.synchronize()
    except Exception:
        pass
    try:
        if hasattr(torch, "mps") and hasattr(torch.mps, "empty_cache"):
            torch.mps.empty_cache()
    except Exception:
        pass


def _try_move_model_device(model: Any, target_device: str) -> bool:
    """Safely offload/reload a cached GPU model between VRAM and Host RAM without disk I/O."""
    try:
        if hasattr(model, "move_to_device") and callable(model.move_to_device):
            return bool(model.move_to_device(target_device))
        if isinstance(model, torch.nn.Module):
            model.to(target_device)
            return True
        inner = getattr(model, "model", None)
        if isinstance(inner, torch.nn.Module):
            inner.to(target_device)
            if hasattr(model, "device"):
                model.device = target_device
            return True
        pred = getattr(model, "predictor", None)
        pred_mod = getattr(pred, "model", None) if pred is not None else None
        if isinstance(pred_mod, torch.nn.Module):
            pred_mod.to(target_device)
            pred.device = torch.device(target_device)
            if hasattr(model, "device"):
                model.device = target_device
            return True
        bb = getattr(model, "backbone", None)
        if isinstance(bb, torch.nn.Module):
            bb.to(target_device)
            if hasattr(model, "device"):
                model.device = target_device
            return True
    except Exception:
        return False
    return False


def detect_gpu_vram_gb() -> float:
    try:
        if torch.cuda.is_available():
            props = torch.cuda.get_device_properties(0)
            return float(props.total_memory) / (1024.0 ** 3)
    except Exception:
        pass
    return 0.0


def detect_gpu_free_vram_gb() -> Optional[float]:
    """Return currently free CUDA VRAM on device 0 in GB, or None when CUDA is unavailable."""
    try:
        if torch.cuda.is_available():
            free_bytes, _total_bytes = torch.cuda.mem_get_info(0)
            return round(float(free_bytes) / (1024.0 ** 3), 2)
    except Exception:
        pass
    return None


def _apply_live_free_vram_guard(
    budget: Dict[str, Any],
    free_vg: Optional[float],
) -> Dict[str, Any]:
    """Shrink GPU resident budget when live free VRAM is constrained by external desktop/remote apps."""
    if free_vg is None:
        return budget
    free_f = max(0.0, float(free_vg))
    out = dict(budget)
    out["free_vram_gb"] = round(free_f, 2)
    base_gpu_mb = int(out.get("max_gpu_mb") or 0)
    base_gpu_cnt = int(out.get("max_gpu_models") or 0)
    if free_f < 1.8:
        out["max_gpu_mb"] = 0
        out["max_gpu_models"] = 0
        out["vram_tight"] = True
        return out
    safe_free_mb = max(0, int((free_f - 1.2) * 1024))
    if safe_free_mb < base_gpu_mb:
        shrunk_mb = max(700, safe_free_mb)
        out["max_gpu_mb"] = shrunk_mb
        out["max_gpu_models"] = min(base_gpu_cnt, 1 if shrunk_mb < 1500 else 2)
        out["vram_tight"] = True
    else:
        out["vram_tight"] = False
    return out


def get_resident_budget(
    mode: str = "auto",
    vram_gb: Optional[float] = None,
    mps_available: Optional[bool] = None,
    ram_gb: Optional[float] = None,
    free_vram_gb: Optional[float] = None,
) -> Dict[str, Any]:
    """Compute safe resident GPU, Host-RAM standby & CPU model budgets for CUDA / Apple Silicon / CPU."""
    from .accelerator import detect_unified_ram_gb

    m = (mode or "auto").strip().lower()
    host_ram = float(ram_gb if ram_gb is not None else detect_unified_ram_gb())
    ram_offload_mb = 8000 if host_ram >= 24.0 else (4500 if host_ram >= 14.0 else 0)
    ram_offload_cnt = 10 if host_ram >= 24.0 else (6 if host_ram >= 14.0 else 0)

    if m == "off":
        return {
            "mode": "off",
            "max_gpu_mb": 0,
            "max_gpu_models": 0,
            "max_cpu_mb": 0,
            "max_cpu_models": 0,
            "max_ram_offload_mb": 0,
            "max_ram_offload_models": 0,
        }
    if m == "aggressive":
        return {
            "mode": "aggressive",
            "max_gpu_mb": 6500,
            "max_gpu_models": 10,
            "max_cpu_mb": 2400,
            "max_cpu_models": 8,
            "max_ram_offload_mb": max(ram_offload_mb, 8000),
            "max_ram_offload_models": max(ram_offload_cnt, 10),
        }

    vg = float(vram_gb if vram_gb is not None else detect_gpu_vram_gb())
    live_free_vg = (
        float(free_vram_gb)
        if free_vram_gb is not None
        else (detect_gpu_free_vram_gb() if vram_gb is None else None)
    )
    if vg >= 10.0:
        return _apply_live_free_vram_guard(
            {
                "mode": "auto",
                "vram_gb": round(vg, 2),
                "max_gpu_mb": 4500,
                "max_gpu_models": 6,
                "max_cpu_mb": 1400,
                "max_cpu_models": 6,
                "max_ram_offload_mb": ram_offload_mb,
                "max_ram_offload_models": ram_offload_cnt,
            },
            live_free_vg,
        )
    if vg >= 6.0:
        return _apply_live_free_vram_guard(
            {
                "mode": "auto",
                "vram_gb": round(vg, 2),
                "max_gpu_mb": 2600,
                "max_gpu_models": 3,
                "max_cpu_mb": 1600,
                "max_cpu_models": 5,
                "max_ram_offload_mb": ram_offload_mb,
                "max_ram_offload_models": ram_offload_cnt,
            },
            live_free_vg,
        )

    # Apple Silicon MPS Unified Memory tier (active when no discrete CUDA VRAM is present)
    # Offloading MPS -> Host RAM saves zero unified memory on macOS, so keep max_ram_offload_mb=0
    # and cap resident pools tightly so 16GB/24GB Macs never bloat into disk swap.
    is_mps = (
        bool(mps_available)
        if mps_available is not None
        else (vram_gb is None and hasattr(torch.backends, "mps") and torch.backends.mps.is_available())
    )
    if is_mps:
        if host_ram >= 24.0:
            return {
                "mode": "auto",
                "vram_gb": round(host_ram, 1),
                "unified_mps": True,
                "max_gpu_mb": 2400,
                "max_gpu_models": 2,
                "max_cpu_mb": 900,
                "max_cpu_models": 2,
                "max_ram_offload_mb": 0,
                "max_ram_offload_models": 0,
            }
        if host_ram >= 15.0:
            return {
                "mode": "auto",
                "vram_gb": round(host_ram, 1),
                "unified_mps": True,
                "max_gpu_mb": 1800,
                "max_gpu_models": 2,
                "max_cpu_mb": 800,
                "max_cpu_models": 2,
                "max_ram_offload_mb": 0,
                "max_ram_offload_models": 0,
            }
        return {
            "mode": "auto",
            "vram_gb": round(host_ram, 1),
            "unified_mps": True,
            "max_gpu_mb": 1200,
            "max_gpu_models": 1,
            "max_cpu_mb": 600,
            "max_cpu_models": 2,
            "max_ram_offload_mb": 0,
            "max_ram_offload_models": 0,
        }

    return {
        "mode": "auto",
        "vram_gb": round(vg, 2),
        "max_gpu_mb": 0,
        "max_gpu_models": 0,
        "max_cpu_mb": 1600,
        "max_cpu_models": 5,
        "max_ram_offload_mb": ram_offload_mb,
        "max_ram_offload_models": ram_offload_cnt,
    }


class _CacheEntry:
    __slots__ = ("key", "model", "est_mb", "on_gpu", "gpu_device", "hits", "last_used", "in_use")

    def __init__(self, key: str, model: Any, est_mb: int, on_gpu: bool, gpu_device: str = "") -> None:
        self.key = key
        self.model = model
        self.est_mb = max(1, int(est_mb))
        self.on_gpu = bool(on_gpu)
        self.gpu_device = str(gpu_device or "")
        self.hits = 0
        self.last_used = time.monotonic()
        self.in_use = 0


class ModelResidentCache:
    """Two-tier LRU resident cache: Active GPU VRAM + Host RAM Hot Standby Pool (0.15s PCIe restore)."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._key_locks: Dict[str, threading.Lock] = {}
        self._entries: "OrderedDict[str, _CacheEntry]" = OrderedDict()
        self._ram_standby: "OrderedDict[str, _CacheEntry]" = OrderedDict()
        self._hits = 0
        self._ram_restores = 0
        self._misses = 0

    def _trim_ram_standby(self, max_ram_mb: int, max_ram_cnt: int) -> None:
        while self._ram_standby:
            cur_mb = sum(e.est_mb for e in self._ram_standby.values())
            if len(self._ram_standby) <= max_ram_cnt and cur_mb <= max_ram_mb:
                break
            _, oldest = self._ram_standby.popitem(last=False)
            try:
                del oldest.model
            except Exception:
                pass

    def _evict_pool_until(
        self,
        on_gpu: bool,
        max_mb: int,
        max_count: int,
        reserve_mb: int = 0,
        ram_offload_mb: int = 0,
        ram_offload_cnt: int = 0,
    ) -> None:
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
            # Never evict/move a model currently pinned by an active forward pass
            evict_candidates = [e for e in pool if int(getattr(e, "in_use", 0)) <= 0]
            if not evict_candidates:
                break
            oldest = evict_candidates[0]
            self._entries.pop(oldest.key, None)
            parked = False
            if on_gpu and ram_offload_mb > 0 and ram_offload_cnt > 0 and oldest.gpu_device:
                if _try_move_model_device(oldest.model, "cpu"):
                    oldest.on_gpu = False
                    self._ram_standby[oldest.key] = oldest
                    self._ram_standby.move_to_end(oldest.key)
                    self._trim_ram_standby(ram_offload_mb, ram_offload_cnt)
                    parked = True
            if not parked:
                try:
                    del oldest.model
                except Exception:
                    pass
            evicted = True
        if evicted:
            _clear_torch_cache()

    def _get_key_lock(self, cache_key: str) -> threading.Lock:
        with self._lock:
            kl = self._key_locks.get(cache_key)
            if kl is None:
                kl = threading.Lock()
                self._key_locks[cache_key] = kl
            return kl

    def _get_or_load_internal(
        self,
        cache_key: str,
        loader_fn: Callable[[], Any],
        est_mb: int = 400,
        on_gpu: bool = True,
        mode: str = "auto",
        gpu_device: str = "",
        pin_on_return: bool = False,
    ) -> Tuple[Any, bool, Optional[_CacheEntry]]:
        """Return `(model, retained_by_cache, pinned_entry)` atomically with single-flight loading."""
        budget = get_resident_budget(mode)
        if budget["mode"] == "off":
            return loader_fn(), False, None

        eff_gpu_dev = str(gpu_device or "")
        if on_gpu and not eff_gpu_dev:
            for tok in str(cache_key).split("|"):
                if tok.startswith("cuda") or tok == "mps":
                    eff_gpu_dev = tok
                    break

        max_mb = int(budget["max_gpu_mb"] if on_gpu else budget["max_cpu_mb"])
        max_cnt = int(budget["max_gpu_models"] if on_gpu else budget["max_cpu_models"])
        ram_mb = int(budget.get("max_ram_offload_mb", 0))
        ram_cnt = int(budget.get("max_ram_offload_models", 0))

        if max_mb <= 0 or max_cnt <= 0 or est_mb > max_mb:
            if on_gpu:
                self.evict_gpu_models(keep_in_ram=ram_mb > 0)
            return loader_fn(), False, None

        # Fast-path hit without acquiring per-key load lock
        with self._lock:
            ent = self._entries.get(cache_key)
            if ent is not None:
                self._entries.move_to_end(cache_key)
                ent.hits += 1
                ent.last_used = time.monotonic()
                if pin_on_return:
                    ent.in_use += 1
                self._hits += 1
                return ent.model, True, (ent if pin_on_return else None)

        # Single-flight per cache_key so concurrent misses never double-load VRAM or clobber in_use
        key_lock = self._get_key_lock(cache_key)
        with key_lock:
            with self._lock:
                ent = self._entries.get(cache_key)
                if ent is not None:
                    self._entries.move_to_end(cache_key)
                    ent.hits += 1
                    ent.last_used = time.monotonic()
                    if pin_on_return:
                        ent.in_use += 1
                    self._hits += 1
                    return ent.model, True, (ent if pin_on_return else None)

                standby = self._ram_standby.pop(cache_key, None)
                if standby is not None:
                    self._evict_pool_until(
                        on_gpu=on_gpu,
                        max_mb=max_mb,
                        max_count=max_cnt - 1,
                        reserve_mb=est_mb,
                        ram_offload_mb=ram_mb,
                        ram_offload_cnt=ram_cnt,
                    )
                    target_dev = eff_gpu_dev or standby.gpu_device or "cuda:0"
                    if _try_move_model_device(standby.model, target_dev):
                        standby.on_gpu = bool(on_gpu)
                        standby.gpu_device = target_dev
                        standby.hits += 1
                        standby.last_used = time.monotonic()
                        if pin_on_return:
                            standby.in_use += 1
                        self._entries[cache_key] = standby
                        self._hits += 1
                        self._ram_restores += 1
                        return standby.model, True, (standby if pin_on_return else None)
                    try:
                        del standby.model
                    except Exception:
                        pass

            if on_gpu and eff_gpu_dev.startswith("cuda"):
                live_free_vg = detect_gpu_free_vram_gb()
                if live_free_vg is not None and (live_free_vg * 1024.0) < float(est_mb + 900):
                    self.evict_gpu_models(keep_in_ram=ram_mb > 0)

            self._evict_pool_with_lock(
                on_gpu=on_gpu,
                max_mb=max_mb,
                max_count=max_cnt - 1,
                reserve_mb=est_mb,
                ram_offload_mb=ram_mb,
                ram_offload_cnt=ram_cnt,
            )
            try:
                model = loader_fn()
            except Exception as exc:
                if "out of memory" in str(exc).lower():
                    self.evict_gpu_models(keep_in_ram=False)
                    model = loader_fn()
                else:
                    raise

            with self._lock:
                self._evict_pool_until(
                    on_gpu=on_gpu,
                    max_mb=max_mb,
                    max_count=max_cnt - 1,
                    reserve_mb=est_mb,
                    ram_offload_mb=ram_mb,
                    ram_offload_cnt=ram_cnt,
                )
                entry = _CacheEntry(cache_key, model, est_mb=est_mb, on_gpu=on_gpu, gpu_device=eff_gpu_dev)
                if pin_on_return:
                    entry.in_use += 1
                self._entries[cache_key] = entry
                self._misses += 1
                return model, True, (entry if pin_on_return else None)

    @contextlib.contextmanager
    def acquire(
        self,
        cache_key: str,
        loader_fn: Callable[[], Any],
        est_mb: int = 400,
        on_gpu: bool = True,
        mode: str = "auto",
        gpu_device: str = "",
    ) -> Iterator[Any]:
        """Atomically get/load and pin model during execution, then unpin/release cleanly."""
        model, retained, pinned_entry = self._get_or_load_internal(
            cache_key,
            loader_fn,
            est_mb=est_mb,
            on_gpu=on_gpu,
            mode=mode,
            gpu_device=gpu_device,
            pin_on_return=True,
        )
        try:
            yield model
        finally:
            if pinned_entry is not None:
                with self._lock:
                    if pinned_entry.in_use > 0:
                        pinned_entry.in_use -= 1
            if not retained:
                try:
                    del model
                except Exception:
                    pass
                gc.collect()
                if on_gpu:
                    _clear_torch_cache()

    @contextlib.contextmanager
    def pin(self, cache_key: str) -> Iterator[None]:
        """Pin a resident model during active inference so concurrent eviction cannot offload or delete it."""
        with self._lock:
            ent = self._entries.get(cache_key)
            if ent is not None:
                ent.in_use += 1
        try:
            yield
        finally:
            if ent is not None:
                with self._lock:
                    if ent.in_use > 0:
                        ent.in_use -= 1

    def evict_gpu_models(self, keep_in_ram: bool = False) -> int:
        ram_mb = 0
        ram_cnt = 0
        if keep_in_ram:
            b = get_resident_budget("auto")
            ram_mb = int(b.get("max_ram_offload_mb", 0))
            ram_cnt = int(b.get("max_ram_offload_models", 0))
        with self._lock:
            gpu_keys = [k for k, e in self._entries.items() if e.on_gpu and int(getattr(e, "in_use", 0)) <= 0]
            for k in gpu_keys:
                ent = self._entries.pop(k, None)
                if ent is not None:
                    if keep_in_ram and ram_mb > 0 and ram_cnt > 0 and ent.gpu_device and _try_move_model_device(ent.model, "cpu"):
                        ent.on_gpu = False
                        self._ram_standby[k] = ent
                        self._ram_standby.move_to_end(k)
                        self._trim_ram_standby(ram_mb, ram_cnt)
                        continue
                    try:
                        del ent.model
                    except Exception:
                        pass
            if gpu_keys:
                _clear_torch_cache()
            return len(gpu_keys)

    def release_idle_gpu_models(self, keep_in_ram: bool = False) -> int:
        """Evict all unpinned GPU-resident models and clear CUDA/MPS allocators."""
        n_evicted = self.evict_gpu_models(keep_in_ram=keep_in_ram)
        _clear_torch_cache()
        return n_evicted

    def get_or_load(
        self,
        cache_key: str,
        loader_fn: Callable[[], Any],
        est_mb: int = 400,
        on_gpu: bool = True,
        mode: str = "auto",
        gpu_device: str = "",
    ) -> Tuple[Any, bool]:
        """Return `(model, retained_by_cache)` with automatic GPU <-> Host-RAM hot restore."""
        model, retained, _ = self._get_or_load_internal(
            cache_key,
            loader_fn,
            est_mb=est_mb,
            on_gpu=on_gpu,
            mode=mode,
            gpu_device=gpu_device,
            pin_on_return=False,
        )
        return model, retained

    def _evict_pool_with_lock(
        self,
        on_gpu: bool,
        max_mb: int,
        max_count: int,
        reserve_mb: int,
        ram_offload_mb: int = 0,
        ram_offload_cnt: int = 0,
    ) -> None:
        with self._lock:
            self._evict_pool_until(
                on_gpu=on_gpu,
                max_mb=max_mb,
                max_count=max_count,
                reserve_mb=reserve_mb,
                ram_offload_mb=ram_offload_mb,
                ram_offload_cnt=ram_offload_cnt,
            )

    def clear(self) -> int:
        with self._lock:
            n = len(self._entries) + len(self._ram_standby)
            for k in list(self._entries.keys()):
                ent = self._entries.pop(k)
                try:
                    del ent.model
                except Exception:
                    pass
            for k in list(self._ram_standby.keys()):
                ent = self._ram_standby.pop(k)
                try:
                    del ent.model
                except Exception:
                    pass
            # Prune idle per-key locks so dynamic keys cannot accumulate unboundedly
            for k in list(self._key_locks.keys()):
                lk = self._key_locks.get(k)
                if lk is not None and lk.acquire(blocking=False):
                    try:
                        self._key_locks.pop(k, None)
                    finally:
                        lk.release()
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
                "ram_standby_count": len(self._ram_standby),
                "ram_standby_est_mb": sum(e.est_mb for e in self._ram_standby.values()),
                "hits": self._hits,
                "ram_restores": self._ram_restores,
                "misses": self._misses,
                "keys": list(self._entries.keys()),
                "ram_standby_keys": list(self._ram_standby.keys()),
            }


_RESIDENT_CACHE = ModelResidentCache()


def get_model_cache() -> ModelResidentCache:
    """Return the process-wide singleton `ModelResidentCache`."""
    return _RESIDENT_CACHE


def get_or_load_model(
    cache_key: str,
    loader_fn: Callable[[], Any],
    est_mb: int = 400,
    on_gpu: bool = True,
    mode: str = "auto",
    gpu_device: str = "",
) -> Tuple[Any, bool]:
    """Convenience accessor around the singleton `ModelResidentCache`."""
    return _RESIDENT_CACHE.get_or_load(
        cache_key, loader_fn, est_mb=est_mb, on_gpu=on_gpu, mode=mode, gpu_device=gpu_device
    )


@contextlib.contextmanager
def pin_cached_model(cache_key: str) -> Iterator[None]:
    """Pin a cached model inside `_RESIDENT_CACHE` during forward execution."""
    with _RESIDENT_CACHE.pin(cache_key):
        yield


@contextlib.contextmanager
def acquire_cached_model(
    cache_key: str,
    loader_fn: Callable[[], Any],
    est_mb: int = 400,
    on_gpu: bool = True,
    mode: str = "auto",
    gpu_device: str = "",
) -> Iterator[Any]:
    """Atomically acquire, pin, and release a cached or ephemeral model."""
    with _RESIDENT_CACHE.acquire(
        cache_key, loader_fn, est_mb=est_mb, on_gpu=on_gpu, mode=mode, gpu_device=gpu_device
    ) as model:
        yield model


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
    precision_mode: str = "fast_fp16",
    device: str = "",
    code_version: str = "",
    audio48k_digest: Optional[str] = None,
    ui_language: Optional[str] = None,
    model_fingerprint: Optional[str] = None,
    extra_tag: Optional[str] = None,
) -> str:
    """Build deterministic content-addressed key for an engine result on a sample."""
    pk = str(plugin_key).strip().lower()
    vp = str(voip_profile or "none").strip().lower()
    pm = str(precision_mode or "fast_fp16").strip().lower()
    dev = str(device or "").strip().lower()
    if not code_version:
        try:
            from . import __version__ as _pkg_ver
        except Exception:
            _pkg_ver = "0"
        ver_tag = f"{CACHE_SCHEMA_VERSION}|{_pkg_ver}"
    else:
        ver_tag = f"{CACHE_SCHEMA_VERSION}|{code_version}"
    mf_tag = f"|mf={model_fingerprint}" if model_fingerprint else ""
    d48_tag = f"|d48={audio48k_digest}" if audio48k_digest else ""
    ex_tag = f"|ex={extra_tag}" if extra_tag else ""
    if pk in REFERENCE_FREE_PLUGINS:
        raw = f"{ver_tag}|{pk}|{audio_digest}|{vp}|pm={pm}|dev={dev}{d48_tag}{mf_tag}{ex_tag}"
    else:
        ui_tag = f"|ui={ui_language}" if ui_language else ""
        raw = (
            f"{ver_tag}|{pk}|{audio_digest}|{vp}|pm={pm}|dev={dev}{d48_tag}{mf_tag}{ui_tag}{ex_tag}"
            f"|lang={language}|wm={whisper_model}"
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

    def __init__(self, cache_file: Optional[Path] = None, max_entries: int = 4000) -> None:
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
            payload = json.dumps(dict(self._data), ensure_ascii=False)
            tmp_path: Optional[Path] = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    dir=self.cache_file.parent,
                    prefix=".eval_cache_",
                    suffix=".tmp",
                    delete=False,
                ) as tf:
                    tmp_path = Path(tf.name)
                    tf.write(payload)
                last_err: Optional[OSError] = None
                for attempt in range(4):
                    try:
                        os.replace(str(tmp_path), str(self.cache_file))
                        last_err = None
                        break
                    except PermissionError as exc:
                        last_err = exc
                        time.sleep(0.03 * (attempt + 1))
                if last_err is not None:
                    raise last_err
                tmp_path = None
            finally:
                if tmp_path is not None:
                    try:
                        tmp_path.unlink(missing_ok=True)
                    except OSError:
                        pass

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
