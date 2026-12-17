## 1. 报告身份与状态

- [x] 1.1 在 `tests/test_listening.py` 用临时工作区、合成 WAV 与 MP3 建立两次实验。先复现跨实验 job、错误 kind、过期摘要、磁盘替换、缺产物及部分结果的行为。禁止测试调用真实模型、引擎或外部服务。
- [x] 1.2 在 `vc_eval/workbench/listening/service.py` 绑定 run、job、双摘要，复用 `DryRuns.audio` 校验两轨。确保基础试听不依赖分析和完整指标，旧接口继续拒绝非法输入。
- [x] 1.3 实现独立断点表和 `/api/listening/state`，先测试重复初始化、无记录、修订号冲突、失效任务、两实验隔离和异常退出恢复。校验状态大小、顺序和每项原生位置。

## 2. 波形、时间映射与响度

- [x] 2.1 为 `listening/analysis.py` 增加多级峰值测试及实现，覆盖短片、71 秒末段脉冲、单声道和双声道、无效编码和超限输入。保留尾端不足一窗的数据。
- [x] 2.2 在 `listening/alignment.py` 先以正负 180 ms 延迟、仅尾裁、静音和周期重复验证偏移方向、有效范围与拒判。实现全局映射，量化绝对误差。
- [x] 2.3 以局部变速、插入间隙、重复音节和已知锚点测试带宽受限的动态映射，校验双向单调、缺口拒绝、超时及内存上限。禁止直接复用歌声评分路径当播放时间。
- [x] 2.4 在 `listening/levels.py` 测试已知电平差、不同停顿长度、静音、临界峰值及 FFmpeg 缺失。实现综合响度、有效人声估计、固定增益及峰值保护，验证补偿前后两轨的相对关系。
- [x] 2.5 在 `listening/service.py` 实现单槽调度、同键合并、失败重试、限量缓存及过期处理。验证配置、依赖、文件或算法变化时不复用，缓存命中仍核验身份。
- [x] 2.6 在 `vc_eval/workbench/server.py` 接入 `/api/listening/analysis` 和资源白名单，在 `scripts/local_run.py` 管理启停。HTTP 测试覆盖来源、请求头、非法路径、跨实验、过期结果和服务退出。

## 3. 双栏交互与播放

- [x] 3.1 在 `tests/listening_browser.cjs` 准备隔离服务和离线样本。先验证报告入口、直达链接、缺文件及返回原报告，再在 `static/dry.js`、`static/app.js`、`static/index.html`、`static/style.css` 和 `static/listening.js` 实现 B 双栏、抽屉队列及窄屏布局。
- [x] 3.2 在 `static/timeline.js` 实现双轨波形、点选、拖选与缩放。用 `tests/listening_timeline.cjs` 验证 12 400 ms 映射到 12 220 ms、正反向查询、三档手调及复位、选区跨缺口和多次模式切换不漂移。
- [x] 3.3 在 `static/transport.js` 实现单轨可听、定位后交接、暂停、倍速及区间循环。验证 64–66 秒循环、结束事件竞争、切轨不叠播、零长选区、拒播与失败回退。
- [x] 3.4 接入原始、全局、有效人声和手动四种试听模式。切换中记录播放位置与实际增益，验证恢复原始、切换实验、响度不可用和下载文件摘要不变。
- [x] 3.5 实现播放区键盘控制和等价按钮。用浏览器检查焦点进入与退出、Tab 导航、输入法、弹窗及窄屏操作。离页、切轨及连续点选时验证迟到响应不能串音或覆盖新状态。
- [x] 3.6 实现音色、干声、已有疑点优先和自定义队列，组合筛选、清空、前后切换、顺序播放及暂停恢复。验证 100 项队列不整批解码，空结果、末项、失效断点与多标签页冲突有明确行为。

## 4. 回归、复核与交付

- [x] 4.1 记录以下离线与浏览器测试结果。验证未触发渲染、评分、AI 或外网请求，检查重复切歌后的内存趋势与资源释放。
- [x] 4.2 用本机三首历史成品复听，记录浏览器版本、固定偏移误差、动态定位与等待、原始响度、跨 60 秒循环、刷新和旧报告完整性。更新 `docs/mvc2-evaluation/DRY_RUN.md`，仅保留脱敏证据。
- [x] 4.3 自测后单独新建不继承开发历史的只读审查员，提供基线、主规格、A1 工件和完整差异含新增文件。逐条记录发现、处理、针对性回归及独立复核，未闭环保持待办。
- [x] 4.4 在 Windows 下执行全仓回归和双 CLI 严格校验。提交用户验收并记录结果，通过后才复盘归档与回填计划。A2 另行提案。

- [x] 4.5 验收修复。自由切换遇缺口显式估算并继续播放，选区规则后续由 4.8 修订。预解码当前成品、短时平滑交接，验证片尾、双向输出、原文件、真实素材原位置和隔离复审。

- [x] 4.6 验收修复。复听页默认支持快捷键，显示状态和退出提示，验证按钮操作、表单、弹窗、输入法、普通导航、换条、离页清理和隔离复审。

- [x] 4.7 支持分别下载选区的干声与成品 WAV。验证原始样本、双向投影、缺口、换条、清空及播放中下载，完成独立复核。

- [x] 4.8 双轨联动选区，保留跨轨 I / O 边界，验证可靠映射、跨缺口、无偏移、片尾、切轨循环、下载样本和隔离审查。

## 验证入口

以下命令供实施时在仓库根执行。每个新增行为先观察对应断言失败，再实现并确认通过。浏览器脚本使用本机 Playwright 与 Chrome，自行管理临时工作区，不接入用户运行中的服务。

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_listening*.py' -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_*run.py' -v
node tests/listening_timeline.cjs
node tests/listening_browser.cjs
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
jy-openspec validate add-synchronized-listening-workbench --strict
openspec validate add-synchronized-listening-workbench --strict
```

预期均以成功状态退出，自动化不依赖真实音频。浏览器脚本检查 1280 × 720 和 390 × 844 下的双栏或折叠状态。真实听感、定位偏差、性能数据及未覆盖环境单列。
