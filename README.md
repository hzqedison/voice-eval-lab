# Voice Eval Lab — 插件化多引擎跨语种语音客观评测实验室

面向**实时变声（VC）、语音合成（TTS）、海外多语种语音产品对比评测与算法研发排障**的跨平台开源桌面工作台（支持 **Windows** 与 **macOS Apple Silicon / Intel**，PySide6 原生客户端 + CLI）。

核心特点：
1. **11 大权威开源引擎交叉印证**：汇聚东京大学、德国 TUB、Meta、微软、PyTorch、OpenAI、阿里达摩院、NeurIPS/Sony 等 **8 家机构的独立开源项目**，避免单一模型偏科；**100% 离线确定性零漂移（跨次与乱序误差 0.0000）**。
2. **对齐人耳心理声学听感**：滑窗引擎引入**有效语音帧活动门控**（彻底消除开头/句间静音伪低谷）与 **最差 20% 尾部均值 `p20` 融合惩罚**（贴合人耳对瞬间破音/电音的“短板放大效应”）；全频段自动检测 **48kHz 有效带宽截断（拆穿假高采样闷罐）** 与 **防机械棒读语调活力守卫**；播放器默认开启 **「等响度试听」** 消除大声占便宜的盲听偏见。
3. **中/英/日/韩/海外多语种原生适配**：内置「测评语种档案（Language Profile）」，切到海外语种时自动关闭纯中文 ASR 并切换至 **Whisper 99 语种 ASR**（英文/欧语自动算词错率 **WER**，中/日/韩算字错率 **CER**）。
4. **插件化 N 引擎架构**：未来扩展第 12、13、20 个引擎，只需往 `vc_eval/engines/` 放 **1 个插件文件**，GUI 勾选、明细表、缓存管理、远端检更、双盲校准与 AI 日志全自动生成。
5. **研发 AI 排障直通车**：内置秒级质量波动曲线（点低谷跳秒试听）、自动渲染梅尔频谱对比、历史跨版本回归对比，以及**一键复制给 AI 编程助手的完整结构化排障日志**（含引擎版本与语种指纹）。

---

## 一、开箱即用（Windows & macOS 双平台）

```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab
```

### Windows（支持 NVIDIA CUDA 显卡加速 / CPU）
- 直接双击根目录 **[`VoiceEvalLab.exe`](VoiceEvalLab.exe)**（可固定到任务栏/桌面，无黑框闪烁，支持把多个音频直接拖到 `.exe` 图标上打开）。
- 首次运行若检测到尚无 `.venv`，弹窗确认后自动调用 [`setup.ps1`](setup.ps1) 完成 Python 3.12、国内镜像探测（清华源 + `hf-mirror.com`）、CUDA/CPU PyTorch 与依赖安装，完成后自动启动软件。

### macOS（支持 Apple Silicon M1/M2/M3/M4 与 Intel Mac）
- 直接在 Finder 中双击 **[`VoiceEvalLab.app`](VoiceEvalLab.app)**（可拖入程序坞 Dock），首次运行自动在终端引导运行 [`setup_mac.sh`](setup_mac.sh)；或手动在终端执行：
  ```bash
  bash setup_mac.sh
  open VoiceEvalLab.app
  ```
- 首次双击若遇 macOS 未签名提示，右键 `VoiceEvalLab.app` → **打开**（或执行 `xattr -cr VoiceEvalLab.app`）即可。

> **零污染本地缓存**：全部 11 个引擎权重严格存入产品目录下的 **`models_cache/`**（不占用 Windows C 盘或 macOS 用户目录）。在软件第 5 页 **【模型缓存】** 可一键补齐全部权重，或直接把同事下载好的 `models_cache/` 文件夹拷贝过来离线秒跑。

---

## 二、内置 11 大开源评测引擎详解（来源、能力与语种适用性）

本项目整合了业内 **8 家不同顶级机构/高校的独立开源项目（共 11 套模型）**，按 **4 大能力组** 归一化加权（默认权重 `30% / 30% / 20% / 20%`，支持界面滑块实时重算与人工双盲校准）：

### G1. 自然度与听感质感（默认 30%，4 方交叉印证）

