<div align="center">

<img src="assets/voice_eval_lab.png" width="88" height="88" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**插件化多引擎 · 跨语种语音客观评测实验室**  
*面向实时变声（VC）、语音合成（TTS）与海外多语种语音产品，让客观评测分数真正贴近人的真实耳朵*

**简体中文** | [English](README_EN.md) | [日本語](README_JA.md) | [한국어](README_KO.md) | [Русский](README_RU.md) | [Português](README_PT.md) | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.26.0-1A73E8?style=flat-square)](CHANGELOG.md)
[![Engines](https://img.shields.io/badge/Open--Source%20Engines-15%20Models%20%C2%B7%2010%20Orgs-1A73E8?style=flat-square)](#四内置-15-大开源评测引擎全景)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20(M1--M4%20%26%20Intel)-137333?style=flat-square)](#六开箱即用windows--macos-双平台)
[![UI i18n](https://img.shields.io/badge/UI%20i18n-EN%20%C2%B7%20%E4%B8%AD%E6%96%87%20%C2%B7%20%E6%97%A5%E6%9C%AC%E8%AA%9E%20%C2%B7%20%ED%95%9C%EA%B5%AD%EC%96%B4-4285F4?style=flat-square)](#三桌面端全景界面导览)
[![Languages](https://img.shields.io/badge/Languages-ZH%20%C2%B7%20EN%20%C2%B7%20JA%20%C2%B7%20KO%20%C2%B7%20RU%20%C2%B7%20PT%20%C2%B7%20ES%20%C2%B7%2099%2B-F9AB00?style=flat-square)](#五国内中文与海外多语种测评方案)
[![Determinism](https://img.shields.io/badge/Reproducibility-0.0000%20Zero%20Drift-0F9D58?style=flat-square)](#二为什么需要-voice-eval-lab)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](LICENSE)

[核心亮点](#一核心亮点) · [痛点与方案](#二为什么需要-voice-eval-lab) · [界面全景导览](#三桌面端全景界面导览) · [15 大引擎矩阵](#四内置-15-大开源评测引擎全景) · [多语种支持](#五国内中文与海外多语种测评方案) · [快速上手](#六开箱即用windows--macos-双平台) · [插件扩展](#八插件化扩展1-个文件接入第-16-引擎) · [AI 排障与 CLI](#九研发-ai-排障与命令行-cli)

<br />

<img src="docs/images/zh/01_compare_overview.png" width="100%" alt="Voice Eval Lab 对比评测主界面" />

<sub>▲ Google Material 3 极简桌面工作台：顶部支持 简体中文 / English / 日本語 / 한국어 四语种界面实时切换；内置原声基准对照、相对基准 Δ 差值、优先调优建议卡片、四维能力雷达图、底部「等响度试听」与一键复制 AI 排障日志</sub>

</div>

---

## 一、核心亮点

- **13 大权威开源引擎交叉印证**：汇聚东京大学、德国柏林工大（TUB）、Meta、微软研究院、PyTorch、OpenAI、阿里达摩院、Sony/Surrey（NeurIPS）与 MelodyMachine 等 **9 家机构的独立开源项目**，从「自然度与 AI 拟真度、声学重建、清晰不吞字、跨语种声纹稳定 · 目标音色匹配 · 情感保真」4 大维度综合打分，彻底告别单一模型偏科。
- **深度对齐人耳心理声学听感**：
  - **有效语音帧门控**：所有滑窗引擎自动跳过录前/句间静音段，杜绝“开头静音 3 秒导致自然度误报 0.5 分”的经典失真；
  - **最差 20% 尾部惩罚（`p20`）**：贴合人耳对瞬间电音/破音的“短板放大效应”，不再被 30 秒长音频的平均值掩盖；
  - **全频段有效带宽、声调跑偏与高频突发毛刺识别**：自动测算 98% 能量有效带宽（`effective_bw98_hz`）、F0 语调相关性（`0.80 F0 + 0.20 能量`，严抓中文“老外腔”声调跑偏）、`4kHz+` 突发毛刺脉冲密度（`hf_glitch_per_10s`）及 `0 dBFS` 硬限幅削波风险；
  - **说话 / 唱歌双模式引擎路由 & 歌声专项评估（`SingMOS-Pro` + 宽域音准破音检测）**：左侧一键切换 **「🗣️ 说话评测 / 🎤 唱歌评测」**，唱歌模式自动激活 **ICASSP / VoiceMOS 专项 `SingMOS-Pro`** 与 **65–1100 Hz 跨八度音准与高音破音检测**，并自动切换歌声权重预设（`35/25/10/30`）；
  - **曲线红 `×` 悬浮原位卡片诊断**：在「秒级排障曲线」中鼠标悬浮任意曲线红 `×` 异常点（或悬浮顶部异常芯片）时，坐标轴内原位高亮红圈并弹出深色悬浮诊断卡，直出该秒具体病灶与分值差，单击自动前移 `0.4s` 复听；
  - **跨平台低延迟双引擎音频播放架构（macOS Core Audio / Windows WASAPI + 容错兜底）**：底层优先采用 PortAudio (`sounddevice`) 立体声实流输出并内置设备热插拔检测与底部播放设备切换下拉框，自动匹配并兜底加固 QtMultimedia（强制立体声 `PCM_16` 转码、错误可见提示与 `darwin` 后端保护），解决 macOS / Windows 上部分设备“进度条走动却无声音”的隐患；
  - **DAW 级 1:1 同轴波形进度轨 & 开口自动对齐卡点**：时间轴底部新增第 4 轨 **「当前音频波形 & 1:1 同步进度轨」**（与上方三条质量/音色曲线严格 `sharex` 像素级同轴，内置可拖动的蓝色圆点进度手柄与音频终点遮罩，消除底部全局滑块与曲线的视觉错位）；新增 **「对齐开口 (卡点)」** 开关，按 10ms 语音能量互相关自动对齐各样本开口起点，点红叉或按 `Tab` A/B 秒切精准落在同一句话上；
  - **概览「相对基准Δ」、目标音色参考槽与优先调优建议**：排名表新增 **`相对基准Δ`** 列并自动标红短板维度，左侧支持可选 **`目标音色参考`** 音频卡槽（双声纹引擎同步评估变声与目标说话人的贴合度）；底部直接输出按 **`[高优必改] / [建议优化] / [保持优势]`** 排序的声学/拟真/目标匹配调优结论；「原声 vs 变声」模式下不填参考文案也能**自动以原声 ASR 转写互检吞错字率**；
  - **内置「等响度试听」与视频音轨直测**：播放器默认按有效人声响度自动对齐至 `-22 dBFS`，并在响度差 ≥ 5 dB 时主动提醒，消除盲听响度偏差；支持直接拖入 **`.mp4` / `.mov` / `.mkv` / `.webm` 视频文件**（跳过画面秒抽第 1 音轨评测与试听，并支持一键批量导出 48kHz `.wav`）。
- **全球化工程设计（纯英文目录 + 多语界面 & 7 语 GitHub 文档）**：
  - 仓库全路径 100% 纯英文无中文目录（兼容国内外 Linux/macOS/Windows CI 与脚本）；
  - 桌面端右上角支持 **English / 简体中文 / 日本語 / 한국어** 一键热切换（保留当前评测结果与图表即时重绘）。
- **100% 离线确定性零漂移**：修复上游随机裁切与推理态 mixup 抖动，**同一批音频正序/反序/跨天复跑，全部数值指标误差严格 `0.0000`**；本地模型加载 0 网络请求，完全断网也能秒跑。
- **国内中文 & 海外 99 语种原生切换**：内置「测评语种档案（Language Profile）」，切至英语/日语/韩语/俄语/葡语/西语/海外多语时自动停用纯中文 ASR、启用 **OpenAI Whisper-small**，英文/欧语自动算词错率 **WER**，中/日/韩自动算字错率 **CER**。
- **极速模型分发与团队零下载迁移**：内置实测流式带宽择优镜像（自动绕过失效本机代理并防止 `hf_xet` 穿透慢源）、**三路并发拉取 + 实时 MB/s 速率与卡顿告警日志**，以及 **`models_cache.zip` 离线模型包一键导出/导入**。

---

## 二、为什么需要 Voice Eval Lab？

在做实时变声（VC）和语音合成（TTS）评测时，常规脚本和单一 MOS 模型经常出现 **“机器分很高，人耳一听却很怪”** 的脱节。本工具专门针对这 6 大行业痛点做了工程化求解：

| 常见评测痛点 | 传统单模型 / 脚本的局限 | Voice Eval Lab 的工程化解法 |
| :--- | :--- | :--- |
| **1. 单模型偏科与刷分** | 只看 UTMOS 或 DNSMOS，降噪过猛变“闷罐/AI 假人音”反而拿高分 | **4 组 13 引擎交叉印证**（含 `AI 拟真鉴伪` 抓“干净但像机器”的声码器合成味 + `WavLM-SV` 跨语声纹） |
| **2. 静音段拉垮分数** | 录音开头/结尾几秒静音被送进滑窗，报出假的 0.4 分崩溃低谷 | 统一接入 **25ms 有效语音帧活动率门控**，只评真实发声切片 |
| **3. 瞬间电音被平均掉** | 30 秒音频里有 3 秒明显电音破音，整段均值依旧好看 | `UTMOSv2` / `SCOREQ` 引入 **`0.78 均值 + 0.22 最差 p20`**，并可在秒级曲线上一键跳卡点 + A-B 循环精听 |
| **4. 假高采样发闷 & 机械棒读** | 48kHz 封装但声码器 4kHz 以上全糊；发音清晰但毫无起伏 | 自动计算 **98% 有效带宽**、**梅尔频谱对比** 与 **F0 半音动态活力守卫**，直接给出可执行调优建议 |
| **5. 盲听“大声占便宜”** | 竞品音量比自家大 6 dB，人工盲听下意识觉得更饱满清晰 | 底部播放器内置 **「✓ 等响度试听」**（统一对齐至 `-22 dBFS`），盲听投票与客观榜公平对标 |
| **6. 海外多语误用中文模型** | 拿英文变声跑中文 ASR，乱转出一堆中文字符直接把总分拉爆 | **测评语种档案自动路由**：海外语种自动关闭纯中文 FunASR，无缝切换 Whisper 99 语种 WER/CER |

### 核心评测流水线架构

```mermaid
flowchart LR
    A["音频输入\n原声 / 多候选变声 / 批量目录"] --> B["标准化解码 & 全频段 DSP\n有效响度 · 底噪 · 98% 带宽 · F0 动态"]
    B --> C{"语种档案路由\nzh / en / ja / ko / ru / pt / es / global"}
    C --> G1["G1 自然度与听感 (30%)\nUTMOSv2 · NISQA-TTS\nAudiobox · AI拟真 · SCOREQ"]
    C --> G2["G2 声学与抗噪 (30%)\nNISQA v2 · DNSMOS\nTorchAudio SQUIM"]
    C --> G3["G3 清晰度不吞字 (20%)\nFunASR 中文 CER\nWhisper 99 语种 WER/CER"]
    C --> G4["G4 稳定·去原声·目标 (20%)\nCAM++ · WavLM-SV\nF0 韵律 · emotion2vec+"]
    G1 & G2 & G3 & G4 --> D["心理声学尾部融合 (p20)\n0.0000 确定性汇总评分 & 调优建议"]
    D --> E["输出交付\nS/A/B/C 分级 · 相对基准Δ · 雷达图 · DAW 曲线\n梅尔频谱 · Excel · AI 排障日志"]
```

---

## 三、桌面端全景界面导览

软件采用 **Google Material 3** 极简视觉语言与底部常驻主按钮布局，顶部支持 **简体中文 / English / 日本語 / 한국어** 四语种界面热切换，分为 **6 大核心页面**（含向导）：

### 1. 对比评测（主工作台）
支持 **「模式一：原声 vs 多变声」** 与 **「模式二：多变声直接 PK」**，提供 6 个递进式分析子页（概览与雷达 & 调优建议 / 引擎明细 / 秒级排障曲线 / 梅尔频谱 / 吞字与诊断 / 权重调优）。

#### ▸ DAW 级秒级排障曲线（异常卡点跳转 · A-B 区间循环 · 原地秒切对比）
<img src="docs/images/zh/02_timeline_debug.png" width="100%" alt="秒级排障曲线" />

#### ▸ 梅尔频谱对比（一眼看穿高频发闷与底噪泄漏）
<img src="docs/images/zh/03_mel_spectrogram.png" width="100%" alt="梅尔频谱对比" />

#### ▸ 吞字与诊断报告（ASR 逐字标红 + 声学告警 + 秒级切片）
<img src="docs/images/zh/04_diagnostics_asr.png" width="100%" alt="吞字与诊断报告" />

---

### 2. 批量对标 · 3. 双盲校准 · 4. 历史记录 · 5. 模型缓存
| 页面 | 适用角色 | 核心工作流 |
| :--- | :--- | :--- |
| **批量对标** | 产品 / 测试 | 拖入多个版本或竞品目录（如 `ours_v2/`、`competitor_a/`），按统一语种与引擎一键跑完全量测试集并导出多 Sheet Excel |
| **双盲校准** | 产品 / 算法 | 隐藏文件名随机打乱为 `神秘声音 A / B`，配合底部 **等响度试听** 完成匿名投票，自动排行 **13 引擎与人耳盲听一致率** 并一键拟合最优权重 |
| **历史记录** | 研发 / 产品 | 自动归档每次评测快照与版本指纹；按住 `Ctrl` / `Cmd` 选 2 条一键生成跨版本回归对比日志 |
| **模型缓存** | 全体成员 | 硬件加速自检（CUDA / Apple Silicon MPS / CPU）、实测测速切换国内镜像、三路并发下载、`models_cache.zip` 离线包导入导出、脱敏下载诊断日志一键复制 |

<img src="docs/images/zh/05_model_cache.png" width="100%" alt="模型缓存与版本中心" />

---

## 四、内置 15 大开源评测引擎全景

| 组别 | 默认权重 (说话 / 唱歌) | 内置开源引擎（10 家机构 · 15 套模型） |
| :--- | :---: | :--- |
| **G1. 自然度与听感质感** | **30% / 35%** | **UTMOSv2**（东大 VoiceMOS 冠军 + `p20`）· **SingMOS-Pro**（🎤 ICASSP/VoiceMOS 歌声自然度）· **NISQA-TTS**（德国 TUB）· **Meta Audiobox**（Meta 2025 美学）· **AI 拟真检测**（MelodyMachine Wav2Vec2 鉴伪）· **SCOREQ**（NeurIPS ONNX + `p20`） |
| **G2. 声学重建与抗噪洁净** | **30% / 25%** | **NISQA v2**（去闷/连贯/底噪/响度）· **微软 DNSMOS P.835**（SIG/BAK）· **TorchAudio SQUIM**（PESQ/STOI/SI-SDR） |
| **G3. 清晰度与不吞字** | **20% / 10%** | **FunASR Paraformer-zh**（仅中文高精度 CER + 热词）· **OpenAI Whisper-small**（海外 99 语种 WER/CER） |
| **G4. 音色稳定 · 唱功 · 情感** | **20% / 30%** | **CAM++ & F0 韵律**（段内音色稳定 + 去原声 + 目标匹配 + F0）· **WavLM-SV**（微软全球跨语声纹 & 目标匹配）· **emotion2vec+**（跨语种情感保真）· **歌声宽域音准**（🎤 65–1100Hz 跨八度音准 & 高音破音检测） |

> 综合技术分分档（满分 5.0）：**`S 级` ≥ 4.30（接近真人）** ｜ **`A 级` ≥ 3.85（商用优秀）** ｜ **`B 级` ≥ 3.30（基本可用）** ｜ **`C 级` < 3.30（需重点优化）**。

---

## 五、国内中文与海外多语种测评方案

| 语种档案 | 代码 | 自动启用的 ASR 引擎 | 差错率指标 | 默认激活引擎数 | 适用业务场景 |
| :--- | :---: | :--- | :---: | :---: | :--- |
| **中文** | `zh` | FunASR Paraformer-zh | 字错率 **CER** | 12 / 13 | 国内实时变声、直播/游戏语音、中文 TTS |
| **英语** | `en` | OpenAI Whisper-small | 词错率 **WER** | 12 / 13 | 欧美海外版变声、英文配音/客服合成 |
| **俄语** | `ru` | OpenAI Whisper-small | 词错率 **WER**（`ё/е` 归一） | 12 / 13 | 俄罗斯/独联体游戏语音与开黑变声 |
| **葡萄牙语（巴西）** | `pt` | OpenAI Whisper-small | 词错率 **WER**（NFC 归一） | 12 / 13 | 巴西游戏玩家、GTA RP 与娱乐连麦 |
| **西班牙语** | `es` | OpenAI Whisper-small | 词错率 **WER**（NFC 归一） | 12 / 13 | 拉美/西语区游戏语音与 TTS |
| **日语** | `ja` | OpenAI Whisper-small | 字错率 **CER** | 12 / 13 | 日区语音产品、二次元/VTuber 变声 |
| **韩语** | `ko` | OpenAI Whisper-small | 字错率 **CER** | 12 / 13 | 韩区语音产品与实时变声 |
| **海外多语** | `global` | OpenAI Whisper-small (Auto) | **WER / CER** | 12 / 13 | 法/德/东南亚等 99 语种混测 |

---

## 六、开箱即用（Windows & macOS 双平台）

```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab
```

- **Windows（CUDA / CPU）**：
  - 双击根目录 **[`VoiceEvalLab.exe`](VoiceEvalLab.exe)** 进入多引擎对比工作台（无黑框闪烁，支持拖拽音频到图标启动）；
  - 新手请直接双击 **[`VoiceTestWizard.exe`](VoiceTestWizard.exe)**，进入图形化 **「4 步傻瓜式测试向导」**（内置念台词麦克风录音 / 一键拉海外干声 → 自动虚拟声卡录竞品 → 一键 13 引擎跑分 → 一键导出多语双盲网页），全程免敲命令！
  - 首次无 `.venv` 时均会自动弹窗引导 [`setup.ps1`](setup.ps1) 完成环境安装。
- **macOS（Apple Silicon M1–M4 MPS / Intel）**：双击 **[`VoiceEvalLab.app`](VoiceEvalLab.app)** 或执行 `bash setup_mac.sh && open VoiceEvalLab.app`；首次未签名提示右键 → **打开**（或 `xattr -cr VoiceEvalLab.app`）。

---

## 七、零污染本地缓存与版本锁定

全部 13 个引擎权重严格存入产品目录 **`models_cache/`**（绝不污染 Windows C 盘或 macOS 用户目录），支持在「模型缓存 → **导出/导入离线模型包**」打包为 `models_cache.zip` 发给同事实现零网络秒就绪；默认锁定本地 `manifest.json` 版本号保证跨天复现，可在第 5 页按需点击 **【检查全部更新】** 显式升级。

---

## 八、插件化扩展（1 个文件接入第 16 引擎）

1. 在 [`vc_eval/engines/`](vc_eval/engines/) 新建 1 个继承 [`BaseEnginePlugin`](vc_eval/engines/base.py) 的插件文件（如 `p16_wespeaker.py`）；
2. 在 [`config.yaml`](config.yaml) 补充默认开关与子权重即可自动注册到全套 GUI 与 CLI。

---

## 九、研发 AI 排障与命令行 CLI

```bash
# 中文模式一：原声 vs 多变声（音频可放入 sample_audio/ 目录）
.venv/Scripts/python eval_vc.py --lang zh compare sample_audio/cand.mp3 sample_audio/base.mp3 --source sample_audio/source.mp3 --names 候选v2.4 基线v2.1

# 海外英语模式二：多变声直接 PK + 英文 WER 核查（macOS 用 .venv/bin/python）
.venv/bin/python eval_vc.py --lang en compare ours_en.mp3 comp_en.mp3 --names Ours Comp --text "Welcome to Voice Eval Lab."

# 运行核心单测
.venv/bin/python -m unittest discover -s tests -v

# 虚拟声卡同源回环自动采集 + 毫秒延迟测算 + CPU/GPU 占用监控（配合 VB-Cable / BlackHole）
.venv/Scripts/python tools/loopback_capture.py devices
.venv/Scripts/python tools/loopback_capture.py loopback --corpus ./sample_audio/corpus/en --play "CABLE Input" --rec "Voicemod" --out ./captured/voicemod --name voicemod --process Voicemod

# 一键导出自录台词 / 拉取 Google FLEURS 海外真人干声 / 合成 4 类游戏实战工况
.venv/Scripts/python tools/build_gaming_corpus.py script --lang zh --out ./sample_audio/recording_script_zh.md
.venv/Scripts/python tools/build_gaming_corpus.py fetch --lang en --out ./sample_audio/raw/en --count 12
.venv/Scripts/python tools/build_gaming_corpus.py build --input ./sample_audio/raw/en --out ./sample_audio/corpus/en --lang en --mode split

# 一键生成零后端多语种双盲网页 (EN/RU/PT-BR/ZH) + 统计检验与 calibrate.py 权重回灌
.venv/Scripts/python tools/export_blind_web.py export --system ours=./captured/ours --system comp=./captured/voicemod --out ./blind_study
.venv/Scripts/python tools/export_blind_web.py analyze --key ./blind_study/answer_key.json --responses ./blind_study/votes
```

> 零脑力负担实操手册（含自录 12 句台词、同源采集、海外群盲测分发与权重校准完整命令）：见 **[docs/AUDIO_ACQUISITION_SOP_ZH.md](docs/AUDIO_ACQUISITION_SOP_ZH.md)**。

完整第三方开源协议与归属见 **[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)**，贡献指南见 **[CONTRIBUTING.md](CONTRIBUTING.md)**。
