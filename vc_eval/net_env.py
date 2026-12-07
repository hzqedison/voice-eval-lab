"""Network connectivity, China mirror auto-fallback (hf-mirror), and 8-engine cache status inspection."""

from __future__ import annotations

import os
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent


def _probe_url(url: str, timeout: float = 3.0) -> bool:
    try:
        req = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 400
    except Exception:
        return False


def configure_hf_mirror(mode: str = "auto") -> str:
    """Configure HuggingFace endpoint.

    mode: 'auto' (probe huggingface.co, fallback to hf-mirror.com), 'mirror', or 'official'.
    Returns active endpoint description.
    """
    if mode == "mirror":
        os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
        return "https://hf-mirror.com（手动指定国内镜像）"
    if mode == "official":
        os.environ.pop("HF_ENDPOINT", None)
        return "https://huggingface.co（直连官方）"

    # Auto mode: respect user env if already set
    if os.environ.get("HF_ENDPOINT"):
        return f"{os.environ['HF_ENDPOINT']}（环境变量已配置）"
    if _probe_url("https://huggingface.co", timeout=2.5):
        return "https://huggingface.co（自动检测直连可用）"
    os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
    return "https://hf-mirror.com（自动切换国内镜像加速）"


def _dir_size_mb(path: Path) -> float:
    if not path.exists():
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
    """Inspect local cache readiness for all 8 open-source engines."""
    home = Path.home()
    hf_hub = home / ".cache" / "huggingface" / "hub"
    ms_hub = home / ".cache" / "modelscope" / "models"
    torch_hub = home / ".cache" / "torch" / "hub"

    def _find_dir(base: Path, pattern: str) -> Path | None:
        if not base.exists():
            return None
        matches = list(base.rglob(pattern))
        return matches[0] if matches else None

    utmos_dir = _find_dir(hf_hub, "models--sarulab-speech--UTMOSv2")
    aes_dir = _find_dir(hf_hub, "models--facebook--audiobox-aesthetics")
    nisqa_w = ROOT_DIR / "vendor" / "NISQA" / "weights" / "nisqa.tar"
    nisqa_tts_w = ROOT_DIR / "vendor" / "NISQA" / "weights" / "nisqa_tts.tar"
    dnsmos_w = ROOT_DIR / "weights" / "dnsmos" / "sig_bak_ovr.onnx"
    squim_w = _find_dir(torch_hub, "*squim*.pth") or _find_dir(torch_hub, "*squim*.pt")
    asr_dir = _find_dir(ms_hub, "*paraformer*")
    campp_dir = _find_dir(ms_hub, "*campplus*")

    items = [
        ("utmos", "UTMOSv2", "自然度 MOS（HuggingFace）", utmos_dir is not None and any(utmos_dir.rglob("*.pth")), _dir_size_mb(utmos_dir) if utmos_dir else 0.0, str(utmos_dir or hf_hub)),
        ("nisqa", "NISQA v2", "多维声学质量（本地 vendor）", nisqa_w.exists(), _dir_size_mb(nisqa_w), str(nisqa_w)),
        ("nisqa_tts", "NISQA-TTS", "合成自然度（本地 vendor）", nisqa_tts_w.exists(), _dir_size_mb(nisqa_tts_w), str(nisqa_tts_w)),
        ("audiobox", "Meta Audiobox", "制作质感/听感（HuggingFace）", aes_dir is not None and (any(aes_dir.rglob("*.safetensors")) or any(aes_dir.rglob("*.pt"))), _dir_size_mb(aes_dir) if aes_dir else 0.0, str(aes_dir or hf_hub)),
        ("dnsmos", "微软 DNSMOS P.835", "实时抗噪（本地 ONNX）", dnsmos_w.exists(), _dir_size_mb(dnsmos_w), str(dnsmos_w)),
        ("squim", "TorchAudio SQUIM", "PESQ/STOI/SI-SDR（PyTorch Hub）", squim_w is not None, _dir_size_mb(squim_w) if squim_w else 0.0, str(squim_w or torch_hub)),
        ("asr", "FunASR Paraformer-zh", "中文清晰度/吞字（ModelScope）", asr_dir is not None and any(asr_dir.rglob("*.pt")), _dir_size_mb(asr_dir) if asr_dir else 0.0, str(asr_dir or ms_hub)),
        ("speaker", "FunASR CAM++", "声纹稳定/去原声（ModelScope）", campp_dir is not None and any(campp_dir.rglob("*.bin")), _dir_size_mb(campp_dir) if campp_dir else 0.0, str(campp_dir or ms_hub)),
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
        "hf_endpoint": os.environ.get("HF_ENDPOINT", "https://huggingface.co (default)"),
    }
