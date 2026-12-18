"""Cross-platform heterogeneous hardware acceleration router (Windows CUDA/DirectML/NPU + macOS MPS/ANE).

Unifies hardware discovery, ONNX Runtime Execution Provider routing, PyTorch AMP mixed precision,
and safe automatic fallback across:
  - Windows NVIDIA / AMD / Intel GPUs & NPUs: CUDA Tensor Core (FP16/BF16/TF32), DirectML
    (`DmlExecutionProvider`), Intel OpenVINO (`OpenVINOExecutionProvider` for AI Boost NPU / iGPU),
    and Qualcomm Hexagon (`QNNExecutionProvider`).
  - macOS Apple Silicon (M1-M4): Metal GPU (`mps` with `PYTORCH_ENABLE_MPS_FALLBACK=1` + Unified
    Memory caching) and Apple Neural Engine NPU (`CoreMLExecutionProvider` with `MLComputeUnits=ALL`).
  - Pure CPU fallback: guarantees zero crashes when optional hardware providers are absent or when
    the user selects `strict_fp32` reproducible scientific mode.
"""

from __future__ import annotations

import contextlib
import importlib.metadata
import os
import platform
import re
import sys
import threading
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

import torch

PRECISION_FAST = "fast_fp16"
PRECISION_STRICT = "strict_fp32"

_ACCEL_CACHE_LOCK = threading.Lock()
_ACCEL_CACHE: Optional[Dict[str, Any]] = None
_QWEN3_ASR_SUPPORTED: Optional[bool] = None
_DML_EXEC_LOCK = threading.RLock()
_TORCH_LOAD_GUARD_LOCK = threading.RLock()
_TORCH_LOAD_GUARD_DEPTH = 0
_TORCH_LOAD_ORIG: Any = None


class _LockedOnnxSession:
    """Thread-safe wrapper serializing DirectML ONNX Runtime heap calls across threads."""

    def __init__(self, session: Any, lock: threading.RLock) -> None:
        self._sess = session
        self._lock = lock

    def run(self, *args, **kwargs):
        with self._lock:
            return self._sess.run(*args, **kwargs)

    def get_inputs(self):
        with self._lock:
            return self._sess.get_inputs()

    def get_outputs(self):
        with self._lock:
            return self._sess.get_outputs()

    def get_providers(self):
        with self._lock:
            return self._sess.get_providers()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._sess, name)


@contextlib.contextmanager
def unsafe_torch_load_guard() -> Iterator[None]:
    """Process-wide reentrant guard allowing legacy weights_only=False checkpoints cleanly."""
    global _TORCH_LOAD_GUARD_DEPTH, _TORCH_LOAD_ORIG
    with _TORCH_LOAD_GUARD_LOCK:
        if _TORCH_LOAD_GUARD_DEPTH == 0:
            _TORCH_LOAD_ORIG = torch.load

            def _patched_load(*p_args, **p_kwargs):
                p_kwargs.setdefault("weights_only", False)
                return _TORCH_LOAD_ORIG(*p_args, **p_kwargs)

            torch.load = _patched_load
        _TORCH_LOAD_GUARD_DEPTH += 1
    try:
        yield
    finally:
        with _TORCH_LOAD_GUARD_LOCK:
            _TORCH_LOAD_GUARD_DEPTH = max(0, _TORCH_LOAD_GUARD_DEPTH - 1)
            if _TORCH_LOAD_GUARD_DEPTH == 0 and _TORCH_LOAD_ORIG is not None:
                torch.load = _TORCH_LOAD_ORIG
                _TORCH_LOAD_ORIG = None


def configure_macos_mps_env() -> None:
    """Enable safe CPU fallback and bounded MPS memory watermarks on Apple Silicon."""
    if sys.platform == "darwin":
        os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
        os.environ.setdefault("PYTORCH_MPS_HIGH_WATERMARK_RATIO", "0.7")
        os.environ.setdefault("PYTORCH_MPS_LOW_WATERMARK_RATIO", "0.5")


configure_macos_mps_env()


