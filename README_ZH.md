<div align="center">

<img src="assets/voice_eval_lab.png" width="88" height="88" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**打造全球最强 · 与人耳感知严丝合缝 · 可自我进化的插件化多引擎语音评测实验室**  
*吸收全球公认听感评测体系，面向实时变声（VC）、语音合成（TTS）与海外多语种语音产品，彻底终结「机器高分、人耳难听」*

**简体中文** | [English](README_EN.md) | [日本語](README_JA.md) | [한국어](README_KO.md) | [Русский](README_RU.md) | [Português](README_PT.md) | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.47.0-1A73E8?style=flat-square)](CHANGELOG.md)
[![Engines](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-1A73E8?style=flat-square)](#四内置-21-大开源评测引擎全景)
[![Human Alignment](https://img.shields.io/badge/Human%20Alignment-ITU%20MUSHRA%20%2B%20Self--Evolving-0F9D58?style=flat-square)](#一为什么它是行业标杆级语音评测工作站)
[![Speed](https://img.shields.io/badge/Speed-Fast%205%20(~4s)%20%7C%20Hash%20Cache%200.0s-6366F1?style=flat-square)](#一为什么它是行业标杆级语音评测工作站)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20(M1--M4%20%26%20Intel)-137333?style=flat-square)](#六开箱即用windows--macos-双平台)
[![UI i18n](https://img.shields.io/badge/UI%20i18n-EN%20%C2%B7%20%E4%B8%AD%E6%96%87%20%C2%B7%20%E6%97%A5%E6%9C%AC%E8%AA%9E%20%C2%B7%20%ED%95%9C%EA%B5%AD%EC%96%B4-4285F4?style=flat-square)](#三桌面端全景界面导览)
[![Languages](https://img.shields.io/badge/Global%20Speech-14%20Profiles%20%C2%B7%2099%2B%20Langs-F9AB00?style=flat-square)](#五全球-14-语种档案与真实-voip-链路评测)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](LICENSE)

[行业标杆能力](#一为什么它是行业标杆级语音评测工作站) · [痛点与架构](#二彻底终结机器分高人耳难听) · [界面全景导览](#三桌面端全景界面导览) · [21 引擎矩阵](#四内置-21-大开源评测引擎全景) · [14 语种与 VoIP](#五全球-14-语种档案与真实-voip-链路评测) · [开箱即用](#六开箱即用windows--macos-双平台) · [插件扩展](#八插件化扩展1-个文件接入第-22-引擎) · [AI 排障与 CI 门禁](#九研发-ai-排障命令行与-ci-发布门禁)

<br />

<img src="docs/images/zh/01_compare_overview.png" width="100%" alt="Voice Eval Lab 对比评测主界面" />

<sub>▲ Google Material 3 旗舰桌面工作台：顶部全局常驻「权重与规则透明胶囊（⚖ 均衡 30/30/20/20）」、**11/11 核心精锐模型就绪徽章（默认仅 ~4.96 GB，零重叠覆盖 30+ 语种）**与 4 语种实时切换；支持可拖拽上下分栏、一键展开全榜、**一键复制高清全榜对比长图（不裁行零滚动条）**、原声基准 Δ、四维能力雷达、优先调优建议与底部 `-22 dBFS` 等响度试听</sub>

</div>

---

## 一、为什么它是行业标杆级语音评测工作站？

- **21 大顶会/大厂开源引擎联合交叉印证**：汇聚 **东京大学、微软研究院（DistillMOS / DNSMOS / WavLM-SV）、德国柏林工大（TUB）、Meta Research、KTH（Interspeech DNSMOS Pro）、CMU VERSA（SpeechBERTScore）、PalabraAI/WeSpeaker（2026 ReDimNet2-B6）、阿里通义（2026 Qwen3-ASR 0.6B）、Lab260（2026 Spectra-AASIST3）、PyTorch、OpenAI、阿里达摩院、Sony/Surrey（NeurIPS）、South-Twilight（SingMOS-Pro）与 MelodyMachine** 共 **15 家机构** 的 21 套引擎，从「自然度与真人拟真、声学重建抗噪、咬字清晰度、音色稳定 · 唱功 · 情感」四大维度全面覆盖，彻底封死单一模型刷分漏洞。
- **人耳听感闭环自进化系统（ITU-R BS.1534 MUSHRA + Bradley-Terry Elo）**：
  - 内置桌面端与零后端网页版 **ITU-R BS.1534 MUSHRA 0–100 多刺激同屏盲测**（自动生成 3.5 kHz 隐藏低质锚点 + 质检筛刷子）及 **双盲 A/B 校准**；
  - 每次盲听或导入竞品评测包都会沉淀到**持久化人耳票仓**，自动计算各引擎相对人耳的 **Spearman SRCC / Kendall τ**，通过交叉验证门禁（CV Gate）自动拟合进化最优权重——**越用越懂你的耳朵**；
  - 顶栏右上角常驻 **全局权重与规则透明胶囊**，点击即看四大维度实时占比、18 引擎动态归一化后的**单引擎总分真实贡献比例**、全部 **10 条一票否决与去原声硬封顶红线（支持标准变声 / 同声线微美化切换）**、分组惩罚封顶及自进化历史，一键切换 **欧美游戏 / 日韩 VTuber / 国内语聊房 / 东南亚手游** 全球区域审美模板。
- **10 条心理声学「一票否决」+ 去原声硬门控 + 输入公平性前置告警**：
  - 专治实时变声顽疾：**去原声漏底硬封顶门控（防少变声/透传刷 `4.3+ S` 级）、金属感/梳状滤波刺耳、声码器机械电音蜂鸣、基频八度跳变破音、跨性别共振峰失配/胸声泄漏、2ms 流式分块咔嗒爆音、高频带宽截断发闷、0.7–3.5 kHz 中频发糊、句首湿糊气声/痰音涂抹、最差 20% 尾部骤降（`p20`）**；叠加分组扣分封顶与低沉男声 `boom_pen` 防误伤保护；
  - 自动执行 **输入编码/码率/采样率公平性前置告警**（`< 64 kbps` 有损、码率差 `≥ 2×`、采样率不一致），避免低码率压缩背锅；支持 **🗣️ 说话评测 / 🎤 唱歌评测** 双领域路由。
- **四级极速引擎架构 + AI 极光声波实时控制台**：
  - **懒加载启动 `< 0.5s`** + 轻量 **AI 极光声波冷启动屏**（实时映射缓存 → PyTorch/CUDA → 工作台进度）；
  - **GPU + NPU + macOS Apple Silicon 异构全速加速（实测 14 引擎热运行提速 `6×–9×`，`~100s → ~12–15s`）**：Windows 自动启用 **CUDA Tensor Core (FP16/BF16/TF32) + DirectML / OpenVINO Intel NPU / QNN 骁龙 NPU** 异构双跑；macOS Apple Silicon（M1–M4）自动解锁 **8 大 PyTorch MPS 引擎 + CoreML Apple Neural Engine (ANE NPU) + 统一内存常驻缓存**；
  - **两级 VRAM + 主机 RAM 权重热池（`~0.15s` PCIe 瞬间恢复，告别 8GB 显卡反复冷加载）** + **SHA-256 跨轮内容哈希缓存（未改样本 `0.0s` 秒过）** + **`Fast 5 (~4s)` 极速初筛预设（与全量人耳相关性 SRCC `+0.95`）**；
  - 首页评测自动切换 **AI 极光声波实时评测控制台**：30fps 多层流动声波 + 18 引擎实时点亮流水线芯片墙（`⚡ 0.0s` 缓存秒过 / `✓` 完成 / `◉` 并行推理）+「AI 听审专家正在检查什么」实时减焦虑解说。
- **DAW 级毫秒排障 + 傻瓜式 4 步多麦同录向导 + 真实 VoIP 链路压测**：
  - 4 轨像素级 `sharex` 同轴排障时间轴（UTMOSv2 / 0.5s 清脆度 / 音色一致性 / **1:1 同轴音频波形进度轨**），支持 **10ms 互相关自动开口对齐**、曲线红 `×` 悬浮原位诊断卡、`[`/`]` 跳卡点、鼠标拖选 A-B 循环、`1–9`/`Tab` 同毫秒盲切对比；
  - 内置 **4 步傻瓜式测试向导**，支持 **真人开口一麦多录（同时录原声 + 多款变声虚拟麦）**、直接拉取海外干声与 **S1–S8 全工况压测语料包（含 `S8_noise_only` 纯噪防鬼畜误触发检测）**；
  - 内置 **PyAV 真实 `libopus` VoIP 链路仿真**（Discord 32k/64k、游戏语音 24k、TikTok 直播 48k 及 **5%/10% 弱网突发丢包模拟**），还原真实上线后玩家听到的音质；
  - 批量对标内置 **Holm-Bonferroni 校正配对 Wilcoxon 显著性检验 + 95% Bootstrap 置信区间 + 转换跨度桶（`M2F/F2M/M2M/F2F`）**，盲测报告内置 **有序 Gwet's AC2 / Krippendorff's α / Fleiss' Kappa 评委一致率**与 **Group-CV 严谨进化门禁**；历史记录支持 **按单一样本精准追踪跨版本趋势**、**一键坏例切片导出**、**独立 HTML 战报**与 **CI 发布回归门禁**。

---

## 二、彻底终结「机器分高，人耳难听」

| 行业顽疾 | 传统单模型 / 脚本的局限 | Voice Eval Lab 的降维打击解法 |
| :--- | :--- | :--- |
| **1. 单模型刷分 / 少变声透传 / 闷罐拿高分** | 降噪过猛把声音闷成罐头或少变声直接透传，传统 MOS 反而虚高 | **18 引擎交叉印证 + 10 条感知否决与去原声硬门控**（`G1/G2` 漏底封顶、输入码率/采样率公平性告警、分组惩罚封顶、防低沉男声误伤） |
| **2. 分数与自家听众体感脱节** | 固定写死权重，欧美 FPS 玩家、日韩二次元与国内语聊房审美完全不同 | **ITU MUSHRA + 双盲自进化闭环**：人耳投票自动拟合最优权重 + 交叉验证门禁 + 全球 4 大区域模板 |
| **3. 静音误判 & 瞬间破音被平均** | 开头静音拉垮滑窗最低分；30 秒里 2 秒电音被均值稀释 | **25ms 有效发声门控 + `0.78 均值 + 0.22 最差 p20`** + DAW 时间轴一键跳卡点 & A-B 循环精听 |
| **4. 盲听「大声占便宜」** | 竞品响度高 6 dB，人耳盲听下意识误判更饱满 | 全站内置 **`-22 dBFS` 等响度试听** + 响度差 `≥ 5 dB` 主动告警 + 立体声 PortAudio/WASAPI 双引擎播放 |
| **5. 模型多导致跑得慢、等得慌** | 18 个模型串行冷启慢、重复测同一基线反复耗时 | **显存 LRU 常驻 + SHA-256 哈希缓存 `0.0s` + CPU/GPU 并行 + `Fast 5 (~4s)`** + AI 极光实时流水线舞台 |
| **6. 海外多语误用中文模型** | 拿英/俄/泰/葡语跑中文 ASR，直接污染清晰度分 | **14 语种档案自动路由**：中文 `FunASR` / 海外 `Whisper (small / large-v3-turbo)` + 泰/俄/葡/西专属正则 |

### 全链路自进化评测架构

```mermaid
flowchart LR
    A["多源输入\n原声 / 变声 / 视频音轨\n多麦同录 / 批量目录"] --> B["标准化解码 & 真实 VoIP 仿真\nPyAV libopus · 25ms VAD\n9 项伪影与频谱 DSP"]
    B --> C{"14 语种 & 说话/唱歌路由\nSHA-256 缓存 0.0s · CPU/GPU 并行"}
    C --> G1["G1 自然度与拟真 (30%/35%)\nUTMOSv2 · DistillMOS · SingMOS-Pro\nNISQA-TTS · Audiobox · AI拟真 · SCOREQ"]
    C --> G2["G2 声学与抗噪 (30%/25%)\nNISQA v2 · DNSMOS P.835\nDNSMOS Pro · TorchAudio SQUIM"]
    C --> G3["G3 清晰度不吞字 (20%/10%)\nFunASR 中文 CER · Whisper-v3-turbo\nQwen3-ASR 0.6B · SpeechBERT · 声学清晰度 40%"]
    C --> G4["G4 音色·唱功·情感 (20%/30%)\nCAM++ & F0 · WavLM-SV · ReDimNet2-B6\nemotion2vec+ · 歌声宽域音准"]
    G1 & G2 & G3 & G4 --> D["10 条感知一票否决与去原声硬门控 + p20\n0.0000 确定性评分 · 全局权重胶囊"]
    H["人耳盲测 / ITU MUSHRA\nBradley-Terry Elo & CV 门禁"] -. 自进化权重 .-> D
    D --> E["全栈交付\nS/A/B/C · 相对基准Δ · 雷达 · DAW 曲线\n坏例切片 · HTML 战报 · 趋势图 · CI 门禁"]
```

---

## 三、桌面端全景界面导览

采用 **Google Material 3** 现代设计语言，支持 **简体中文 / English / 日本語 / 한국어** 四语种自动跟随系统语言与一键热切换，并通过全应用 `1280×720` 与 `1080×660` 双分辨率零截断自动化门禁验证，包含 **6 大核心工作台**：

### 1. AI 极光实时评测控制台（多引擎并行进度 · 缓存秒过 · 零等待焦虑）
<img src="docs/images/zh/06_aurora_live_stage.png" width="100%" alt="AI 极光声波实时评测控制台" />

### 2. DAW 级 4 轨同轴排障曲线（红 × 原位诊断 · 10ms 开口对齐 · A-B 循环 · Tab 原地秒切）
<img src="docs/images/zh/02_timeline_debug.png" width="100%" alt="DAW 级秒级排障曲线" />

### 3. 梅尔频谱对比（一眼看穿 3.7kHz 假高采发闷与底噪泄漏）
<img src="docs/images/zh/03_mel_spectrogram.png" width="100%" alt="梅尔频谱对比" />

### 4. 吞字与 9 项声学伪影诊断报告（ASR 逐字标红 + 一键坏例切片）
<img src="docs/images/zh/04_diagnostics_asr.png" width="100%" alt="吞字与诊断报告" />

### 5. ITU-R BS.1534 MUSHRA 0–100 国际盲测与人耳自进化校准
<img src="docs/images/zh/07_mushra_blind.png" width="100%" alt="ITU MUSHRA 0-100 盲测与自进化" />

### 6. 11 核心精锐 + 3 专项 + 7 归档旧版 · 零污染模型缓存与一键瘦身中心
<img src="docs/images/zh/05_model_cache.png" width="100%" alt="零污染模型缓存与版本中心" />

| 工作台 | 适用角色 | 核心工作流 |
| :--- | :--- | :--- |
| **对比评测** | 研发 / 算法 / 产品 | 单条精细对比（原声 vs 多变声 / 多变声直接 PK），6 个递进子页 + AI 极光实时舞台 + 右上角全局权重规则弹窗 |
| **批量对标** | 测试 / 产品 | 拖入多产品目录跑全量测试集，产出总榜、**工况×语种×性别热力矩阵**、**音质-延迟-CPU 帕累托前沿**、坏例切片与独立 HTML 战报 |
| **双盲校准** | 产品 / 听审团队 | 支持 **双盲 A/B** 与 **ITU MUSHRA 0–100**、主动学习专挑高分歧样本、一键导出海外零后端盲测网页、持久化票仓驱动自进化权重 |
| **历史记录** | 研发 / QA | 自动归档每次评测快照；支持 **按单一样本下拉追踪跨版本趋势**（含 `MM-DD HH:MM`、引擎/权重变更标线、悬停明细卡）与 Ctrl 双选 Diff |
| **模型缓存** | 全体成员 | **三层分级缓存**（11 核心精锐约 4.96 GB / 3 专项选装 / 7 归档旧版）、**一键清理旧版缓存（释放约 4.2 GB）**、**GitHub Releases 双通道自动更新与离线更新包 ZIP 导入**、CUDA/MPS 自检与 `models_cache.zip` 零网迁移 |
| **测试向导** | 新手 / 全员 | **4 步傻瓜式向导**：录干音/拉 FLEURS 语料 → **真人开口一麦多录（零虚拟声卡）**或虚拟声卡同源播录 → 同句试听一键送评 → 导出海外盲测页 |

---

## 四、内置 21 大开源评测引擎全景

| 能力维度 | 默认权重 (说话 / 唱歌) | 内置开源引擎（15 家权威机构 · 21 套模型） |
| :--- | :---: | :--- |
| **G1. 自然度与听感质感** | **30% / 35%** | **UTMOSv2**（东大 VoiceMOS 冠军 + `p20`）· **微软 DistillMOS v7**（全球多语高人耳相关）· **SingMOS-Pro**（🎤 歌声专项 MOS）· **NISQA-TTS**（德国 TUB）· **Meta Audiobox**（美学 PQ/CE）· **AI 拟真检测**（MelodyMachine Wav2Vec2）· **Spectra-AASIST3**（2026 ASVspoof 5 新一代声码器伪影 ONNX）· **SCOREQ**（NeurIPS ONNX + `p20`） |
| **G2. 声学重建与抗噪洁净** | **30% / 25%** | **NISQA v2**（去闷/连贯/底噪/响度）· **微软 DNSMOS P.835**（SIG/BAK）· **DNSMOS Pro**（KTH Interspeech 高斯 MOS + 稳定性方差）· **TorchAudio SQUIM**（PESQ/STOI/SI-SDR） |
| **G3. 清晰度与不吞字** | **20% / 10%** | **FunASR Paraformer-zh**（中文高精度 CER + 热词）· **OpenAI Whisper**（`small` / 可选 `large-v3-turbo` 99 语种）· **Qwen3-ASR 0.6B**（2026 阿里 30+ 语种 & 22 种中文方言高精 ASR）· **SpeechBERTScore**（CMU VERSA WavLM 免文案发音保真）+ **40% 声学清晰度融合** |
| **G4. 音色稳定 · 唱功 · 情感** | **20% / 30%** | **CAM++ & F0 韵律**（段内音色稳定 + 去原声 + 目标匹配 + F0 相关性）· **微软 WavLM-SV**（跨语声纹）· **ReDimNet2-B6**（2026 新一代抗压缩/VoIP 声纹 ONNX + 去原声硬门控联动）· **emotion2vec+**（跨语种 9 类情感保真）· **歌声宽域音准**（🎤 65–1100 Hz 跨八度音准 & 高音破音检测） |

> 综合技术分分档（满分 5.0）：**`S 级` ≥ 4.30（接近真人自然度）** ｜ **`A 级` ≥ 3.85（商用优秀水准）** ｜ **`B 级` ≥ 3.30（基本可用，有可听瑕疵）** ｜ **`C 级` < 3.30（存在明显问题，需重点优化）**。  
> **v0.46 三层瘦身架构（默认核心直降 58%：`11.84 GB → ~4.96 GB`）**：**`核心精锐 (11)`**（默认全开，Qwen3-ASR 一统 30+ 语种与 22 方言）｜ **`旗舰+防伪 (12)`**（+ Spectra-AASIST3）｜ **`经典 8 项`** ｜ **`极速 5 (~4s)`**（纯核心精锐，SRCC `+0.95`）｜ **`唱歌专项 (11)`**（SingMOS-Pro + 宽域音准）；7 款过时重叠模型（WavLM-SV / Audiobox / Whisper / Paraformer / Authenticity / NISQA-TTS / SpeechBERT）默认折叠归档且支持在「模型缓存」页一键安全清理。

---

## 五、全球 14 语种档案与真实 VoIP 链路评测

- **14 个原生语种档案**：中文 `zh` · 英语 `en` · 日语 `ja` · 韩语 `ko` · 俄语 `ru`（`ё/е` 归一）· 葡语 `pt` · 西语 `es` · 法语 `fr` · 德语 `de` · 印尼语 `id` · 越南语 `vi` · 泰语 `th`（泰语专属字元级正则）· 阿拉伯语 `ar` · 全球多语 `global`（99+ 语种自动识别），并内置 **13 语种游戏开黑台词 + S1–S7 全工况压测包**（大吼/耳语/笑声/极速语速/爆破音/清唱/键盘环境噪）。
- **真实 Opus VoIP 链路仿真**：基于 PyAV `libopus` 实测重编码，一键模拟 **Discord 32k / 64k**、**游戏内置语音 24k**、**TikTok/抖音直播 48k** 压缩传输后的真实听感损耗。

---

## 六、开箱即用（Windows & macOS 双平台）

```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab
```

- **Windows（CUDA / CPU）**：
  - 双击根目录 **[`VoiceEvalLab.exe`](VoiceEvalLab.exe)** 直接启动完整 18 引擎评测工作台（AI 极光声波启动屏、无黑框、支持拖入音频到图标启动）；
  - 新手可直接双击 **[`VoiceTestWizard.exe`](VoiceTestWizard.exe)** 进入 **「4 步傻瓜式测试向导」**（支持真人开口同时录多款变声软件，零配置上手）；
  - 首次缺少 `.venv` 时会自动引导 [`setup.ps1`](setup.ps1) 完成环境部署。
- **macOS（Apple Silicon M1–M4 MPS / Intel）**：双击 **[`VoiceEvalLab.app`](VoiceEvalLab.app)** 或执行 `bash setup_mac.sh && open VoiceEvalLab.app`；首次未签名提示右键 → **打开**（或 `xattr -cr VoiceEvalLab.app`）。

---

## 七、零污染本地缓存与版本锁定

全部 18 套引擎权重严格集中于仓库内 **`models_cache/`** 目录（绝不污染 Windows C 盘或 macOS 用户目录），支持在 **「模型缓存 → 导出/导入离线模型包」** 一键打包 `models_cache.zip` 分发给团队实现零网络秒就绪；默认锁定 `manifest.json` 本地版本指纹确保跨天 `0.0000` 复现，按需点击 **【检查全部更新】** 显式升级。

---

## 八、插件化扩展：1 个文件接入第 19 引擎

在 [`vc_eval/engines/`](vc_eval/engines/) 下新增继承 [`BaseEnginePlugin`](vc_eval/engines/base.py) 的 `.py` 文件并在 [`config.yaml`](config.yaml) 注册默认参数即可自动发现并挂载到桌面端与 CLI，无需改动主流程。

---

## 九、研发 AI 排障、命令行与 CI 发布门禁

```bash
# 1. 快速对比评测（支持 --fast 极速 5 引擎 / --voip 模拟 Discord 32k 链路 / --no-cache 强制重算）
.venv/bin/python eval_vc.py --lang zh --voip discord_32k compare ours.mp3 comp.mp3 --source src.wav --names 自研新版 竞品A

# 2. 批量多产品压测（输出 Excel + 热力矩阵 + 帕累托图 + 坏例切片 + 独立 HTML 战报）
.venv/bin/python eval_vc.py --lang en batch --system Ours=./data/ours --system Comp=./data/comp --source-dir ./data/source

# 3. 人耳盲测 / MUSHRA / 竞品包驱动权重自进化
.venv/bin/python calibrate.py --mushra ./mushra_votes.json --evolve
.venv/bin/python calibrate.py --import-pack ./competitor_pack/ --evolve

# 4. CI 发布回归门禁（对比基线快照，掉分超阈值直接返回非零退出码阻断发版）
.venv/bin/python eval_vc.py ci-gate --baseline results/history/run_old.json --current results/history/run_new.json --max-drop 0.05

# 5. 运行全量 50 项离线回归与 6 页 × 4 语言 UI 完整性测试套件
.venv/bin/python -m unittest discover -s tests -v
```

本项目基于 **[MIT License](LICENSE)** 开源，18 个第三方开源引擎协议清单详见 **[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)**，贡献规范见 **[CONTRIBUTING.md](CONTRIBUTING.md)**。
