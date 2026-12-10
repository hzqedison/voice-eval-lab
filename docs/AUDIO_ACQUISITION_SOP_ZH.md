# 无脑照着做：游戏变声器音频采集与海外双盲测试实战 SOP

> **懒人首选入口**：不想敲任何命令行的同学，直接双击仓库根目录的 **[`VoiceTestWizard.exe`](../VoiceTestWizard.exe)**（或打开 `VoiceEvalLab` 顶部最后一个标签 **「测试向导」**），界面里已经把下方 4 大步骤做成了傻瓜式向导：  
> **`① 照念台词录音 / 一键下海外干声 → ② 一键虚拟声卡录竞品 → ③ 一键 11 引擎打分 → ④ 一键导出海外双盲网页 & 算 p-value`**！下文命令行可供自动化脚本或进阶玩家直接复制使用。

> **目标人群**：非俄语/非葡语母语的产品与研发同学  
> **执行节奏**：**第 1 阶段中文母语打通流程 → 第 2 阶段英语 → 第 3 阶段俄语 / 巴西葡语**  
> **全程铁律**：**先冻结同一份原声干音母带，再每次只开 1 款软件用 `VB-Cable` 自动回环录制**，确保 100% 公平、零显卡抢资源、跨版本可复测！

---

## 一、为什么不建议「同时开好几个变声器」？

- 同时开 3~4 个变声器并发跑模型会**互相抢 CPU / 显卡算力**，造成平时根本不会出现的**假爆音、假卡顿和假高延迟**，而且你 2 周后改完一版没法再拿当时的空气原声重测。
- **正确姿势**：「只录一次原声波形文件并永久冻结」→「工具假装你在说话，通过虚拟声卡把这批同一份 `.wav` 分别喂给自家和各个竞品（每次只开 1 个）」！

---

## 二、第 1 阶段（先跑通中文）：3 分钟自录 12 句母带 + 合成 4 工况

### 1. 录音环境 Checklist（1 分钟）
- 麦克风：用你们玩家最常用的**日常游戏头戴麦 / 桌面麦**即可（不要用专业百万录音棚电容麦，那样测不出真实玩家底噪）。
- 参数：**48 kHz · 16-bit 或 24-bit · 单声道 `.wav`**（Windows 自带「录音机」、Audacity 或 OBS 单独录轨都行）。
- **直接支持钉钉/录屏 `.mp4` 视频文件**：如果你手头只有钉钉会议录制或录屏导出的 `.mp4`/`.mov`/`.mkv` 文件，无需手动转码——既可以直接拖进 **对比评测 / 批量对标 / 海外双盲生成** 评估第 1 条音轨，也可以在 **【测试向导】第 ① 步** 或 **【待测样本】栏** 点「**从视频提取 .wav 干音 / 抽视频WAV**」一键批量抽出 48kHz `.wav`！
- 距离与增益：和平常打 CS2 / 吃鸡 / LOL 开黑的麦距一样，正常说话峰值留在 `-12 ~ -6 dBFS`，不要在录之前刻意开软件降噪（要把原生态麦传给变声器）。

### 2. 直接导出并照念 12 句现成游戏台词

在仓库根目录执行：

```powershell
.\.venv\Scripts\python.exe scripts/tools/build_gaming_corpus.py script --lang zh --out ./sample_audio/recording_script_zh.md
```

**照着台词录进 `sample_audio/raw_zh/`，共 12 个文件（每个约 10~15 秒，总耗时约 3 分钟）：**

| 文件名 | 工况 | 怎么念 | 现成台词 |
| :--- | :---: | :--- | :--- |
| `zh_01.wav` | **S1 安静麦** | 正常放松说话 | 兄弟们，今晚这把排位咱们稳一点打，先拿中路视野，别单独去野区瞎逛。 |
| `zh_02.wav` | **S1 安静麦** | 正常放松说话 | 我这边刚换了一套麦克风和声卡参数，你帮我仔细听听看像不像真人说话，有没有闷罐或者电流声。 |
| `zh_03.wav` | **S1 安静麦** | 自然聊天气口 | 欢迎来到语音实验室测试，今天天气还挺舒服的，一会儿下播一起去吃火锅吧，记得叫上老陈。 |
| `zh_04.wav` | **S2 机械键盘** | 边打键盘边说 | B点包匪已经进沙地了，等下我闪光弹弹墙之后直接拉出去清点，烟雾弹封在警家过道。 |
| `zh_05.wav` | **S2 机械键盘** | 狂点鼠标+键盘 | 等等，我先敲一下配置把键位改回来，键盘声音有点大你别介意，能听清我报点就行。 |
| `zh_06.wav` | **S2 机械键盘** | 边操作技能边说 | 我技能全在冷却中，还有五秒钟好，你们先拉扯别硬接团，我绕后帮你们补个控制。 |
| `zh_07.wav` | **S3 团战喊麦** | **真的大喊+大笑** | 漂亮漂亮！这波反杀太帅了哈哈哈！对面打野肯定没想到我蹲在草里，快推高地别回家！ |
| `zh_08.wav` | **S3 团战喊麦** | **高音急喊（测破功）** | 左边两个左边两个！大残大残！快奶我一口啊兄弟！他没子弹了直接冲脸干掉他！ |
| `zh_09.wav` | **S3 团战喊麦** | **激动大笑** | 哇塞这个残局一打三居然都能翻盘！笑死我了，刚才手都在抖，差点以为要被刀了！ |
| `zh_10.wav` | **S4 快语速/耳语** | 先快后压低声音 | 中路消失两个可能往小道摸了，狙击手盯好二楼窗台，我小声摸过去偷他们背身别出声。 |
| `zh_11.wav` | **S4 快语速/耳语** | 一口气极快报点 | 三十秒转A大，两颗闪光一颗火全往包点里灌，打完第一枪立刻拉回掩体别贪枪。 |
| `zh_12.wav` | **S4 快语速/耳语** | 全程压低气声 | 嘘别说话，我听到包点箱子后面有切枪的脚步声了，就在右手边贴墙蹲着，准备三二一一起拉。 |

