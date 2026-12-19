# P · A2.4 资源与长轨补审（2026-12-16）

基线及 HEAD 为 e0713e1。相对基线改动与未跟踪文件共 59 项（排除 audits，PowerShell Sort-Object -Unique 排序，仓库相对路径、空格、文件大写 SHA256，LF 连接无末尾换行，UTF-8 再取 SHA256），前后均为 `4FAC56908CF6ED0072FD537B719EC226FC1C5EB6317481E2D9D17C39F1E6F8E4`。下文 L 指 vc_eval/workbench/listening，S 指本变更 OpenSpec 目录。

## 离线复现

仓库根执行 `.venv/Scripts/python.exe -B -X utf8 docs/mvc2-evaluation/audits/2026-12-16-a24/P_probe.py`。Windows Python 3.11.9、NumPy 2.4.6、libsndfile 1.2.2。单进程，临时独立 SQLite/WAL，真实 Jobs、Cache 和歌唱均衡档历史补算，模拟身份与内存取轨。48 kHz 单声道 WAV/MP3，种子 24，220 Hz 变幅。密集组只换成品，叠加门控 3810 Hz，每 32 ms 过驱 1 ms。均通过 rendering.py:44–71 校验。

|输入|提交至终态 s|进程 RSS 起/峰 MiB|载荷 B|库含 WAL、SHM B|lookup ms|
|---|---:|---:|---:|---:|---:|
|8 s 首轮|1.843|302/749|59885|312936|11.06|
|8 s 预热后|0.333|740/751|59885|312936|10.98|
|60 s 普通|2.285|748/873|414889|679616|11.72|
|60 s 密集失败|3.608|750/874|1012058|1750816|7.76|
|同库重试失败|0.309|755/782|1012058|1993896|7.24|

空库 135776 B。表取最终一次运行，约 5 ms 采样可能漏峰，首轮已预热 YIN，仍含首次加载。普通两长度均完成、零候选，载荷增至 6.93 倍。前次普通 60 s 耗时 5.722 s，单次值不能定性能线。

## P1 · 事件超限误报曲线，重试无法恢复

L/events.py:252–295 汇总 clip 1875、buzz 221、rough 50、backing 30、metallic 和 click 各 1。两轮均出现同一失败。L/acoustic_jobs.py:53–70,179–199 先写分项，最终 events 为 525649 B，超过 524288 B。双轨已成功（46601/40245 B），仅缺 events，回读 preliminary=true，2178 条新候选均不可见。重试仍拒同样字节数。

静读 vc_eval/workbench/static/acoustic.js:261–272,447–456,559–567，页面丢弃错误项名，显示“分析失败 · 曲线超出缓存限制”和“重试”，疑点区仍称“等待补算”，未误报未检出。S/design.md:37 允许超限失败，但原因与分项不符，违反 S/specs/acoustic-timeline-analysis/spec.md:28–31。建议按时间分块、完整发布，或明确事件超限、可用轨和分段建议。关闭须回归本例及限值 ±1 B，核对重试、播放和覆盖提示。

## P2 · 预算验收缺口

S/verification.md:85 的 4 MiB 仅限 profile-*，其余单项均限 512 KiB，64 MiB 只管载荷。重试含一次回读后库文件增加 243080 B，未证明泄漏。120 s 解码上限（L/analysis.py:12–27）对应每轨 6000 个 20 ms 帧，48 kHz 双声道 float32 约 44 MiB。L/acoustic.py:27–30,58–63 分块 YIN 和 FFT，但 L/events.py:244–250 及 vc_eval/voice_diagnostics.py:30–33 仍有整轨数组。静构每 40 ms 一个 clip，120 s 仅列表即 687884 B，未跑满长音频。建议 S/design.md:91–96 补 RSS、磁盘及取消延迟判据，按时长和密度分别验收。

仅量测资源。level、pitch、intonation、breath、tail_burst、rebound、extra_voicing、hiss、crackle 未逐类验证。F0/有声、CPPS/HNR、残余、调制、能量、时长、高音、归因、有效交集、合并窗、校准与评分未判准。未测保守、敏感和六参数手调、真实素材听感、浏览器、并发取消与满库淘汰。合成触发不代表自然发生率。待独立复核。

