# I · A2.4 后端作业、缓存与故障隔离补审

2026-12-16，建议暂缓运行时验收。两项 P1 待修复复核。

## 范围与复跑

HEAD=e0713e1。工作树含 untracked，排除 audits，59 个变更文件前后同指纹 `76ea83d63a9900717edaafbd1026b4809f17c07567f840e55de7ec1524405703`（I_probe.py:11–22）。根目录离线重跑，退出码 0。

```powershell
.venv/Scripts/python.exe -B -X utf8 docs/mvc2-evaluation/audits/2026-12-16-a24/I_probe.py
```

Python 3.11.9，临时 Store，tests/test_listening.py:17–46 合成 48 kHz WAV/MP3，甲乙同实验同内容 3 秒，丙另实验 2 秒。实跑 Listening.acoustic.request 与 SQLite，屏障控制返回，未开 HTTP。J 指 vc_eval/workbench/listening/acoustic_jobs.py，E 指同目录 events.py，I 指探针。依据 add-acoustic-timeline-analysis 的 spec.md:12–31、103–112，design.md:34–54，tasks.md:1.4–1.6、4.2。

## 发现与关闭条件

**P1 单行损坏使批量索引整体失败，重试不自愈**（I130–137）。乙事件 payload 改成 `{}`，摘要不符即删，缺 events，重试 done。改成 SQLite TEXT 字节 FF，J41–51 在 fetchone 解码时先抛 OperationalError，未到校验。甲单查正常，乙 lookup 与甲乙 index 同报错，retry 两轨成功、events 失败，再查仍报错。删除坏行重试后索引恢复 2 项。J236–246 未隔离该异常，server.py:97–106 按代码将回 500。建议按字节验摘要、逐行解码，区分坏行和数据库整体故障。应保留甲，乙可单项重建并区分失效与冷缺失，目前摘要失败与冷缺失均报 missing。

**P1 补评后旧订阅报完成**（I111–123）。只删共享事件终稿，甲算完待发布时执行 workbench/dry.py:188–194、262–317 的 retry/tick。pending 时轮询被拒，补评后 DSP 来源变 I2，音频摘要不变，事件键已变。放行后甲 done 3/3，立即查甲仍缺 events，乙命中旧键，甲显式重试恢复。J93–102、157–164 仅在未命中时于计算前比对报告，J185–219 复查 pair 仅验任务及音频，J126–135 状态无报告代次。未见甲读到乙旧事件。建议完成时逐订阅核对当前键，含命中分支，换版须明确过期或补算，保留乙有效结果。

**P2 错放的完整载荷可跨任务命中**（I157–163）。人为把丙行连同校验和复制到乙键，乙曲线 3000 ms、事件时长 2000 ms，missing 为空。J33–51 仅校验 payload，未绑定键及清单，295–307 回填当前配置和版本。建议绑定键、版本、分项及载荷，核对时长，错放应拒绝。本例与 FF 均为故障注入，未证明正常写入会错配或损坏。

**P2 分项失败粒度过粗**（I125–129）。仅令丙 textures 抛错，双轨保留，events 整体失败，临时 coverage 为空。重试成功，但已成功的 backing 共执行两次。E252–281、J169–201 在末尾统一发布，异常清空待存结果。Spec 应明确分项粒度，建议按检测族保存成功项与失败原因，重试不重算伴奏。

## 边界与反例

- I92–109，三订阅重叠，错任务取消被拒，取消首个后其余均完成，analyse 一次。替换乙文件后索引 2→1，甲仍可查。均衡热命中，保守、敏感和手调 click=10 均只缺事件。
- I139–155、176–190，末订阅在计算返回前取消不发布，在 J185–196 的 needed 判断后、复验返回前取消仍写入，均报 cancelled。建议约定提交界点，未观察到重启。关闭拒绝新请求，等待在途返回，未写该终稿，worker 已退出。J87–91 无等待超时。
- I165–174，E72–87 输入 48 kHz 单声道，每 40 ms 四点满幅。60/120 秒分别 1500/3000 个 clip，仅事件包装 342415/687915 B，J53–58 前者成功、后者超 512 KiB 拒写。设计允许失败，建议分块并区分事件超限与曲线超限。未验证 MP3 解码后能保留该波形。64 MiB 为载荷预算，非内存或库文件上界。

## 覆盖限制

按缓存路径核对 click、clip、level、metallic、pitch、intonation、backing、breath、tail_burst、rebound、extra_voicing、rough、hiss、buzz、crackle。F0/有声、RMS、CPPS/HNR、频带残余、调制、高音、交集与来源仅追到依赖层。六参 click/hf/period/high/duration/contrast 仅手调首项，未逐类触发。未测语音场景、百项压力、峰值资源、永久阻塞、浏览器、评分回归、真人及感知精度。方法有效性与感知一致性未知。