> **偷懒技巧**：如果你只想用**3 条干净麦**（比如 2 男 1 女各念几句安静语料），不想真敲键盘和大喊，直接执行下面这条命令，工具会自动帮你按精确 `12 dB` 信噪比合成机械键盘敲击、模拟团战大喊和 1.18x 极速报点，一键产出 4 工况母带与标准文案清单！

```powershell
# --mode split: 每条原声分配 1 个工况；如你已按上表真实录好 12 条，直接把文件夹当作母带即可
.\.venv\Scripts\python.exe scripts/tools/build_gaming_corpus.py build --input ./sample_audio/raw_zh --out ./sample_audio/corpus/zh --lang zh --mode all
```

---

## 三、第 2、3 阶段（海外市场：英语 / 俄语 / 巴西葡语）—— 1 条命令全自动拿原生干声

你完全不用自己去念英语、俄语或巴西葡语！执行下面命令行，直接从 Google 公开免版权多语真人数据集 `google/fleurs` 拉取地道原生母语者男/女干音（自带精确标准原文，算 Qwen3-ASR / Whisper WER 全靠它）：

```powershell
# 1. 一键拉取 12 条地道英语原生男女干音 (8 男 + 4 女)
.\.venv\Scripts\python.exe scripts/tools/build_gaming_corpus.py fetch --lang en --out ./sample_audio/raw/en --count 12
# 自动合成 4 种游戏实战工况（安静 / 机械键盘 / 团战爆麦 / 极速报点）
.\.venv\Scripts\python.exe scripts/tools/build_gaming_corpus.py build --input ./sample_audio/raw/en --out ./sample_audio/corpus/en --lang en --mode split

# 2. 俄罗斯战场（俄语 ru）
.\.venv\Scripts\python.exe scripts/tools/build_gaming_corpus.py fetch --lang ru --out ./sample_audio/raw/ru --count 12
.\.venv\Scripts\python.exe scripts/tools/build_gaming_corpus.py build --input ./sample_audio/raw/ru --out ./sample_audio/corpus/ru --lang ru --mode split

# 3. 巴西战场（巴西葡语 pt）
.\.venv\Scripts\python.exe scripts/tools/build_gaming_corpus.py fetch --lang pt --out ./sample_audio/raw/pt --count 12
.\.venv\Scripts\python.exe scripts/tools/build_gaming_corpus.py build --input ./sample_audio/raw/pt --out ./sample_audio/corpus/pt --lang pt --mode split
```

> 所有拉取的文件都会经过 `models_cache/` 缓存（不污染 C 盘），如果家里网络连 HuggingFace 较慢会自动切换国内镜像 `hf-mirror.com`。

---

## 四、用虚拟声卡一键同源采集「自家 + 竞品」（测音质 + 毫秒延迟 + CPU/GPU）

> **每次只开 1 个待测变声器**，关闭所有其他变声器，才能测出最干净真实的音质、实时延迟与 GPU/CPU 占用。

### 1. 看一次本机设备编号（Windows 需安装免费 `VB-Cable`）
```powershell
.\.venv\Scripts\python.exe scripts/tools/loopback_capture.py devices
```
确认能看到 **`CABLE Input (VB-Audio Virtual Cable)`**（播放用）和各个产品的虚拟麦克风名称。

### 2. 软件设置统一对齐
1. 在待测变声器里：**输入麦克风** 设为 `CABLE Output (VB-Audio Virtual Cable)`；
2. 选该产品口碑最自然、最主推的 **1 个男变女（或女变男）音色**，记住是否开启软件自带降噪；
3. 关闭软件自带“本地耳返监听”，避免声音串到系统音箱。

