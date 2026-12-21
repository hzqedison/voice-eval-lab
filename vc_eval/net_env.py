"""Cross-platform local model cache routing (Windows + macOS), China mirror fallback, and dynamic cache inspection.

All N open-source engine plugins are strictly stored inside `<project_root>/models_cache/`
so the user's system drive (C: on Windows / ~/ on macOS) is never polluted and the entire
`models_cache/` folder can be copied offline between teammates.
"""

from __future__ import annotations

import contextlib
import os
import platform
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
MODELS_CACHE_DIR = ROOT_DIR / "models_cache"

_STATUS_CACHE: Optional[Tuple[float, List[Dict[str, Any]]]] = None
_STATUS_CACHE_TTL_SEC = 15.0
_STATUS_CACHE_LOCK = threading.Lock()
_HF_OFFLINE_LOCK = threading.RLock()
_HF_OFFLINE_DEPTH = 0
_HF_OFFLINE_SAVED: Optional[Tuple[Dict[str, Optional[str]], Any]] = None
_BENCHMARK_CACHE_TS: float = 0.0
_BENCHMARK_CACHE_MODE: str = ""
_BENCHMARK_TTL_SEC = 600.0


def invalidate_models_status_cache() -> None:
    """Clear the cached directory-size & readiness scan so next check reads disk freshly."""
    global _STATUS_CACHE
    with _STATUS_CACHE_LOCK:
        _STATUS_CACHE = None


def get_optimal_inference_profile(device: str = "cpu") -> Dict[str, int]:
    """Select memory-safe batch sizes and thread counts across low-VRAM CUDA, Apple MPS, and pure CPU."""
    cpu_cnt = os.cpu_count() or 4
    cpu_threads = max(2, min(8, cpu_cnt))
    decode_workers = max(1, min(4, cpu_cnt))
    dev = str(device or "cpu").lower()

    utmos_bs = 4
    hf_bs = 4
    try:
        import torch

        if dev.startswith("cuda") and torch.cuda.is_available():
            dev_idx = 0
            if ":" in dev:
                try:
                    dev_idx = int(dev.split(":", 1)[1])
                except ValueError:
                    dev_idx = 0
            vram_gb = float(torch.cuda.get_device_properties(dev_idx).total_memory) / (1024.0 ** 3)
            if vram_gb <= 5.0:
                utmos_bs, hf_bs = 4, 6
            elif vram_gb < 10.0:
                utmos_bs, hf_bs = 8, 12
            else:
                utmos_bs, hf_bs = 12, 16
        elif dev == "mps":
            utmos_bs, hf_bs = 4, 4
    except Exception:
        pass

    return {
        "utmos_batch_size": utmos_bs,
        "hf_batch_size": hf_bs,
        "cpu_threads": cpu_threads,
        "decode_workers": decode_workers,
    }


@contextlib.contextmanager
def local_hf_offline_guard(enabled: bool = True) -> Iterator[None]:
    """Thread-safe reference-counted HF/Transformers offline flags so cached models never trigger HTTP HEAD checks."""
    global _HF_OFFLINE_DEPTH, _HF_OFFLINE_SAVED
    if not enabled:
        yield
        return

    keys = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")
    with _HF_OFFLINE_LOCK:
        hf_consts = sys.modules.get("huggingface_hub.constants")
        if _HF_OFFLINE_DEPTH == 0:
            prev_env = {k: os.environ.get(k) for k in keys}
            prev_hf_const = getattr(hf_consts, "HF_HUB_OFFLINE", None) if hf_consts is not None else None
            _HF_OFFLINE_SAVED = (prev_env, prev_hf_const)
            os.environ["HF_HUB_OFFLINE"] = "1"
            os.environ["TRANSFORMERS_OFFLINE"] = "1"
            if hf_consts is not None and hasattr(hf_consts, "HF_HUB_OFFLINE"):
                hf_consts.HF_HUB_OFFLINE = True
        _HF_OFFLINE_DEPTH += 1
    try:
        yield
    finally:
        with _HF_OFFLINE_LOCK:
            _HF_OFFLINE_DEPTH = max(0, _HF_OFFLINE_DEPTH - 1)
            if _HF_OFFLINE_DEPTH == 0 and _HF_OFFLINE_SAVED is not None:
                prev_env, prev_hf_const = _HF_OFFLINE_SAVED
                _HF_OFFLINE_SAVED = None
                for k, val in prev_env.items():
                    if val is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = val
                hf_consts = sys.modules.get("huggingface_hub.constants")
                if hf_consts is not None and hasattr(hf_consts, "HF_HUB_OFFLINE"):
                    try:
                        prev_val = prev_env.get("HF_HUB_OFFLINE")
                        if prev_hf_const is not None and prev_val is not None:
                            hf_consts.HF_HUB_OFFLINE = prev_hf_const
                        else:
                            hf_consts.HF_HUB_OFFLINE = str(prev_val or "").strip().lower() in ("1", "true", "yes", "on")
                    except Exception:
                        pass
                tf_hub = sys.modules.get("transformers.utils.hub")
                if tf_hub is not None and hasattr(tf_hub, "_is_offline_mode"):
                    try:
                        prev_tf = prev_env.get("TRANSFORMERS_OFFLINE") or prev_env.get("HF_HUB_OFFLINE")
                        tf_hub._is_offline_mode = str(prev_tf or "").strip().lower() in ("1", "true", "yes", "on")
                    except Exception:
                        pass


