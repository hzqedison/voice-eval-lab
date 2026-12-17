# MVC2 语音评测计划

目标是判断哪些处理能改善变声自然度、哪些场景会退化，以及结果能否复现。现有工具能做客观评分、真人盲听和 AI 诊断日志导出。独立 AI 盲评已完成首轮人机对照，与历史外部评分分开报告。具体范围、参数和通过标准以各次确认的 OpenSpec 为准。

## 当前进度与优先级 · 2026-12-17

第一批的[成品版本比较](LOCAL_RUN.md)和[从干声开始评测](DRY_RUN.md)均已可用。用户已完成干声流程与目录选择验证。两轮各完成 3/3，同一输入生成的三份成品摘要逐一一致，复测另有一条真实 AI 听评。[查看验收证据](../../openspec/changes/archive/2026-12-14-add-dry-voice-evaluation/verification.md)。

第二批 A1 [同步复听工作台](../../openspec/specs/synchronized-listening-workbench/spec.md)已通过用户验收，完成 23/23 项任务和 Windows 全仓 162 项回归。[复盘](../../openspec/changes/archive/2026-12-15-add-synchronized-listening-workbench/notes/retrospective.md) · [验证记录](../../openspec/changes/archive/2026-12-15-add-synchronized-listening-workbench/verification.md)。

A2 [声学时间轴与疑点复听](../../openspec/specs/acoustic-timeline-analysis/spec.md)已通过功能验收并归档，37/37 项完成。[复盘](../../openspec/changes/archive/2026-12-17-add-acoustic-timeline-analysis/notes/retrospective.md) · [验证记录](../../openspec/changes/archive/2026-12-17-add-acoustic-timeline-analysis/verification.md) · [审查与修复](audits/2026-12-16-repairs/README.md)。检测精度另按[独立盲听流程](ACOUSTIC_BLIND.md)验证。

[第二阶段 A 设计](LISTENING.md)中的 [A3 人工评价和证据](HUMAN_REVIEW.md)已通过用户验收并归档，10/10 项完成。[主规格](../../openspec/specs/human-review-evidence/spec.md) · [复盘](../../openspec/changes/archive/2026-12-17-add-human-review-evidence/notes/retrospective.md) · [验证记录](../../openspec/changes/archive/2026-12-17-add-human-review-evidence/verification.md)。第二批 B 负责匿名 A/B 和回票。第三批整合客观、真人和 AI 结果。详见[分批验收](SYSTEM.md)和[分期任务与验收样例](P1_TODO.md)。已有的[首版讨论稿](FIRST_PASS.md)供追溯。

P0.3 的精度验收和 P1.1 的新特征保留在[专项资料与待办](P0_EVIDENCE.md)，不阻塞工作台主流程。下表编号表示研究范围，实施顺序以当前优先级为准。

| 阶段 | 独立清单 | 本期要回答的问题 |
| --- | --- | --- |
| P0 | [音频输入验证、独立 AI 盲评、停顿误发声](P0_TODO.md) | 模型真的听到了音频吗？能定位短暂异常吗？ |
| P1 | [声学维度、消融对照与真人校准](P1_TODO.md) | 哪个处理改变了听感？AI 与真人在哪些场景意见不一致？ |
| P2 | [分场景调参与回归](P2_TODO.md) | 哪些参数适合默认启用，哪些只适合特定条件？ |

各期可以拆成多个独立交付的变更。只为当前准备实施的内容开提案。P0 的本地声学检测可独立于云端接入推进。P0.1 已验证 Antigravity CLI 的 ACP 音频输入，P0.2 [独立盲听](AI_LISTENING.md)已完成首轮人机对照。

## 首批归档索引 · 2026-12-14

五项变更已分别复盘并合入主规格，共完成 45 项任务。下表列出归档时在工作树基线 `4767745` 上重跑通过的 62 项专项用例。各份复盘包含验收与独立审查记录的入口。

