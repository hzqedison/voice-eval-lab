<#
.SYNOPSIS
  Voice Eval Lab 一键开箱初始化脚本（首次双击 VoiceEvalLab.exe 会自动引导运行本脚本）。
  支持：自动识别 Python 3.10~3.12（缺失时提示 winget 一键装）、自动检测 GPU、自动切换国内镜像源。
#>
param(
    [switch]$Mirror  # 强制使用国内清华 PyPI 与镜像加速
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Test-UrlOk([string]$Url, [int]$TimeoutSec = 4) {
    try {
        $r = Invoke-WebRequest -Uri $Url -Method Head -TimeoutSec $TimeoutSec -UseBasicParsing
        return ($r.StatusCode -ge 200 -and $r.StatusCode -lt 400)
    } catch {
        return $false
    }
}

Write-Host "=== 1. 检查 Python 3.10~3.12 ===" -ForegroundColor Cyan
$pyExe = $null
foreach ($ver in @("-3.12", "-3.11", "-3.10")) {
    try {
        $found = & py $ver -c "import sys; print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and $found -and (Test-Path $found.Trim())) {
            $pyExe = $found.Trim()
            break
        }
    } catch {}
}
if (-not $pyExe) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) {
        $vStr = & $cmd.Source -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
        if ($vStr -match "^3\.(10|11|12)$") { $pyExe = $cmd.Source }
    }
}
if (-not $pyExe) {
    Write-Host "[提示] 本机未检测到 Python 3.10~3.12。" -ForegroundColor Yellow
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Host "正在尝试通过 winget 自动安装 Python 3.12（如弹出 UAC 请点允许）..." -ForegroundColor Cyan
        winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
        Write-Host "Python 3.12 安装完成后，请重新双击 VoiceEvalLab.exe 继续！" -ForegroundColor Green
        exit 0
    }
    throw "请先从 https://www.python.org/downloads/release/python-3128/ 安装 Python 3.12（勾选 Add to PATH），然后重跑本脚本。"
}
Write-Host "使用 Python: $pyExe" -ForegroundColor Green

Write-Host "`n=== 2. 网络与国内镜像探测 ===" -ForegroundColor Cyan
foreach ($pkey in @("http_proxy", "https_proxy", "all_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY")) {
    $pval = [Environment]::GetEnvironmentVariable($pkey, "Process")
    if ($pval -match '^(?:https?|socks5h?)://(?:127\.0\.0\.1|localhost):(\d+)') {
        $pport = [int]$Matches[1]
        $reachable = $false
        try {
            $tcp = New-Object System.Net.Sockets.TcpClient
            $ar = $tcp.BeginConnect("127.0.0.1", $pport, $null, $null)
            $reachable = $ar.AsyncWaitHandle.WaitOne(400, $false) -and $tcp.Connected
            $tcp.Close()
        } catch {}
        if (-not $reachable) {
            Write-Host "[提示] 检测到失效本机代理 $pkey=$pval，已临时清理以防安装卡死。" -ForegroundColor Yellow
            Remove-Item "Env:$pkey" -ErrorAction SilentlyContinue
        }
    }
}
$useMirror = $Mirror.IsPresent
if (-not $useMirror) {
    if (-not (Test-UrlOk "https://huggingface.co" 3)) {
        $useMirror = $true
        Write-Host "直连 HuggingFace 较慢/不可达，自动启用国内镜像加速（清华 PyPI + hf-mirror）" -ForegroundColor Yellow
    } else {
        Write-Host "网络直连正常。" -ForegroundColor Green
    }
}
$pipMirrorArgs = @()
if ($useMirror) {
    $pipMirrorArgs = @("-i", "https://pypi.tuna.tsinghua.edu.cn/simple")
    $env:HF_ENDPOINT = "https://hf-mirror.com"
}

Write-Host "`n=== 3. 创建独立虚拟环境 (.venv) ===" -ForegroundColor Cyan
if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    & $pyExe -m venv .venv
}
$venvPy = ".\.venv\Scripts\python.exe"
$venvPip = ".\.venv\Scripts\pip.exe"
& $venvPy -m pip install --upgrade pip setuptools wheel @pipMirrorArgs

Write-Host "`n=== 4. 安装 PyTorch（自动检测 NVIDIA GPU） ===" -ForegroundColor Cyan
$hasGpu = $false
try {
    & nvidia-smi 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { $hasGpu = $true }
} catch {}

if ($hasGpu) {
    Write-Host "检测到 NVIDIA GPU，安装 PyTorch CUDA 12.4..." -ForegroundColor Green
    $torchIndex = if ($useMirror) { "https://mirrors.aliyun.com/pytorch-wheels/cu124" } else { "https://download.pytorch.org/whl/cu124" }
    try {
        & $venvPip install torch torchaudio torchvision --index-url $torchIndex
    } catch {
        Write-Host "切换 PyTorch 官方 CUDA 12.4 源重试..." -ForegroundColor Yellow
        & $venvPip install torch torchaudio torchvision --index-url https://download.pytorch.org/whl/cu124
    }
} else {
    Write-Host "未检测到 NVIDIA GPU，安装 PyTorch CPU 版本..." -ForegroundColor Yellow
    & $venvPip install torch torchaudio torchvision @pipMirrorArgs
}

