# N · 真实服务与复听页联动补审

2026-12-16，建议暂停此项验收。由 e0713e1 到当前工作树，含未跟踪文件，排除 audits 保护审查隔离。N_probe.cjs:11–16 对 59 个差异文件按路径和内容摘要汇总，运行前后 SHA-256 均为 `8e3021000657213007f6199e837d8187f5b1aaa73056a47ca4f245fc01f7a328`。

## 复跑与指标

仓库根目录 PowerShell，已有 Chrome 158.0.8127.37、Playwright 1.66.0-alpha-2026-12-10。探针自行调用 .venv Python，退出码 0 表示实验完成，按下表判定缺陷。

```powershell
$env:NODE_PATH="$env:LOCALAPPDATA/npm-cache/_npx/9833c18b2d85bc59/node_modules"
node docs/mvc2-evaluation/audits/2026-12-16-a24/N_probe.cjs
```

探针 17–60、88–211 行用 tests/test_listening.py 的 seed 建临时库。同实验 A、B 各 4 秒，初始同摘要，48 kHz 合成 233 Hz。真实 serve 仅绑定 127.0.0.1，Chrome 静音，未伪造响应。等均衡档完成，按原生时间选 1–2 秒，勾选当前 A，替换为等长 419 Hz MP3 或只改临时报告 output_sha。记录请求阶段、HTTP 与业务状态、告警、选区、双轨源数、播放和两下载按钮、媒体时钟及成品 WAV 数据摘要。浏览器、服务、临时库均已清理。

## P1 · 批量已确认当前双轨失效，页面仍能导出旧成品

|变更时点|服务实返|点击播放后约 350 ms 内时钟推进|
|---|---|---:|
|批前仅换成品|start 200，status 200 failed，三项均报音频已变更|352 ms|
|批前仅改报告摘要|start 400 报告版本已过期|379 ms|
|文件和报告一起换，另选 B|A start 400，B done、lookup 200|360 ms|
|首轮 status 前改摘要|status 400 报告版本已过期|360 ms|
|done 后批量 lookup 前换文件|lookup 400 音频已变更|360 ms|

五例均只在批量栏报错，当前栏仍称完成或已缓存，主告警为空。两源、选区和三个按钮仍可用，成品源 URL 未变。实际下载 5/5 均含 48000 帧浮点样本，PCM SHA-256 前 16 位均为旧版 `d31b3a9cb6f07191`，新版为 `ee01da4a286c7212`。每例再应用敏感档触发当前 lookup，同一错误返回 400 后源数归零、选区清空、三键禁用。未见服务向失效项返回错配测量。

路径相对 vc_eval/workbench。listening/service.py:65–80 与 dry.py:196–212 分验报告和文件。listening/acoustic_jobs.py:104–135、154–219、281 在不同阶段拒绝。static/acoustic.js:227–278 批量只累计错误，绕过 403–415 当前项处理。static/listening.js:500–520 直接切本地 Blob，未走 709–746 失效清理。

## 反例与关闭条件

有效 A 仅改 status 令牌，真实 400「分析订阅已过期」，仍可播放下载。当前 B 时让 A 报告过期，或扣住 A 的 start 至切到 B 并重选后放行，B 均保留选区并可播放下载。**P2 条件风险**：只在当前 lookup 请求注入旧配置版本，400 也清掉有效双轨。acoustic_jobs.py:226–229 先验参数，尚未验音频。未证明常规操作会产生该请求。

A2 增量 spec.md:11–13、21、31 与 A1 synchronized-listening-workbench/spec.md:18–19、45–47 合读要求拒绝失效旧选区、隔离迟到错误并保留有效播放。design.md:46、52 未明确批量失败如何通知播放器。建议区分身份、订阅、参数和计算错误，覆盖 200 failed 与 400，按实验、任务、双摘要及页面代次复核。五例均须清源禁下载，普通故障及跨任务对照须保留有效轨。tests/listening_acoustic_browser.cjs:169–189 模拟当前请求，无法替代本组回归。

仅验证上述代码与交互。未测干声替换、同摘要仅改指标、跨实验、后台预分析、保守档及手调、循环中失效或断点恢复。未验 15 类检测、F0、CPPS、HNR、归因、评分与真人感知，不能推断检测精度。