def normalize_precision_mode(mode: Optional[str]) -> str:
    raw = str(mode or PRECISION_FAST).strip().lower()
    if raw in ("strict", "fp32", "strict_fp32", "deterministic"):
        return PRECISION_STRICT
    return PRECISION_FAST


def get_precision_mode(cfg: Optional[dict] = None) -> str:
    if not isinstance(cfg, dict):
        return PRECISION_FAST
    return normalize_precision_mode((cfg.get("runtime") or {}).get("precision_mode", PRECISION_FAST))


def get_precision_mode_from_ctx(ctx: Any) -> str:
    return get_precision_mode(getattr(ctx, "cfg", None))


def detect_unified_ram_gb() -> float:
    """Detect total host/unified RAM in GB safely across macOS, Windows, and Linux."""
    try:
        import psutil

        return round(float(psutil.virtual_memory().total) / (1024.0 ** 3), 1)
    except Exception:
        pass
    try:
        if hasattr(os, "sysconf"):
            pages = os.sysconf("SC_PHYS_PAGES")
            page_size = os.sysconf("SC_PAGE_SIZE")
            if pages > 0 and page_size > 0:
                return round(float(pages * page_size) / (1024.0 ** 3), 1)
    except Exception:
        pass
    return 16.0


def is_intel_mac() -> bool:
    """Return True when running on Intel x86_64 macOS."""
    return sys.platform == "darwin" and platform.machine().lower() == "x86_64"


def _parse_version_tuple(raw: str) -> Tuple[int, ...]:
    base = str(raw or "").split("+", 1)[0]
    nums = re.findall(r"\d+", base)[:3]
    return tuple(int(n) for n in nums)


def is_qwen3_asr_supported(force_refresh: bool = False) -> bool:
    """Return True when Qwen3-ASR (torch>=2.6 & transformers>=5.27 & non-Intel Mac) is supported."""
    global _QWEN3_ASR_SUPPORTED
    if not force_refresh:
        with _ACCEL_CACHE_LOCK:
            if _QWEN3_ASR_SUPPORTED is not None:
                return bool(_QWEN3_ASR_SUPPORTED)

    supported = True
    if is_intel_mac():
        supported = False
    else:
        torch_ver = _parse_version_tuple(getattr(torch, "__version__", ""))
        if torch_ver and torch_ver < (2, 6):
            supported = False
        else:
            try:
                tf_ver_str = importlib.metadata.version("transformers")
                tf_ver = _parse_version_tuple(tf_ver_str)
                if not tf_ver or tf_ver < (5, 27):
                    supported = False
            except importlib.metadata.PackageNotFoundError:
                supported = False
            except Exception:
                supported = False

    with _ACCEL_CACHE_LOCK:
        _QWEN3_ASR_SUPPORTED = supported
    return supported


def resolve_torch_device(device: str, allow_mps: bool = True) -> str:
    """Resolve requested device cleanly against live CUDA / Apple MPS / CPU availability."""
    dev = str(device or "cpu").strip().lower()
    eff_allow_mps = bool(allow_mps) and not is_intel_mac()
    if dev == "auto":
        if torch.cuda.is_available():
            return "cuda:0"
        if eff_allow_mps and hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            configure_macos_mps_env()
            return "mps"
        return "cpu"
    if dev.startswith("cuda") and torch.cuda.is_available():
        return dev
    if dev == "mps" and eff_allow_mps and hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        configure_macos_mps_env()
        return "mps"
    return "cpu"


def _probe_openvino_devices() -> List[str]:
    try:
        import openvino as ov  # type: ignore

        return [str(d).upper() for d in ov.Core().available_devices]
    except Exception:
        return []