Write-Host "`n=== 5. 安装 21 引擎（默认 11 核心精锐 + DirectML GPU/NPU ONNX 加速）与 PySide6 桌面依赖 ===" -ForegroundColor Cyan
& $venvPip install -r requirements.txt @pipMirrorArgs

Write-Host "`n=== 6. 拉取 NISQA v2 与微软 DNSMOS P.835 权重（统一存入 models_cache/） ===" -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path ".\vendor" | Out-Null
New-Item -ItemType Directory -Force -Path ".\models_cache\dnsmos" | Out-Null
New-Item -ItemType Directory -Force -Path ".\models_cache\nisqa" | Out-Null

if (-not (Test-Path ".\vendor\NISQA\nisqa\NISQA_model.py")) {
    if (Test-Path ".\vendor\NISQA") { Remove-Item -Recurse -Force ".\vendor\NISQA" }
    $cloned = $false
    if (Get-Command git -ErrorAction SilentlyContinue) {
        $nisqaUrls = @(
            "https://github.com/gabrielmittag/NISQA.git",
            "https://ghfast.top/https://github.com/gabrielmittag/NISQA.git"
        )
        foreach ($u in $nisqaUrls) {
            try {
                git clone --depth 1 $u .\vendor\NISQA
                if (Test-Path ".\vendor\NISQA\nisqa\NISQA_model.py") { $cloned = $true; break }
            } catch {}
        }
    }
    if (-not $cloned) {
        $nisqaZip = Join-Path $env:TEMP "vc_nisqa_main.zip"
        $nisqaEx = Join-Path $env:TEMP "vc_nisqa_extract"
        foreach ($zu in @(
            "https://github.com/gabrielmittag/NISQA/archive/refs/heads/main.zip",
            "https://ghfast.top/https://github.com/gabrielmittag/NISQA/archive/refs/heads/main.zip"
        )) {
            try {
                Invoke-WebRequest -Uri $zu -OutFile $nisqaZip -UseBasicParsing -TimeoutSec 45
                Remove-Item -Recurse -Force $nisqaEx -ErrorAction SilentlyContinue
                Expand-Archive -Path $nisqaZip -DestinationPath $nisqaEx -Force
                $sub = Get-ChildItem -Path $nisqaEx -Directory | Select-Object -First 1
                if ($sub -and (Test-Path (Join-Path $sub.FullName "nisqa\NISQA_model.py"))) {
                    Copy-Item -Path $sub.FullName -Destination ".\vendor\NISQA" -Recurse -Force
                    $cloned = $true
                    break
                }
            } catch {}
        }
        Remove-Item -Recurse -Force $nisqaEx, $nisqaZip -ErrorAction SilentlyContinue
    }
    if (-not $cloned) { Write-Host "[警告] NISQA 拉取失败，可检查网络后重试。" -ForegroundColor Yellow }
    if (Test-Path ".\vendor\NISQA\.git") { Remove-Item -Recurse -Force ".\vendor\NISQA\.git" }
}
$srcW = ".\vendor\NISQA\weights\nisqa.tar"
$dstW = ".\models_cache\nisqa\nisqa.tar"
if ((Test-Path $srcW) -and (-not (Test-Path $dstW))) {
    Copy-Item -Path $srcW -Destination $dstW -Force
}

$dnsFile = ".\models_cache\dnsmos\sig_bak_ovr.onnx"
if (-not (Test-Path $dnsFile)) {
    $dnsUrls = @(
        "https://raw.githubusercontent.com/microsoft/DNS-Challenge/master/DNSMOS/DNSMOS/sig_bak_ovr.onnx",
        "https://ghfast.top/https://raw.githubusercontent.com/microsoft/DNS-Challenge/master/DNSMOS/DNSMOS/sig_bak_ovr.onnx"
    )
    foreach ($u in $dnsUrls) {
        try {
            Invoke-WebRequest -Uri $u -OutFile $dnsFile -UseBasicParsing -TimeoutSec 30
            if ((Test-Path $dnsFile) -and (Get-Item $dnsFile).Length -gt 100000) { break }
        } catch {}
    }
}

Write-Host "`n=== 7. 生成/更新原生启动器 VoiceEvalLab.exe ===" -ForegroundColor Cyan
if (Test-Path ".\scripts\launcher\build_exe.ps1") {
    try {
        & powershell -NoProfile -ExecutionPolicy Bypass -File ".\scripts\launcher\build_exe.ps1"
    } catch {
        Write-Host "[提示] VoiceEvalLab.exe 重建跳过: $_" -ForegroundColor Yellow
    }
}

Write-Host "`n=== 8. 自检环境与基础单元测试 ===" -ForegroundColor Cyan
& $venvPy -c "import torch, torchaudio, onnxruntime, funasr, utmosv2, librosa, av, matplotlib, PySide6, distillmos, transformers; print('OK! torch:', torch.__version__, 'cuda:', torch.cuda.is_available(), 'transformers:', transformers.__version__)"
if (Test-Path ".\tests\test_core.py") {
    & $venvPy -m unittest discover -s tests -q
}
Write-Host "`n环境初始化完成！直接双击 VoiceEvalLab.exe 即可打开桌面评测软件。" -ForegroundColor Green