### 3. 一键跑完 1 款产品（单产品约 5~12 分钟）
```powershell
# 采集自家产品（示例：测英语测试集）
.\.venv\Scripts\python.exe scripts/tools/loopback_capture.py loopback `
  --corpus ./sample_audio/corpus/en `
  --play "CABLE Input" `
  --rec "<填写你自家虚拟麦名称>" `
  --out ./captured/en/ours `
  --name ours `
  --process "<填写自家进程名关键字>"

# 关掉自家产品 -> 只打开竞品（如 Voicemod / VoiceWave / MagicMic / Voice.ai）-> 改 --rec --out --name --process 再跑一次
.\.venv\Scripts\python.exe scripts/tools/loopback_capture.py loopback `
  --corpus ./sample_audio/corpus/en `
  --play "CABLE Input" `
  --rec "Voicemod" `
  --out ./captured/en/voicemod `
  --name voicemod `
  --process Voicemod
```
每跑完一款，就会自动在对应目录里生成 **与母带完全同名对齐的 48 kHz `.wav`** 和 **`perf_latency.csv`**（每条的毫秒延迟、S/A/B/C 延迟分档、CPU/RAM/GPU/显存峰值）。

---

## 五、跑 `Voice Eval Lab` 客观批量对比出诊断报告

### 方法 A：命令行直接对比整套测试集（推荐，自动对齐精确参考文本算 WER/CER）
```powershell
.\.venv\Scripts\python.exe scripts/eval_vc.py --lang en batch `
  --system ours=./captured/en/ours `
  --system voicemod=./captured/en/voicemod `
  --source-dir ./sample_audio/corpus/en `
  --texts ./sample_audio/corpus/en/texts.csv `
  --prefix bench_en
```
（测俄语把 `--lang` 改为 `ru`、巴西葡语改为 `pt`、中文改为 `zh` 即可！）

### 方法 B：桌面 GUI 拖放看雷达图、秒级低谷曲线与梅尔频谱
打开根目录 `VoiceEvalLab.exe`，切到 **【批量对标】** 或 **【对比评测】**，直接选中要深入排障的 2 条样本拖进去，右上角点 **【复制 AI 排障日志】** 就能让 AI 助手精准指出「是 F0 喊麦破功、4kHz 发闷截断、还是键鼠降噪误切」。

---

## 六、发布海外真实玩家双盲测试 & 投票回灌校准权重

### 1. 一键生成零后端多语双盲盲听网页（内置 EN / RU / PT-BR / ZH）
```powershell
.\.venv\Scripts\python.exe scripts/tools/export_blind_web.py export `
  --system ours=./captured/en/ours `
  --system voicemod=./captured/en/voicemod `
  --source-dir ./sample_audio/corpus/en `
  --out ./blind_study_en `
  --title "Gaming Voice Quality Blind Test" `
  --lang en `
  --max-pairs 8 `
  --min-listen 3
```
执行后会在 `./blind_study_en/` 下生成两部分：
- **`site/`**（可免费拖到 **Cloudflare Pages** 或 **GitHub Pages**，立刻得到一个公网免安装链接发去 Discord / Telegram / VK 玩家群）：
  - 全程匿名打乱 A/B 左右顺序；
  - 全部音频已自动对齐至 **`-22 dBFS` 等响度**；
  - 两边都必须听满 3 秒才解锁投票 + 内置 1 道质检锚点题过滤瞎点刷子。
- **`answer_key.json`**（机密对照钥匙，**只留在本地电脑，千万别上传到网页**！）。

> **小提示**：如果不搭后端收投票，玩家做完直接点「下载结果 (.json)」回传给你即可；如果你想让网页点击「在线提交」自动收进表格，可以免费申请一个 Formspree / Cloudflare Worker / Google Apps Script 接口，打包时加上 `--submit-url https://你的接口地址`。

### 2. 收回玩家投票后，一键算 `p-value` 并反哺校准客观权重
把玩家发回的所有 `.json` 放进 `./blind_study_en/votes/` 后运行：

```powershell
# 1) 自动踢掉未过质检锚点的刷子 + 双侧二项检验 p-value + 统计差评标签
.\.venv\Scripts\python.exe scripts/tools/export_blind_web.py analyze `
  --key ./blind_study_en/answer_key.json `
  --responses ./blind_study_en/votes

# 2) 用真实海外玩家的盲听结果校准 Voice Eval Lab 权重（核查哪些引擎最懂当地玩家耳朵）
.\.venv\Scripts\python.exe scripts/calibrate.py `
  --eval-csv ./results/bench_en.csv `
  --blind-csv ./blind_study_en/blind_votes_for_calibrate.csv `
  --out ./config_calibrated_en.yaml
```

拿到 **`blind_report.md`** 和 **`config_calibrated_en.yaml`** 后：
- **先看统计显著性**：`p < 0.05` 且自家胜率 ≥ 60% 说明本轮改版对真实玩家听感确实正向有效；
- **再看 11 个引擎与真实玩家的一致率**：把校准后的权重写进配置，以后研发每次改模型只需 3 分钟跑一次 `Voice Eval Lab` 客观测试，分数就代表海外真实游戏玩家的偏好！