def configure_local_model_cache() -> Path:
    """Force HuggingFace, ModelScope, Torch Hub, and Timm caches into `<project_root>/models_cache/`."""
    hf_dir = MODELS_CACHE_DIR / "huggingface"
    hf_hub = hf_dir / "hub"
    ms_dir = MODELS_CACHE_DIR / "modelscope"
    torch_dir = MODELS_CACHE_DIR / "torch"
    dns_dir = MODELS_CACHE_DIR / "dnsmos"
    dns_pro_dir = MODELS_CACHE_DIR / "dnsmos_pro"
    nisqa_dir = MODELS_CACHE_DIR / "nisqa"
    singmos_dir = MODELS_CACHE_DIR / "singmos"

    for d in (hf_hub, ms_dir, torch_dir, dns_dir, dns_pro_dir, nisqa_dir, singmos_dir):
        d.mkdir(parents=True, exist_ok=True)

    os.environ["HF_HOME"] = str(hf_dir)
    os.environ["HUGGINGFACE_HUB_CACHE"] = str(hf_hub)
    os.environ["TRANSFORMERS_CACHE"] = str(hf_hub)
    os.environ["MODELSCOPE_CACHE"] = str(ms_dir)
    os.environ["TORCH_HOME"] = str(torch_dir)
    os.environ["TIMM_CACHE_DIR"] = str(hf_hub)
    return MODELS_CACHE_DIR


def open_in_file_manager(path: str | Path) -> bool:
    """Cross-platform helper to open a file or directory in Explorer (Win) / Finder (macOS) / xdg-open (Linux)."""
    p = Path(path).expanduser()
    if not p.exists():
        if p.suffix:
            return False
        try:
            p.mkdir(parents=True, exist_ok=True)
        except OSError:
            return False
    try:
        target = str(p.resolve())
        if sys.platform == "win32":
            os.startfile(target)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", target], start_new_session=True)
        else:
            subprocess.Popen(["xdg-open", target], start_new_session=True)
        return True
    except Exception:
        return False


def get_dnsmos_weight_path() -> Path:
    primary = MODELS_CACHE_DIR / "dnsmos" / "sig_bak_ovr.onnx"
    if primary.exists():
        return primary
    legacy = ROOT_DIR / "weights" / "dnsmos" / "sig_bak_ovr.onnx"
    return legacy if legacy.exists() else primary


def get_nisqa_weight_path(filename: str = "nisqa.tar") -> Path:
    primary = MODELS_CACHE_DIR / "nisqa" / filename
    if primary.exists():
        return primary
    if filename != "nisqa_tts.tar":
        legacy = ROOT_DIR / "vendor" / "NISQA" / "weights" / filename
        if legacy.exists():
            return legacy
    return primary


def get_singmos_weight_path(filename: str = "singmos_pro.pth") -> Path:
    primary = MODELS_CACHE_DIR / "singmos" / filename
    return primary


def get_dnsmos_pro_weight_path(filename: str = "model_best.pt") -> Path:
    primary = MODELS_CACHE_DIR / "dnsmos_pro" / filename
    return primary