def detect_accelerators(force_refresh: bool = False) -> Dict[str, Any]:
    """Probe all PyTorch GPU, ONNX GPU/NPU, and Apple Silicon ANE accelerators once and cache."""
    global _ACCEL_CACHE
    if not force_refresh:
        with _ACCEL_CACHE_LOCK:
            if _ACCEL_CACHE is not None:
                return dict(_ACCEL_CACHE)

    configure_macos_mps_env()
    is_mac = sys.platform == "darwin"
    intel_mac = is_intel_mac()
    is_arm_mac = is_mac and platform.machine().lower() in ("arm64", "aarch64")
    qwen3_ok = is_qwen3_asr_supported(force_refresh=force_refresh)
    ram_gb = detect_unified_ram_gb()

    cuda_ok = bool(torch.cuda.is_available())
    cuda_name = ""
    vram_gb = 0.0
    cuda_cc = (0, 0)
    cuda_fp16_ok = False
    cuda_bf16_ok = False
    if cuda_ok:
        try:
            props = torch.cuda.get_device_properties(0)
            cuda_name = str(props.name)
            vram_gb = round(float(props.total_memory) / (1024.0 ** 3), 1)
            cuda_cc = (int(props.major), int(props.minor))
            cuda_fp16_ok = cuda_cc[0] >= 7  # Volta/Turing/Ampere/Ada/Blackwell Tensor Cores
            cuda_bf16_ok = bool(getattr(torch.cuda, "is_bf16_supported", lambda: False)()) and cuda_cc[0] >= 8
        except Exception:
            pass

    mps_ok = (not intel_mac) and bool(hasattr(torch.backends, "mps") and torch.backends.mps.is_available())
    mps_fp16_ok = mps_ok and is_arm_mac

    ort_version = ""
    ort_providers: List[str] = []
    try:
        import onnxruntime as ort

        ort_version = str(getattr(ort, "__version__", ""))
        ort_providers = list(ort.get_available_providers())
    except Exception:
        pass

    has_npu = False
    npu_label = ""
    onnx_accelerator = "cpu"
    onnx_label = "CPU ONNX"
    ov_devices: List[str] = []

    if is_arm_mac and "CoreMLExecutionProvider" in ort_providers:
        has_npu = True
        npu_label = "Apple Neural Engine (ANE)"
        onnx_accelerator = "coreml"
        onnx_label = "CoreML ANE NPU"
    elif "OpenVINOExecutionProvider" in ort_providers:
        ov_devices = _probe_openvino_devices()
        onnx_accelerator = "openvino"
        if any("NPU" in d for d in ov_devices):
            has_npu = True
            npu_label = "Intel AI Boost NPU (OpenVINO)"
            onnx_label = "OpenVINO NPU"
        elif any("GPU" in d for d in ov_devices):
            onnx_label = "OpenVINO iGPU"
        else:
            onnx_label = "OpenVINO CPU"
    elif "QNNExecutionProvider" in ort_providers:
        has_npu = True
        npu_label = "Qualcomm Hexagon NPU (QNN)"
        onnx_accelerator = "qnn"
        onnx_label = "QNN NPU"
    elif "DmlExecutionProvider" in ort_providers:
        onnx_accelerator = "directml"
        onnx_label = "DirectML GPU/NPU"
    elif "CUDAExecutionProvider" in ort_providers and cuda_ok:
        onnx_accelerator = "cuda"
        onnx_label = "CUDA ONNX"
    elif is_arm_mac:
        # Apple Silicon always carries hardware ANE even if CoreML EP isn't in a custom build
        has_npu = True
        npu_label = "Apple Neural Engine (ANE)"

    # Build crisp concise hardware badge
    if cuda_ok:
        short_gpu = cuda_name.replace("NVIDIA GeForce ", "").replace("NVIDIA ", "").strip()
        prec_tag = "FP16" if cuda_fp16_ok else "FP32"
        if onnx_accelerator in ("directml", "openvino", "qnn", "cuda"):
            summary_badge = f"CUDA {short_gpu} ({prec_tag}) + {onnx_label}"
        else:
            summary_badge = f"CUDA {short_gpu} ({prec_tag})"
    elif mps_ok:
        if onnx_accelerator == "coreml":
            summary_badge = f"Apple MPS ({ram_gb:.0f}GB) + ANE NPU"
        else:
            summary_badge = f"Apple MPS ({ram_gb:.0f}GB Unified)"
    elif onnx_accelerator != "cpu":
        summary_badge = f"CPU + {onnx_label}"
    elif intel_mac:
        summary_badge = f"Intel Mac CPU ({os.cpu_count() or 4}T · Compat)"
    else:
        summary_badge = f"CPU ({os.cpu_count() or 4}T)"

    info: Dict[str, Any] = {
        "platform": sys.platform,
        "arch": platform.machine(),
        "is_intel_mac": intel_mac,
        "qwen3_asr_supported": qwen3_ok,
        "ram_gb": ram_gb,
        "cuda_available": cuda_ok,
        "cuda_name": cuda_name,
        "vram_gb": vram_gb,
        "cuda_cc": cuda_cc,
        "cuda_fp16_ok": cuda_fp16_ok,
        "cuda_bf16_ok": cuda_bf16_ok,
        "mps_available": mps_ok,
        "mps_fp16_ok": mps_fp16_ok,
        "ort_version": ort_version,
        "ort_providers": ort_providers,
        "ov_devices": ov_devices,
        "has_npu": has_npu,
        "npu_label": npu_label,
        "onnx_accelerator": onnx_accelerator,
        "onnx_label": onnx_label,
        "summary_badge": summary_badge,
    }
    with _ACCEL_CACHE_LOCK:
        _ACCEL_CACHE = dict(info)
    return info


