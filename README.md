<div align="center">

<img src="assets/voice_eval_lab.png" width="84" height="84" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**与人耳感知严丝合缝 · 可自我进化的多引擎实时变声（VC）与语音质量评测实验室**  
*整合顶会开源模型、心理声学「一票否决」硬门控与 ITU MUSHRA 盲测自进化，彻底终结「机器高分、人耳难听」*

**简体中文** | [English](docs/i18n/README_EN.md) | [日本語](docs/i18n/README_JA.md) | [한국어](docs/i18n/README_KO.md) | [Русский](docs/i18n/README_RU.md) | [Português](docs/i18n/README_PT.md) | [Español](docs/i18n/README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.49.0-1A73E8?style=flat-square)](docs/CHANGELOG.md)
[![Download](https://img.shields.io/badge/Download-Windows%20%7C%20macOS%20Releases-0F9D58?style=flat-square)](https://github.com/hzqedison/voice-eval-lab/releases/latest)
[![Core Elite](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-1A73E8?style=flat-square)](#三三层瘦身引擎矩阵11-核心精锐--3-专项--7-归档)
[![Human Alignment](https://img.shields.io/badge/Alignment-ITU%20MUSHRA%20%2B%20Self--Evolving-6366F1?style=flat-square)](#一核心亮点为什么选-voice-eval-lab)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](LICENSE)

<br />

> **⚡ 开箱即用（免装 Git）**：前往 **[GitHub Releases 最新版](https://github.com/hzqedison/voice-eval-lab/releases/latest)** 下载 `Windows-Portable.zip` 或 `macOS.zip` → 解压双击 `VoiceEvalLab.exe` / `VoiceEvalLab.app` 即可启动，**支持桌面端弹窗一键自动更新（保留全部本地模型与历史记录）**。

<br />

<img src="docs/images/zh/01_compare_overview.png" width="100%" alt="Voice Eval Lab 对比评测主界面" />

<sub>▲ Google Material 3 桌面工作台：顶栏常驻「权重与规则透明胶囊」「11/11 核心模型就绪」「软件更新提示」与 4 语种切换；支持原声基准 Δ、四维能力雷达、高清全榜对比长图一键复制与 `-22 dBFS` 等响度试听</sub>

</div>

---

## 一、核心亮点：为什么选 Voice Eval Lab？

| 核心能力 | 解决什么痛点 |
| :--- | :--- |
| **🎯 11 核心精锐引擎（~4.96 GB）** | 精选 11 项零重叠 SOTA 引擎（含 `UTMOSv2`、`DistillMOS`、`SCOREQ`、`DNSMOS Pro`、`Qwen3-ASR 0.6B` 一统 30+ 语种与 22 方言、`ReDimNet2-B6`、`emotion2vec+`），默认体积较 21 全量直降 **58%**，并保留 3 项专项与 7 项归档旧版按需启用。 |
| **🛡️ 10 条心理声学否决 + 去原声硬门控** | 专治实时变声顽疾：**少变声/原声透传硬封顶（`G1 3.30 / G2 2.60`，支持同声线微美化切换）**、输入码率/采样率不对等公平性告警、金属刺耳、声码器电音蜂鸣、八度跳变破音、跨性别共振峰失配、2ms 流式咔嗒、发闷/发糊/湿糊气声与最差 20% 尾部骤降；支持 **🗣️ 说话 / 🎤 唱歌** 双领域路由。 |
| **🧠 ITU MUSHRA 0–100 与人耳自进化** | 内置桌面端与零后端网页版 **ITU-R BS.1534 MUSHRA** 与双盲 A/B，通过 **Davidson Bradley-Terry Elo + 有序 Gwet's AC2 + Group-CV 门禁** 持续学习听审偏好，越用越贴合真实人耳；顶栏右上角一键透明查看单引擎实际总分占比与全球 4 大区域审美模板。 |
| **⚡ GPU / NPU / Apple Silicon 提速 6–9×** | Windows 自动协同 **CUDA FP16 + DirectML / Intel OpenVINO / 骁龙 QNN NPU**，macOS 解锁 **MPS GPU + Apple ANE NPU**；叠加 **VRAM+RAM 双级热池 + SHA-256 缓存秒过（`0.0s`）+ `Fast 5 (~4s)` 快筛**。 |
| **🎛️ DAW 毫秒排障 · 一麦多录 · 真实 VoIP** | 4 轨同轴排障时间轴（10ms 开口对齐 / 红 `×` 原位诊断 / A-B 循环 / `Tab` 盲切）、**4 步新手向导（真人开口同时录原声+多款变声虚拟麦）**、**PyAV `libopus` 真实 VoIP 弱网丢包仿真**、配对 Wilcoxon 显著性检验与 CI 发布门禁。 |

---

## 二、桌面端核心界面一览

<img src="docs/images/zh/06_aurora_live_stage.png" width="100%" alt="AI 极光声波实时评测控制台" />

<sub>▲ **AI 极光声波实时评测舞台**：30fps 多层流动声波 + 引擎流水线芯片墙（`⚡ 0.0s` 缓存秒过 / `✓` 完成 / `◉` 并行推理）与当前检查项实时解说</sub>

<details>
<summary><b>📸 展开查看更多界面（DAW 排障曲线 / MUSHRA 盲测 / 三层模型缓存 / 频谱与吞字诊断）</b></summary>

<br />

**1. DAW 级 4 轨同轴排障曲线（红 × 原位诊断 · 10ms 开口对齐 · A-B 循环）**
<img src="docs/images/zh/02_timeline_debug.png" width="100%" alt="DAW 级秒级排障曲线" />

**2. ITU-R BS.1534 MUSHRA 0–100 国际盲测与人耳自进化校准**
<img src="docs/images/zh/07_mushra_blind.png" width="100%" alt="ITU MUSHRA 0-100 盲测与自进化" />

**3. 三层瘦身模型缓存（11 核心 / 3 专项 / 7 归档旧版）· 一键清理旧版缓存 · 软件自动更新中心**
<img src="docs/images/zh/05_model_cache.png" width="100%" alt="三层模型缓存与版本中心" />

**4. 梅尔频谱对比与 9 项声学伪影 / ASR 逐字吞字诊断**
<img src="docs/images/zh/03_mel_spectrogram.png" width="100%" alt="梅尔频谱对比" />
<img src="docs/images/zh/04_diagnostics_asr.png" width="100%" alt="吞字与诊断报告" />

</details>

---

## 三、三层瘦身引擎矩阵（11 核心精锐 + 3 专项 + 7 归档）

| 分层 | 默认状态 | 包含引擎（共 21 套开源引擎 · 零污染存入 `models_cache/`） |
| :--- | :---: | :--- |
| **核心精锐（11 项 · ~4.96 GB）** | **默认全开** | **G1 自然度**：`UTMOSv2` · `微软 DistillMOS v7` · `SCOREQ ONNX`<br>**G2 声学抗噪**：`NISQA v2` · `微软 DNSMOS P.835` · `KTH DNSMOS Pro` · `TorchAudio SQUIM`<br>**G3 咬字清晰**：`Qwen3-ASR 0.6B`（30+ 语种 & 22 中文方言统一引擎）+ 声学清晰度融合<br>**G4 音色情感**：`CAM++ & F0` · `ReDimNet2-B6`（2026 抗 VoIP 声纹 + 去原声硬门控）· `emotion2vec+` |
| **专项选装（3 项）** | **按需启用** | 🎤 唱歌模式：`SingMOS-Pro` · `歌声宽域音准（65–1100Hz + 自动移调 + 12-TET）`<br>🛡️ 旗舰防伪：`Spectra-AASIST3`（2026 ASVspoof 5 声码器伪影检测 ONNX） |
| **归档旧版（7 项）** | **折叠关闭** | `WavLM-SV` · `Meta Audiobox` · `Whisper` · `FunASR Paraformer` · `AI 拟真检测` · `NISQA-TTS` · `SpeechBERT`（保留历史复现兼容；老用户可在「模型缓存」页一键清理释放约 `4.2 GB`） |

> **综合分档（满分 5.0）**：**`S 级` ≥ 4.30** ｜ **`A 级` ≥ 3.85** ｜ **`B 级` ≥ 3.30** ｜ **`C 级` < 3.30** · 预设：**`核心精锐 (11)`** / **`旗舰+防伪 (12)`** / **`经典 8 项`** / **`极速 5 (~4s)`** / **`唱歌专项 (11)`**。

---

## 四、快速开始（Windows & macOS）

### 方式 1：绿色便携包（推荐 · 无需 Git）
1. 前往 **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)** 下载对应系统压缩包：
   - **Windows**：`VoiceEvalLab-vX.Y.Z-Windows-Portable.zip` → 解压双击 **`VoiceEvalLab.exe`**（或新手向导 `VoiceTestWizard.exe`）
   - **macOS（M1–M4 / Intel）**：`VoiceEvalLab-vX.Y.Z-macOS.zip` → 解压双击 **`VoiceEvalLab.app`**
2. 首次启动会自动引导创建独立 `.venv` 并仅拉取约 `4.96 GB` 核心精锐模型；后续发新版时顶栏会自动提示 **`↑ 新版 vX.Y.Z`**，支持弹窗一键升级或导入离线更新包 ZIP。

### 方式 2：开发者源码运行
```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab

# Windows (自动配置 CUDA/DirectML 并生成本地 VoiceEvalLab.exe)
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1

# macOS (自动配置 Apple Silicon MPS/ANE 与 VoiceEvalLab.app)
bash scripts/setup_mac.sh
```

---

## 五、深入文档与社区

| 文档 | 内容说明 |
| :--- | :--- |
| **[架构、CLI、插件扩展与 CI 门禁](docs/ARCHITECTURE_AND_CLI.md)** | 完整目录说明、14 语种档案、VoIP 链路仿真参数、批量对标/盲测/CI 命令行与第 22 引擎插件接入指南 |
| **[录音采集与同源压测 SOP](docs/AUDIO_ACQUISITION_SOP_ZH.md)** | 真人一麦多录、虚拟声卡播录与 S1–S8 极限工况采录标准流程 |
| **[完整版本更新日志](docs/CHANGELOG.md)** | 从 `v0.8.0` 到 `v0.48.0` 的全部演进记录 |
| **[贡献指南](.github/CONTRIBUTING.md)** · **[第三方开源许可](docs/THIRD_PARTY_LICENSES.md)** | 开发协作规范、21 项开源引擎出处与 MIT 协议说明 |
