"""Local project-directory model cache routing, China mirror fallback, and 8-engine cache inspection.

All 8 open-source engines are strictly stored inside `<project_root>/models_cache/`
so the user's C: drive is never polluted and the entire models folder can be copied offline.
"""

from __future__ import annotations

import os
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
MODELS_CACHE_DIR = ROOT_DIR / "models_cache"


def configure_local_model_cache() -> Path:
    """Force HuggingFace, ModelScope, Torch Hub, and Timm caches into `<project_root>/models_cache/`."""
    hf_dir = MODELS_CACHE_DIR / "huggingface"
    hf_hub = hf_dir / "hub"
    ms_dir = MODELS_CACHE_DIR / "modelscope"
    torch_dir = MODELS_CACHE_DIR / "torch"
    dns_dir = MODELS_CACHE_DIR / "dnsmos"
    nisqa_dir = MODELS_CACHE_DIR / "nisqa"

    for d in (hf_hub, ms_dir, torch_dir, dns_dir, nisqa_dir):
        d.mkdir(parents=True, exist_ok=True)

    os.environ["HF_HOME"] = str(hf_dir)
    os.environ["HUGGINGFACE_HUB_CACHE"] = str(hf_hub)
    os.environ["TRANSFORMERS_CACHE"] = str(hf_hub)
    os.environ["MODELSCOPE_CACHE"] = str(ms_dir)
    os.environ["TORCH_HOME"] = str(torch_dir)
    os.environ["TIMM_CACHE_DIR"] = str(hf_hub)
    return MODELS_CACHE_DIR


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
    legacy = ROOT_DIR / "vendor" / "NISQA" / "weights" / filename
    return legacy if legacy.exists() else primary


def _probe_url(url: str, timeout: float = 3.0) -> bool:
    try:
        req = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 400
    except Exception:
        return False


def configure_hf_mirror(mode: str = "auto") -> str:
    if mode == "mirror":
        os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
        return "https://hf-mirror.com（手动指定国内镜像）"
    if mode == "official":
        os.environ.pop("HF_ENDPOINT", None)
        return "https://huggingface.co（直连官方）"

    if os.environ.get("HF_ENDPOINT"):
        return f"{os.environ['HF_ENDPOINT']}（环境变量已配置）"
    if _probe_url("https://huggingface.co", timeout=2.5):
        return "https://huggingface.co（自动检测直连可用）"
    os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
    return "https://hf-mirror.com（自动切换国内镜像加速）"


def _dir_size_mb(path: Path | None) -> float:
    if path is None or not path.exists():
        return 0.0
    if path.is_file():
        return round(path.stat().st_size / (1024 * 1024), 1)
    total = 0
    for f in path.rglob("*"):
        if f.is_file():
            try:
                total += f.stat().st_size
            except OSError:
                pass
    return round(total / (1024 * 1024), 1)


def inspect_models_status() -> List[Dict[str, Any]]:
    """Inspect readiness of all 8 open-source engines strictly inside `<project_root>/models_cache/`."""
    configure_local_model_cache()
    hf_hub = MODELS_CACHE_DIR / "huggingface" / "hub"
    ms_dir = MODELS_CACHE_DIR / "modelscope"
    torch_dir = MODELS_CACHE_DIR / "torch"

    def _find(base: Path, pattern: str) -> Path | None:
        if not base.exists():
            return None
        matches = list(base.rglob(pattern))
        return matches[0] if matches else None

    utmos_dir = _find(hf_hub, "models--sarulab-speech--UTMOSv2")
    aes_dir = _find(hf_hub, "models--facebook--audiobox-aesthetics")
    nisqa_w = get_nisqa_weight_path("nisqa.tar")
    nisqa_tts_w = get_nisqa_weight_path("nisqa_tts.tar")
    dnsmos_w = get_dnsmos_weight_path()
    squim_w = _find(torch_dir, "*squim*.pth") or _find(torch_dir, "*squim*.pt")
    asr_dir = _find(ms_dir, "*paraformer*")
    campp_dir = _find(ms_dir, "*campplus*")

    items = [
        ("utmos", "UTMOSv2", "自然度 MOS（HuggingFace）", utmos_dir is not None and any(utmos_dir.rglob("*.pth")), _dir_size_mb(utmos_dir), str(utmos_dir or hf_hub)),
        ("nisqa", "NISQA v2", "多维声学质量（本地模型）", nisqa_w.exists(), _dir_size_mb(nisqa_w), str(nisqa_w)),
        ("nisqa_tts", "NISQA-TTS", "合成自然度（本地模型）", nisqa_tts_w.exists(), _dir_size_mb(nisqa_tts_w), str(nisqa_tts_w)),
        ("audiobox", "Meta Audiobox", "制作质感/听感（HuggingFace）", aes_dir is not None and (any(aes_dir.rglob("*.safetensors")) or any(aes_dir.rglob("*.pt"))), _dir_size_mb(aes_dir), str(aes_dir or hf_hub)),
        ("dnsmos", "微软 DNSMOS P.835", "实时抗噪（ONNX）", dnsmos_w.exists(), _dir_size_mb(dnsmos_w), str(dnsmos_w)),
        ("squim", "TorchAudio SQUIM", "PESQ/STOI/SI-SDR（Torch Hub）", squim_w is not None and squim_w.exists(), _dir_size_mb(squim_w), str(squim_w or torch_dir)),
        ("asr", "FunASR Paraformer-zh", "中文清晰度/吞字（ModelScope）", asr_dir is not None and any(asr_dir.rglob("*.pt")), _dir_size_mb(asr_dir), str(asr_dir or ms_dir)),
        ("speaker", "FunASR CAM++", "声纹稳定/去原声（ModelScope）", campp_dir is not None and any(campp_dir.rglob("*.bin")), _dir_size_mb(campp_dir), str(campp_dir or ms_dir)),
    ]

    return [
        {
            "key": k,
            "name": name,
            "source": src,
            "ready": bool(ready),
            "size_mb": size_mb,
            "path": path_str,
        }
        for k, name, src, ready, size_mb, path_str in items
    ]


def get_hardware_summary() -> Dict[str, Any]:
    import platform
    import sys
    import torch

    gpu = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "无 NVIDIA GPU（使用 CPU 推理）"
    vram_gb = round(torch.cuda.get_device_properties(0).total_memory / (1024 ** 3), 1) if torch.cuda.is_available() else 0.0
    return {
        "os": f"{platform.system()} {platform.release()}",
        "python": sys.version.split()[0],
        "torch": torch.__version__,
        "cuda_available": torch.cuda.is_available(),
        "gpu": gpu,
        "vram_gb": vram_gb,
        "cache_root": str(MODELS_CACHE_DIR),
        "hf_endpoint": os.environ.get("HF_ENDPOINT", "https://huggingface.co (default)"),
    }