def resolve_local_modelscope_dir(repo_id: str, weight_file: str) -> str | None:
    """Return local cached ModelScope snapshot dir inside `models_cache/` for 0-network instant load."""
    configure_local_model_cache()
    ms_models = MODELS_CACHE_DIR / "modelscope" / "models"
    if not ms_models.exists():
        return None
    slug = repo_id.replace("/", "--")
    candidates = [
        ms_models / slug / "snapshots" / "master",
        ms_models / repo_id,
    ]
    for base in candidates:
        if base.is_dir() and (base / weight_file).is_file():
            return str(base)
    slug_dir = ms_models / slug / "snapshots"
    if slug_dir.is_dir():
        for snap in sorted(slug_dir.iterdir()):
            if snap.is_dir() and (snap / weight_file).is_file():
                return str(snap)
    return None


HF_MIRROR_ENDPOINT = "https://hf-mirror.com"

_ORIG_GETPROXIES = urllib.request.getproxies
_BYPASSED_DEAD_PROXIES: List[str] = []
_SYNTHETIC_NO_PROXY = False
_MANAGED_DISABLE_XET = False
LAST_ENDPOINT_BENCHMARK: Dict[str, Any] = {}


def _close_hf_hub_session() -> None:
    """Close any cached huggingface_hub httpx2.Client so updated endpoint/proxy settings apply live."""
    hhttp = sys.modules.get("huggingface_hub.utils._http")
    if hhttp is not None and hasattr(hhttp, "close_session"):
        try:
            hhttp.close_session()
        except Exception:
            pass


def _sync_hf_hub_endpoint(endpoint: str | None) -> None:
    """Update runtime huggingface_hub constants when already imported and guard against XET mirror bypass."""
    global _MANAGED_DISABLE_XET
    eff = endpoint or "https://huggingface.co"
    is_mirror = not eff.rstrip("/").endswith("huggingface.co")
    hf_consts = sys.modules.get("huggingface_hub.constants")

    if is_mirror:
        os.environ["HF_HUB_DISABLE_XET"] = "1"
        _MANAGED_DISABLE_XET = True
        if hf_consts is not None and hasattr(hf_consts, "HF_HUB_DISABLE_XET"):
            try:
                setattr(hf_consts, "HF_HUB_DISABLE_XET", True)
            except Exception:
                pass
    else:
        if _MANAGED_DISABLE_XET:
            os.environ.pop("HF_HUB_DISABLE_XET", None)
            _MANAGED_DISABLE_XET = False
            if hf_consts is not None and hasattr(hf_consts, "HF_HUB_DISABLE_XET"):
                try:
                    setattr(hf_consts, "HF_HUB_DISABLE_XET", False)
                except Exception:
                    pass

    if hf_consts is not None and hasattr(hf_consts, "ENDPOINT"):
        try:
            setattr(hf_consts, "ENDPOINT", eff)
        except Exception:
            pass
    _close_hf_hub_session()


def _parse_local_proxy_host_port(proxy_url: str) -> Tuple[str, int] | None:
    raw = str(proxy_url or "").strip()
    if not raw:
        return None
    if "://" not in raw:
        raw = f"http://{raw}"
    try:
        parsed = urllib.parse.urlparse(raw)
        host = (parsed.hostname or "").strip().lower()
        if host not in {"127.0.0.1", "localhost", "::1", "0.0.0.0"}:
            return None
        probe_host = "127.0.0.1" if host in {"0.0.0.0", "localhost"} else host
        port = parsed.port or (1080 if "socks" in (parsed.scheme or "") else 80)
        return probe_host, int(port)
    except Exception:
        return None


def _is_tcp_port_open(host: str, port: int, timeout: float = 0.35) -> bool:
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def _patch_proxy_getters(disable: bool) -> None:
    global _ORIG_GETPROXIES
    fn = (lambda: {}) if disable else _ORIG_GETPROXIES
    urllib.request.getproxies = fn
    urllib.request.install_opener(urllib.request.build_opener(urllib.request.ProxyHandler({})) if disable else None)
    for mod_name in ("requests.utils", "httpx._utils", "httpx2._utils"):
        mod = sys.modules.get(mod_name)
        if mod is not None and hasattr(mod, "getproxies"):
            try:
                setattr(mod, "getproxies", fn)
            except Exception:
                pass


