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
                    ("21 引擎（11 核心精锐）单科分", "客观测量值", "<span style='color:#137333;'><b>完全不变</b></span>，绝不篡改客观测量分"),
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
            "<li><b>锁定选中声音看圆点与红叉：</b>点亮样本胶囊即锁定焦点——鼠标悬浮曲线普通圆点或红叉（或顶部卡点标签）只展示<b>当前声音</b>的数据与病因，绝不被背景曲线抢焦点。</li>"
            "<li><b>逐个排查与只看当前：</b>点【只看当前】或双击胶囊进入独显排查；点【上一卡点 / 下一卡点】顺序步进（同步显示 <code>2/6</code> 进度并高亮图内气泡）；拖动框选或用【设起点 A / B】循环对比，<code>Tab</code> / <code>1–9</code> 原地切模型。</li>"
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
            "<li>可直接点上方<b>场景预设</b>（均衡 / 娱乐主播 / 游戏开黑 / 🎤 唱歌翻唱 35/25/10/30）或拖动滑块实时重排；测唱歌时切左侧「🎤 唱歌评测」会自动激活 <code>SingMOS-Pro</code> 与 <code>歌声宽域音准</code>。</li>"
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
            + f"<div style='{_TIP_STYLE}'><b>提示：</b>切换底部播放设备下拉框可随时切换耳机/音响；所有权重变化都<b>不会修改</b>各引擎单科测量分。</div>"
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
        "subtitle": "查看 21 个引擎（11 核心精锐 + 3 专项 + 7 归档）本地缓存、切换国内镜像加速与团队一键打包分发",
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
                    ("21 Engines (11 Core Elite) & 4 Groups", "Raw model measurements", "<span style='color:#137333;'><b>Unchanged</b></span> — objective sub-scores stay untouched"),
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
            "<li><b>Locked Focus on Hover:</b> Click a sample pill to lock focus — hovering any curve node or red × only inspects the <b>selected voice</b> without cross-talk from dimmed curves.</li>"
            "<li><b>Solo Active & Step-by-Step Dip Triage:</b> Toggle <b>Solo Active</b> (or double-click a pill) to isolate one voice; use <b>Prev/Next Dip</b> to step sequentially with <code>2/6</code> progress & auto-callout, drag/Set A-B to loop, and press <code>Tab</code> or <code>1–9</code> to flip models.</li>"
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
            "<p style='margin:0 0 6px 0;color:#202124;'><b>1. Why 30/30/20/20 (Speech) vs 35/25/10/30 (Singing)?</b> Both are domain priors — Singing boosts Naturalness (SingMOS-Pro 35%) + Pitch Stability (65–1100 Hz 30%) while lowering spoken ASR weight (10%).</p>"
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
            "<p style='margin:0 0 6px 0;color:#202124;'><b>1. Purpose:</b> Keep all 21 registered models (11 Core Elite + 3 Specialty + 7 Archived) locally cached & version-pinned for offline zero-drift reproducibility.</p>"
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


