# A2 实施计划

目标是从本机报告直接跳到有声学依据的复听片段。沿用 Python、SQLite、NumPy、SciPy、librosa 和浏览器原生脚本。每阶段先写失败用例，最小实施后复跑。记录阶段验证结果，按用户约定逐阶段验收再继续。以下路径相对于 voice-eval-lab。

## 1. A2.1 声学曲线、任务与缓存

- [x] 1.1 确认提案通过，记录仓库和 A1 已验收基线。先跑原复听回归，在 tests/test_listening_acoustic.py 复用临时库和合成双轨，锁定正常、部分缺项、无定位旧报告与伪造摘要的预期。
- [x] 1.2 在 vc_eval/workbench/dry.py 和 analysis.py 收集新评测已产生的基础位置、覆盖和来源，保留原有指标。测试历史只有计数、恰好 50 条、明确截断、补算失败及旧报告内容不变。
- [x] 1.3 新增 vc_eval/workbench/listening/acoustic.py，复用受限解码、有效有声帧和原始短时电平。用静音、已知音高、移调、低置信片段和 44.1/48 kHz 音频检查原生时刻、单位、空值和 60 秒后定位。
- [x] 1.4 新增 vc_eval/workbench/listening/acoustic_jobs.py，建立独立分项缓存、版本键、分块读取和容量淘汰。测试内容替换、单轨复用、映射变动、损坏缓存、事务失败和历史只读。
- [x] 1.5 在 acoustic_jobs.py 实现单执行槽、分级队列、订阅去重和取消。用可控时钟验证短暂停留、快速切歌、批量让位、单订阅取消、最后订阅离开、部分失败重试和关闭释放。
- [x] 1.6 在 vc_eval/workbench/listening/service.py 和 server.py 接入本机接口与生命周期。检验非本站、文件路径、跨实验、混合合法非法批量项、缓存命中后文件替换及旧订阅越权，确保不触发 AI、变声、评分和下载。
- [x] 1.7 在 vc_eval/workbench/static/acoustic.js、listening.js、timeline.js、listening.css 与 server.py 的静态资源清单接入曲线、读数与可信缺口。验证悬停、缩放、试听增益、切换映射、手动偏好持久化和窄屏。
- [x] 1.8 接入当前项自动补算、批量范围选择、显式预分析、进度、取消与重试。用 tests/listening_acoustic_browser.cjs 验证播放先行、取消后不重启、重开不沿用预分析、迟到结果隔离和 100 项队列不整批解码。记录 A2.1 结果。

## 2. A2.2 基础疑点、合并与复听

- [x] 2.1 在 tests/test_listening_events.py 固定原生点和区间、投影缺口、截断来源和覆盖标记。在 vc_eval/workbench/listening/events.py 接入 vc_eval/voice_diagnostics.py 中已有的点击、金属感、音高突变结果，避免用全曲分数推时刻。
- [x] 2.2 在 events.py 补充削波、短时电平突变、局部音准和伴奏参考。使用满幅连续样本、单峰、滑音、变调和缺失有声交集检查定位与拒判。
- [x] 2.3 接入 vc_eval/ai_judge/risk.py 本机双轨证据，验证气声、尾音、能量反弹、停顿新增发声、自然换气和共享起音。拒绝跨缺口或冲突映射推断，不改变现有 AI 评分与授权。
- [x] 2.4 在 tests/listening_acoustic.cjs 先验证第 5、7.5、10 秒的两段与一段切换，以及相邻不重叠、恰满 10 秒、超长单项、片头片尾与不可投影。再在 timeline.js 实现先筛选后合并，保留每一原始事件。
- [x] 2.5 在 acoustic.js 和 listening.js 实现带文字的三级列表、展开、单项依据与置信度、按疑点跟随图层、按现有结果筛选队列。区分未知和未检出，重开恢复默认红橙，保留 A1 队列偏好。
- [x] 2.6 在 transport.js 实现可撤销的单次边界与独立循环。在 listening.js 保存和恢复自由模式，覆盖旧回调、播放拒绝、切轨、刷新、重新合并和片尾连续播放冲突。
- [x] 2.7 浏览器验收默认前后各 2 秒、单击新疑点、展开单项、返回原手选和曲线。复测 I/O、反向切轨、原始切片、快捷键和 64–66 秒循环，记录 A2.2 结果。

## 3. A2.3 专项异常与双轨归因