def sanitize_dead_local_proxies() -> str:
    """Detect closed local loopback proxies (e.g. leftover 127.0.0.1:7890) and bypass them across all stacks.

    Restores normal proxy resolution automatically if the caller later re-opens their proxy or clears env vars.
    """
    global _BYPASSED_DEAD_PROXIES, _SYNTHETIC_NO_PROXY

    proxy_keys = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")
    dead_targets: List[str] = []
    dead_env_keys: List[str] = []

    for k in proxy_keys:
        val = os.environ.get(k)
        hp = _parse_local_proxy_host_port(val or "")
        if hp and not _is_tcp_port_open(hp[0], hp[1]):
            dead_env_keys.append(k)
            tag = f"{hp[0]}:{hp[1]}"
            if tag not in dead_targets:
                dead_targets.append(tag)

    try:
        sys_proxies = _ORIG_GETPROXIES() or {}
    except Exception:
        sys_proxies = {}
    for scheme, val in sys_proxies.items():
        if str(scheme).lower() == "no":
            continue
        hp = _parse_local_proxy_host_port(str(val or ""))
        if hp and not _is_tcp_port_open(hp[0], hp[1]):
            tag = f"{hp[0]}:{hp[1]}"
            if tag not in dead_targets:
                dead_targets.append(tag)

    if dead_targets:
        for k in dead_env_keys:
            os.environ.pop(k, None)
        if not os.environ.get("NO_PROXY") or os.environ.get("NO_PROXY") == "*":
            os.environ["NO_PROXY"] = "*"
            os.environ["no_proxy"] = "*"
            _SYNTHETIC_NO_PROXY = True
        _patch_proxy_getters(disable=True)
        _close_hf_hub_session()
        _BYPASSED_DEAD_PROXIES = list(dead_targets)
        return f"已自动绕过失效本机代理 {', '.join(dead_targets)}（直连/国内镜像已恢复）"

    # If dead proxies were previously bypassed and are now gone/alive, restore clean defaults
    if _BYPASSED_DEAD_PROXIES:
        _BYPASSED_DEAD_PROXIES = []
        _patch_proxy_getters(disable=False)
        if _SYNTHETIC_NO_PROXY:
            os.environ.pop("NO_PROXY", None)
            os.environ.pop("no_proxy", None)
            _SYNTHETIC_NO_PROXY = False
        _close_hf_hub_session()
    return ""


def check_models_cache_writable() -> tuple[bool, str]:
    """Verify `<project_root>/models_cache/` is writable before starting downloads."""
    try:
        configure_local_model_cache()
        probe = MODELS_CACHE_DIR / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True, ""
    except Exception as exc:
        if sys.platform == "darwin":
            hint = (
                f"模型缓存目录不可写：{MODELS_CACHE_DIR}\n"
                f"原因：{exc}\n\n"
                "解决办法（任选其一）：\n"
                "1) 将整个 Voice Eval Lab 文件夹从 /Applications 移到 ~/Documents/ 或桌面；\n"
                f"2) 或在终端执行授权：sudo chown -R $(whoami) \"{ROOT_DIR}\""
            )
        else:
            hint = f"模型缓存目录不可写：{MODELS_CACHE_DIR}\n原因：{exc}\n请检查文件夹读写权限或更换存放路径。"
        return False, hint


def _probe_url(url: str, timeout: float = 3.0) -> bool:
    try:
        req = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 400
    except Exception:
        return False


def _probe_stream_speed(url: str, max_bytes: int = 131072, timeout: float = 4.0) -> Dict[str, Any]:
    """Probe real payload throughput (not just API HEAD) via a short byte-range stream."""
    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "voice-eval-lab/0.14",
                "Range": f"bytes=0-{max_bytes - 1}",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            t_first = time.perf_counter()
            ttfb_ms = round((t_first - t0) * 1000.0, 1)
            chunks: List[bytes] = []
            read_total = 0
            while read_total < max_bytes:
                buf = resp.read(min(32768, max_bytes - read_total))
                if not buf:
                    break
                chunks.append(buf)
                read_total += len(buf)
            elapsed_s = max(time.perf_counter() - t0, 0.01)
            kbps = round((read_total / 1024.0) / elapsed_s, 1) if read_total > 0 else 0.0
            return {
                "ok": 200 <= getattr(resp, "status", 200) < 400 and read_total > 0,
                "ttfb_ms": ttfb_ms,
                "elapsed_ms": round(elapsed_s * 1000.0, 1),
                "bytes_read": read_total,
                "kbps": kbps,
                "error": "",
            }
    except Exception as exc:
        return {
            "ok": False,
            "ttfb_ms": -1.0,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "bytes_read": 0,
            "kbps": 0.0,
            "error": str(exc)[:180],
        }