_JA_GUIDES: Dict[str, Dict[str, str]] = {
    "blind": {
        "title": "ブラインド校正 · 使い方と前後比較",
        "subtitle": "ファイル名を隠して聴感投票し、人の耳に最も合う 4 軸重みを推定",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>① 目的：</b>ファイル名を伏せた A/B 比較により、あなたの聴感と各オープンソースモデルの一致率と最適重みを算出します。</p>"
            + _table(
                ("項目", "適用前（初期値）", "【校正重みを適用】後"),
                [
                    ("4 軸の重み比率", "固定 30% / 30% / 20% / 20%", "聴感にフィットした比率（5%–55%）へ更新"),
                    ("総合点・順位", "既定比率で集計", "<b>再推論なし</b>で即座にスコア・順位を再計算"),
                    ("21 エンジン素点・config.yaml", "測定値 / 基準値", "<span style='color:#137333;'><b>変更なし</b></span>（config_calibrated.yaml へ別保存）"),
                ],
            )
        ),
    },
    "timeline": {
        "title": "時系列グラフ & 1:1 波形同期 · 使い方",
        "subtitle": "4 トラック同軸シーク + Tab キーで同位置を瞬時に比較",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>① 目的：</b>UTMOSv2・0.5秒明瞭度・CAM++ 音色安定性と <b>1:1 波形バー</b> を単一時間軸にロックします。ピル選択後は<b>選択中音声のみ</b>にフォーカスを固定し、丸点・赤×のホバーで詳細を表示、「選択のみ」と「前/次の異常点」で1つずつ確認できます。</p>"
            + _table(
                ("機能", "発話起点揃え OFF", "発話起点揃え ON"),
                [
                    ("時間軸の原点", "ファイルの先頭 0.00s", "音声エネルギー相互相関で<b>発話開始を自動同期</b>"),
                    ("評価スコア", "決定論的スコア", "<span style='color:#137333;'><b>不変</b></span>（表示・試聴の位置合わせのみ）"),
                ],
            )
        ),
    },
    "weights": {
        "title": "重み調整 & ブラインド連携 · 使い方",
        "subtitle": "再計算 0 秒のスライダー調整・用途別プリセット・ブラインド自動推定",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>① 会話 30/30/20/20 vs 歌唱 35/25/10/30：</b>用途に最適化された出発点です。下のブラインドカードから 1 クリックで実聴校正もできます。</p>"
            + _table(
                ("操作", "反映範囲", "config.yaml 更新"),
                [
                    ("プリセット / スライダー", "現セッションの総合点と順位を即再計算", "しない"),
                    ("ブラインド校正を適用", "フィット済みの重みを同期", "しない（config_calibrated.yaml 保存）"),
                    ("デフォルトとして保存", "次回起動時も維持", "<b>する</b>"),
                ],
            )
        ),
    },
    "batch": {
        "title": "一括ベンチマーク · 使い方",
        "subtitle": "複数製品フォルダを一括評価し Excel + AI 診断ログを出力",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>① 使い方：</b>各製品・バージョンのフォルダを複数ドロップするだけで平均ランキング表と詳細レポートを一括生成します（同名ステムで原音ペア対応）。</p>"
            + _table(
                ("比較", "比較評価タブ", "一括ベンチタブ"),
                [
                    ("対象規模", "2〜6 ファイルの精密診断・時系列解析", "<b>10〜100+ 文の大規模回帰テスト</b>"),
                    ("出力", "レーダー + 時系列 + メル比較", "製品平均リーダーボード + Excel/MD一式"),
                ],
            )
        ),
    },
    "history": {
        "title": "履歴アーカイブ & バージョン差分 · 使い方",
        "subtitle": "全実行結果を自動保存 · Ctrl で 2 件選択して回帰差分を即比較",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>① 使い方：</b>1 行クリックで詳細 JSON 閲覧、Ctrl で 2 行選んで【選択した 2 版を比較】を押すと全指標の Δ テーブルを生成します。</p>"
        ),
    },
    "models": {
        "title": "モデルキャッシュ & オフライン配布 · 使い方",
        "subtitle": "21 エンジンのローカルキャッシュ・国内ミラー切替・オフライン配布パック",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>① 目的：</b>モデル重みをバージョン固定でローカル管理し、オフラインでも 0.0000 決定論的再現を保証します。<b>エクスポート</b>した zip を他 PC で<b>インポート</b>すれば即座に全モデル準備完了になります。</p>"
        ),
    },
}