def get_onnx_providers(
    prefer_accelerator: bool = True,
    precision_mode: str = PRECISION_FAST,
    device_id: Optional[int] = None,
    allow_coreml: bool = True,
) -> List[Any]:
    """Return ordered ONNX Runtime Execution Providers with guaranteed CPU fallback."""
    pm = normalize_precision_mode(precision_mode)
    if not prefer_accelerator or pm == PRECISION_STRICT:
        return ["CPUExecutionProvider"]

    info = detect_accelerators()
    avail = set(info.get("ort_providers") or [])
    providers: List[Any] = []

    if allow_coreml and "CoreMLExecutionProvider" in avail and sys.platform == "darwin" and not info.get("is_intel_mac", False):
        providers.append(("CoreMLExecutionProvider", {"MLComputeUnits": "ALL"}))
    if "OpenVINOExecutionProvider" in avail:
        ov_devs = info.get("ov_devices") or []
        if any("NPU" in d for d in ov_devs):
            providers.append(("OpenVINOExecutionProvider", {"device_type": "NPU"}))
        elif any("GPU" in d for d in ov_devs):
            providers.append(("OpenVINOExecutionProvider", {"device_type": "GPU_FP16"}))
    if "QNNExecutionProvider" in avail:
        providers.append(("QNNExecutionProvider", {"backend_path": "QnnHtp.dll"}))
    if "DmlExecutionProvider" in avail:
        if device_id is not None:
            providers.append(("DmlExecutionProvider", {"device_id": int(device_id)}))
        else:
            providers.append("DmlExecutionProvider")
    if "CUDAExecutionProvider" in avail and info.get("cuda_available"):
        providers.append("CUDAExecutionProvider")

    providers.append("CPUExecutionProvider")
    return providers


