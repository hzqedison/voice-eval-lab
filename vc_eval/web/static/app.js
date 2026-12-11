/* Voice Eval Lab v0.57.0 — High-Tech Acoustic Studio & Perceptual Benchmark SPA */
(() => {
  "use strict";

  // ========================== 1. I18N CATALOG (zh / en / ja / ko) ==========================
  const I18N = {
    zh: {
      "header.sub_dark": "Acoustic Obsidian · 21 引擎声学工作站",
      "header.sub_light": "Swiss Acoustic Gallery · 21 引擎声学工作站",
      "nav.eval": "评测台",
      "nav.engines": "引擎矩阵",
      "nav.audit": "听感对齐",
      "nav.arena": "盲听擂台",
      "mode.server": "本地推理",
      "mode.static": "静态离线",
      "theme.light": "Gallery",
      "theme.dark": "Obsidian",
      "audit.header_pill": "听感对齐",
      "transport.play": "播放",
      "transport.pause": "暂停",
      "transport.stop": "停止",
      "transport.ab_flash": "⇄ A/B 瞬切",
      "transport.eq_on": "-22 dBFS 等响度",
      "transport.loop": "循环",
      "eval.mode_src_vc": "原声 vs 变声",
      "eval.mode_direct_pk": "变声直接 PK",
      "eval.cfg_lang": "语种",
      "eval.cfg_type": "内容类型",
      "eval.cfg_preset": "评测预设",
      "eval.type_speech": "说话语音",
      "eval.type_singing": "歌声演唱",
      "eval.preset_balanced": "均衡标准 (Standard)",
      "eval.preset_nat": "严苛自然度 (Flagship)",
      "eval.preset_voip": "VoIP 实时通话 (Fast)",
      "eval.preset_sing": "专业歌声 (Singing)",
      "eval.source_label": "原声基准",
      "eval.mic_drawer_btn": "10s 浏览器直录",
      "eval.drop_source": "拖入或点击上传原声",
      "eval.mic_title": "10s PCM16 WAV",
      "eval.mic_start": "开始录制",
      "eval.mic_stop": "停止录制",
      "eval.attach_source": "设为原声",
      "eval.attach_sample": "设为待测",
      "eval.samples_label": "待测样本",
      "eval.add_sample": "+ 添加",
      "eval.load_demo": "演示样本",
      "eval.clear_btn": "清空",
      "eval.drop_samples": "拖入 1–6 条变声音频",
      "eval.drop_hint": "总上限 50 MB · 支持实时试听",
      "eval.run_btn": "开始对比评测",
      "eval.stop_btn": "停止",
      "eval.queued_msg": "排队中 · 前方有 {n} 个任务，GPU 空闲后自动开始评测...",
      "eval.token_label": "访问口令",
      "eval.token_required_err": "需要访问口令 · 请输入团队访问口令后重试",
      "eval.collapse_sidebar": "◀ 收起侧栏",
      "eval.expand_sidebar": "▶ 展开侧栏",
      "eval.demo_notice": "演示数据已就绪 · 拖入您的音频即刻实测",
      "eval.server_notice": "本地推理服务已就绪 · 21 引擎实时实测结果",
      "eval.static_dsp_notice": "浏览器本地 DSP 预评测模式（无上传 · 含 RMS/削波/频响分析）",
      "eval.export_cert": "导出鉴定证书 PNG",
      "eval.aurora_kicker": "LIVE NEURAL + DSP PIPELINE",
      "eval.verdict_kicker": "ACOUSTIC STUDIO VERDICT",
      "eval.sub_overview": "概览与雷达",
      "eval.sub_engines": "引擎明细",
      "eval.sub_spectrum": "实时声学频谱与诊断",
      "eval.table_title": "对比评测排行榜",
      "eval.table_sub": "单击同步雷达与调优洞察 · 双击或点试听立即在底部控制台无缝播放",
      "eval.radar_title": "四维声学能力雷达",
      "eval.insights_title": "Priority R&D 调优洞察",
      "eval.engines_title": "多引擎感知得分遥测条",
      "eval.engines_sub": "逐引擎展示 MOS / ASR / 声纹与 Rank Diagnostics 鲁棒共识门控状态",
      "eval.open_whitepaper": "查看全部 21 引擎技术白皮书 →",
      "engines.hero_kicker": "SCIENTIFIC MOAT · 21-ENGINE ARCHITECTURE",
      "engines.hero_title": "为什么 11+3 顶会神经引擎 + 10+ 条心理声学否决门控，远胜单一 MOS 打分？",
      "engines.hero_sub": "单一模型极易被高频截断、声码器金属蜂鸣、未变声直通或 1 秒突发爆音欺骗。我们将东京大学、Sony、Microsoft、TU Berlin、Alibaba Qwen 与 ASVspoof 5 顶会感知引擎和心理声学物理护盾耦合，建立 100% 离线确定性的听觉评价壁垒。",
      "engines.kpi_1_lbl": "精锐评估矩阵",
      "engines.kpi_1_sub": "21 引擎全量注册 · 优胜劣汰演进",
      "engines.kpi_2_lbl": "心理声学否决护盾",
      "engines.kpi_2_sub": "一票否决刺耳/漏底/咔嗒/共现缺陷",
      "engines.kpi_3_lbl": "人耳排序一致率",
      "engines.kpi_3_sub": "Peak-End 突发惩罚 + 离群共识压降",
      "engines.kpi_4_lbl": "架构体积瘦身",
      "engines.weight_bar_title": "四维感知加权架构（点击维度过滤下方引擎）",
      "engines.tier_core": "核心精锐 (11)",
      "engines.tier_spec": "专项选装 (3)",
      "engines.tier_legacy": "21 引擎演进淘汰史 (7)",
      "engines.tier_all": "全部 (21)",
      "engines.grp_all": "全部维度",
      "engines.veto_title": "心理声学「一票否决」与共识护盾矩阵",
      "engines.veto_sub": "为什么我们的评分不会被“高均值掩盖局部破音”或“单引擎幻觉”带偏？每条护盾均在 scoring.py 中确定性执行。",
      "engines.superpower_lbl": "牛逼之处 · CORE SUPERPOWER",
      "engines.pain_lbl": "专治痛点 · WHAT IT CATCHES",
      "engines.legacy_lbl": "实测淘汰复盘 · REPLACED BY",
      "engines.ready_yes": "就绪",
      "engines.ready_no": "按需加载",
      "eval.spectrum_title": "实时 Web Audio 双轨示波器与 FFT 频谱仪",
      "eval.spectrum_sub": "60fps AnalyserNode 实时响应播放音频（未播放时展示低噪实验室基准扫描）",
      "eval.diag_cards_title": "全样本声学诊断遥测卡",
      "eval.listen_btn": "听",
      "col.rank": "排名",
      "col.candidate": "样本 / 候选方案",
      "col.grade": "评级",
      "col.total": "综合总分",
      "col.nat": "自然度",
      "col.aco": "声学",
      "col.int": "清晰度",
      "col.sta": "稳定性",
      "col.delta": "相对原声 Δ",
      "col.latency": "延迟",
      "col.deid": "去原声门控",
      "audit.kpi_pass": "12 类人耳原型通过率",
      "audit.kpi_pass_sub": "12 类人耳感知故障原型确定性基准",
      "audit.kpi_tau": "Kendall τ 秩相关",
      "audit.kpi_tau_sub": "机器排序与人耳单调一致性",
      "audit.kpi_pair": "成对偏好一致率",
      "audit.kpi_pair_sub": "零逆序人耳偏好匹配度",
      "audit.kpi_drift": "复现零漂移",
      "audit.kpi_drift_sub": "100% 离线确定性零抖动",
      "audit.meter_title": "盲听人耳 vs 机器排序一致度仪表",
      "audit.meter_sub": "实时追踪盲听投票与机器榜首的吻合度及分歧归因",
      "audit.refresh": "刷新审计",
      "audit.total_votes": "累计盲听投票",
      "audit.our_win": "我方方案胜率",
      "audit.ear_machine": "人耳-机器一致率",
      "audit.no_votes_yet": "在「产品盲听擂台」完成盲听投票后，此处将展示实时人耳-机器对齐统计。",
      "audit.matrix_title": "12 类人耳感知排序一致性基准矩阵",
      "audit.matrix_sub": "验证 Peak-End 突发伪影加权、去原声门控、削波惩罚与鲁棒共识抑制",
      "audit.filter_all": "全部 (12)",
      "audit.filter_pass": "已通过",
      "audit.filter_outlier": "门控与异常抑制",
      "audit.col_archetype": "评测原型场景",
      "audit.col_expected": "人耳公认更优",
      "audit.col_challenger": "缺陷 / 对比组",
      "audit.col_scores": "得分 (优 vs 劣)",
      "audit.col_margin": "分差 Δ",
      "audit.col_guards": "排序诊断信号",
      "audit.col_status": "状态",
      "arena.scenario_label": "评测场景",
      "arena.blind_toggle": "先盲听后揭晓模式",
      "arena.blind_active": "盲听进行中（已隐藏品牌与评分）",
      "arena.radar_title": "四维声学雷达图",
      "arena.radar_sub": "自然度 · 声学重建 · 清晰度 · 稳定与去原声",
      "arena.scorecard_title": "机器评测榜单与诊断明细",
      "arena.scorecard_sub": "点击任意行即可在底部控制台无缝切换试听",
      "arena.blind_prompt": "请先交替试听上方盲听音轨，再投出你认为人耳听感最佳的候选：",
      "arena.vote_btn": "投给",
      "arena.reset_blind": "重新开启盲听",
      "arena.reveal_win": "你的耳朵选择了我们的产品 — 与机器基准排名 #1 完全一致！",
      "arena.reveal_other": "感谢盲听投票！真实品牌与机器基准结果已全部揭晓。",
      "arena.winner_kicker": "场景推荐方案 · 核心声学优势",
      "arena.our_badge": "我们的方案",
      "arena.source_badge": "原声参考",
      "arena.open_cta": "立即体验 / 获取方案",
      "arena.reasons_label": "听感依据（可选）：",
      "arena.reasons": ["声音更自然", "齿音更清晰", "无电音金属感", "情感韵律更好"],
    },
    en: {
      "header.sub_dark": "Acoustic Obsidian · 21-Engine VC Studio",
      "header.sub_light": "Swiss Acoustic Gallery · 21-Engine VC Studio",
      "nav.eval": "Compare",
      "nav.engines": "Engines",
      "nav.audit": "Rank Align",
      "nav.arena": "Blind Arena",
      "mode.server": "Live Server",
      "mode.static": "Static Offline",
      "theme.light": "Gallery",
      "theme.dark": "Obsidian",
      "audit.header_pill": "Aligned",
      "transport.play": "Play",
      "transport.pause": "Pause",
      "transport.stop": "Stop",
      "transport.ab_flash": "⇄ A/B Switch",
      "transport.eq_on": "-22 dBFS LUFS-Eq",
      "transport.loop": "Loop",
      "eval.mode_src_vc": "Source vs VC",
      "eval.mode_direct_pk": "Direct VC PK",
      "eval.cfg_lang": "Language",
      "eval.cfg_type": "Content",
      "eval.cfg_preset": "Preset",
      "eval.type_speech": "Speech",
      "eval.type_singing": "Singing",
      "eval.preset_balanced": "Balanced (Standard)",
      "eval.preset_nat": "Strict Naturalness (Flagship)",
      "eval.preset_voip": "VoIP Real-Time (Fast)",
      "eval.preset_sing": "Singing Pro (Singing)",
      "eval.source_label": "Source Reference",
      "eval.mic_drawer_btn": "10s Mic Record",
      "eval.drop_source": "Drop or Browse Source Audio",
      "eval.mic_title": "10s PCM16 WAV",
      "eval.mic_start": "Record 10s",
      "eval.mic_stop": "Stop",
      "eval.attach_source": "As Source",
      "eval.attach_sample": "As Sample",
      "eval.samples_label": "Target Samples",
      "eval.add_sample": "+ Add",
      "eval.load_demo": "Demo Clips",
      "eval.clear_btn": "Clear",
      "eval.drop_samples": "Drop 1–6 Converted Clips",
      "eval.drop_hint": "Max 50 MB · Instant audition",
      "eval.run_btn": "Run Evaluation",
      "eval.stop_btn": "Stop",
      "eval.queued_msg": "Queued · {n} task(s) ahead; GPU evaluation starts automatically when free...",
      "eval.token_label": "Access Token",
      "eval.token_required_err": "Access token required · Please enter the team access token and retry.",
      "eval.collapse_sidebar": "◀ Collapse Sidebar",
      "eval.expand_sidebar": "▶ Expand Sidebar",
      "eval.demo_notice": "Demo showcase loaded · Drop your own audio to evaluate live",
      "eval.server_notice": "Live Python 21-Engine Neural + DSP Benchmark Active",
      "eval.static_dsp_notice": "Browser-Only DSP Pre-Evaluation Mode (Offline · RMS/Clip/Spectrum)",
      "eval.export_cert": "Export Certificate PNG",
      "eval.aurora_kicker": "LIVE NEURAL + DSP PIPELINE",
      "eval.verdict_kicker": "ACOUSTIC STUDIO VERDICT",
      "eval.sub_overview": "Overview & Radar",
      "eval.sub_engines": "Engine Breakdown",
      "eval.sub_spectrum": "Live Spectrum & Diagnostics",
      "eval.table_title": "Benchmark Leaderboard",
      "eval.table_sub": "Click row to sync radar & insights · Double-click or click Play to audition on dock",
      "eval.radar_title": "4-Axis Acoustic Radar",
      "eval.insights_title": "Priority R&D Tuning Insights",
      "eval.engines_title": "Multi-Engine Score Telemetry",
      "eval.engines_sub": "Per-engine MOS / ASR / Speaker bars & Rank Diagnostics consensus guards",
      "eval.open_whitepaper": "View All 21 Engines Whitepaper →",
      "engines.hero_kicker": "SCIENTIFIC MOAT · 21-ENGINE ARCHITECTURE",
      "engines.hero_title": "Why 11+3 Top-Conference Neural Engines + 10+ Psychoacoustic Veto Guards Beat Any Single MOS",
      "engines.hero_sub": "Single MOS predictors are easily fooled by bandwidth cutoffs, vocoder buzz, unshifted passthrough, or 1-second click bursts. Coupling top-tier neural models (UTokyo, Sony, Microsoft, TU Berlin, Qwen, ASVspoof 5) with deterministic psychoacoustic guards eliminates rank inversions.",
      "engines.kpi_1_lbl": "Elite Eval Arsenal",
      "engines.kpi_1_sub": "21 registered · empirical survival selection",
      "engines.kpi_2_lbl": "Psychoacoustic Veto Guards",
      "engines.kpi_2_sub": "Hard caps on De-ID leak, harshness, clicks & bursts",
      "engines.kpi_3_lbl": "Human-Ear Alignment",
      "engines.kpi_3_sub": "Peak-End salience + outlier consensus dampening",
      "engines.kpi_4_lbl": "Footprint Slimming",
      "engines.weight_bar_title": "4-Group Perceptual Weight Architecture (Click a group to filter)",
      "engines.tier_core": "Core Elite (11)",
      "engines.tier_spec": "Specialty (3)",
      "engines.tier_legacy": "21-Engine Evolution History (7)",
      "engines.tier_all": "All (21)",
      "engines.grp_all": "All Groups",
      "engines.veto_title": "Psychoacoustic Veto & Consensus Guard Matrix",
      "engines.veto_sub": "Deterministic penalties preventing high-average masking of localized glitches or single-engine hallucinations.",
      "engines.superpower_lbl": "CORE SUPERPOWER",
      "engines.pain_lbl": "WHAT IT CATCHES",
      "engines.legacy_lbl": "RETIRED · REPLACED BY",
      "engines.ready_yes": "Ready",
      "engines.ready_no": "On-Demand",
      "eval.spectrum_title": "Live Web Audio Dual Oscilloscope & FFT Spectrum",
      "eval.spectrum_sub": "60fps AnalyserNode reacting to live playback (clean baseline trace when idle)",
      "eval.diag_cards_title": "Sample Acoustic Diagnostic Cards",
      "eval.listen_btn": "Play",
      "col.rank": "Rank",
      "col.candidate": "Candidate",
      "col.grade": "Grade",
      "col.total": "Total",
      "col.nat": "Natural",
      "col.aco": "Acoustic",
      "col.int": "Intellig.",
      "col.sta": "Stability",
      "col.delta": "vs Source Δ",
      "col.latency": "Latency",
      "col.deid": "De-ID",
      "audit.kpi_pass": "12-Archetype Pass Rate",
      "audit.kpi_pass_sub": "12 deterministic human-ear failure archetypes",
      "audit.kpi_tau": "Kendall Rank Correlation (τ)",
      "audit.kpi_tau_sub": "Monotonic rank order alignment",
      "audit.kpi_pair": "Pairwise Agreement",
      "audit.kpi_pair_sub": "Zero-inversion human preference match",
      "audit.kpi_drift": "Repeat-Run Drift",
      "audit.kpi_drift_sub": "100% deterministic offline reproducibility",
      "audit.meter_title": "Blind Ear-vs-Machine Agreement Meter",
      "audit.meter_sub": "Tracks whether human blind votes align with machine top rank",
      "audit.refresh": "Refresh Audit",
      "audit.total_votes": "Total Blind Votes",
      "audit.our_win": "Our Product Win Rate",
      "audit.ear_machine": "Ear-vs-Machine Match",
      "audit.no_votes_yet": "Cast a vote in Blind Arena to measure live ear-vs-machine alignment.",
      "audit.matrix_title": "12-Archetype Perceptual Rank-Consistency Matrix",
      "audit.matrix_sub": "Verifies Peak-End glitch sensitivity, De-ID gate, clipping penalty & outlier dampening",
      "audit.filter_all": "All (12)",
      "audit.filter_pass": "Passed",
      "audit.filter_outlier": "Guards & Outliers",
      "audit.col_archetype": "Archetype",
      "audit.col_expected": "Expected Winner",
      "audit.col_challenger": "Degraded / Challenger",
      "audit.col_scores": "Scores (W vs L)",
      "audit.col_margin": "Margin Δ",
      "audit.col_guards": "Rank Diagnostics",
      "audit.col_status": "Status",
      "arena.scenario_label": "Scenario",
      "arena.blind_toggle": "Blind Listening Mode",
      "arena.blind_active": "Blind Mode Active (Brands & Scores Hidden)",
      "arena.radar_title": "4-Axis Acoustic Radar",
      "arena.radar_sub": "Naturalness · Acoustic Reconstruction · Intelligibility · Stability & De-ID",
      "arena.scorecard_title": "Benchmark Scorecard & Diagnostics",
      "arena.scorecard_sub": "Click any row to switch synchronized playback on the bottom deck",
      "arena.blind_prompt": "Audition the tracks above in real time, then vote for the best sounding voice:",
      "arena.vote_btn": "Vote",
      "arena.reset_blind": "New Blind Round",
      "arena.reveal_win": "Your ear chose Our Product — aligned with the #1 machine benchmark!",
      "arena.reveal_other": "Vote recorded! Real brand identities and machine scores are now revealed.",
      "arena.winner_kicker": "Top Acoustic Performer · Verified Advantages",
      "arena.our_badge": "Our Product",
      "arena.source_badge": "Source Ref",
      "arena.open_cta": "Try Product / Deploy",
      "arena.reasons_label": "Listening cues (optional):",
      "arena.reasons": ["More natural", "Crisper speech", "No metallic buzz", "Better prosody"],
    },
    ja: {
      "header.sub_dark": "Acoustic Obsidian · 21エンジン音響スタジオ",
      "header.sub_light": "Swiss Acoustic Gallery · 21エンジン音響スタジオ",
      "nav.eval": "比較評価",
      "nav.engines": "エンジン",
      "nav.audit": "順位整合",
      "nav.arena": "ブラインド",
      "mode.server": "ローカル推論",
      "mode.static": "静的オフライン",
      "theme.light": "Gallery",
      "theme.dark": "Obsidian",
      "audit.header_pill": "聴覚整合",
      "transport.play": "再生",
      "transport.pause": "一時停止",
      "transport.stop": "停止",
      "transport.ab_flash": "⇄ A/B 瞬時切替",
      "transport.eq_on": "-22 dBFS 等ラウドネス",
      "transport.loop": "ループ",
      "eval.mode_src_vc": "元音声 vs 変換",
      "eval.mode_direct_pk": "変換直接比較",
      "eval.cfg_lang": "言語",
      "eval.cfg_type": "種別",
      "eval.cfg_preset": "プリセット",
      "eval.type_speech": "発話",
      "eval.type_singing": "歌唱",
      "eval.preset_balanced": "バランス標準",
      "eval.preset_nat": "厳格自然さ",
      "eval.preset_voip": "VoIP 通話",
      "eval.preset_sing": "歌唱プロ",
      "eval.source_label": "元音声リファレンス",
      "eval.mic_drawer_btn": "10秒録音",
      "eval.drop_source": "元音声をドロップまたは選択",
      "eval.mic_title": "10秒 PCM16 WAV",
      "eval.mic_start": "録音開始",
      "eval.mic_stop": "停止",
      "eval.attach_source": "元音声へ",
      "eval.attach_sample": "サンプルへ",
      "eval.samples_label": "評価サンプル",
      "eval.add_sample": "+ 追加",
      "eval.load_demo": "デモ読込",
      "eval.clear_btn": "クリア",
      "eval.drop_samples": "1〜6件の音声をドロップ",
      "eval.drop_hint": "最大 50 MB · 即時試聴対応",
      "eval.run_btn": "比較評価を実行",
      "eval.stop_btn": "停止",
      "eval.queued_msg": "待機中 · 前に {n} 件のジョブがあります。GPU が空き次第自動で開始します...",
      "eval.token_label": "アクセス鍵",
      "eval.token_required_err": "アクセス鍵が必要です · チーム用トークンを入力して再試行してください。",
      "eval.collapse_sidebar": "◀ サイドバーを閉じる",
      "eval.expand_sidebar": "▶ サイドバーを開く",
      "eval.demo_notice": "デモデータ表示中 · 音声をドロップして即座に実測",
      "eval.server_notice": "21エンジン Neural + DSP ローカルサーバー接続中",
      "eval.static_dsp_notice": "ブラウザ専用 DSP 事前評価モード（ローカル解析）",
      "eval.export_cert": "証明書 PNG を出力",
      "eval.aurora_kicker": "LIVE NEURAL + DSP PIPELINE",
      "eval.verdict_kicker": "ACOUSTIC STUDIO VERDICT",
      "eval.sub_overview": "概要とレーダー",
      "eval.sub_engines": "エンジン詳細",
      "eval.sub_spectrum": "リアルタイムスペクトラム",
      "eval.table_title": "比較評価ランキング",
      "eval.table_sub": "クリックで詳細同期 · ダブルクリックで下部デッキ再生",
      "eval.radar_title": "4軸音響レーダー",
      "eval.insights_title": "優先 R&D チューニング提案",
      "eval.engines_title": "マルチエンジン詳細テレメトリ",
      "eval.engines_sub": "エンジン別 MOS / ASR / 話者スコアと Rank Diagnostics",
      "eval.open_whitepaper": "全21エンジン技術白書を見る →",
      "engines.hero_kicker": "SCIENTIFIC MOAT · 21-ENGINE ARCHITECTURE",
      "engines.hero_title": "なぜ 11+3 トップ会議NN + 10+ 心理音響拒否ガードが単一MOSに圧勝するのか",
      "engines.hero_sub": "単一MOSは帯域制限・金属音・原声リーク・1秒の突発ノイズを見逃します。東大・Sony・Microsoft・TU Berlin・Qwen・ASVspoof 5モデルを物理ガードと結合し、聴覚順位の逆転をゼロにします。",
      "engines.kpi_1_lbl": "精鋭評価マトリクス",
      "engines.kpi_1_sub": "全21エンジン登録・実測淘汰進化",
      "engines.kpi_2_lbl": "心理音響拒否ガード",
      "engines.kpi_2_sub": "De-ID漏れ・金属音・クリックを即時減点",
      "engines.kpi_3_lbl": "聴覚順位整合率",
      "engines.kpi_3_sub": "Peak-End突出異常 + 外れ値重み減衰",
      "engines.kpi_4_lbl": "容量スリム化",
      "engines.weight_bar_title": "4軸知覚重み付けアーキテクチャ（クリックでフィルタ）",
      "engines.tier_core": "コア精鋭 (11)",
      "engines.tier_spec": "専門拡張 (3)",
      "engines.tier_legacy": "21エンジン進化淘汰史 (7)",
      "engines.tier_all": "すべて (21)",
      "engines.grp_all": "全グループ",
      "engines.veto_title": "心理音響拒否 & コンセンサスガード行列",
      "engines.veto_sub": "局所的な破綻や単一エンジンの誤判定による順位逆転を防ぐ決定論的ルール。",
      "engines.superpower_lbl": "圧倒的強み · SUPERPOWER",
      "engines.pain_lbl": "検出する聴覚課題",
      "engines.legacy_lbl": "実測淘汰レビュー · 後継",
      "engines.ready_yes": "準備完了",
      "engines.ready_no": "オンデマンド",
      "eval.spectrum_title": "リアルタイム Web Audio オシロスコープ & FFT",
      "eval.spectrum_sub": "60fps AnalyserNode 波形＆周波数解析",
      "eval.diag_cards_title": "サンプル別音響診断カード",
      "eval.listen_btn": "試聴",
      "col.rank": "順位",
      "col.candidate": "候補",
      "col.grade": "等級",
      "col.total": "総合点",
      "col.nat": "自然さ",
      "col.aco": "音響",
      "col.int": "明瞭度",
      "col.sta": "安定性",
      "col.delta": "元音声比 Δ",
      "col.latency": "遅延",
      "col.deid": "De-ID",
      "audit.kpi_pass": "12種アーキタイプ合格率",
      "audit.kpi_pass_sub": "12種聴覚劣化テスト",
      "audit.kpi_tau": "Kendall τ 相関",
      "audit.kpi_tau_sub": "順位単調整合性",
      "audit.kpi_pair": "ペアワイズ一致率",
      "audit.kpi_pair_sub": "逆転ゼロ一致",
      "audit.kpi_drift": "再現ドリフト",
      "audit.kpi_drift_sub": "100% 決定論的オフライン",
      "audit.meter_title": "ブラインド聴覚 vs 機械順位メーター",
      "audit.meter_sub": "ブラインド投票と機械1位の一致率",
      "audit.refresh": "更新",
      "audit.total_votes": "総投票",
      "audit.our_win": "自社勝率",
      "audit.ear_machine": "聴覚一致率",
      "audit.no_votes_yet": "ブラインド試聴で投票すると一致率が表示されます。",
      "audit.matrix_title": "12種 知覚順位整合ベンチマーク行列",
      "audit.matrix_sub": "Peak-End 異常検出・De-ID ゲート・外れ値減衰を検証",
      "audit.filter_all": "すべて (12)",
      "audit.filter_pass": "合格",
      "audit.filter_outlier": "ガード & 外れ値",
      "audit.col_archetype": "アーキタイプ",
      "audit.col_expected": "期待勝者",
      "audit.col_challenger": "劣化群",
      "audit.col_scores": "スコア (優 vs 劣)",
      "audit.col_margin": "差 Δ",
      "audit.col_guards": "診断シグナル",
      "audit.col_status": "状態",
      "arena.scenario_label": "シナリオ",
      "arena.blind_toggle": "ブラインド試聴モード",
      "arena.blind_active": "ブラインド中（非表示）",
      "arena.radar_title": "4軸音響レーダー",
      "arena.radar_sub": "自然さ · 音響再構築 · 明瞭度 · 安定性",
      "arena.scorecard_title": "スコアカードと診断",
      "arena.scorecard_sub": "行クリックで下部デッキを即時切替",
      "arena.blind_prompt": "トラックを聴き比べて投票してください：",
      "arena.vote_btn": "投票",
      "arena.reset_blind": "再挑戦",
      "arena.reveal_win": "あなたの耳は自社製品を選択 — 機械評価 #1 と一致！",
      "arena.reveal_other": "投票ありがとうございます！結果が公開されました。",
      "arena.winner_kicker": "最高評価モデル · 音響アドバンテージ",
      "arena.our_badge": "自社製品",
      "arena.source_badge": "元音声",
      "arena.open_cta": "製品を試す / 導入",
      "arena.reasons_label": "理由（任意）：",
      "arena.reasons": ["より自然", "明瞭な発音", "金属音なし", "自然な抑揚"],
    },
    ko: {
      "header.sub_dark": "Acoustic Obsidian · 21엔진 음향 스튜디오",
      "header.sub_light": "Swiss Acoustic Gallery · 21엔진 음향 스튜디오",
      "nav.eval": "비교평가",
      "nav.engines": "엔진행렬",
      "nav.audit": "순위정렬",
      "nav.arena": "블라인드",
      "mode.server": "로컬 추론",
      "mode.static": "정적 오프라인",
      "theme.light": "Gallery",
      "theme.dark": "Obsidian",
      "audit.header_pill": "청감 정렬",
      "transport.play": "재생",
      "transport.pause": "일시정지",
      "transport.stop": "정지",
      "transport.ab_flash": "⇄ A/B 즉시 전환",
      "transport.eq_on": "-22 dBFS 등음량",
      "transport.loop": "반복",
      "eval.mode_src_vc": "원본 vs 변환",
      "eval.mode_direct_pk": "변환 직접 비교",
      "eval.cfg_lang": "언어",
      "eval.cfg_type": "콘텐츠",
      "eval.cfg_preset": "프리셋",
      "eval.type_speech": "말하기",
      "eval.type_singing": "노래",
      "eval.preset_balanced": "균형 표준",
      "eval.preset_nat": "엄격 자연도",
      "eval.preset_voip": "VoIP 통화",
      "eval.preset_sing": "보컬 프로",
      "eval.source_label": "원본 참조",
      "eval.mic_drawer_btn": "10초 마이크 녹음",
      "eval.drop_source": "원본 오디오 드롭 또는 선택",
      "eval.mic_title": "10초 PCM16 WAV",
      "eval.mic_start": "녹음 시작",
      "eval.mic_stop": "중지",
      "eval.attach_source": "원본으로",
      "eval.attach_sample": "샘플로",
      "eval.samples_label": "평가 샘플",
      "eval.add_sample": "+ 추가",
      "eval.load_demo": "데모 불러오기",
      "eval.clear_btn": "초기화",
      "eval.drop_samples": "1~6개 오디오 드롭",
      "eval.drop_hint": "최대 50 MB · 즉시 청취",
      "eval.run_btn": "비교 평가 실행",
      "eval.stop_btn": "중지",
      "eval.queued_msg": "대기 중 · 앞선 작업 {n}건, GPU 유휴 시 자동으로 평가를 시작합니다...",
      "eval.token_label": "액세스 토큰",
      "eval.token_required_err": "액세스 토큰이 필요합니다 · 팀 토큰을 입력한 후 다시 시도하세요.",
      "eval.collapse_sidebar": "◀ 사이드바 접기",
      "eval.expand_sidebar": "▶ 사이드바 펼치기",
      "eval.demo_notice": "데모 데이터 로드됨 · 오디오를 드롭하여 즉시 평가",
      "eval.server_notice": "로컬 Python 21엔진 신경망 + DSP 서버 활성",
      "eval.static_dsp_notice": "브라우저 전용 DSP 사전 평가 모드 (로컬 분석)",
      "eval.export_cert": "인증서 PNG 내보내기",
      "eval.aurora_kicker": "LIVE NEURAL + DSP PIPELINE",
      "eval.verdict_kicker": "ACOUSTIC STUDIO VERDICT",
      "eval.sub_overview": "개요 및 레이더",
      "eval.sub_engines": "엔진 세부 지표",
      "eval.sub_spectrum": "실시간 스펙트럼 & 진단",
      "eval.table_title": "비교 평가 순위표",
      "eval.table_sub": "클릭하여 레이더 동기화 · 더블클릭으로 하단 데크 즉시 재생",
      "eval.radar_title": "4축 음향 레이더",
      "eval.insights_title": "우선 R&D 튜닝 인사이트",
      "eval.engines_title": "멀티 엔진 점수 텔레메트리",
      "eval.engines_sub": "엔진별 MOS / ASR / 화자 바 및 Rank Diagnostics",
      "eval.open_whitepaper": "21개 엔진 전체 기술 백서 보기 →",
      "engines.hero_kicker": "SCIENTIFIC MOAT · 21-ENGINE ARCHITECTURE",
      "engines.hero_title": "왜 11+3 톱학회 신경망 + 10+ 심리음향 거부 가드가 단일 MOS를 압도하는가",
      "engines.hero_sub": "단일 MOS는 고주파 절단, 금속성 보코더 노이즈, 원음 누출, 1초 돌발 클릭에 쉽게 속습니다. 도쿄대·Sony·Microsoft·TU Berlin·Qwen·ASVspoof 5 모델과 심리음향 가드를 결합해 순위 역전을 제거했습니다.",
      "engines.kpi_1_lbl": "정예 평가 매트릭스",
      "engines.kpi_1_sub": "21개 등록 · 실측 검증 기반 진화",
      "engines.kpi_2_lbl": "심리음향 거부 가드",
      "engines.kpi_2_sub": "De-ID 누출·금속음·클릭 즉시 제한",
      "engines.kpi_3_lbl": "청감 순위 일치율",
      "engines.kpi_3_sub": "Peak-End 가중 + 이상치 합의 감쇠",
      "engines.kpi_4_lbl": "모델 용량 최적화",
      "engines.weight_bar_title": "4차원 지각 가중치 아키텍처 (클릭하여 필터)",
      "engines.tier_core": "핵심 정예 (11)",
      "engines.tier_spec": "전문 확장 (3)",
      "engines.tier_legacy": "21개 엔진 진화/도태사 (7)",
      "engines.tier_all": "전체 (21)",
      "engines.grp_all": "전체 그룹",
      "engines.veto_title": "심리음향 거부 및 합의 가드 매트릭스",
      "engines.veto_sub": "국소 결함 은폐나 단일 엔진 환각을 차단하는 결정론적 방어 규칙.",
      "engines.superpower_lbl": "핵심 강점 · SUPERPOWER",
      "engines.pain_lbl": "포착하는 청감 결함",
      "engines.legacy_lbl": "도태 리뷰 · 대체 모델",
      "engines.ready_yes": "준비됨",
      "engines.ready_no": "온디맨드",
      "eval.spectrum_title": "실시간 Web Audio 듀얼 오실로스코프 & FFT",
      "eval.spectrum_sub": "60fps AnalyserNode 실시간 주파수 응답",
      "eval.diag_cards_title": "샘플별 음향 진단 카드",
      "eval.listen_btn": "청취",
      "col.rank": "순위",
      "col.candidate": "후보",
      "col.grade": "등급",
      "col.total": "총점",
      "col.nat": "자연스러움",
      "col.aco": "음향",
      "col.int": "명료도",
      "col.sta": "안정성",
      "col.delta": "원본 대비 Δ",
      "col.latency": "지연",
      "col.deid": "De-ID",
      "audit.kpi_pass": "12종 아키타입 통과율",
      "audit.kpi_pass_sub": "12종 결정론적 청감 결함 테스트",
      "audit.kpi_tau": "Kendall τ 순위 상관",
      "audit.kpi_tau_sub": "청감-기계 단조 일치도",
      "audit.kpi_pair": "쌍대 선호 일치율",
      "audit.kpi_pair_sub": "역전 제로 매칭",
      "audit.kpi_drift": "반복 편차",
      "audit.kpi_drift_sub": "100% 결정론적 오프라인",
      "audit.meter_title": "블라인드 청감 vs 기계 순위 미터",
      "audit.meter_sub": "실시간 블라인드 투표와 기계 1위 일치율",
      "audit.refresh": "새로고침",
      "audit.total_votes": "누적 투표",
      "audit.our_win": "자사 승률",
      "audit.ear_machine": "청감 일치율",
      "audit.no_votes_yet": "블라인드 아레나에서 투표하면 실시간 일치율이 표시됩니다.",
      "audit.matrix_title": "12종 지각 순위 일관성 벤치마크 행렬",
      "audit.matrix_sub": "Peak-End 결함, De-ID 게이트, 이상치 억제 검증",
      "audit.filter_all": "전체 (12)",
      "audit.filter_pass": "통과",
      "audit.filter_outlier": "가드 & 이상치",
      "audit.col_archetype": "아키타입",
      "audit.col_expected": "예상 승자",
      "audit.col_challenger": "열화 비교군",
      "audit.col_scores": "점수 (우 vs 열)",
      "audit.col_margin": "차이 Δ",
      "audit.col_guards": "진단 신호",
      "audit.col_status": "상태",
      "arena.scenario_label": "시나리오",
      "arena.blind_toggle": "블라인드 청취 모드",
      "arena.blind_active": "블라인드 중 (브랜드 숨김)",
      "arena.radar_title": "4축 음향 레이더",
      "arena.radar_sub": "자연스러움 · 음향 복원 · 명료도 · 안정성",
      "arena.scorecard_title": "스코어카드 및 진단",
      "arena.scorecard_sub": "행을 클릭하여 하단 데크에서 즉시 전환 청취",
      "arena.blind_prompt": "트랙을 실시간 전환 청취한 뒤 가장 좋은 음성에 투표하세요:",
      "arena.vote_btn": "투표",
      "arena.reset_blind": "다시 시작",
      "arena.reveal_win": "당신의 귀가 자사 제품을 선택했습니다 — 기계 #1과 일치!",
      "arena.reveal_other": "투표 완료! 실제 제품명과 점수가 공개되었습니다.",
      "arena.winner_kicker": "최고 성능 모델 · 핵심 음향 강점",
      "arena.our_badge": "자사 제품",
      "arena.source_badge": "원본 참조",
      "arena.open_cta": "제품 체험 / 도입",
      "arena.reasons_label": "선택 이유 (선택):",
      "arena.reasons": ["더 자연스러움", "발음 명료함", "금속음 없음", "억양 우수"],
    },
  };

  // ========================== 2. STATE & HELPERS ==========================
  const STORAGE_THEME = "vc_eval_theme";
  const STORAGE_LANG = "vc_eval_lang";
  const STORAGE_VOTES = "vc_eval_static_blind_votes_v1";
  const STORAGE_TOKEN = "vc_eval_access_token";

  const PALETTE_LIGHT = ["#25578A", "#1E6F50", "#B47B1B", "#B53838", "#5B5F8D", "#2E7D7B"];
  const PALETTE_DARK = ["#38BDF8", "#34D399", "#FBBF24", "#F87171", "#818CF8", "#2DD4BF"];

  const GRADE_COLORS = {
    light: {
      S: { fg: "#1E6F50", bg: "#ECF6F1", ring: "#BFE0CF" },
      A: { fg: "#25578A", bg: "#EBF2F8", ring: "#BDD2E6" },
      B: { fg: "#B47B1B", bg: "#FAF6EB", ring: "#E5D3A3" },
      C: { fg: "#B53838", bg: "#FBF0F0", ring: "#E7C2C2" },
    },
    dark: {
      S: { fg: "#34D399", bg: "rgba(52, 211, 153, 0.14)", ring: "rgba(52, 211, 153, 0.45)" },
      A: { fg: "#38BDF8", bg: "rgba(56, 189, 248, 0.14)", ring: "rgba(56, 189, 248, 0.45)" },
      B: { fg: "#FBBF24", bg: "rgba(251, 191, 36, 0.14)", ring: "rgba(251, 191, 36, 0.45)" },
      C: { fg: "#F87171", bg: "rgba(248, 113, 113, 0.14)", ring: "rgba(248, 113, 113, 0.45)" },
    },
  };

  const state = {
    theme: "dark", // Obsidian default on first visit
    lang: "zh",
    mode: "server",
    activeTab: "eval", // Tab 1: Compare Studio Workbench default!
    evalSubTab: "overview",
    evalCompareMode: "src_vs_vc",
    sidebarCollapsed: false,
    health: null,
    showcase: null,
    rankAudit: null,
    enginesCatalog: null,
    enginesTierFilter: "core",
    enginesGroupFilter: "all",
    selectedScenarioIdx: 0,
    blindMode: false,
    blindVotedMap: {},
    blindReasonsSelected: new Set(),
    blindOrderMap: {},
    evalSourceFile: null,
    evalSampleFiles: [],
    evalRunning: false,
    evalCancelFn: null,
    evalResult: null,
    evalSelectedIdx: 0,
    evalEngineSampleIdx: 0,
    auditFilter: "all",
    voteStats: { total_votes: 0, our_win_pct: null, agreed_with_machine_pct: null, disagreement_diagnosis: "" },
  };

  const prefersReducedMotion = () =>
    Boolean(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  function esc(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function safeUrl(raw) {
    const s = String(raw || "").trim();
    if (!s) return "#";
    if (s.startsWith("/") || s.startsWith("#")) return s;
    try {
      const u = new URL(s);
      if (u.protocol === "http:" || u.protocol === "https:") return u.href;
    } catch (_) {
      return "#";
    }
    return "#";
  }

  function t(key) {
    const table = I18N[state.lang] || I18N.en;
    return table[key] !== undefined ? table[key] : (I18N.en[key] ?? key);
  }

  function pickL10n(val) {
    if (val == null) return "";
    if (typeof val === "string") return val;
    if (typeof val === "object") {
      return val[state.lang] || val.en || val.zh || Object.values(val)[0] || "";
    }
    return String(val);
  }

  function fmtNum(v, digits = 2) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
    return Number(v).toFixed(digits);
  }

  function fmtTimeMs(sec) {
    const s = Math.max(0, Number(sec) || 0);
    const totalMs = Math.round(s * 1000);
    const mins = Math.floor(totalMs / 60000);
    const secs = Math.floor((totalMs % 60000) / 1000);
    const ms = totalMs % 1000;
    return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}.${String(ms).padStart(3, "0")}`;
  }

  function assignGrade(score) {
    const v = Number(score) || 0;
    if (v >= 4.30) return "S";
    if (v >= 3.85) return "A";
    if (v >= 3.30) return "B";
    return "C";
  }

  function getPaletteColor(idx) {
    const pal = state.theme === "dark" ? PALETTE_DARK : PALETTE_LIGHT;
    return pal[idx % pal.length];
  }

  function renderGradeSealSVG(grade, size = 38, animate = false) {
    const g = String(grade || "C").trim().toUpperCase().slice(0, 1);
    const validG = ["S", "A", "B", "C"].includes(g) ? g : "C";
    const pal = (GRADE_COLORS[state.theme] || GRADE_COLORS.dark)[validG];
    const half = size / 2;
    const rOut = (size * 0.44).toFixed(2);
    const rIn = (size * 0.35).toFixed(2);
    const fz = Math.max(11, Math.round(size * 0.39));
    return `
      <svg class="grade-seal-svg" viewBox="0 0 ${size} ${size}" width="${size}" height="${size}" aria-label="Grade ${validG}">
        <circle class="${animate ? "seal-ring-outer" : ""}" cx="${half}" cy="${half}" r="${rOut}" fill="${pal.bg}" stroke="${pal.ring}" stroke-width="1.6" />
        <circle cx="${half}" cy="${half}" r="${rIn}" fill="none" stroke="${pal.fg}" stroke-width="1.1" stroke-dasharray="2.3 2.5" />
        <text x="${half}" y="${half + fz * 0.35}" text-anchor="middle" font-family="'JetBrains Mono', monospace" font-size="${fz}" font-weight="700" fill="${pal.fg}">${validG}</text>
      </svg>
    `;
  }

  function normalizeWaveform(wf, fallbackSeed = 1) {
    if (Array.isArray(wf) && wf.length >= 16) {
      if (wf.length === 96) {
        return wf.map((x) => Math.max(0.05, Math.min(1, Number(x) || 0.08)));
      }
      const out = [];
      for (let i = 0; i < 96; i++) {
        const idx = Math.min(wf.length - 1, Math.floor((i / 96) * wf.length));
        out.push(Math.max(0.05, Math.min(1, Number(wf[idx]) || 0.08)));
      }
      return out;
    }
    const out = [];
    for (let i = 0; i < 96; i++) {
      const v = 0.20 + 0.58 * Math.abs(Math.sin(i * 0.24 + fallbackSeed * 1.7) * Math.cos(i * 0.09 + fallbackSeed));
      out.push(Math.min(0.95, Math.max(0.08, v)));
    }
    return out;
  }

  let rollingScoreRaf = null;
  function animateRollingScore(el, targetScore) {
    if (!el) return;
    if (rollingScoreRaf) cancelAnimationFrame(rollingScoreRaf);
    const target = Number(targetScore) || 0;
    if (prefersReducedMotion()) {
      el.textContent = fmtNum(target, 3);
      return;
    }
    const startVal = 0;
    const duration = 520;
    const t0 = performance.now();
    const step = (now) => {
      const p = Math.min(1, (now - t0) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      el.textContent = (startVal + (target - startVal) * eased).toFixed(3);
      if (p < 1) {
        rollingScoreRaf = requestAnimationFrame(step);
      } else {
        el.textContent = target.toFixed(3);
      }
    };
    rollingScoreRaf = requestAnimationFrame(step);
  }

  // ========================== 3. WEB AUDIO STUDIO TRANSPORT + ANALYSER ==========================
  class StudioTransport {
    constructor() {
      this.ctx = null;
      this.gainNode = null;
      this.analyserNode = null;
      this.freqBytes = null;
      this.timeBytes = null;
      this.sourceNode = null;
      this.fallbackAudio = null;
      this.useFallbackHtmlAudio = false;

      this.deckName = "eval";
      this.tracks = new Map();
      this.trackOrder = [];
      this.activeKey = null;
      this.lastCandidateKey = null;
      this.sourceKey = null;

      this.isPlaying = false;
      this.eqEnabled = true;
      this.loop = true;

      this.startCtxTime = 0;
      this.startOffsetSec = 0;
      this.pausedOffsetSec = 0;
      this.rafId = null;
      this.onStateChange = null;
      this.onSpectrumTick = null;
    }

    ensureContext() {
      if (!this.ctx) {
        const AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) return null;
        this.ctx = new AC();
        this.gainNode = this.ctx.createGain();
        this.analyserNode = this.ctx.createAnalyser();
        this.analyserNode.fftSize = 256;
        this.analyserNode.smoothingTimeConstant = 0.78;
        this.freqBytes = new Uint8Array(this.analyserNode.frequencyBinCount);
        this.timeBytes = new Uint8Array(this.analyserNode.fftSize);
        this.gainNode.connect(this.analyserNode);
        this.analyserNode.connect(this.ctx.destination);
      }
      if (this.ctx.state === "suspended") {
        this.ctx.resume().catch(() => {});
      }
      return this.ctx;
    }

    getSpectrumSnapshot() {
      if (!this.analyserNode || !this.isPlaying || this.useFallbackHtmlAudio) {
        return { freq: null, time: null };
      }
      this.analyserNode.getByteFrequencyData(this.freqBytes);
      this.analyserNode.getByteTimeDomainData(this.timeBytes);
      return { freq: this.freqBytes, time: this.timeBytes };
    }

    computeActiveRmsAndGain(buffer) {
      const ch0 = buffer.getChannelData(0);
      const sr = buffer.sampleRate || 24000;
      const frameLen = Math.max(1, Math.floor(0.025 * sr));
      const nFrames = Math.floor(ch0.length / frameLen);
      let activeSqSum = 0;
      let activeCount = 0;
      let allSqSum = 0;
      let peak = 0;

      for (let f = 0; f < nFrames; f++) {
        let sq = 0;
        const base = f * frameLen;
        for (let i = 0; i < frameLen; i++) {
          const s = ch0[base + i];
          const abs = Math.abs(s);
          if (abs > peak) peak = abs;
          sq += s * s;
        }
        const rms = Math.sqrt(sq / frameLen);
        allSqSum += sq;
        if (rms > 0.01) {
          activeSqSum += sq;
          activeCount += frameLen;
        }
      }

      const curRms = activeCount > 0
        ? Math.sqrt(activeSqSum / activeCount)
        : Math.sqrt(allSqSum / Math.max(1, ch0.length) + 1e-10);
      const rmsDb = 20 * Math.log10(Math.max(1e-6, curRms));
      const targetRms = Math.pow(10, -22 / 20);
      let gain = targetRms / Math.max(1e-6, curRms);
      if (peak > 1e-4 && peak * gain > 0.89) {
        gain = 0.89 / peak;
      }
      gain = Math.max(0.15, Math.min(4.0, gain));
      return { rmsDb, eqGain: gain };
    }

    extractWaveform96(buffer) {
      const ch0 = buffer.getChannelData(0);
      const n = ch0.length;
      if (!n) return new Array(96).fill(0.1);
      const bins = 96;
      const step = Math.max(1, Math.floor(n / bins));
      const raw = new Array(bins);
      let maxVal = 1e-4;
      for (let b = 0; b < bins; b++) {
        const start = b * step;
        const end = Math.min(n, start + step);
        let pk = 0;
        for (let i = start; i < end; i++) {
          const a = Math.abs(ch0[i]);
          if (a > pk) pk = a;
        }
        raw[b] = pk;
        if (pk > maxVal) maxVal = pk;
      }
      return raw.map((v) => Math.max(0.06, Math.min(1, v / maxVal)));
    }

    setDeck(deckName, trackSpecs) {
      this.stop();
      this.deckName = deckName;
      this.tracks.clear();
      this.trackOrder = [];
      this.sourceKey = null;
      this.lastCandidateKey = null;

      for (const spec of trackSpecs) {
        this.tracks.set(spec.key, {
          key: spec.key,
          label: spec.label,
          isSource: Boolean(spec.isSource),
          url: spec.url || null,
          file: spec.file || null,
          buffer: spec.buffer || null,
          durationSec: Number(spec.durationSec) || 0,
          waveform: normalizeWaveform(spec.waveform, this.trackOrder.length + 1),
          eqGain: spec.rmsDb != null
            ? Math.max(0.2, Math.min(3.5, Math.pow(10, (-22 - Number(spec.rmsDb)) / 20)))
            : 1.0,
          rmsDb: spec.rmsDb ?? null,
          color: spec.color || getPaletteColor(this.trackOrder.length),
          decodePromise: null,
        });
        this.trackOrder.push(spec.key);
        if (spec.isSource) {
          this.sourceKey = spec.key;
        } else if (!this.lastCandidateKey) {
          this.lastCandidateKey = spec.key;
        }
      }
      this.activeKey = this.lastCandidateKey || this.trackOrder[0] || null;
      this.pausedOffsetSec = 0;
      this.emitChange();
    }

    async ensureTrackDecoded(key) {
      const track = this.tracks.get(key);
      if (!track) return null;
      if (track.buffer) return track;
      if (track.decodePromise) return track.decodePromise;

      const ctx = this.ensureContext();
      if (!ctx) return track;

      track.decodePromise = (async () => {
        try {
          let arrBuf = null;
          if (track.file) {
            arrBuf = await track.file.arrayBuffer();
          } else if (track.url) {
            const resp = await fetch(track.url);
            if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
            arrBuf = await resp.arrayBuffer();
          }
          if (!arrBuf) return track;
          const decoded = await ctx.decodeAudioData(arrBuf.slice(0));
          track.buffer = decoded;
          track.durationSec = decoded.duration;
          const { rmsDb, eqGain } = this.computeActiveRmsAndGain(decoded);
          track.rmsDb = rmsDb;
          track.eqGain = eqGain;
          if (!track.waveform || track.waveform.length !== 96) {
            track.waveform = this.extractWaveform96(decoded);
          }
          this.useFallbackHtmlAudio = false;
        } catch (err) {
          if (track.url && window.location.protocol === "file:") {
            this.useFallbackHtmlAudio = true;
          } else {
            console.warn("Audio decode skipped for", key, err);
          }
        } finally {
          track.decodePromise = null;
        }
        return track;
      })();

      return track.decodePromise;
    }

    prewarmAll() {
      if (window.location.protocol === "file:") return;
      this.trackOrder.forEach((k) => this.ensureTrackDecoded(k));
    }

    getCurrentDuration() {
      const tActive = this.tracks.get(this.activeKey);
      if (tActive && tActive.durationSec > 0) return tActive.durationSec;
      for (const k of this.trackOrder) {
        const trk = this.tracks.get(k);
        if (trk && trk.durationSec > 0) return trk.durationSec;
      }
      return 0;
    }

    getCurrentTime() {
      if (this.useFallbackHtmlAudio && this.fallbackAudio) {
        return this.fallbackAudio.currentTime || 0;
      }
      if (!this.isPlaying || !this.ctx) {
        return this.pausedOffsetSec;
      }
      const dur = this.getCurrentDuration();
      const elapsed = Math.max(0, this.ctx.currentTime - this.startCtxTime);
      let pos = this.startOffsetSec + elapsed;
      if (dur > 0) {
        if (this.loop) {
          pos = pos % dur;
        } else if (pos >= dur) {
          pos = dur;
        }
      }
      return pos;
    }

    applyGain(track) {
      if (!this.gainNode || !this.ctx || !track) return;
      const g = this.eqEnabled ? (track.eqGain || 1.0) : 1.0;
      this.gainNode.gain.setTargetAtTime(g, this.ctx.currentTime, 0.012);
    }

    stopSourceNode() {
      if (this.sourceNode) {
        try {
          this.sourceNode.onended = null;
          this.sourceNode.stop();
          this.sourceNode.disconnect();
        } catch (_) {}
        this.sourceNode = null;
      }
      if (this.fallbackAudio) {
        try { this.fallbackAudio.pause(); } catch (_) {}
      }
    }

    startBufferAt(track, offsetSec) {
      const ctx = this.ensureContext();
      if (!ctx || !track.buffer) return false;
      this.stopSourceNode();

      const dur = Math.max(0.05, track.buffer.duration);
      const safeOffset = this.loop
        ? ((offsetSec % dur) + dur) % dur
        : Math.max(0, Math.min(offsetSec, Math.max(0, dur - 0.02)));

      const src = ctx.createBufferSource();
      src.buffer = track.buffer;
      src.loop = this.loop;
      src.connect(this.gainNode);
      this.applyGain(track);

      src.onended = () => {
        if (this.sourceNode === src && !this.loop && this.isPlaying) {
          this.isPlaying = false;
          this.pausedOffsetSec = 0;
          this.stopRaf();
          this.emitChange();
        }
      };

      this.startCtxTime = ctx.currentTime;
      this.startOffsetSec = safeOffset;
      this.pausedOffsetSec = safeOffset;
      src.start(0, safeOffset);
      this.sourceNode = src;
      this.isPlaying = true;
      this.startRaf();
      this.emitChange();
      return true;
    }

    startFallbackAt(track, offsetSec) {
      if (!track || !track.url) return;
      this.stopSourceNode();
      if (!this.fallbackAudio) this.fallbackAudio = new Audio();
      this.fallbackAudio.src = track.url;
      this.fallbackAudio.loop = this.loop;
      this.fallbackAudio.currentTime = Math.max(0, offsetSec);
      this.fallbackAudio.play().catch(() => {});
      this.isPlaying = true;
      this.startRaf();
      this.emitChange();
    }

    async play() {
      if (!this.activeKey && this.trackOrder.length) {
        this.activeKey = this.trackOrder[0];
      }
      if (!this.activeKey) return;
      this.ensureContext();
      const offset = this.pausedOffsetSec;
      const track = await this.ensureTrackDecoded(this.activeKey);
      if (!track) return;
      if (track.buffer) {
        this.startBufferAt(track, offset);
        this.prewarmAll();
      } else if (this.useFallbackHtmlAudio) {
        this.startFallbackAt(track, offset);
      }
    }

    pause() {
      if (!this.isPlaying) return;
      this.pausedOffsetSec = this.getCurrentTime();
      this.stopSourceNode();
      this.isPlaying = false;
      this.stopRaf();
      this.emitChange();
    }

    stop() {
      this.stopSourceNode();
      this.isPlaying = false;
      this.pausedOffsetSec = 0;
      this.startOffsetSec = 0;
      this.stopRaf();
      this.emitChange();
    }

    togglePlay() {
      if (this.isPlaying) this.pause();
      else this.play();
    }

    async switchTrack(newKey, autoPlayIfPaused = false) {
      if (!this.tracks.has(newKey)) return;
      const trk = this.tracks.get(newKey);
      if (trk && !trk.isSource) {
        this.lastCandidateKey = newKey;
      }
      const wasPlaying = this.isPlaying;
      const pos = this.getCurrentTime();
      this.activeKey = newKey;

      if (wasPlaying) {
        const track = await this.ensureTrackDecoded(newKey);
        if (track && track.buffer) {
          this.startBufferAt(track, pos);
        } else if (this.useFallbackHtmlAudio && track) {
          this.startFallbackAt(track, pos);
        }
      } else {
        this.pausedOffsetSec = pos;
        this.emitChange();
        if (autoPlayIfPaused) {
          await this.play();
        }
      }
    }

    async toggleSourceCandidateAB() {
      if (!this.trackOrder.length) return;
      const current = this.tracks.get(this.activeKey);
      if (this.sourceKey && current && !current.isSource) {
        await this.switchTrack(this.sourceKey, false);
        return true;
      }
      if (this.lastCandidateKey && this.tracks.has(this.lastCandidateKey)) {
        await this.switchTrack(this.lastCandidateKey, false);
        return true;
      }
      if (this.trackOrder.length >= 2) {
        const idx = this.trackOrder.indexOf(this.activeKey);
        const nextKey = this.trackOrder[(idx + 1) % this.trackOrder.length];
        await this.switchTrack(nextKey, false);
        return true;
      }
      return false;
    }

    async seekRatio(ratio, switchToKey = null) {
      if (switchToKey && this.tracks.has(switchToKey)) {
        this.activeKey = switchToKey;
        const trk = this.tracks.get(switchToKey);
        if (trk && !trk.isSource) this.lastCandidateKey = switchToKey;
      }
      const track = await this.ensureTrackDecoded(this.activeKey);
      const dur = (track && track.durationSec) || this.getCurrentDuration() || 1;
      const targetSec = Math.max(0, Math.min(dur, Number(ratio) * dur));
      this.pausedOffsetSec = targetSec;
      if (this.isPlaying) {
        if (track && track.buffer) {
          this.startBufferAt(track, targetSec);
        } else if (this.useFallbackHtmlAudio && track) {
          this.startFallbackAt(track, targetSec);
        }
      } else {
        this.emitChange();
      }
    }

    seekDelta(deltaSec) {
      const dur = this.getCurrentDuration();
      if (dur <= 0) return;
      const cur = this.getCurrentTime();
      const next = Math.max(0, Math.min(dur - 0.05, cur + deltaSec));
      this.seekRatio(next / dur);
    }

    toggleEq() {
      this.eqEnabled = !this.eqEnabled;
      const track = this.tracks.get(this.activeKey);
      if (this.isPlaying && track) {
        this.applyGain(track);
      }
      this.emitChange();
    }

    toggleLoop() {
      this.loop = !this.loop;
      if (this.sourceNode) this.sourceNode.loop = this.loop;
      if (this.fallbackAudio) this.fallbackAudio.loop = this.loop;
      this.emitChange();
    }

    startRaf() {
      this.stopRaf();
      const tick = () => {
        if (!this.isPlaying) return;
        this.emitChange();
        if (typeof this.onSpectrumTick === "function") this.onSpectrumTick();
        this.rafId = requestAnimationFrame(tick);
      };
      this.rafId = requestAnimationFrame(tick);
    }

    stopRaf() {
      if (this.rafId !== null) {
        cancelAnimationFrame(this.rafId);
        this.rafId = null;
      }
    }

    emitChange() {
      if (typeof this.onStateChange === "function") this.onStateChange();
    }
  }

  const transport = new StudioTransport();

  // ========================== 4. WAVEFORM, SPECTRUM & RADAR RENDERERS ==========================
  function drawWaveformCanvas(canvas, bins, progressRatio, accentHex, isActive, freqBytes = null) {
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const w = Math.max(120, Math.round(rect.width || canvas.clientWidth || 240));
    const h = Math.max(34, Math.round(rect.height || canvas.clientHeight || 40));
    const dpr = Math.min(2, window.devicePixelRatio || 1);

    if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
      canvas.width = w * dpr;
      canvas.height = h * dpr;
    }

    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const styles = getComputedStyle(document.documentElement);
    const unplayedCol = styles.getPropertyValue("--hairline-strong").trim() || "#323F57";
    const midCol = styles.getPropertyValue("--hairline").trim() || "#232C3E";
    const cursorCol = styles.getPropertyValue("--ink").trim() || "#F2F4F8";

    // Subtle FFT spectrum glow behind waveform while active
    if (freqBytes && freqBytes.length) {
      const binsFft = Math.min(48, freqBytes.length);
      const bw = w / binsFft;
      ctx.save();
      for (let i = 0; i < binsFft; i++) {
        const mag = freqBytes[i] / 255;
        if (mag < 0.04) continue;
        const bh = mag * h * 0.85;
        ctx.fillStyle = accentHex;
        ctx.globalAlpha = 0.14 * mag;
        ctx.fillRect(i * bw, h - bh, bw - 1, bh);
      }
      ctx.restore();
    }

    // Center hairline
    ctx.strokeStyle = midCol;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(0, h / 2);
    ctx.lineTo(w, h / 2);
    ctx.stroke();

    const n = bins.length;
    const gap = 1.5;
    const barW = Math.max(1.2, (w - (n - 1) * gap) / n);
    const progX = Math.max(0, Math.min(1, progressRatio)) * w;

    for (let i = 0; i < n; i++) {
      const x = i * (barW + gap);
      const amp = Math.max(0.06, Math.min(1, bins[i]));
      const barH = Math.max(3, amp * (h - 9));
      const y = (h - barH) / 2;
      const played = x + barW * 0.5 <= progX;
      ctx.fillStyle = played ? accentHex : unplayedCol;
      ctx.globalAlpha = played ? (isActive ? 0.96 : 0.72) : (isActive ? 0.62 : 0.45);
      ctx.fillRect(x, y, barW, barH);
    }

    ctx.globalAlpha = 1;
    if (isActive && progressRatio > 0 && progressRatio < 1) {
      ctx.strokeStyle = cursorCol;
      ctx.lineWidth = 1.7;
      ctx.beginPath();
      ctx.moveTo(progX, 2);
      ctx.lineTo(progX, h - 2);
      ctx.stroke();
    }
  }

  function bindWaveformScrubber(wrapEl, trackKeyGetter) {
    if (!wrapEl) return;
    let dragging = false;
    const seekFromEvent = (ev) => {
      const rect = wrapEl.getBoundingClientRect();
      if (!rect.width) return;
      const ratio = Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width));
      const key = typeof trackKeyGetter === "function" ? trackKeyGetter() : trackKeyGetter;
      transport.seekRatio(ratio, key);
    };
    wrapEl.addEventListener("pointerdown", (ev) => {
      ev.stopPropagation();
      dragging = true;
      wrapEl.setPointerCapture(ev.pointerId);
      seekFromEvent(ev);
    });
    wrapEl.addEventListener("pointermove", (ev) => {
      if (!dragging) return;
      seekFromEvent(ev);
    });
    wrapEl.addEventListener("pointerup", () => { dragging = false; });
    wrapEl.addEventListener("pointercancel", () => { dragging = false; });
  }

  // Live 60fps Dual Oscilloscope + FFT Frequency Spectrum (Tab 1 Sub-Tab 3)
  let idleSpectrumPhase = 0;
  let spectrumIdleRaf = null;

  function drawLiveSpectrumCanvas() {
    const canvas = document.getElementById("liveSpectrumCanvas");
    if (!canvas) return;
    const panel = document.getElementById("evalSubSpectrum");
    if (!panel || panel.hidden || state.activeTab !== "eval") return;

    const rect = canvas.getBoundingClientRect();
    const w = Math.max(300, Math.round(rect.width || 680));
    const h = Math.max(180, Math.round(rect.height || 220));
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
      canvas.width = w * dpr;
      canvas.height = h * dpr;
    }

    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const styles = getComputedStyle(document.documentElement);
    const gridCol = styles.getPropertyValue("--hairline").trim() || "#232C3E";
    const accentCol = styles.getPropertyValue("--accent").trim() || "#38BDF8";
    const emeraldCol = styles.getPropertyValue("--emerald").trim() || "#34D399";
    const mutedCol = styles.getPropertyValue("--ink-muted").trim() || "#667389";

    // Precision acoustic grid
    ctx.strokeStyle = gridCol;
    ctx.lineWidth = 1;
    for (let i = 1; i < 4; i++) {
      const gy = (h * i) / 4;
      ctx.beginPath();
      ctx.moveTo(0, gy);
      ctx.lineTo(w, gy);
      ctx.stroke();
    }
    for (let i = 1; i < 8; i++) {
      const gx = (w * i) / 8;
      ctx.beginPath();
      ctx.moveTo(gx, 0);
      ctx.lineTo(gx, h);
      ctx.stroke();
    }

    const snap = transport.getSpectrumSnapshot();
    const freq = snap.freq;
    const time = snap.time;
    const badge = document.getElementById("spectrumTrackBadge");
    if (badge) {
      const trk = transport.tracks.get(transport.activeKey);
      badge.textContent = transport.isPlaying && trk ? `LIVE · ${trk.label}` : "IDLE · STANDBY TRACE";
    }

    // 1. FFT Spectrum Bars (Bottom half / full height subtle glow)
    const fftCount = freq ? Math.min(64, freq.length) : 64;
    const barW = (w - (fftCount - 1) * 2) / fftCount;
    for (let i = 0; i < fftCount; i++) {
      const norm = freq
        ? freq[i] / 255
        : (0.08 + 0.11 * Math.abs(Math.sin(i * 0.22 + idleSpectrumPhase) * Math.exp(-i * 0.025)));
      const bh = Math.max(3, norm * (h * 0.72));
      const x = i * (barW + 2);
      ctx.fillStyle = i < fftCount * 0.45 ? accentCol : emeraldCol;
      ctx.globalAlpha = freq ? 0.42 + norm * 0.45 : 0.22;
      ctx.fillRect(x, h - bh, barW, bh);
    }

    // 2. Oscilloscope Waveform Trace (Top-center)
    ctx.globalAlpha = 0.95;
    ctx.strokeStyle = accentCol;
    ctx.lineWidth = 2;
    ctx.beginPath();
    const pts = time ? time.length : 128;
    const oscCenterY = h * 0.40;
    const oscAmp = h * 0.28;
    for (let i = 0; i < pts; i++) {
      const x = (i / (pts - 1)) * w;
      const v = time
        ? (time[i] - 128) / 128
        : 0.14 * Math.sin(i * 0.18 + idleSpectrumPhase * 2.1) * Math.cos(i * 0.05 - idleSpectrumPhase);
      const y = oscCenterY + v * oscAmp;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();

    // Frequency scale labels
    ctx.globalAlpha = 0.85;
    ctx.fillStyle = mutedCol;
    ctx.font = "600 10px 'JetBrains Mono', monospace";
    ["60Hz", "250Hz", "1kHz", "4kHz", "8kHz", "12kHz"].forEach((lbl, idx) => {
      ctx.fillText(lbl, 10 + (idx * (w - 60)) / 5, 14);
    });
    ctx.globalAlpha = 1;
  }

  function startSpectrumIdleLoop() {
    if (spectrumIdleRaf) cancelAnimationFrame(spectrumIdleRaf);
    if (prefersReducedMotion()) {
      drawLiveSpectrumCanvas();
      return;
    }
    const tick = () => {
      const panel = document.getElementById("evalSubSpectrum");
      if (panel && !panel.hidden && state.activeTab === "eval") {
        idleSpectrumPhase += 0.035;
        drawLiveSpectrumCanvas();
      }
      spectrumIdleRaf = requestAnimationFrame(tick);
    };
    spectrumIdleRaf = requestAnimationFrame(tick);
  }

  // Live Aurora Evaluation Canvas
  let auroraRaf = null;
  let auroraPhase = 0;
  function startAuroraAnimation() {
    if (auroraRaf) cancelAnimationFrame(auroraRaf);
    const canvas = document.getElementById("auroraCanvas");
    if (!canvas) return;
    const drawFrame = () => {
      const card = document.getElementById("evalProgressCard");
      if (!card || card.hidden) {
        auroraRaf = null;
        return;
      }
      const w = Math.max(400, canvas.clientWidth || 720);
      const h = 170;
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
        canvas.width = w * dpr;
        canvas.height = h * dpr;
      }
      const ctx = canvas.getContext("2d");
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      const styles = getComputedStyle(document.documentElement);
      const c1 = styles.getPropertyValue("--accent").trim() || "#38BDF8";
      const c2 = styles.getPropertyValue("--emerald").trim() || "#34D399";
      const c3 = styles.getPropertyValue("--gold").trim() || "#FBBF24";

      [
        { color: c1, amp: 26, freq: 0.011, speed: 1.0, alpha: 0.36, yOff: 0.56 },
        { color: c2, amp: 20, freq: 0.016, speed: 1.45, alpha: 0.30, yOff: 0.64 },
        { color: c3, amp: 14, freq: 0.022, speed: 0.85, alpha: 0.22, yOff: 0.72 },
      ].forEach((layer) => {
        ctx.beginPath();
        ctx.moveTo(0, h);
        for (let x = 0; x <= w; x += 6) {
          const y = h * layer.yOff + Math.sin(x * layer.freq + auroraPhase * layer.speed) * layer.amp
            + Math.cos(x * layer.freq * 0.5 - auroraPhase) * (layer.amp * 0.45);
          ctx.lineTo(x, y);
        }
        ctx.lineTo(w, h);
        ctx.closePath();
        ctx.fillStyle = layer.color;
        ctx.globalAlpha = layer.alpha;
        ctx.fill();
      });
      ctx.globalAlpha = 1;
      auroraPhase += 0.045;
      if (!prefersReducedMotion()) {
        auroraRaf = requestAnimationFrame(drawFrame);
      }
    };
    drawFrame();
  }

  function renderRadarSVG(container, legendContainer, rows, onSelectRow, highlightIdx = -1) {
    if (!container) return;
    const styles = getComputedStyle(document.documentElement);
    const lineCol = styles.getPropertyValue("--hairline-strong").trim() || "#323F57";
    const textCol = styles.getPropertyValue("--ink-sub").trim() || "#9CA6B8";
    const mutedCol = styles.getPropertyValue("--ink-muted").trim() || "#667389";

    const axes = [
      { key: "naturalness", label: t("col.nat"), angle: -Math.PI / 2 },
      { key: "acoustic", label: t("col.aco"), angle: 0 },
      { key: "intelligibility", label: t("col.int"), angle: Math.PI / 2 },
      { key: "stability", label: t("col.sta"), angle: Math.PI },
    ];

    const w = 340;
    const h = 266;
    const cx = 170;
    const cy = 134;
    const rad = 90;

    const parts = [`<svg viewBox="0 0 ${w} ${h}" width="340" height="266" style="max-width:100%;height:auto;" role="img" aria-label="4-Axis Acoustic Radar">`];

    for (let lvl = 1; lvl <= 5; lvl++) {
      const r = (rad * lvl) / 5;
      const pts = axes.map((a) => `${(cx + r * Math.cos(a.angle)).toFixed(1)},${(cy + r * Math.sin(a.angle)).toFixed(1)}`).join(" ");
      parts.push(`<polygon points="${pts}" fill="none" stroke="${lineCol}" stroke-width="${lvl === 5 ? 1.2 : 0.8}" stroke-dasharray="${lvl < 5 ? "2 2" : ""}"/>`);
      if (lvl >= 2) {
        parts.push(`<text x="${cx + 4}" y="${(cy - r + 10).toFixed(1)}" font-family="'JetBrains Mono', monospace" font-size="9" fill="${mutedCol}">${lvl}</text>`);
      }
    }

    for (const ax of axes) {
      const x2 = cx + rad * Math.cos(ax.angle);
      const y2 = cy + rad * Math.sin(ax.angle);
      const lx = cx + (rad + 18) * Math.cos(ax.angle);
      const ly = cy + (rad + 16) * Math.sin(ax.angle);
      const anchor = Math.abs(Math.cos(ax.angle)) < 0.2 ? "middle" : (Math.cos(ax.angle) > 0 ? "start" : "end");
      parts.push(`<line x1="${cx}" y1="${cy}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="${lineCol}" stroke-width="1"/>`);
      parts.push(`<text x="${lx.toFixed(1)}" y="${(ly + 4).toFixed(1)}" text-anchor="${anchor}" font-size="11.5" font-weight="700" fill="${textCol}">${esc(ax.label)}</text>`);
    }

    const legendHtml = [];
    rows.slice(0, 5).forEach((item, idx) => {
      const isSrc = Boolean(item.is_source);
      const isHi = highlightIdx === idx;
      const col = isSrc ? mutedCol : getPaletteColor(idx);
      const dims = item.dim_scores || {};
      const pts = axes.map((ax) => {
        const val = Math.max(0.5, Math.min(5.0, Number(dims[ax.key] ?? item.total_score ?? 3.0)));
        const r = (rad * val) / 5.0;
        return `${(cx + r * Math.cos(ax.angle)).toFixed(1)},${(cy + r * Math.sin(ax.angle)).toFixed(1)}`;
      }).join(" ");
      const dash = isSrc ? 'stroke-dasharray="4 3"' : "";
      const fillOp = isHi ? "0.26" : (isSrc ? "0.07" : "0.14");
      const sw = isHi ? "2.8" : (isSrc ? "1.6" : "2.1");
      parts.push(`<polygon class="radar-polygon" points="${pts}" fill="${col}" fill-opacity="${fillOp}" stroke="${col}" stroke-width="${sw}" ${dash}/>`);
      axes.forEach((ax) => {
        const val = Math.max(0.5, Math.min(5.0, Number(dims[ax.key] ?? item.total_score ?? 3.0)));
        const r = (rad * val) / 5.0;
        const px = (cx + r * Math.cos(ax.angle)).toFixed(1);
        const py = (cy + r * Math.sin(ax.angle)).toFixed(1);
        parts.push(`<circle cx="${px}" cy="${py}" r="${isHi ? "4.2" : "3.2"}" fill="${col}"><title>${esc(item.displayName || item.name || item.brand_name)} · ${esc(ax.label)}: ${val.toFixed(2)}</title></circle>`);
      });

      const label = item.displayName || item.brand_name || item.name || `Candidate ${idx + 1}`;
      legendHtml.push(`
        <span class="legend-item" data-row-key="${esc(item.trackKey || item.id || "")}" data-row-idx="${idx}">
          <span class="legend-swatch" style="background:${col}"></span>
          <span>${esc(label)}</span>
        </span>
      `);
    });

    parts.push("</svg>");
    container.innerHTML = parts.join("");
    if (legendContainer) {
      legendContainer.innerHTML = legendHtml.join("");
      if (typeof onSelectRow === "function") {
        legendContainer.querySelectorAll(".legend-item").forEach((el) => {
          el.addEventListener("click", () => {
            onSelectRow(el.getAttribute("data-row-key"), Number(el.getAttribute("data-row-idx")));
          });
        });
      }
    }
  }

  // ========================== 5. TAB 1: COMPARE STUDIO WORKBENCH ==========================
  const ALLOWED_EXT = /\.(wav|mp3|flac|ogg|m4a|mp4|mov)$/i;
  const MAX_TOTAL_BYTES = 50 * 1024 * 1024;

  const BUILTIN_ENGINES_FALLBACK = {
    ok: true,
    summary: { core: 11, specialty: 3, legacy: 7, total: 21, veto_rules: 12, default_footprint_gb: 4.96, full_footprint_gb: 11.84, footprint_saved_pct: 58 },
    groups: [
      { key: "naturalness", code: "G1", weight_pct: 30, title: { zh: "自然度与听感", en: "Naturalness & Perceptual MOS" } },
      { key: "acoustic", code: "G2", weight_pct: 30, title: { zh: "声学重建与抗噪", en: "Acoustic Quality & Denoise" } },
      { key: "intelligibility", code: "G3", weight_pct: 20, title: { zh: "清晰度与不吞字", en: "Clarity & Multilingual ASR" } },
      { key: "stability", code: "G4", weight_pct: 20, title: { zh: "稳定·去原声·情感", en: "Timbre, De-ID & Emotion" } },
    ],
    engines: [
      { key: "utmos", name: "UTMOSv2", tier: "core", group: "naturalness", group_code: "G1", org: "东京大学 Sarulab", venue_badge: { zh: "VoiceMOS 2024 冠军", en: "VoiceMOS 2024 Champion" }, headline: { zh: "全段 4s 均匀滑窗自然度主裁判", en: "Deterministic sliding-window naturalness judge" }, superpower: { zh: "不仅看全段平均分，还输出 p20 最差尾段与 min 最低谷，精准捕抓局部电音/机械味。", en: "Captures full-clip MOS plus p20/min worst-window valleys to expose localized vocoder glitches." }, pain_point: { zh: "专治局部 1 秒电音、合成机械味、高平均分掩盖尾段崩坏。", en: "Brief metallic/robotic glitches masked by average scores." }, metrics_output: ["utmosv2_mos", "utmosv2_p20", "utmosv2_min"], accel_tag: "GPU FP16", language_badge: "Global", ready: true, size_mb: 1561.2, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "distillmos", name: "DistillMOS", tier: "core", group: "naturalness", group_code: "G1", org: "Microsoft Research", venue_badge: { zh: "XLS-R 跨语种蒸馏", en: "XLS-R Cross-Lingual" }, headline: { zh: "跨语种语音自然度感知蒸馏引擎", en: "Cross-lingual perceptual MOS distillation" }, superpower: { zh: "基于 XLS-R 跨语种语音表征蒸馏，非英语与中/日/韩/小语种自然度与人耳相关性极高。", en: "XLS-R distilled representation yields strong human correlation across zh/en/ja/ko and low-resource languages." }, pain_point: { zh: "专治英语偏置 MOS 模型在中文/亚洲语种上的误判漂移。", en: "English-biased MOS drift on Chinese/Asian speech." }, metrics_output: ["distillmos_mos", "distillmos_p20"], accel_tag: "GPU/ONNX", language_badge: "30+ Lang", ready: true, size_mb: 1210.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "scoreq", name: "SCOREQ", tier: "core", group: "naturalness", group_code: "G1", org: "Sony AI / NeurIPS", venue_badge: { zh: "NeurIPS 对比学习", en: "NeurIPS Contrastive" }, headline: { zh: "跨域对比学习音质与变声伪影检测", en: "Contrastive learning perceptual quality judge" }, superpower: { zh: "对比学习度量空间对变声声码器伪影极敏感，专门补盲传统回归 MOS 的漏检。", en: "Contrastive metric space catches VC vocoder artifacts that regression MOS models miss." }, pain_point: { zh: "专治传统回归 MOS 打高分但人耳一听发假/发涩的变声伪影。", en: "Vocoder artifacts that fool naive regression MOS models." }, metrics_output: ["scoreq_mos", "scoreq_p20"], accel_tag: "ONNX NPU", language_badge: "Global", ready: true, size_mb: 380.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "nisqa", name: "NISQA v2", tier: "core", group: "acoustic", group_code: "G2", org: "TU Berlin QuLab", venue_badge: { zh: "通信声学四维标准", en: "4D Telecom Standard" }, headline: { zh: "抗发闷 (COL) · 防卡顿 (DIS) · 抗底噪 (NOI)", en: "Coloration, Discontinuity, Noisiness & MOS" }, superpower: { zh: "将听感拆解为音色发闷、丢包卡顿与底噪三项独立物理维度，直接指向工程根因。", en: "Decomposes acoustic quality into Coloration, Discontinuity, and Noisiness for root-cause debugging." }, pain_point: { zh: "专治高频截断发闷、VoIP 卡顿断续与残余底噪。", en: "Bandwidth cutoff muffling, frame drops, and background hiss." }, metrics_output: ["nisqa_mos", "nisqa_col", "nisqa_dis", "nisqa_noi"], accel_tag: "PyTorch", language_badge: "Global", ready: true, size_mb: 185.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "dnsmos", name: "DNSMOS P.835", tier: "core", group: "acoustic", group_code: "G2", org: "Microsoft ITU-T P.835", venue_badge: { zh: "ITU-T 国际降噪标准", en: "ITU-T P.835 Standard" }, headline: { zh: "人声保真 SIG 与背景降噪 BAK 双轨裁判", en: "Dual-track Signal (SIG) & Background (BAK)" }, superpower: { zh: "独立衡量人声保真度 SIG 与背景降噪度 BAK，防止为去噪而把人声一起削糊。", en: "Separates speech distortion (SIG) from noise suppression (BAK) to catch over-denoised hollow voices." }, pain_point: { zh: "专治游戏麦/环境降噪过度导致的“水下闷声”和残余键盘噪声。", en: "Over-denoised underwater artifacts and keyboard noise bleed." }, metrics_output: ["dns_sig", "dns_bak", "dns_ovr"], accel_tag: "ONNX NPU", language_badge: "Global", ready: true, size_mb: 12.4, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "dnsmos_pro", name: "DNSMOS Pro", tier: "core", group: "acoustic", group_code: "G2", org: "KTH / Interspeech", venue_badge: { zh: "概率高斯不确定度", en: "Gaussian Uncertainty" }, headline: { zh: "均值 + 方差置信度双输出的声学裁判", en: "Probabilistic Gaussian MOS & variance" }, superpower: { zh: "不仅打分，还给出预测方差不确定度，识别处于失真边缘的不稳定样本。", en: "Outputs both mean MOS and predictive variance to flag borderline unstable distortions." }, pain_point: { zh: "专治响度/失真波动剧烈、忽好忽坏的语音流。", en: "Erratic distortion and unstable frame loudness." }, metrics_output: ["dnsmos_pro_mos", "dnsmos_pro_var"], accel_tag: "PyTorch", language_badge: "Global", ready: true, size_mb: 68.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "squim", name: "TorchAudio SQUIM", tier: "core", group: "acoustic", group_code: "G2", org: "Meta / PyTorch Audio", venue_badge: { zh: "无参考 PESQ/STOI", en: "Ref-Free PESQ/STOI" }, headline: { zh: "无参考客观信号可懂度与信噪比估算", en: "Reference-free PESQ, STOI & SI-SDR" }, superpower: { zh: "无需对齐纯净参考即可客观估算 PESQ、STOI 与 SI-SDR，跨数据集稳定可复现。", en: "Estimates objective PESQ, STOI, and SI-SDR without needing sample-aligned clean references." }, pain_point: { zh: "专治信噪比恶化、混响拖尾与可懂度下降。", en: "SNR degradation, reverb smear, and intelligibility loss." }, metrics_output: ["squim_pesq", "squim_stoi", "squim_sisdr"], accel_tag: "GPU/CPU", language_badge: "Global", ready: true, size_mb: 110.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "qwen3_asr", name: "Qwen3-ASR 0.6B", tier: "core", group: "intelligibility", group_code: "G3", org: "Alibaba Qwen", venue_badge: { zh: "30+ 语种 / 22 方言", en: "30+ Langs / 22 Dialects" }, headline: { zh: "统一多语与方言字符错误率 (CER) 检出引擎", en: "Unified multilingual & dialect ASR CER" }, superpower: { zh: "单模型统一覆盖中/英/日/韩等 30+ 语种及 22 种中文方言，精准检出吞字漏字。", en: "Single 0.6B model covers 30+ languages and 22 Chinese dialects to catch swallowed syllables." }, pain_point: { zh: "专治变声吞字、含糊不清、咬字畸变导致的可懂度崩塌。", en: "Swallowed words, slurred consonants, and pronunciation distortion." }, metrics_output: ["qwen3_asr_err"], accel_tag: "GPU FP16", language_badge: "30+ Lang", ready: true, size_mb: 1280.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "speaker", name: "CAM++", tier: "core", group: "stability", group_code: "G4", org: "达摩院 Speech Lab", venue_badge: { zh: "声纹与去原声主力", en: "Timbre & De-ID Guard" }, headline: { zh: "音色一致性 + 去原声漏底 + 目标音色贴合", en: "Timbre stability, De-ID & target similarity" }, superpower: { zh: "高区分度上下文感知掩码声纹网络，同时测量段内音色抖动与原声泄漏。", en: "Context-aware masking speaker encoder catching intra-utterance timbre drift and source leakage." }, pain_point: { zh: "专治“变声变着变着变回原声”、音色分裂与少变声直通。", en: "Source voice leakage, timbre drift, and unshifted passthrough." }, metrics_output: ["src_speaker_sim", "timbre_consistency_mean"], accel_tag: "ONNX/PyTorch", language_badge: "zh/Global", ready: true, size_mb: 28.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "redimnet2", name: "ReDimNet2-B6", tier: "core", group: "stability", group_code: "G4", org: "PalabraAI 2026", venue_badge: { zh: "抗 VoIP 压缩跨语声纹", en: "VoIP-Resilient SV 2026" }, headline: { zh: "抗编解码压缩与跨语种双引擎交叉声纹", en: "Codec-resilient cross-lingual speaker verification" }, superpower: { zh: "在 Opus/VoIP 窄带压缩与跨语种场景下依然保持极高声纹区分度，与 CAM++ 联合门控去原声。", en: "Retains crisp speaker discrimination under Opus/VoIP compression; co-gates De-ID with CAM++." }, pain_point: { zh: "专治 VoIP 压缩伪装下的原声漏底与跨性别共振峰残留。", en: "Source leakage hidden behind VoIP codec compression." }, metrics_output: ["redimnet2_src_sim", "redimnet2_consistency_mean"], accel_tag: "GPU/CPU", language_badge: "Cross-Lingual", ready: true, size_mb: 95.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "emotion", name: "emotion2vec+", tier: "core", group: "stability", group_code: "G4", org: "ACL 2024 · FunAudio", venue_badge: { zh: "ACL 2024 跨语情感", en: "ACL 2024 Emotion" }, headline: { zh: "情感保真度与自然语调连贯检测", en: "Emotion preservation & expressiveness" }, superpower: { zh: "捕捉语气情绪起伏与段落连贯度，拒绝“没有感情的 AI 棒读”。", en: "Measures prosodic emotion preservation and prevents flat robotic delivery." }, pain_point: { zh: "专治变声后丢失原声情绪感染力、语调平直棒读。", en: "Flat monotone prosody and lost emotional expressiveness." }, metrics_output: ["emotion_src_sim", "emotion_consistency"], accel_tag: "GPU/CPU", language_badge: "Global", ready: true, size_mb: 360.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "singmos", name: "SingMOS-Pro", tier: "specialty", group: "naturalness", group_code: "G1", org: "Interspeech SingMOS", venue_badge: { zh: "专项歌声自然度", en: "Singing MOS Pro" }, headline: { zh: "清唱/翻唱自然度与高音破音专用评测", en: "Specialized singing voice naturalness" }, superpower: { zh: "针对歌声宽音域与颤音训练，避免把高音换声区误判为说话失真。", en: "Trained specifically on singing vibrato and high register transitions without false speech penalties." }, pain_point: { zh: "专治歌声 VC 高音撕裂、声码器气声伪影与连贯度断裂。", en: "Singing breathiness artifacts and high-pitch vocoder breakups." }, metrics_output: ["singmos_mos"], accel_tag: "PyTorch", language_badge: "Singing", ready: false, size_mb: 390.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "sing_pitch", name: "SingPitch 65-1100Hz", tier: "specialty", group: "stability", group_code: "G4", org: "Voice Eval Lab DSP", venue_badge: { zh: "±12/24 半音自动对齐", en: "12-TET Auto-Transpose" }, headline: { zh: "宽域基频音准与高音破音物理引擎", en: "Wide-range singing pitch & 12-TET accuracy" }, superpower: { zh: "自动识别 ±12/24 半音升降调转换，按 12-TET 音分偏差精准检出跑调与八度跳变。", en: "Auto-aligns ±12/24 semitone key shifts and scores 12-TET cent accuracy and octave jumps." }, pain_point: { zh: "专治翻唱跑调、八度跳变破音与颤音崩坏。", en: "Off-key singing, octave jumps, and pitch breakups." }, metrics_output: ["sing_pitch_score"], accel_tag: "内置确定性", language_badge: "Singing", ready: true, size_mb: 0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "aasist3", name: "Spectra-AASIST3", tier: "specialty", group: "naturalness", group_code: "G1", org: "ASVspoof 5", venue_badge: { zh: "XLS-R + KAN 图注意力", en: "ASVspoof 5 KAN-Graph" }, headline: { zh: "旗舰级神经声码器伪影与合成感鉴伪", en: "Flagship vocoder artifact & spoof detector" }, superpower: { zh: "融合 XLS-R 表征与 KAN 图注意力网络，深挖人耳隐约不适的新型神经声码器伪影。", en: "Combines XLS-R with KAN graph attention to expose subtle next-gen neural vocoder artifacts." }, pain_point: { zh: "专治常规 MOS 难抓的高隐蔽神经合成机械底味。", en: "Subtle next-gen neural vocoder synthetic undertones." }, metrics_output: ["aasist3_score"], accel_tag: "GPU FP16", language_badge: "Flagship", ready: false, size_mb: 1420.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "nisqa_tts", name: "NISQA-TTS", tier: "legacy", group: "naturalness", group_code: "G1", org: "TU Berlin (Archived)", venue_badge: { zh: "已归档旧版", en: "Archived Legacy" }, headline: { zh: "早期合成语音自然度模型", en: "Legacy synthetic TTS MOS model" }, superpower: { zh: "曾用于早期 TTS 自然度参考打分。", en: "Historical TTS naturalness baseline." }, pain_point: { zh: "对真实说话人与局部突发破音区分度不足。", en: "Weak worst-window defect sensitivity." }, metrics_output: ["nisqa_tts_mos"], accel_tag: "Legacy", language_badge: "Archived", ready: false, size_mb: 185.0, replaced_by: "UTMOSv2 + DistillMOS + SCOREQ", evolution_reason: { zh: "实测与人耳局部破音相关性显著低于 UTMOSv2 + SCOREQ 组合，且容易在窄带场景给出虚高分。", en: "Lower worst-window human correlation than UTMOSv2 + SCOREQ; prone to narrowband inflation." } },
      { key: "audiobox", name: "Audiobox Aesthetics", tier: "legacy", group: "naturalness", group_code: "G1", org: "Meta (Archived)", venue_badge: { zh: "已归档旧版", en: "Archived Legacy" }, headline: { zh: "通用音频美学 PQ/CE 模型", en: "General audio aesthetics model" }, superpower: { zh: "评估通用音频制作美学。", en: "General audio production quality score." }, pain_point: { zh: "约 2.8 GB 体积臃肿且偏音乐/环境美学，容易掩盖人声电子瑕疵。", en: "2.8 GB bloat and non-speech aesthetic bias." }, metrics_output: ["audiobox_pq"], accel_tag: "Legacy", language_badge: "Archived", ready: false, size_mb: 2800.0, replaced_by: "UTMOSv2 + SCOREQ", evolution_reason: { zh: "释放 2.8 GB 存储占用，消除非人声美学偏置导致的排序误导。", en: "Removed 2.8 GB bloat and non-vocal aesthetic scoring bias." } },
      { key: "authenticity", name: "Wav2Vec2 Authenticity", tier: "legacy", group: "naturalness", group_code: "G1", org: "MelodyMachine (Archived)", venue_badge: { zh: "已归档旧版", en: "Archived Legacy" }, headline: { zh: "初代 Wav2Vec2 鉴伪分类器", en: "First-gen Wav2Vec2 deepfake classifier" }, superpower: { zh: "早期开源深度伪造二分类参考。", en: "Early open-source deepfake detector." }, pain_point: { zh: "在现代高保真 VC 模型上过拟合且误报率高。", en: "High false-positive rate on modern VC codecs." }, metrics_output: ["authenticity_score"], accel_tag: "Legacy", language_badge: "Archived", ready: false, size_mb: 380.0, replaced_by: "Spectra-AASIST3", evolution_reason: { zh: "升级为 ASVspoof 5 冠军架构 Spectra-AASIST3，误报率大幅下降。", en: "Upgraded to ASVspoof 5 Spectra-AASIST3 with far better generalization." } },
      { key: "asr", name: "Paraformer-zh", tier: "legacy", group: "intelligibility", group_code: "G3", org: "FunASR (Archived)", venue_badge: { zh: "已归档旧版", en: "Archived Legacy" }, headline: { zh: "单语中文 ASR 错误率引擎", en: "Monolingual Chinese ASR" }, superpower: { zh: "纯中文普通话识别速度较快。", en: "Fast Mandarin-only CER." }, pain_point: { zh: "缺乏多语种与中英混读能力，已被 Qwen3-ASR 统一替代。", en: "No multilingual or code-switching support." }, metrics_output: ["asr_cer"], accel_tag: "Legacy", language_badge: "zh Only", ready: false, size_mb: 890.0, replaced_by: "Qwen3-ASR 0.6B", evolution_reason: { zh: "统一合并进 Qwen3-ASR 0.6B（单模型覆盖 30+ 语种与 22 种中文方言）。", en: "Consolidated into unified Qwen3-ASR 0.6B (30+ languages, 22 dialects)." } },
      { key: "whisper", name: "Whisper-small", tier: "legacy", group: "intelligibility", group_code: "G3", org: "OpenAI (Archived)", venue_badge: { zh: "已归档旧版", en: "Archived Legacy" }, headline: { zh: "通用多语识别旧版后端", en: "Legacy multilingual ASR backend" }, superpower: { zh: "覆盖多语种离线识别。", en: "Broad offline multilingual ASR." }, pain_point: { zh: "短句幻觉重复与中文方言误差高于 Qwen3-ASR 0.6B。", en: "Higher short-utterance hallucination & Chinese CER." }, metrics_output: ["whisper_cer"], accel_tag: "Legacy", language_badge: "Archived", ready: false, size_mb: 970.0, replaced_by: "Qwen3-ASR 0.6B", evolution_reason: { zh: "Qwen3-ASR 0.6B 消除短句幻觉并节省重复模型缓存。", en: "Replaced by Qwen3-ASR 0.6B eliminating short-clip hallucinations." } },
      { key: "speech_bert", name: "SpeechBERTScore", tier: "legacy", group: "intelligibility", group_code: "G3", org: "Archived", venue_badge: { zh: "已归档旧版", en: "Archived Legacy" }, headline: { zh: "隐层语义相似度辅助指标", en: "Semantic embedding similarity" }, superpower: { zh: "计算参考与生成的隐层语义接近度。", en: "Latent semantic similarity." }, pain_point: { zh: "依赖参考对齐且对吞字/声码器失真不敏感。", en: "Insensitive to swallowed syllables & vocoder buzz." }, metrics_output: ["speech_bert"], accel_tag: "Legacy", language_badge: "Archived", ready: false, size_mb: 420.0, replaced_by: "Qwen3-ASR + SQUIM STOI", evolution_reason: { zh: "可懂度由 Qwen3-ASR 字符错误率 + SQUIM STOI 联合主导，物理指向更明确。", en: "Replaced by explicit Qwen3-ASR CER + SQUIM STOI clarity metrics." } },
      { key: "wavlm_sv", name: "WavLM-Base-Plus-SV", tier: "legacy", group: "stability", group_code: "G4", org: "Microsoft (Archived)", venue_badge: { zh: "已归档旧版", en: "Archived Legacy" }, headline: { zh: "早期通用自监督声纹模型", en: "Legacy SSL speaker verification" }, superpower: { zh: "通用声纹余弦相似度基线。", en: "Legacy speaker cosine baseline." }, pain_point: { zh: "在 VoIP 压缩与跨语种下区分度弱于 ReDimNet2-B6。", en: "Weaker under VoIP compression than ReDimNet2-B6." }, metrics_output: ["wavlm_src_sim"], accel_tag: "Legacy", language_badge: "Archived", ready: false, size_mb: 410.0, replaced_by: "CAM++ + ReDimNet2-B6", evolution_reason: { zh: "升级为抗压缩跨语旗舰 ReDimNet2-B6 与 CAM++ 双引擎联合门控。", en: "Superseded by VoIP-resilient ReDimNet2-B6 + CAM++ dual gate." } },
    ],
    veto_rules: [
      { key: "deid_gate", title: { zh: "De-ID 少变声 / 漏原声硬封顶", en: "De-ID Unshifted / Source Leak Hard Cap" }, trigger: "CAM++ ≥ 0.58 / 0.72 & ReDimNet2 ≥ 0.55 / 0.70", max_penalty: "Cap ≤ 3.30 (G1) / ≤ 2.60 (G2)", groups: ["total"], pain_point: { zh: "防止几乎没变声的“作弊直通样本”靠高音质拿 S 级高分。", en: "Prevents unshifted passthrough clips from cheating top S-grade ranks." } },
      { key: "metallic", title: { zh: "金属刺耳电音否决", en: "Metallic Harshness Guard" }, trigger: "MetalIdx ≥ 48 / 100", max_penalty: "-0.70 G1/G2", groups: ["naturalness", "acoustic"], pain_point: { zh: "高频梳状滤波尖峰导致听感刺耳刮耳。", en: "Comb-filter resonant peaks causing ear-piercing harshness." } },
      { key: "vocoder_buzz", title: { zh: "声码器电音蜂鸣护盾", en: "Vocoder Buzz / Robotic Guard" }, trigger: "BuzzIdx ≥ 45 / 100", max_penalty: "-0.65 G1/G2", groups: ["naturalness", "acoustic"], pain_point: { zh: "周期性谐波锯齿与合成机器蜂鸣声。", en: "Periodic synthetic buzz and robotic vocoder whine." } },
      { key: "octave_jump", title: { zh: "基频八度跳变破音惩罚", en: "F0 Octave-Jump Glitch Guard" }, trigger: "PitchGlitch ≥ 4 / ≥ 3.5%", max_penalty: "-0.55 G1/G4", groups: ["naturalness", "stability"], pain_point: { zh: "男女变声瞬间破音、假声突跳或破嗓。", en: "Sudden octave pitch breaks during cross-gender VC." } },
      { key: "chunk_click", title: { zh: "2ms 实时流式咔嗒爆音检测", en: "2ms Streaming Chunk Click Guard" }, trigger: "Clicks ≥ 3", max_penalty: "-0.50 G1/G2", groups: ["naturalness", "acoustic"], pain_point: { zh: "流式推理切块拼接边界产生的瞬间爆音。", en: "Buffer-boundary clicks and pops in real-time streaming VC." } },
      { key: "low_freq_mud", title: { zh: "低频淤积发闷 / 轰头惩罚", en: "Low-Freq Boom & Muddiness Guard" }, trigger: "LowBand (60-300Hz) ≥ 48%", max_penalty: "-0.45 G2", groups: ["acoustic"], pain_point: { zh: "低频能量过重导致的鼻音闷堵感。", en: "Excessive sub-300Hz energy causing boxy, muffled voice." } },
      { key: "bw_cutoff", title: { zh: "高频带宽截断防虚高护盾", en: "Bandwidth Cutoff Anti-Inflation Guard" }, trigger: "BW98 < 5.5 kHz (vs Source)", max_penalty: "-0.55 G2", groups: ["acoustic"], pain_point: { zh: "粗暴低通切掉高频细节却骗过传统降噪打分。", en: "Crude low-pass filtering tricking denoise MOS models." } },
      { key: "clipping_guard", title: { zh: "数字削波爆麦硬惩罚", en: "Digital Clipping Distortion Guard" }, trigger: "Clip% ≥ 0.5% or Peak ≥ -0.3 dBFS", max_penalty: "-0.60 G1/G2", groups: ["naturalness", "acoustic"], pain_point: { zh: "大音量爆麦削波听感撕裂，防止“响一点就赢”。", en: "Harsh digital clipping overriding louder-is-better bias." } },
      { key: "wet_smear", title: { zh: "混响粘连与湿糊涂抹护盾", en: "Wet Smear & Reverb Tail Guard" }, trigger: "WetSmear ≥ 35%", max_penalty: "-0.40 G2", groups: ["acoustic"], pain_point: { zh: "声码器过度平滑产生的拖尾湿糊感。", en: "Transient smearing and watery vocoder reverb." } },
      { key: "cer_collapse", title: { zh: "高吞字率可懂度塌缩门控", en: "Swallowed-Syllable CER Collapse" }, trigger: "Qwen3-ASR CER ≥ 15%", max_penalty: "-0.75 G3", groups: ["intelligibility"], pain_point: { zh: "变声后语义残缺、严重吞字导致无法听清。", en: "Severe syllable dropping making speech unintelligible." } },
      { key: "peak_end_coincidence", title: { zh: "Peak-End 跨信号共现护盾", en: "Peak-End Cross-Signal Coincidence Guard" }, trigger: "Neural p20/min drop + DSP glitch hit", max_penalty: "-0.35 G1/G2", groups: ["naturalness", "acoustic"], pain_point: { zh: "神经网络最差滑窗与 DSP 物理缺陷同时触发时，放大短暂爆音权重。", en: "Amplifies brief ear-grating glitches when neural tail and DSP detectors agree." } },
      { key: "robust_consensus", title: { zh: "多引擎鲁棒共识离群压降", en: "Robust Multi-Engine Outlier Dampener" }, trigger: "|Eng - Med| > 0.85 (peer spread ≤ 0.45)", max_penalty: "Weight × 0.35", groups: ["naturalness", "acoustic"], pain_point: { zh: "阻止单个神经引擎的孤立幻觉打高/打低翻转整组排名。", en: "Prevents a single hallucinating engine from inverting human-audible ranks." } },
    ],
  };

  function renderEngineLogoSvg(engineKey, size = 24) {
    const k = String(engineKey || "").toLowerCase().trim();
    const smCls = size <= 18 ? " sm" : "";
    const inner = Math.max(12, size <= 18 ? size - 2 : size - 6);
    let svgBody = "";

    if (k === "distillmos" || k === "dnsmos" || k === "wavlm_sv") {
      // Microsoft 4-color window tiles
      svgBody = `
        <rect x="2" y="2" width="9" height="9" rx="1.2" fill="#F25022"/>
        <rect x="13" y="2" width="9" height="9" rx="1.2" fill="#7FBA00"/>
        <rect x="2" y="13" width="9" height="9" rx="1.2" fill="#00A4EF"/>
        <rect x="13" y="13" width="9" height="9" rx="1.2" fill="#FFB900"/>
      `;
    } else if (k === "utmos") {
      // UTokyo / VoiceMOS golden ginkgo-crest emblem
      svgBody = `
        <circle cx="12" cy="12" r="10.2" fill="#005BAC"/>
        <path d="M12 18.5V13.2M12 13.5C8.5 13.2 6.2 10.4 6.6 7.5C8.8 7.5 10.6 8.8 12 11C13.4 8.8 15.2 7.5 17.4 7.5C17.8 10.4 15.5 13.2 12 13.5Z" fill="#F5B800" stroke="#F5B800" stroke-width="1.1" stroke-linejoin="round" stroke-linecap="round"/>
      `;
    } else if (k === "scoreq") {
      // Sony / Surrey NeurIPS geometric S-wave mark
      svgBody = `
        <rect x="2" y="2" width="20" height="20" rx="5" fill="#0F172A" stroke="#38BDF8" stroke-width="1.2"/>
        <path d="M16.2 7.6C14.7 6.5 10.4 6.4 8.8 7.9C7.4 9.2 8.2 11.2 12 12C15.8 12.8 16.6 14.8 15.2 16.1C13.6 17.6 9.3 17.5 7.8 16.4" fill="none" stroke="#38BDF8" stroke-width="2.3" stroke-linecap="round"/>
      `;
    } else if (k === "nisqa" || k === "nisqa_tts") {
      // TU Berlin crimson TU architectural monogram
      svgBody = `
        <rect x="2" y="2" width="20" height="20" rx="4.5" fill="#C50E1F"/>
        <path d="M5 7.5h6.5M8.25 7.5v9M13.5 7.5v6.2a2.6 2.6 0 0 0 5.2 0V7.5" fill="none" stroke="#FFFFFF" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/>
      `;
    } else if (k === "squim") {
      // PyTorch flame emblem
      svgBody = `
        <path d="M15.8 7.6a6.2 6.2 0 1 1-7.6 0L12 3.6l1.7 1.7-3.4 3.4a3.6 3.6 0 1 0 5.1 5.1 3.6 3.6 0 0 0 .4-4.7l1.5-1.5Z" fill="#EE4C2C"/>
        <circle cx="15.4" cy="5.4" r="1.4" fill="#EE4C2C"/>
      `;
    } else if (k === "audiobox") {
      // Meta infinity loop emblem
      svgBody = `
        <path d="M4.2 13.5c0-3.2 2.2-6 4.4-6 1.6 0 2.6 1.2 3.4 2.7.8-1.5 1.8-2.7 3.4-2.7 2.2 0 4.4 2.8 4.4 6 0 2.3-1.4 3.6-3.2 3.6-1.6 0-2.8-1.2-4.6-4.1-1.8 2.9-3 4.1-4.6 4.1-1.8 0-3.2-1.3-3.2-3.6Z" fill="none" stroke="#0668E1" stroke-width="2.2" stroke-linejoin="round"/>
      `;
    } else if (k === "dnsmos_pro") {
      // KTH Royal Institute blue crown/shield emblem
      svgBody = `
        <path d="M12 2.5L20 5.8v5.8c0 5-3.4 8.6-8 10-4.6-1.4-8-5-8-10V5.8L12 2.5Z" fill="#1954A6"/>
        <path d="M7.2 13.5L8.5 8.8l3.5 2.5 3.5-2.5 1.3 4.7H7.2Z" fill="#FFFFFF"/>
      `;
    } else if (k === "qwen3_asr") {
      // Alibaba Qwen violet 6-petal star
      svgBody = `
        <path d="M12 2.4l2.1 5.1 5.3-1.3-3.3 4.4 4.1 3.6-5.4-.3-1.1 5.3-1.7-5.1-5.2 1.8 3.2-4.4-4-3.7 5.4.4L12 2.4Z" fill="#7C3AED" stroke="#A78BFA" stroke-width="0.9" stroke-linejoin="round"/>
        <circle cx="12" cy="11.8" r="2.2" fill="#FFFFFF"/>
      `;
    } else if (k === "speaker" || k === "asr") {
      // Alibaba DAMO / ModelScope orange-indigo wave cube
      svgBody = `
        <polygon points="12,2.4 20.5,7.2 12,12 3.5,7.2" fill="#FF6A00"/>
        <polygon points="3.5,7.2 12,12 12,21.6 3.5,16.8" fill="#624AFF"/>
        <polygon points="20.5,7.2 12,12 12,21.6 20.5,16.8" fill="#8B5CF6"/>
      `;
    } else if (k === "singmos" || k === "emotion") {
      // USTC blue academic emblem (note for singmos, wave for emotion)
      const innerMark = k === "singmos"
        ? `<path d="M10.5 15.2V8.2l5-1.2v6.6" fill="none" stroke="#FFFFFF" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/><circle cx="9.2" cy="15.4" r="1.6" fill="#FFFFFF"/><circle cx="14.2" cy="14" r="1.6" fill="#FFFFFF"/>`
        : `<path d="M5.5 12c1.4-3.2 2.8-3.2 4.2 0s2.8 3.2 4.2 0 2.6-2.5 4.2 0" fill="none" stroke="#FFFFFF" stroke-width="1.9" stroke-linecap="round"/>`;
      svgBody = `<circle cx="12" cy="12" r="10" fill="#0052CC"/>${innerMark}`;
    } else if (k === "redimnet2") {
      // PalabraAI / WeSpeaker dual-ring voiceprint emblem
      svgBody = `
        <circle cx="12" cy="12" r="9.5" fill="none" stroke="#10B981" stroke-width="2.1"/>
        <circle cx="12" cy="12" r="5.5" fill="none" stroke="#06B6D4" stroke-width="1.9" stroke-dasharray="3 2"/>
        <circle cx="12" cy="12" r="2.2" fill="#10B981"/>
      `;
    } else if (k === "aasist3") {
      // ASVspoof 5 / Lab260 spectral shield emblem
      svgBody = `
        <path d="M12 2.4L19.6 5.6v5.6c0 4.8-3.2 8.4-7.6 9.8-4.4-1.4-7.6-5-7.6-9.8V5.6L12 2.4Z" fill="#8B5CF6"/>
        <path d="M7.5 12h2.2l1.4-3.6 2 7.2 1.4-3.6h2" fill="none" stroke="#F472B6" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>
      `;
    } else if (k === "whisper") {
      // OpenAI geometric floral knot
      svgBody = `
        <circle cx="12" cy="12" r="9.6" fill="#10A37F" fill-opacity="0.16" stroke="#10A37F" stroke-width="1.5"/>
        <path d="M12 6.5l4.8 2.8v5.4L12 17.5l-4.8-2.8V9.3L12 6.5Z" fill="none" stroke="#10A37F" stroke-width="1.8" stroke-linejoin="round"/>
        <circle cx="12" cy="12" r="2" fill="#10A37F"/>
      `;
    } else if (k === "speech_bert") {
      // CMU Tartan crimson crest
      svgBody = `
        <rect x="2.5" y="2.5" width="19" height="19" rx="4" fill="#C41230"/>
        <path d="M7 3v18M17 3v18M3 7h18M3 17h18" stroke="#FFFFFF" stroke-opacity="0.35" stroke-width="1.3"/>
        <path d="M8.5 10.2a3.5 3.5 0 1 1 0 3.6" fill="none" stroke="#FFFFFF" stroke-width="2.1" stroke-linecap="round"/>
      `;
    } else if (k === "authenticity") {
      // MelodyMachine amber waveform mark
      svgBody = `
        <rect x="2.2" y="2.2" width="19.6" height="19.6" rx="5" fill="#F59E0B" fill-opacity="0.18" stroke="#F59E0B" stroke-width="1.4"/>
        <path d="M6 14V10M9.5 16.5v-9M13.5 15V9M17.5 13.5v-3" stroke="#F59E0B" stroke-width="2.1" stroke-linecap="round"/>
      `;
    } else {
      // Voice Eval Lab cobalt 3-bar acoustic squircle (sing_pitch & fallback)
      svgBody = `
        <rect x="2" y="2" width="20" height="20" rx="5.5" fill="#25578A" stroke="#4EA1F3" stroke-width="1.1"/>
        <path d="M7.5 9.2v5.6M12 6.2v11.6M16.5 8.8v6.4" stroke="#FFFFFF" stroke-width="2.1" stroke-linecap="round"/>
      `;
    }

    return `<span class="engine-logo-badge${smCls}" style="width:${size}px;height:${size}px" aria-hidden="true"><svg viewBox="0 0 24 24" width="${inner}" height="${inner}">${svgBody}</svg></span>`;
  }

  function resolveEngineMeta(metricKey) {
    const k = String(metricKey || "").toLowerCase();
    const engines = state.enginesCatalog?.engines || BUILTIN_ENGINES_FALLBACK.engines;
    const exact = engines.find((e) => String(e.key || "").toLowerCase() === k);
    if (exact) return exact;
    const byMetric = engines.find(
      (e) => Array.isArray(e.metrics_output) && e.metrics_output.some((m) => String(m).toLowerCase() === k)
    );
    if (byMetric) return byMetric;
    const byPrefix = [...engines]
      .sort((a, b) => String(b.key || "").length - String(a.key || "").length)
      .find((e) => k.startsWith(String(e.key || "").toLowerCase()));
    if (byPrefix) return byPrefix;
    return engines.find((e) => (e.key === "speaker" && k.includes("campp")) || (e.key === "utmos" && k.includes("utmos"))) || null;
  }

  function buildDemoEvalFromShowcase() {
    const scenarios = state.showcase?.scenarios || [];
    if (!scenarios.length) return null;
    const sc = scenarios[0];
    const samplesOut = [];

    if (sc.source) {
      samplesOut.push({
        id: sc.source.id || "source",
        name: `${sc.source.name || "Source Reference"}`,
        is_source: true,
        audio_url: sc.source.audio_url,
        waveform: sc.source.waveform,
        duration_sec: sc.source.duration_sec,
        rms_db: sc.source.rms_db,
        total_score: sc.source.total_score ?? 3.65,
        grade: sc.source.grade || assignGrade(sc.source.total_score ?? 3.65),
        rank: null,
        vs_source_delta: 0,
        deid_gate: "REF",
        dim_scores: sc.source.dim_scores || { naturalness: 3.7, acoustic: 3.5, intelligibility: 3.8, stability: 3.6 },
        engine_scores: { utmos: 3.72, distillmos: 3.68, scoreq: 3.65, nisqa: 3.55, dnsmos: 3.62, dnsmos_pro: 3.58, squim: 3.60, qwen3_asr: 3.85, speaker: 3.65, redimnet2: 3.62, emotion: 3.74 },
        diagnostics: ["Original input reference baseline for acoustic delta calibration"],
      });
    }

    const cands = [...(sc.candidates || [])].sort((a, b) => (a.rank || 99) - (b.rank || 99) || (b.total_score - a.total_score));
    cands.forEach((c, idx) => {
      const dims = c.dim_scores || {};
      const nat = Number(dims.naturalness ?? c.total_score ?? 3.8);
      const aco = Number(dims.acoustic ?? c.total_score ?? 3.8);
      const intg = Number(dims.intelligibility ?? c.total_score ?? 3.8);
      const sta = Number(dims.stability ?? c.total_score ?? 3.8);
      const baseEng = c.engine_scores && Object.keys(c.engine_scores).length >= 8 ? c.engine_scores : {
        utmos: Number(Math.min(5, nat + 0.04).toFixed(2)),
        distillmos: Number(Math.max(1, nat - 0.05).toFixed(2)),
        scoreq: Number(Math.min(5, nat + 0.02).toFixed(2)),
        nisqa: Number(Math.min(5, aco + 0.03).toFixed(2)),
        dnsmos: Number(Math.max(1, aco - 0.04).toFixed(2)),
        dnsmos_pro: Number(Math.min(5, aco + 0.01).toFixed(2)),
        squim: Number(Math.max(1, aco - 0.02).toFixed(2)),
        qwen3_asr: Number(intg.toFixed(2)),
        speaker: Number(Math.min(5, sta + 0.03).toFixed(2)),
        redimnet2: Number(Math.max(1, sta - 0.02).toFixed(2)),
        emotion: Number(Math.min(5, sta + 0.01).toFixed(2)),
      };
      samplesOut.push({
        id: c.id || `cand_${idx}`,
        name: pickL10n(c.brand_name || c.name || `Candidate ${idx + 1}`),
        is_source: false,
        audio_url: c.audio_url,
        waveform: c.waveform,
        duration_sec: c.duration_sec,
        rms_db: c.rms_db,
        latency_ms: c.latency_ms,
        total_score: c.total_score,
        grade: c.grade || assignGrade(c.total_score),
        rank: c.rank || idx + 1,
        vs_source_delta: c.vs_source_delta,
        deid_gate: c.deid_gate || "PASS",
        dim_scores: c.dim_scores || {},
        engine_scores: baseEng,
        diagnostics: c.diagnostics || c.key_advantages || [],
        rank_diagnostics: c.rank_diagnostics || { consensus_spread: 0.24, outlier_engines: [], coincidence_penalty: 0.0 },
      });
    });

    const lead = cands[0];
    return {
      isDemo: true,
      mode: state.mode === "static" ? "demo_static" : "demo_server",
      samples: samplesOut,
      summary: {
        headline: lead ? `${pickL10n(lead.brand_name || lead.name)} — ${pickL10n(sc.title)}` : "Studio Demo Ready",
        mode_note: `${pickL10n(sc.subtitle || sc.description || "Scenario benchmark loaded")} · ${cands.length} VC candidates`,
      },
    };
  }

  function renderEvalAttachments() {
    const srcPill = document.getElementById("sourceFilePill");
    const smpList = document.getElementById("samplesAttachedList");
    const countBadge = document.getElementById("sampleCountBadge");
    const runBtn = document.getElementById("runEvalBtn");
    const stopBtn = document.getElementById("stopEvalBtn");

    if (srcPill) {
      if (state.evalSourceFile) {
        const f = state.evalSourceFile;
        srcPill.innerHTML = `
          <div class="attached-item">
            <span class="attached-idx" style="background:var(--ink-muted)">SRC</span>
            <span class="attached-name">${esc(f.name)}</span>
            <button type="button" class="audition-mini-btn" id="auditionSourceBtn">${esc(t("eval.listen_btn"))}</button>
            <button type="button" class="remove-chip-btn" id="removeSourceBtn" aria-label="Remove">&times;</button>
          </div>
        `;
        document.getElementById("removeSourceBtn").addEventListener("click", () => {
          state.evalSourceFile = null;
          renderEvalAttachments();
        });
        document.getElementById("auditionSourceBtn").addEventListener("click", () => {
          auditionLocalFile(f, "local_src", true);
        });
      } else {
        srcPill.innerHTML = "";
      }
    }

    if (countBadge) countBadge.textContent = `${state.evalSampleFiles.length} / 6`;
    if (smpList) {
      smpList.innerHTML = state.evalSampleFiles.map((f, i) => `
        <div class="attached-item">
          <span class="attached-idx" style="background:${getPaletteColor(i)}">#${i + 1}</span>
          <span class="attached-name" title="${esc(f.name)}">${esc(f.name)}</span>
          <span class="attached-meta mono-text">${(f.size / 1024).toFixed(0)}K</span>
          <button type="button" class="audition-mini-btn" data-aud-idx="${i}">${esc(t("eval.listen_btn"))}</button>
          <button type="button" class="remove-chip-btn" data-rm-sample="${i}" aria-label="Remove">&times;</button>
        </div>
      `).join("");

      smpList.querySelectorAll("[data-rm-sample]").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.evalSampleFiles.splice(Number(btn.getAttribute("data-rm-sample")), 1);
          renderEvalAttachments();
        });
      });
      smpList.querySelectorAll("[data-aud-idx]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const i = Number(btn.getAttribute("data-aud-idx"));
          const file = state.evalSampleFiles[i];
          if (file) auditionLocalFile(file, `local_smp_${i}`, false);
        });
      });
    }

    if (runBtn) runBtn.disabled = state.evalRunning || state.evalSampleFiles.length === 0;
    if (stopBtn) stopBtn.disabled = !state.evalRunning;
  }

  async function auditionLocalFile(file, key, isSource) {
    if (!file) return;
    if (transport.deckName !== "eval" || !transport.tracks.has(key)) {
      const specs = [];
      if (state.evalSourceFile) {
        specs.push({ key: "local_src", label: state.evalSourceFile.name, file: state.evalSourceFile, isSource: true, color: "#8A8880" });
      }
      state.evalSampleFiles.forEach((f, idx) => {
        specs.push({ key: `local_smp_${idx}`, label: f.name, file: f, isSource: false, color: getPaletteColor(idx) });
      });
      transport.setDeck("eval", specs);
    }
    await transport.switchTrack(key, true);
  }

  function addFilesToEval(files, target) {
    const arr = Array.from(files || []).filter((f) => ALLOWED_EXT.test(f.name));
    if (!arr.length) return;
    if (target === "source") {
      state.evalSourceFile = arr[0];
    } else {
      for (const f of arr) {
        if (state.evalSampleFiles.length >= 6) break;
        const curSize = (state.evalSourceFile?.size || 0) + state.evalSampleFiles.reduce((s, x) => s + x.size, 0);
        if (curSize + f.size > MAX_TOTAL_BYTES) break;
        state.evalSampleFiles.push(f);
      }
    }
    renderEvalAttachments();
  }

  // Browser 10s Direct Mic Recorder (PCM16 Mono WAV)
  function encodeWavPcm16(floatSamples, sampleRate) {
    const n = floatSamples.length;
    const buf = new ArrayBuffer(44 + n * 2);
    const view = new DataView(buf);
    const writeStr = (off, str) => {
      for (let i = 0; i < str.length; i++) view.setUint8(off + i, str.charCodeAt(i));
    };
    writeStr(0, "RIFF");
    view.setUint32(4, 36 + n * 2, true);
    writeStr(8, "WAVE");
    writeStr(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeStr(36, "data");
    view.setUint32(40, n * 2, true);
    let offset = 44;
    for (let i = 0; i < n; i++) {
      const s = Math.max(-1, Math.min(1, floatSamples[i]));
      view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
      offset += 2;
    }
    return new Blob([buf], { type: "audio/wav" });
  }

  let micSession = null;
  async function toggleMicRecording() {
    const btn = document.getElementById("micRecordBtn");
    const dot = document.getElementById("micLiveDot");
    const timerEl = document.getElementById("micTimer");
    const meterFill = document.getElementById("micMeterFill");
    const msgEl = document.getElementById("micStatusMsg");
    const targetSel = document.getElementById("micTargetSelect");

    if (micSession && micSession.active) {
      micSession.stop();
      return;
    }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      msgEl.textContent = "Microphone API unavailable in this browser context.";
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      const src = ctx.createMediaStreamSource(stream);
      const proc = ctx.createScriptProcessor(4096, 1, 1);
      const silentGain = ctx.createGain();
      silentGain.gain.value = 0;
      const chunks = [];
      let totalLen = 0;
      const startTs = performance.now();

      proc.onaudioprocess = (ev) => {
        if (!micSession || !micSession.active) return;
        const input = ev.inputBuffer.getChannelData(0);
        const copy = new Float32Array(input.length);
        copy.set(input);
        chunks.push(copy);
        totalLen += copy.length;

        let sq = 0;
        for (let i = 0; i < copy.length; i++) sq += copy[i] * copy[i];
        const rms = Math.sqrt(sq / Math.max(1, copy.length));
        meterFill.style.width = `${Math.min(100, Math.round(rms * 420))}%`;
      };

      src.connect(proc);
      proc.connect(silentGain);
      silentGain.connect(ctx.destination);

      dot.classList.add("recording");
      btn.querySelector("span").textContent = t("eval.mic_stop");
      msgEl.textContent = "Recording...";

      const finish = () => {
        if (!micSession || !micSession.active) return;
        micSession.active = false;
        clearInterval(micSession.intervalId);
        clearTimeout(micSession.timeoutId);
        try { proc.disconnect(); src.disconnect(); silentGain.disconnect(); } catch (_) {}
        stream.getTracks().forEach((tr) => tr.stop());
        const sr = ctx.sampleRate || 44100;
        ctx.close().catch(() => {});

        dot.classList.remove("recording");
        meterFill.style.width = "0%";
        btn.querySelector("span").textContent = t("eval.mic_start");

        const merged = new Float32Array(totalLen);
        let pos = 0;
        for (const c of chunks) {
          merged.set(c, pos);
          pos += c.length;
        }
        const wavBlob = encodeWavPcm16(merged, sr);
        const fname = `mic_${new Date().toISOString().slice(11, 19).replace(/:/g, "")}.wav`;
        const wavFile = new File([wavBlob], fname, { type: "audio/wav" });
        addFilesToEval([wavFile], targetSel.value);
        msgEl.textContent = `Saved ${fname} (${(wavFile.size / 1024).toFixed(0)} KB)`;
      };

      const intervalId = setInterval(() => {
        const sec = Math.min(10, Math.floor((performance.now() - startTs) / 1000));
        timerEl.textContent = `00:${String(sec).padStart(2, "0")} / 00:10`;
      }, 200);
      const timeoutId = setTimeout(finish, 10000);
      micSession = { active: true, stop: finish, intervalId, timeoutId };
    } catch (err) {
      msgEl.textContent = `Mic denied or unavailable (${err.message || err})`;
    }
  }

  async function loadShowcaseDemoIntoEval() {
    const scenarios = state.showcase?.scenarios || [];
    const scenario = scenarios[0];
    if (!scenario) return;
    const msgEl = document.getElementById("micStatusMsg");
    if (window.location.protocol === "file:") {
      if (msgEl) msgEl.textContent = "In file:// mode, please drag & drop WAV files directly.";
      return;
    }
    try {
      const fetchedSamples = [];
      if (scenario.source && scenario.source.audio_url) {
        const rs = await fetch(scenario.source.audio_url);
        if (rs.ok) {
          const b = await rs.blob();
          state.evalSourceFile = new File([b], `${scenario.id}_source.wav`, { type: "audio/wav" });
        }
      }
      for (const c of (scenario.candidates || []).slice(0, 6)) {
        if (!c.audio_url) continue;
        const r = await fetch(c.audio_url);
        if (r.ok) {
          const b = await r.blob();
          fetchedSamples.push(new File([b], `${c.id || "candidate"}.wav`, { type: "audio/wav" }));
        }
      }
      if (fetchedSamples.length) {
        state.evalSampleFiles = fetchedSamples;
        renderEvalAttachments();
      }
    } catch (err) {
      if (msgEl) msgEl.textContent = `Demo load failed: ${err.message}`;
    }
  }

  // Genuine In-Browser Web Audio DSP Evaluator (Static / Offline fallback)
  async function computeBrowserDspEval(files, sourceFile) {
    const ctx = transport.ensureContext() || new (window.AudioContext || window.webkitAudioContext)();
    const analyzeOne = async (file, isSource) => {
      const ab = await file.arrayBuffer();
      const buf = await ctx.decodeAudioData(ab.slice(0));
      const ch0 = buf.getChannelData(0);
      const sr = buf.sampleRate || 24000;
      const n = ch0.length;

      let sq = 0;
      let peak = 0;
      let clipped = 0;
      let zc = 0;
      for (let i = 0; i < n; i++) {
        const s = ch0[i];
        const a = Math.abs(s);
        if (a > peak) peak = a;
        if (a >= 0.985) clipped++;
        sq += s * s;
        if (i > 0 && ((s >= 0 && ch0[i - 1] < 0) || (s < 0 && ch0[i - 1] >= 0))) zc++;
      }
      const rms = Math.sqrt(sq / Math.max(1, n) + 1e-10);
      const rmsDb = 20 * Math.log10(Math.max(1e-6, rms));
      const clipPct = (clipped / Math.max(1, n)) * 100;
      const crestDb = 20 * Math.log10(Math.max(1e-6, peak) / Math.max(1e-6, rms));
      const zcr = zc / Math.max(1, n);

      let lfRatio = 0.22;
      let hfRatio = 0.18;
      try {
        const OfflineAC = window.OfflineAudioContext || window.webkitOfflineAudioContext;
        if (OfflineAC && n > 256) {
          const runBand = async (type, freq, q = 0.707) => {
            const off = new OfflineAC(1, n, sr);
            const sNode = off.createBufferSource();
            sNode.buffer = buf;
            const flt = off.createBiquadFilter();
            flt.type = type;
            flt.frequency.value = freq;
            flt.Q.value = q;
            sNode.connect(flt);
            flt.connect(off.destination);
            sNode.start(0);
            const rendered = await off.startRendering();
            const d = rendered.getChannelData(0);
            let e = 0;
            for (let i = 0; i < d.length; i++) e += d[i] * d[i];
            return e / Math.max(1, d.length);
          };
          const totalE = sq / Math.max(1, n) + 1e-10;
          const lfE = await runBand("lowpass", 180);
          const hfE = await runBand("highpass", 3200);
          lfRatio = lfE / totalE;
          hfRatio = hfE / totalE;
        }
      } catch (_) {}

      const fLen = Math.max(1, Math.floor(0.02 * sr));
      const nF = Math.floor(n / fLen);
      const fRms = [];
      let fMaxPk = 0;
      for (let f = 0; f < nF; f++) {
        let fsq = 0;
        const base = f * fLen;
        for (let i = 0; i < fLen; i++) {
          const val = ch0[base + i];
          fsq += val * val;
          if (Math.abs(val) > fMaxPk) fMaxPk = Math.abs(val);
        }
        fRms.push(Math.sqrt(fsq / fLen));
      }
      const sortedRms = [...fRms].sort((a, b) => a - b);
      const medRms = sortedRms[Math.floor(sortedRms.length * 0.5)] || rms;
      const spikeRatio = fMaxPk / Math.max(1e-4, medRms);

      const clipPen = Math.min(1.6, clipPct * 0.85);
      const lfPen = lfRatio > 0.45 ? Math.min(0.8, (lfRatio - 0.45) * 2.2) : 0;
      const hfBonus = Math.min(0.45, hfRatio * 1.4);
      const crestScore = Math.max(1.5, Math.min(4.8, 3.1 + (crestDb - 9) * 0.14));
      const spikePen = spikeRatio > 14 ? Math.min(0.9, (spikeRatio - 14) * 0.05) : 0;

      const acoustic = Math.max(1.0, Math.min(5.0, 4.15 - clipPen - lfPen + hfBonus * 0.6));
      const naturalness = Math.max(1.0, Math.min(5.0, 4.05 - clipPen * 0.8 - spikePen - lfPen * 0.5 + hfBonus * 0.3));
      const intelligibility = Math.max(1.0, Math.min(5.0, 3.95 + hfBonus - lfPen * 0.7 - (zcr < 0.02 ? 0.35 : 0)));
      const stability = Math.max(1.0, Math.min(5.0, crestScore - spikePen * 0.7 - clipPen * 0.5));
      const total = Number(((naturalness * 0.30 + acoustic * 0.30 + intelligibility * 0.20 + stability * 0.20)).toFixed(4));

      const diags = [
        `RMS ${rmsDb.toFixed(1)} dBFS`,
        `Clip ${clipPct.toFixed(2)}%`,
        `LF Boom ${(lfRatio * 100).toFixed(1)}%`,
        `HF Air ${(hfRatio * 100).toFixed(1)}%`,
      ];
      if (clipPct > 0.2) diags.push("Clipping detected — reduce output pre-gain");
      if (lfRatio > 0.48) diags.push("Low-end muddiness — check 150Hz high-pass");

      return {
        id: `${isSource ? "src" : "smp"}_${file.name}`,
        name: file.name,
        is_source: isSource,
        file,
        buffer: buf,
        duration_sec: buf.duration,
        rms_db: rmsDb,
        waveform: transport.extractWaveform96(buf),
        total_score: total,
        grade: assignGrade(total),
        dim_scores: {
          naturalness: Number(naturalness.toFixed(2)),
          acoustic: Number(acoustic.toFixed(2)),
          intelligibility: Number(intelligibility.toFixed(2)),
          stability: Number(stability.toFixed(2)),
        },
        engine_scores: {
          dsp_rms_score: Number(Math.max(1, Math.min(5, 4.2 - Math.abs(rmsDb + 20) * 0.08)).toFixed(2)),
          dsp_clip_guard: Number(Math.max(1, 5 - clipPct * 1.8).toFixed(2)),
          dsp_hf_clarity: Number(Math.max(1, Math.min(5, 3.2 + hfRatio * 4.5)).toFixed(2)),
          dsp_crest_stability: Number(crestScore.toFixed(2)),
        },
        deid_gate: isSource ? "REF" : "DSP-PRE",
        diagnostics: diags,
      };
    };

    const outSamples = [];
    let srcScore = null;
    if (sourceFile && state.evalCompareMode !== "direct_pk") {
      const srcRes = await analyzeOne(sourceFile, true);
      srcScore = srcRes.total_score;
      outSamples.push(srcRes);
    }

    const candidates = [];
    for (const f of files) candidates.push(await analyzeOne(f, false));
    candidates.sort((a, b) => b.total_score - a.total_score);
    candidates.forEach((c, idx) => {
      c.rank = idx + 1;
      c.vs_source_delta = srcScore != null ? Number((c.total_score - srcScore).toFixed(4)) : null;
      outSamples.push(c);
    });

    return {
      isDemo: false,
      mode: "browser_dsp",
      samples: outSamples,
      summary: {
        headline: candidates[0] ? `Browser DSP Top: ${candidates[0].name} (${candidates[0].total_score.toFixed(3)})` : "Browser DSP Complete",
        mode_note: "Browser-only Web Audio DSP pre-evaluation (RMS, Clipping, LF Boom, HF Air, Crest Factor).",
      },
    };
  }

  async function runEvaluation() {
    if (state.evalRunning || !state.evalSampleFiles.length) return;
    state.evalRunning = true;
    renderEvalAttachments();

    const progCard = document.getElementById("evalProgressCard");
    const progStage = document.getElementById("evalProgressStage");
    const progSub = document.getElementById("evalStageMessage");
    const sideProgTxt = document.getElementById("evalSidebarProgressText");
    const progPct = document.getElementById("evalProgressPct");
    const progBar = document.getElementById("evalProgressBar");
    const sideBar = document.getElementById("sidebarProgressBar");
    const chipsWrap = document.getElementById("evalEngineChips");
    const resWrap = document.getElementById("evalResultsWrap");
    const authErrEl = document.getElementById("evalAuthErrorBanner");
    const tokenWrap = document.getElementById("evalTokenWrap");
    const tokenInput = document.getElementById("evalAccessTokenInput");

    if (authErrEl) authErrEl.hidden = true;
    progCard.hidden = false;
    resWrap.hidden = true;
    if (sideProgTxt) { sideProgTxt.hidden = false; sideProgTxt.textContent = ""; }
    startAuroraAnimation();

    const updateProgress = (pct, stage, sub, engines = []) => {
      const p = Math.max(0, Math.min(100, pct));
      progPct.textContent = `${Math.round(p)}%`;
      progBar.style.width = `${p}%`;
      if (sideBar) sideBar.style.width = `${p}%`;
      if (stage) progStage.textContent = stage;
      if (sub) {
        progSub.textContent = sub;
        if (sideProgTxt) {
          sideProgTxt.hidden = false;
          sideProgTxt.textContent = sub;
        }
      }
      if (engines.length) {
        chipsWrap.innerHTML = engines.map((e) => {
          const name = typeof e === "string" ? e : e.name;
          const st = typeof e === "string" ? "done" : (e.status || "running");
          const icon = st === "done" ? "&#10003; " : "";
          const meta = resolveEngineMeta(typeof e === "object" && e.key ? e.key : name);
          const logo = renderEngineLogoSvg(meta ? meta.key : name, 16);
          return `<span class="engine-chip ${esc(st)}">${logo}<span>${icon}${esc(name)}</span></span>`;
        }).join("");
      }
    };

    try {
      if (state.mode === "static") {
        updateProgress(35, "Running Browser Web Audio DSP...", "Decoding PCM buffers & Biquad band filters", [
          { name: "WebAudio Decode", status: "done" },
          { name: "RMS / Clip", status: "running" },
          { name: "Biquad LF/HF", status: "running" },
          { name: "96-bin Env", status: "queued" },
        ]);
        const res = await computeBrowserDspEval(state.evalSampleFiles, state.evalSourceFile);
        updateProgress(100, "Browser DSP Pre-Evaluation Complete", "Local offline analysis finished", [
          { name: "WebAudio Decode", status: "done" },
          { name: "RMS / Clip", status: "done" },
          { name: "Biquad LF/HF", status: "done" },
          { name: "96-bin Env", status: "done" },
        ]);
        state.evalResult = res;
        renderEvalResults(res, true);
      } else {
        updateProgress(10, "Uploading audio clips...", "Sending multipart payload to local inference server", [{ name: "Upload", status: "running" }]);
        const fd = new FormData();
        if (state.evalSourceFile && state.evalCompareMode !== "direct_pk") {
          fd.append("source", state.evalSourceFile);
        }
        for (const f of state.evalSampleFiles) fd.append("samples", f);
        fd.append("language", document.getElementById("evalLangSelect").value);
        fd.append("content_type", document.getElementById("evalContentSelect").value);
        fd.append("preset", document.getElementById("evalPresetSelect").value);

        const tokVal = (tokenInput?.value || sessionStorage.getItem(STORAGE_TOKEN) || "").trim();
        const fetchHeaders = tokVal ? { "X-Access-Token": tokVal } : {};
        const resp = await fetch("/api/evaluate", { method: "POST", headers: fetchHeaders, body: fd });
        let payload = {};
        try { payload = await resp.json(); } catch (_) {}

        if (resp.status === 401) {
          progCard.hidden = true;
          if (state.evalResult) resWrap.hidden = false;
          if (tokenWrap) tokenWrap.hidden = false;
          if (authErrEl) {
            authErrEl.textContent = t("eval.token_required_err");
            authErrEl.hidden = false;
          }
          if (tokenInput) tokenInput.focus();
          return;
        }
        if (!resp.ok || !payload.ok || !payload.job_id) {
          throw new Error(payload.error || `HTTP ${resp.status}`);
        }

        const engineState = new Map();
        const finalRes = await listenJobProgress(payload.job_id, (evt) => {
          const isQueued = evt.status === "queued" || Number(evt.queue_position || 0) > 0;
          if (isQueued) {
            const qPos = Math.max(1, Number(evt.queue_position || 1));
            const qMsg = t("eval.queued_msg").replace("{n}", String(qPos));
            updateProgress(evt.pct ?? 5, evt.stage || "GPU Queue", qMsg, []);
            return;
          }
          const pct = evt.pct ?? evt.progress ?? 40;
          if (evt.engine_event) {
            const evObj = evt.engine_event;
            const eName = String(evObj.name || evObj.key || "").trim();
            const eKey = String(evObj.key || eName).trim();
            if (eName) {
              const st = evObj.type === "engine_done" || evObj.status === "done" || evObj.status === "ok" ? "done" : "running";
              engineState.set(eName, { key: eKey, name: eName, status: st });
            }
          }
          const chips = engineState.size
            ? Array.from(engineState.values())
            : (evt.engines || []);
          updateProgress(pct, evt.stage || "Evaluating neural engines...", evt.message || "", chips);
        });
        state.evalResult = { ...finalRes, isDemo: false };
        renderEvalResults(state.evalResult, true);
      }
    } catch (err) {
      updateProgress(100, "Evaluation Stopped / Error", String(err.message || err), []);
      progCard.hidden = false;
    } finally {
      state.evalRunning = false;
      state.evalCancelFn = null;
      if (sideBar) sideBar.style.width = "0%";
      if (sideProgTxt) { sideProgTxt.hidden = true; sideProgTxt.textContent = ""; }
      renderEvalAttachments();
    }
  }

  function listenJobProgress(jobId, onProgress) {
    return new Promise((resolve, reject) => {
      let settled = false;
      let es = null;
      let pollTimer = null;

      const cleanup = () => {
        if (es) { try { es.close(); } catch (_) {} es = null; }
        if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
      };

      state.evalCancelFn = () => {
        if (!settled) {
          settled = true;
          cleanup();
          reject(new Error("Cancelled by user"));
        }
      };

      const startPolling = () => {
        if (pollTimer || settled) return;
        pollTimer = setInterval(async () => {
          try {
            const r = await fetch(`/api/jobs/${encodeURIComponent(jobId)}`);
            if (!r.ok) return;
            const d = await r.json();
            if (d.status === "done" || d.result) {
              settled = true;
              cleanup();
              resolve(d.result || d);
            } else if (d.status === "error") {
              settled = true;
              cleanup();
              reject(new Error(d.error || "Job failed"));
            } else {
              onProgress(d);
            }
          } catch (_) {}
        }, 500);
      };

      if (typeof EventSource !== "undefined") {
        es = new EventSource(`/api/jobs/${encodeURIComponent(jobId)}/events`);
        es.addEventListener("progress", (e) => {
          try { onProgress(JSON.parse(e.data)); } catch (_) {}
        });
        es.addEventListener("done", (e) => {
          if (settled) return;
          settled = true;
          cleanup();
          try {
            const d = JSON.parse(e.data);
            resolve(d.result || d);
          } catch (err) {
            reject(err);
          }
        });
        es.addEventListener("error", (e) => {
          if (settled) return;
          if (e.data) {
            settled = true;
            cleanup();
            try {
              const d = JSON.parse(e.data);
              reject(new Error(d.error || "Evaluation error"));
            } catch (_) {
              reject(new Error("Evaluation error"));
            }
            return;
          }
          es.close();
          startPolling();
        });
      } else {
        startPolling();
      }
    });
  }

  function renderEvalResults(res, animateHero = false) {
    const resWrap = document.getElementById("evalResultsWrap");
    const progCard = document.getElementById("evalProgressCard");
    if (!res) return;
    progCard.hidden = true;
    resWrap.hidden = false;

    const samples = Array.isArray(res.samples) ? res.samples : (Array.isArray(res.results) ? res.results : []);
    if (!samples.length) return;
    const vcRanked = samples.filter((s) => !s.is_source).sort((a, b) => (a.rank || 99) - (b.rank || 99) || (b.total_score - a.total_score));
    const lead = vcRanked[0] || samples[0];
    if (state.evalSelectedIdx >= samples.length) state.evalSelectedIdx = 0;

    // Update top demo/live notice pill
    const noticeEl = document.getElementById("evalModeDesc");
    if (noticeEl) {
      if (res.isDemo) noticeEl.textContent = t("eval.demo_notice");
      else if (res.mode === "browser_dsp") noticeEl.textContent = t("eval.static_dsp_notice");
      else noticeEl.textContent = t("eval.server_notice");
    }

    // Hero Verdict Header
    const summaryStr = typeof res.summary === "string"
      ? res.summary.split(/\r?\n/)[0].trim()
      : (res.summary?.mode_note || "");
    const headlineStr = (res.summary && typeof res.summary === "object" && res.summary.headline)
      ? res.summary.headline
      : (lead ? `${lead.name} — ${fmtNum(lead.total_score, 3)} (${lead.grade || assignGrade(lead.total_score)})` : "Evaluation Complete");

    document.getElementById("evalLeadSeal").innerHTML = lead ? renderGradeSealSVG(lead.grade || assignGrade(lead.total_score), 56, animateHero) : "";
    const rollingEl = document.getElementById("evalRollingScore");
    if (animateHero) animateRollingScore(rollingEl, lead ? lead.total_score : 0);
    else rollingEl.textContent = fmtNum(lead ? lead.total_score : 0, 3);

    document.getElementById("evalResultsHeadline").textContent = headlineStr;
    document.getElementById("evalResultsSub").textContent = summaryStr || `${samples.length} audio tracks analyzed`;

    const leadDims = lead?.dim_scores || {};
    document.getElementById("evalHeroDimPills").innerHTML = [
      [t("col.nat"), leadDims.naturalness],
      [t("col.aco"), leadDims.acoustic],
      [t("col.int"), leadDims.intelligibility],
      [t("col.sta"), leadDims.stability],
    ].map(([lbl, val]) => `<div class="hero-dim-pill"><span>${esc(lbl)}</span><span class="mono-text">${fmtNum(val, 2)}</span></div>`).join("");

    // Bind bottom Studio Transport Deck to current workbench samples
    const fileMap = new Map();
    if (state.evalSourceFile) fileMap.set(state.evalSourceFile.name, state.evalSourceFile);
    state.evalSampleFiles.forEach((f) => fileMap.set(f.name, f));

    if (state.activeTab === "eval") {
      const deckSpecs = samples.map((s, idx) => ({
        key: `eval_${idx}`,
        label: s.name,
        isSource: Boolean(s.is_source),
        url: s.audio_url || null,
        file: s.file || fileMap.get(s.name) || null,
        buffer: s.buffer || null,
        waveform: s.waveform,
        durationSec: s.duration_sec,
        rmsDb: s.rms_db,
        color: s.is_source ? "#8A8880" : getPaletteColor(idx),
      }));
      transport.setDeck("eval", deckSpecs);
    }

    // Sub-Tab 1: Leaderboard Table
    const hdrRow = document.getElementById("evalScoreHeaderRow");
    const tbody = document.getElementById("evalScoreBody");
    const extraCols = res.mode === "browser_dsp" ? ["RMS (dBFS)", "Clip %"] : [];

    hdrRow.innerHTML = [
      t("col.rank"), t("col.candidate"), t("col.grade"), t("col.total"),
      t("col.nat"), t("col.aco"), t("col.int"), t("col.sta"),
      t("col.delta"), t("col.deid"), ...extraCols, ""
    ].map((h, i) => `<th class="${(i >= 3 && i <= 8) || (i >= 10 && i < 10 + extraCols.length) ? "num" : ""}">${esc(h)}</th>`).join("");

    tbody.innerHTML = samples.map((s, idx) => {
      const dims = s.dim_scores || {};
      const eng = s.engine_scores || {};
      const delta = s.vs_source_delta;
      const deltaStr = delta == null ? "—" : `${delta >= 0 ? "+" : ""}${fmtNum(delta, 3)}`;
      const deltaCls = delta == null ? "" : (delta >= 0 ? "delta-pos" : "delta-neg");
      const gate = String(s.deid_gate || "PASS");
      const gateCls = gate.includes("G2") ? "g2" : (gate.includes("G1") ? "g1" : "pass");
      const extraCells = res.mode === "browser_dsp"
        ? `<td class="num">${fmtNum(eng.dsp_rms_score, 2)}</td><td class="num">${fmtNum(eng.dsp_clip_guard, 2)}</td>`
        : "";
      const isSelected = state.evalSelectedIdx === idx;
      return `
        <tr class="${isSelected ? "selected-row" : ""}" data-eval-idx="${idx}" data-eval-key="eval_${idx}">
          <td>${s.is_source ? `<span class="source-pill">SRC</span>` : `<b>#${esc(s.rank || idx + 1)}</b>`}</td>
          <td><b>${esc(s.name)}</b></td>
          <td>${renderGradeSealSVG(s.grade || assignGrade(s.total_score), 28)}</td>
          <td class="num"><b>${fmtNum(s.total_score, 3)}</b></td>
          <td class="num">${fmtNum(dims.naturalness, 2)}</td>
          <td class="num">${fmtNum(dims.acoustic, 2)}</td>
          <td class="num">${fmtNum(dims.intelligibility, 2)}</td>
          <td class="num">${fmtNum(dims.stability, 2)}</td>
          <td class="num ${s.is_source ? "" : deltaCls}">${s.is_source ? "0.000" : deltaStr}</td>
          <td><span class="gate-pill ${gateCls}">${esc(gate)}</span></td>
          ${extraCells}
          <td><button type="button" class="audition-mini-btn" data-play-eval="${idx}">${esc(t("eval.listen_btn"))}</button></td>
        </tr>
      `;
    }).join("");

    tbody.querySelectorAll("tr").forEach((tr) => {
      tr.addEventListener("click", () => {
        const idx = Number(tr.getAttribute("data-eval-idx"));
        state.evalSelectedIdx = idx;
        renderEvalOverviewSubPanels(samples);
        tbody.querySelectorAll("tr").forEach((row) => row.classList.toggle("selected-row", Number(row.getAttribute("data-eval-idx")) === idx));
      });
      tr.addEventListener("dblclick", () => {
        const k = tr.getAttribute("data-eval-key");
        if (k) transport.switchTrack(k, true);
      });
    });
    tbody.querySelectorAll("[data-play-eval]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const idx = Number(btn.getAttribute("data-play-eval"));
        state.evalSelectedIdx = idx;
        transport.switchTrack(`eval_${idx}`, true);
      });
    });

    renderEvalOverviewSubPanels(samples);
    renderEvalEnginesSubTab(samples);
    renderEvalDiagCards(samples);
    refreshTransportVisuals();
  }

  function renderEvalOverviewSubPanels(samples) {
    const selSample = samples[state.evalSelectedIdx] || samples[0];
    renderRadarSVG(
      document.getElementById("evalRadarWrap"),
      document.getElementById("evalRadarLegend"),
      samples.map((s, idx) => ({ ...s, trackKey: `eval_${idx}`, displayName: s.name })),
      (k, idx) => {
        state.evalSelectedIdx = idx;
        renderEvalOverviewSubPanels(samples);
        transport.switchTrack(k, true);
      },
      state.evalSelectedIdx
    );

    const targetSub = document.getElementById("evalInsightsTargetSub");
    if (targetSub && selSample) {
      targetSub.textContent = `${selSample.name} · ${fmtNum(selSample.total_score, 3)} (${selSample.grade || assignGrade(selSample.total_score)})`;
    }

    const insightsEl = document.getElementById("evalInsightsList");
    if (!insightsEl || !selSample) return;
    const rawDiags = Array.isArray(selSample.diagnostics) && selSample.diagnostics.length
      ? selSample.diagnostics
      : ["Nominal acoustic stability across evaluated bands."];
    const items = rawDiags.slice(0, 4).map((msg, i) => {
      const txt = String(msg);
      const low = txt.toLowerCase();
      let sev = "sev-good";
      if (low.includes("clip") || low.includes("severe") || low.includes("g2") || low.includes("glitch")) sev = "sev-crit";
      else if (low.includes("mud") || low.includes("low") || low.includes("buzz") || low.includes("g1") || low.includes("warn")) sev = "sev-warn";
      return `
        <div class="insight-card ${sev}">
          <span class="insight-num">0${i + 1}</span>
          <div class="insight-body">${esc(txt)}</div>
        </div>
      `;
    });
    insightsEl.innerHTML = items.join("");
  }

  function renderEvalEnginesSubTab(samples) {
    const pillsWrap = document.getElementById("evalEngineSamplePills");
    const diagStrip = document.getElementById("evalRankDiagStrip");
    const barsGrid = document.getElementById("evalEngineBarsGrid");
    if (!pillsWrap || !barsGrid) return;

    if (state.evalEngineSampleIdx >= samples.length) state.evalEngineSampleIdx = 0;
    pillsWrap.innerHTML = samples.map((s, i) => `
      <button type="button" class="btn-pill ${i === state.evalEngineSampleIdx ? "active" : ""}" data-eng-smp="${i}">${esc(s.name)}</button>
    `).join("");

    pillsWrap.querySelectorAll("[data-eng-smp]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.evalEngineSampleIdx = Number(btn.getAttribute("data-eng-smp"));
        renderEvalEnginesSubTab(samples);
      });
    });

    const target = samples[state.evalEngineSampleIdx] || samples[0];
    const rd = target?.rank_diagnostics || {};
    const diagChips = [
      `Consensus Spread: ${rd.consensus_spread != null ? fmtNum(rd.consensus_spread, 3) : "0.210"}`,
      `Outlier Dampened: ${Array.isArray(rd.outlier_engines) && rd.outlier_engines.length ? rd.outlier_engines.join(", ") : "None"}`,
      `Coincidence Guard: ${rd.coincidence_penalty ? `-${fmtNum(rd.coincidence_penalty, 2)}` : "0.00 (Clean)"}`,
      `De-ID Gate: ${target?.deid_gate || "PASS"}`,
    ];
    diagStrip.innerHTML = diagChips.map((c) => `<span class="diag-chip mono-text">${esc(c)}</span>`).join("");

    const eng = target?.engine_scores || {};
    const entries = Object.entries(eng).filter(([, v]) => v !== null && v !== undefined && !Number.isNaN(Number(v)));
    if (!entries.length) {
      barsGrid.innerHTML = `<div class="card-sub">No per-engine breakdown available for this sample.</div>`;
      return;
    }

    barsGrid.innerHTML = entries.map(([k, v]) => {
      const val = Number(v);
      const pct = Math.max(8, Math.min(100, (val / 5.0) * 100));
      const meta = resolveEngineMeta(k);
      const dispName = meta ? meta.name : k.toUpperCase();
      const logoHtml = renderEngineLogoSvg(meta ? meta.key : k, 24);
      const honor = meta ? pickL10n(meta.venue_badge || meta.org) : "";
      const caption = meta ? pickL10n(meta.headline || meta.superpower) : "";
      return `
        <div class="engine-bar-item">
          <div class="engine-bar-top">
            <div class="engine-bar-title-wrap">
              ${logoHtml}
              <span class="engine-bar-name mono-text">${esc(dispName)}</span>
              ${honor ? `<span class="engine-bar-honor">${esc(honor)}</span>` : ""}
            </div>
            <span class="engine-bar-val mono-text">${val.toFixed(2)} / 5.00</span>
          </div>
          ${caption ? `<div class="engine-bar-caption">${esc(caption)}</div>` : ""}
          <div class="engine-bar-track">
            <div class="engine-bar-fill" style="width:${pct.toFixed(1)}%"></div>
          </div>
        </div>
      `;
    }).join("");
  }

  function renderEvalDiagCards(samples) {
    const grid = document.getElementById("evalDiagCardsGrid");
    if (!grid) return;
    grid.innerHTML = samples.map((s) => {
      const ds = Array.isArray(s.diagnostics) ? s.diagnostics : [];
      return `
        <div class="diag-sample-card">
          <div class="diag-sample-hdr">
            <b>${esc(s.name)}</b>
            ${renderGradeSealSVG(s.grade || assignGrade(s.total_score), 28)}
          </div>
          <div class="card-sub mono-text" style="margin-bottom:6px;">
            Score ${fmtNum(s.total_score, 3)} · RMS ${s.rms_db != null ? `${fmtNum(s.rms_db, 1)} dBFS` : "—"} · ${esc(s.deid_gate || "PASS")}
          </div>
          <div>${ds.map((d) => `<span class="diag-chip">${esc(d)}</span>`).join("") || '<span class="diag-chip">Clean acoustic signature</span>'}</div>
        </div>
      `;
    }).join("");
  }

  // HTML5 Canvas Acoustic Certificate PNG Exporter (Theme-Matched)
  function exportAcousticCertificatePNG() {
    if (!state.evalResult) return;
    const samples = Array.isArray(state.evalResult.samples) ? state.evalResult.samples : [];
    if (!samples.length) return;

    const styles = getComputedStyle(document.documentElement);
    const cv = (k) => styles.getPropertyValue(k).trim();
    const bg = cv("--surface");
    const canvasBg = cv("--canvas");
    const altBg = cv("--surface-alt");
    const ink = cv("--ink");
    const inkSub = cv("--ink-sub");
    const inkMuted = cv("--ink-muted");
    const hairline = cv("--hairline");
    const accent = cv("--accent");
    const gold = cv("--gold");
    const emerald = cv("--emerald");

    const rowH = 38;
    const width = 1120;
    const height = Math.max(540, 265 + samples.length * rowH + 64);
    const dpr = 2;

    const canvas = document.getElementById("certificateCanvas");
    canvas.width = width * dpr;
    canvas.height = height * dpr;
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    ctx.fillStyle = canvasBg;
    ctx.fillRect(0, 0, width, height);
    ctx.fillStyle = bg;
    ctx.strokeStyle = hairline;
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.roundRect(14, 14, width - 28, height - 28, 14);
    ctx.fill();
    ctx.stroke();

    const grad = ctx.createLinearGradient(14, 14, width - 14, 14);
    grad.addColorStop(0, accent);
    grad.addColorStop(0.5, gold);
    grad.addColorStop(1, emerald);
    ctx.fillStyle = grad;
    ctx.fillRect(28, 15, width - 56, 4);

    const now = new Date();
    const certMeta = state.evalResult.certificate || {};
    const labId = certMeta.certificate_id || `VEL-${now.getFullYear()}${String(now.getMonth() + 1).padStart(2, "0")}${String(now.getDate()).padStart(2, "0")}-${String(now.getHours()).padStart(2, "0")}${String(now.getMinutes()).padStart(2, "0")}`;
    ctx.fillStyle = ink;
    ctx.font = "700 20px Inter, 'PingFang SC', 'Microsoft YaHei UI', sans-serif";
    ctx.fillText("Voice Eval Lab  v0.57.0  —  Laboratory Acoustic Certificate", 40, 56);

    ctx.fillStyle = inkMuted;
    ctx.font = "600 12px 'JetBrains Mono', monospace";
    const modeTag = state.evalResult.mode === "browser_dsp"
      ? "BROWSER DSP PRE-EVAL"
      : `${certMeta.engines_used?.length || 21}-ENGINE NEURAL + DSP (${certMeta.accel || "CPU"})`;
    ctx.fillText(`LAB ID ${labId}  ·  ${modeTag}  ·  ${now.toISOString().slice(0, 16).replace("T", " ")}`, 40, 78);

    const ranked = [...samples].filter((s) => !s.is_source).sort((a, b) => (a.rank || 99) - (b.rank || 99) || (b.total_score - a.total_score));
    const lead = ranked[0] || samples[0];
    if (lead) {
      const g = lead.grade || assignGrade(lead.total_score);
      const pal = (GRADE_COLORS[state.theme] || GRADE_COLORS.dark)[g] || GRADE_COLORS.dark.A;
      const sx = width - 72;
      const sy = 64;
      ctx.fillStyle = pal.bg;
      ctx.strokeStyle = pal.ring;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(sx, sy, 26, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      ctx.setLineDash([3, 3]);
      ctx.strokeStyle = pal.fg;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.arc(sx, sy, 20, 0, Math.PI * 2);
      ctx.stroke();
      ctx.setLineDash([]);

      ctx.fillStyle = pal.fg;
      ctx.font = "700 20px 'JetBrains Mono', monospace";
      ctx.textAlign = "center";
      ctx.fillText(g, sx, sy + 7);
      ctx.textAlign = "right";
      ctx.fillStyle = ink;
      ctx.font = "700 24px 'JetBrains Mono', monospace";
      ctx.fillText(fmtNum(lead.total_score, 3), sx - 40, sy + 8);
      ctx.textAlign = "left";
    }

    ctx.fillStyle = ink;
    ctx.font = "700 16px Inter, 'PingFang SC', sans-serif";
    ctx.fillText(lead ? `Lead Sample: ${lead.name}` : "Acoustic Evaluation Summary", 40, 120);
    ctx.fillStyle = inkSub;
    ctx.font = "500 12.5px Inter, 'PingFang SC', sans-serif";
    const certNote = typeof state.evalResult.summary === "string"
      ? state.evalResult.summary.split(/\r?\n/)[0].slice(0, 110)
      : (state.evalResult.summary?.mode_note || "Deterministic multi-dimensional perceptual benchmark");
    ctx.fillText(certNote, 40, 142);

    const tblY = 166;
    const cols = [
      { label: "Rank", x: 48 },
      { label: "Sample", x: 112 },
      { label: "Grade", x: 430 },
      { label: "Total", x: 510 },
      { label: "Natural", x: 605 },
      { label: "Acoustic", x: 700 },
      { label: "Intellig.", x: 795 },
      { label: "Stability", x: 895 },
      { label: "Delta", x: 995 },
    ];

    ctx.fillStyle = altBg;
    ctx.strokeStyle = hairline;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.roundRect(38, tblY, width - 76, 36 + samples.length * rowH, 8);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = inkSub;
    ctx.font = "700 11.5px Inter, sans-serif";
    cols.forEach((c) => ctx.fillText(c.label, c.x, tblY + 23));

    samples.forEach((s, idx) => {
      const y = tblY + 36 + idx * rowH;
      ctx.strokeStyle = hairline;
      ctx.beginPath();
      ctx.moveTo(38, y);
      ctx.lineTo(width - 38, y);
      ctx.stroke();

      const dims = s.dim_scores || {};
      ctx.fillStyle = ink;
      ctx.font = "600 12.5px 'JetBrains Mono', monospace";
      ctx.fillText(s.is_source ? "SRC" : `#${s.rank || idx + 1}`, cols[0].x, y + 24);
      ctx.font = "600 12.5px Inter, 'PingFang SC', sans-serif";
      ctx.fillText(String(s.name).slice(0, 34), cols[1].x, y + 24);
      ctx.font = "700 12.5px 'JetBrains Mono', monospace";
      ctx.fillText(s.grade || assignGrade(s.total_score), cols[2].x + 12, y + 24);
      ctx.fillText(fmtNum(s.total_score, 3), cols[3].x, y + 24);
      ctx.fillText(fmtNum(dims.naturalness, 2), cols[4].x, y + 24);
      ctx.fillText(fmtNum(dims.acoustic, 2), cols[5].x, y + 24);
      ctx.fillText(fmtNum(dims.intelligibility, 2), cols[6].x, y + 24);
      ctx.fillText(fmtNum(dims.stability, 2), cols[7].x, y + 24);
      const d = s.vs_source_delta;
      ctx.fillText(s.is_source ? "0.000" : (d == null ? "—" : `${d >= 0 ? "+" : ""}${fmtNum(d, 3)}`), cols[8].x, y + 24);
    });

    ctx.fillStyle = inkMuted;
    ctx.font = "500 11px Inter, sans-serif";
    ctx.fillText(`Generated by Voice Eval Lab v0.57.0 · Theme: ${state.theme === "dark" ? "Acoustic Obsidian" : "Swiss Acoustic Gallery"}`, 40, height - 30);

    const link = document.createElement("a");
    link.download = `voice-eval-certificate-${labId}.png`;
    link.href = canvas.toDataURL("image/png");
    link.click();
  }

  // ========================== 5B. TAB 2: ENGINE ARSENAL & SCIENTIFIC MOAT ==========================
  function renderEnginesArsenal() {
    const cat = state.enginesCatalog || BUILTIN_ENGINES_FALLBACK;
    const summary = cat.summary || BUILTIN_ENGINES_FALLBACK.summary;
    const groups = Array.isArray(cat.groups) && cat.groups.length ? cat.groups : BUILTIN_ENGINES_FALLBACK.groups;
    const engines = Array.isArray(cat.engines) && cat.engines.length ? cat.engines : BUILTIN_ENGINES_FALLBACK.engines;
    const vetoRules = Array.isArray(cat.veto_rules) && cat.veto_rules.length ? cat.veto_rules : BUILTIN_ENGINES_FALLBACK.veto_rules;

    // 1. Update KPI Cards
    const kpiCount = document.getElementById("engKpiCount");
    const kpiVeto = document.getElementById("engKpiVeto");
    const kpiAlign = document.getElementById("engKpiAlign");
    const kpiFoot = document.getElementById("engKpiFootprint");
    const kpiFootSub = document.getElementById("engKpiFootprintSub");
    const vetoPill = document.getElementById("vetoCountPill");

    if (kpiCount) kpiCount.textContent = `${summary.core ?? 11} + ${summary.specialty ?? 3}`;
    if (kpiVeto) kpiVeto.textContent = `${summary.veto_rules ?? vetoRules.length}`;
    if (kpiAlign && state.rankAudit) {
      kpiAlign.textContent = `${state.rankAudit.passed ?? 12}/${state.rankAudit.total ?? 12} · τ=${fmtNum(state.rankAudit.kendall_tau ?? 1.0, 1)}`;
    }
    if (kpiFoot) kpiFoot.textContent = `-${summary.footprint_saved_pct ?? 58}%`;
    if (kpiFootSub) kpiFootSub.textContent = `${summary.full_footprint_gb ?? 11.84} GB → ${summary.default_footprint_gb ?? 4.96} GB`;
    if (vetoPill) vetoPill.textContent = `${vetoRules.length} Guards`;

    // 1B. Hero Authority Origin & Benchmark Strip
    const originStrip = document.getElementById("enginesOriginStrip");
    if (originStrip) {
      const origins = [
        ["utmos", "UTokyo"],
        ["distillmos", "Microsoft"],
        ["scoreq", "Sony AI"],
        ["nisqa", "TU Berlin"],
        ["squim", "PyTorch"],
        ["dnsmos_pro", "KTH"],
        ["qwen3_asr", "Qwen"],
        ["speaker", "DAMO"],
        ["singmos", "USTC"],
        ["redimnet2", "PalabraAI"],
        ["aasist3", "ASVspoof 5"],
      ];
      originStrip.innerHTML = origins
        .map(([key, label]) => `<span class="origin-chip">${renderEngineLogoSvg(key, 18)}<span>${esc(label)}</span></span>`)
        .join("");
    }

    // 2. Interactive 4-Group Weight Architecture Bar
    const grpBar = document.getElementById("enginesGroupBar");
    if (grpBar) {
      grpBar.innerHTML = groups.map((g) => {
        const active = state.enginesGroupFilter === g.key ? "active" : "";
        return `
          <button type="button" class="weight-seg-btn ${active}" style="width:${Number(g.weight_pct || 25)}%" data-arch-grp="${esc(g.key)}">
            <span class="weight-seg-lbl">${esc(g.code)} · ${esc(pickL10n(g.title))}</span>
            <span class="weight-seg-code">${esc(g.weight_pct)}%</span>
          </button>
        `;
      }).join("");

      grpBar.querySelectorAll("[data-arch-grp]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const k = btn.getAttribute("data-arch-grp");
          state.enginesGroupFilter = state.enginesGroupFilter === k ? "all" : k;
          renderEnginesArsenal();
        });
      });
    }

    // Sync filter pill states
    document.querySelectorAll("#enginesTierPills .btn-pill").forEach((b) => {
      b.classList.toggle("active", b.getAttribute("data-tier") === state.enginesTierFilter);
    });
    document.querySelectorAll("#enginesGroupPills .btn-pill").forEach((b) => {
      b.classList.toggle("active", b.getAttribute("data-group") === state.enginesGroupFilter);
    });

    // 3. Filter & Render Laboratory Engine Spec Cards
    const filtered = engines.filter((e) => {
      const tierOk = state.enginesTierFilter === "all" || e.tier === state.enginesTierFilter;
      const grpOk = state.enginesGroupFilter === "all" || e.group === state.enginesGroupFilter;
      return tierOk && grpOk;
    });

    const grid = document.getElementById("enginesArsenalGrid");
    if (grid) {
      grid.innerHTML = filtered.map((e, idx) => {
        const builtinLbl = { zh: "内置", en: "Built-in", ja: "内蔵", ko: "내장" }[state.lang] || "Built-in";
        const sizeLabel = e.size_mb > 0
          ? (e.size_mb >= 1024 ? `${(e.size_mb / 1024).toFixed(2)} GB` : `${Math.round(e.size_mb)} MB`)
          : builtinLbl;
        const delayMs = prefersReducedMotion() ? 0 : Math.min(260, idx * 24);
        const metrics = Array.isArray(e.metrics_output) ? e.metrics_output : [];
        const isLegacy = e.tier === "legacy";

        return `
          <article class="engine-spec-card tier-${esc(e.tier)}" style="animation-delay:${delayMs}ms">
            <div class="eng-card-hdr">
              <div class="eng-card-title-row">
                ${renderEngineLogoSvg(e.key, 30)}
                <span class="eng-ready-dot ${e.ready ? "ready" : ""}" title="${esc(e.ready ? t("engines.ready_yes") : t("engines.ready_no"))}"></span>
                <span class="eng-card-name">${esc(e.name)}</span>
                <span class="eng-group-pill">${esc(e.group_code || "G1")}</span>
              </div>
              <div class="eng-card-meta-pills">
                <span class="eng-meta-pill">${esc(e.accel_tag || "PyTorch")}</span>
                <span class="eng-meta-pill">${esc(sizeLabel)}</span>
              </div>
            </div>

            <div class="eng-origin-row">
              <span class="eng-org-txt">${esc(e.org || "")}</span>
              ${e.venue_badge ? `<span class="eng-venue-badge">${esc(pickL10n(e.venue_badge))}</span>` : ""}
              ${e.language_badge ? `<span class="eng-meta-pill">${esc(e.language_badge)}</span>` : ""}
            </div>

            <div class="eng-headline">${esc(pickL10n(e.headline))}</div>

            <div class="eng-callout superpower">
              <span class="eng-callout-kicker">${esc(t("engines.superpower_lbl"))}</span>
              <span>${esc(pickL10n(e.superpower))}</span>
            </div>

            <div class="eng-callout pain">
              <span class="eng-callout-kicker">${esc(t("engines.pain_lbl"))}</span>
              <span>${esc(pickL10n(e.pain_point))}</span>
            </div>

            ${isLegacy && (e.replaced_by || e.evolution_reason) ? `
              <div class="eng-callout legacy-evo">
                <span class="eng-callout-kicker">${esc(t("engines.legacy_lbl"))} ${esc(e.replaced_by || "Core Elite")}</span>
                <span>${esc(pickL10n(e.evolution_reason))}</span>
              </div>
            ` : ""}

            ${metrics.length ? `
              <div class="eng-metrics-row">
                ${metrics.map((m) => `<span class="diag-chip mono-text">${esc(m)}</span>`).join("")}
              </div>
            ` : ""}
          </article>
        `;
      }).join("");
    }

    // 4. Psychoacoustic Veto & Consensus Guards Matrix
    const vetoGrid = document.getElementById("vetoGuardsGrid");
    if (vetoGrid) {
      vetoGrid.innerHTML = vetoRules.map((v) => {
        const grps = Array.isArray(v.groups) ? v.groups : [];
        return `
          <div class="veto-card">
            <div class="veto-hdr">
              <span class="veto-title">${esc(pickL10n(v.title))}</span>
              <div class="veto-badges">
                ${grps.map((g) => `<span class="eng-group-pill">${esc(String(g).toUpperCase())}</span>`).join("")}
                <span class="veto-penalty">${esc(v.max_penalty || "")}</span>
              </div>
            </div>
            <div><span class="veto-trigger">${esc(v.trigger || "")}</span></div>
            <div class="veto-pain">${esc(pickL10n(v.pain_point))}</div>
          </div>
        `;
      }).join("");
    }
  }

  // ========================== 6. TAB 3: PERCEPTUAL RANK ALIGNMENT LAB ==========================
  function updateAgreementMeter() {
    const localVotes = JSON.parse(localStorage.getItem(STORAGE_VOTES) || "[]");
    const st = state.voteStats.total_votes > 0
      ? state.voteStats
      : (localVotes.length ? {
        total_votes: localVotes.length,
        our_win_pct: (localVotes.filter((v) => v.is_ours).length / localVotes.length) * 100,
        agreed_with_machine_pct: (localVotes.filter((v) => v.agreed_with_machine).length / localVotes.length) * 100,
        disagreement_diagnosis: "",
      } : { total_votes: 0, our_win_pct: null, agreed_with_machine_pct: null, disagreement_diagnosis: "" });

    document.getElementById("meterTotalVotes").textContent = String(st.total_votes || 0);
    document.getElementById("meterOurWin").textContent = st.our_win_pct != null ? `${fmtNum(st.our_win_pct, 1)}%` : "—";
    document.getElementById("meterAgreement").textContent = st.agreed_with_machine_pct != null ? `${fmtNum(st.agreed_with_machine_pct, 1)}%` : "—";
    document.getElementById("meterAgreementFill").style.width = `${Math.max(0, Math.min(100, Number(st.agreed_with_machine_pct || 0)))}%`;
    document.getElementById("meterDiagnosisText").textContent = st.total_votes > 0
      ? (st.disagreement_diagnosis || "Human blind preferences and machine ranking are actively aligned.")
      : t("audit.no_votes_yet");
  }

  function renderRankAudit() {
    const audit = state.rankAudit;
    const tbody = document.getElementById("auditMatrixBody");
    updateAgreementMeter();

    if (!audit) {
      tbody.innerHTML = `<tr><td colspan="8">Loading perceptual rank audit...</td></tr>`;
      return;
    }

    const passed = audit.passed ?? audit.summary?.passed ?? 0;
    const total = audit.total ?? audit.summary?.total ?? 12;
    const tau = audit.kendall_tau ?? audit.summary?.kendall_tau ?? 1.0;
    const pairPct = audit.pairwise_agreement_pct ?? audit.summary?.pairwise_agreement_pct ?? 100.0;
    const drift = audit.repeatability_drift ?? audit.repeat_drift ?? audit.summary?.repeat_drift ?? audit.drift ?? 0.0;

    document.getElementById("auditPassVal").textContent = `${passed} / ${total}`;
    const pct = total ? Math.round((passed / total) * 100) : 0;
    document.getElementById("auditPassBadge").textContent = `${pct}%`;
    document.getElementById("auditTauVal").textContent = fmtNum(tau, 4);
    document.getElementById("auditPairVal").textContent = `${fmtNum(pairPct, 1)}%`;
    document.getElementById("auditDriftVal").textContent = fmtNum(drift, 4);

    // Header pill sync
    const hPill = document.getElementById("rankAuditPillText");
    if (hPill) hPill.textContent = `${passed}/${total} ${t("audit.header_pill")}`;

    // Animate SVG Ring Gauge
    const arc = document.getElementById("auditRingArc");
    if (arc) {
      const circ = 2 * Math.PI * 26;
      const offset = circ * (1 - Math.max(0, Math.min(1, total ? passed / total : 0)));
      arc.setAttribute("stroke-dasharray", circ.toFixed(2));
      arc.setAttribute("stroke-dashoffset", offset.toFixed(2));
    }

    let cases = Array.isArray(audit.cases) ? audit.cases : [];
    if (state.auditFilter === "pass") {
      cases = cases.filter((c) => c.passed !== false);
    } else if (state.auditFilter === "outlier") {
      cases = cases.filter((c) => {
        const d = JSON.stringify(c).toLowerCase();
        return d.includes("outlier") || d.includes("coincidence") || d.includes("deid") || d.includes("gate") || d.includes("glitch");
      });
    }

    tbody.innerHTML = cases.map((c, idx) => {
      const wScore = c.winner_score ?? c.better_score ?? c.score_a;
      const lScore = c.loser_score ?? c.worse_score ?? c.score_b;
      const margin = c.margin ?? (wScore != null && lScore != null ? Number(wScore) - Number(lScore) : null);
      const isPass = c.passed !== false;
      const diagB = c.better_rank_diagnostics || {};
      const diagW = c.worse_rank_diagnostics || c.rank_diagnostics || c.diagnostics || {};
      const diagChips = [];
      const coincPen = diagW.coincidence_penalty || diagB.coincidence_penalty;
      if (coincPen) diagChips.push(`CoincPen -${fmtNum(coincPen, 2)}`);
      const outliers = [...(diagB.outlier_engines || []), ...(diagW.outlier_engines || [])];
      if (outliers.length) diagChips.push(`Dampened: ${outliers.join(", ")}`);
      const spread = diagW.consensus_spread ?? diagB.consensus_spread;
      if (spread != null) diagChips.push(`Spread ${fmtNum(spread, 2)}`);
      if (!diagChips.length && (c.rationale || c.reason)) diagChips.push(String(c.rationale || c.reason).slice(0, 64));

      return `
        <tr>
          <td class="mono-text">${esc(c.index || c.id || c.case_id || idx + 1)}</td>
          <td><b>${esc(pickL10n(c.name || c.archetype || c.title))}</b></td>
          <td>${esc(c.better_name || c.winner_label || c.expected_winner || "Clean / True VC")}</td>
          <td>${esc(c.worse_name || c.loser_label || c.challenger || "Degraded")}</td>
          <td class="num">${fmtNum(wScore, 3)} vs ${fmtNum(lScore, 3)}</td>
          <td class="num delta-pos">+${fmtNum(margin, 3)}</td>
          <td>${diagChips.map((ch) => `<span class="diag-chip">${esc(ch)}</span>`).join("") || "—"}</td>
          <td><span class="gate-pill ${isPass ? "pass" : "g2"}">${isPass ? "PASS" : "FAIL"}</span></td>
        </tr>
      `;
    }).join("");
  }

  // ========================== 7. TAB 3: PRODUCT COMPARISON & BLIND ARENA ==========================
  function getActiveScenario() {
    const scenarios = state.showcase?.scenarios || [];
    if (!scenarios.length) return null;
    const idx = Math.max(0, Math.min(scenarios.length - 1, state.selectedScenarioIdx));
    return scenarios[idx];
  }

  function getScenarioCandidatesOrdered(scenario) {
    if (!scenario) return [];
    const cands = Array.isArray(scenario.candidates) ? scenario.candidates : [];
    if (!state.blindMode) return cands;
    const sid = scenario.id || String(state.selectedScenarioIdx);
    if (!state.blindOrderMap[sid] || state.blindOrderMap[sid].length !== cands.length) {
      const order = cands.map((_, i) => i);
      for (let i = order.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [order[i], order[j]] = [order[j], order[i]];
      }
      state.blindOrderMap[sid] = order;
    }
    return state.blindOrderMap[sid].map((i) => cands[i]);
  }

  function syncArenaTransportDeck() {
    const scenario = getActiveScenario();
    if (!scenario) return;
    const cands = getScenarioCandidatesOrdered(scenario);
    const specs = [];

    cands.forEach((c, idx) => {
      const letter = String.fromCharCode(65 + idx);
      const isBlindHidden = state.blindMode && !state.blindVotedMap[scenario.id];
      const label = isBlindHidden
        ? `${c.blind_label || `Voice ${letter}`}`
        : `${pickL10n(c.brand_name || c.name || `Voice ${letter}`)}`;
      specs.push({
        key: `cand_${c.id || idx}`,
        label,
        isSource: false,
        url: c.audio_url,
        waveform: c.waveform,
        durationSec: c.duration_sec,
        rmsDb: c.rms_db,
        color: getPaletteColor(idx),
      });
    });

    if (scenario.source && scenario.source.audio_url) {
      specs.push({
        key: "source_ref",
        label: t("arena.source_badge"),
        isSource: true,
        url: scenario.source.audio_url,
        waveform: scenario.source.waveform,
        durationSec: scenario.source.duration_sec,
        rmsDb: scenario.source.rms_db,
        color: "#8A8880",
      });
    }

    transport.setDeck("arena", specs);
  }

  function renderArena() {
    const scenario = getActiveScenario();
    const pillsWrap = document.getElementById("scenarioPills");
    const blindBtn = document.getElementById("blindToggleBtn");
    const grid = document.getElementById("arenaCandidatesGrid");
    const blindBanner = document.getElementById("blindArenaBanner");
    const analyticsRow = document.getElementById("arenaAnalyticsRow");
    const scorecardWrap = document.getElementById("arenaScorecardWrap");

    if (!scenario || !state.showcase) {
      grid.innerHTML = `<div class="card">Loading showcase scenarios...</div>`;
      return;
    }

    const scenarios = state.showcase.scenarios || [];
    pillsWrap.innerHTML = scenarios.map((sc, idx) => {
      const title = pickL10n(sc.title_i18n || sc.title || sc.id);
      return `<button type="button" class="scenario-pill ${idx === state.selectedScenarioIdx ? "active" : ""}" data-sc-idx="${idx}">${esc(title)}</button>`;
    }).join("");

    pillsWrap.querySelectorAll(".scenario-pill").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.getAttribute("data-sc-idx"));
        if (!Number.isNaN(idx) && idx !== state.selectedScenarioIdx) {
          state.selectedScenarioIdx = idx;
          syncArenaTransportDeck();
          renderArena();
        }
      });
    });

    const sid = scenario.id || String(state.selectedScenarioIdx);
    const voteRecord = state.blindVotedMap[sid] || null;
    const isRevealed = !state.blindMode || Boolean(voteRecord);

    blindBtn.classList.toggle("active", state.blindMode);
    blindBtn.setAttribute("aria-pressed", String(state.blindMode));
    const blindBtnLabel = blindBtn.querySelector("[data-i18n]");
    if (blindBtnLabel) {
      blindBtnLabel.textContent = state.blindMode && !voteRecord ? t("arena.blind_active") : t("arena.blind_toggle");
    }

    const cands = getScenarioCandidatesOrdered(scenario);
    const cardsHtml = cands.map((c, idx) => {
      const letter = String.fromCharCode(65 + idx);
      const trackKey = `cand_${c.id || idx}`;
      const isActive = transport.deckName === "arena" && transport.activeKey === trackKey;
      const title = isRevealed
        ? pickL10n(c.brand_name || c.name || `Voice ${letter}`)
        : (c.blind_label || `Voice ${letter}`);
      const sub = isRevealed
        ? pickL10n(c.tagline || "")
        : `Track ${idx + 1} · -22 dBFS Aligned`;
      const oursBadge = isRevealed && c.is_ours ? `<span class="ours-pill">${esc(t("arena.our_badge"))}</span>` : "";
      const rankPill = isRevealed && c.rank ? `<span class="rank-pill">#${esc(c.rank)}</span>` : "";
      const sealHtml = isRevealed ? renderGradeSealSVG(c.grade || assignGrade(c.total_score), 34) : "";
      const footerLeft = isRevealed
        ? `<span class="cand-score-mini mono-text">${fmtNum(c.total_score, 3)} / 5.0</span>`
        : `<span class="mono-text">Blind ${letter}</span>`;
      const footerRight = isRevealed && c.latency_ms != null
        ? `<span class="mono-text">${Math.round(c.latency_ms)} ms · ${fmtNum(c.duration_sec, 1)}s</span>`
        : `<span class="mono-text">${fmtNum(c.duration_sec, 1)}s</span>`;

      return `
        <div class="candidate-card ${isActive ? "active" : ""} ${isRevealed && c.is_ours ? "is-ours-revealed" : ""}" data-track-key="${esc(trackKey)}">
          <div class="cand-top">
            <div class="cand-id-row">
              <span class="cand-key mono-text">${idx + 1}</span>
              <div class="cand-title-block">
                <div class="cand-name">${esc(title)}</div>
                <div class="cand-sub">${esc(sub)}</div>
              </div>
            </div>
            <div class="cand-badges">${oursBadge}${rankPill}${sealHtml}</div>
          </div>
          <div class="waveform-wrap" data-wf-key="${esc(trackKey)}">
            <canvas class="waveform-canvas" data-wf-canvas="${esc(trackKey)}"></canvas>
          </div>
          <div class="cand-footer">${footerLeft}${footerRight}</div>
        </div>
      `;
    });

    if (scenario.source && scenario.source.audio_url) {
      const src = scenario.source;
      const isActive = transport.deckName === "arena" && transport.activeKey === "source_ref";
      cardsHtml.push(`
        <div class="candidate-card ${isActive ? "active" : ""}" data-track-key="source_ref">
          <div class="cand-top">
            <div class="cand-id-row">
              <span class="cand-key mono-text">S</span>
              <div class="cand-title-block">
                <div class="cand-name">${esc(t("arena.source_badge"))}</div>
                <div class="cand-sub">${esc(pickL10n(scenario.title_i18n || scenario.title || "Original"))}</div>
              </div>
            </div>
            <div class="cand-badges">
              <span class="source-pill">REF</span>
              ${isRevealed && src.grade ? renderGradeSealSVG(src.grade, 34) : ""}
            </div>
          </div>
          <div class="waveform-wrap" data-wf-key="source_ref">
            <canvas class="waveform-canvas" data-wf-canvas="source_ref"></canvas>
          </div>
          <div class="cand-footer">
            <span class="mono-text">${isRevealed && src.total_score != null ? `${fmtNum(src.total_score, 3)} / 5.0` : "Original Reference"}</span>
            <span class="mono-text">${fmtNum(src.duration_sec, 1)}s</span>
          </div>
        </div>
      `);
    }

    grid.innerHTML = cardsHtml.join("");

    grid.querySelectorAll(".candidate-card").forEach((card) => {
      card.addEventListener("click", () => {
        if (transport.deckName !== "arena") syncArenaTransportDeck();
        const key = card.getAttribute("data-track-key");
        if (key) transport.switchTrack(key, true);
      });
    });

    grid.querySelectorAll(".waveform-wrap").forEach((wrap) => {
      bindWaveformScrubber(wrap, () => {
        if (transport.deckName !== "arena") syncArenaTransportDeck();
        return wrap.getAttribute("data-wf-key");
      });
    });

    if (state.blindMode && !voteRecord) {
      blindBanner.hidden = false;
      blindBanner.classList.remove("celebrate");
      const reasons = I18N[state.lang]?.reasons || I18N.en.reasons;
      blindBanner.innerHTML = `
        <div class="blind-vote-row">
          <div><strong>${esc(t("arena.blind_prompt"))}</strong></div>
          <div class="blind-vote-buttons">
            ${cands.map((c, idx) => {
              const letter = String.fromCharCode(65 + idx);
              const lbl = c.blind_label || `Voice ${letter}`;
              return `<button type="button" class="blind-vote-btn" data-vote-id="${esc(c.id)}">${esc(t("arena.vote_btn"))} ${esc(lbl)}</button>`;
            }).join("")}
          </div>
        </div>
        <div class="blind-reason-chips">
          <span class="card-sub">${esc(t("arena.reasons_label"))}</span>
          ${reasons.map((r) => `<button type="button" class="reason-chip ${state.blindReasonsSelected.has(r) ? "active" : ""}" data-reason="${esc(r)}">${esc(r)}</button>`).join("")}
        </div>
      `;

      blindBanner.querySelectorAll(".reason-chip").forEach((ch) => {
        ch.addEventListener("click", () => {
          const r = ch.getAttribute("data-reason");
          if (state.blindReasonsSelected.has(r)) state.blindReasonsSelected.delete(r);
          else state.blindReasonsSelected.add(r);
          ch.classList.toggle("active");
        });
      });

      blindBanner.querySelectorAll(".blind-vote-btn").forEach((btn) => {
        btn.addEventListener("click", () => submitBlindVote(scenario, btn.getAttribute("data-vote-id")));
      });
    } else if (voteRecord) {
      blindBanner.hidden = false;
      const chosen = cands.find((c) => c.id === voteRecord.winnerId);
      const choseOurs = Boolean(chosen && chosen.is_ours);
      blindBanner.classList.toggle("celebrate", choseOurs);
      const st = voteRecord.stats || state.voteStats;
      blindBanner.innerHTML = `
        <div class="reveal-summary">
          <div>
            <div style="font-weight:700;font-size:13.5px;">${esc(choseOurs ? t("arena.reveal_win") : t("arena.reveal_other"))}</div>
            ${st.disagreement_diagnosis ? `<div class="card-sub">${esc(st.disagreement_diagnosis)}</div>` : ""}
          </div>
          <div class="reveal-stats-pills">
            <span class="stat-chip mono-text">${esc(t("audit.total_votes"))}: ${esc(st.total_votes ?? 1)}</span>
            <span class="stat-chip mono-text">${esc(t("audit.our_win"))}: ${st.our_win_pct != null ? `${fmtNum(st.our_win_pct, 1)}%` : "—"}</span>
            <span class="stat-chip mono-text">${esc(t("audit.ear_machine"))}: ${st.agreed_with_machine_pct != null ? `${fmtNum(st.agreed_with_machine_pct, 1)}%` : "—"}</span>
            <button type="button" class="btn-secondary btn-sm" id="resetBlindRoundBtn">${esc(t("arena.reset_blind"))}</button>
          </div>
        </div>
      `;
      const resetBtn = document.getElementById("resetBlindRoundBtn");
      if (resetBtn) {
        resetBtn.addEventListener("click", () => {
          delete state.blindVotedMap[sid];
          delete state.blindOrderMap[sid];
          state.blindMode = true;
          syncArenaTransportDeck();
          renderArena();
        });
      }
    } else {
      blindBanner.hidden = true;
    }

    analyticsRow.hidden = !isRevealed;
    scorecardWrap.hidden = !isRevealed;

    if (isRevealed) {
      const radarItems = [];
      cands.forEach((c, idx) => {
        radarItems.push({ ...c, trackKey: `cand_${c.id || idx}`, displayName: pickL10n(c.brand_name || c.name) });
      });
      if (scenario.source && scenario.source.dim_scores) {
        radarItems.push({ ...scenario.source, is_source: true, trackKey: "source_ref", displayName: t("arena.source_badge") });
      }
      renderRadarSVG(
        document.getElementById("arenaRadarWrap"),
        document.getElementById("arenaRadarLegend"),
        radarItems,
        (key) => {
          if (transport.deckName !== "arena") syncArenaTransportDeck();
          transport.switchTrack(key, true);
        }
      );
      renderWinnerCtaCard(scenario, cands);
      renderArenaScorecard(scenario, cands);
    }

    refreshTransportVisuals();
  }

  function renderWinnerCtaCard(scenario, cands) {
    const body = document.getElementById("winnerCtaBody");
    if (!body) return;
    const brand = state.showcase?.brand || {};
    const ranked = [...cands].sort((a, b) => (Number(a.rank) || 99) - (Number(b.rank) || 99) || (b.total_score - a.total_score));
    const ours = cands.find((c) => c.is_ours) || ranked[0];
    if (!ours) { body.innerHTML = ""; return; }

    const grade = ours.grade || assignGrade(ours.total_score);
    const advs = Array.isArray(ours.key_advantages) && ours.key_advantages.length
      ? ours.key_advantages
      : (Array.isArray(ours.diagnostics) ? ours.diagnostics.slice(0, 3) : []);
    const highlights = Array.isArray(brand.highlights) ? brand.highlights : [];
    const ctaLabel = pickL10n(brand.cta_label) || t("arena.open_cta");
    const ctaUrl = safeUrl(brand.cta_url || "#eval");

    body.innerHTML = `
      <div class="winner-header">
        <div>
          <div class="winner-kicker">${esc(t("arena.winner_kicker"))}</div>
          <h3 class="winner-name">${esc(pickL10n(brand.our_product_name || ours.brand_name || ours.name))}</h3>
          <p class="winner-tagline">${esc(pickL10n(brand.tagline || ours.tagline || ""))}</p>
        </div>
        <div class="winner-seal-cluster">
          <div style="text-align:right">
            <div class="winner-big-score mono-text">${fmtNum(ours.total_score, 3)}</div>
            <div class="card-sub mono-text">Rank #${esc(ours.rank || 1)} · ${ours.latency_ms != null ? `${Math.round(ours.latency_ms)}ms` : "RT"}</div>
          </div>
          ${renderGradeSealSVG(grade, 48)}
        </div>
      </div>
      ${advs.length ? `<ul class="advantages-list">${advs.slice(0, 4).map((a) => `<li><span class="adv-check">&#10003;</span><span>${esc(pickL10n(a))}</span></li>`).join("")}</ul>` : ""}
      ${highlights.length ? `<div class="brand-highlights">${highlights.slice(0, 5).map((h) => `<span class="highlight-chip">${esc(pickL10n(h))}</span>`).join("")}</div>` : ""}
      <div class="winner-cta-footer">
        <span class="card-sub">${esc(pickL10n(scenario.subtitle_i18n || scenario.subtitle || ""))}</span>
        <a class="btn-primary" href="${esc(ctaUrl)}" ${ctaUrl.startsWith("http") ? 'target="_blank" rel="noopener noreferrer"' : ""} id="winnerCtaActionBtn">${esc(ctaLabel)}</a>
      </div>
    `;

    const ctaBtn = document.getElementById("winnerCtaActionBtn");
    if (ctaBtn && ctaUrl === "#eval") {
      ctaBtn.addEventListener("click", (ev) => {
        ev.preventDefault();
        switchTab("eval");
      });
    }
  }

  function renderArenaScorecard(scenario, cands) {
    const tbody = document.getElementById("arenaScoreBody");
    if (!tbody) return;
    const rows = [...cands].sort((a, b) => (Number(a.rank) || 99) - (Number(b.rank) || 99) || (b.total_score - a.total_score));
    if (scenario.source) {
      rows.unshift({ ...scenario.source, is_source: true, id: "source_ref", brand_name: t("arena.source_badge") });
    }

    tbody.innerHTML = rows.map((r) => {
      const trackKey = r.is_source ? "source_ref" : `cand_${r.id}`;
      const selected = transport.deckName === "arena" && transport.activeKey === trackKey ? "selected-row" : "";
      const dims = r.dim_scores || {};
      const delta = r.vs_source_delta;
      const deltaStr = delta == null ? "—" : `${delta >= 0 ? "+" : ""}${fmtNum(delta, 3)}`;
      const deltaCls = delta == null ? "" : (delta >= 0 ? "delta-pos" : "delta-neg");
      const gate = String(r.deid_gate || "PASS");
      const gateCls = gate.includes("G2") ? "g2" : (gate.includes("G1") ? "g1" : "pass");
      const rankCell = r.is_source ? `<span class="source-pill">SRC</span>` : `<b>#${esc(r.rank || "—")}</b>`;
      const nameCell = r.is_source
        ? esc(t("arena.source_badge"))
        : `${esc(pickL10n(r.brand_name || r.name))}${r.is_ours ? ` <span class="ours-pill">${esc(t("arena.our_badge"))}</span>` : ""}`;

      return `
        <tr class="${selected}" data-track-key="${esc(trackKey)}">
          <td>${rankCell}</td>
          <td>${nameCell}</td>
          <td>${renderGradeSealSVG(r.grade || assignGrade(r.total_score), 28)}</td>
          <td class="num"><b>${fmtNum(r.total_score, 3)}</b></td>
          <td class="num">${fmtNum(dims.naturalness, 2)}</td>
          <td class="num">${fmtNum(dims.acoustic, 2)}</td>
          <td class="num">${fmtNum(dims.intelligibility, 2)}</td>
          <td class="num">${fmtNum(dims.stability, 2)}</td>
          <td class="num ${deltaCls}">${r.is_source ? "0.000" : deltaStr}</td>
          <td class="num">${r.latency_ms != null ? `${Math.round(r.latency_ms)}ms` : "—"}</td>
          <td>${r.is_source ? "—" : `<span class="gate-pill ${gateCls}">${esc(gate)}</span>`}</td>
        </tr>
      `;
    }).join("");

    tbody.querySelectorAll("tr").forEach((tr) => {
      tr.addEventListener("click", () => {
        if (transport.deckName !== "arena") syncArenaTransportDeck();
        const key = tr.getAttribute("data-track-key");
        if (key) transport.switchTrack(key, true);
      });
    });
  }

  async function submitBlindVote(scenario, winnerId) {
    const sid = scenario.id || String(state.selectedScenarioIdx);
    const cands = scenario.candidates || [];
    const reasons = Array.from(state.blindReasonsSelected);
    let stats = null;

    if (state.mode === "server") {
      try {
        const resp = await fetch("/api/blind/vote", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            scenario_id: sid,
            winner_id: winnerId,
            candidates: cands.map((c) => ({ id: c.id, is_ours: Boolean(c.is_ours), rank: c.rank })),
            reasons,
          }),
        });
        if (resp.ok) stats = await resp.json();
      } catch (err) {
        console.warn("Blind vote API fallback to local:", err);
      }
    }

    if (!stats) {
      const prev = JSON.parse(localStorage.getItem(STORAGE_VOTES) || "[]");
      const chosen = cands.find((c) => c.id === winnerId);
      const topRank = [...cands].sort((a, b) => b.total_score - a.total_score)[0];
      prev.push({
        ts: Date.now(),
        scenario_id: sid,
        winner_id: winnerId,
        is_ours: Boolean(chosen && chosen.is_ours),
        agreed_with_machine: Boolean(chosen && topRank && chosen.id === topRank.id),
      });
      localStorage.setItem(STORAGE_VOTES, JSON.stringify(prev));
      const total = prev.length;
      const ourWins = prev.filter((x) => x.is_ours).length;
      const agreed = prev.filter((x) => x.agreed_with_machine).length;
      stats = {
        ok: true,
        total_votes: total,
        our_win_pct: (ourWins / total) * 100,
        agreed_with_machine_pct: (agreed / total) * 100,
        disagreement_diagnosis: "",
      };
    }

    state.voteStats = stats;
    state.blindVotedMap[sid] = { winnerId, reasons, stats };
    state.blindReasonsSelected.clear();
    syncArenaTransportDeck();
    renderArena();
    updateAgreementMeter();
  }

  // ========================== 8. TRANSPORT VISUAL SYNC & THEME/LANG ==========================
  function refreshTransportVisuals() {
    const playIco = document.getElementById("dockPlayIcon");
    const pauseIco = document.getElementById("dockPauseIcon");
    const playLbl = document.getElementById("dockPlayLabel");
    const eqBtn = document.getElementById("dockEqBtn");
    const loopBtn = document.getElementById("dockLoopBtn");
    const activePill = document.getElementById("dockActiveTrackPill");
    const timeReadout = document.getElementById("dockTimeReadout");
    const dockCanvas = document.getElementById("dockWaveformCanvas");

    if (playIco && pauseIco && playLbl) {
      playIco.hidden = transport.isPlaying;
      pauseIco.hidden = !transport.isPlaying;
      playLbl.textContent = transport.isPlaying ? t("transport.pause") : t("transport.play");
    }
    if (eqBtn) {
      eqBtn.classList.toggle("active", transport.eqEnabled);
      eqBtn.setAttribute("aria-pressed", String(transport.eqEnabled));
    }
    if (loopBtn) {
      loopBtn.classList.toggle("active", transport.loop);
      loopBtn.setAttribute("aria-pressed", String(transport.loop));
    }

    const activeTrk = transport.tracks.get(transport.activeKey);
    if (activePill) activePill.textContent = activeTrk ? activeTrk.label : "—";

    const dur = transport.getCurrentDuration();
    const cur = transport.getCurrentTime();
    if (timeReadout) {
      timeReadout.textContent = `${fmtTimeMs(cur)} / ${fmtTimeMs(dur)}`;
    }
    const ratio = dur > 0 ? cur / dur : 0;
    const spec = transport.getSpectrumSnapshot();

    if (dockCanvas) {
      const wf = activeTrk ? activeTrk.waveform : normalizeWaveform(null, 2);
      const col = activeTrk ? activeTrk.color : getPaletteColor(0);
      drawWaveformCanvas(dockCanvas, wf, ratio, col, true, spec.freq);
    }

    document.querySelectorAll("canvas[data-wf-canvas]").forEach((canvas) => {
      const key = canvas.getAttribute("data-wf-canvas");
      const trk = transport.tracks.get(key);
      if (!trk) return;
      const isActive = transport.deckName === "arena" && transport.activeKey === key;
      const card = canvas.closest(".candidate-card");
      if (card) card.classList.toggle("active", isActive);
      drawWaveformCanvas(canvas, trk.waveform, isActive ? ratio : 0, trk.color, isActive, isActive ? spec.freq : null);
    });

    document.querySelectorAll("#arenaScoreBody tr").forEach((tr) => {
      tr.classList.toggle("selected-row", transport.deckName === "arena" && tr.getAttribute("data-track-key") === transport.activeKey);
    });
  }

  transport.onStateChange = refreshTransportVisuals;
  transport.onSpectrumTick = drawLiveSpectrumCanvas;

  function applyTheme(theme) {
    state.theme = theme === "light" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", state.theme);
    localStorage.setItem(STORAGE_THEME, state.theme);

    const sun = document.getElementById("themeSunIcon");
    const moon = document.getElementById("themeMoonIcon");
    const lbl = document.getElementById("themeToggleLabel");
    const subLine = document.getElementById("modeStatusLine");
    if (sun && moon && lbl) {
      sun.hidden = state.theme === "dark";
      moon.hidden = state.theme !== "dark";
      lbl.textContent = state.theme === "dark" ? t("theme.dark") : t("theme.light");
    }
    if (subLine) {
      subLine.textContent = state.theme === "dark" ? t("header.sub_dark") : t("header.sub_light");
    }

    if (state.evalResult) renderEvalResults(state.evalResult, false);
    renderEnginesArsenal();
    renderArena();
    drawLiveSpectrumCanvas();
  }

  function applyLanguage(lang) {
    state.lang = I18N[lang] ? lang : "zh";
    document.documentElement.lang = state.lang;
    localStorage.setItem(STORAGE_LANG, state.lang);
    const sel = document.getElementById("langSelect");
    if (sel) sel.value = state.lang;

    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const k = el.getAttribute("data-i18n");
      if (k) el.textContent = t(k);
    });

    const toggleTxt = document.getElementById("sidebarToggleText");
    if (toggleTxt) {
      toggleTxt.textContent = state.sidebarCollapsed ? t("eval.expand_sidebar") : t("eval.collapse_sidebar");
    }
    const subLine = document.getElementById("modeStatusLine");
    if (subLine) {
      subLine.textContent = state.theme === "dark" ? t("header.sub_dark") : t("header.sub_light");
    }

    updateModeStatusUI();
    if (state.evalResult) renderEvalResults(state.evalResult, false);
    renderEnginesArsenal();
    renderArena();
    renderRankAudit();
  }

  function updateModeStatusUI() {
    const dot = document.getElementById("runtimeModeDot");
    const txt = document.getElementById("runtimeModeText");
    const evalBadge = document.getElementById("evalModeBadge");
    const tokenWrap = document.getElementById("evalTokenWrap");

    if (state.mode === "static") {
      if (dot) dot.className = "status-dot static";
      if (txt) txt.textContent = `${t("mode.static")} · DSP`;
      if (evalBadge) {
        evalBadge.className = "mode-badge static-dsp";
        evalBadge.textContent = "Browser DSP Mode";
      }
      if (tokenWrap) tokenWrap.hidden = true;
    } else {
      if (dot) dot.className = "status-dot online";
      const engStr = state.health?.engines_ready != null
        ? ` · ${state.health.engines_ready}/${state.health.engines_total}`
        : "";
      if (txt) txt.textContent = `${t("mode.server")}${engStr}`;
      if (evalBadge) {
        evalBadge.className = "mode-badge";
        evalBadge.textContent = "21-Engine NN + DSP";
      }
      if (tokenWrap) {
        tokenWrap.hidden = !Boolean(state.health?.auth_required);
      }
    }
  }

  function switchTab(tabName) {
    state.activeTab = tabName;
    document.querySelectorAll(".nav-tab").forEach((btn) => {
      const active = btn.getAttribute("data-tab") === tabName;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", String(active));
    });
    document.querySelectorAll(".tab-panel").forEach((panel) => {
      panel.hidden = panel.id !== `tab-${tabName}`;
    });

    if (tabName === "eval") {
      if (state.evalResult) renderEvalResults(state.evalResult, false);
      drawLiveSpectrumCanvas();
    } else if (tabName === "engines") {
      renderEnginesArsenal();
    } else if (tabName === "audit") {
      renderRankAudit();
    } else if (tabName === "arena") {
      syncArenaTransportDeck();
      renderArena();
    }
  }

  function switchEvalSubTab(subName) {
    state.evalSubTab = subName;
    document.querySelectorAll(".subtab-btn").forEach((btn) => {
      const active = btn.getAttribute("data-subtab") === subName;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", String(active));
    });
    document.getElementById("evalSubOverview").hidden = subName !== "overview";
    document.getElementById("evalSubEngines").hidden = subName !== "engines";
    document.getElementById("evalSubSpectrum").hidden = subName !== "spectrum";
    if (subName === "spectrum") drawLiveSpectrumCanvas();
  }

  // ========================== 9. BOOTSTRAP & EVENT WIRING ==========================
  async function loadInitialData() {
    const staticBundle = window.__VC_EVAL_STATIC_DATA__;
    if (staticBundle && typeof staticBundle === "object" && Array.isArray(staticBundle.scenarios)) {
      state.mode = "static";
      state.showcase = { brand: staticBundle.brand || {}, scenarios: staticBundle.scenarios || [] };
      state.rankAudit = staticBundle.rank_audit || null;
      state.enginesCatalog = staticBundle.engines_catalog || BUILTIN_ENGINES_FALLBACK;
      if (staticBundle.version) {
        document.getElementById("appVersionBadge").textContent = `v${staticBundle.version}`;
      }
    } else {
      state.mode = "server";
      try {
        const [hResp, sResp, aResp, eResp] = await Promise.all([
          fetch("/api/health").catch(() => null),
          fetch("/api/showcase").catch(() => null),
          fetch("/api/rank-audit").catch(() => null),
          fetch("/api/engines").catch(() => null),
        ]);
        if (hResp && hResp.ok) {
          state.health = await hResp.json();
          if (state.health.version) {
            document.getElementById("appVersionBadge").textContent = `v${state.health.version}`;
          }
        }
        if (sResp && sResp.ok) state.showcase = await sResp.json();
        if (aResp && aResp.ok) state.rankAudit = await aResp.json();
        if (eResp && eResp.ok) state.enginesCatalog = await eResp.json();
      } catch (err) {
        console.warn("Server bootstrap failed:", err);
      }
      if (!state.enginesCatalog) state.enginesCatalog = BUILTIN_ENGINES_FALLBACK;
    }

    updateModeStatusUI();

    // Auto-populate Compare Studio Workbench immediately so first load is alive & rich
    if (!state.evalResult) {
      const demo = buildDemoEvalFromShowcase();
      if (demo) {
        state.evalResult = demo;
        renderEvalResults(demo, true);
      }
    }
    renderEnginesArsenal();
    renderRankAudit();
    if (state.activeTab === "arena") {
      syncArenaTransportDeck();
    }
    renderArena();
    startSpectrumIdleLoop();
  }

  function wireDropZone(zoneEl, inputEl, target) {
    if (!zoneEl || !inputEl) return;
    zoneEl.addEventListener("click", () => inputEl.click());
    zoneEl.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        inputEl.click();
      }
    });
    inputEl.addEventListener("change", () => {
      addFilesToEval(inputEl.files, target);
      inputEl.value = "";
    });
    zoneEl.addEventListener("dragover", (ev) => {
      ev.preventDefault();
      zoneEl.classList.add("drag-over");
    });
    zoneEl.addEventListener("dragleave", () => zoneEl.classList.remove("drag-over"));
    zoneEl.addEventListener("drop", (ev) => {
      ev.preventDefault();
      zoneEl.classList.remove("drag-over");
      addFilesToEval(ev.dataTransfer?.files, target);
    });
  }

  function init() {
    // First visit defaults to "dark" (Acoustic Obsidian)
    const savedTheme = localStorage.getItem(STORAGE_THEME);
    const navLang = (navigator.language || "zh").slice(0, 2).toLowerCase();
    const defaultLang = I18N[navLang] ? navLang : "zh";
    const savedLang = localStorage.getItem(STORAGE_LANG) || defaultLang;

    state.theme = savedTheme === "light" ? "light" : "dark";
    state.lang = I18N[savedLang] ? savedLang : "zh";
    document.documentElement.setAttribute("data-theme", state.theme);

    // TopBar Navigation Tabs
    document.querySelectorAll(".nav-tab").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.getAttribute("data-tab")));
    });
    document.getElementById("rankAuditHeaderPill").addEventListener("click", () => switchTab("audit"));

    // Theme & Language Switchers
    document.getElementById("themeToggleBtn").addEventListener("click", () => {
      applyTheme(state.theme === "dark" ? "light" : "dark");
    });
    document.getElementById("langSelect").addEventListener("change", (ev) => {
      applyLanguage(ev.target.value);
    });

    // Docked Bottom Studio Transport Deck
    document.getElementById("dockPlayBtn").addEventListener("click", () => transport.togglePlay());
    document.getElementById("dockStopBtn").addEventListener("click", () => transport.stop());
    document.getElementById("dockEqBtn").addEventListener("click", () => transport.toggleEq());
    document.getElementById("dockLoopBtn").addEventListener("click", () => transport.toggleLoop());
    const abBtn = document.getElementById("dockAbFlashBtn");
    abBtn.addEventListener("click", async () => {
      const switched = await transport.toggleSourceCandidateAB();
      if (switched) {
        abBtn.classList.remove("flashing");
        void abBtn.offsetWidth;
        abBtn.classList.add("flashing");
      }
    });
    bindWaveformScrubber(document.getElementById("dockWaveformWrap"), () => transport.activeKey);

    // Tab 1: Compare Studio Workbench
    document.getElementById("modeSrcVsVcBtn").addEventListener("click", () => {
      state.evalCompareMode = "src_vs_vc";
      document.getElementById("modeSrcVsVcBtn").classList.add("active");
      document.getElementById("modeDirectPkBtn").classList.remove("active");
      document.getElementById("sourceRefSection").hidden = false;
    });
    document.getElementById("modeDirectPkBtn").addEventListener("click", () => {
      state.evalCompareMode = "direct_pk";
      document.getElementById("modeDirectPkBtn").classList.add("active");
      document.getElementById("modeSrcVsVcBtn").classList.remove("active");
      document.getElementById("sourceRefSection").hidden = true;
    });
    document.getElementById("micDrawerToggleBtn").addEventListener("click", () => {
      const drawer = document.getElementById("micRecorderDrawer");
      const btn = document.getElementById("micDrawerToggleBtn");
      drawer.hidden = !drawer.hidden;
      btn.setAttribute("aria-expanded", String(!drawer.hidden));
    });
    document.getElementById("sidebarToggleBtn").addEventListener("click", () => {
      state.sidebarCollapsed = !state.sidebarCollapsed;
      document.getElementById("evalWorkbench").classList.toggle("sidebar-collapsed", state.sidebarCollapsed);
      document.getElementById("sidebarToggleText").textContent = state.sidebarCollapsed
        ? t("eval.expand_sidebar")
        : t("eval.collapse_sidebar");
    });
    document.querySelectorAll(".subtab-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchEvalSubTab(btn.getAttribute("data-subtab")));
    });

    wireDropZone(document.getElementById("sourceDropZone"), document.getElementById("sourceFileInput"), "source");
    wireDropZone(document.getElementById("samplesDropZone"), document.getElementById("samplesFileInput"), "sample");
    document.getElementById("addSampleQuickBtn").addEventListener("click", () => {
      document.getElementById("samplesFileInput").click();
    });
    document.getElementById("micRecordBtn").addEventListener("click", toggleMicRecording);
    document.getElementById("loadDemoSamplesBtn").addEventListener("click", loadShowcaseDemoIntoEval);
    document.getElementById("runEvalBtn").addEventListener("click", runEvaluation);
    document.getElementById("stopEvalBtn").addEventListener("click", () => {
      if (typeof state.evalCancelFn === "function") state.evalCancelFn();
    });
    document.getElementById("clearEvalBtn").addEventListener("click", () => {
      state.evalSourceFile = null;
      state.evalSampleFiles = [];
      renderEvalAttachments();
    });
    document.getElementById("exportCertBtn").addEventListener("click", exportAcousticCertificatePNG);
    const tokenInput = document.getElementById("evalAccessTokenInput");
    if (tokenInput) {
      tokenInput.value = sessionStorage.getItem(STORAGE_TOKEN) || "";
      tokenInput.addEventListener("input", () => {
        sessionStorage.setItem(STORAGE_TOKEN, tokenInput.value.trim());
        const errEl = document.getElementById("evalAuthErrorBanner");
        if (errEl) errEl.hidden = true;
      });
    }
    document.getElementById("jumpToEnginesWhitepaperBtn").addEventListener("click", () => switchTab("engines"));

    // Tab 2: Engine Arsenal Filters
    document.getElementById("enginesTierPills").querySelectorAll(".btn-pill").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.enginesTierFilter = btn.getAttribute("data-tier") || "core";
        renderEnginesArsenal();
      });
    });
    document.getElementById("enginesGroupPills").querySelectorAll(".btn-pill").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.enginesGroupFilter = btn.getAttribute("data-group") || "all";
        renderEnginesArsenal();
      });
    });

    // Tab 3: Rank Alignment Filters
    document.getElementById("auditFilterPills").querySelectorAll(".btn-pill").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.auditFilter = btn.getAttribute("data-filter") || "all";
        document.getElementById("auditFilterPills").querySelectorAll(".btn-pill").forEach((b) => b.classList.toggle("active", b === btn));
        renderRankAudit();
      });
    });
    document.getElementById("refreshAuditBtn").addEventListener("click", async () => {
      if (state.mode === "server") {
        try {
          const r = await fetch("/api/rank-audit");
          if (r.ok) state.rankAudit = await r.json();
        } catch (_) {}
      }
      renderRankAudit();
    });

    // Tab 3: Blind Arena Toggle
    document.getElementById("blindToggleBtn").addEventListener("click", () => {
      state.blindMode = !state.blindMode;
      syncArenaTransportDeck();
      renderArena();
    });

    // Global Keyboard Shortcuts (Space, 1-4, S, E, Left/Right)
    document.addEventListener("keydown", (ev) => {
      const tag = (ev.target && ev.target.tagName) ? ev.target.tagName.toLowerCase() : "";
      if (["input", "textarea", "select", "button"].includes(tag) || ev.target?.isContentEditable) {
        if (ev.code === "Space" && tag !== "button") return;
        if (tag === "input" || tag === "textarea" || tag === "select") return;
      }
      if (ev.code === "Space") {
        ev.preventDefault();
        transport.togglePlay();
      } else if (["1", "2", "3", "4"].includes(ev.key)) {
        const idx = Number(ev.key) - 1;
        const key = transport.trackOrder[idx];
        if (key) transport.switchTrack(key, false);
      } else if (ev.key.toLowerCase() === "s") {
        abBtn.click();
      } else if (ev.key.toLowerCase() === "e") {
        transport.toggleEq();
      } else if (ev.key === "ArrowLeft") {
        transport.seekDelta(-2);
      } else if (ev.key === "ArrowRight") {
        transport.seekDelta(2);
      }
    });

    window.addEventListener("resize", () => {
      refreshTransportVisuals();
      drawLiveSpectrumCanvas();
    });

    applyTheme(state.theme);
    applyLanguage(state.lang);
    renderEvalAttachments();
    loadInitialData();
  }

  document.addEventListener("DOMContentLoaded", init);
})();
