"""Rich before/after feature guides for hover popovers and pinned help dialogs across Voice Eval Lab."""

from __future__ import annotations

from typing import Dict

from ..i18n import get_ui_language

_TABLE_STYLE = (
    "width:100%;border-collapse:collapse;border:1px solid #DADCE0;margin:6px 0 8px 0;font-size:12px;"
)
_TH_STYLE = "background:#F1F3F4;color:#202124;padding:5px 7px;text-align:left;border:1px solid #DADCE0;"
_TD_STYLE = "padding:5px 7px;border:1px solid #E8EAED;vertical-align:top;color:#3C4043;"
_TIP_STYLE = (
    "background:#EEF4FF;border-left:3px solid #1A73E8;color:#1E3A8A;"
    "padding:6px 9px;border-radius:4px;font-size:11.8px;margin-top:6px;"
)


def _table(headers: tuple[str, str, str], rows: list[tuple[str, str, str]]) -> str:
    th = "".join(f"<th style='{_TH_STYLE}'>{h}</th>" for h in headers)
    trs = []
    for a, b, c in rows:
        trs.append(
            f"<tr><td style='{_TD_STYLE}'><b>{a}</b></td>"
            f"<td style='{_TD_STYLE}'>{b}</td>"
            f"<td style='{_TD_STYLE}background:#F8FAFD;'>{c}</td></tr>"
        )
    return f"<table style='{_TABLE_STYLE}'><tr>{th}</tr>{''.join(trs)}</table>"


