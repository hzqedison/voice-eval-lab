#!/usr/bin/env bash
# Voice Eval Lab — macOS (Apple Silicon M1/M2/M3/M4 & Intel) one-click setup script.
# Usage: bash scripts/setup_mac.sh [--mirror]

set -euo pipefail
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

USE_MIRROR=0
if [[ "${1:-}" == "--mirror" ]]; then
  USE_MIRROR=1
fi

ARCH="$(uname -m)"
echo "=== 1. 检查 macOS 环境 (${ARCH}) 与 Python 3.10~3.12 ==="

PY_BIN=""
for candidate in python3.12 python3.11 python3.10 /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.11 /usr/local/bin/python3.12 /usr/local/bin/python3.11 /usr/local/bin/python3.10 python3; do
  if command -v "$candidate" >/dev/null 2>&1; then
    VER="$("$candidate" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")' 2>/dev/null || echo "")"
    if [[ "$VER" =~ ^3\.(10|11|12)$ ]]; then
      PY_BIN="$(command -v "$candidate")"
      break
    fi
  fi
done

if [ -z "$PY_BIN" ]; then
  echo "[提示] 未检测到 Python 3.10~3.12。"
  if command -v brew >/dev/null 2>&1; then
    echo "正在尝试通过 Homebrew 安装 python@3.12..."
    brew install python@3.12
    PY_BIN="$(brew --prefix python@3.12)/bin/python3.12"
  else
    echo "[错误] 请先安装 Python 3.12（https://www.python.org/downloads/macos/ 或 brew install python@3.12），然后重跑 bash setup_mac.sh。"
    exit 1
  fi
fi
echo "使用 Python: $PY_BIN ($("$PY_BIN" --version))"