def benchmark_hf_endpoints(timeout: float = 4.0) -> Dict[str, Any]:
    """Concurrently benchmark HF official vs hf-mirror.com payload throughput."""
    global LAST_ENDPOINT_BENCHMARK
    probe_rel = "openai/whisper-small/resolve/main/vocab.json"
    official_url = f"https://huggingface.co/{probe_rel}"
    mirror_url = f"{HF_MIRROR_ENDPOINT}/{probe_rel}"

    with ThreadPoolExecutor(max_workers=2) as ex:
        fut_off = ex.submit(_probe_stream_speed, official_url, 131072, timeout)
        fut_mir = ex.submit(_probe_stream_speed, mirror_url, 131072, timeout)
        off_res = fut_off.result()
        mir_res = fut_mir.result()

    if mir_res["ok"] and (
        not off_res["ok"]
        or off_res["kbps"] < 250.0
        or mir_res["kbps"] >= off_res["kbps"] * 1.15
    ):
        rec = "mirror"
    elif off_res["ok"]:
        rec = "official"
    else:
        rec = "mirror"

    res = {
        "official": off_res,
        "mirror": mir_res,
        "recommended": rec,
    }
    LAST_ENDPOINT_BENCHMARK = res
    return res


def configure_hf_mirror(mode: str = "auto") -> str:
    global _BENCHMARK_CACHE_TS, _BENCHMARK_CACHE_MODE
    sanitize_dead_local_proxies()
    if mode == "mirror":
        _BENCHMARK_CACHE_TS = 0.0
        _BENCHMARK_CACHE_MODE = "mirror"
        os.environ["HF_ENDPOINT"] = HF_MIRROR_ENDPOINT
        _sync_hf_hub_endpoint(HF_MIRROR_ENDPOINT)
        return f"{HF_MIRROR_ENDPOINT}（手动指定国内镜像 · 已禁用 XET 直连绕行）"
    if mode == "official":
        _BENCHMARK_CACHE_TS = 0.0
        _BENCHMARK_CACHE_MODE = "official"
        os.environ.pop("HF_ENDPOINT", None)
        _sync_hf_hub_endpoint(None)
        return "https://huggingface.co（直连官方）"

    env_ep = os.environ.get("HF_ENDPOINT")
    if env_ep:
        _sync_hf_hub_endpoint(env_ep)
        return f"{env_ep}（环境变量已配置）"

    now = time.monotonic()
    if (
        LAST_ENDPOINT_BENCHMARK is not None
        and _BENCHMARK_CACHE_MODE == "auto"
        and (now - _BENCHMARK_CACHE_TS) < _BENCHMARK_TTL_SEC
    ):
        bench = LAST_ENDPOINT_BENCHMARK
    else:
        bench = benchmark_hf_endpoints(timeout=4.0)
        _BENCHMARK_CACHE_TS = now
        _BENCHMARK_CACHE_MODE = "auto"

    off_k = float(bench["official"]["kbps"])
    mir_k = float(bench["mirror"]["kbps"])
    if bench["recommended"] == "official":
        os.environ.pop("HF_ENDPOINT", None)
        _sync_hf_hub_endpoint(None)
        return f"https://huggingface.co（实测直连更快：{off_k:.0f} KB/s）"
    os.environ["HF_ENDPOINT"] = HF_MIRROR_ENDPOINT
    _sync_hf_hub_endpoint(HF_MIRROR_ENDPOINT)
    return f"{HF_MIRROR_ENDPOINT}（实测镜像优选：{mir_k:.0f} vs 官方 {off_k:.0f} KB/s · 已禁用 XET 直连绕行）"


def _dir_size_mb(path: Path | None) -> float:
    if path is None or not path.exists():
        return 0.0
    if path.is_file():
        return round(path.stat().st_size / (1024 * 1024), 1)
    total = 0
    seen_real: set = set()
    for f in path.rglob("*"):
        if f.is_file() and ".locks" not in f.parts:
            try:
                rp = f.resolve()
            except OSError:
                rp = f
            if rp in seen_real:
                continue
            seen_real.add(rp)
            try:
                total += rp.stat().st_size
            except OSError:
                pass
    return round(total / (1024 * 1024), 1)


def _find_first(base: Path, pattern: str) -> Path | None:
    if not base.exists():
        return None
    matches = [p for p in sorted(base.rglob(pattern)) if ".locks" not in p.parts]
    return matches[0] if matches else None