| # | 引擎名称 | 来源机构 / 上游项目 | 适用语种 | 测什么 & 填补什么盲区 |
| :---: | :--- | :--- | :---: | :--- |
| **1** | **UTMOSv2** | 东京大学 Sarulab · `sarulab-speech/UTMOSv2` | 多语 (英中日强) | VoiceMOS 国际冠军：综合自然度 MOS、电音与机械合成味；全段 4s 确定性滑窗，输出秒级自然度波动曲线 |
| **2** | **NISQA-TTS** | 德国柏林工大 (TUB) · `gabrielmittag/NISQA` | 多语 (英语强) | 专攻合成/变声语料的 TTS 自然度分支，对机械朗读感和声码器伪影极敏感 |
| **3** | **Meta Audiobox** | Meta Research · `facebook/audiobox-aesthetics` | **全球通用** | Meta 2025 开源音频美学模型，衡量制作质感 `PQ` 与听感愉悦度 `CE`（覆盖全球多语种及非语音音频） |
| **4** | **SCOREQ (ONNX)** | Sony / Univ. of Surrey (NeurIPS) · `santi-pdp/scoreq` | **全球通用** | NeurIPS 对比学习音质评估（纯 ONNX 本地推理，零额外重依赖），面对未见过的变声伪影与海外语种泛化极稳 |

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
| **9** | **OpenAI Whisper** | OpenAI (`openai/whisper-small`) | **海外多语 99 语种** | 切换 `英语/日语/韩语/海外多语` 时自动启用：英/欧美语种按词错率 **WER** 标出 `漏词/错词`，日韩按 **CER** 标出吞字 |

> 未提供参考文案时，G3 自动回退到语言无关的 `DNSMOS SIG + SQUIM STOI` 信号清晰度组合，并仍保留 ASR 自动转写供人工核对。

### G4. 音色稳定 · 去原声 · 韵律与情感保真（默认 20%）

| # | 引擎名称 | 来源机构 / 上游项目 | 适用语种 | 测什么 & 填补什么盲区 |
| :---: | :--- | :--- | :---: | :--- |
| **10** | **CAM++ & F0 韵律** | 阿里达摩院 · `modelscope/3D-Speaker` + `librosa` | 通用 (偏中文声纹) | CAM++ 测段内音色一致性（防中途变调跳音）与模式一下原声去除彻底度；搭配语言无关跨性别 F0/能量韵律相关性 |
| **11** | **emotion2vec+** | 中科大 / 阿里达摩院 · `ddlBoJack/emotion2vec` | **全球多语情感** | 9 类普世情感 768 维表征：模式一测原声情绪保留度，模式二测段内情绪连贯度，专防“字很清但变成无感情棒读” |

### 国内中文 vs 海外多语种测评指引
- 在主界面左侧控制栏顶部选择 **「测评语种」**（`中文 zh` / `英语 en` / `日语 ja` / `韩语 ko` / `海外多语 global`）：
  - **11 个引擎中 10 个全球通用（UTMOSv2、NISQA-TTS、SCOREQ、Audiobox、Whisper 在海外英语场景下表现极佳）**；
  - 切到海外语种时，系统会自动取消勾选纯中文 `FunASR Paraformer-zh`（彻底杜绝乱转中文污染总分），自动启用 `Whisper 多语ASR`，并在 AI 排障日志与历史快照中标记 `language` 字段。

> 综合技术分参考分档（满分 5.0）：**`S` ≥ 4.30（接近真人）** ｜ **`A` ≥ 3.85（商用优秀）** ｜ **`B` ≥ 3.30（基本可用）** ｜ **`C` < 3.30（需重点优化）**。

---

## 三、桌面端 5 大核心页面