_ZH_GUIDES: Dict[str, Dict[str, str]] = {
    "blind": {
        "title": "双盲校准 · 使用说明与效果对照",
        "subtitle": "不看文件名凭人耳盲选，反推哪个模型更懂你 & 个性化 4 组权重",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>① 一句话定位：</b>隐藏真实文件名盲听 A/B 打分，找出与你真实听感一致率最高的开源引擎，并自动拟合更贴近人耳的 4 组权重比例。</p>"
            "<p style='margin:4px 0 4px 0;color:#202124;'><b>② 怎么用（4 步）：</b></p>"
            "<ol style='margin:0 0 6px 18px;padding:0;color:#3C4043;line-height:1.55;'>"
            "<li>点击 <b>从对比评测页导入</b>（快速体验）或 <b>选择两个产品目录同名配对</b>（正式校准建议 ≥15 题）。</li>"
            "<li>建议勾选底部 <b>等响度试听</b>（可按需在底部下拉框切换耳机/外放），试听神秘声音 A / B 后凭直觉投票（支持平手、快捷键 A/B 与行点击跳转）。</li>"
            "<li>点击 <b>揭晓结果并校准多引擎权重</b>（已有缓存秒出结果），右侧将直接预览 <b>应用前 vs 应用后</b> 排名变化。</li>"
            "<li>觉得预览更符合听感，再点击 <b>应用校准权重</b> 同步到「对比评测」。</li>"
            "</ol>"
            "<p style='margin:4px 0 2px 0;color:#202124;'><b>③ 使用前后差异对比：</b></p>"
            + _table(
                ("影响项", "使用前（默认配置）", "点【应用校准权重】后"),
                [
                    ("4 组加权比例", "固定 30% / 30% / 20% / 20%", "<b>实时更新</b>为拟合权重（单项限定 5%–55%）"),
                    ("综合总分与排名", "按通用默认比重汇总", "<b>瞬间无重跑重算</b>总分、S/A/B/C 与排名"),
                    ("13 引擎 / 4 维度单科分", "客观测量值", "<span style='color:#137333;'><b>完全不变</b></span>，绝不篡改客观测量分"),
                    ("默认 config.yaml", "基准默认值", "<span style='color:#137333;'><b>不覆盖</b></span>，仅存 config_calibrated.yaml；权重调优页可一键恢复"),
                ],
            )
            + f"<div style='{_TIP_STYLE}'><b>核心结论：</b>双盲校准<b>只调整汇总时的权重比例</b>，放心试听测试；建议 ≥15 组同名配对后再保存为默认权重。</div>"
        ),
    },
    "timeline": {
        "title": "秒级排障曲线 & 1:1 波形对齐 · 使用说明",
        "subtitle": "四轨同轴毫秒卡点定位，按 Tab / 1–9 原地秒切听同一句话",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>① 一句话定位：</b>把 UTMOSv2 自然度、0.5 秒 MidHNR 清脆度/卡痰、CAM++ 音色漂移与 <b>第 4 轨实时波形进度条</b> 锁死在同一时间轴上精听对比。</p>"
            "<p style='margin:4px 0 4px 0;color:#202124;'><b>② 高效快捷键与操作：</b></p>"
            "<ul style='margin:0 0 6px 18px;padding:0;color:#3C4043;line-height:1.55;'>"
            "<li><b>单击 / 拖动第 4 轨波形：</b>精准跳点或拖动进度手柄实时擦洗，蓝线与曲线红叉 0px 同轴。</li>"
            "<li><b>顶部曲线按住拖动 / [设起点 A][设终点 B]：</b>框选 A-B 区间死磕循环复听；<code>[</code> / <code>]</code> 跳上/下卡点。</li>"
            "<li><b>按 Tab 或数字 1–9 / 点胶囊：</b>保持当前播放位置原地秒切不同方案；双击胶囊独显 (Solo)。</li>"
            "</ul>"
            "<p style='margin:4px 0 2px 0;color:#202124;'><b>③ 开启「对齐开口 (卡点)」前后差异：</b></p>"
            + _table(
                ("影响项", "关闭（默认文件时间轴）", "开启【对齐开口 (卡点)】后"),
                [
                    ("X 轴坐标", "从各文件 0.00s 绝对起点排列", "按 10ms 语音能量互相关<b>对齐开口同一句</b>"),
                    ("按 Tab 秒切行为", "沿用同一个文件绝对秒数", "<b>自动换算目标文件毫秒位置</b>，切过去仍是同一字"),
                    ("评测分数结果", "100% 确定性得分", "<span style='color:#137333;'><b>完全不变</b></span>，仅用于视觉与试听对齐"),
                ],
            )
            + f"<div style='{_TIP_STYLE}'><b>提示：</b>若各样本录前空白长短不一（如原声 1s 开口、变声 2.5s 开口），打开「对齐开口 (卡点)」后做 Tab 盲切最准。</div>"
        ),
    },
    "weights": {
        "title": "权重调优与双盲引导 · 使用说明与效果对照",
        "subtitle": "零重跑毫秒重算总分与排名；支持一键场景预设与跳转双盲自动拟合",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>① 为什么默认是 30/30/20/20：</b>这并非学术唯一标准，而是针对实时变声的<b>通用工程起点</b>（自然度+声学 60% 守住听感底线，清晰度+稳定情感 40% 守住不吞字不露原声）。</p>"
            "<p style='margin:4px 0 4px 0;color:#202124;'><b>② 怎么用：</b></p>"
            "<ol style='margin:0 0 6px 18px;padding:0;color:#3C4043;line-height:1.55;'>"
            "<li>可直接点上方<b>场景预设</b>（均衡 / 娱乐主播 / 游戏开黑）或拖动滑块实时重排。</li>"
            "<li>不确定怎么拉时，点底部引导卡<b>一键导入当前样本去双盲校准</b>，靠人耳盲听反推比重。</li>"
            "<li>顶部徽标随时展示当前权重来源；点 <b>保存为默认权重</b> 才写入 <code>config.yaml</code>。</li>"
            "</ol>"
            + _table(
                ("操作方式", "作用范围", "是否修改 config.yaml"),
                [
                    ("场景预设 / 拖动滑块", "当前会话实时重排名次与总分", "否（<b>0 秒内存重算</b>）"),
                    ("点底部【去双盲校准】并应用", "同步双盲拟合权重至当前会话", "否（另存 config_calibrated.yaml）"),
                    ("点【保存为默认权重】", "持久化到 config.yaml，下次启动沿用", "<b>是</b>"),
                ],
            )
            + f"<div style='{_TIP_STYLE}'><b>提示：</b>切换底部播放设备下拉框可随时切换耳机/音响；所有权重变化都<b>不会修改</b> 13 个引擎单科测量分。</div>"
        ),
    },
    "batch": {
        "title": "批量对标 · 使用说明与效果对照",
        "subtitle": "多产品 / 多迭代版本目录全量回归测试，一键产出 Excel + AI 排障日志",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>① 一句话定位：</b>同时拖入多个产品/迭代版本目录（每目录代表 1 个方案），批量跑全套客观评测并输出横向胜率汇总表。</p>"
            "<p style='margin:4px 0 4px 0;color:#202124;'><b>② 目录准备与步骤：</b></p>"
            "<ol style='margin:0 0 6px 18px;padding:0;color:#3C4043;line-height:1.55;'>"
            "<li>为每个方案建文件夹（如 <code>v2.4/</code>、<code>竞品A/</code>），拖入上方区域。</li>"
            "<li>可选填 <b>原声目录</b>（按<b>同名文件</b>自动配对算去原声与 F0 韵律）与 <b>文案表 TSV/CSV</b>。</li>"
            "<li>点击底部 <b>开始批量对标</b>，结束后自动汇总均分榜、明细表与可复制 AI 排障报告。</li>"
            "</ol>"
            + _table(
                ("对比项目", "对比评测（第 1 页）", "批量对标（本页）"),
                [
                    ("适用场景", "精细诊断 2–6 条典型样本 + 秒级听诊", "<b>大批量版本回归（10–100+ 句语料）</b>"),
                    ("输出产物", "雷达图 + DAW 曲线 + 梅尔频谱", "方案维度均值总榜 + Excel/Markdown 全量报告"),
                ],
            )
            + f"<div style='{_TIP_STYLE}'><b>关键规范：</b>配对原声目录或两套变声对比时，同一句话的音频<b>文件名（不含后缀）需保持一致</b>（如 <code>test_01.wav</code>）。</div>"
        ),
    },
    "history": {
        "title": "历史记录 · 使用说明与效果对照",
        "subtitle": "每一次评测自动归档不可变快照，Ctrl 选两条瞬间出版本回归 Diff",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>① 一句话定位：</b>自动保存每次评测完整指标、得分、ASR 文本与参数指纹，方便随时回看或做迭代前后量化对比。</p>"
            "<p style='margin:4px 0 4px 0;color:#202124;'><b>② 怎么用：</b></p>"
            "<ul style='margin:0 0 6px 18px;padding:0;color:#3C4043;line-height:1.55;'>"
            "<li><b>单击 1 条记录：</b>右侧直接查看结构化快照与各引擎明细。</li>"
            "<li><b>按住 Ctrl 选中 2 条记录 + 点【对比选中的 2 个版本】：</b>自动计算全维度分差（正负 Δ）与胜负变化，并支持一键复制给 AI 助手分析回归原因。</li>"
            "</ul>"
            + _table(
                ("操作模式", "当前展示内容", "对既有记录的影响"),
                [
                    ("单击查看 / 复制日志", "单次完整客观评测报告", "只读不修改历史归档"),
                    ("Ctrl 选 2 条【对比版本】", "跨版本 4 维度与引擎逐项 Δ 变化表", "只读比对，原 JSON 快照永久保留"),
                ],
            )
        ),
    },
    "models": {
        "title": "模型缓存 & 离线迁移 · 使用说明与效果对照",
        "subtitle": "查看 13 个引擎本地缓存、切换国内镜像加速与团队一键打包分发",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>① 一句话定位：</b>集中管理本机所有开源模型权重，默认锁版本保证 <code>0.0000</code> 确定性复现与断网本地秒跑。</p>"
            "<p style='margin:4px 0 4px 0;color:#202124;'><b>② 常用操作：</b></p>"
            "<ul style='margin:0 0 6px 18px;padding:0;color:#3C4043;line-height:1.55;'>"
            "<li><b>国内无梯子 / 下载慢：</b>镜像策略选 <b>自动检测</b> 或 <b>强制国内镜像</b> → 点应用，再点 <b>补齐 / 同步最新模型</b>。</li>"
            "<li><b>团队新电脑零下载部署：</b>在已就绪机器点 <b>导出离线模型包</b>（<code>models_cache.zip</code>），新机器直接点 <b>导入离线模型包</b> 即刻全绿就绪。</li>"
            "</ul>"
            + _table(
                ("运行策略", "启动与评测时的行为", "联网需求"),
                [
                    ("所有勾选模型已本地就绪", "启用 <b>离线缓存守卫</b>，跳过远端请求秒开即测", "<span style='color:#137333;'><b>0 网络耗时，断网可用</b></span>"),
                    ("手动点【检查全部更新】", "仅此时联网核对上游新版本并提示差异", "需联网（默认版本锁定不自动覆盖）"),
                ],
            )
        ),
    },
}