def inspect_models_status(force_refresh: bool = False) -> List[Dict[str, Any]]:
    """Dynamically inspect readiness of ALL registered engine plugins inside `<project_root>/models_cache/`."""
    global _STATUS_CACHE
    now = time.monotonic()
    if not force_refresh:
        with _STATUS_CACHE_LOCK:
            if _STATUS_CACHE is not None and (now - _STATUS_CACHE[0]) < _STATUS_CACHE_TTL_SEC:
                return [dict(item) for item in _STATUS_CACHE[1]]

    from .engines import get_all_plugins

    configure_local_model_cache()
    hf_hub = MODELS_CACHE_DIR / "huggingface" / "hub"
    ms_dir = MODELS_CACHE_DIR / "modelscope"
    torch_dir = MODELS_CACHE_DIR / "torch"

    out: List[Dict[str, Any]] = []
    for plugin in get_all_plugins():
        spec = plugin.spec
        cs = spec.cache_spec
        stype = spec.source_type
        ready = False
        target_path: Path | None = None
        fallback_path: Path = MODELS_CACHE_DIR

        if stype == "huggingface":
            fallback_path = hf_hub
            d = _find_first(hf_hub, cs.get("hf_dir_name", "")) if cs.get("hf_dir_name") else None
            target_path = d
            if d is not None:
                g1 = cs.get("glob", "*")
                g2 = cs.get("alt_glob")
                has_main = any(f.is_file() and f.stat().st_size > 0 for f in d.rglob(g1)) or (
                    bool(g2) and any(f.is_file() and f.stat().st_size > 0 for f in d.rglob(g2))
                )
                if has_main and spec.key == "utmos":
                    sub_ok = True
                    for sub_dir in ("models--facebook--wav2vec2-base", "models--timm--tf_efficientnetv2_s.in21k_ft_in1k"):
                        sd = _find_first(hf_hub, sub_dir)
                        if sd is None or not any(
                            f.is_file() and f.stat().st_size > 0
                            for f in sd.rglob("*")
                            if f.suffix in (".safetensors", ".bin")
                        ):
                            sub_ok = False
                            break
                    ready = sub_ok
                elif has_main and spec.key == "voicejudge":
                    has_ssl_cfg = any(f.is_file() and f.stat().st_size > 0 for f in d.rglob("config.json"))
                    sub_ok = has_ssl_cfg
                    for sub_dir in cs.get("sub_hf_dirs", []):
                        sd = _find_first(hf_hub, sub_dir)
                        has_pt = sd is not None and any(f.is_file() and f.stat().st_size > 0 for f in sd.rglob("model.pt"))
                        has_cfg = sd is not None and any(f.is_file() and f.stat().st_size > 0 for f in sd.rglob("config.json"))
                        if not (has_pt and has_cfg):
                            sub_ok = False
                            break
                    ready = sub_ok
                else:
                    ready = has_main
        elif stype == "modelscope":
            fallback_path = ms_dir
            d = _find_first(ms_dir, cs.get("ms_glob", "")) if cs.get("ms_glob") else None
            target_path = d
            if d is not None:
                ready = any(f.is_file() and f.stat().st_size > 0 for f in d.rglob(cs.get("glob", "*")))
        elif stype == "github_file":
            lk = cs.get("local_kind")
            if lk == "dnsmos":
                w = get_dnsmos_weight_path()
                min_bytes = 10_000
            elif lk == "singmos":
                w = get_singmos_weight_path(cs.get("filename", "singmos_pro.pth"))
                min_bytes = 10_000_000
            elif lk == "dnsmos_pro":
                w = get_dnsmos_pro_weight_path(cs.get("filename", "model_best.pt"))
                min_bytes = 100_000
            else:
                w = get_nisqa_weight_path(spec_file := cs.get("filename", "nisqa.tar"))
                min_bytes = 10_000
            target_path = w
            fallback_path = w
            ready = w.exists() and w.stat().st_size > min_bytes
        elif stype == "builtin":
            pkg_name = str(cs.get("package", "") or "").strip()
            if pkg_name:
                try:
                    import importlib.util

                    ready = importlib.util.find_spec(pkg_name) is not None
                except Exception:
                    ready = False
            else:
                ready = True
            target_path = None
            fallback_path = MODELS_CACHE_DIR
        elif stype == "torchaudio":
            fallback_path = torch_dir
            w = _find_first(torch_dir, cs.get("glob", "*.pth"))
            if w is None and cs.get("alt_glob"):
                w = _find_first(torch_dir, cs["alt_glob"])
            target_path = w
            ready = w is not None and w.exists()

        size_mb = 0.0 if stype == "builtin" else _dir_size_mb(target_path)
        if spec.key == "voicejudge" and stype == "huggingface":
            for sub_dir in cs.get("sub_hf_dirs", []):
                sd = _find_first(hf_hub, sub_dir)
                if sd is not None:
                    size_mb = round(size_mb + _dir_size_mb(sd), 1)
        out.append({
            "key": spec.key,
            "name": spec.name,
            "source": spec.source_label or spec.upstream_repo,
            "language_badge": spec.language_badge,
            "ready": bool(ready),
            "size_mb": size_mb,
            "path": "built-in DSP" if stype == "builtin" else str(target_path or fallback_path),
        })
    with _STATUS_CACHE_LOCK:
        _STATUS_CACHE = (time.monotonic(), [dict(item) for item in out])
    return out