_KO_GUIDES: Dict[str, Dict[str, str]] = {
    "blind": {
        "title": "블라인드 보정 · 사용법 및 전후 비교",
        "subtitle": "파일명을 숨긴 청취 투표로 내 귀에 가장 잘 맞는 4축 가중치를 자동 피팅",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>① 목적:</b> 파일명을 숨긴 A/B 블라인드 비교로 각 오픈소스 엔진의 인간 청감 일치율과 최적 4축 비율을 산출합니다.</p>"
            + _table(
                ("항목", "적용 전 (기본값)", "[보정 가중치 적용] 후"),
                [
                    ("4축 가중치 비율", "고정 30% / 30% / 20% / 20%", "피팅된 비율(5%–55%)로 즉시 업데이트"),
                    ("종합 점수 및 순위", "기본 가중치 합산", "<b>재실행 없이 0초</b>로 총점·순위 재계산"),
                    ("21개 엔진 원점수·config.yaml", "객관 측정값 / 기본 설정", "<span style='color:#137333;'><b>변경 없음</b></span> (config_calibrated.yaml 에 별도 저장)"),
                ],
            )
        ),
    },
    "timeline": {
        "title": "시간축 곡선 & 1:1 파형 동기화 · 사용법",
        "subtitle": "4개 트랙 동축 밀리초 탐색 + Tab 키 제자리 전환 비교",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>① 목적:</b> UTMOSv2·0.5초 명료도·CAM++ 음색 안정성·<b>1:1 파형 막대</b>를 단일 시간축에 고정합니다. 배지를 선택하면 <b>현재 음성에만 포커스가 고정</b>되어 노드/빨간 × 호버 시 다른 음성이 섞이지 않으며, 「현재만 보기」와 「이전/다음 이상점」으로 하나씩 점검할 수 있습니다.</p>"
            + _table(
                ("항목", "발화 시작 정렬 OFF", "발화 시작 정렬 ON"),
                [
                    ("X축 시간 기준", "파일 절대 시작점(0.00s)", "음성 에너지 상호상관으로 <b>발화 시작 자동 정렬</b>"),
                    ("평가 점수", "결정론적 점수", "<span style='color:#137333;'><b>불변</b></span> (시각·청취 정렬 전용)"),
                ],
            )
        ),
    },
    "weights": {
        "title": "가중치 조정 & 블라인드 연동 · 사용법",
        "subtitle": "재추론 없는 실시간 순위 재계산 · 시나리오 프리셋 · 블라인드 보정 연결",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>① 대화 30/30/20/20 vs 가창 35/25/10/30:</b> 도메인별 권장 출발 비율입니다. 아래 블라인드 카드로 원클릭 청취 보정이 가능합니다.</p>"
            + _table(
                ("동작", "적용 범위", "config.yaml 저장"),
                [
                    ("프리셋 / 슬라이더", "현재 세션 총점·순위 즉시 반영", "안 함"),
                    ("블라인드 보정 적용", "피팅 가중치 동기화", "안 함 (config_calibrated.yaml 저장)"),
                    ("기본 가중치로 저장", "다음 실행에도 유지", "<b>함</b>"),
                ],
            )
        ),
    },
    "batch": {
        "title": "배치 벤치마크 · 사용법",
        "subtitle": "다중 제품 폴더 일괄 회귀 테스트 및 Excel/AI 리포트 생성",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>① 사용법:</b> 제품/버전별 폴더를 여러 개 드롭하면 평균 순위표와 전체 리포트를 생성합니다 (동일 파일명 매칭 시 원본 분리/F0 지원).</p>"
        ),
    },
    "history": {
        "title": "기록 아카이브 & 버전 비교 · 사용법",
        "subtitle": "모든 평가 자동 저장 · Ctrl 로 2개 선택해 점수 Δ 즉시 비교",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>① 사용법:</b> 행 1개 클릭 시 JSON 상세 확인, Ctrl 로 2개 선택 후 [선택한 2개 버전 비교]를 누르면 전 항목 차이표를 생성합니다.</p>"
        ),
    },
    "models": {
        "title": "모델 캐시 & 오프라인 팩 · 사용법",
        "subtitle": "21개 엔진 로컬 캐시 관리 · 미러 전환 · 팀 오프라인 배포",
        "html": (
            "<p style='margin:0 0 6px 0;color:#202124;'><b>① 목적:</b> 모든 모델 가중치를 버전 고정으로 관리해 오프라인에서도 0.0000 결정론적 재현성을 유지합니다.</p>"
        ),
    },
}


def get_feature_guide(key: str) -> Dict[str, str]:
    """Return localized rich guide metadata (`title`, `subtitle`, `html`) for a workspace feature."""
    lang = get_ui_language()
    bank = (
        _ZH_GUIDES
        if lang == "zh"
        else (_JA_GUIDES if lang == "ja" else (_KO_GUIDES if lang == "ko" else _EN_GUIDES))
    )
    return dict(bank.get(key) or bank["blind"])
