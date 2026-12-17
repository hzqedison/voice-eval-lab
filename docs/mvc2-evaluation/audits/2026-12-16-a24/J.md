# J 补审 · 双轨拒判与有效分母

**建议暂缓本项验收。** 实跑发现零交集仍报部分覆盖，待核实起音又能遮住整段缺口。未见这些拒判样例越界生成双轨告警。问题集中在结果解释和可核算性。

## 复现与口径

仓库根目录运行

```powershell
$env:OPENBLAS_NUM_THREADS=1
.venv/Scripts/python.exe -B docs/mvc2-evaluation/audits/2026-12-16-a24/J_probe.py
```

退出 0。HEAD=e0713e1，除 audits 外全树 16 改、43 未跟踪，含未改 risk.py 的运行前后指纹一致（探针 21–31）
`e9260a3650c0fa5428caf8cec8d6bd2b67654358ca876a29b63f6d1392c483f6`。
Python 3.11.9，NumPy 2.4.6，SciPy 1.17.1，soundfile 0.14.0，Node 22.10。

外部可达指符合解码契约，未走 HTTP。探针 48–98、143–180 用种子 7、135 Hz 六段包络和底噪生成内存 48 kHz WAV/MP3。解码后独立跑 risk、A1 和 dual。标 analyse 组另跑均衡歌声补算及 ReviewList.render（模拟 DOM）。A1 失败时 dual 短路，risk 原因取自独立对照。

R 指 vc_eval/ai_judge/risk.py，L 指 vc_eval/workbench/listening/，E 指其 events.py。指标见 R:123–145,153–184,187–258。16 kHz、10 ms 步长，P90 相对电平、3 kHz 高频占比差及增益、40 ms 周期性、谷底回升和共享起音决定 breath / tail_burst / extra_voicing / rebound，最短依次 40/30/30/30 ms。E:215–230 查前 180/180/140/320 ms、后 50 ms，仅传回升、增益及两轨周期性。三档及手调六参数均未传给 dual（E:252–275）。以下区间均为成品毫秒，右端不含。

## P1 · 零交集和未评范围丢失

guard1520 将成品 [510,810) 乘 .003，双轨截至 1520。A1 留 [990,1520)，R:261–293 排除坏窗并各护 32 帧后 valid 为空，连 _events 都未跑。E:193–233,293–295 仍给 partial、mapped_ms=530，音准 valid_ms=0。延至 1530 仅交 10，仍不足四类最短时长。对照 control 为 4000、clear、complete。

vc_eval/workbench/static/acoustic.js:557–567 默认实显“可信对齐 0.5 秒”“双轨证据不完整”和“可判定范围内没有匹配的疑点”。后句适用于已算的单轨项，无法据此排除双轨异常。E:257–275 内部交集确供音准和杂声使用，返回仅给 A1 总长。验收应分列映射、交集和逐类可评区间，零窗明确未评，空列表按项目说明。

## P1 · deferred 遮蔽 partial

shared 在 [210,290) 加 4700 Hz，干声/成品振幅 .004/.035，得到 shared_attack，交集 4000。仅将成品 [2130,2670) 乘 .1 后，shared+gap 的 risk 同时有 partial 和待核实气声。交集 [0,1840) ∪ [2960,4000) 共 2880。两组均无事件，均报 deferred、可信对齐 4.0 秒、部分起音待核实。去掉共享音保留缺口才显示证据不完整。E:231–233 提前返回，丢了缺口及待核实时刻。应独立保存覆盖状态、拒判原因和待核实区间，回归三组须区分有无 1120 ms 缺口及各自起音状态，不将共享起音判新增。

## P2 · 原因及边界

R:52–79、L/alignment.py:66–92、E:188–195。静音、100 ms 重复、1190 ms 短轨分别 flat/ambiguous/short，均 unavailable。成品截至 3400 为 truncated，guard1300 为 mismatch，A1 各有 3400/310，缺 offset 均报 conflict。应保留原因，仅双方有效偏移不同时报冲突。

成品独有末尾 200 Hz 强音 70→80 ms，clear/complete（3930/4000）跳至 truncated/conflict（交集零）。8 帧属经验门限，complete 只查重叠段，应标出未配对尾段。shift50 局部移位，A1 3180，交集 2350，改 60 ms 即 blocked=drift、unavailable、交集零。

**仅内部构造**（探针 117–131）。真实 risk 有效 [1520,1600)，置 A1 止于 1520/1530，交集 0/10，均 partial。217 Hz 正例始于 2750，A1 左界 2430→2440 丢 rebound，2610→2620 再丢 extra_voicing，强置偏移 90 得 conflict。未见跨窗保留。

直调 R:296–319，无源、空源、空成品、8 kHz 分别 unknown 并报 no_source、invalid_source、invalid_candidate、bandwidth。两侧坏字节均抛 LibsndfileError。A2 经 L/service.py:65–80 核双摘要，L/analysis.py:12–27 实测坏字节转 ValueError，E:183–190 另封 WAV。无页面崩溃证据。L/acoustic_jobs.py:197–217,297–307 另分失败与补算前缺项。

## 分母与缺口

OpenSpec add-acoustic-timeline-analysis 的 spec.md:30–31,55,123–124 和 design.md:54,83–86 要求区分未评、有效和零分母，未明确共存状态及各类窗口如何入分母。scripts/tools/acoustic_calibration.py:197–229,249–250 共用外给 unknown。设 1 个模拟误报，忽略缺口、手填上述缺口、全段未知，每分钟误报实得 15、20.83、不可计算。仅证输入敏感，未证线上误算。建议分开人工不可判与算法拒判，按类报两者及交集，保留拒判区真值供漏检审计。tests/test_listening_events.py:74–99 分测缺口与起音，宜加共存断言。

未查私人材料、完整浏览器、缓存重启、其他档实跑或评分回归。无盲听真值，感知一致性、阈值适用性及泛化精度未知。