def get_hardware_summary() -> Dict[str, Any]:
    import torch

    from .accelerator import detect_accelerators

    acc = detect_accelerators()
    cuda_ok = bool(acc["cuda_available"])
    mps_ok = bool(acc["mps_available"])
    vram_gb = float(acc["vram_gb"])
    onnx_lbl = str(acc.get("onnx_label") or "")
    npu_lbl = str(acc.get("npu_label") or "")

    if cuda_ok:
        gpu = str(acc["cuda_name"])
        extras = [f"{vram_gb} GB CUDA"]
        if acc.get("cuda_fp16_ok"):
            extras.append("FP16")
        if onnx_lbl and acc.get("onnx_accelerator") != "cpu":
            extras.append(f"ONNX: {onnx_lbl}")
        if npu_lbl:
            extras.append(f"NPU: {npu_lbl}")
        accel = f"{gpu} ({' · '.join(extras)})"
    elif mps_ok:
        ram_gb = float(acc.get("ram_gb") or 0.0)
        extras = [f"MPS {ram_gb:.0f} GB Unified"]
        if onnx_lbl and acc.get("onnx_accelerator") != "cpu":
            extras.append(f"NPU: {onnx_lbl}")
        elif npu_lbl:
            extras.append(f"NPU: {npu_lbl}")
        gpu = f"Apple Silicon ({platform.machine()})"
        accel = f"{gpu} ({' · '.join(extras)})"
    else:
        gpu = f"CPU ({os.cpu_count() or 4}T)"
        if onnx_lbl and acc.get("onnx_accelerator") != "cpu":
            accel = f"{gpu} + ONNX: {onnx_lbl}"
        else:
            from .i18n import get_ui_language
            ui_l = str(get_ui_language() or "en").lower()
            if ui_l.startswith("zh"):
                accel = "CPU 推理（未检测到 CUDA/MPS/NPU 加速）"
            elif ui_l.startswith("ja"):
                accel = "CPU 推論 (CUDA/MPS/NPU 未検出)"
            elif ui_l.startswith("ko"):
                accel = "CPU 추론 (CUDA/MPS/NPU 미감지)"
            else:
                accel = "CPU Inference (No CUDA/MPS/NPU detected)"

    os_label = f"macOS {platform.mac_ver()[0]}" if sys.platform == "darwin" else f"{platform.system()} {platform.release()}"
    ep_label = os.environ.get("HF_ENDPOINT", "https://huggingface.co (default)")
    if _BYPASSED_DEAD_PROXIES:
        ep_label += f" · 已绕过失效代理 {','.join(_BYPASSED_DEAD_PROXIES)}"
    return {
        "os": os_label,
        "python": sys.version.split()[0],
        "torch": torch.__version__,
        "cuda_available": cuda_ok,
        "mps_available": mps_ok,
        "has_npu": bool(acc.get("has_npu")),
        "npu_label": npu_lbl,
        "onnx_accelerator": str(acc.get("onnx_accelerator") or "cpu"),
        "onnx_label": onnx_lbl,
        "summary_badge": str(acc.get("summary_badge") or accel),
        "gpu": gpu,
        "accel_label": accel,
        "vram_gb": vram_gb,
        "cache_root": str(MODELS_CACHE_DIR),
        "hf_endpoint": ep_label,
    }