_EN_GUIDES: Dict[str, Dict[str, str]] = {
    "blind": {
        "title": "Blind Calibration · Quick Guide & Before/After Impact",
        "subtitle": "Hide filenames to vote with your ears, then fit objective weights to human preference",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>1. Purpose:</b> Present randomized A/B clips without filenames to measure how well each open-source engine agrees with human listening and fit balanced 4-group weights.</p>"
            "<p style='margin:4px 0 4px 0;color:#202124;'><b>2. Workflow (4 Steps):</b></p>"
            "<ol style='margin:0 0 6px 18px;padding:0;color:#3C4043;line-height:1.55;'>"
            "<li>Click <b>Import from Compare</b> (quick try) or <b>Match Two Folders</b> (recommended ≥15 paired clips).</li>"
            "<li>Keep bottom <b>Equal Loudness</b> checked, audition A/B, and vote blindly.</li>"
            "<li>Click <b>Reveal & Calibrate Weights</b> to view engine agreement rankings plus a <b>Before vs After</b> preview table.</li>"
            "<li>Click <b>Apply Calibrated Weights</b> if the preview ranking aligns with your ears.</li>"
            "</ol>"
            "<p style='margin:4px 0 2px 0;color:#202124;'><b>3. What Changes After Applying?</b></p>"
            + _table(
                ("Scope", "Before (Default)", "After [Apply Calibrated Weights]"),
                [
                    ("4-Group Weight Mix", "Fixed 30% / 30% / 20% / 20%", "<b>Live-updated</b> fitted percentages (5%–55% bounds)"),
                    ("Composite Score & Rank", "Scored with default weights", "<b>Instant zero-rerun recompute</b> of totals & S/A/B/C ranks"),
                    ("13 Engines & 4 Group Scores", "Raw model measurements", "<span style='color:#137333;'><b>Unchanged</b></span> — objective sub-scores stay untouched"),
                    ("Default config.yaml", "Factory baseline", "<span style='color:#137333;'><b>Not overwritten</b></span> (saved to config_calibrated.yaml; 1-click Reset)"),
                ],
            )
            + f"<div style='{_TIP_STYLE}'><b>Key Takeaway:</b> Blind calibration <b>only tunes group weights</b>, never underlying engine scores.</div>"
        ),
    },
    "timeline": {
        "title": "Timeline Curves & 1:1 Waveform · Quick Guide",
        "subtitle": "Coaxial millisecond scrubbing across 4 tracks + Tab in-place A/B comparison",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>1. Purpose:</b> Lock UTMOSv2 naturalness, 0.5s MidHNR vocal clarity, CAM++ timbre stability, and a <b>4th 1:1 Waveform Scrub Bar</b> onto one pixel-aligned timeline.</p>"
            "<p style='margin:4px 0 4px 0;color:#202124;'><b>2. Precision Controls:</b></p>"
            "<ul style='margin:0 0 6px 18px;padding:0;color:#3C4043;line-height:1.55;'>"
            "<li><b>Click / Drag Waveform (Track 4):</b> Scrub smoothly at ms precision; blue playhead aligns 1:1 with red-× dips above.</li>"
            "<li><b>Drag Top Curves / Set A & B:</b> Create tight A-B audition loops; <code>[</code> / <code>]</code> jumps prev/next dip.</li>"
            "<li><b>Tab or Keys 1–9:</b> Flip models at the same phrase position; double-click pills to Solo.</li>"
            "</ul>"
            + _table(
                ("Behavior", "Sync Onset OFF (Default)", "Sync Onset ON"),
                [
                    ("X-Axis Time Origin", "Absolute file timestamps (0.00s)", "<b>Cross-correlated speech onset</b> aligned across clips"),
                    ("Tab A/B Switching", "Keeps raw file timestamp", "<b>Automatically offsets target seek time</b> to match exact word"),
                    ("Evaluation Scores", "0.0000 deterministic", "<span style='color:#137333;'><b>Unchanged</b></span> — visual & audition alignment only"),
                ],
            )
        ),
    },
    "weights": {
        "title": "Weight Tuning & Blind Guide · Quick Guide",
        "subtitle": "Zero-rerun recomputation with scenario presets & 1-click Blind Calibration bridge",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>1. Why 30/30/20/20 by default?</b> It is an engineering prior for real-time VC (60% perceptual naturalness + acoustics, 40% intelligibility + stability/de-ID), not a fixed academic standard.</p>"
            + _table(
                ("Action", "Scope", "Overwrites config.yaml"),
                [
                    ("Presets / Drag Sliders", "Instant in-memory update + source badge", "No (<b>instant</b>)"),
                    ("1-Click Blind Calibration Bridge", "Auto-fits weights to your human blind votes", "No (saves config_calibrated.yaml)"),
                    ("Save as Default", "Persists into config.yaml for future runs", "<b>Yes</b>"),
                ],
            )
            + f"<div style='{_TIP_STYLE}'><b>Tip:</b> Click the Blind Calibration card below to auto-import loaded samples and let your ears fit the ratios. Use the bottom bar output selector anytime to switch headphones/speakers.</div>"
        ),
    },
    "batch": {
        "title": "Batch Benchmark · Quick Guide",
        "subtitle": "Compare full folders across versions or competitors with Excel & AI reports",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>1. Purpose:</b> Drop multiple system folders (one folder per product/version) to run multi-sentence statistical regression.</p>"
            "<ul style='margin:0 0 6px 18px;padding:0;color:#3C4043;line-height:1.55;'>"
            "<li>Match filenames across <b>Source Dir</b> and product folders (e.g. <code>clip_01.wav</code>) to enable de-ID & F0 prosody scoring.</li>"
            "<li>Outputs system-level mean leaderboards + Excel & Markdown AI debug logs.</li>"
            "</ul>"
            + _table(
                ("Dimension", "Compare (Tab 1)", "Batch Benchmark (This Tab)"),
                [
                    ("Best For", "Inspecting 2–6 single clips + timelines", "<b>Large corpus regression (10–100+ clips)</b>"),
                    ("Deliverables", "Radar + DAW Curves + Mel-Spec", "System average leaderboard + Excel/MD batch pack"),
                ],
            )
            + f"<div style='{_TIP_STYLE}'><b>Note:</b> Matching stems across Source & system folders unlocks automatic de-ID & F0 prosody scoring.</div>"
        ),
    },
    "history": {
        "title": "History Archive & Diff · Quick Guide",
        "subtitle": "Automatic immutable snapshots + Ctrl-select 2 runs for regression diffing",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>1. Purpose:</b> Browse every saved run or Ctrl-select 2 snapshots and click <b>Compare 2 Versions</b> to audit exact score deltas.</p>"
            + _table(
                ("Mode", "Output", "History Files"),
                [
                    ("Click 1 Row", "Full structured JSON/Markdown summary", "Read-only"),
                    ("Ctrl + 2 Rows Diff", "Per-dimension & per-engine Δ table", "Read-only"),
                ],
            )
        ),
    },
    "models": {
        "title": "Model Cache & Offline Pack · Quick Guide",
        "subtitle": "Manage local model weights, mirror speed selection & zero-download team sync",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>1. Purpose:</b> Keep all 13 models locally cached & version-pinned for offline zero-drift reproducibility.</p>"
            + _table(
                ("State", "Startup & Eval Behavior", "Network Needed"),
                [
                    ("All Selected Models Ready", "Runs inside <b>offline cache guard</b> (zero HF requests)", "<span style='color:#137333;'><b>Offline ready</b></span>"),
                    ("Team Deployment", "<b>Export Offline Pack</b> (.zip) → <b>Import</b> on any machine", "Offline transferable"),
                ],
            )
        ),
    },
}


def get_feature_guide(key: str) -> Dict[str, str]:
    """Return localized rich guide metadata (`title`, `subtitle`, `html`) for a workspace feature."""
    is_zh = get_ui_language() == "zh"
    bank = _ZH_GUIDES if is_zh else _EN_GUIDES
    return dict(bank.get(key) or bank["blind"])