- [x] 3.1 在 tests/test_listening_events.py 加入低音域相对高音、持续高音、自然颤音、成品移调和基频缺口。实现每轨独立的相对音域、绝对音高、局部变化综合定位，保留上下文坐标。
- [x] 3.2 在 acoustic.py 计算局部周期性、谐波间残余、窄带峰持续性和调制证据。在 events.py 区分短脉冲、连续毛刺、持续杂声，保留原点击检测作为基线。
- [x] 3.3 用高音延音、回落后、无停顿接句及无可信高音四种样例验证杂声独立触发。对比干净高音、正常齿音、伴奏和呼吸，避免高音本身告警。
- [x] 3.4 用同一原唱测试沙哑相近、减轻、加重及叠加新杂声。分别记录类型、来源判断、置信度与复听级别。移除局部对齐后只能给出成品疑点及来源待核实。
- [x] 3.5 浏览器验证附加声与前置高音分开定位、单独返回上下文、折叠音高参考后仍可见优先项、展开双图及复听恢复，记录 A2.3 结果。

## 4. A2.4 预设、参数与校准工具

- [x] 4.1 在 vc_eval/workbench/listening/acoustic_params.py 定义带版本的三档预设，均衡默认。定义咔哒、高频、周期性、高音、时长和双轨差异六类参数的单位、范围与依赖，测试未知、非有限、越界与冲突配置。
- [x] 4.2 在 acoustic.js 接入预设、手动覆盖及有效值回显。核验只改显示不重算，改变咔哒门限不重算音高，恢复原配置可命中有效缓存，旧运行不能覆盖新参数结果。
- [x] 4.3 新增 tests/test_listening_calibration.py 与 scripts/tools/acoustic_calibration.py。使用固定种子生成已知时刻、强度和时长的合成注入与空白对照，输出各档检出和定位偏差。测试不依赖真实素材。
- [x] 4.4 用本地授权历史副本对照原始版本及人工片段记录。分别报告区间内提示、未发现和判断不一致，禁止将换音色或重渲染结果沿用旧标签，不提交私人音频。
- [x] 4.5 实现按原始录音分组、盲听清单与一对一事件匹配。用构造样例验证同源隔离、重复检测、未告警区间、无法判断、零分母、可见候选及重叠播放秒数。记录开发参数、适用限制及 A2.4 结果。
- [x] 4.6 在 docs/mvc2-evaluation/P0_EVIDENCE.md 记录真实素材盲听和独立验收进度。列出各类样本量与缺口，明确匹配规则和留出集冻结流程。缺少真值时标记未验收，后续校准单列跟踪。

- [x] 4.7 按隔离比对结论共用核心歌声帧和移调接口，保存核心歌声及清晰度时间线，验证补评、版本与旧报告兼容。
- [x] 4.8 接入可信交集和持续音准偏差分级，复用局部 CPPS/HNR 证据，覆盖弱声、真实沙哑、干净移调、伴奏与缺口。
- [x] 4.9 在复听界面说明偏差方向和证据，复跑三首开发对照、自动测试并完成本轮隔离审查，记录取舍和限制。

## A2.4 复核修复（按批次串行，逐批隔离复审）

- [x] 4.10 修复身份、缓存、重试、分项与有效覆盖，覆盖批量及过期播放。
- [x] 4.11 修复分块有声掩码、移调基准和连续毛刺的时间匹配。
- [x] 4.12 修复同类证据、附加发声、沙哑筛查、置信与展示，复测开发素材。
- [x] 4.13 固定盲听身份、版本、分母和统计，生成可独立执行的校准材料。另列人工真值验收。

## 5. A2.5 整体验收与隔离审查

- [x] 5.1 运行下列专项、A1 浏览器回归和全仓离线测试。在临时工作区使用三首历史副本核对历史补算、缺口、60 秒后定位、分轨切换、取消和缓存命中。记录耗时、资源占用、产物摘要和无外部调用证据。
- [x] 5.2 更新 docs/mvc2-evaluation/ACOUSTIC_TIMELINE.md、LISTENING.md 和 P1_TODO.md，在本变更 verification.md 区分功能、人工试听及尚未验收的精度项。检查版本和发布文档要求，确认无本机路径或私有素材进入提交。
- [x] 5.3 新开无继承上下文的只读审查员，提供确认的需求、A1 基线、完整变更及测试记录。重点检查跨任务污染、误用近似对齐、过期播放回调、错算精度和资源释放。记录发现与处理，修复后独立复核并复跑受影响用例。
- [x] 5.4 完成严格校验和用户分阶段验收，记录未覆盖项。按确认结果复盘、归档，再进入 A3。

## 验证命令

在仓库根目录使用现有虚拟环境与可解析 Playwright 的 Node 环境。专项测试需要发现并执行新增用例，不能以零用例通过。浏览器使用临时本机服务，运行结束释放服务。全部命令预期退出码为 0。

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_listening*.py' -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_dry_run.py' -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_ai_risk.py' -v
node tests/listening_timeline.cjs
node tests/listening_acoustic.cjs
node tests/listening_browser.cjs
node tests/listening_acoustic_browser.cjs
node tests/listening_review_browser.cjs
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
jy-openspec validate add-acoustic-timeline-analysis --strict
```