def create_onnx_session(
    model_path: str | Path,
    prefer_accelerator: bool = True,
    precision_mode: str = PRECISION_FAST,
    intra_threads: Optional[int] = None,
    probe_input: Optional[Dict[str, Any]] = None,
    graph_opt: Optional[str] = None,
    allow_coreml: bool = True,
) -> Tuple[Any, str]:
    """Create an optimized ONNX Runtime session with hardware acceleration and safe CPU fallback.

    `graph_opt` optionally caps the graph optimization level when running on an accelerated EP
    (`"disable"`, `"basic"`, `"extended"`, `"all"`), protecting sensitive opset-18/KAN/STFT graphs
    against DirectML fusion precision drift while preserving full optimization on CPU.
    """
    import onnxruntime as ort

    mpath = str(model_path)
    threads = int(intra_threads or min(8, os.cpu_count() or 4))
    opt_map = {
        "disable": ort.GraphOptimizationLevel.ORT_DISABLE_ALL,
        "basic": ort.GraphOptimizationLevel.ORT_ENABLE_BASIC,
        "extended": ort.GraphOptimizationLevel.ORT_ENABLE_EXTENDED,
        "all": ort.GraphOptimizationLevel.ORT_ENABLE_ALL,
    }
    accel_opt = opt_map.get(str(graph_opt or "all").strip().lower(), ort.GraphOptimizationLevel.ORT_ENABLE_ALL)

    providers = get_onnx_providers(
        prefer_accelerator=prefer_accelerator,
        precision_mode=precision_mode,
        allow_coreml=allow_coreml,
    )
    has_dml = any((p[0] if isinstance(p, tuple) else p) == "DmlExecutionProvider" for p in providers)

    def _build_opts(use_accel: bool) -> ort.SessionOptions:
        opts = ort.SessionOptions()
        opts.graph_optimization_level = accel_opt if use_accel else ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        opts.intra_op_num_threads = threads
        opts.inter_op_num_threads = 1
        if use_accel and has_dml:
            # Only Windows DirectML requires disabling mem pattern + sequential mode;
            # keeping mem pattern enabled on macOS/OpenVINO/CPU prevents huge activation growth.
            opts.enable_mem_pattern = False
            opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        return opts

    use_accel = len(providers) > 1
    if use_accel:
        try:
            with (_DML_EXEC_LOCK if has_dml else contextlib.nullcontext()):
                sess = ort.InferenceSession(mpath, sess_options=_build_opts(True), providers=providers)
                if probe_input is not None:
                    sess.run(None, probe_input)
                active = str((sess.get_providers() or ["CPUExecutionProvider"])[0])
            if active == "DmlExecutionProvider":
                return _LockedOnnxSession(sess, _DML_EXEC_LOCK), active
            return sess, active
        except Exception:
            pass

    sess = ort.InferenceSession(mpath, sess_options=_build_opts(False), providers=["CPUExecutionProvider"])
    active = str((sess.get_providers() or ["CPUExecutionProvider"])[0])
    return sess, active


def enable_fast_math_backends(precision_mode: str = PRECISION_FAST) -> None:
    """Configure TF32 / cuDNN math flags according to precision mode."""
    pm = normalize_precision_mode(precision_mode)
    fast = pm == PRECISION_FAST
    if hasattr(torch.backends, "cuda") and hasattr(torch.backends.cuda, "matmul"):
        try:
            torch.backends.cuda.matmul.allow_tf32 = fast
        except Exception:
            pass
    if hasattr(torch.backends, "cudnn"):
        try:
            torch.backends.cudnn.allow_tf32 = fast
            torch.backends.cudnn.deterministic = not fast
            torch.backends.cudnn.benchmark = False
        except Exception:
            pass
    if hasattr(torch, "set_float32_matmul_precision"):
        try:
            torch.set_float32_matmul_precision("high" if fast else "highest")
        except Exception:
            pass


@contextlib.contextmanager
def amp_autocast(device: str, precision_mode: str = PRECISION_FAST):
    """Unified mixed-precision autocast for CUDA Tensor Cores & Apple Silicon MPS."""
    pm = normalize_precision_mode(precision_mode)
    if pm != PRECISION_FAST:
        yield
        return

    cm: Any = contextlib.nullcontext()
    dev = str(device or "cpu").lower()
    if dev.startswith("cuda") and torch.cuda.is_available():
        info = detect_accelerators()
        if info.get("cuda_fp16_ok"):
            cm = torch.amp.autocast("cuda", dtype=torch.float16)
    elif dev == "mps" and hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        try:
            cm = torch.amp.autocast("mps", dtype=torch.float16)
            cm.__enter__()
        except Exception:
            cm = None
        if cm is not None:
            try:
                yield
            finally:
                cm.__exit__(None, None, None)
            return
        yield
        return

    with cm:
        yield
