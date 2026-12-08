<div align="center">

<img src="assets/voice_eval_lab.png" width="88" height="88" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**插件化多引擎 · 跨语种语音客观评测实验室**  
*面向实时变声（VC）、语音合成（TTS）与海外多语种语音产品，让客观评测分数真正贴近人的真实耳朵*

[![Engines](https://img.shields.io/badge/Open--Source%20Engines-11%20Models%20%C2%B7%208%20Orgs-1A73E8?style=flat-square)](#四内置-11-大开源评测引擎全景)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20(M1--M4%20%26%20Intel)-137333?style=flat-square)](#六开箱即用windows--macos-双平台)
[![Languages](https://img.shields.io/badge/Languages-ZH%20%C2%B7%20EN%20%C2%B7%20JA%20%C2%B7%20KO%20%C2%B7%2099%2B-F9AB00?style=flat-square)](#五国内中文与海外多语种测评方案)
[![Determinism](https://img.shields.io/badge/Reproducibility-0.0000%20Zero%20Drift-0F9D58?style=flat-square)](#二为什么需要-voice-eval-lab)
[![Cache](https://img.shields.io/badge/Model%20Cache-100%25%20Local%20%C2%B7%20Zero%20C%3A%5C%20Pollution-5F6368?style=flat-square)](#七零污染本地缓存与版本锁定)
[![License](https://img.shields.io/badge/License-MIT-4285F4?style=flat-square)](LICENSE)

[核心亮点](#一核心亮点) · [痛点与方案](#二为什么需要-voice-eval-lab) · [界面全景导览](#三桌面端全景界面导览) · [11 大引擎矩阵](#四内置-11-大开源评测引擎全景) · [多语种支持](#五国内中文与海外多语种测评方案) · [快速上手](#六开箱即用windows--macos-双平台) · [插件扩展](#八插件化扩展1-个文件接入第-12-引擎) · [AI 排障与 CLI](#九研发-ai-排障与命令行-cli)

<br />

<img src="docs/images/01_compare_overview.png" width="100%" alt="Voice Eval Lab 对比评测主界面" />

<sub>▲ Google Material 3 极简桌面工作台：原声基准对照、S/A/B/C 分级排名、四维能力雷达图、实时语种切换、底部「等响度试听」与一键导出 AI 排障日志</sub>

</div>

---

## 一、核心亮点

- **11 大权威开源引擎交叉印证**：汇聚东京大学、德国柏林工大（TUB）、Meta、微软研究院、PyTorch、OpenAI、阿里达摩院、Sony/Surrey（NeurIPS）等 **8 家顶级机构的独立开源项目**，从「自然度、声学重建、清晰不吞字、音色稳定与情感保真」4 大维度综合打分，彻底告别单一模型偏科。
- **深度对齐人耳心理声学听感**：
  - **有效语音帧门控**：所有滑窗引擎自动跳过录前/句间静音段，杜绝“开头静音 3 秒导致自然度误报 0.5 分”的经典失真；
  - **最差 20% 尾部惩罚（`p20`）**：贴合人耳对瞬间电音/破音的“短板放大效应”，不再被 30 秒长音频的平均值掩盖；
  - **全频段有效带宽拆穿假 48kHz**：自动测算 98% 能量有效带宽（`effective_bw98_hz`）与语调动态（`f0_dynamic_std_st`），一眼识破“壳子是 48kHz 实际高频闷罐”与“无感情机械棒读”；
  - **内置「等响度试听」**：播放器默认按有效人声响度自动对齐至 `-22 dBFS`，并在响度差 ≥ 5 dB 时主动提醒，消除人工盲听时“大声更占便宜”的心理偏差。
- **100% 离线确定性零漂移**：修复上游随机裁切与推理态 mixup 抖动，**同一批音频正序/反序/跨天复跑，全部 86 项数值指标误差严格 `0.0000`**；本地模型加载 0 网络请求，完全断网也能秒跑。
- **国内中文 & 海外 99 语种原生切换**：内置「测评语种档案（Language Profile）」，切至英语/日语/韩语/海外多语时自动停用纯中文 ASR、启用 **OpenAI Whisper-small**，英文/欧语自动算词错率 **WER**，中/日/韩自动算字错率 **CER**。
- **插件化 N 引擎架构**：新增第 12、13、20 个开源引擎只需往 [`vc_eval/engines/`](vc_eval/engines/) 放入 **1 个插件文件**，GUI 勾选框、明细表、本地缓存管理、远端版本检更、双盲校准与 AI 日志全自动发现生效。
- **开箱即用 · 双平台原生启动**：提供 Windows 原生 **[`VoiceEvalLab.exe`](VoiceEvalLab.exe)**（无黑框闪烁，支持拖拽音频到图标启动）与 macOS 原生 **[`VoiceEvalLab.app`](VoiceEvalLab.app)**（支持 Apple Silicon M1–M4 MPS 加速与 Intel Mac）。

---

## 二、为什么需要 Voice Eval Lab？

在做实时变声（VC）和语音合成（TTS）评测时，常规脚本和单一 MOS 模型经常出现 **“机器分很高，人耳一听却很怪”** 的脱节。本工具专门针对这 6 大行业痛点做了工程化求解：

| 常见评测痛点 | 传统单模型 / 脚本的局限 | Voice Eval Lab 的工程化解法 |
| :--- | :--- | :--- |
| **1. 单模型偏科与刷分** | 只看 UTMOS 或 DNSMOS，降噪过猛变“闷罐/机械音”反而拿高分 | **4 组 11 引擎交叉印证**（UTMOSv2 + NISQA-TTS + Meta Audiobox + SCOREQ + 声学 + ASR + 声纹 + 情感） |
| **2. 静音段拉垮分数** | 录音开头/结尾几秒静音被送进滑窗，报出假的 0.4 分崩溃低谷 | 统一接入 **25ms 有效语音帧活动率门控**，只评真实发声切片 |
| **3. 瞬间电音被平均掉** | 30 秒音频里有 3 秒明显电音破音，整段均值依旧好看 | `UTMOSv2` / `SCOREQ` 引入 **`0.78 均值 + 0.22 最差 p20`**，同时在秒级曲线标红叉点击跳听 |
| **4. 假高采样发闷 & 机械棒读** | 48kHz 封装但声码器 4kHz 以上全糊；发音清晰但毫无起伏 | 自动计算 **98% 有效带宽**、**梅尔频谱对比** 与 **F0 半音动态活力守卫**，超阈值直接红字告警 |
| **5. 盲听“大声占便宜”** | 竞品音量比自家大 6 dB，人工盲听下意识觉得更饱满清晰 | 底部播放器内置 **「✓ 等响度试听」**（统一对齐至 `-22 dBFS`），盲听投票与客观榜公平对标 |
| **6. 海外多语误用中文模型** | 拿英文变声跑中文 ASR，乱转出一堆中文字符直接把总分拉爆 | **测评语种档案自动路由**：海外语种自动关闭纯中文 FunASR，无缝切换 Whisper 99 语种 WER/CER |

### 核心评测流水线架构

```mermaid
flowchart LR
    A["音频输入\n原声 / 多候选变声 / 批量目录"] --> B["标准化解码 & 全频段 DSP\n有效响度 · 底噪 · 98% 带宽 · F0 动态"]
    B --> C{"语种档案路由\nzh / en / ja / ko / global"}
    C --> G1["G1 自然度与听感 (30%)\nUTMOSv2 · NISQA-TTS\nMeta Audiobox · SCOREQ"]
    C --> G2["G2 声学与抗噪 (30%)\nNISQA v2 · DNSMOS\nTorchAudio SQUIM"]
    C --> G3["G3 清晰度不吞字 (20%)\nFunASR 中文 CER\nWhisper 99 语种 WER/CER"]
    C --> G4["G4 稳定·去原声·情感 (20%)\nCAM++ · F0 韵律\nemotion2vec+"]
    G1 & G2 & G3 & G4 --> D["心理声学尾部融合 (p20)\n0.0000 确定性汇总评分"]
    D --> E["输出交付\nS/A/B/C 分级 · 雷达图 · 秒级曲线\n梅尔频谱 · Excel · AI 排障日志"]
```

---

## 三、桌面端全景界面导览

软件采用 **Google Material 3** 极简视觉语言与底部常驻主按钮布局，笔记本小屏也能完整显示全部操作，分为 **5 大核心页面**：

### 1. 对比评测（主工作台）
支持 **「模式一：原声 vs 多变声」**（同时测去原声彻底度、原声韵律/情绪保真度）与 **「模式二：多变声直接 PK」**（无原声直接横向评测多款竞品）。左侧支持拖入音频、切换测评语种、展开参考文案/热词与自由勾选引擎；右侧提供 **6 个递进式分析子页**：

#### ▸ 概览与雷达 · 引擎明细 · 权重调优
- 顶部一句话白话结论（直接指出领先维度、分差、去原声风险与响度差异提醒），下方展示 **S / A / B / C 评级总榜** 与 **四维能力雷达图**，并支持在【权重调优】拖动滑块实时重算排名（无需重跑模型）。

#### ▸ 秒级排障曲线（点击低谷直接跳秒试听）
<img src="docs/images/02_timeline_debug.png" width="100%" alt="秒级排障曲线" />

- 双轨呈现 **UTMOSv2 自然度时间轴** 与 **CAM++ 音色一致性时间轴**，自动用红叉 `×` 标出电音破音、断层、中途变调/串音低谷；**在曲线上任意位置单击，底部播放器立刻跳转到那一秒复听**，算法定位问题省时 90%。

#### ▸ 梅尔频谱对比（一眼看穿高频发闷与底噪泄漏）
<img src="docs/images/03_mel_spectrogram.png" width="100%" alt="梅尔频谱对比" />

- 切换到【梅尔频谱】自动渲染双样本 `0–8 kHz` 高清频谱对比。如上图所示：上方 `候选方案 v2.4` 高频饱满、停顿处底噪纯黑；下方 `基线方案 v2.1` 在 `3.7 kHz` 以上明显截断发闷且停顿区间残留紫色底噪——视觉证据比数字更直观。

#### ▸ 吞字与诊断报告（ASR 逐字标红 + 声学告警 + 秒级切片）
<img src="docs/images/04_diagnostics_asr.png" width="100%" alt="吞字与诊断报告" />

- 同屏汇集 **有效响度、底噪、98% 有效带宽、语调动态（st）、情感标签与保真度、低/中/高频能量占比**，逐字标红 `吞字 / 错音 / 漏词` Diff，并列出红色 **声学与听感告警** 与琥珀色 **秒级异常切片**。

---

### 2. 批量对标 & 3. 双盲校准 & 4. 历史记录
| 页面 | 适用角色 | 核心工作流 |
| :--- | :--- | :--- |
| **批量对标** | 产品 / 测试 | 拖入多个版本或竞品目录（如 `ours_v2/`、`competitor_a/`），按统一语种与引擎一键跑完全量测试集，自动汇总均值榜并导出多 Sheet Excel 报告 |
| **双盲校准** | 产品 / 算法 | 自动隐藏文件名并随机打乱为 `神秘声音 A / B`，配合底部 **等响度试听** 进行纯盲听投票；揭晓人工胜率，实时排行 **11 个开源引擎各自与人耳盲听的一致率**，一键拟合最贴合团队听感的专属权重 |
| **历史记录** | 研发 / 产品 | 自动归档每次评测快照与版本指纹；按住 `Ctrl` / `Cmd` 选中任意 2 条历史记录，一键生成跨版本回归对比与 AI 排障日志（若两次语种或模型版本不一致自动高亮警示） |

---

### 5. 模型缓存与版本中心
<img src="docs/images/05_model_cache.png" width="100%" alt="模型缓存与版本中心" />

- 集中展示本机硬件加速状态（Windows NVIDIA CUDA / macOS Apple Silicon MPS / CPU）、HuggingFace 智能国内镜像切换（`auto / hf-mirror.com / official`）、全部 **11 个开源引擎的适用语种标签、本地锁定版本号、体积与缓存位置**；支持 **一键联机检更**、**按需同步新权重** 与 **一键拉取仓库最新代码与新引擎**。

---

## 四、内置 11 大开源评测引擎全景

本项目将业内 **8 家顶级机构/高校的 11 套独立开源模型** 按 **4 大能力组** 归一化至 `1.0–5.0` 统一标尺（默认权重 `30% / 30% / 20% / 20%`，可滑块微调或双盲校准）：

### G1. 自然度与听感质感（默认 30%，4 方交叉印证）

| # | 引擎名称 | 来源机构 / 上游项目 | 适用语种 | 测什么 & 填补什么盲区 |
| :---: | :--- | :--- | :---: | :--- |
| **1** | **UTMOSv2** | 东京大学 Sarulab · `sarulab-speech/UTMOSv2` | 多语 (英中日强) | VoiceMOS 国际冠军：综合自然度 MOS、电音与机械合成味；4s 确定性滑窗 + `p20` 尾部惩罚，输出秒级波动曲线 |
| **2** | **NISQA-TTS** | 德国柏林工大 (TUB) · `gabrielmittag/NISQA` | 多语 (英语强) | 专攻合成/变声语料的 TTS 自然度分支，对机械朗读感和声码器伪影极敏感 |
| **3** | **Meta Audiobox** | Meta Research · `facebook/audiobox-aesthetics` | **全球通用** | Meta 2025 开源音频美学模型，衡量制作质感 `PQ` 与听感愉悦度 `CE`（原生支持 CUDA & macOS MPS） |
| **4** | **SCOREQ (ONNX)** | Sony / Univ. of Surrey (NeurIPS) · `santi-pdp/scoreq` | **全球通用** | NeurIPS 对比学习音质评估（纯 ONNX 多线程推理），面对未见过的变声伪影与海外语种泛化极稳 + `p20` 惩罚 |

### G2. 声学重建与抗噪洁净（默认 30%，3 方全语言无关）

| # | 引擎名称 | 来源机构 / 上游项目 | 适用语种 | 测什么 & 填补什么盲区 |
| :---: | :--- | :--- | :---: | :--- |
| **5** | **NISQA v2** | 德国柏林工大 (TUB) · `gabrielmittag/NISQA` | **全球通用** | 通信级多维音质：去闷罐频响 `COL`、防卡顿断层 `DIS`、抗底噪 `NOI`、响度 `LOUD` |
| **6** | **微软 DNSMOS P.835** | 微软研究院 · `microsoft/DNS-Challenge` | **全球通用** | ITU-T P.835 实时语音降噪标准（ONNX），拆分人声信号质量 `SIG` 与背景洁净度 `BAK` |
| **7** | **TorchAudio SQUIM** | PyTorch / Meta 官方 · `pytorch/audio` | **全球通用** | 无参考信号级预测经典通信指标：`PESQ`、`STOI` 可懂度与 `SI-SDR` 信噪比 |

### G3. 清晰度与不吞字（默认 20%，按语种自动路由）

| # | 引擎名称 | 来源机构 / 上游项目 | 适用语种 | 测什么 & 填补什么盲区 |
| :---: | :--- | :--- | :---: | :--- |
| **8** | **FunASR Paraformer-zh** | 阿里达摩院 · `modelscope/FunASR` | **仅中文** | 中文高精度 ASR（支持业务热词），计算精确字错率 **CER** 与逐字 `吞字/错音` Diff；切换海外语种时自动关闭 |
| **9** | **OpenAI Whisper** | OpenAI · `openai/whisper-small` | **海外 99 语种** | 切换 `英语/日语/韩语/海外多语` 时自动启用：英/欧美语种按词错率 **WER** 标出 `漏词/错词`，日韩按 **CER** 标出吞字 |

> 未提供参考文案时，G3 自动回退到语言无关的 `DNSMOS SIG + SQUIM STOI` 信号清晰度组合，并仍保留 ASR 自动转写供人工核对。

### G4. 音色稳定 · 去原声 · 韵律与情感保真（默认 20%）

| # | 引擎名称 | 来源机构 / 上游项目 | 适用语种 | 测什么 & 填补什么盲区 |
| :---: | :--- | :--- | :---: | :--- |
| **10** | **CAM++ & F0 韵律** | 阿里达摩院 · `modelscope/3D-Speaker` + `librosa` | 通用 (偏中文声纹) | CAM++ 测段内音色一致性（防中途变调跳音）与模式一下原声去除彻底度；搭配跨性别 F0/能量韵律相关性 |
| **11** | **emotion2vec+** | 中科大 / 阿里达摩院 · `ddlBoJack/emotion2vec` | **全球多语情感** | 9 类普世情感 768 维表征：模式一测原声情绪保留度，模式二测段内情绪连贯度 + 语调动态防棒读守卫 |

> **综合技术分评级参考（满分 5.0）**：  
> **`S 级` ≥ 4.30**（接近真人自然度） ｜ **`A 级` ≥ 3.85**（商用优秀水准） ｜ **`B 级` ≥ 3.30**（基本可用，有可听瑕疵） ｜ **`C 级` < 3.30**（存在明显问题，需重点优化）

---

## 五、国内中文与海外多语种测评方案

在主界面左侧控制栏顶部切换 **「测评语种」** 即可一键适配国内外业务线：

| 语种档案 | 代码 | 自动启用的 ASR 引擎 | 差错率指标 | 默认激活引擎数 | 适用业务场景 |
| :--- | :---: | :--- | :---: | :---: | :--- |
| **中文** | `zh` | FunASR Paraformer-zh | 字错率 **CER** | 10 / 11 | 国内实时变声、直播/游戏语音、中文 TTS |
| **英语** | `en` | OpenAI Whisper-small | 词错率 **WER** | 10 / 11 | 欧美海外版变声、英文配音/客服合成 |
| **日语** | `ja` | OpenAI Whisper-small | 字错率 **CER** | 10 / 11 | 日区语音产品、二次元/VTuber 变声 |
| **韩语** | `ko` | OpenAI Whisper-small | 字错率 **CER** | 10 / 11 | 韩区语音产品与实时变声 |
| **海外多语** | `global` | OpenAI Whisper-small (Auto) | 词错率 **WER** | 10 / 11 | 西/法/德/葡/东南亚等 99 语种混测 |

- **11 个引擎中有 10 个全球通用**：`UTMOSv2`、`NISQA-TTS`、`Meta Audiobox`、`SCOREQ`、`NISQA v2`、`DNSMOS`、`SQUIM`、`Whisper`、`emotion2vec+`、`F0 韵律` 在海外英语及多语种下均表现优异；
- 每次评测自动将 `language` 档案写入 `*_ai_debug.json` 与历史快照，跨版本对比时若语种不同会自动提醒，避免口径错配。

---

## 六、开箱即用（Windows & macOS 双平台）

```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab
```

### Windows 10 / 11（支持 NVIDIA CUDA 显卡加速 / CPU）
1. 直接双击项目根目录 **[`VoiceEvalLab.exe`](VoiceEvalLab.exe)**（可固定到任务栏/桌面，无黑框闪烁，支持将多个音频文件直接拖到 `.exe` 图标上启动对比）。
2. 首次启动若检测到尚无 `.venv`，弹窗确认后自动调用 [`setup.ps1`](setup.ps1) 完成 Python 3.12、国内镜像自动探测（清华源 + `hf-mirror.com`）、CUDA/CPU PyTorch 与依赖安装，装完自动打开主界面。

### macOS（支持 Apple Silicon M1/M2/M3/M4 MPS 加速 & Intel Mac）
1. 在 Finder 中双击 **[`VoiceEvalLab.app`](VoiceEvalLab.app)**（可拖入程序坞 Dock），首次运行自动引导 [`setup_mac.sh`](setup_mac.sh)；或终端手动安装：
   ```bash
   bash setup_mac.sh
   open VoiceEvalLab.app
   ```
2. 若首次双击遇到 macOS 未签名弹窗，右键 `VoiceEvalLab.app` → **打开**（或执行 `xattr -cr VoiceEvalLab.app`）即可放行。

---

## 七、零污染本地缓存与版本锁定

- **100% 本地闭环，绝不污染系统盘**：全部 11 个引擎权重严格集中保存在项目目录下的 **`models_cache/`**（不向 Windows `C:\Users\<user>\.cache` 或 macOS `~/.cache` 写入任何模型文件）。
- **团队离线秒拷即用**：在软件第 5 页 **【模型缓存】** 点击「补齐 / 同步最新模型」一次拉全后，直接把 `models_cache/` 文件夹拷贝给同事或离线评测机，即可 0 网络请求秒跑。
- **默认锁版本 + 显式检更**：客观评测工具严禁后台静默换模型（否则新旧历史分数不可比）。本工具平时锁定本地 `manifest.json` 记录的 Commit SHA 保证 100% 可复现；需要升级时点击 **【检查全部更新】**，逐一比对 HuggingFace / ModelScope / GitHub 与本仓库远端更新后按需同步。

---

## 八、插件化扩展（1 个文件接入第 12 引擎）

全部引擎由 [`vc_eval/engines/`](vc_eval/engines/) 自动扫描注册。接入新模型只需 2 步，**零修改 GUI 与主调度器代码**：

1. 在 `vc_eval/engines/` 下新建插件文件（例如 `p12_aasist.py`），继承 [`BaseEnginePlugin`](vc_eval/engines/base.py) 并声明 `EngineSpec`（引擎名、所属组、适用语种、缓存检查逻辑、归一化分列）与 `run_stage()` / `normalize_scores()`；
2. 在 [`config.yaml`](config.yaml) 的 `engines` 与 `sub_weights` 中补充默认开关与子权重。

### 扩展生态路线图（Roadmap · 欢迎 PR 共建）
- [ ] **`WeSpeaker (VoxCeleb)`**：国际多语种声纹模型，与 CAM++ 互补加强欧美/小语种去原声与音色稳定分辨
- [ ] **`AASIST / SSL-Anti-Spoofing`**：AI 合成与声码器伪影反检测（量化“有多容易被听出 AI 味”）
- [ ] **`SingMOS-Pro`**：面向 K 歌 / 歌声变声的专项自然度评测引擎
- [ ] **`DNSMOS Pro / DNSMOS-C`**：带不确定度/方差估计的新一代通信质量模型

---

## 九、研发 AI 排障与命令行 CLI

### 一键喂给 AI 编程助手排障
点击主界面右上角 **【复制 AI 排障日志】**（或在 `results/` 目录获取 `*_ai_debug.md` / `*_ai_debug.json`），日志内已按研发定位视角打包：引擎版本指纹、语种档案、各样本 11 引擎明细、98% 有效带宽、F0 动态、吞字 Diff 与秒级异常切片。直接粘贴给 Cursor / Claude / Antigravity 即可让 AI 精准定位是前端 VAD、音素编码器、F0 预测器、声码器还是情绪模块出了问题。

### 命令行 CLI（适合 CI / 自动化回归脚本）

```bash
# 1) 中文模式一：原声 vs 多变声（Windows 用 .venv\Scripts\python，macOS 用 .venv/bin/python）
.venv/Scripts/python eval_vc.py --lang zh compare 方案A.mp3 竞品B.mp3 --source 原声.mp3 --names 候选v2.4 基线v2.1

# 2) 海外英语模式二：多变声直接 PK + 英文词错率 WER 核查
.venv/bin/python eval_vc.py --lang en compare ours_en.mp3 comp_en.mp3 --names Ours Comp \
  --text "Welcome to Voice Eval Lab for cross-lingual speech quality benchmarking."

# 3) 批量目录自动化对标（输出均值对比榜与多 Sheet Excel）
.venv/bin/python eval_vc.py --lang zh batch --system 候选=./data/ours --system 基线=./data/base --source-dir ./data/source

# 4) 运行核心单元测试（DSP / 有效帧门控 / p20 尾部惩罚 / CER / 权重校准 / 清单校验）
.venv/bin/python -m unittest discover -s tests -v
```

---

## 十、常见问题（FAQ）

<details>
<summary><b>Q1：没有独立显卡（或用 Mac 笔记本）可以跑吗？速度大概多快？</b></summary>

完全可以。Windows 支持 NVIDIA CUDA（如 RTX 3060 Ti 跑 2 段 30 秒音频 × 10 引擎约 **32 秒**），无显卡自动回退多核 CPU；macOS Apple Silicon（M1/M2/M3/M4）已对 `UTMOSv2`、`NISQA`、`Meta Audiobox`、`Whisper` 等开启 `MPS` 加速。若只想快速初筛，可在左侧引擎面板点击 **「快速预设」**（仅几秒出结果）。
</details>

<details>
<summary><b>Q2：国内无代理网络下载 HuggingFace 模型失败怎么办？</b></summary>

项目默认采用 **`auto` 智能镜像策略**：检测到 HuggingFace 官方直连超时后自动无缝切换至国内 `https://hf-mirror.com`，FunASR/CAM++/emotion2vec+ 则走阿里 ModelScope 国内源。也可在第 5 页【模型缓存】手动切换为「强制国内镜像」。
</details>

<details>
<summary><b>Q3：客观总分和我们团队主观听感略有出入，怎么校准？</b></summary>

打开软件第 3 页 **【双盲校准】**，放 10~20 组真实对比样本并勾选底部 **「等响度试听」** 完成匿名盲听投票。揭晓后系统会列出全部 11 个引擎各自与人工盲听的一致率排名，并支持一键拟合最优权重写回 `config.yaml`。
</details>

---

## 致谢与开源许可

本仓库主体代码采用 **[MIT License](LICENSE)** 开源。  
衷心感谢所有上游开源项目与研究机构（东京大学 Sarulab、TU Berlin、Meta Research、Microsoft Research、PyTorch、OpenAI、阿里达摩院 / FunASR / 3D-Speaker / emotion2vec、Sony / Univ. of Surrey SCOREQ）——完整的第三方项目归属、论文出处与协议明细详见 **[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)**，贡献指南见 **[CONTRIBUTING.md](CONTRIBUTING.md)**。