| 主规格 | 任务 | 离线用例 | 归档记录 |
| --- | ---: | ---: | --- |
| [匿名听评核心](../../openspec/specs/acp-blind-judge/spec.md) | 5/5 | 9 | [复盘](../../openspec/changes/archive/2026-12-14-add-acp-blind-judge/notes/retrospective.md) |
| [批处理与双轨筛查](../../openspec/specs/blind-evaluation-batch/spec.md) | 14/14 | 5 + 11 | [复盘](../../openspec/changes/archive/2026-12-14-add-blind-evaluation-batch/notes/retrospective.md) |
| [离线匿名试听与回票](../../openspec/specs/blind-listening-ui/spec.md) | 5/5 | 1 | [复盘](../../openspec/changes/archive/2026-12-14-add-blind-listening-ui/notes/retrospective.md) |
| [本地成品比较](../../openspec/specs/local-evaluation-run/spec.md) | 14/14 | 20 | [复盘](../../openspec/changes/archive/2026-12-14-add-local-evaluation-run/notes/retrospective.md) |
| [从干声开始评测](../../openspec/specs/dry-voice-evaluation/spec.md) | 7/7 | 16 | [复盘](../../openspec/changes/archive/2026-12-14-add-dry-voice-evaluation/notes/retrospective.md) |

另跑 Web 与排序回归 10 项，首次有 1 项 SSE 读取超时，单项与整组复跑均通过。详见[盲听页面复盘](../../openspec/changes/archive/2026-12-14-add-blind-listening-ui/notes/retrospective.md)。本轮未执行全仓发布测试。P0.3 的独立标注验收仍在[专项清单](P0_TODO.md)中。

## 每个变更都要走的流程

1. **讨论细节**。从清单选定一项，明确使用者、输入输出、失败行为、数据授权、成本、非目标及验收样例。记录分歧与待确认项。
2. **提案并确认**。在实际改动的仓库检查已有 OpenSpec 和活动变更。首次初始化时检查生成文件、根目录条目上限和现有 `AGENTS.md`，保留仓库约定。建立或更新相应 change 的 `proposal.md`、`design.md`、`specs/*/spec.md` 和 `tasks.md`，写清正常、异常和兼容场景。执行 `openspec validate <change-id> --strict`，与需求方确认后实施。范围、验收标准或数据边界发生实质变化时，重新讨论、更新 Spec、严格校验并确认后再继续。
3. **实施与验证**。按任务逐项实现，记录基线版本、完整差异范围、测试命令、结果及未覆盖项。按仓库规则执行离线回归和适用的界面检查。涉及另一仓库的运行时代码时，在对应仓库另行跟踪变更并互链。
4. **独立审查**。每次变更实现和自测后，单独新建只读审查 agent，关闭历史继承（`fork_context=false` 或等效方式）。只给需求、确认的 Spec、仓库约定、基线、完整变更范围（含新增文件）和复现入口。不给编码对话、作者的预期结论或其他审查意见。审查员独立核对验收场景、回归、盲测泄漏、数据边界、性能及测试缺口，输出严重性、位置、复现方式和影响。不得由实现者代审，也不能将多次变更攒到期末共审。
5. **修复、复审、归档**。逐条记录处理决定和证据，修复后回归并由隔离审查员复核最终差异。审查未执行、阻断项未闭环或验收未通过时保留待办。通过后复盘、归档 Spec，回填对应清单。阶段完成需覆盖其下每个变更。

## 每个变更的记录模板

在对应清单末尾按变更复制一份。证据可引用仓库内相对路径或脱敏报告编号。不得提交录音、凭据、本机路径和私有日志。

- 关联 TODO、仓库、change ID、基线与最终审查版本
- 讨论结论、提案确认、Spec 校验及验收证据
- 隔离审查记录、发现、处理决定、复审结论、剩余风险
- 复盘与归档位置