echo ""
echo "=== 2. 网络与国内镜像探测 ==="
for _pkey in http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY; do
  _pval="$(printenv "$_pkey" 2>/dev/null || true)"
  if [[ "$_pval" =~ ^https?://(127\.0\.0\.1|localhost):([0-9]+) ]] || [[ "$_pval" =~ ^socks5?h?://(127\.0\.0\.1|localhost):([0-9]+) ]]; then
    _pport="${BASH_REMATCH[2]}"
    if ! nc -z -w 1 127.0.0.1 "$_pport" >/dev/null 2>&1; then
      echo "[提示] 检测到失效本机代理 $_pkey=$_pval，已临时清理以防卡死。"
      unset "$_pkey"
    fi
  fi
done
if [ "$USE_MIRROR" -eq 0 ]; then
  if ! curl -fsI --max-time 3 https://huggingface.co >/dev/null 2>&1; then
    USE_MIRROR=1
    echo "直连 HuggingFace 较慢/不可达，自动切换清华 PyPI 与 hf-mirror.com 加速。"
  else
    echo "网络直连正常。"
  fi
fi

PIP_ARGS=()
if [ "$USE_MIRROR" -eq 1 ]; then
  PIP_ARGS=(-i https://pypi.tuna.tsinghua.edu.cn/simple)
  export HF_ENDPOINT="https://hf-mirror.com"
fi

echo ""
echo "=== 3. 创建独立虚拟环境 (.venv) ==="
if [ ! -x ".venv/bin/python" ]; then
  "$PY_BIN" -m venv .venv
fi
VENV_PY="$ROOT_DIR/.venv/bin/python"
VENV_PIP="$ROOT_DIR/.venv/bin/pip"
"$VENV_PY" -m pip install --upgrade pip setuptools wheel "${PIP_ARGS[@]}"

echo ""
if [[ "$ARCH" == "x86_64" ]]; then
  echo "=== 4. 检测到 Intel Mac (x86_64)：启用兼容模式安装依赖（CPU 推理 · PyTorch 2.2.2 + numpy<2 + transformers 4.49） ==="
  echo "[提示] Intel Mac 已自动切换兼容依赖组合，Qwen3-ASR 将自动回退为 FunASR (中文) / Whisper (多语)。"
  "$VENV_PIP" install torch==2.2.2 torchaudio==2.2.2 torchvision==0.17.2 "numpy>=1.26.0,<2.0.0" -c scripts/constraints-macos-intel.txt "${PIP_ARGS[@]}"
  "$VENV_PIP" install -r scripts/requirements-macos-intel.txt -c scripts/constraints-macos-intel.txt "${PIP_ARGS[@]}"
else
  echo "=== 4. 安装 PyTorch（Apple Silicon 自动开启 MPS GPU + CoreML ANE NPU 加速）与 21 引擎（默认 11 核心精锐）依赖 ==="
  "$VENV_PIP" install torch torchaudio torchvision "${PIP_ARGS[@]}"
  "$VENV_PIP" install -r requirements.txt "${PIP_ARGS[@]}"
fi

echo ""
echo "=== 5. 拉取 NISQA 与微软 DNSMOS P.835 权重（统一存入 models_cache/） ==="
mkdir -p vendor models_cache/dnsmos models_cache/nisqa

if [ ! -f "vendor/NISQA/nisqa/NISQA_model.py" ]; then
  rm -rf vendor/NISQA
  CLONED=0
  if command -v git >/dev/null 2>&1; then
    (git clone --depth 1 https://github.com/gabrielmittag/NISQA.git vendor/NISQA \
      || git clone --depth 1 https://ghfast.top/https://github.com/gabrielmittag/NISQA.git vendor/NISQA) && CLONED=1 || true
    rm -rf vendor/NISQA/.git
  fi
  if [ "$CLONED" -eq 0 ]; then
    TMP_N_ZIP="/tmp/vc_nisqa_main.zip"
    TMP_N_DIR="/tmp/vc_nisqa_extract"
    rm -rf "$TMP_N_ZIP" "$TMP_N_DIR"
    if curl -fL --max-time 45 -o "$TMP_N_ZIP" "https://github.com/gabrielmittag/NISQA/archive/refs/heads/main.zip" \
      || curl -fL --max-time 45 -o "$TMP_N_ZIP" "https://ghfast.top/https://github.com/gabrielmittag/NISQA/archive/refs/heads/main.zip"; then
      mkdir -p "$TMP_N_DIR"
      unzip -q "$TMP_N_ZIP" -d "$TMP_N_DIR"
      SUB_DIR="$(find "$TMP_N_DIR" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
      if [ -n "$SUB_DIR" ] && [ -f "$SUB_DIR/nisqa/NISQA_model.py" ]; then
        mv "$SUB_DIR" vendor/NISQA
        CLONED=1
      fi
    fi
    rm -rf "$TMP_N_ZIP" "$TMP_N_DIR"
  fi
  if [ "$CLONED" -eq 0 ]; then
    echo "[警告] NISQA 拉取失败，请检查网络后重试。"
  fi
fi

if [ -f "vendor/NISQA/weights/nisqa.tar" ] && [ ! -f "models_cache/nisqa/nisqa.tar" ]; then
  cp "vendor/NISQA/weights/nisqa.tar" "models_cache/nisqa/nisqa.tar"
fi

DNS_FILE="models_cache/dnsmos/sig_bak_ovr.onnx"
if [ ! -f "$DNS_FILE" ]; then
  curl -fL --max-time 30 -o "$DNS_FILE" "https://raw.githubusercontent.com/microsoft/DNS-Challenge/master/DNSMOS/DNSMOS/sig_bak_ovr.onnx" \
    || curl -fL --max-time 30 -o "$DNS_FILE" "https://ghfast.top/https://raw.githubusercontent.com/microsoft/DNS-Challenge/master/DNSMOS/DNSMOS/sig_bak_ovr.onnx" \
    || echo "[警告] DNSMOS 下载失败，稍后可在桌面端第 5 页补齐。"
fi

echo ""
echo "=== 6. 配置 macOS 原生启动包 VoiceEvalLab.app ==="
if [ ! -d "$ROOT_DIR/VoiceEvalLab.app" ] && [ -d "$ROOT_DIR/scripts/macos/VoiceEvalLab.app" ]; then
  cp -R "$ROOT_DIR/scripts/macos/VoiceEvalLab.app" "$ROOT_DIR/VoiceEvalLab.app"
fi
chmod +x "$ROOT_DIR/VoiceEvalLab.app/Contents/MacOS/VoiceEvalLab" || true
chmod +x "$ROOT_DIR/scripts/setup_mac.sh" || true
if [ -f "$ROOT_DIR/assets/voice_eval_lab.icns" ]; then
  mkdir -p "$ROOT_DIR/VoiceEvalLab.app/Contents/Resources"
  cp "$ROOT_DIR/assets/voice_eval_lab.icns" "$ROOT_DIR/VoiceEvalLab.app/Contents/Resources/VoiceEvalLab.icns"
fi
xattr -cr "$ROOT_DIR/VoiceEvalLab.app" 2>/dev/null || true

echo ""
echo "=== 7. 自检环境与核心单元测试 ==="
"$VENV_PY" -c "import torch, torchaudio, onnxruntime, funasr, utmosv2, librosa, av, matplotlib, PySide6, distillmos, transformers; from vc_eval.accelerator import detect_accelerators; acc = detect_accelerators(); print('OK! torch:', torch.__version__, 'accel:', acc['summary_badge'], 'qwen3_asr_supported:', acc['qwen3_asr_supported'], 'providers:', acc['ort_providers'])"
if [ -f "tests/test_core.py" ]; then
  "$VENV_PY" -m unittest discover -s tests -q
fi

echo ""
echo "macOS 环境初始化完成！直接双击 Finder 中的 VoiceEvalLab.app（可拖入程序坞 Dock）即可启动。"
