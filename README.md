<div align="center">

<img src="assets/voice_eval_lab.png" width="84" height="84" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**可复现、可校准的多引擎实时变声（VC）与语音质量评测实验室**<br>
*整合顶会开源模型、心理声学门控与 ITU MUSHRA 盲测校准，将“受控排序回归”与“真人盲测结果”分离记录，持续贴近真实人耳体验*

**简体中文** | [English](docs/i18n/README_EN.md) | [日本語](docs/i18n/README_JA.md) | [한국어](docs/i18n/README_KO.md) | [Русский](docs/i18n/README_RU.md) | [Português](docs/i18n/README_PT.md) | [Español](docs/i18n/README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.70.1-4B6BFB?style=flat-square)](docs/CHANGELOG.md)
[![Live Web Demo](https://img.shields.io/badge/Web%20Studio-Live%20Demo-6366F1?style=flat-square)](https://hzqedison.github.io/voice-eval-lab/)
[![Download](https://img.shields.io/badge/Download-Windows%20%7C%20macOS%20Releases-0F9D58?style=flat-square)](https://github.com/hzqedison/voice-eval-lab/releases/latest)
[![Core Elite](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-4B6BFB?style=flat-square)](#三21-引擎演进路线与三层瘦身架构1184-gb--496-gb)
[![Human Alignment](https://img.shields.io/badge/Alignment-ITU%20MUSHRA%20%2B%20Self--Evolving-6366F1?style=flat-square)](#一核心亮点为什么选-voice-eval-lab)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](LICENSE)

<br />

> **⚡ 开箱即用（免装 Git）**：前往 **[GitHub Releases 最新版](https://github.com/hzqedison/voice-eval-lab/releases/latest)** 下载 `Windows-Portable.zip` 或 `macOS.zip` → 解压双击 `VoiceEvalLab.exe` / `VoiceEvalLab.app` 即可启动，**支持桌面端弹窗一键自动更新（保留全部本地模型与历史记录）**。

<br />

<img src="docs/images/zh/01_compare_overview.png" width="100%" alt="Voice Eval Lab 对比评测主界面（专业模式）" />

<sub>▲ **专业模式（默认）对比评测总台（Cloud Indigo 主题）**：统一左侧 **云雾灰导航栏 + 电光蓝紫渐变胶囊**，顶栏常驻 **⚡ 专业模式 ↔ 🧭 引导模式** 无损切换胶囊、**权重与规则透明入口**、**11/11 核心模型就绪**、**软件更新提示**与 4 语种切换；同屏对比原声基准 Δ、四维能力雷达、AI 调优诊断、高清全榜对比长图一键复制与 `-22 dBFS` 等响度试听</sub>

</div>

---

## 一、核心亮点：为什么选 Voice Eval Lab？

| 核心能力 | 解决什么痛点 |
| :--- | :--- |
| **🌐 免下载 Web 工作台 & 21 引擎品牌墙** | 零外部依赖 5 页签网页端（[Web Studio](scripts/web_app.py) · [在线演示](https://hzqedison.github.io/voice-eval-lab/)）与桌面端全量统一：**双盲 A/B + ITU MUSHRA 二维校准闭环（3.5kHz 锚点 + Bradley-Terry Elo）**、DAW 秒级排障曲线、顶栏全局权重/规则弹窗与实时调参重算、**URL 锚点直达（`#latency` / `#blind/mushra` 等）**；**统一单目录 `results/web_cache/`**（支持 `--cache-dir`），支持**局域网 GPU 排队共享（`--host 0.0.0.0` + 口令）**与 **GitHub Pages 自动部署（[.github/workflows/pages.yml](.github/workflows/pages.yml)）**。 |
| **⏱️ 端到端变声延迟测速台（WASAPI QPC + 浏览器双麦 + 双轨 WAV）** | 内置网页第 5 页签 **延迟测速台（[vc_eval/latency/](vc_eval/latency/__init__.py)）**：本机访问提供 Windows `ctypes` WASAPI 物理麦 ↔ 虚拟变声麦双路 QPC 硬件采集（远端局域网默认安全隔离宿主机声卡）；**HTTPS / GitHub Pages 直接支持纯浏览器 Web Audio 双路采集与零占用 JS 互相关测速**；全平台支持 **60 秒 10 句提词器（`VEL-MIC-60-v1` / 兼容 `BM-MIC-60-v1`）**、双轨 WAV 上传与一键分享 `#latency` 锚点链接。 |
| **📏 12 项排序回归通过 (`0.0000` 漂移)** | 内置鲁棒共识离群抑制 + Peak-End 最坏窗与 DSP 共现护盾，在 12 项受控失效原型回归测试中确定性通过 **12/12（`0.0000` 重复漂移）**；该项用于回归防护，与独立进行的真人盲测对齐评估严格区分。 |
| **🎨 Cloud Indigo ↔ Obsidian Indigo 双主题与硬件走带** | 右上角一键瞬切 **Cloud Indigo（云雾晴蓝亮色，默认）↔ Obsidian Indigo（黑曜靛暗色母带室）**；底部升级为 `52px` **96-bin 实时波形拖拽走带栏 + `A/B` 瞬切试听**，并支持一键导出双主题 **声学实验室鉴定证书（Laboratory Acoustic Certificate）**。 |
| **🔀 专业 ↔ 引导统一侧栏无损切换** | **⚡ 专业模式（默认 6 页工作台）** 与 **🧭 引导模式（①导入→②盲测→③机器评测→④结论 4 步流水线）** 共用左侧 **云雾导航栏（Cloud Mist Sidebar）+ 电光蓝紫渐变胶囊**，右上角随时无损互切，`340ms` 毛玻璃缓冲过渡，导入样本与结果自动同步，小白与资深工程师各取所需。 |
| **🎯 11 核心精锐引擎（~4.96 GB）** | 精选 11 项零重叠 SOTA 引擎（含 `UTMOSv2`、`DistillMOS`、`SCOREQ`、`DNSMOS Pro`、`Qwen3-ASR 0.6B` 一统 30+ 语种与 22 方言、`ReDimNet2-B6`、`emotion2vec+`），默认体积较 21 全量直降 **58%**，并保留 3 项专项与 7 项归档旧版按需启用。 |
| **🛡️ 15 条心理声学否决（Web 17 项护盾）+ 短板拖拽 + 去原声硬门控** | 专治实时变声顽疾：**少变声/原声透传硬封顶（`G1 3.30 / G2 2.60`，支持同声线微美化切换）**、**Praat 线性 `CPPS` 沙哑气声（含原声保护/歌声 BGM 豁免）**、**`8–35 Hz` 块泵浦**、**数字削波**、**片头尾 VAD 切音**、**三引擎交叉尾部崩塌**、**非补偿性短板拖拽（`bottleneck_drag`）**、输入码率/采样率不对等公平性告警、金属刺耳、声码器电音蜂鸣、八度跳变破音与 2ms 咔嗒；支持 **🗣️ 说话 / 🎤 唱歌** 双领域路由。 |
| **🧠 正交二维盲测 + ITU MUSHRA 自进化** | 内置桌面端与零后端网页版 **ITU-R BS.1534 MUSHRA**（支持**自然度/纯净度 vs 目标音色贴合度正交二维解耦** + **5 档快捷 / 0–100 精评 / 7.0 kHz 中锚点**），通过 **Davidson Bradley-Terry Elo + 有序 Gwet's AC2 + Group-CV 门禁** 持续对齐真实人耳。 |
| **⚡ GPU / NPU / Apple Silicon 抗爆显存与内存提速** | Windows 自动协同 **CUDA FP16 + DirectML / Intel OpenVINO / 骁龙 QNN NPU**，搭载**实时空闲显存防换页护盾 + Web 60 秒空闲显存自动回收**；macOS Apple Silicon 优化 **MPS 水位线串行调度 + CoreML 动态形状隔离防 OOM**，叠加 **VRAM+RAM 双级热池 + SHA-256 缓存秒过（`0.0s`）+ `Fast 5 (~4s)` 快筛**。 |
| **🧪 MVC2 本地工作台 & 匿名 ACP AI 盲听** | 新增持久化 SQLite 本地工作台（[scripts/local_run.py](scripts/local_run.py) · 6 路由 + Voxcore 干声试听渲染 + 断点失败恢复）、匿名 ACP AI 盲听与纯本地双轨风险筛查（[scripts/ai_listen.py](scripts/ai_listen.py)），以及严格 `CSP` 防剧透离线听评包（[listening.html](vc_eval/web/static/listening.html)），支持桌面端与 Web 一键导出/导入。 |
| **🎛️ DAW 毫秒排障 · 断点续评 · 真实 VoIP** | 4 轨同轴排障时间轴 + **0–16 kHz `A−B` 残差频谱点击试听**、**4 步测试向导（硬件线损基线校准与 S1–S8 全场景压测生成）**、**PyAV `libopus` 5%/10% 突发丢包仿真**、**大批量断点续评 + 5-Sheet Excel 汇报包**、Holm-Bonferroni 显著性检验与 CI 门禁。 |

---

## 二、桌面端核心界面一览（11 大实战场景）

<img src="docs/images/zh/10_dark_obsidian.png" width="100%" alt="Voice Eval Lab 黑曜石暗黑母带室主题" />

<sub>▲ **Obsidian Indigo（黑曜靛暗黑主题）**：全界面、4 维雷达、DAW 曲线与诊断卡均按暗室母带工作流重新调校，配合底部 **96-bin 波形走带栏 + `A/B` 瞬切**；右上角日/夜胶囊零闪烁瞬切，导出 **声学实验室鉴定证书**：</sub>

<img src="docs/images/zh/11_lab_certificate.png" width="100%" alt="声学实验室评测鉴定证书" />

<br />

<img src="docs/images/zh/08_guided_workflow.png" width="100%" alt="Voice Eval Lab 引导模式 4 步流水线" />

<sub>▲ **🧭 引导模式 · 4 步质量流水线**：统一左侧云雾导航栏（电光蓝紫渐变激活态）+ 顶部 4 步状态栏，一次导入音频或批量目录即可串行完成盲测、权重校准与最终结论，右上角胶囊随时与经典 **⚡ 专业模式** 互切</sub>

<br />

<img src="docs/images/zh/06_aurora_live_stage.png" width="100%" alt="AI 发光粒子能量环实时评测控制台" />

<sub>▲ **AI 发光粒子能量圆环实时评测舞台**：电光蓝紫旋转粒子能量环 + 三列白色指标甲板 + 引擎流水线芯片墙（`⚡ 0.0s` 缓存秒过 / `✓` 完成 / `◉` 并行推理）与当前检查项实时解说</sub>

<details>
<summary><b>📸 展开查看全部 6 大深度页面（批量显著性与门控 / 二维正交 MUSHRA / 0–16 kHz 残差频谱 / DAW 排障 / 模型缓存 / 吞字诊断）</b></summary>

<br />

**1. 批量多竞品对标：一体式顶部合并 KPI 卡 · 去竖线宽松表格 · Holm-Bonferroni 统计显著性 · De-ID / S8 门控 · 5-Sheet Excel**
<img src="docs/images/zh/09_batch_significance.png" width="100%" alt="批量对标与统计显著性门控" />

**2. ITU-R BS.1534 MUSHRA 正交二维解耦（自然度 vs 音色贴合度）+ 7.0 kHz 中锚点与人耳自进化**
<img src="docs/images/zh/07_mushra_blind.png" width="100%" alt="ITU MUSHRA 正交二维盲测" />

**3. 0–16 kHz 全频梅尔频谱对比与 `A − B` 能量差值残差热力图（点击画面任意时刻试听）**
<img src="docs/images/zh/03_mel_spectrogram.png" width="100%" alt="0-16 kHz 梅尔频谱与 A-B 残差热力图" />

**4. DAW 级 4 轨同轴排障曲线（红 × 原位诊断 · 10ms 开口对齐 · A-B 循环）**
<img src="docs/images/zh/02_timeline_debug.png" width="100%" alt="DAW 级秒级排障曲线" />

**5. 三层瘦身模型缓存（11 核心 / 3 专项 / 7 归档旧版）· 异构加速切换 · 软件自动更新中心**
<img src="docs/images/zh/05_model_cache.png" width="100%" alt="三层模型缓存与版本中心" />

**6. 9 项声学伪影明细与多语种 ASR 逐字吞字/错音 Diff 诊断**
<img src="docs/images/zh/04_diagnostics_asr.png" width="100%" alt="吞字与声学诊断报告" />

</details>

---

## 三、21 引擎演进路线与三层瘦身架构（`11.84 GB → ~4.96 GB`）

Voice Eval Lab 并非拍脑袋凑模型，而是历经 **v0.8 → v0.50** 实测 **21 套行业开源引擎** 后，基于真实人耳相关性与速度/体积复盘，主动完成 **「去重换代、优胜劣汰」**——将默认下载体积直降 **58%**，同时区分度更锐利（所有已淘汰旧版代码仍完整归档保留，支持一键复现历史评测）：

```mermaid
flowchart LR
    subgraph LEG["📦 早期已用 · 已归档替代（7 项 · 默认关闭）"]
        direction TB
        L1["FunASR Paraformer-zh (953 MB)<br/>OpenAI Whisper (1.85 GB)<br/>CMU SpeechBERT (386 MB)"]
        L2["Meta Audiobox (793 MB · 15.6s/次)<br/>TU Berlin NISQA-TTS"]
        L3["Microsoft WavLM-SV (386 MB)<br/>分数天花板扎堆 · 易误封顶"]
        L4["AI 拟真检测 MelodyMachine (361 MB)"]
    end

    subgraph NEW["🚀 2026 核心精锐（11 项默认 · ~4.96 GB）& 专项（3 项）"]
        direction TB
        N1["Qwen3-ASR 0.6B (1.5 GB)<br/>一统 30+ 语种 & 22 中文方言 + 声学清晰度"]
        N2["UTMOSv2 · 微软 DistillMOS v7 · SCOREQ ONNX<br/>更快 · 零重叠 · 高人耳相关"]
        N3["ReDimNet2-B6 (2026 抗 VoIP 声纹) + CAM++ & F0<br/>精准音色稳定与去原声硬门控"]
        N4["Spectra-AASIST3 (2026 ASVspoof 5 · 专项选装)"]
        N5["长期保留无重叠核心（5 项 + 唱歌 2 项）<br/>NISQA v2 · DNSMOS · DNSMOS Pro · SQUIM · emotion2vec+<br/>🎤 唱歌专项：SingMOS-Pro · 歌声宽域音准 (65–1100Hz)"]
    end

    L1 -->|"省 1.7 GB · 多语统一"| N1
    L2 -->|"提速 15s+ · 去共线"| N2
    L3 -->|"防误伤 · 抗压缩"| N3
    L4 -->|"新一代 ASVspoof 5"| N4

    classDef legacy fill:#F1F3F4,stroke:#9AA0A6,stroke-dasharray: 4 3,color:#5F6368
    classDef core fill:#F2F7FF,stroke:#4B6BFB,stroke-width:1.5px,color:#3B5BDB
    classDef spec fill:#E6F4EA,stroke:#137333,stroke-width:1.5px,color:#137333
    class L1,L2,L3,L4 legacy
    class N1,N2,N3,N5 core
    class N4 spec
```

| 演进维度 | 曾经使用（已归档旧版 7 项） | 迭代换代理由 | 当前默认 / 专项主力（11 核心 + 3 专项） |
| :--- | :--- | :--- | :--- |
| **G1. 自然度听感** | `Meta Audiobox` · `NISQA-TTS` | `Audiobox` 体积大且最慢（`15.6s/次`）、方差最小；`NISQA-TTS` 与主干高度共线 | **`UTMOSv2`** · **`微软 DistillMOS v7`** · **`SCOREQ ONNX`**<br>🎤 唱歌专项：**`SingMOS-Pro`** ｜ 🛡️ 防伪专项：**`Spectra-AASIST3`**（替代老 `AI 拟真检测`） |
| **G2. 声学抗噪** | *无淘汰，全部高互补保留* | 去闷 / 底噪 / 稳定性方差 / 信号级 PESQ-STOI 各司其职 | **`NISQA v2`** · **`微软 DNSMOS P.835`** · **`KTH DNSMOS Pro`** · **`TorchAudio SQUIM`** |
| **G3. 咬字清晰** | `FunASR Paraformer` · `OpenAI Whisper` · `SpeechBERT` | 原 3 套共占 `3.2 GB` 且中/海外割裂 | **`Qwen3-ASR 0.6B`**（单模型统一 30+ 语种与 22 中文方言）+ 声学清晰度融合 |
| **G4. 音色情感** | `WavLM-SV` | 实测分数天花板扎堆（均值 `4.83`）且易触发去原声误封顶 | **`ReDimNet2-B6`**（2026 抗 VoIP 声纹）· **`CAM++ & F0`** · **`emotion2vec+`**<br>🎤 唱歌专项：**`歌声宽域音准`**（65–1100Hz + 自动移调 + 12-TET） |

> **综合分档（满分 5.0）**：**`S 级` ≥ 4.30** ｜ **`A 级` ≥ 3.85** ｜ **`B 级` ≥ 3.30** ｜ **`C 级` < 3.30** · 预设：**`核心精锐 (11)`** / **`旗舰+防伪 (12)`** / **`经典 8 项`** / **`极速 5 (~4s)`** / **`唱歌专项 (11)`**。  
> **新老用户兼容**：新用户默认只拉取 **11 核心精锐（~4.96 GB）**，「模型管理」页默认仅展示 **当前在用 (14)**；老用户可在「已归档旧版 (7)」查看替代关系或一键清理旧权重释放约 `4.2 GB`。

---

## 四、快速开始（Windows & macOS）

### 方式 1：绿色便携包（推荐 · 无需 Git）
1. 前往 **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)** 下载对应系统压缩包：
   - **Windows**：`VoiceEvalLab-vX.Y.Z-Windows-Portable.zip` → 解压双击 **`VoiceEvalLab.exe`**（或新手向导 `VoiceTestWizard.exe`）
   - **macOS（M1–M4 / Intel）**：`VoiceEvalLab-vX.Y.Z-macOS.zip` → 解压双击 **`VoiceEvalLab.app`**（Apple Silicon M1–M4 原生启用 MPS GPU + CoreML ANE 加速与全量 11 核心精锐含 Qwen3-ASR；Intel `x86_64` Mac 自动走 `torch 2.2.2` + `numpy<2` + `transformers 4.49` CPU 兼容模式，ASR 自动回退为 `FunASR`/`Whisper`；追求更快测速推荐使用局域网 Web 版）
2. 首次启动会自动引导创建独立 `.venv` 并仅拉取约 `4.96 GB` 核心精锐模型；后续发新版时顶栏会自动提示 **`↑ 新版 vX.Y.Z`**，支持弹窗一键升级或导入离线更新包 ZIP。

### 方式 2：开发者源码运行
```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab

# Windows (自动配置 CUDA/DirectML 并生成本地 VoiceEvalLab.exe)
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1

# macOS (M1–M4 自动开启 MPS/ANE；Intel x86_64 自动启用 CPU 兼容约束与 FunASR/Whisper 回退)
bash scripts/setup_mac.sh
```

---

## 五、深入文档与社区

| 文档 | 内容说明 |
| :--- | :--- |
| **[架构、CLI、插件扩展与 CI 门禁](docs/ARCHITECTURE_AND_CLI.md)** | 完整目录说明、双模式工作台、14 语种档案、VoIP 链路仿真参数、批量对标/盲测/CI 命令行与第 22 引擎插件接入指南 |
| **[录音采集与同源压测 SOP](docs/AUDIO_ACQUISITION_SOP_ZH.md)** | 真人一麦多录、虚拟声卡播录与 S1–S8 极限工况采录标准流程 |
| **[完整版本更新日志](docs/CHANGELOG.md)** | 从 `v0.8.0` 到 `v0.70.1` 的全部演进记录 |
| **[MVC2 本地评测工作台与 AI 盲听规范](docs/mvc2-evaluation/README.md)** | 持久化本地工作台（[scripts/local_run.py](scripts/local_run.py)）、双轨同步复听、声学时间轴疑点与人工评价证据、匿名 ACP AI 盲听（[scripts/ai_listen.py](scripts/ai_listen.py)）与离线试听包（[listening.html](vc_eval/web/static/listening.html)） |
| **[贡献指南](.github/CONTRIBUTING.md)** · **[第三方开源许可](docs/THIRD_PARTY_LICENSES.md)** | 开发协作规范、21 项开源引擎出处与 MIT 协议说明 |