| 页面 | 适用角色 | 核心能力 |
| :--- | :--- | :--- |
| **1. 对比评测** | 产品 / 研发 / 测试 | Google Material 3 极简工作台（折叠高级项 + 底部常驻主按钮，小屏不遮挡）；支持 **模式一（原声 vs 多变声）** 与 **模式二（多变声直接 PK）**；支持语种一键切换；输出白话结论、S/A/B/C 评级、雷达图、11 引擎明细、**秒级低谷点击跳听**、**梅尔频谱**、**实时权重滑块**与**一键复制 AI 排障日志** |
| **2. 批量对标** | 产品 / 测试 | 拖入多个产品文件夹（如 `ours/`、`comp_a/`）按当前语种与引擎批量跑全量测试集，自动出产品均值对比榜与 Excel |
| **3. 双盲校准** | 产品 / 算法 | 隐藏文件名随机打乱为 `神秘声音 A / B` 盲听投票；揭晓人工胜率、展示**各开源引擎与人工双盲的一致率排行**，一键拟合最优权重 |
| **4. 历史记录** | 研发 / 产品 | 自动归档历次评测快照；按 Ctrl 选 2 条一键生成跨版本回归对比日志（若两次语种或模型版本不同自动高亮提醒） |
| **5. 模型缓存** | 全体成员 | 硬件加速自检（Windows CUDA / macOS Apple Silicon MPS / CPU）、镜像切换、`models_cache/` 统一目录管理、**各引擎语种标签与版本号查看**、**一键联机检查 11 引擎与本仓库更新** |

---

## 四、模型版本锁定与一键检查/同步更新

客观评测工具严禁后台静默更换权重（否则新旧历史分数不可比），本项目采用 **「默认锁版本复现 + 显式联机检更 + 评测版本指纹」**：
1. 平时默认锁定 `models_cache/` 本地权重，离线也可 100% 确定性复现；每次评测自动将全部引擎的版本/Commit SHA 写入 `*_ai_debug.json` 与历史归档。
2. 在第 5 页 **【模型缓存】** 点击 **【检查全部更新】**，轻量查询 HuggingFace / ModelScope / GitHub 与本仓库 `origin/main` 最新版本；发现上游新模型或仓库新增引擎时，按需点击 **【补齐 / 同步最新模型】** 或 **【拉取最新代码与新引擎】** 即可同步。

---

## 五、插件化扩展指南（1 个文件接入第 12、13… 个引擎）

所有引擎均由 [`vc_eval/engines/`](vc_eval/engines/) 自动发现，新增一个开源引擎只需 2 步（**无需修改任何 GUI 或主调度代码**）：
1. 在 `vc_eval/engines/` 下新建 1 个文件（例如 `p12_aasist.py`），继承 [`BaseEnginePlugin`](vc_eval/engines/base.py) 并声明 `EngineSpec`（名称、语种、缓存来源、归一化分列）与 `run_stage()` / `normalize_scores()`；
2. 在 [`config.yaml`](config.yaml) 的 `engines` 与 `sub_weights` 中补充默认开关和子权重。

**后续规划中的扩展插件候选（欢迎共建 PR）**：
- `AASIST / SSL-Anti-Spoofing`：AI 合成/声码器伪影反检测（“以矛攻盾”衡量变声被听出 AI 味的概率）
- `SingMOS-Pro`：K 歌 / 歌声变声专项质量评测
- `WeSpeaker (VoxCeleb)`：国际多语种声纹模型，与 CAM++ 互补加强欧美/小语种声纹分辨
- `DNSMOS Pro / DNSMOS-C`：带不确定度/方差预测的新一代通信质量模型

---

## 六、研发 AI 排障与命令行 CLI

- **AI 排障直通车**：点击主界面右上角 **【复制 AI 排障日志】**（或在 `results/` 中取 `*_ai_debug.md`），直接粘贴给 Cursor / Claude / Antigravity 等 AI 助手即可定位前端 VAD、音素编码器、F0、声码器或情绪模块问题。
- **命令行 CLI 用法**：

```bash
# 中文模式一：原声 vs 多变声
.venv/Scripts/python eval_vc.py --lang zh compare 方案A.mp3 竞品B.mp3 --source 原声.mp3 --names 方案A 竞品B

# 海外英语模式二：多变声直接 PK + 英文词错率 WER 核查（macOS 用 .venv/bin/python）
.venv/bin/python eval_vc.py --lang en compare ours_en.mp3 comp_en.mp3 --names Ours Comp --text "Hello team, welcome to the voice evaluation lab."

# 批量目录对标
.venv/bin/python eval_vc.py --lang zh batch --system 方案A=./data/ours --system 竞品B=./data/comp --source-dir ./data/source

# 运行核心单测
.venv/bin/python -m unittest discover -s tests -v
```

详见 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)。
