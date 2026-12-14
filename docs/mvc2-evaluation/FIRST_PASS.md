# MVC2 首版可用流程 · 讨论稿

2026-12-12 · [总计划](README.md) · [专项资料与待办](P0_EVIDENCE.md)

目标是让评测者拿到同一干声的两个输出后，在没有云服务的机器上完成一轮可复查的比较。优先复用已有能力。P0.3 和 P1.1 的专项精度改进保留，P1.2 的实验组织和 P1.3 的基本回收提前。P2 参数决策仍需独立验收。

## 当前可运行的路径

本机从 `results/mvc2-first-pass/README.md` 打开试跑记录。输入清单在 `results/mvc2-p0-evidence/study.json`。示例仅用本地 DNSMOS 模型及既有 DSP，未启用云端。不同引擎组合的总分不能横比。

在仓库根目录按下列步骤复跑，保留每批新目录。示例依赖当前虚拟环境与本机已缓存的 DNSMOS。

```powershell
$py = '.\.venv\Scripts\python.exe'
$e = 'results/mvc2-p0-evidence'
$out = 'results/run-' + [guid]::NewGuid().ToString('N')
$groups = Get-Content "$e/study.json" -Raw -Encoding UTF8 | ConvertFrom-Json
& $py scripts/ai_listen.py "$e/study.json" "$out/screen" --local-risk-only
if ($LASTEXITCODE) { throw '双轨报告生成失败' }
foreach ($g in $groups) {
    & $py scripts/eval_vc.py --device cpu --no-cache compare "$e/$($g.clips.head)" "$e/$($g.clips.fix)" --names head fix --source "$e/$($g.local_source)" --engines dnsmos --out-dir "$out/$($g.id)" --prefix study
    if ($LASTEXITCODE) { throw $g.id }
}
```

真人离线 A/B 现可通过 `vc_eval.blind_web.export_blind_web_bundle` 从两个同名文件目录生成试卷。本轮仅本机试用，组织者单独保留 answer_key.json，使用同模块的 analyze_blind_responses 分析对应 JSON。现有 A/B 包转 24 kHz 并可能转 MP3，适用于偏好试跑。独立 AI 页的 mapping.json 与答卷协议另见[使用说明](AI_LISTENING.md)。两种票不可混投。当前 AI CLI 的 --pages 依赖成功的远端听评，--local-risk-only 不能同时生成该页面。

### 复现本机盲听包和试次预览

**此试跑包仅限本机。** 本轮 source_dir 使用真实干声生成控制题，site 内含原声及其降质版，去掉答案表仍能听出原声。没有原声与候选的相应分发授权时不得分享。页面源码中的 t_anchor_01 与 anc_ 前缀会暴露控制题，不能用作严格防作弊验证。以下步骤仅用于复现实验。

接续上面的 PowerShell 变量执行。先按候选名整理目录，再按同一组 ID 把两份候选和干声分别复制为同名 WAV。预览不传 --allow-upload，不发起 AI 调用。四组各包含一题随机顺序配对、一题逆序、一题相同音频和一题截尾对照，共 16 个计划试次。

```powershell
& $py scripts/ai_listen.py "$e/study.json" "$out/preview" --mode pairs --controls
if ($LASTEXITCODE) { throw '试次预览失败' }
foreach ($role in 'head','fix','dry') {
    New-Item -ItemType Directory -Path "$out/input/$role" -ErrorAction Stop | Out-Null
    foreach ($g in $groups) {
        $file = if ($role -eq 'dry') { $g.local_source } else { $g.clips.$role }
        Copy-Item -LiteralPath "$e/$file" -Destination "$out/input/$role/$($g.id).wav" -ErrorAction Stop
    }
}
@'
from pathlib import Path
import sys
from vc_eval.blind_web import export_blind_web_bundle
p = Path(sys.argv[1])
assert not (p / "blind").exists()
print(export_blind_web_bundle(
    [(name, p / "input" / name) for name in ("head", "fix")],
    p / "blind", title="MVC2 · 离线对照试评", default_lang="zh",
    source_dir=p / "input" / "dry", seed=1212))
'@ | & $py - $out
if ($LASTEXITCODE) { throw '盲听包导出失败' }
```

### 本次验收记录

试跑使用现有导出器，4 个对照、1 个控制题共 10 条音频，在断网模式下通过 Edge 自动播放与 JSON 导出。测试答卷不进入人工统计。单独运行 Web 盲听导出回收测试和 26 项 AI 相关离线测试，均通过。历史 AI 盲听批次原票回放与原记录相同，当前四组尚无真人票。无需继续补听旧异常片段。

当前网页 A/B 包使用按序生成的题号，不同批次可重复，回收时依赖组织者选择正确的私有答案表。试跑包与其他批次分目录存放，避免跨批混用。统一入口首版应优先解决这个问题。

## 建议下一项 OpenSpec 的范围

讨论中的变更名为 `add-local-evaluation-run`。确认后再提案，验收前保留以下待办。

- [ ] 一份清单定义实验 ID、干声、候选、基线、场景、版本、预设和数据用途，按文件摘要追踪。先支持已渲染的 WAV，两版同干声，明确是否响度匹配。不同输出档位分别成组。
- [ ] 本地一次运行生成客观报告、双轨筛查、可选真人盲听包和独立映射。默认不出网。无模型或无参考时给出缺失原因，保留其他可用结果。新批次禁止覆盖旧证据。
- [ ] 默认不把干声打进试听包。添加原声需明确授权并在导出前列出包含的音轨。控制题和普通题使用相同格式随机标识与文件名，检查页面、内嵌数据和媒体元数据。
- [ ] 同一入口导入答卷，核对批次、匿名题号、音频映射和重复票。缺票显示待回收，禁止填零或自动择优。未提交前盲页不展示指标、文件名、版本和答案。
- [ ] 一个报告按干声和版本并列客观值、有效维度、风险复听、真人偏好和可选 AI 结果。保留 unknown、分歧、控制题、失败及使用成本。无云端结果仍能导出。缺少参考不评目标相似度。
- [ ] 验收使用两条干声 × 两个版本 × 两档。包含等同输出、拒评与缺模型、未投票、错批、重复票、中断恢复、离线运行和旧报告不变。自动化使用合成材料，真实素材仅本地验收。完成后另开无历史只读审查，修复并复核。

首版不扩展检测特征，不修改评分权重，不自动调参，不要求在线模型、新版桌面界面或 Voxcore 运行时改造。可选 AI 保留现有单独授权流程。结论以可追溯的对比为限。
