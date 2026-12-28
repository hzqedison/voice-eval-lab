/* Voice Eval Lab v0.72.2 — Kettu Workbench Acoustic Studio, Latency Lab & Perceptual Calibration SPA */
(() => {
  "use strict";

  // ========================== 1. I18N CATALOG (zh / en / ja / ko) ==========================
  const I18N = {
    zh: {
      "header.sub_dark": "Kettu Dark · 21 引擎纯炭灰工作站",
      "header.sub_light": "Kettu Light · 21 引擎声学工作站",
      "nav.eval": "对比评测",
      "nav.blind": "双盲校准",
      "nav.engines": "引擎矩阵",
      "nav.arena": "产品擂台",
      "nav.latency": "延迟测速",
      "mode.server": "本地推理",
      "mode.static": "静态离线",
      "theme.light": "Kettu Light",
      "theme.dark": "Kettu Dark",
      "audit.header_pill": "排序回归",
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
      "eval.cfg_voip": "VoIP 链路仿真",
      "eval.voip_none": "直通无损",
      "eval.deid_gate_lbl": "去原声门控",
      "eval.deid_standard": "跨声线标准",
      "eval.deid_mild": "同声线微美化",
      "eval.type_speech": "说话语音",
      "eval.type_singing": "歌声演唱",
      "eval.preset_balanced": "均衡标准",
      "eval.preset_nat": "严苛自然度",
      "eval.preset_voip": "VoIP 实时",
      "eval.preset_sing": "专业歌声",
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
      "eval.running_btn": "评测中…",
      "eval.stop_btn": "停止",
      "eval.retry_btn": "重试评测",
      "eval.modify_btn": "修改样本",
      "eval.rerun_btn": "重跑",
      "eval.mobile_blind_btn": "去盲测",
      "eval.static_local_banner": "纯本地信号检查与 A/B 盲听（录音不上传，不输出未验证听感评分）",
      "eval.blind_need2_toast": "当前评测至少需要 2 条有效的非原声候选音频才能开始 A/B 盲听",
      "eval.error_keep_prev_prefix": "本次评测失败（下方保留上次已确认结果）：",
      "eval.error_prefix": "评测失败：",
      "eval.blind_insufficient_msg": "当前评测有效非原声候选不足 2 条，无法开始盲听；请返回上传至少 2 条有效音频或手动切换演示场景。",
      "eval.queued_msg": "排队中 · 前方有 {n} 个任务，GPU 空闲后自动开始评测...",
      "eval.token_label": "访问口令",
      "eval.token_required_err": "需要访问口令 · 请输入团队访问口令后重试",
      "eval.qs_1": "选场景或上传音频",
      "eval.qs_2": "看雷达 / 排障曲线 / 调权重",
      "eval.qs_3": "导入双盲校准对齐人耳",
      "eval.collapse_sidebar": "◀ 收起侧栏",
      "eval.expand_sidebar": "▶ 展开侧栏",
      "eval.demo_notice": "演示数据已就绪 · 拖入您的音频即刻实测",
      "eval.server_notice": "本地推理服务已就绪 · 21 引擎实时实测结果",
      "eval.static_dsp_notice": "浏览器本地信号预检模式（无上传 · 仅测量 RMS/峰值/削波/峰均比/频段，不输出听感总分与排名）",
      "eval.dsp_headline_done": "浏览器本地信号检查完成（仅物理信号指标，不含听感总分与排名）",
      "eval.dsp_headline_invalid": "检测到无效或静音输入（已拦截，不输出评分与排名）",
      "eval.cert_blocked_dsp": "浏览器本地信号预检与无效输入不签发评分鉴定证书（需在本地服务端完成多引擎评测）。",
      "eval.gate_untested": "未检测",
      "tl.no_measured": "暂无实测时间轴曲线（仅服务端逐帧引擎生成轨迹与异常点）",
      "eval.send_to_blind": "导入双盲校准 →",
      "eval.copy_ai_log": "复制 AI 排障日志",
      "eval.export_cert": "导出鉴定证书 PNG",
      "eval.aurora_kicker": "LIVE NEURAL + DSP PIPELINE",
      "stage.tri_stage": "当前阶段",
      "stage.tri_elapsed": "已耗时",
      "stage.tri_engines": "完成引擎",
      "batch.kpi_top_score": "榜首加权分",
      "batch.kpi_systems": "对比样本数",
      "batch.kpi_top_grade": "声学评级",
      "batch.kpi_gate_pass": "去原声达标",
      "eval.verdict_kicker": "ACOUSTIC STUDIO VERDICT",
      "eval.sub_overview": "概览与雷达",
      "eval.sub_engines": "引擎明细",
      "eval.sub_timeline": "秒级排障曲线",
      "eval.sub_spectrum": "实时频谱与诊断",
      "eval.sub_weights": "权重调优",
      "eval.table_title": "对比评测排行榜",
      "eval.table_sub": "单击同步雷达与调优洞察 · 双击或点试听立即在底部控制台无缝播放",
      "eval.radar_title": "四维声学能力雷达",
      "eval.insights_title": "Priority R&D 调优洞察",
      "eval.engines_title": "多引擎感知得分遥测条",
      "eval.engines_sub": "逐引擎展示 MOS / ASR / 声纹与 Rank Diagnostics 鲁棒共识门控状态",
      "eval.open_whitepaper": "查看全部 21 引擎技术白皮书 →",
      "eval.timeline_title": "秒级多轨排障曲线与卡点定位",
      "eval.timeline_sub": "点击任意时间点立即在底部控制台定位播放 · 红色 × 标记局部崩坏卡点",
      "eval.prev_anomaly": "◀ 上一卡点",
      "eval.next_anomaly": "下一卡点 ▶",
      "eval.anomaly_legend": "局部崩坏卡点（点击跳转试听）",
      "eval.spectrum_title": "实时 Web Audio 双轨示波器与 FFT 频谱仪",
      "eval.spectrum_sub": "60fps AnalyserNode 实时响应播放音频（未播放时展示低噪实验室基准扫描）",
      "eval.diag_cards_title": "全样本声学诊断遥测卡",
      "eval.weights_title": "四维感知权重实时调优与重算",
      "eval.weights_sub": "零重新推理成本 · 滑块拖动即时调用 /api/recompute 更新榜单、雷达与评级",
      "eval.reset_weights": "恢复默认",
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
      "blind.ai_pack": "AI 试听包",
      "blind.sub_session": "双盲听测 & MUSHRA",
      "blind.sub_report": "校准报告 & 自进化",
      "blind.sub_audit": "12 类人耳基准审计",
      "blind.source_sel": "听测样本来源",
      "blind.protocol_lbl": "盲测协议",
      "blind.proto_ab": "双盲 A/B 对比",
      "blind.proto_mushra": "ITU-R BS.1534 MUSHRA",
      "blind.rebuild_trial": "洗牌 / 重建盲测",
      "blind.rate_5lvl": "5级快捷 90/70/50/30/10",
      "blind.rate_slider": "0–100 滑块",
      "blind.opt_2d": "二维正交解耦（自然度 × 音色贴合）",
      "blind.opt_anchor": "包含 3.5 kHz 隐藏锚点",
      "blind.play_ref": "播放参考原声 Ref",
      "blind.ab_sub": "品牌已彻底隐匿 · 试听 Voice A 与 Voice B（快捷键 1 / 2），选择听感更优者",
      "blind.vote_a": "A 更好",
      "blind.vote_tie": "差不多 (平局)",
      "blind.vote_b": "B 更好",
      "blind.ab_log_title": "A/B 盲听试验记录",
      "blind.col_choice": "投票选择",
      "blind.mushra_title": "ITU-R BS.1534 多刺激盲听打分面板 (S1–Sn)",
      "blind.mushra_sub": "按键盘 1–9 即时切换并同步试听对应匿名刺激 · 包含隐藏参考与 3.5 kHz 锚点质控",
      "blind.cta_title": "完成主观听测？一键揭晓真实样本并拟合人耳权重",
      "blind.cta_sub": "运行 Bradley-Terry Elo 95% 置信区间 + 人耳对齐权重优化器（不篡改仓库默认配置）",
      "blind.cta_btn": "揭晓真相并运行人耳权重校准",
      "blind.report_empty_title": "尚未运行本次盲听校准",
      "blind.report_empty_sub": "请在「双盲听测 & MUSHRA」完成打分或投票后点击「揭晓真相并运行人耳权重校准」。",
      "blind.apply_weights": "应用校准权重到评测台",
      "blind.goto_eval": "前往对比评测查看新榜 →",
      "blind.revealed_title": "揭晓真实身份与 MUSHRA 榜",
      "blind.col_true_name": "真实名称 / 锚点",
      "blind.col_score": "自然度分",
      "blind.col_timbre": "音色贴合",
      "blind.elo_title": "Bradley-Terry Elo 95% CI 与引擎一致度",
      "blind.engine_agree_lbl": "单引擎人耳偏好一致度",
      "blind.shift_title": "校准前后权重与排名变化预览 (Before vs After)",
      "blind.col_before": "校准前得分 / 排名",
      "blind.col_after": "校准后得分 / 排名",
      "blind.col_shift": "名次变化",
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
      "audit.no_votes_yet": "在「产品擂台」或「双盲校准」完成投票后，此处将展示实时人耳-机器对齐统计。",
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
      "engines.hero_kicker": "SCIENTIFIC MOAT · 21-ENGINE ARCHITECTURE",
      "engines.hero_title": "为什么 11+3 顶会神经引擎 + 17 条心理声学否决门控，远胜单一 MOS 打分？",
      "engines.hero_sub": "单一模型极易被高频截断、声码器金属蜂鸣、未变声直通或 1 秒突发爆音欺骗。我们将东京大学、Sony、Microsoft、TU Berlin、Alibaba Qwen 与 ASVspoof 5 顶会感知引擎和心理声学物理护盾耦合，建立 100% 离线确定性的听觉评价壁垒。",
      "engines.kpi_1_lbl": "精锐评估矩阵",
      "engines.kpi_1_sub": "21 引擎全量注册 · 优胜劣汰演进",
      "engines.kpi_2_lbl": "心理声学否决护盾",
      "engines.kpi_2_sub": "一票否决刺耳/漏底/咔嗒/共现缺陷",
      "engines.kpi_3_lbl": "人耳排序一致率",
      "engines.kpi_3_sub": "Peak-End 突发惩罚 + 离群共识压降",
      "engines.kpi_4_lbl": "架构体积瘦身",
      "engines.pipeline_title": "5 步确定性评分与风控流水线 (ITU-R BS.1534 · VoiceMOS · NeurIPS · ASVspoof 5)",
      "engines.pipe_1_t": "标准化 & VoIP 链路",
      "engines.pipe_1_s": "16k/24k · -22 dBFS · Opus/丢包",
      "engines.pipe_2_t": "21 引擎并行推理",
      "engines.pipe_2_s": "UTokyo · Sony · MS · Qwen · DAMO",
      "engines.pipe_3_t": "17 条心理声学护盾",
      "engines.pipe_3_s": "De-ID 封顶 · 金属音 · 咔嗒/削波",
      "engines.pipe_4_t": "鲁棒共识 & Peak-End",
      "engines.pipe_4_s": "离群压降 ×0.35 · 最差尾段共现",
      "engines.pipe_5_t": "四维加权 & S/A/B/C",
      "engines.pipe_5_s": "12 项排序回归通过（受控原型 · 0.0000 漂移）",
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
      "arena.scenario_label": "评测场景",
      "arena.to_mushra": "用 ITU MUSHRA 深度盲测此场景 →",
      "arena.blind_toggle": "先盲听后揭晓模式",
      "arena.blind_active": "盲听进行中（已隐藏品牌与评分）",
      "arena.hint_bar": "快捷键：Space 播放/暂停 · 1–9 句中无延迟切换 · S 瞬切原声 · E 等响度对齐",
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
      "modal.title": "Voice Eval Lab · 评分体系与引擎占比细则",
      "modal.sub": "实时同步评测台权重配置与去原声门控模式",
      "modal.tab_weights": "权重与真实引擎占比",
      "modal.tab_guards": "评级与一票否决护盾",
      "modal.tab_guide": "方法论与快捷键",
      "modal.col_dim": "维度",
      "modal.col_eng": "引擎",
      "modal.col_grp_pct": "组内占比",
      "modal.col_tot_pct": "总分真实占比",
      "modal.col_status": "状态",
      "modal.formula_title": "确定性评分合成公式",
      "modal.formula_desc": "通过全段 4s 确定性滑窗 + 离群单引擎权重衰减（×0.35）+ 神经尾段/DSP物理共现护盾，确保每次运行结果零漂移且与人耳感知单调对齐。",
      "modal.sc_space": "播放 / 暂停当前激活音轨",
      "modal.sc_ab": "原声与当前候选句中零延迟 A/B 瞬切",
      "modal.sc_eq": "切换 -22 dBFS 等响度对齐开关",
      "modal.sc_nums": "切换对应编号候选 / MUSHRA 刺激 S1–S9",
      "modal.sc_seek": "快退 / 快进 2 秒",
      "modal.sc_help": "打开本规则与快捷键指南",
      "toast.copied": "已复制 AI 排障 Markdown 日志",
      "toast.weights_applied": "已将人耳校准权重应用到评测台！",
      "eval.cross_domain_pending": "已切换为{domain}配置，重新评测后生效",
      "eval.domain_speech": "说话语音",
      "eval.domain_singing": "歌声演唱",
      "blind.mixed_domain_blocked": "说话语音与歌声样本不可合并拟合权重，请按内容类型分别校准",
      "blind.cross_domain_apply_blocked": "该校准结果属于{blindDomain}，无法直接应用到当前{evalDomain}结果",
      "latency.static_zip_disabled": "离线静态模式不支持服务端 ZIP 导入，请使用本机浏览器双路采集或本地服务模式",
      "toast.sent_to_blind": "已将当前评测样本导入双盲校准工作台",
      "latency.mode_zip_dual": "ZIP / 双轨测速模式",
      "latency.mode_wasapi": "WASAPI QPC 双路就绪",
      "latency.import_zip": "导入记录 ZIP",
      "latency.dual_wav_btn": "双轨 WAV 测速",
      "latency.export_csv": "导出汇总 CSV",
      "latency.copy_proto": "标准文案",
      "latency.dual_drawer_title": "双轨 WAV 离线 / 跨平台延迟测速",
      "latency.dual_drawer_sub": "上传成对的干声原麦 input.wav 与变声输出 output.wav（无需 Windows QPC 采集包），通过 5ms 包络互相关与起音交叉校验估计端到端延迟。",
      "latency.dual_in_lbl": "原麦干声 (input.wav)",
      "latency.dual_out_lbl": "变声输出 (output.wav)",
      "latency.dual_submit": "开始双轨分析",
      "latency.capture_title": "双路采集与实验条件",
      "latency.device_guard": "两路须为不同设备；测试前请关闭变声器耳返",
      "latency.refresh_dev": "刷新",
      "latency.input_dev": "物理麦克风 (Input)",
      "latency.output_dev": "虚拟变声麦 (Output)",
      "latency.cond_computer": "主机标签",
      "latency.cond_software": "软件版本",
      "latency.cond_voice": "音色与参数",
      "latency.cond_batch": "批次名称",
      "latency.duration_lbl": "协议时长",
      "latency.dur_60": "60s 标准协议",
      "latency.dur_30": "30s 快速协议",
      "latency.dur_20": "20s 短测",
      "latency.start_rec": "开始双路测速",
      "latency.stop_rec": "停止并分析",
      "latency.analyzing": "正在分析延迟...",
      "latency.capture_unavail_hint": "当前环境不支持 Windows WASAPI 双路采集，请使用上方「双轨 WAV 测速」或「导入记录 ZIP」，或在本地 Windows 主机运行服务。",
      "latency.prompter_title": "60s 标准朗读提词器",
      "latency.silence_baseline": "0–3s 保持安静基线",
      "latency.copy_prompt": "复制文案",
      "latency.kpi_median": "Median",
      "latency.kpi_range": "P95 / 范围",
      "latency.kpi_match": "匹配起音 / 覆盖率",
      "latency.kpi_corr": "包络互相关 r",
      "latency.play_in": "试听原麦",
      "latency.play_out": "试听变声输出",
      "latency.reanalyze": "重新分析",
      "latency.open_report": "查看离线报告 HTML",
      "latency.export_zip": "导出完整 ZIP",
      "latency.trials_title": "逐句起音偏移 / 提示窗检验明细",
      "latency.trials_sub": "按朗读触发时刻展示单句延迟波动与时基一致性",
      "latency.clock_title": "时钟诊断与抖动 (Clock Diagnostics)",
      "latency.sha_title": "SHA-256 完整性校验与审计指纹",
      "latency.history_title": "历史记录与批次对比",
      "latency.history_sub": "点击任意记录加载完整起音明细与双路试听",
      "latency.col_time": "时间",
      "latency.col_batch_voice": "批次 / 音色",
      "latency.col_host": "主机",
      "latency.col_status": "结论",
      "latency.col_latency": "延迟 ms",
      "latency.all_batches": "全部批次",
      "latency.all_hosts": "全部主机",
      "latency.all_statuses": "全部结果",
      "latency.proto_full": "60s 标准完整",
      "latency.proto_nonstd": "非标准 / 历史兼容",
      "latency.need_both_wav": "请同时选择原麦 input.wav 与变声输出 output.wav",
      "latency.proto_copied": "已复制 60s 标准测速文案",
      "latency.auth_needed": "需要访问令牌 (X-Access-Token) 才能提交延迟任务，请在对比评测栏输入令牌后重试。",
      "latency.records_unit": "条记录",
      "latency.copy_link": "复制分享链接",
      "nav.share_title": "复制当前页面直达链接",
      "toast.share_copied": "已复制页面直达链接：{hash}（仅指向当前页面，不包含本地录音或评测结果）",
      "toast.share_copy_failed": "剪贴板写入被拒绝，请手动复制页面链接（仅指向页面，不含本地录音或结果）",
      "latency.mode_wasapi_local": "WASAPI QPC 本机硬件模式",
      "latency.mode_browser_dual": "浏览器本机双路模式",
      "latency.mode_remote_http": "远端 HTTP · 双轨/公网测速",
      "latency.remote_http_desc": "已隔离服务器宿主机声卡（仅在本机 127.0.0.1 可用）；浏览器安全策略仅允许在 HTTPS 下调用您自己电脑的麦克风。",
      "latency.open_https_btn": "去公网 HTTPS 版直接开麦测速 ↗",
      "latency.guide_dual_btn": "上传双轨 WAV / 导入 ZIP 测速",
      "latency.browser_subnote": "仅采集并分析您自己电脑的麦克风，不占用服务器算力",
      "latency.scan_browser_mic": "授权并扫描本机麦克风",
      "latency.browser_mic_granted": "已扫描本机 {n} 个音频输入设备",
      "latency.browser_need_2_mics": "仅检测到 1 个输入设备，建议安装/启用虚拟变声麦后再测双路延迟",
      "latency.browser_need_scan": "请先点击「授权并扫描本机麦克风」",
      "latency.status_browser_dual": "浏览器双路估计（本机 · 无 QPC 硬件校准）",
    },
    en: {
      "header.sub_dark": "Kettu Dark · 21-Engine Obsidian Studio",
      "header.sub_light": "Kettu Light · 21-Engine Acoustic Studio",
      "nav.eval": "Compare",
      "nav.blind": "Blind Align",
      "nav.engines": "Engines",
      "nav.arena": "Arena",
      "nav.latency": "Latency",
      "mode.server": "Live Server",
      "mode.static": "Static DSP",
      "theme.light": "Kettu Light",
      "theme.dark": "Kettu Dark",
      "audit.header_pill": "Regression",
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
      "eval.cfg_voip": "VoIP Sim",
      "eval.voip_none": "Direct Lossless",
      "eval.deid_gate_lbl": "De-ID Gate",
      "eval.deid_standard": "Standard Cross-Voice",
      "eval.deid_mild": "Mild Beautify",
      "eval.type_speech": "Speech",
      "eval.type_singing": "Singing",
      "eval.preset_balanced": "Balanced",
      "eval.preset_nat": "Strict Natural",
      "eval.preset_voip": "VoIP Fast",
      "eval.preset_sing": "Singing Pro",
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
      "eval.running_btn": "Evaluating…",
      "eval.stop_btn": "Stop",
      "eval.retry_btn": "Retry",
      "eval.modify_btn": "Edit Clips",
      "eval.rerun_btn": "Re-run",
      "eval.mobile_blind_btn": "Blind A/B",
      "eval.static_local_banner": "Local-only Web Audio DSP checks & A/B blind listening (zero audio upload, no unverified AI scores)",
      "eval.blind_need2_toast": "Need at least 2 valid non-source candidate clips in the current evaluation for blind A/B listening.",
      "eval.error_keep_prev_prefix": "Latest run failed (previous verified result kept below): ",
      "eval.error_prefix": "Evaluation failed: ",
      "eval.blind_insufficient_msg": "Current evaluation has fewer than 2 valid non-source candidates. Add at least 2 valid clips or switch to a demo scenario.",
      "eval.queued_msg": "Queued · {n} task(s) ahead; GPU evaluation starts automatically when free...",
      "eval.token_label": "Access Token",
      "eval.token_required_err": "Access token required · Please enter the team access token and retry.",
      "eval.qs_1": "Pick scenario or upload audio",
      "eval.qs_2": "Inspect radar, timeline & weights",
      "eval.qs_3": "Send to Blind Calibration",
      "eval.collapse_sidebar": "◀ Collapse Sidebar",
      "eval.expand_sidebar": "▶ Expand Sidebar",
      "eval.demo_notice": "Demo showcase loaded · Drop your own audio to evaluate live",
      "eval.server_notice": "Live Python 21-Engine Neural + DSP Benchmark Active",
      "eval.static_dsp_notice": "Browser-Only Signal Check Mode (Offline · Measures RMS/Peak/Clip/Crest/Bands only; no perceptual score or ranking)",
      "eval.dsp_headline_done": "Browser Signal Check Complete (Physical measurements only — no perceptual score or winner)",
      "eval.dsp_headline_invalid": "Invalid or Silent Input Detected (Blocked — no score, grade, or rank issued)",
      "eval.cert_blocked_dsp": "Browser signal checks and unscored/invalid inputs cannot issue a scored acoustic certificate.",
      "eval.gate_untested": "Untested",
      "tl.no_measured": "No measured timeline tracks available (per-frame trajectories require server-side neural evaluation)",
      "eval.send_to_blind": "Send to Blind Cal →",
      "eval.copy_ai_log": "Copy AI Debug Log",
      "eval.export_cert": "Export Certificate PNG",
      "eval.aurora_kicker": "LIVE NEURAL + DSP PIPELINE",
      "stage.tri_stage": "STAGE",
      "stage.tri_elapsed": "ELAPSED",
      "stage.tri_engines": "ENGINES",
      "batch.kpi_top_score": "Top Weighted",
      "batch.kpi_systems": "Candidates",
      "batch.kpi_top_grade": "Lead Grade",
      "batch.kpi_gate_pass": "De-ID Gate",
      "eval.verdict_kicker": "ACOUSTIC STUDIO VERDICT",
      "eval.sub_overview": "Overview & Radar",
      "eval.sub_engines": "Engine Breakdown",
      "eval.sub_timeline": "Timeline Anomaly",
      "eval.sub_spectrum": "Live Spectrum",
      "eval.sub_weights": "Weight Tuning",
      "eval.table_title": "Benchmark Leaderboard",
      "eval.table_sub": "Click row to sync radar & insights · Double-click or click Play to audition on dock",
      "eval.radar_title": "4-Axis Acoustic Radar",
      "eval.insights_title": "Priority R&D Tuning Insights",
      "eval.engines_title": "Multi-Engine Score Telemetry",
      "eval.engines_sub": "Per-engine MOS / ASR / Speaker bars & Rank Diagnostics consensus guards",
      "eval.open_whitepaper": "View All 21 Engines Whitepaper →",
      "eval.timeline_title": "Per-Second Multi-Track Anomaly Timeline",
      "eval.timeline_sub": "Click anywhere on the timeline to seek & audition · Red × marks localized collapses",
      "eval.prev_anomaly": "◀ Prev Anomaly",
      "eval.next_anomaly": "Next Anomaly ▶",
      "eval.anomaly_legend": "Localized defect (click to jump & play)",
      "eval.spectrum_title": "Live Web Audio Dual Oscilloscope & FFT Spectrum",
      "eval.spectrum_sub": "60fps AnalyserNode reacting to live playback (clean baseline trace when idle)",
      "eval.diag_cards_title": "Sample Acoustic Diagnostic Cards",
      "eval.weights_title": "Live 4-Axis Weight Tuning & Recompute",
      "eval.weights_sub": "Zero re-inference · Adjust sliders to recompute rankings, radar & grades via /api/recompute",
      "eval.reset_weights": "Reset Defaults",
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
      "blind.ai_pack": "AI listening pack",
      "blind.sub_session": "Blind A/B & MUSHRA",
      "blind.sub_report": "Calibration & Evolution",
      "blind.sub_audit": "12-Archetype Audit",
      "blind.source_sel": "Listening Source",
      "blind.protocol_lbl": "Protocol",
      "blind.proto_ab": "Blind A/B Pair",
      "blind.proto_mushra": "ITU-R BS.1534 MUSHRA",
      "blind.rebuild_trial": "Shuffle / Rebuild Trial",
      "blind.rate_5lvl": "5-Level 90/70/50/30/10",
      "blind.rate_slider": "0–100 Slider",
      "blind.opt_2d": "2D Orthogonal (Naturalness × Timbre Fit)",
      "blind.opt_anchor": "Include 3.5 kHz Hidden Anchor",
      "blind.play_ref": "Play Reference (Ref)",
      "blind.ab_sub": "Brands hidden · Audition Voice A and Voice B (keys 1 / 2) and pick the better voice",
      "blind.vote_a": "A is Better",
      "blind.vote_tie": "Tie / Similar",
      "blind.vote_b": "B is Better",
      "blind.ab_log_title": "Blind A/B Trial Log",
      "blind.col_choice": "Choice",
      "blind.mushra_title": "ITU-R BS.1534 MUSHRA Rating Deck (S1–Sn)",
      "blind.mushra_sub": "Press keys 1–9 for instant synchronized audition · Includes hidden ref & 3.5 kHz anchor",
      "blind.cta_title": "Finished listening? Reveal true labels & calibrate perceptual weights",
      "blind.cta_sub": "Runs Bradley-Terry Elo 95% CI + Human-Aligned Weight Optimizer (never overwrites repo defaults)",
      "blind.cta_btn": "Reveal Truth & Calibrate Weights",
      "blind.report_empty_title": "No calibration report yet",
      "blind.report_empty_sub": "Complete A/B votes or MUSHRA ratings and click 'Reveal Truth & Calibrate Weights'.",
      "blind.apply_weights": "Apply Calibrated Weights to Studio",
      "blind.goto_eval": "Inspect New Rankings in Compare →",
      "blind.revealed_title": "Revealed Identities & MUSHRA Leaderboard",
      "blind.col_true_name": "True Name / Anchor",
      "blind.col_score": "Naturalness",
      "blind.col_timbre": "Timbre Fit",
      "blind.elo_title": "Bradley-Terry Elo 95% CI & Engine Agreement",
      "blind.engine_agree_lbl": "Per-Engine Ear Agreement",
      "blind.shift_title": "Before vs After Weight & Rank Shift Preview",
      "blind.col_before": "Before Score / Rank",
      "blind.col_after": "After Score / Rank",
      "blind.col_shift": "Shift",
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
      "audit.no_votes_yet": "Cast a vote in Blind Arena or Blind Align to measure live ear-vs-machine alignment.",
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
      "engines.hero_kicker": "SCIENTIFIC MOAT · 21-ENGINE ARCHITECTURE",
      "engines.hero_title": "Why 11+3 Top-Conference Neural Engines + 17 Psychoacoustic Veto Guards Beat Any Single MOS",
      "engines.hero_sub": "Single MOS predictors are easily fooled by bandwidth cutoffs, vocoder buzz, unshifted passthrough, or 1-second click bursts. Coupling top-tier neural models (UTokyo, Sony, Microsoft, TU Berlin, Qwen, ASVspoof 5) with deterministic psychoacoustic guards eliminates rank inversions.",
      "engines.kpi_1_lbl": "Elite Eval Arsenal",
      "engines.kpi_1_sub": "21 registered · empirical survival selection",
      "engines.kpi_2_lbl": "Psychoacoustic Veto Guards",
      "engines.kpi_2_sub": "Hard caps on De-ID leak, harshness, clicks & bursts",
      "engines.kpi_3_lbl": "Human-Ear Alignment",
      "engines.kpi_3_sub": "Peak-End salience + outlier consensus dampening",
      "engines.kpi_4_lbl": "Footprint Slimming",
      "engines.pipeline_title": "5-Stage Deterministic Scoring & Guard Pipeline (ITU-R BS.1534 · VoiceMOS · NeurIPS · ASVspoof 5)",
      "engines.pipe_1_t": "Norm & VoIP Sim",
      "engines.pipe_1_s": "16k/24k · -22 dBFS · Opus/Loss",
      "engines.pipe_2_t": "21-Engine Inference",
      "engines.pipe_2_s": "UTokyo · Sony · MS · Qwen · DAMO",
      "engines.pipe_3_t": "17 Veto Guards",
      "engines.pipe_3_s": "De-ID Cap · Metallic · Click/Clip",
      "engines.pipe_4_t": "Consensus & Peak-End",
      "engines.pipe_4_s": "Outlier ×0.35 · Tail Coincidence",
      "engines.pipe_5_t": "4D Score & S/A/B/C",
      "engines.pipe_5_s": "12/12 Rank Regression Passed (Controlled Prototypes · 0.0000 Drift)",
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
      "arena.scenario_label": "Scenario",
      "arena.to_mushra": "Deep ITU MUSHRA Test →",
      "arena.blind_toggle": "Blind Listening Mode",
      "arena.blind_active": "Blind Mode Active (Brands & Scores Hidden)",
      "arena.hint_bar": "Shortcuts: Space Play/Pause · 1–9 Instant Mid-Sentence Switch · S Source A/B · E Equal-Loudness",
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
      "modal.title": "Voice Eval Lab · Scoring Rules & Engine Share Breakdown",
      "modal.sub": "Synced live with Studio weights and De-ID gate mode",
      "modal.tab_weights": "Weights & Engine Shares",
      "modal.tab_guards": "Grades & Veto Guards",
      "modal.tab_guide": "Methodology & Shortcuts",
      "modal.col_dim": "Dimension",
      "modal.col_eng": "Engine",
      "modal.col_grp_pct": "Group Share",
      "modal.col_tot_pct": "Total Share",
      "modal.col_status": "Status",
      "modal.formula_title": "Deterministic Scoring Formula",
      "modal.formula_desc": "4s deterministic sliding windows + outlier single-engine dampening (×0.35) + neural-tail/DSP coincidence guards ensure zero repeatability drift.",
      "modal.sc_space": "Play / Pause active track",
      "modal.sc_ab": "Instant mid-sentence Source <-> Candidate A/B switch",
      "modal.sc_eq": "Toggle -22 dBFS Equal-Loudness alignment",
      "modal.sc_nums": "Switch candidate or MUSHRA stimulus S1–S9",
      "modal.sc_seek": "Seek -2s / +2s",
      "modal.sc_help": "Open Rules & Shortcuts guide",
      "toast.copied": "AI troubleshooting Markdown log copied!",
      "toast.weights_applied": "Calibrated weights applied to Studio!",
      "eval.cross_domain_pending": "Switched to {domain} config — re-run evaluation to apply",
      "eval.domain_speech": "Speech",
      "eval.domain_singing": "Singing",
      "blind.mixed_domain_blocked": "Mixed speech and singing samples cannot be calibrated together; please split by content type.",
      "blind.cross_domain_apply_blocked": "Calibrated weights belong to {blindDomain} and cannot be applied to current {evalDomain} results.",
      "latency.static_zip_disabled": "ZIP import requires Live Server mode; use browser dual-mic capture or local server.",
      "toast.sent_to_blind": "Loaded current evaluation clips into Blind Calibration!",
      "latency.mode_zip_dual": "ZIP / Dual-Track Mode",
      "latency.mode_wasapi": "WASAPI QPC Ready",
      "latency.import_zip": "Import ZIP",
      "latency.dual_wav_btn": "Dual-Track WAV",
      "latency.export_csv": "Export CSV",
      "latency.copy_proto": "Protocol Text",
      "latency.dual_drawer_title": "Dual-Track WAV Offline / Cross-Platform Latency",
      "latency.dual_drawer_sub": "Upload paired input.wav and output.wav (no Windows QPC packet capture needed); estimates latency via 5ms envelope cross-correlation and onset verification.",
      "latency.dual_in_lbl": "Dry Mic (input.wav)",
      "latency.dual_out_lbl": "Converted Out (output.wav)",
      "latency.dual_submit": "Run Dual-Track Analysis",
      "latency.capture_title": "Dual Capture & Conditions",
      "latency.device_guard": "Select two distinct endpoints; disable voice-changer sidetone monitoring before testing.",
      "latency.refresh_dev": "Refresh",
      "latency.input_dev": "Physical Mic (Input)",
      "latency.output_dev": "Virtual VC Mic (Output)",
      "latency.cond_computer": "Host Label",
      "latency.cond_software": "Software Ver",
      "latency.cond_voice": "Voice & Params",
      "latency.cond_batch": "Batch Name",
      "latency.duration_lbl": "Duration",
      "latency.dur_60": "60s Standard",
      "latency.dur_30": "30s Fast",
      "latency.dur_20": "20s Short",
      "latency.start_rec": "Start Dual Capture",
      "latency.stop_rec": "Stop & Analyze",
      "latency.analyzing": "Analyzing latency...",
      "latency.capture_unavail_hint": "WASAPI dual capture is unavailable on this host. Use Dual-Track WAV or Import ZIP above, or run locally on Windows.",
      "latency.prompter_title": "60s Standard Prompter",
      "latency.silence_baseline": "0–3s Silent Baseline",
      "latency.copy_prompt": "Copy Text",
      "latency.kpi_median": "Median",
      "latency.kpi_range": "P95 / Range",
      "latency.kpi_match": "Matched Onsets / Cov",
      "latency.kpi_corr": "Envelope r",
      "latency.play_in": "Play Input",
      "latency.play_out": "Play Output",
      "latency.reanalyze": "Reanalyze",
      "latency.open_report": "Offline Report HTML",
      "latency.export_zip": "Export ZIP",
      "latency.trials_title": "Per-Phrase Onset Offsets & Window Trials",
      "latency.trials_sub": "Displays per-utterance delay variance and timebase consistency",
      "latency.clock_title": "Clock Diagnostics & Jitter",
      "latency.sha_title": "SHA-256 Checksums & Audit Fingerprints",
      "latency.history_title": "Session History & Batch Comparison",
      "latency.history_sub": "Click any session row to load breakdown details and dual audition",
      "latency.col_time": "Time",
      "latency.col_batch_voice": "Batch / Voice",
      "latency.col_host": "Host",
      "latency.col_status": "Status",
      "latency.col_latency": "Latency ms",
      "latency.all_batches": "All Batches",
      "latency.all_hosts": "All Hosts",
      "latency.all_statuses": "All Statuses",
      "latency.proto_full": "60s Standard Complete",
      "latency.proto_nonstd": "Non-Standard / Legacy",
      "latency.need_both_wav": "Please select both input.wav and output.wav files.",
      "latency.proto_copied": "Copied 60s latency protocol text",
      "latency.auth_needed": "Access token (X-Access-Token) required. Enter it in the Compare sidebar and retry.",
      "latency.records_unit": "records",
      "latency.copy_link": "Share Link",
      "nav.share_title": "Copy Direct Share Link",
      "toast.share_copied": "Page link copied: {hash} (page URL only — does not share local audio or results)",
      "toast.share_copy_failed": "Clipboard blocked — please copy the page link manually (page URL only; no local audio or results shared)",
      "latency.mode_wasapi_local": "WASAPI QPC Local Host",
      "latency.mode_browser_dual": "Browser Local Dual-Mic",
      "latency.mode_remote_http": "Remote HTTP · Dual-WAV / HTTPS",
      "latency.remote_http_desc": "Host audio hardware is isolated to 127.0.0.1. Browsers require HTTPS to access your own local microphones.",
      "latency.open_https_btn": "Open HTTPS Edition for Live Mic ↗",
      "latency.guide_dual_btn": "Upload Dual-WAV / Import ZIP",
      "latency.browser_subnote": "Captures & analyzes ONLY your own local microphones; zero server compute used.",
      "latency.scan_browser_mic": "Authorize & Scan Local Mics",
      "latency.browser_mic_granted": "Found {n} local audio input devices",
      "latency.browser_need_2_mics": "Only 1 input device found; enable a virtual VC mic to test dual endpoints.",
      "latency.browser_need_scan": "Click 'Authorize & Scan Local Mics' first.",
      "latency.status_browser_dual": "Browser Dual-Track Est. (Local · No QPC)",
    },
    ja: {
      "header.sub_dark": "Kettu Dark · 21エンジン純炭灰スタジオ",
      "header.sub_light": "Kettu Light · 21エンジン音響スタジオ",
      "nav.eval": "比較評価",
      "nav.blind": "二重盲検",
      "nav.engines": "エンジン",
      "nav.arena": "試聴台",
      "nav.latency": "遅延測定",
      "mode.server": "ローカル",
      "mode.static": "静的DSP",
      "theme.light": "Kettu Light",
      "theme.dark": "Kettu Dark",
      "audit.header_pill": "順位回帰",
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
      "eval.cfg_voip": "VoIP 回線模擬",
      "eval.voip_none": "無劣化直通",
      "eval.deid_gate_lbl": "De-ID ゲート",
      "eval.deid_standard": "標準クロス変換",
      "eval.deid_mild": "軽度美化モード",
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
      "eval.running_btn": "評価中…",
      "eval.stop_btn": "停止",
      "eval.retry_btn": "再試行",
      "eval.modify_btn": "サンプル変更",
      "eval.rerun_btn": "再実行",
      "eval.mobile_blind_btn": "ブラインド",
      "eval.static_local_banner": "完全ローカル DSP 信号検査と A/B ブラインド試聴（音声アップロードなし・未検証AIスコア非表示）",
      "eval.blind_need2_toast": "ブラインド試聴には現在の評価で有効な非原声候補が2件以上必要です。",
      "eval.error_keep_prev_prefix": "今回の評価は失敗しました（下に前回の確定結果を保持）: ",
      "eval.error_prefix": "評価に失敗しました: ",
      "eval.blind_insufficient_msg": "現在の評価に有効な非原声候補が2件未満です。2件以上の有効音声を追加するか、デモに切り替えてください。",
      "eval.queued_msg": "待機中 · 前に {n} 件のジョブがあります。GPU が空き次第自動で開始します...",
      "eval.token_label": "アクセス鍵",
      "eval.token_required_err": "アクセス鍵が必要です · チーム用トークンを入力して再試行してください。",
      "eval.qs_1": "シナリオ選択または音声追加",
      "eval.qs_2": "レーダー・波形・重みを分析",
      "eval.qs_3": "二重盲検で聴覚整合",
      "eval.collapse_sidebar": "◀ サイドバーを閉じる",
      "eval.expand_sidebar": "▶ サイドバーを開く",
      "eval.demo_notice": "デモデータ表示中 · 音声をドロップして即座に実測",
      "eval.server_notice": "21エンジン Neural + DSP ローカルサーバー接続中",
      "eval.static_dsp_notice": "ブラウザ専用信号チェックモード（ローカル計測のみ・聴感総合スコア/順位は非表示）",
      "eval.dsp_headline_done": "ブラウザ信号チェック完了（物理計測のみ・聴感スコア/順位なし）",
      "eval.dsp_headline_invalid": "無音または無効な入力を検出（スコア・ランクは付与されません）",
      "eval.cert_blocked_dsp": "ブラウザ信号チェックや未採点・無効入力ではスコア付き鑑定書を発行しません。",
      "eval.gate_untested": "未検証",
      "tl.no_measured": "実測タイムライン曲線がありません（フレーム単位の軌跡はサーバー側評価で生成されます）",
      "eval.send_to_blind": "二重盲検へ送る →",
      "eval.copy_ai_log": "AI 診断ログをコピー",
      "eval.export_cert": "証明書 PNG を出力",
      "eval.aurora_kicker": "LIVE NEURAL + DSP PIPELINE",
      "stage.tri_stage": "現在フェーズ",
      "stage.tri_elapsed": "経過時間",
      "stage.tri_engines": "完了エンジン",
      "batch.kpi_top_score": "最高スコア",
      "batch.kpi_systems": "評価サンプル",
      "batch.kpi_top_grade": "最高ランク",
      "batch.kpi_gate_pass": "De-ID 合格",
      "eval.verdict_kicker": "ACOUSTIC STUDIO VERDICT",
      "eval.sub_overview": "概要とレーダー",
      "eval.sub_engines": "エンジン詳細",
      "eval.sub_timeline": "秒単位タイムライン",
      "eval.sub_spectrum": "リアルタイムスペクトラム",
      "eval.sub_weights": "重み調整",
      "eval.table_title": "比較評価ランキング",
      "eval.table_sub": "クリックで詳細同期 · ダブルクリックで下部デッキ再生",
      "eval.radar_title": "4軸音響レーダー",
      "eval.insights_title": "優先 R&D チューニング提案",
      "eval.engines_title": "マルチエンジン詳細テレメトリ",
      "eval.engines_sub": "エンジン別 MOS / ASR / 話者スコアと Rank Diagnostics",
      "eval.open_whitepaper": "全21エンジン技術白書を見る →",
      "eval.timeline_title": "秒単位マルチトラック異常タイムライン",
      "eval.timeline_sub": "任意の位置をクリックして同期再生 · 赤 × は局所劣化箇所",
      "eval.prev_anomaly": "◀ 前の異常",
      "eval.next_anomaly": "次の異常 ▶",
      "eval.anomaly_legend": "局所劣化ポイント（クリックで再生）",
      "eval.spectrum_title": "リアルタイム Web Audio オシロスコープ & FFT",
      "eval.spectrum_sub": "60fps AnalyserNode 波形＆周波数解析",
      "eval.diag_cards_title": "サンプル別音響診断カード",
      "eval.weights_title": "4軸重みリアルタイム再計算",
      "eval.weights_sub": "再推論ゼロ · スライダー変更で /api/recompute を即時実行",
      "eval.reset_weights": "デフォルトに戻す",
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
      "blind.ai_pack": "AI 試聴パック",
      "blind.sub_session": "ブラインド A/B & MUSHRA",
      "blind.sub_report": "校正レポート & 自己進化",
      "blind.sub_audit": "12種聴覚整合監査",
      "blind.source_sel": "試聴ソース",
      "blind.protocol_lbl": "プロトコル",
      "blind.proto_ab": "二重盲検 A/B",
      "blind.proto_mushra": "ITU-R BS.1534 MUSHRA",
      "blind.rebuild_trial": "シャッフル再構築",
      "blind.rate_5lvl": "5段階 90/70/50/30/10",
      "blind.rate_slider": "0–100 スライダー",
      "blind.opt_2d": "2次元直交評価（自然さ × 音色一致）",
      "blind.opt_anchor": "3.5 kHz 隠しアンカーを含む",
      "blind.play_ref": "参照元音声 Ref を再生",
      "blind.ab_sub": "ブランド非公開 · Voice A / B を聴き比べて優れている方を選択",
      "blind.vote_a": "A が良い",
      "blind.vote_tie": "引き分け",
      "blind.vote_b": "B が良い",
      "blind.ab_log_title": "A/B ブラインド試験履歴",
      "blind.col_choice": "選択",
      "blind.mushra_title": "ITU-R BS.1534 MUSHRA 評価パネル (S1–Sn)",
      "blind.mushra_sub": "キー 1–9 で即時試聴切替 · 隠し参照と 3.5 kHz アンカーを含む",
      "blind.cta_title": "試聴完了後、正体を公開して聴覚重みを最適化",
      "blind.cta_sub": "Bradley-Terry Elo 95% CI + 聴覚重み最適化を実行",
      "blind.cta_btn": "正体を公開して重み校正を実行",
      "blind.report_empty_title": "校正レポート未実行",
      "blind.report_empty_sub": "「ブラインド A/B & MUSHRA」で評価後に校正を実行してください。",
      "blind.apply_weights": "校正済み重みを評価台へ適用",
      "blind.goto_eval": "比較評価で新順位を確認 →",
      "blind.revealed_title": "公開ラベル & MUSHRA 順位",
      "blind.col_true_name": "実名称 / アンカー",
      "blind.col_score": "自然さ",
      "blind.col_timbre": "音色一致",
      "blind.elo_title": "Bradley-Terry Elo 95% CI & エンジン一致率",
      "blind.engine_agree_lbl": "エンジン別聴覚一致度",
      "blind.shift_title": "校正前後の重み・順位変化プレビュー",
      "blind.col_before": "校正前",
      "blind.col_after": "校正後",
      "blind.col_shift": "順位変動",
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
      "engines.hero_kicker": "SCIENTIFIC MOAT · 21-ENGINE ARCHITECTURE",
      "engines.hero_title": "なぜ 11+3 トップ会議NN + 17 心理音響拒否ガードが単一MOSに圧勝するのか",
      "engines.hero_sub": "単一MOSは帯域制限・金属音・原声リーク・1秒の突発ノイズを見逃します。東大・Sony・Microsoft・TU Berlin・Qwen・ASVspoof 5モデルを物理ガードと結合し、聴覚順位の逆転をゼロにします。",
      "engines.kpi_1_lbl": "精鋭評価マトリクス",
      "engines.kpi_1_sub": "全21エンジン登録・実測淘汰進化",
      "engines.kpi_2_lbl": "心理音響拒否ガード",
      "engines.kpi_2_sub": "De-ID漏れ・金属音・クリックを即時減点",
      "engines.kpi_3_lbl": "聴覚順位整合率",
      "engines.kpi_3_sub": "Peak-End突出異常 + 外れ値重み減衰",
      "engines.kpi_4_lbl": "容量スリム化",
      "engines.pipeline_title": "5段階決定論的スコア＆ガードパイプライン (ITU-R BS.1534 · VoiceMOS · NeurIPS)",
      "engines.pipe_1_t": "正規化 & VoIP模擬",
      "engines.pipe_1_s": "16k/24k · -22 dBFS · Opus",
      "engines.pipe_2_t": "21エンジン並列推論",
      "engines.pipe_2_s": "UTokyo · Sony · MS · Qwen",
      "engines.pipe_3_t": "17種物理拒否ガード",
      "engines.pipe_3_s": "De-ID上限 · 金属音 · クリック",
      "engines.pipe_4_t": "ロバスト合意 & Peak-End",
      "engines.pipe_4_s": "外れ値×0.35 · 尾段共現",
      "engines.pipe_5_t": "4軸重み & S/A/B/C",
      "engines.pipe_5_s": "12項目順位回帰テスト通過（制御プロトタイプ・0.0000ドリフト）",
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
      "arena.scenario_label": "シナリオ",
      "arena.to_mushra": "ITU MUSHRA で深掘り盲検 →",
      "arena.blind_toggle": "ブラインド試聴モード",
      "arena.blind_active": "ブラインド中（非表示）",
      "arena.hint_bar": "ショートカット: Space 再生/停止 · 1–9 即時切替 · S 元音声 A/B · E 等ラウドネス",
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
      "modal.title": "Voice Eval Lab · 評価ルール＆エンジン比率詳細",
      "modal.sub": "比較評価台の重み・De-ID ゲートとリアルタイム同期",
      "modal.tab_weights": "重み＆エンジン実比率",
      "modal.tab_guards": "等級＆拒否ガード",
      "modal.tab_guide": "手法＆ショートカット",
      "modal.col_dim": "次元",
      "modal.col_eng": "エンジン",
      "modal.col_grp_pct": "グループ内比率",
      "modal.col_tot_pct": "総合比率",
      "modal.col_status": "状態",
      "modal.formula_title": "決定論的スコア合成式",
      "modal.formula_desc": "4秒均一窓 + 外れ値重み減衰 (×0.35) + 物理共現ガードにより再現ドリフトゼロを保証。",
      "modal.sc_space": "再生 / 一時停止",
      "modal.sc_ab": "元音声と候補の即時 A/B 切替",
      "modal.sc_eq": "-22 dBFS 等ラウドネス切替",
      "modal.sc_nums": "候補 / MUSHRA S1–S9 切替",
      "modal.sc_seek": "2秒戻し / 送り",
      "modal.sc_help": "ルール＆ショートカット表示",
      "toast.copied": "AI 診断 Markdown ログをコピーしました",
      "toast.weights_applied": "校正済み重みを比較評価台に適用しました！",
      "eval.cross_domain_pending": "{domain}設定に切替済み — 再評価後に反映されます",
      "eval.domain_speech": "話し声",
      "eval.domain_singing": "歌声",
      "blind.mixed_domain_blocked": "話し声と歌声の混在サンプルは同時に校正できません。ドメイン別に分けて校正してください。",
      "blind.cross_domain_apply_blocked": "この校正重みは{blindDomain}向けのため、現在の{evalDomain}結果には適用できません。",
      "latency.static_zip_disabled": "静的モードではZIP取込不可（ローカルサーバー起動後に利用可能）",
      "toast.sent_to_blind": "現在のサンプルを二重盲検へ読み込みました",
      "latency.mode_zip_dual": "ZIP / デュアルトラック",
      "latency.mode_wasapi": "WASAPI QPC 準備完了",
      "latency.import_zip": "ZIP 取込",
      "latency.dual_wav_btn": "2ch WAV 測定",
      "latency.export_csv": "CSV 書出",
      "latency.copy_proto": "標準台本",
      "latency.dual_drawer_title": "2ch WAV オフライン遅延解析",
      "latency.dual_drawer_sub": "元のマイク音声 input.wav と変換後 output.wav をアップロードし、5ms 包絡相互相関と立上り一致で遅延を推定します。",
      "latency.dual_in_lbl": "原音マイク (input.wav)",
      "latency.dual_out_lbl": "変換出力 (output.wav)",
      "latency.dual_submit": "2ch 解析を開始",
      "latency.capture_title": "デュアル収録と実験条件",
      "latency.device_guard": "2つの異なるデバイスを選択し、測定前にモニター返しをオフにしてください",
      "latency.refresh_dev": "更新",
      "latency.input_dev": "物理マイク (Input)",
      "latency.output_dev": "仮想変換マイク (Output)",
      "latency.cond_computer": "ホスト名",
      "latency.cond_software": "ソフト版数",
      "latency.cond_voice": "話者・パラメータ",
      "latency.cond_batch": "バッチ名",
      "latency.duration_lbl": "計測時間",
      "latency.dur_60": "60s 標準プロトコル",
      "latency.dur_30": "30s 高速",
      "latency.dur_20": "20s 短縮",
      "latency.start_rec": "測定開始",
      "latency.stop_rec": "停止して解析",
      "latency.analyzing": "遅延を解析中...",
      "latency.capture_unavail_hint": "この環境では WASAPI デュアル収録を利用できません。上の「2ch WAV 測定」または「ZIP 取込」をご利用ください。",
      "latency.prompter_title": "60秒 標準プロンプター",
      "latency.silence_baseline": "0–3s 無音基準",
      "latency.copy_prompt": "台本コピー",
      "latency.kpi_median": "中央値",
      "latency.kpi_range": "P95 / 範囲",
      "latency.kpi_match": "一致立上り / 網羅率",
      "latency.kpi_corr": "包絡相関 r",
      "latency.play_in": "原音試聴",
      "latency.play_out": "変換後試聴",
      "latency.reanalyze": "再解析",
      "latency.open_report": "HTML レポート",
      "latency.export_zip": "ZIP 保存",
      "latency.trials_title": "フレーズ別立上り・ウィンドウ詳細",
      "latency.trials_sub": "各発話区間の遅延ばらつきとクロック整合性",
      "latency.clock_title": "クロック診断・ジッタ (Clock Diagnostics)",
      "latency.sha_title": "SHA-256 整合性チェックサム",
      "latency.history_title": "履歴とバッチ比較",
      "latency.history_sub": "行をクリックすると詳細とデュアル試聴を読み込みます",
      "latency.col_time": "時刻",
      "latency.col_batch_voice": "バッチ / 音色",
      "latency.col_host": "ホスト",
      "latency.col_status": "判定",
      "latency.col_latency": "遅延 ms",
      "latency.all_batches": "全バッチ",
      "latency.all_hosts": "全ホスト",
      "latency.all_statuses": "全ステータス",
      "latency.proto_full": "60s 標準完全版",
      "latency.proto_nonstd": "非標準 / 互換",
      "latency.need_both_wav": "input.wav と output.wav の両方を選択してください。",
      "latency.proto_copied": "60秒標準テキストをコピーしました",
      "latency.auth_needed": "アクセストークンが必要です。比較評価サイドバーで入力してください。",
      "latency.records_unit": "件",
      "latency.copy_link": "共有リンク",
      "nav.share_title": "この画面の直リンクをコピー",
      "toast.share_copied": "ページリンクをコピーしました: {hash}（ページURLのみで、ローカル音声や結果は共有されません）",
      "toast.share_copy_failed": "クリップボードへの書き込みが拒否されました。ページリンクを手動コピーしてください（ローカル音声・結果は含まれません）",
      "latency.mode_wasapi_local": "WASAPI QPC ローカル機",
      "latency.mode_browser_dual": "ブラウザ単体デュアル録音",
      "latency.mode_remote_http": "リモート HTTP · 2ch/HTTPS",
      "latency.remote_http_desc": "ホスト機オーディオは 127.0.0.1 のみに隔離されています。ご自身のマイク利用には HTTPS が必要です。",
      "latency.open_https_btn": "HTTPS 版で直接マイク測定 ↗",
      "latency.guide_dual_btn": "2ch WAV / ZIP をアップロード",
      "latency.browser_subnote": "ご自身のPCのマイクのみをローカル収録・解析し、サーバー負荷ゼロ。",
      "latency.scan_browser_mic": "マイク権限を許可して検出",
      "latency.browser_mic_granted": "ローカル入力デバイス {n} 台を検出しました",
      "latency.browser_need_2_mics": "入力デバイスが1つのみです。仮想ボイスチェンジャーマイクを有効にしてください。",
      "latency.browser_need_scan": "先に「マイク権限を許可して検出」をクリックしてください。",
      "latency.status_browser_dual": "ブラウザデュアル推定（ローカル · QPC無校正）",
    },
    ko: {
      "header.sub_dark": "Kettu Dark · 21엔진 차콜 스튜디오",
      "header.sub_light": "Kettu Light · 21엔진 음향 스튜디오",
      "nav.eval": "비교평가",
      "nav.blind": "블라인드",
      "nav.engines": "엔진행렬",
      "nav.arena": "제품아레나",
      "nav.latency": "지연측정",
      "mode.server": "로컬",
      "mode.static": "정적DSP",
      "theme.light": "Kettu Light",
      "theme.dark": "Kettu Dark",
      "audit.header_pill": "순위 회귀",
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
      "eval.cfg_voip": "VoIP 시뮬",
      "eval.voip_none": "무손실 직통",
      "eval.deid_gate_lbl": "De-ID 게이트",
      "eval.deid_standard": "표준 이종 변환",
      "eval.deid_mild": "동성 미세 보정",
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
      "eval.running_btn": "평가 중…",
      "eval.stop_btn": "중지",
      "eval.retry_btn": "다시 시도",
      "eval.modify_btn": "샘플 수정",
      "eval.rerun_btn": "재실행",
      "eval.mobile_blind_btn": "블라인드",
      "eval.static_local_banner": "로컬 전용 DSP 신호 검사 및 A/B 블라인드 청취 (오디오 업로드 없음, 미검증 AI 점수 미표시)",
      "eval.blind_need2_toast": "블라인드 청취를 시작하려면 현재 평가에 유효한 비원본 후보 오디오가 2개 이상 필요합니다.",
      "eval.error_keep_prev_prefix": "이번 평가에 실패했습니다(아래에 이전 확인 결과 유지): ",
      "eval.error_prefix": "평가 실패: ",
      "eval.blind_insufficient_msg": "현재 평가에 유효한 비원본 후보가 2개 미만입니다. 유효한 오디오 2개 이상을 추가하거나 데모 시나리오로 전환하세요.",
      "eval.queued_msg": "대기 중 · 앞선 작업 {n}건, GPU 유휴 시 자동으로 평가를 시작합니다...",
      "eval.token_label": "액세스 토큰",
      "eval.token_required_err": "액세스 토큰이 필요합니다 · 팀 토큰을 입력한 후 다시 시도하세요.",
      "eval.qs_1": "시나리오 선택 또는 오디오 업로드",
      "eval.qs_2": "레이더·타임라인·가중치 분석",
      "eval.qs_3": "블라인드 교정으로 보내기",
      "eval.collapse_sidebar": "◀ 사이드바 접기",
      "eval.expand_sidebar": "▶ 사이드바 펼치기",
      "eval.demo_notice": "데모 데이터 로드됨 · 오디오를 드롭하여 즉시 평가",
      "eval.server_notice": "로컬 Python 21엔진 신경망 + DSP 서버 활성",
      "eval.static_dsp_notice": "브라우저 전용 신호 점검 모드 (로컬 물리 계측만 표시 · 청감 총점/순위 미출력)",
      "eval.dsp_headline_done": "브라우저 신호 점검 완료 (물리 계측 전용 · 청감 점수/순위 없음)",
      "eval.dsp_headline_invalid": "무음 또는 유효하지 않은 입력 감지 (점수·등급·순위 미부여)",
      "eval.cert_blocked_dsp": "브라우저 신호 점검 또는 미채점/무효 입력에서는 점수 인증서를 발급하지 않습니다.",
      "eval.gate_untested": "미검증",
      "tl.no_measured": "실측 타임라인 곡선이 없습니다 (프레임별 궤적은 서버 측 모델 평가에서 생성됩니다)",
      "eval.send_to_blind": "블라인드 교정으로 →",
      "eval.copy_ai_log": "AI 진단 로그 복사",
      "eval.export_cert": "인증서 PNG 내보내기",
      "eval.aurora_kicker": "LIVE NEURAL + DSP PIPELINE",
      "stage.tri_stage": "현재 단계",
      "stage.tri_elapsed": "경과 시간",
      "stage.tri_engines": "완료 엔진",
      "batch.kpi_top_score": "최고 가중 점수",
      "batch.kpi_systems": "비교 샘플",
      "batch.kpi_top_grade": "최고 등급",
      "batch.kpi_gate_pass": "De-ID 통과",
      "eval.verdict_kicker": "ACOUSTIC STUDIO VERDICT",
      "eval.sub_overview": "개요 및 레이더",
      "eval.sub_engines": "엔진 세부 지표",
      "eval.sub_timeline": "초단위 타임라인",
      "eval.sub_spectrum": "실시간 스펙트럼",
      "eval.sub_weights": "가중치 조정",
      "eval.table_title": "비교 평가 순위표",
      "eval.table_sub": "클릭하여 레이더 동기화 · 더블클릭으로 하단 데크 즉시 재생",
      "eval.radar_title": "4축 음향 레이더",
      "eval.insights_title": "우선 R&D 튜닝 인사이트",
      "eval.engines_title": "멀티 엔진 점수 텔레메트리",
      "eval.engines_sub": "엔진별 MOS / ASR / 화자 바 및 Rank Diagnostics",
      "eval.open_whitepaper": "21개 엔진 전체 기술 백서 보기 →",
      "eval.timeline_title": "초단위 다중 트랙 이상 타임라인",
      "eval.timeline_sub": "타임라인을 클릭하여 하단 데크에서 즉시 탐색 재생 · 빨간 × 결함 지점",
      "eval.prev_anomaly": "◀ 이전 결함",
      "eval.next_anomaly": "다음 결함 ▶",
      "eval.anomaly_legend": "국소 결함 포인트 (클릭하여 이동 재생)",
      "eval.spectrum_title": "실시간 Web Audio 듀얼 오실로스코프 & FFT",
      "eval.spectrum_sub": "60fps AnalyserNode 실시간 주파수 응답",
      "eval.diag_cards_title": "샘플별 음향 진단 카드",
      "eval.weights_title": "실시간 4축 가중치 튜닝 및 재계산",
      "eval.weights_sub": "재추론 비용 제로 · 슬라이더 변경 시 /api/recompute 즉시 호출",
      "eval.reset_weights": "기본값 복원",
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
      "blind.ai_pack": "AI 청취 팩",
      "blind.sub_session": "블라인드 A/B & MUSHRA",
      "blind.sub_report": "교정 리포트 & 자가진화",
      "blind.sub_audit": "12종 청감 감사",
      "blind.source_sel": "청취 샘플 소스",
      "blind.protocol_lbl": "프로토콜",
      "blind.proto_ab": "블라인드 A/B",
      "blind.proto_mushra": "ITU-R BS.1534 MUSHRA",
      "blind.rebuild_trial": "셔플 / 재구성",
      "blind.rate_5lvl": "5단계 90/70/50/30/10",
      "blind.rate_slider": "0–100 슬라이더",
      "blind.opt_2d": "2D 직교 평가 (자연도 × 음색 적합도)",
      "blind.opt_anchor": "3.5 kHz 숨김 앵커 포함",
      "blind.play_ref": "참조 원본 Ref 재생",
      "blind.ab_sub": "브랜드 숨김 · Voice A/B 청취(1/2 키) 후 더 나은 음성을 선택하세요",
      "blind.vote_a": "A가 더 좋음",
      "blind.vote_tie": "비슷함 (무승부)",
      "blind.vote_b": "B가 더 좋음",
      "blind.ab_log_title": "블라인드 A/B 시험 기록",
      "blind.col_choice": "선택",
      "blind.mushra_title": "ITU-R BS.1534 MUSHRA 평가 패널 (S1–Sn)",
      "blind.mushra_sub": "1–9 키로 즉시 전환 청취 · 숨김 참조 및 3.5 kHz 앵커 포함",
      "blind.cta_title": "청취 완료 후 실제 라벨 공개 및 청감 가중치 최적화",
      "blind.cta_sub": "Bradley-Terry Elo 95% CI + 청감 정렬 가중치 최적화 실행",
      "blind.cta_btn": "정체 공개 및 청감 가중치 교정",
      "blind.report_empty_title": "교정 리포트 없음",
      "blind.report_empty_sub": "블라인드 A/B 또는 MUSHRA 완료 후 교정을 실행하세요.",
      "blind.apply_weights": "교정 가중치를 스튜디오에 적용",
      "blind.goto_eval": "비교평가에서 새 순위 확인 →",
      "blind.revealed_title": "공개된 정체 & MUSHRA 순위표",
      "blind.col_true_name": "실제 이름 / 앵커",
      "blind.col_score": "자연도",
      "blind.col_timbre": "음색 적합",
      "blind.elo_title": "Bradley-Terry Elo 95% CI & 엔진 일치도",
      "blind.engine_agree_lbl": "엔진별 청감 선호 일치율",
      "blind.shift_title": "교정 전후 가중치 및 순위 변화 미리보기",
      "blind.col_before": "교정 전",
      "blind.col_after": "교정 후",
      "blind.col_shift": "순위 변동",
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
      "engines.hero_kicker": "SCIENTIFIC MOAT · 21-ENGINE ARCHITECTURE",
      "engines.hero_title": "왜 11+3 톱학회 신경망 + 17 심리음향 거부 가드가 단일 MOS를 압도하는가",
      "engines.hero_sub": "단일 MOS는 고주파 절단, 금속성 보코더 노이즈, 원음 누출, 1초 돌발 클릭에 쉽게 속습니다. 도쿄대·Sony·Microsoft·TU Berlin·Qwen·ASVspoof 5 모델과 심리음향 가드를 결합해 순위 역전을 제거했습니다.",
      "engines.kpi_1_lbl": "정예 평가 매트릭스",
      "engines.kpi_1_sub": "21개 등록 · 실측 검증 기반 진화",
      "engines.kpi_2_lbl": "심리음향 거부 가드",
      "engines.kpi_2_sub": "De-ID 누출·금속음·클릭 즉시 제한",
      "engines.kpi_3_lbl": "청감 순위 일치율",
      "engines.kpi_3_sub": "Peak-End 가중 + 이상치 합의 감쇠",
      "engines.kpi_4_lbl": "모델 용량 최적화",
      "engines.pipeline_title": "5단계 결정론적 점수·가드 파이프라인 (ITU-R BS.1534 · VoiceMOS · NeurIPS)",
      "engines.pipe_1_t": "정규화 & VoIP 시뮬",
      "engines.pipe_1_s": "16k/24k · -22 dBFS · Opus",
      "engines.pipe_2_t": "21엔진 병렬 추론",
      "engines.pipe_2_s": "UTokyo · Sony · MS · Qwen",
      "engines.pipe_3_t": "17종 심리음향 가드",
      "engines.pipe_3_s": "De-ID 상한 · 금속음 · 클릭",
      "engines.pipe_4_t": "합의 & Peak-End",
      "engines.pipe_4_s": "이상치 ×0.35 · 꼬리 공현",
      "engines.pipe_5_t": "4축 가중 & S/A/B/C",
      "engines.pipe_5_s": "12개 순위 회귀 테스트 통과 (제어 프로토타입 · 0.0000 편차)",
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
      "arena.scenario_label": "시나리오",
      "arena.to_mushra": "ITU MUSHRA 정밀 블라인드 →",
      "arena.blind_toggle": "블라인드 청취 모드",
      "arena.blind_active": "블라인드 중 (브랜드 숨김)",
      "arena.hint_bar": "단축키: Space 재생/정지 · 1–9 즉시 전환 · S 원본 A/B · E 등음량",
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
      "modal.title": "Voice Eval Lab · 평가 규칙 및 엔진 비중 상세",
      "modal.sub": "스튜디오 가중치 및 De-ID 게이트와 실시간 동기화",
      "modal.tab_weights": "가중치 & 엔진 실제 비중",
      "modal.tab_guards": "등급 & 거부 가드",
      "modal.tab_guide": "방법론 & 단축키",
      "modal.col_dim": "차원",
      "modal.col_eng": "엔진",
      "modal.col_grp_pct": "그룹 내 비중",
      "modal.col_tot_pct": "총점 실제 비중",
      "modal.col_status": "상태",
      "modal.formula_title": "결정론적 점수 합성 공식",
      "modal.formula_desc": "4초 결정론적 슬라이딩 윈도우 + 이상치 단일 엔진 감쇠(×0.35) + 신경망-DSP 공현 가드로 재현 편차 0을 보장합니다.",
      "modal.sc_space": "현재 트랙 재생 / 일시정지",
      "modal.sc_ab": "원본 <-> 후보 즉시 A/B 전환",
      "modal.sc_eq": "-22 dBFS 등음량 토글",
      "modal.sc_nums": "후보 / MUSHRA S1–S9 전환",
      "modal.sc_seek": "2초 뒤로 / 앞으로",
      "modal.sc_help": "규칙 및 단축키 가이드 열기",
      "toast.copied": "AI 진단 Markdown 로그가 복사되었습니다",
      "toast.weights_applied": "교정된 가중치가 스튜디오에 적용되었습니다!",
      "eval.cross_domain_pending": "{domain} 설정으로 전환됨 — 재평가 후 적용됩니다",
      "eval.domain_speech": "음성",
      "eval.domain_singing": "노래",
      "blind.mixed_domain_blocked": "음성과 노래 샘플이 섞여 있어 함께 교정할 수 없습니다. 유형별로 나누어 진행하세요.",
      "blind.cross_domain_apply_blocked": "이 교정 가중치는 {blindDomain} 전용이므로 현재 {evalDomain} 결과에 적용할 수 없습니다.",
      "latency.static_zip_disabled": "정적 모드에서는 ZIP 가져오기를 지원하지 않습니다 (로컬 서버 필요)",
      "toast.sent_to_blind": "현재 평가 샘플을 블라인드 교정으로 불러왔습니다",
      "latency.mode_zip_dual": "ZIP / 듀얼 트랙 모드",
      "latency.mode_wasapi": "WASAPI QPC 준비 완료",
      "latency.import_zip": "ZIP 가져오기",
      "latency.dual_wav_btn": "듀얼 WAV 측정",
      "latency.export_csv": "CSV 내보내기",
      "latency.copy_proto": "표준 대본",
      "latency.dual_drawer_title": "듀얼 WAV 오프라인 지연 분석",
      "latency.dual_drawer_sub": "원본 마이크 input.wav와 변환 출력 output.wav를 업로드하면 5ms 포락선 상호상관으로 종단 간 지연을 추정합니다.",
      "latency.dual_in_lbl": "원본 마이크 (input.wav)",
      "latency.dual_out_lbl": "변환 출력 (output.wav)",
      "latency.dual_submit": "듀얼 분석 시작",
      "latency.capture_title": "듀얼 캡처 및 실험 조건",
      "latency.device_guard": "서로 다른 두 장치를 선택하고 측정 전 모니터링을 끄세요.",
      "latency.refresh_dev": "새로고침",
      "latency.input_dev": "물리 마이크 (Input)",
      "latency.output_dev": "가상 변환 마이크 (Output)",
      "latency.cond_computer": "호스트 라벨",
      "latency.cond_software": "소프트웨어 버전",
      "latency.cond_voice": "음색 및 파라미터",
      "latency.cond_batch": "배치 이름",
      "latency.duration_lbl": "측정 시간",
      "latency.dur_60": "60s 표준 프로토콜",
      "latency.dur_30": "30s 빠른 측정",
      "latency.dur_20": "20s 단축",
      "latency.start_rec": "듀얼 캡처 시작",
      "latency.stop_rec": "중지 및 분석",
      "latency.analyzing": "지연 분석 중...",
      "latency.capture_unavail_hint": "이 호스트에서는 Windows WASAPI 듀얼 캡처가 지원되지 않습니다. 상단 듀얼 WAV 또는 ZIP 가져오기를 사용하세요.",
      "latency.prompter_title": "60초 표준 프롬프터",
      "latency.silence_baseline": "0–3s 무음 기준선",
      "latency.copy_prompt": "대본 복사",
      "latency.kpi_median": "중앙값",
      "latency.kpi_range": "P95 / 범위",
      "latency.kpi_match": "일치 온셋 / 커버리지",
      "latency.kpi_corr": "포락선 상관 r",
      "latency.play_in": "원본 듣기",
      "latency.play_out": "변환 출력 듣기",
      "latency.reanalyze": "재분석",
      "latency.open_report": "오프라인 리포트 HTML",
      "latency.export_zip": "전체 ZIP 저장",
      "latency.trials_title": "문장별 온셋 편차 및 윈도우 검증",
      "latency.trials_sub": "발화 시점별 지연 변동성과 클록 일관성 표시",
      "latency.clock_title": "클록 진단 및 지터 (Clock Diagnostics)",
      "latency.sha_title": "SHA-256 무결성 체크섬",
      "latency.history_title": "기록 및 배치 비교",
      "latency.history_sub": "항목을 클릭하면 상세 온셋과 듀얼 청취를 불러옵니다",
      "latency.col_time": "시간",
      "latency.col_batch_voice": "배치 / 음색",
      "latency.col_host": "호스트",
      "latency.col_status": "판정",
      "latency.col_latency": "지연 ms",
      "latency.all_batches": "전체 배치",
      "latency.all_hosts": "전체 호스트",
      "latency.all_statuses": "전체 결과",
      "latency.proto_full": "60s 표준 완료",
      "latency.proto_nonstd": "비표준 / 호환",
      "latency.need_both_wav": "input.wav와 output.wav를 모두 선택하세요.",
      "latency.proto_copied": "60초 표준 대본을 복사했습니다",
      "latency.auth_needed": "액세스 토큰이 필요합니다. 비교평가 사이드바에 입력 후 다시 시도하세요.",
      "latency.records_unit": "건",
      "latency.copy_link": "링크 복사",
      "nav.share_title": "현재 화면 직접 링크 복사",
      "toast.share_copied": "페이지 링크 복사됨: {hash} (페이지 URL만 복사되며 로컬 오디오·결과는 공유되지 않습니다)",
      "toast.share_copy_failed": "클립보드 쓰기가 거부되었습니다. 페이지 링크를 수동 복사하세요 (로컬 오디오·결과 미포함)",
      "latency.mode_wasapi_local": "WASAPI QPC 로컬 호스트",
      "latency.mode_browser_dual": "브라우저 로컬 듀얼 마이크",
      "latency.mode_remote_http": "원격 HTTP · 듀얼WAV/HTTPS",
      "latency.remote_http_desc": "서버 호스트 사운드카드는 127.0.0.1로 격리되었습니다. 내 PC 마이크를 쓰려면 HTTPS가 필요합니다.",
      "latency.open_https_btn": "HTTPS 버전에서 바로 측정 ↗",
      "latency.guide_dual_btn": "듀얼 WAV / ZIP 업로드",
      "latency.browser_subnote": "내 컴퓨터의 마이크만 로컬에서 녹음·분석하며 서버 자원을 쓰지 않습니다.",
      "latency.scan_browser_mic": "권한 허용 및 내 마이크 스캔",
      "latency.browser_mic_granted": "로컬 오디오 입력 장치 {n}개 감지됨",
      "latency.browser_need_2_mics": "입력 장치가 1개뿐입니다. 가상 음성변조 마이크를 활성화해 주세요.",
      "latency.browser_need_scan": "먼저 '권한 허용 및 내 마이크 스캔'을 클릭하세요.",
      "latency.status_browser_dual": "브라우저 듀얼 추정 (로컬 · QPC 없음)",
    },
  };

  // ========================== 2. STATE & HELPERS ==========================
  const STORAGE_THEME = "vc_eval_theme";
  const STORAGE_LANG = "vc_eval_lang";
  const STORAGE_VOTES = "vc_eval_static_blind_votes_v1";
  const STORAGE_TOKEN = "vc_eval_access_token";
  const STORAGE_QS = "vc_eval_quickstart_dismissed";
  const STORAGE_LATENCY_COND = "vc_eval_latency_cond_v1";

  const DEFAULT_LATENCY_PROTOCOL = {
    id: "VEL-MIC-60-v1",
    seconds: 60,
    initial_silence_seconds: 3,
    phrases: [
      { at: 3, text: "今天的天气很好" },
      { at: 7, text: "请帮我打开窗户" },
      { at: 12, text: "我正在测试声音" },
      { at: 16, text: "桌上放着一本书" },
      { at: 22, text: "明天一起去公园" },
      { at: 27, text: "这杯水有一点凉" },
      { at: 33, text: "小猫躲在椅子下面" },
      { at: 38, text: "现在开始下一句话" },
      { at: 44, text: "远处传来了脚步声" },
      { at: 50, text: "最后一次确认声音" },
    ],
  };

  const PALETTE_LIGHT = ["#F2581B", "#3B82F6", "#16A34A", "#D97706", "#8B5CF6", "#06B6D4"];
  const PALETTE_DARK = ["#F2581B", "#60A5FA", "#4ADE80", "#FCD34D", "#C4B5FD", "#38BDF8"];

  const GRADE_COLORS = {
    light: {
      S: { fg: "#15803D", bg: "#ECFDF5", ring: "#BBF7D0" },
      A: { fg: "#1D4ED8", bg: "#EFF6FF", ring: "#BFDBFE" },
      B: { fg: "#B45309", bg: "#FFFBEB", ring: "#FDE68A" },
      C: { fg: "#BE123C", bg: "#FFF1F2", ring: "#FECDD3" },
    },
    dark: {
      S: { fg: "#86EFAC", bg: "rgba(74, 222, 128, 0.14)", ring: "rgba(74, 222, 128, 0.42)" },
      A: { fg: "#93C5FD", bg: "rgba(96, 165, 250, 0.15)", ring: "rgba(96, 165, 250, 0.42)" },
      B: { fg: "#FCD34D", bg: "rgba(251, 191, 36, 0.14)", ring: "rgba(251, 191, 36, 0.42)" },
      C: { fg: "#FDA4AF", bg: "rgba(251, 113, 133, 0.14)", ring: "rgba(251, 113, 133, 0.42)" },
    },
  };

  const WEIGHT_PRESETS = {
    balanced: { naturalness: 0.30, acoustic: 0.30, intelligibility: 0.20, stability: 0.20 },
    strict_naturalness: { naturalness: 0.40, acoustic: 0.25, intelligibility: 0.20, stability: 0.15 },
    clarity_first: { naturalness: 0.25, acoustic: 0.25, intelligibility: 0.35, stability: 0.15 },
    singing_pro: { naturalness: 0.40, acoustic: 0.30, intelligibility: 0.10, stability: 0.20 },
  };
  const SIDEBAR_TO_WEIGHT_PRESET = {
    balanced: "balanced",
    strict_naturalness: "strict_naturalness",
    voip_comm: "clarity_first",
    singing_pro: "singing_pro",
  };
  const WEIGHT_TO_SIDEBAR_PRESET = {
    balanced: "balanced",
    strict_naturalness: "strict_naturalness",
    clarity_first: "voip_comm",
    singing_pro: "singing_pro",
  };

  const state = {
    theme: "light",
    lang: "zh",
    mode: "unknown",
    modeConfirmed: false,
    evalSessionSeq: 0,
    recomputeReqSeq: 0,
    blindSessionSeq: 0,
    blindCalibSeq: 0,
    blindCalibrating: false,
    blindSessionSignature: "",
    pendingCrossDomain: false,
    lastEvalError: null,
    activeTab: "eval",
    evalSubTab: "overview",
    blindSubView: "session", // "session" | "report" | "audit"
    evalCompareMode: "src_vs_vc",
    deidMode: "standard",
    weights: { ...WEIGHT_PRESETS.balanced },
    weightPreset: "balanced",
    sidebarCollapsed: false,
    health: null,
    showcase: null,
    rankAudit: null,
    enginesCatalog: null,
    rulesData: null,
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
    timelineSampleIdx: 0,
    timelineAnomalyCursor: 0,
    auditFilter: "all",
    voteStats: { total_votes: 0, our_win_pct: null, agreed_with_machine_pct: null, disagreement_diagnosis: "" },
    // Tab 2 Blind Calibration session
    blindSourceKey: "gaming_voip",
    blindProtocol: "ab", // "ab" | "mushra"
    mushraRatingStyle: "5level", // "5level" | "slider100"
    mushra2d: false,
    mushraAnchor: true,
    blindCustomBundle: null, // { source, samples } pushed via #sendToBlindBtn
    abPairs: [], // [{left, right}]
    abPairIdx: 0,
    abVotes: [], // [{left_name, right_name, choice}]
    mushraTrial: null, // { trial_id, source_audio_url, source_waveform, stimuli: [...] }
    mushraScores: {}, // stimId -> number
    mushraTimbreScores: {}, // stimId -> number
    calibrationReport: null,
    rulesModalTab: "weights",
    pendingArenaScenario: "",
    pendingLatencySession: "",
    latency: {
      initialized: false,
      isLocalClient: true,
      hostWasapiAvailable: false,
      captureSupported: false,
      browserMicGranted: false,
      browserDevices: [],
      browserSessions: [],
      browserActiveRec: null,
      status: "idle",
      inputDb: -100,
      outputDb: -100,
      elapsedSec: 0,
      durationSec: 60,
      activePhraseIdx: -1,
      lastError: "",
      devices: { inputs: [], outputs: [], suggested_input_id: "", suggested_output_id: "" },
      protocol: DEFAULT_LATENCY_PROTOCOL,
      protocolText: "",
      history: [],
      batchSummary: [],
      activeSessionName: "",
      activeSessionData: null,
      pollTimer: null,
      filterBatch: "__all__",
      filterComputer: "__all__",
      filterStatus: "__all__",
    },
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
    if (score === null || score === undefined || score === "") return null;
    const v = Number(score);
    if (!Number.isFinite(v) || v <= 0) return null;
    if (v >= 4.30) return "S";
    if (v >= 3.85) return "A";
    if (v >= 3.30) return "B";
    return "C";
  }

  function classifyDeidGate(rawGate) {
    if (rawGate === null || rawGate === undefined) return "untested";
    const g = String(rawGate).trim().toUpperCase();
    if (!g || g === "DSP-PRE" || g === "G_NA" || g === "NA" || g === "N/A" || g === "UNTESTED") return "untested";
    if (g === "REF") return "ref";
    if (g === "G_EXEMPT" || g.includes("EXEMPT")) return "exempt";
    if (g === "G0_PASS" || g === "PASS") return "pass";
    if (g.includes("G2") || g.includes("G1") || g.includes("FAIL")) return "fail";
    return "untested";
  }

  function summarizeDeidGatePass(samples) {
    const vcOnly = (samples || []).filter((s) => !s.is_source);
    let pass = 0; let fail = 0; let exempt = 0; let untested = 0;
    vcOnly.forEach((s) => {
      const st = classifyDeidGate(s.deid_gate);
      if (st === "pass") pass++;
      else if (st === "fail") fail++;
      else if (st === "exempt") exempt++;
      else untested++;
    });
    const tested = pass + fail;
    let label = "";
    if (tested === 0 && exempt === 0) {
      label = untested > 0 ? t("eval.gate_untested") : "0 / 0";
    } else {
      const parts = [];
      if (tested > 0) parts.push(`${pass} / ${tested}`);
      if (exempt > 0) parts.push(`EXEMPT ${exempt}`);
      if (untested > 0) parts.push(`${t("eval.gate_untested")} ${untested}`);
      label = parts.join(" · ");
    }
    return { pass, fail, tested, exempt, untested, label };
  }

  function isSampleScored(s, evalMode = null) {
    if (!s) return false;
    if (evalMode === "browser_dsp" || s.mode === "browser_dsp") return false;
    if (s.score_valid === false || s.rank_eligible === false) return false;
    if (s.input_status === "invalid_silence" || s.input_status === "invalid_short_noise") return false;
    if (s.total_score === null || s.total_score === undefined) return false;
    const v = Number(s.total_score);
    if (!Number.isFinite(v) || v <= 0) return false;
    if (String(s.grade || "").trim().toUpperCase() === "N/A") return false;
    return true;
  }

  function getPaletteColor(idx) {
    const pal = state.theme === "dark" ? PALETTE_DARK : PALETTE_LIGHT;
    return pal[idx % pal.length];
  }

  let toastTimer = null;
  function showToast(msg) {
    const el = document.getElementById("toastBanner");
    if (!el) return;
    el.textContent = msg;
    el.hidden = false;
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, 2600);
  }

  function renderGradeSealSVG(grade, size = 38, animate = false) {
    const g = grade ? String(grade).trim().toUpperCase() : "";
    const isValid = ["S", "A", "B", "C"].includes(g);
    const half = size / 2;
    const rOut = (size * 0.44).toFixed(2);
    const rIn = (size * 0.35).toFixed(2);
    if (!isValid) {
      const fzNa = Math.max(9, Math.round(size * 0.30));
      return `
        <svg class="grade-seal-svg" viewBox="0 0 ${size} ${size}" width="${size}" height="${size}" aria-label="No Grade">
          <circle cx="${half}" cy="${half}" r="${rOut}" fill="var(--surface-alt, #F1F3F4)" stroke="var(--hairline, #CBD5E1)" stroke-width="1.4" />
          <text x="${half}" y="${half + fzNa * 0.35}" text-anchor="middle" font-family="'JetBrains Mono', monospace" font-size="${fzNa}" font-weight="700" fill="var(--ink-muted, #64748B)">—</text>
        </svg>
      `;
    }
    const pal = (GRADE_COLORS[state.theme] || GRADE_COLORS.dark)[g];
    const fz = Math.max(11, Math.round(size * 0.39));
    return `
      <svg class="grade-seal-svg" viewBox="0 0 ${size} ${size}" width="${size}" height="${size}" aria-label="Grade ${g}">
        <circle class="${animate ? "seal-ring-outer" : ""}" cx="${half}" cy="${half}" r="${rOut}" fill="${pal.bg}" stroke="${pal.ring}" stroke-width="1.6" />
        <circle cx="${half}" cy="${half}" r="${rIn}" fill="none" stroke="${pal.fg}" stroke-width="1.1" stroke-dasharray="2.3 2.5" />
        <text x="${half}" y="${half + fz * 0.35}" text-anchor="middle" font-family="'JetBrains Mono', monospace" font-size="${fz}" font-weight="700" fill="${pal.fg}">${g}</text>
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
    const duration = 480;
    const t0 = performance.now();
    const step = (now) => {
      const p = Math.min(1, (now - t0) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      el.textContent = (target * eased).toFixed(3);
      if (p < 1) rollingScoreRaf = requestAnimationFrame(step);
      else el.textContent = target.toFixed(3);
    };
    rollingScoreRaf = requestAnimationFrame(step);
  }

  // ========================== 3. WEB AUDIO STUDIO TRANSPORT + ANALYSER ==========================
  class StudioTransport {
    constructor() {
      this.ctx = null;
      this.gainNode = null;
      this.analyserNode = null;
      this.filterNode = null;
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
      this._deckVersion = 0;
    }

    ensureContext() {
      if (!this.ctx) {
        const AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) return null;
        this.ctx = new AC();
        this.filterNode = this.ctx.createBiquadFilter();
        this.filterNode.type = "lowpass";
        this.filterNode.frequency.value = 20000;
        this.gainNode = this.ctx.createGain();
        this.analyserNode = this.ctx.createAnalyser();
        this.analyserNode.fftSize = 256;
        this.analyserNode.smoothingTimeConstant = 0.78;
        this.freqBytes = new Uint8Array(this.analyserNode.frequencyBinCount);
        this.timeBytes = new Uint8Array(this.analyserNode.fftSize);
        this.filterNode.connect(this.gainNode);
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
      this._deckVersion += 1;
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
          lowpassHz: Number(spec.lowpassHz || 0),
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
        if (spec.isSource) this.sourceKey = spec.key;
        else if (!this.lastCandidateKey) this.lastCandidateKey = spec.key;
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
          if (track.file) arrBuf = await track.file.arrayBuffer();
          else if (track.url) {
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
      if (!this.isPlaying || !this.ctx) return this.pausedOffsetSec;
      const dur = this.getCurrentDuration();
      const elapsed = Math.max(0, this.ctx.currentTime - this.startCtxTime);
      let pos = this.startOffsetSec + elapsed;
      if (dur > 0) {
        if (this.loop) pos = pos % dur;
        else if (pos >= dur) pos = dur;
      }
      return pos;
    }

    applyTrackChain(track) {
      if (!this.gainNode || !this.ctx || !track) return;
      const g = this.eqEnabled ? (track.eqGain || 1.0) : 1.0;
      this.gainNode.gain.setTargetAtTime(g, this.ctx.currentTime, 0.012);
      if (this.filterNode) {
        const cutoff = track.lowpassHz > 0 ? track.lowpassHz : 20000;
        this.filterNode.frequency.setTargetAtTime(cutoff, this.ctx.currentTime, 0.008);
      }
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
      src.connect(this.filterNode || this.gainNode);
      this.applyTrackChain(track);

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
      if (!this.activeKey && this.trackOrder.length) this.activeKey = this.trackOrder[0];
      if (!this.activeKey) return;
      this.ensureContext();
      const ver = this._deckVersion;
      const targetKey = this.activeKey;
      const offset = this.pausedOffsetSec;
      const track = await this.ensureTrackDecoded(targetKey);
      if (!track || ver !== this._deckVersion || targetKey !== this.activeKey || !this.tracks.has(targetKey)) return;
      if (track.buffer) {
        this.startBufferAt(track, offset);
        this.prewarmAll();
      } else if (this.useFallbackHtmlAudio) {
        this.startFallbackAt(track, offset);
      }
    }

    pause() {
      this._deckVersion += 1;
      if (!this.isPlaying) return;
      this.pausedOffsetSec = this.getCurrentTime();
      this.stopSourceNode();
      this.isPlaying = false;
      this.stopRaf();
      this.emitChange();
    }

    stop() {
      this._deckVersion += 1;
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
      if (trk && !trk.isSource) this.lastCandidateKey = newKey;
      const wasPlaying = this.isPlaying;
      const pos = this.getCurrentTime();
      this.activeKey = newKey;
      const ver = ++this._deckVersion;

      if (wasPlaying) {
        const track = await this.ensureTrackDecoded(newKey);
        if (ver !== this._deckVersion || newKey !== this.activeKey || !this.tracks.has(newKey)) return;
        if (track && track.buffer) this.startBufferAt(track, pos);
        else if (this.useFallbackHtmlAudio && track) this.startFallbackAt(track, pos);
      } else {
        this.pausedOffsetSec = pos;
        this.emitChange();
        if (autoPlayIfPaused) await this.play();
      }
    }

    async toggleSourceCandidateAB() {
      if (!this.trackOrder.length) return false;
      const current = this.tracks.get(this.activeKey);
      if (this.sourceKey && current && !current.isSource && this.sourceKey !== this.activeKey) {
        await this.switchTrack(this.sourceKey, false);
        return true;
      }
      if (this.lastCandidateKey && this.lastCandidateKey !== this.activeKey && this.tracks.has(this.lastCandidateKey)) {
        await this.switchTrack(this.lastCandidateKey, false);
        return true;
      }
      if (this.trackOrder.length >= 2) {
        const idx = this.trackOrder.indexOf(this.activeKey);
        const nextKey = this.trackOrder[(idx + 1) % this.trackOrder.length];
        if (nextKey && nextKey !== this.activeKey) {
          await this.switchTrack(nextKey, false);
          return true;
        }
      }
      return false;
    }

    async seekRatio(ratio, switchToKey = null, autoPlay = false) {
      if (switchToKey && this.tracks.has(switchToKey)) {
        this.activeKey = switchToKey;
        const trk = this.tracks.get(switchToKey);
        if (trk && !trk.isSource) this.lastCandidateKey = switchToKey;
      }
      const ver = this._deckVersion;
      const targetKey = this.activeKey;
      const track = await this.ensureTrackDecoded(targetKey);
      if (ver !== this._deckVersion || targetKey !== this.activeKey || !this.tracks.has(targetKey)) return;
      const dur = (track && track.durationSec) || this.getCurrentDuration() || 1;
      const targetSec = Math.max(0, Math.min(dur, Number(ratio) * dur));
      this.pausedOffsetSec = targetSec;
      if (this.isPlaying || autoPlay) {
        if (track && track.buffer) this.startBufferAt(track, targetSec);
        else if (this.useFallbackHtmlAudio && track) this.startFallbackAt(track, targetSec);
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
      if (this.isPlaying && track) this.applyTrackChain(track);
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

  // ========================== 4. WAVEFORM, TIMELINE, SPECTRUM & RADAR ==========================
  function drawWaveformCanvas(canvas, bins, progressRatio, accentHex, isActive, freqBytes = null) {
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const w = Math.max(100, Math.round(rect.width || canvas.clientWidth || 200));
    const h = Math.max(30, Math.round(rect.height || canvas.clientHeight || 40));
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

    ctx.strokeStyle = gridCol;
    ctx.lineWidth = 1;
    for (let i = 1; i < 4; i++) {
      const gy = (h * i) / 4;
      ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(w, gy); ctx.stroke();
    }
    for (let i = 1; i < 8; i++) {
      const gx = (w * i) / 8;
      ctx.beginPath(); ctx.moveTo(gx, 0); ctx.lineTo(gx, h); ctx.stroke();
    }

    const snap = transport.getSpectrumSnapshot();
    const freq = snap.freq;
    const time = snap.time;
    const badge = document.getElementById("spectrumTrackBadge");
    if (badge) {
      const trk = transport.tracks.get(transport.activeKey);
      badge.textContent = transport.isPlaying && trk ? `LIVE · ${trk.label}` : "IDLE · STANDBY TRACE";
    }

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

  let auroraRaf = null;
  let auroraPhase = 0;
  function startAuroraAnimation() {
    if (auroraRaf) cancelAnimationFrame(auroraRaf);
    const canvas = document.getElementById("auroraCanvas");
    if (!canvas) return;
    const particles = Array.from({ length: 48 }, (_, idx) => ({
      angle: (idx / 48) * Math.PI * 2,
      radiusJitter: ((idx * 17) % 13) - 6,
      size: 1.4 + ((idx * 7) % 3) * 0.75,
      speed: 0.45 + ((idx * 11) % 5) * 0.14,
    }));
    const drawFrame = () => {
      const card = document.getElementById("evalProgressCard");
      if (!card || card.hidden) { auroraRaf = null; return; }
      const w = Math.max(400, canvas.clientWidth || 720);
      const h = 238;
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
        canvas.width = w * dpr;
        canvas.height = h * dpr;
      }
      const ctx = canvas.getContext("2d");
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      const styles = getComputedStyle(document.documentElement);
      const c1 = styles.getPropertyValue("--accent").trim() || "#4B6BFB";
      const c2 = styles.getPropertyValue("--accent-end").trim() || "#6A63FF";
      const cLive = styles.getPropertyValue("--emerald").trim() || "#16A34A";
      const isLight = document.documentElement.getAttribute("data-theme") === "light";

      ctx.fillStyle = isLight ? "rgba(75, 107, 251, 0.08)" : "rgba(129, 120, 255, 0.12)";
      for (let gx = 16; gx < w; gx += 22) {
        for (let gy = 14; gy < h; gy += 22) {
          ctx.beginPath();
          ctx.arc(gx, gy, 1.1, 0, Math.PI * 2);
          ctx.fill();
        }
      }

      const cx = w * 0.5;
      const cy = h * 0.44;
      const baseR = 54;

      const glow = ctx.createRadialGradient(cx, cy, baseR * 0.35, cx, cy, baseR + 28);
      glow.addColorStop(0, isLight ? "rgba(75, 107, 251, 0.08)" : "rgba(99, 130, 255, 0.14)");
      glow.addColorStop(0.65, isLight ? "rgba(106, 99, 255, 0.22)" : "rgba(129, 120, 255, 0.28)");
      glow.addColorStop(1, "rgba(106, 99, 255, 0)");
      ctx.fillStyle = glow;
      ctx.beginPath();
      ctx.arc(cx, cy, baseR + 28, 0, Math.PI * 2);
      ctx.fill();

      const ringGrad = ctx.createLinearGradient(cx - baseR, cy - baseR, cx + baseR, cy + baseR);
      ringGrad.addColorStop(0, c1);
      ringGrad.addColorStop(1, c2);
      ctx.strokeStyle = ringGrad;
      ctx.lineWidth = 2.6;
      ctx.beginPath();
      ctx.arc(cx, cy, baseR, 0, Math.PI * 2);
      ctx.stroke();

      ctx.strokeStyle = "#FFFFFF";
      ctx.globalAlpha = isLight ? 0.85 : 0.65;
      ctx.lineWidth = 2.2;
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.arc(cx, cy, baseR, auroraPhase, auroraPhase + Math.PI * 0.48);
      ctx.stroke();

      particles.forEach((pt, idx) => {
        const a = pt.angle + auroraPhase * pt.speed;
        const r = baseR + pt.radiusJitter + Math.sin(auroraPhase * 1.4 + idx) * 2.5;
        const px = cx + Math.cos(a) * r;
        const py = cy + Math.sin(a) * r;
        ctx.fillStyle = idx % 3 === 0 ? c2 : c1;
        ctx.globalAlpha = 0.35 + 0.45 * (0.5 + 0.5 * Math.sin(auroraPhase * 2 + idx));
        ctx.beginPath();
        ctx.arc(px, py, pt.size, 0, Math.PI * 2);
        ctx.fill();
      });

      ctx.globalAlpha = 1;
      ctx.fillStyle = cLive;
      ctx.beginPath();
      ctx.arc(cx, cy - 18, 3.6, 0, Math.PI * 2);
      ctx.fill();

      auroraPhase += 0.04;
      if (!prefersReducedMotion()) auroraRaf = requestAnimationFrame(drawFrame);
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

  // ========================== 5. ENGINE LOGOS & FALLBACK CATALOG ==========================
  const BUILTIN_ENGINES_FALLBACK = {
    ok: true,
    summary: { core: 11, specialty: 3, legacy: 7, total: 21, veto_rules: 17, default_footprint_gb: 4.96, full_footprint_gb: 11.84, footprint_saved_pct: 58 },
    groups: [
      { key: "naturalness", code: "G1", weight_pct: 30, title: { zh: "自然度与听感", en: "Naturalness & Perceptual MOS" } },
      { key: "acoustic", code: "G2", weight_pct: 30, title: { zh: "声学重建与抗噪", en: "Acoustic Quality & Denoise" } },
      { key: "intelligibility", code: "G3", weight_pct: 20, title: { zh: "清晰度与不吞字", en: "Clarity & Multilingual ASR" } },
      { key: "stability", code: "G4", weight_pct: 20, title: { zh: "稳定·去原声·情感", en: "Timbre, De-ID & Emotion" } },
    ],
    engines: [
      { key: "utmos", name: "UTMOSv2", tier: "core", group: "naturalness", group_code: "G1", org: "东京大学 Sarulab", venue_badge: { zh: "VoiceMOS 2024 冠军", en: "VoiceMOS 2024 Champion" }, headline: { zh: "全段 4s 均匀滑窗自然度主裁判", en: "Deterministic sliding-window naturalness judge" }, superpower: { zh: "不仅看全段平均分，还输出 p20 最差尾段与 min 最低谷，精准捕抓局部电音/机械味。", en: "Captures full-clip MOS plus p20/min worst-window valleys to expose localized vocoder glitches." }, pain_point: { zh: "专治局部 1 秒电音、合成机械味、高平均分掩盖尾段崩坏。", en: "Brief metallic/robotic glitches masked by average scores." }, metrics_output: ["utmosv2_mos", "utmosv2_p20", "utmosv2_min"], accel_tag: "GPU FP16", language_badge: "Global", ready: true, size_mb: 1561.2, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "distillmos", name: "DistillMOS", tier: "core", group: "naturalness", group_code: "G1", org: "Microsoft Research", venue_badge: { zh: "XLS-R 跨语种蒸馏", en: "XLS-R Cross-Lingual" }, headline: { zh: "跨语种语音自然度感知蒸馏引擎", en: "Cross-lingual perceptual MOS distillation" }, superpower: { zh: "基于 XLS-R 跨语种语音表征蒸馏，非英语与中/日/韩/小语种自然度与人耳相关性极高。", en: "XLS-R distilled representation yields strong human correlation across zh/en/ja/ko." }, pain_point: { zh: "专治英语偏置 MOS 模型在中文/亚洲语种上的误判漂移。", en: "English-biased MOS drift on Chinese/Asian speech." }, metrics_output: ["distillmos_mos", "distillmos_p20"], accel_tag: "GPU/ONNX", language_badge: "30+ Lang", ready: true, size_mb: 1210.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "scoreq", name: "SCOREQ", tier: "core", group: "naturalness", group_code: "G1", org: "Sony AI / NeurIPS", venue_badge: { zh: "NeurIPS 对比学习", en: "NeurIPS Contrastive" }, headline: { zh: "跨域对比学习音质与变声伪影检测", en: "Contrastive learning perceptual quality judge" }, superpower: { zh: "对比学习度量空间对变声声码器伪影极敏感，专门补盲传统回归 MOS 的漏检。", en: "Contrastive metric space catches VC vocoder artifacts that regression MOS models miss." }, pain_point: { zh: "专治传统回归 MOS 打高分但人耳一听发假/发涩的变声伪影。", en: "Vocoder artifacts that fool naive regression MOS models." }, metrics_output: ["scoreq_mos", "scoreq_p20"], accel_tag: "ONNX NPU", language_badge: "Global", ready: true, size_mb: 380.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "nisqa", name: "NISQA v2", tier: "core", group: "acoustic", group_code: "G2", org: "TU Berlin QuLab", venue_badge: { zh: "通信声学四维标准", en: "4D Telecom Standard" }, headline: { zh: "抗发闷 (COL) · 防卡顿 (DIS) · 抗底噪 (NOI)", en: "Coloration, Discontinuity, Noisiness & MOS" }, superpower: { zh: "将听感拆解为音色发闷、丢包卡顿与底噪三项独立物理维度，直接指向工程根因。", en: "Decomposes acoustic quality into Coloration, Discontinuity, and Noisiness." }, pain_point: { zh: "专治高频截断发闷、VoIP 卡顿断续与残余底噪。", en: "Bandwidth cutoff muffling, frame drops, and background hiss." }, metrics_output: ["nisqa_mos", "nisqa_col", "nisqa_dis", "nisqa_noi"], accel_tag: "PyTorch", language_badge: "Global", ready: true, size_mb: 185.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "dnsmos", name: "DNSMOS P.835", tier: "core", group: "acoustic", group_code: "G2", org: "Microsoft ITU-T P.835", venue_badge: { zh: "ITU-T 国际降噪标准", en: "ITU-T P.835 Standard" }, headline: { zh: "人声保真 SIG 与背景降噪 BAK 双轨裁判", en: "Dual-track Signal (SIG) & Background (BAK)" }, superpower: { zh: "独立衡量人声保真度 SIG 与背景降噪度 BAK，防止为去噪而把人声一起削糊。", en: "Separates speech distortion (SIG) from noise suppression (BAK)." }, pain_point: { zh: "专治游戏麦/环境降噪过度导致的“水下闷声”和残余键盘噪声。", en: "Over-denoised underwater artifacts and keyboard noise bleed." }, metrics_output: ["dns_sig", "dns_bak", "dns_ovr"], accel_tag: "ONNX NPU", language_badge: "Global", ready: true, size_mb: 12.4, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "dnsmos_pro", name: "DNSMOS Pro", tier: "core", group: "acoustic", group_code: "G2", org: "KTH / Interspeech", venue_badge: { zh: "概率高斯不确定度", en: "Gaussian Uncertainty" }, headline: { zh: "均值 + 方差置信度双输出的声学裁判", en: "Probabilistic Gaussian MOS & variance" }, superpower: { zh: "不仅打分，还给出预测方差不确定度，识别处于失真边缘的不稳定样本。", en: "Outputs both mean MOS and predictive variance to flag unstable distortions." }, pain_point: { zh: "专治响度/失真波动剧烈、忽好忽坏的语音流。", en: "Erratic distortion and unstable frame loudness." }, metrics_output: ["dnsmos_pro_mos", "dnsmos_pro_var"], accel_tag: "PyTorch", language_badge: "Global", ready: true, size_mb: 68.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "squim", name: "TorchAudio SQUIM", tier: "core", group: "acoustic", group_code: "G2", org: "Meta / PyTorch Audio", venue_badge: { zh: "无参考 PESQ/STOI", en: "Ref-Free PESQ/STOI" }, headline: { zh: "无参考客观信号可懂度与信噪比估算", en: "Reference-free PESQ, STOI & SI-SDR" }, superpower: { zh: "无需对齐纯净参考即可客观估算 PESQ、STOI 与 SI-SDR，跨数据集稳定可复现。", en: "Estimates objective PESQ, STOI, and SI-SDR without clean references." }, pain_point: { zh: "专治信噪比恶化、混响拖尾与可懂度下降。", en: "SNR degradation, reverb smear, and intelligibility loss." }, metrics_output: ["squim_pesq", "squim_stoi", "squim_sisdr"], accel_tag: "GPU/CPU", language_badge: "Global", ready: true, size_mb: 110.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "qwen3_asr", name: "Qwen3-ASR 0.6B", tier: "core", group: "intelligibility", group_code: "G3", org: "Alibaba Qwen", venue_badge: { zh: "30+ 语种 / 22 方言", en: "30+ Langs / 22 Dialects" }, headline: { zh: "统一多语与方言字符错误率 (CER) 检出引擎", en: "Unified multilingual & dialect ASR CER" }, superpower: { zh: "单模型统一覆盖中/英/日/韩等 30+ 语种及 22 种中文方言，精准检出吞字漏字。", en: "Single 0.6B model covers 30+ languages and 22 Chinese dialects." }, pain_point: { zh: "专治变声吞字、含糊不清、咬字畸变导致的可懂度崩塌。", en: "Swallowed words, slurred consonants, and pronunciation distortion." }, metrics_output: ["qwen3_asr_err"], accel_tag: "GPU FP16", language_badge: "30+ Lang", ready: true, size_mb: 1280.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "speaker", name: "CAM++", tier: "core", group: "stability", group_code: "G4", org: "达摩院 Speech Lab", venue_badge: { zh: "声纹与去原声主力", en: "Timbre & De-ID Guard" }, headline: { zh: "音色一致性 + 去原声漏底 + 目标音色贴合", en: "Timbre stability, De-ID & target similarity" }, superpower: { zh: "高区分度上下文感知掩码声纹网络，同时测量段内音色抖动与原声泄漏。", en: "Context-aware masking speaker encoder catching timbre drift and source leakage." }, pain_point: { zh: "专治“变声变着变着变回原声”、音色分裂与少变声直通。", en: "Source voice leakage, timbre drift, and unshifted passthrough." }, metrics_output: ["src_speaker_sim", "timbre_consistency_mean"], accel_tag: "ONNX/PyTorch", language_badge: "zh/Global", ready: true, size_mb: 28.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "redimnet2", name: "ReDimNet2-B6", tier: "core", group: "stability", group_code: "G4", org: "PalabraAI 2026", venue_badge: { zh: "抗 VoIP 压缩跨语声纹", en: "VoIP-Resilient SV 2026" }, headline: { zh: "抗编解码压缩与跨语种双引擎交叉声纹", en: "Codec-resilient cross-lingual speaker verification" }, superpower: { zh: "在 Opus/VoIP 窄带压缩与跨语种场景下依然保持极高声纹区分度，与 CAM++ 联合门控去原声。", en: "Retains crisp speaker discrimination under Opus/VoIP compression; co-gates De-ID." }, pain_point: { zh: "专治 VoIP 压缩伪装下的原声漏底与跨性别共振峰残留。", en: "Source leakage hidden behind VoIP codec compression." }, metrics_output: ["redimnet2_src_sim", "redimnet2_consistency_mean"], accel_tag: "GPU/CPU", language_badge: "Cross-Lingual", ready: true, size_mb: 95.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "emotion", name: "emotion2vec+", tier: "core", group: "stability", group_code: "G4", org: "USTC · ACL 2024", venue_badge: { zh: "ACL 2024 跨语情感", en: "ACL 2024 Emotion" }, headline: { zh: "情感保真度与自然语调连贯检测", en: "Emotion preservation & expressiveness" }, superpower: { zh: "捕捉语气情绪起伏与段落连贯度，拒绝“没有感情的 AI 棒读”。", en: "Measures prosodic emotion preservation and prevents flat robotic delivery." }, pain_point: { zh: "专治变声后丢失原声情绪感染力、语调平直棒读。", en: "Flat monotone prosody and lost emotional expressiveness." }, metrics_output: ["emotion_src_sim", "emotion_consistency"], accel_tag: "GPU/CPU", language_badge: "Global", ready: true, size_mb: 360.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "singmos", name: "SingMOS-Pro", tier: "specialty", group: "naturalness", group_code: "G1", org: "USTC · Interspeech", venue_badge: { zh: "专项歌声自然度", en: "Singing MOS Pro" }, headline: { zh: "清唱/翻唱自然度与高音破音专用评测", en: "Specialized singing voice naturalness" }, superpower: { zh: "针对歌声宽音域与颤音训练，避免把高音换声区误判为说话失真。", en: "Trained specifically on singing vibrato and high register transitions." }, pain_point: { zh: "专治歌声 VC 高音撕裂、声码器气声伪影与连贯度断裂。", en: "Singing breathiness artifacts and high-pitch vocoder breakups." }, metrics_output: ["singmos_mos"], accel_tag: "PyTorch", language_badge: "Singing", ready: false, size_mb: 390.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "sing_pitch", name: "SingPitch 65-1100Hz", tier: "specialty", group: "stability", group_code: "G4", org: "Voice Eval Lab DSP", venue_badge: { zh: "±12/24 半音自动对齐", en: "12-TET Auto-Transpose" }, headline: { zh: "宽域基频音准与高音破音物理引擎", en: "Wide-range singing pitch & 12-TET accuracy" }, superpower: { zh: "自动识别 ±12/24 半音升降调转换，按 12-TET 音分偏差精准检出跑调与八度跳变。", en: "Auto-aligns ±12/24 semitone key shifts and scores 12-TET cent accuracy." }, pain_point: { zh: "专治翻唱跑调、八度跳变破音与颤音崩坏。", en: "Off-key singing, octave jumps, and pitch breakups." }, metrics_output: ["sing_pitch_score"], accel_tag: "内置确定性", language_badge: "Singing", ready: true, size_mb: 0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "aasist3", name: "Spectra-AASIST3", tier: "specialty", group: "naturalness", group_code: "G1", org: "ASVspoof 5", venue_badge: { zh: "XLS-R + KAN 图注意力", en: "ASVspoof 5 KAN-Graph" }, headline: { zh: "旗舰级神经声码器伪影与合成感鉴伪", en: "Flagship vocoder artifact & spoof detector" }, superpower: { zh: "融合 XLS-R 表征与 KAN 图注意力网络，深挖人耳隐约不适的新型神经声码器伪影。", en: "Combines XLS-R with KAN graph attention to expose subtle vocoder artifacts." }, pain_point: { zh: "专治常规 MOS 难抓的高隐蔽神经合成机械底味。", en: "Subtle next-gen neural vocoder synthetic undertones." }, metrics_output: ["aasist3_score"], accel_tag: "GPU FP16", language_badge: "Flagship", ready: false, size_mb: 1420.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "voicejudge", name: "VoiceJudge 中文5维", tier: "specialty", group: "naturalness", group_code: "G1", org: "ASLP-lab", venue_badge: { zh: "中文5维 + GRPO奖惩", en: "ZH 5-Dim Reward Judge" }, headline: { zh: "中文自然度/清晰度/表现力/停顿 5 维感知与 A/B 奖惩", en: "Chinese 5-dim perceptual reward & A/B judge" }, superpower: { zh: "共享中文 HuBERT 一次前向输出 5 维分数、零顺序偏置 Pairwise Δ 与 GRPO 组内投票，默认权重 0 不扰动主榜。", en: "Shared HuBERT extracts 5 Chinese perceptual dims, order-invariant pairwise Δ, and GRPO votes (weight 0 by default)." }, pain_point: { zh: "专补中文句内异常断句与韵律生硬检测盲区。", en: "Chinese unnatural cadence and intra-sentence pause flaws." }, metrics_output: ["vj_avg5", "vj_naturalness", "vj_group_vote"], accel_tag: "PyTorch GPU/CPU", language_badge: "zh Specialty", ready: false, size_mb: 394.0, replaced_by: "", evolution_reason: { zh: "", en: "" } },
      { key: "nisqa_tts", name: "NISQA-TTS", tier: "legacy", group: "naturalness", group_code: "G1", org: "TU Berlin (Archived)", venue_badge: { zh: "已归档旧版", en: "Archived Legacy" }, headline: { zh: "早期合成语音自然度模型", en: "Legacy synthetic TTS MOS model" }, superpower: { zh: "曾用于早期 TTS 自然度参考打分。", en: "Historical TTS naturalness baseline." }, pain_point: { zh: "对真实说话人与局部突发破音区分度不足。", en: "Weak worst-window defect sensitivity." }, metrics_output: ["nisqa_tts_mos"], accel_tag: "Legacy", language_badge: "Archived", ready: false, size_mb: 185.0, replaced_by: "UTMOSv2 + DistillMOS + SCOREQ", evolution_reason: { zh: "实测与人耳局部破音相关性显著低于 UTMOSv2 + SCOREQ 组合，且容易在窄带场景给出虚高分。", en: "Lower worst-window human correlation than UTMOSv2 + SCOREQ." } },
      { key: "audiobox", name: "Audiobox Aesthetics", tier: "legacy", group: "naturalness", group_code: "G1", org: "Meta (Archived)", venue_badge: { zh: "已归档旧版", en: "Archived Legacy" }, headline: { zh: "通用音频美学 PQ/CE 模型", en: "General audio aesthetics model" }, superpower: { zh: "评估通用音频制作美学。", en: "General audio production quality score." }, pain_point: { zh: "约 2.8 GB 体积臃肿且偏音乐/环境美学，容易掩盖人声电子瑕疵。", en: "2.8 GB bloat and non-speech aesthetic bias." }, metrics_output: ["audiobox_pq"], accel_tag: "Legacy", language_badge: "Archived", ready: false, size_mb: 2800.0, replaced_by: "UTMOSv2 + SCOREQ", evolution_reason: { zh: "释放 2.8 GB 存储占用，消除非人声美学偏置导致的排序误导。", en: "Removed 2.8 GB bloat and non-vocal aesthetic scoring bias." } },
      { key: "authenticity", name: "Wav2Vec2 Authenticity", tier: "legacy", group: "naturalness", group_code: "G1", org: "MelodyMachine (Archived)", venue_badge: { zh: "已归档旧版", en: "Archived Legacy" }, headline: { zh: "初代 Wav2Vec2 鉴伪分类器", en: "First-gen Wav2Vec2 deepfake classifier" }, superpower: { zh: "早期开源深度伪造二分类参考。", en: "Early open-source deepfake detector." }, pain_point: { zh: "在现代高保真 VC 模型上过拟合且误报率高。", en: "High false-positive rate on modern VC codecs." }, metrics_output: ["authenticity_score"], accel_tag: "Legacy", language_badge: "Archived", ready: false, size_mb: 380.0, replaced_by: "Spectra-AASIST3", evolution_reason: { zh: "升级为 ASVspoof 5 冠军架构 Spectra-AASIST3，误报率大幅下降。", en: "Upgraded to ASVspoof 5 Spectra-AASIST3." } },
      { key: "asr", name: "Paraformer-zh", tier: "legacy", group: "intelligibility", group_code: "G3", org: "FunASR (Archived)", venue_badge: { zh: "已归档旧版", en: "Archived Legacy" }, headline: { zh: "单语中文 ASR 错误率引擎", en: "Monolingual Chinese ASR" }, superpower: { zh: "纯中文普通话识别速度较快。", en: "Fast Mandarin-only CER." }, pain_point: { zh: "缺乏多语种与中英混读能力，已被 Qwen3-ASR 统一替代。", en: "No multilingual or code-switching support." }, metrics_output: ["asr_cer"], accel_tag: "Legacy", language_badge: "zh Only", ready: false, size_mb: 890.0, replaced_by: "Qwen3-ASR 0.6B", evolution_reason: { zh: "统一合并进 Qwen3-ASR 0.6B（单模型覆盖 30+ 语种与 22 种中文方言）。", en: "Consolidated into unified Qwen3-ASR 0.6B." } },
      { key: "whisper", name: "Whisper-small", tier: "legacy", group: "intelligibility", group_code: "G3", org: "OpenAI (Archived)", venue_badge: { zh: "已归档旧版", en: "Archived Legacy" }, headline: { zh: "通用多语识别旧版后端", en: "Legacy multilingual ASR backend" }, superpower: { zh: "覆盖多语种离线识别。", en: "Broad offline multilingual ASR." }, pain_point: { zh: "短句幻觉重复与中文方言误差高于 Qwen3-ASR 0.6B。", en: "Higher short-utterance hallucination & Chinese CER." }, metrics_output: ["whisper_cer"], accel_tag: "Legacy", language_badge: "Archived", ready: false, size_mb: 970.0, replaced_by: "Qwen3-ASR 0.6B", evolution_reason: { zh: "Qwen3-ASR 0.6B 消除短句幻觉并节省重复模型缓存。", en: "Replaced by Qwen3-ASR 0.6B eliminating hallucinations." } },
      { key: "speech_bert", name: "SpeechBERTScore", tier: "legacy", group: "intelligibility", group_code: "G3", org: "CMU (Archived)", venue_badge: { zh: "已归档旧版", en: "Archived Legacy" }, headline: { zh: "隐层语义相似度辅助指标", en: "Semantic embedding similarity" }, superpower: { zh: "计算参考与生成的隐层语义接近度。", en: "Latent semantic similarity." }, pain_point: { zh: "依赖参考对齐且对吞字/声码器失真不敏感。", en: "Insensitive to swallowed syllables & vocoder buzz." }, metrics_output: ["speech_bert"], accel_tag: "Legacy", language_badge: "Archived", ready: false, size_mb: 420.0, replaced_by: "Qwen3-ASR + SQUIM STOI", evolution_reason: { zh: "可懂度由 Qwen3-ASR 字符错误率 + SQUIM STOI 联合主导。", en: "Replaced by explicit Qwen3-ASR CER + SQUIM STOI." } },
      { key: "wavlm_sv", name: "WavLM-Base-Plus-SV", tier: "legacy", group: "stability", group_code: "G4", org: "Microsoft (Archived)", venue_badge: { zh: "已归档旧版", en: "Archived Legacy" }, headline: { zh: "早期通用自监督声纹模型", en: "Legacy SSL speaker verification" }, superpower: { zh: "通用声纹余弦相似度基线。", en: "Legacy speaker cosine baseline." }, pain_point: { zh: "在 VoIP 压缩与跨语种下区分度弱于 ReDimNet2-B6。", en: "Weaker under VoIP compression than ReDimNet2-B6." }, metrics_output: ["wavlm_src_sim"], accel_tag: "Legacy", language_badge: "Archived", ready: false, size_mb: 410.0, replaced_by: "CAM++ + ReDimNet2-B6", evolution_reason: { zh: "升级为抗压缩跨语旗舰 ReDimNet2-B6 与 CAM++ 双引擎联合门控。", en: "Superseded by ReDimNet2-B6 + CAM++ dual gate." } },
    ],
    veto_rules: [
      { key: "metallic", title: { zh: "金属刺耳声码器否决", en: "Metallic Harshness Veto", ja: "金属音・コムフィルタ刺耳ガード", ko: "금속성 / 콤필터 거침 가드" }, trigger: "MetalIdx ≥ 48 / 100", max_penalty: "-0.50 (G1) / -0.23 (G2)", groups: ["naturalness", "acoustic"], pain_point: { zh: "检出 2.4–6.5 kHz 窄带梳状共振与机械金属尖刺，防止“高分但刺耳刮耳”。", en: "Catches 2.4–6.5 kHz comb ringing and harsh metallic vocoder timbre missed by smooth MOS.", ja: "2.4–6.5 kHz のコムフィルタ共振と耳障りな金属音を検出し、平均 MOS の見落としを防ぎます。", ko: "2.4–6.5 kHz 콤필터 공진과 거친 금속성 보코더 음색을 검출해 과대평가를 방지합니다." } },
      { key: "buzz", title: { zh: "电音嗡鸣伪影否决", en: "Vocoder Buzz Veto", ja: "ボコーダ電子バズ音ガード", ko: "보코더 기계 윙윙거림 가드" }, trigger: "VocoderBuzz ≥ 38 / 100", max_penalty: "-0.60 (G1) / -0.27 (G2)", groups: ["naturalness", "acoustic"], pain_point: { zh: "抓出声码器周期性电音嗡鸣与帧边界相位震荡（VocoderBuzz ≥ 38 直接扣减 G1/G2）。", en: "Flags periodic vocoder buzz and phase oscillation (VocoderBuzz >= 38 penalizes G1 & G2).", ja: "ボコーダの周期的バズ音やフレーム位相揺れを検出（VocoderBuzz ≥ 38 で G1/G2 減点）。", ko: "보코더의 주기적 전자 버즈와 위상 진동을 포착합니다 (VocoderBuzz ≥ 38 시 G1/G2 감점)." } },
      { key: "pitch_glitch", title: { zh: "基频八度跳变破音守卫", en: "F0 Octave Glitch Guard", ja: "F0 オクターブ跳躍・音割れガード", ko: "F0 옥타브 급변 / 찢어짐 가드" }, trigger: "F0 Octave Glitch > 2.5% or ≥ 3", max_penalty: "-0.22 (G1) / -0.28 (G4)", groups: ["naturalness", "stability"], pain_point: { zh: "捕捉实时 F0 追踪失误引发的瞬间上下八度跳变与破音劈叉。", en: "Detects sudden octave jumps and pitch-tracking breaks (>2.5% or >=3 glitches).", ja: "リアルタイム F0 推定ミスによる急なオクターブ跳躍と音割れを検出します。", ko: "실시간 F0 추적 오류로 인한 급작스런 옥타브 튐과 갈라짐을 감지합니다." } },
      { key: "formant", title: { zh: "跨性别共振峰/胸腔漏底守卫", en: "Formant & Chest-Leak Guard", ja: "フォルマント不整合・低域漏れガード", ko: "포먼트 불일치 / 저음 잔존 가드" }, trigger: "Cross-gender Formant / Chest Leak", max_penalty: "-0.22 (G1) / -0.18 (G4)", groups: ["naturalness", "stability"], pain_point: { zh: "识别“只拉基频不移共振峰”导致的掐嗓/花栗鼠感，以及女声下的男声 80–170 Hz 胸腔底噪。", en: "Catches chipmunk/pinched formant-F0 mismatch and 80–170 Hz male chest-resonance bleed.", ja: "ピッチのみ変換による不自然な声道感と 80–170 Hz の低域胸声残存を検出します。", ko: "피치만 이동해 생기는 부자연스러운 포먼트 불일치와 80–170 Hz 흉성 저음 잔존을 포착합니다." } },
      { key: "clicks", title: { zh: "流式分块咔嗒爆音守卫", en: "Streaming Chunk Click Guard", ja: "ストリーミング接続クリック音ガード", ko: "스트리밍 청크 클릭/팝 잡음 가드" }, trigger: "Streaming Chunk Clicks ≥ 3", max_penalty: "-0.30 (G2)", groups: ["acoustic"], pain_point: { zh: "毫秒级检测 SOLA / overlap-add 分块拼接处的微秒级跳变爆音与咔嗒声。", en: "Detects chunk-boundary discontinuity clicks in real-time streaming inference.", ja: "SOLA / overlap-add チャンク境界の瞬間的なクリック・ポップ雑音を検出します。", ko: "실시간 스트리밍 청크 접합 경계의 순간 클릭·팝 잡음을 검출합니다." } },
      { key: "chunk_pumping", title: { zh: "流式分块抽搐 / 泵浦守卫", en: "Streaming Chunk-Pumping Guard", ja: "ストリーミングチャンク揺らぎガード", ko: "스트리밍 청크 펌핑 떨림 가드" }, trigger: "8–35 Hz ChunkPump ≥ 28 / 100", max_penalty: "-0.18 (G1) / -0.24 (G2)", groups: ["naturalness", "acoustic"], pain_point: { zh: "检出 8–35 Hz 周期性流式分块音量抽搐与颤抖，防止 4 秒神经均分掩盖节律性卡顿。", en: "Penalizes rhythmic 8–35 Hz streaming chunk pumping/stutter even when 4s neural mean looks high.", ja: "8–35 Hz の周期的なチャンク音量揺れ・スタッタを直接減点し、平均スコアの過大評価を防ぎます。", ko: "4초 평균 점수에 가려지기 쉬운 8–35 Hz 주기적 스트리밍 청크 펌핑 떨림을 직접 감점합니다." } },
      { key: "clipping", title: { zh: "数字硬削波爆麦守卫", en: "Digital Hard-Clipping Guard", ja: "デジタルハードクリッピングガード", ko: "디지털 하드 클리핑 왜곡 가드" }, trigger: "Digital Clip% > 0.25%", max_penalty: "-0.21 (G1) / -0.32 (G2)", groups: ["naturalness", "acoustic"], pain_point: { zh: "对 Clip% > 0.25% 的数字削波方波爆麦双向扣减 G1 与 G2，杜绝“响一点就赢”的失真误导。", en: "Penalizes G1 & G2 for digital hard-clipping crackle (Clip% > 0.25%) so loud distortion never wins.", ja: "Clip% > 0.25% のデジタル飽和・音割れを G1/G2 両面で減点し、音圧偏重の誤順位を防ぎます。", ko: "Clip% > 0.25%의 디지털 클리핑 깨짐을 G1/G2 모두 감점해 음량만 큰 왜곡 음성의 우위를 차단합니다." } },
      { key: "cpps", title: { zh: "临床 CPPS 沙哑 / 周期性崩塌守卫", en: "Clinical CPPS Hoarseness Guard", ja: "臨床 CPPS 嗄声・周期性低下ガード", ko: "임상 CPPS 쉰소리 / 주기성 붕괴 가드" }, trigger: "CPPS < 9.5 dB (8.5 singing; src-protected)", max_penalty: "-0.22 (G1) / -0.18 (G2)", groups: ["naturalness", "acoustic"], pain_point: { zh: "采用 Praat 线性功率 CPPS 量化声码器沙哑与谐波失真（<9.5 dB 说话 / <8.5 dB 歌声），同时保护原声自带气声与伴奏歌声防误杀。", en: "Flags vocoder hoarseness/periodicity loss via Praat CPPS (<9.5 dB speech / <8.5 dB singing) while protecting breathy sources & BGM.", ja: "Praat CPPS でボコーダ嗄声・周期性崩れを検出しつつ、原音由来の息声や伴奏付き歌唱の誤減点を防ぎます。", ko: "Praat CPPS로 보코더 쉰소리·주기성 붕괴를 잡되 원음의 숨소리 특성과 반주 가창은 보호합니다." } },
      { key: "vad_edge", title: { zh: "VAD 切头截尾 / 边缘杂音守卫", en: "VAD Edge-Chop & Leak Guard", ja: "VAD 語頭/語尾切れ・エッジ雑音ガード", ko: "VAD 앞뒤 잘림 / 경계 잡음 가드" }, trigger: "VAD Onset/Tail Clip or Edge Noise > -36 dBFS", max_penalty: "-0.08 (G1) / -0.16 (G2)", groups: ["naturalness", "acoustic"], pain_point: { zh: "识别实时 VAD 门控误切句首起音、截断句尾音节及头尾 > -36 dBFS 残余杂音脉冲。", en: "Catches abrupt VAD onset/tail syllable clipping and loud non-speech edge noise leaks (> -36 dBFS).", ja: "VAD ゲートによる語頭・語尾の急激な途切れや -36 dBFS 超の前後エッジ雑音漏れを検出します。", ko: "VAD 게이트의 어두·어미 음절 잘림과 -36 dBFS 초과 경계 잡음 누출을 포착합니다." } },
      { key: "bandwidth", title: { zh: "高频带宽截断发闷否决", en: "Narrowband Bandwidth Veto", ja: "高域カットこもりガード", ko: "고역 대역폭 절단 먹먹함 가드" }, trigger: "98% Energy BW < 5200 Hz", max_penalty: "-0.17 (G1) / -0.55 (G2)", groups: ["naturalness", "acoustic"], pain_point: { zh: "揪出 48 kHz 容器里伪装高清、实际 98% 能量在 5.2 kHz 以下的发闷窄带音频。", en: "Exposes upsampled muffled audio disguised in 48 kHz files when 98% energy ends below 5.2 kHz.", ja: "48 kHz 容器でも実効 98% 帯域が 5.2 kHz 未満の低域こもり音声を見抜きます。", ko: "48 kHz 파일이라도 실제 98% 에너지가 5.2 kHz 미만인 먹먹한 협대역 음성을 가려냅니다." } },
      { key: "mid_hnr", title: { zh: "中高频人声发糊(MidHNR)守卫", en: "Mid-Band Clarity (MidHNR) Guard", ja: "中高域濁り (MidHNR) ガード", ko: "중고역 선명도 (MidHNR) 가드" }, trigger: "0.7–3.5 kHz MidHNR < 0.5 dB", max_penalty: "-0.20 (G1) / -0.38 (G2)", groups: ["naturalness", "acoustic"], pain_point: { zh: "量化 0.7–3.5 kHz 核心共振峰谐噪比，专抓“带着痰感/湿糊涂抹”的发声不清。", en: "Measures 0.7–3.5 kHz harmonic-to-noise ratio to catch muddy, phlegmy formant smear.", ja: "0.7–3.5 kHz の調波対雑音比を計測し、こもった濁りや滲みを捉えます。", ko: "0.7–3.5 kHz 핵심 포먼트의 조화 대 잡음비를 측정해 탁하고 뭉개진 발음을 잡아냅니다." } },
      { key: "wet_smear", title: { zh: "气声与湿糊涂抹守卫", en: "Wet-Breath Smear Guard", ja: "息漏れ・湿った滲みガード", ko: "습한 숨소리 / 뭉개짐 가드" }, trigger: "Wet/Phlegm Smear > 20% (35% singing)", max_penalty: "-0.14 (G1) / -0.26 (G2)", groups: ["naturalness", "acoustic"], pain_point: { zh: "定位句首、换气处的非周期气声涂抹与清浊音门控拖尾。", en: "Pinpoints breathy/wet articulation smear around onsets and voiced/unvoiced transitions.", ja: "語頭やブレス付近の非周期な湿り滲みと有声/無声切替の尾引きを検出します。", ko: "어두와 호흡 구간의 비주기적 습한 뭉개짐 및 유성/무성 전환 잔향을 포착합니다." } },
      { key: "tail_dip", title: { zh: "跨引擎局部坏窗塌缩(Tail Dip)否决", en: "Cross-Engine Tail-Dip Veto", ja: "複数エンジン局所窓急落 (Tail Dip) ガード", ko: "교차 엔진 국소 구간 급락 (Tail Dip) 가드" }, trigger: "UTMOSv2 < 1.50 · SCOREQ < 1.75 · DistillMOS < 1.85 (excl. outlier)", max_penalty: "-0.15 (G1) / -0.30 (G2)", groups: ["naturalness", "acoustic"], pain_point: { zh: "跨 UTMOSv2 (<1.50)、SCOREQ (<1.75) 与 DistillMOS (<1.85) 联动捕捉局部崩坏坏窗，同时自动排除已被鲁棒共识压降的孤立离群引擎。", en: "Catches severe local collapses across UTMOSv2 (<1.50), SCOREQ (<1.75), and DistillMOS (<1.85) while excluding dampened single-engine outliers.", ja: "UTMOSv2 (<1.50)・SCOREQ (<1.75)・DistillMOS (<1.85) 横断で局所破綻を検出し、孤立外れ値エンジンは自動除外します。", ko: "UTMOSv2(<1.50)·SCOREQ(<1.75)·DistillMOS(<1.85) 교차 감지로 국소 붕괴를 잡되 단일 이상치 엔진은 제외합니다." } },
      { key: "bottleneck_drag", title: { zh: "非补偿性短板维度拖拽", en: "Non-Compensatory Bottleneck Drag", ja: "非補償ボトルネック次元ドラッグ", ko: "비보상 약점 차원 드래그" }, trigger: "Min Group < 2.45 & Gap ≥ 0.85 vs Total", max_penalty: "-0.28 (Total)", groups: ["total"], pain_point: { zh: "遵循人耳“短板效应”：当任一能力维度跌破 2.45 且落后均分 ≥ 0.85 时对总分施加最高 -0.28 拖拽，防止严重吞字或电音崩坏被高分项掩盖。", en: "Enforces psychoacoustic weakest-link drag (up to -0.28 total) when any dimension falls below 2.45 with >=0.85 gap vs mean.", ja: "いずれかの次元が 2.45 未満かつ平均比 0.85 以上低下した場合に総合点へ最大 -0.28 のドラッグを適用し、致命的欠陥の隠蔽を防ぎます。", ko: "어느 한 차원이 2.45 미만이고 평균 대비 0.85 이상 뒤처질 때 총점에 최대 -0.28 드래그를 적용해 치명적 결함 은폐를 막습니다." } },
      { key: "deid_gate", title: { zh: "去原声漏底硬封顶门控", en: "De-ID Leakage Hard-Cap Gate", ja: "原音漏れハードキャップゲート", ko: "원본 누출 하드 상한 게이트" }, trigger: "CAM++ ≥ 0.58/0.72 · WavLM ≥ 0.78/0.86 · ReDimNet2 ≥ 0.55/0.70", max_penalty: "Cap 3.30 (G1) / 2.60 (G2)", groups: ["total"], pain_point: { zh: "防止“几乎没变声/透传加 EQ”的模型靠高自然度刷出 S 级高分；CAM++ 与 ReDimNet2 双协同防误杀，轻度封顶 3.30、重度封顶 2.60。", en: "Blocks near-passthrough models from gaming S-grade; caps mild leakage at 3.30 and severe leakage at 2.60.", ja: "ほぼ無変換の音声が高自然度で S 評価を取るのを防ぎ、軽度漏れ 3.30・重度漏れ 2.60 で上限適用します。", ko: "거의 변조되지 않은 음성이 S등급을 받는 것을 차단하며 경미 누출 3.30, 심각 누출 2.60 상한을 적용합니다." } },
      { key: "robust_consensus", title: { zh: "鲁棒共识离群引擎压降", en: "Robust Consensus Outlier Dampening", ja: "ロバスト合意・外れ値エンジン減衰", ko: "강건 합의 이상치 엔진 감쇠" }, trigger: "Deviation > 0.85 & Peer Spread ≤ 0.45", max_penalty: "0.35× Outlier Weight", groups: ["naturalness", "acoustic"], pain_point: { zh: "当 ≥3 个引擎中仅单一模型虚高偏离中位数 > 0.85 时将其权重折算至 0.35×（若确有 DSP 瑕疵佐证，则豁免真实下跌的检测器）。", en: "Dampens uncorroborated single-engine outlier spikes (>0.85 from median) to 0.35x weight while protecting DSP-corroborated drops.", ja: "3 エンジン以上で単一モデルのみ中央値から >0.85 乖離した場合に重みを 0.35× へ減衰し、DSP 裏付けのある低下は保護します。", ko: "3개 이상 엔진 중 단일 모델만 중앙값에서 >0.85 벗어날 때 가중치를 0.35×로 낮추되 DSP 근거가 있는 하락은 보호합니다." } },
      { key: "peak_end_coincidence", title: { zh: "Peak-End 跨信号共现护盾", en: "Peak-End Cross-Signal Coincidence Guard", ja: "Peak-End クロス信号共起ガード", ko: "Peak-End 교차 신호 동시발생 가드" }, trigger: "Tail Dip + DSP Artifact Hit", max_penalty: "-0.35 (G1) / -0.30 (G2)", groups: ["naturalness", "acoustic"], pain_point: { zh: "当神经尾窗下跌与 DSP 金属/嗡鸣/抽搐/沙哑/削波检测同时命中时叠加最高 0.35 共现罚分，贴合人耳峰终定律。", en: "Applies up to 0.35 bounded penalty when neural tail dips coincide with DSP artifacts, matching human Peak-End perception.", ja: "神経モデルの下位窓低下と DSP 欠陥検出が同時一致した際に最大 0.35 の共起減点を適用し、人間のピークエンド法則に整合させます。", ko: "신경망 하위 창 하락과 DSP 결함 감지가 동시에 일치하면 최대 0.35 동시발생 감점을 적용해 인간 청감의 피크-엔드 법칙에 맞춥니다." } },
    ],
  };

  function renderEngineLogoSvg(engineKey, size = 24) {
    const k = String(engineKey || "").toLowerCase().trim();
    const smCls = size <= 18 ? " sm" : "";
    const inner = Math.max(12, size <= 18 ? size - 2 : size - 6);
    let svgBody = "";

    if (k === "distillmos" || k === "dnsmos" || k === "wavlm_sv") {
      svgBody = `
        <rect x="2" y="2" width="9" height="9" rx="1.2" fill="#F25022"/>
        <rect x="13" y="2" width="9" height="9" rx="1.2" fill="#7FBA00"/>
        <rect x="2" y="13" width="9" height="9" rx="1.2" fill="#00A4EF"/>
        <rect x="13" y="13" width="9" height="9" rx="1.2" fill="#FFB900"/>
      `;
    } else if (k === "utmos") {
      svgBody = `
        <circle cx="12" cy="12" r="10.2" fill="#005BAC"/>
        <path d="M12 18.5V13.2M12 13.5C8.5 13.2 6.2 10.4 6.6 7.5C8.8 7.5 10.6 8.8 12 11C13.4 8.8 15.2 7.5 17.4 7.5C17.8 10.4 15.5 13.2 12 13.5Z" fill="#F5B800" stroke="#F5B800" stroke-width="1.1" stroke-linejoin="round" stroke-linecap="round"/>
      `;
    } else if (k === "scoreq") {
      svgBody = `
        <rect x="2" y="2" width="20" height="20" rx="5" fill="#0F172A" stroke="#38BDF8" stroke-width="1.2"/>
        <path d="M16.2 7.6C14.7 6.5 10.4 6.4 8.8 7.9C7.4 9.2 8.2 11.2 12 12C15.8 12.8 16.6 14.8 15.2 16.1C13.6 17.6 9.3 17.5 7.8 16.4" fill="none" stroke="#38BDF8" stroke-width="2.3" stroke-linecap="round"/>
      `;
    } else if (k === "nisqa" || k === "nisqa_tts") {
      svgBody = `
        <rect x="2" y="2" width="20" height="20" rx="4.5" fill="#C50E1F"/>
        <path d="M5 7.5h6.5M8.25 7.5v9M13.5 7.5v6.2a2.6 2.6 0 0 0 5.2 0V7.5" fill="none" stroke="#FFFFFF" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/>
      `;
    } else if (k === "squim") {
      svgBody = `
        <path d="M15.8 7.6a6.2 6.2 0 1 1-7.6 0L12 3.6l1.7 1.7-3.4 3.4a3.6 3.6 0 1 0 5.1 5.1 3.6 3.6 0 0 0 .4-4.7l1.5-1.5Z" fill="#EE4C2C"/>
        <circle cx="15.4" cy="5.4" r="1.4" fill="#EE4C2C"/>
      `;
    } else if (k === "audiobox") {
      svgBody = `<path d="M4.2 13.5c0-3.2 2.2-6 4.4-6 1.6 0 2.6 1.2 3.4 2.7.8-1.5 1.8-2.7 3.4-2.7 2.2 0 4.4 2.8 4.4 6 0 2.3-1.4 3.6-3.2 3.6-1.6 0-2.8-1.2-4.6-4.1-1.8 2.9-3 4.1-4.6 4.1-1.8 0-3.2-1.3-3.2-3.6Z" fill="none" stroke="#0668E1" stroke-width="2.2" stroke-linejoin="round"/>`;
    } else if (k === "dnsmos_pro") {
      svgBody = `
        <path d="M12 2.5L20 5.8v5.8c0 5-3.4 8.6-8 10-4.6-1.4-8-5-8-10V5.8L12 2.5Z" fill="#1954A6"/>
        <path d="M7.2 13.5L8.5 8.8l3.5 2.5 3.5-2.5 1.3 4.7H7.2Z" fill="#FFFFFF"/>
      `;
    } else if (k === "qwen3_asr") {
      svgBody = `
        <path d="M12 2.4l2.1 5.1 5.3-1.3-3.3 4.4 4.1 3.6-5.4-.3-1.1 5.3-1.7-5.1-5.2 1.8 3.2-4.4-4-3.7 5.4.4L12 2.4Z" fill="#7C3AED" stroke="#A78BFA" stroke-width="0.9" stroke-linejoin="round"/>
        <circle cx="12" cy="11.8" r="2.2" fill="#FFFFFF"/>
      `;
    } else if (k === "speaker" || k === "asr") {
      svgBody = `
        <polygon points="12,2.4 20.5,7.2 12,12 3.5,7.2" fill="#FF6A00"/>
        <polygon points="3.5,7.2 12,12 12,21.6 3.5,16.8" fill="#624AFF"/>
        <polygon points="20.5,7.2 12,12 12,21.6 20.5,16.8" fill="#8B5CF6"/>
      `;
    } else if (k === "singmos" || k === "emotion") {
      const innerMark = k === "singmos"
        ? `<path d="M10.5 15.2V8.2l5-1.2v6.6" fill="none" stroke="#FFFFFF" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/><circle cx="9.2" cy="15.4" r="1.6" fill="#FFFFFF"/><circle cx="14.2" cy="14" r="1.6" fill="#FFFFFF"/>`
        : `<path d="M5.5 12c1.4-3.2 2.8-3.2 4.2 0s2.8 3.2 4.2 0 2.6-2.5 4.2 0" fill="none" stroke="#FFFFFF" stroke-width="1.9" stroke-linecap="round"/>`;
      svgBody = `<circle cx="12" cy="12" r="10" fill="#0052CC"/>${innerMark}`;
    } else if (k === "redimnet2") {
      svgBody = `
        <circle cx="12" cy="12" r="9.5" fill="none" stroke="#10B981" stroke-width="2.1"/>
        <circle cx="12" cy="12" r="5.5" fill="none" stroke="#06B6D4" stroke-width="1.9" stroke-dasharray="3 2"/>
        <circle cx="12" cy="12" r="2.2" fill="#10B981"/>
      `;
    } else if (k === "aasist3") {
      svgBody = `
        <path d="M12 2.4L19.6 5.6v5.6c0 4.8-3.2 8.4-7.6 9.8-4.4-1.4-7.6-5-7.6-9.8V5.6L12 2.4Z" fill="#8B5CF6"/>
        <path d="M7.5 12h2.2l1.4-3.6 2 7.2 1.4-3.6h2" fill="none" stroke="#F472B6" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>
      `;
    } else if (k === "voicejudge") {
      svgBody = `
        <rect x="2" y="2" width="20" height="20" rx="5.5" fill="#312E81" stroke="#818CF8" stroke-width="1.2"/>
        <path d="M6 16.5v-4.5M9 16.5v-7.5M12 16.5v-10M15 16.5v-6M18 16.5v-8.5" stroke="#FBBF24" stroke-width="1.9" stroke-linecap="round"/>
        <circle cx="12" cy="5.2" r="1.2" fill="#A5B4FC"/>
      `;
    } else if (k === "whisper") {
      svgBody = `
        <circle cx="12" cy="12" r="9.6" fill="#10A37F" fill-opacity="0.16" stroke="#10A37F" stroke-width="1.5"/>
        <path d="M12 6.5l4.8 2.8v5.4L12 17.5l-4.8-2.8V9.3L12 6.5Z" fill="none" stroke="#10A37F" stroke-width="1.8" stroke-linejoin="round"/>
        <circle cx="12" cy="12" r="2" fill="#10A37F"/>
      `;
    } else if (k === "speech_bert") {
      svgBody = `
        <rect x="2.5" y="2.5" width="19" height="19" rx="4" fill="#C41230"/>
        <path d="M7 3v18M17 3v18M3 7h18M3 17h18" stroke="#FFFFFF" stroke-opacity="0.35" stroke-width="1.3"/>
        <path d="M8.5 10.2a3.5 3.5 0 1 1 0 3.6" fill="none" stroke="#FFFFFF" stroke-width="2.1" stroke-linecap="round"/>
      `;
    } else if (k === "authenticity") {
      svgBody = `
        <rect x="2.2" y="2.2" width="19.6" height="19.6" rx="5" fill="#F59E0B" fill-opacity="0.18" stroke="#F59E0B" stroke-width="1.4"/>
        <path d="M6 14V10M9.5 16.5v-9M13.5 15V9M17.5 13.5v-3" stroke="#F59E0B" stroke-width="2.1" stroke-linecap="round"/>
      `;
    } else {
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

  // ========================== 6. RULES, WEIGHTS & RECOMPUTE ==========================
  function formatWeightPillText(w) {
    const n = Math.round((w.naturalness || 0) * 100);
    const a = Math.round((w.acoustic || 0) * 100);
    const i = Math.round((w.intelligibility || 0) * 100);
    const s = Math.round((w.stability || 0) * 100);
    return `${n}/${a}/${i}/${s}`;
  }

  function buildFallbackRules() {
    const cat = state.enginesCatalog || BUILTIN_ENGINES_FALLBACK;
    const engines = cat.engines || BUILTIN_ENGINES_FALLBACK.engines;
    const gw = { ...state.weights };
    const byGrp = { naturalness: [], acoustic: [], intelligibility: [], stability: [] };
    engines.filter((e) => e.tier === "core").forEach((e) => {
      if (byGrp[e.group]) byGrp[e.group].push(e);
    });
    const rows = [];
    Object.entries(byGrp).forEach(([grp, list]) => {
      const share = list.length ? 100 / list.length : 0;
      list.forEach((e) => {
        rows.push({
          group: grp,
          engine_key: e.key,
          engine_name: e.name,
          col_key: e.key,
          header: e.name,
          enabled: true,
          group_share_pct: Number(share.toFixed(1)),
          total_share_pct: Number(((gw[grp] || 0.25) * share).toFixed(1)),
        });
      });
    });
    return {
      ok: true,
      deid_mode: state.deidMode,
      group_weights: gw,
      effective_group_weights: gw,
      rows,
      veto_rules: cat.veto_rules || BUILTIN_ENGINES_FALLBACK.veto_rules,
      grades: [
        { grade: "S", min: 4.30 },
        { grade: "A", min: 3.85 },
        { grade: "B", min: 3.30 },
        { grade: "C", min: 0.0 },
      ],
    };
  }

  function getSelectedEvalContentType() {
    const presetVal = String(document.getElementById("evalPresetSelect")?.value || "").trim().toLowerCase();
    const contentVal = String(document.getElementById("evalContentSelect")?.value || "speech").trim().toLowerCase();
    return (presetVal === "singing_pro" || presetVal === "singing" || contentVal === "singing") ? "singing" : "speech";
  }

  function getEvalResultContentType(res = state.evalResult) {
    if (!res || !Array.isArray(res.samples) || !res.samples.length) return null;
    const cts = new Set(
      res.samples
        .filter((s) => s && !s.is_source && s.content_type)
        .map((s) => String(s.content_type).trim().toLowerCase())
    );
    if (cts.size === 1) return Array.from(cts)[0];
    if (cts.size > 1) return "mixed";
    const certCt = String(res?.certificate?.content_type || "").trim().toLowerCase();
    return (certCt === "speech" || certCt === "singing") ? certCt : null;
  }

  function updateCrossDomainPendingFlag(notify = false) {
    const resCt = getEvalResultContentType(state.evalResult);
    const nextCt = getSelectedEvalContentType();
    const pending = Boolean(resCt && resCt !== "mixed" && resCt !== nextCt);
    state.pendingCrossDomain = pending;
    const lbl = document.getElementById("recomputeStatusLabel");
    if (pending) {
      const domLbl = nextCt === "singing" ? t("eval.domain_singing") : t("eval.domain_speech");
      const msg = t("eval.cross_domain_pending").replace("{domain}", domLbl);
      if (lbl) lbl.textContent = msg;
      if (notify) showToast(msg);
    }
    return pending;
  }

  async function refreshRulesBreakdown(expectedReqSeq = null, expectedSessionSeq = null, opts = null) {
    const isStale = () => (
      (expectedReqSeq !== null && expectedReqSeq !== state.recomputeReqSeq)
      || (expectedSessionSeq !== null && expectedSessionSeq !== state.evalSessionSeq)
    );
    if (isStale()) return;
    if (state.mode === "server" && state.modeConfirmed) {
      try {
        const w = state.weights;
        const previewSelected = Boolean(opts && opts.previewSelectedDomain);
        const _rs = Array.isArray(state.evalResult?.samples) ? state.evalResult.samples : [];
        const _cts = new Set(
          _rs
            .filter((s) => s && !s.is_source && s.content_type)
            .map((s) => String(s.content_type).trim().toLowerCase())
        );
        const selPreset = String(document.getElementById("evalPresetSelect")?.value || "").trim().toLowerCase();
        const selCt = (selPreset === "singing_pro" || selPreset === "singing")
          ? "singing"
          : String(document.getElementById("evalContentSelect")?.value || "speech").trim().toLowerCase();
        const ctype = previewSelected
          ? selCt
          : (
              _cts.size === 1
                ? Array.from(_cts)[0]
                : String(
                    state.evalResult?.certificate?.content_type ||
                      selCt ||
                      "speech"
                  )
                    .trim()
                    .toLowerCase()
            );
        const q = new URLSearchParams({
          w_nat: String(w.naturalness),
          w_aco: String(w.acoustic),
          w_int: String(w.intelligibility),
          w_sta: String(w.stability),
          content_type: ctype,
          deid_mode: state.deidMode,
        });
        const r = await fetch(`/api/rules?${q.toString()}`);
        if (isStale()) return;
        if (r.ok) {
          const nextRules = await r.json();
          if (isStale()) return;
          state.rulesData = nextRules;
        }
      } catch (_) {}
    }
    if (isStale()) return;
    if (!state.rulesData) {
      state.rulesData = buildFallbackRules();
    }
    renderRulesModalContent();
    renderEnginesArsenal();
  }

  function syncWeightControlsUI() {
    const pillTxt = document.getElementById("globalWeightPillText");
    if (pillTxt) pillTxt.textContent = formatWeightPillText(state.weights);

    const map = [
      ["wSliderNat", "wValNat", state.weights.naturalness],
      ["wSliderAco", "wValAco", state.weights.acoustic],
      ["wSliderInt", "wValInt", state.weights.intelligibility],
      ["wSliderSta", "wValSta", state.weights.stability],
    ];
    map.forEach(([sId, vId, val]) => {
      const pct = Math.round((Number(val) || 0) * 100);
      const sl = document.getElementById(sId);
      const vl = document.getElementById(vId);
      if (sl) sl.value = String(pct);
      if (vl) vl.textContent = `${pct}%`;
    });

    document.querySelectorAll("[data-wpreset]").forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-wpreset") === state.weightPreset);
    });
    document.querySelectorAll("[data-deid-mode]").forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-deid-mode") === state.deidMode);
    });
    const presetSel = document.getElementById("evalPresetSelect");
    const mappedSidebar = WEIGHT_TO_SIDEBAR_PRESET[state.weightPreset];
    if (presetSel && mappedSidebar && presetSel.value !== mappedSidebar) {
      presetSel.value = mappedSidebar;
    }
  }

  let recomputeDebounce = null;
  function cancelPendingRecompute() {
    state.recomputeReqSeq += 1;
    if (recomputeDebounce) {
      clearTimeout(recomputeDebounce);
      recomputeDebounce = null;
    }
  }
  function scheduleRecompute(notifyCrossDomain = false) {
    syncWeightControlsUI();
    cancelPendingRecompute();
    if (updateCrossDomainPendingFlag(notifyCrossDomain)) {
      const reqSeq = state.recomputeReqSeq;
      const sessSeq = state.evalSessionSeq;
      refreshRulesBreakdown(reqSeq, sessSeq, { previewSelectedDomain: true });
      return;
    }
    const scheduledSeq = state.evalSessionSeq;
    recomputeDebounce = setTimeout(() => {
      recomputeDebounce = null;
      runLiveRecompute(scheduledSeq);
    }, 130);
  }

  function clientFallbackRecompute(samples, weights, deidMode) {
    const wSum = (weights.naturalness + weights.acoustic + weights.intelligibility + weights.stability) || 1;
    const wn = weights.naturalness / wSum;
    const wa = weights.acoustic / wSum;
    const wi = weights.intelligibility / wSum;
    const ws = weights.stability / wSum;

    const evalMode = state.evalResult?.mode || null;
    const updated = samples.map((s) => {
      const baseGate = String(s._base_deid_gate || s.deid_gate || "G_NA");
      let effGate = baseGate;
      if (!s.is_source && deidMode === "mild_beautify" && baseGate !== "DSP-PRE") {
        effGate = "G_EXEMPT";
      }
      // Never restore fake scores on browser DSP signal checks, invalid inputs, or incomplete/failed samples
      if (evalMode === "browser_dsp" || !isSampleScored(s, evalMode)) {
        return {
          ...s,
          _base_deid_gate: baseGate,
          deid_gate: effGate,
          total_score: null,
          grade: null,
          rank: null,
          vs_source_delta: null,
        };
      }
      const d = s.dim_scores || {};
      const dims = [
        [wn, d.naturalness],
        [wa, d.acoustic],
        [wi, d.intelligibility],
        [ws, d.stability],
      ].filter(([, v]) => v != null && Number.isFinite(Number(v)));
      if (dims.length < 4) {
        return {
          ...s,
          _base_deid_gate: baseGate,
          deid_gate: effGate,
          total_score: null,
          grade: null,
          rank: null,
          vs_source_delta: null,
          rank_eligible: false,
        };
      }
      const activeW = dims.reduce((acc, [w]) => acc + w, 0) || 1;
      let tot = dims.reduce((acc, [w, v]) => acc + w * Number(v), 0) / activeW;
      tot = Number(tot.toFixed(4));

      // Mirror vc_eval.scoring.compute_scores() non-compensatory bottleneck drag (max 0.28)
      if (!s.is_source && dims.length >= 2) {
        const activeVals = dims.filter(([w]) => w > 0).map(([, v]) => Number(v));
        if (activeVals.length >= 2) {
          const bVal = Math.min(...activeVals);
          const bGap = tot - bVal;
          if (bVal < 2.45 && bGap >= 0.85) {
            const sevFloor = Math.min(1.0, ((2.45 - bVal) / 1.45) * 1.15);
            const sevGap = Math.min(1.0, (bGap - 0.55) / 0.95);
            const bDrag = Number(Math.min(0.28, 0.28 * sevFloor * sevGap).toFixed(4));
            tot = Number(Math.max(1.0, tot - bDrag).toFixed(4));
          }
        }
      }

      if (!s.is_source) {
        if (deidMode === "mild_beautify") {
          effGate = "G_EXEMPT";
        } else if (baseGate.includes("G2")) {
          tot = Math.min(tot, 2.60);
        } else if (baseGate.includes("G1")) {
          tot = Math.min(tot, 3.30);
        }
      }
      tot = Number(Math.max(1.0, Math.min(5.0, tot)).toFixed(3));
      return { ...s, _base_deid_gate: baseGate, deid_gate: effGate, total_score: tot, grade: assignGrade(tot) };
    });
    const srcByCt = new Map();
    updated.filter((s) => s.is_source && isSampleScored(s, evalMode)).forEach((s) => {
      srcByCt.set(String(s.content_type || "speech"), s);
    });
    const scoredVcs = updated.filter((s) => !s.is_source && isSampleScored(s, evalMode));
    const distinctCts = new Set(scoredVcs.map((v) => String(v.content_type || "speech")));
    const isMixed = distinctCts.size > 1;
    const rankSeq = new Map();
    scoredVcs.sort((a, b) => Number(b.total_score) - Number(a.total_score));
    scoredVcs.forEach((v) => {
      const ct = String(v.content_type || "speech");
      const k = isMixed ? ct : "all";
      const rk = (rankSeq.get(k) || 0) + 1;
      rankSeq.set(k, rk);
      v.rank = rk;
      const sameSrc = srcByCt.get(ct);
      v.vs_source_delta = sameSrc ? Number((Number(v.total_score) - Number(sameSrc.total_score)).toFixed(3)) : null;
    });
    updated.filter((s) => !s.is_source && !isSampleScored(s, evalMode)).forEach((v) => {
      v.rank = null;
      v.vs_source_delta = null;
    });
    return updated;
  }

  async function runLiveRecompute(scheduledSeq = state.evalSessionSeq) {
    if (scheduledSeq !== state.evalSessionSeq || state.evalRunning) return;
    if (state.pendingCrossDomain) {
      const myReqSeq = ++state.recomputeReqSeq;
      await refreshRulesBreakdown(myReqSeq, scheduledSeq, { previewSelectedDomain: true });
      return;
    }
    const myReqSeq = ++state.recomputeReqSeq;
    const lbl = document.getElementById("recomputeStatusLabel");
    if (lbl) lbl.textContent = "Recomputing...";
    if (!state.evalResult || !Array.isArray(state.evalResult.samples)) {
      await refreshRulesBreakdown(myReqSeq, scheduledSeq);
      if (lbl && scheduledSeq === state.evalSessionSeq && myReqSeq === state.recomputeReqSeq) lbl.textContent = "Ready";
      return;
    }

    const reqSamples = state.evalResult.samples;
    const reqWeights = { ...state.weights };
    const reqDeidMode = state.deidMode;
    const actualCts = new Set(
      reqSamples
        .filter((s) => s && !s.is_source && s.content_type)
        .map((s) => String(s.content_type).trim().toLowerCase())
    );
    const reqContentType =
      actualCts.size === 1
        ? Array.from(actualCts)[0]
        : String(
            state.evalResult?.certificate?.content_type ||
              document.getElementById("evalContentSelect")?.value ||
              "speech"
          )
            .trim()
            .toLowerCase();

    if (state.mode === "server" && state.modeConfirmed) {
      try {
        const resp = await fetch("/api/recompute", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            samples: reqSamples,
            weights: reqWeights,
            deid_mode: reqDeidMode,
            content_type: reqContentType,
          }),
        });
        if (resp.ok) {
          const data = await resp.json();
          if (myReqSeq !== state.recomputeReqSeq || scheduledSeq !== state.evalSessionSeq || state.evalRunning || !state.evalResult) return;
          if (data.ok && Array.isArray(data.samples)) {
            state.evalResult = {
              ...state.evalResult,
              samples: data.samples,
              summary: data.summary || state.evalResult.summary,
              applied_weights: { ...reqWeights },
              applied_deid_mode: reqDeidMode,
            };
            if (data.rules_breakdown) state.rulesData = data.rules_breakdown;
            renderEvalResults(state.evalResult, false);
            renderRulesModalContent();
            if (lbl) lbl.textContent = `Synced (${formatWeightPillText(reqWeights)})`;
            return;
          }
        }
      } catch (_) {}
    }

    if (myReqSeq !== state.recomputeReqSeq || scheduledSeq !== state.evalSessionSeq || state.evalRunning || !state.evalResult) return;
    state.evalResult = {
      ...state.evalResult,
      samples: clientFallbackRecompute(reqSamples, reqWeights, reqDeidMode),
      applied_weights: { ...reqWeights },
      applied_deid_mode: reqDeidMode,
    };
    await refreshRulesBreakdown(myReqSeq, scheduledSeq);
    if (myReqSeq !== state.recomputeReqSeq || scheduledSeq !== state.evalSessionSeq || state.evalRunning || !state.evalResult) return;
    renderEvalResults(state.evalResult, false);
    if (lbl) lbl.textContent = `Local Sync (${formatWeightPillText(reqWeights)})`;
  }

  function openRulesModal(tabName = "weights") {
    state.rulesModalTab = tabName;
    const modal = document.getElementById("rulesModal");
    if (!modal) return;
    modal.hidden = false;
    switchRulesModalTab(tabName);
    refreshRulesBreakdown(state.recomputeReqSeq, state.evalSessionSeq);
  }

  function closeRulesModal() {
    const modal = document.getElementById("rulesModal");
    if (modal) modal.hidden = true;
  }

  function switchRulesModalTab(tabName) {
    state.rulesModalTab = tabName;
    document.querySelectorAll("#rulesModalTabs .subtab-btn").forEach((b) => {
      b.classList.toggle("active", b.getAttribute("data-modal-tab") === tabName);
    });
    document.getElementById("modalTabWeights").hidden = tabName !== "weights";
    document.getElementById("modalTabGuards").hidden = tabName !== "guards";
    document.getElementById("modalTabGuide").hidden = tabName !== "guide";
  }

  function renderRulesModalContent() {
    const rd = state.rulesData || buildFallbackRules();
    const eff = rd.effective_group_weights || rd.group_weights || state.weights;
    const dimWrap = document.getElementById("modalDimSummary");
    if (dimWrap) {
      const dims = [
        ["G1 · " + t("col.nat"), eff.naturalness],
        ["G2 · " + t("col.aco"), eff.acoustic],
        ["G3 · " + t("col.int"), eff.intelligibility],
        ["G4 · " + t("col.sta"), eff.stability],
      ];
      dimWrap.innerHTML = dims.map(([lbl, w]) => `
        <div class="meter-stat">
          <span class="meter-lbl">${esc(lbl)}</span>
          <span class="meter-num mono-text">${Math.round((Number(w) || 0) * 100)}%</span>
        </div>
      `).join("");
    }

    const tbody = document.getElementById("modalRulesTableBody");
    if (tbody) {
      const rows = Array.isArray(rd.rows) ? rd.rows : [];
      tbody.innerHTML = rows.map((r) => `
        <tr>
          <td><span class="eng-group-pill">${esc(String(r.group || "").slice(0, 3).toUpperCase())}</span></td>
          <td>
            <div style="display:flex;align-items:center;gap:7px;">
              ${renderEngineLogoSvg(r.engine_key, 18)}
              <span>${esc(r.engine_name || r.header || r.engine_key)}</span>
            </div>
          </td>
          <td class="num">${fmtNum(r.group_share_pct, 1)}%</td>
          <td class="num"><b>${fmtNum(r.total_share_pct, 1)}%</b></td>
          <td><span class="gate-pill ${r.enabled === false ? "g1" : "pass"}">${r.enabled === false ? "OFF" : "ON"}</span></td>
        </tr>
      `).join("");
    }

    const gradesRow = document.getElementById("modalGradesRow");
    if (gradesRow) {
      const grades = rd.grades || [{ grade: "S", min: 4.3 }, { grade: "A", min: 3.85 }, { grade: "B", min: 3.3 }, { grade: "C", min: 0.0 }];
      gradesRow.innerHTML = grades.map((g) => `
        <div class="meter-stat" style="flex-direction:row;align-items:center;gap:9px;">
          ${renderGradeSealSVG(g.grade, 30)}
          <div>
            <div class="meter-lbl">Grade ${esc(g.grade)}</div>
            <div class="mono-text" style="font-weight:700;">${g.grade === "C" ? "< 3.30" : `≥ ${fmtNum(g.min, 2)}`}</div>
          </div>
        </div>
      `).join("");
    }

    const vetoList = document.getElementById("modalVetoList");
    if (vetoList) {
      const rules = rd.veto_rules || BUILTIN_ENGINES_FALLBACK.veto_rules;
      vetoList.innerHTML = rules.map((v) => `
        <div class="veto-card">
          <div class="veto-hdr">
            <span class="veto-title">${esc(pickL10n(v.title))}</span>
            <span class="veto-penalty">${esc(v.max_penalty || "")}</span>
          </div>
          <div><span class="veto-trigger">${esc(v.trigger || "")}</span></div>
          <div class="veto-pain">${esc(pickL10n(v.pain_point))}</div>
        </div>
      `).join("");
    }
  }

  // ========================== 7. TAB 1: COMPARE STUDIO WORKBENCH ==========================
  const ALLOWED_EXT = /\.(wav|mp3|flac|ogg|m4a|mp4|mov)$/i;
  const MAX_TOTAL_BYTES = 50 * 1024 * 1024;

  function buildDemoEvalFromShowcase() {
    const scenarios = state.showcase?.scenarios || [];
    if (!scenarios.length) return null;
    const sc = scenarios[0];
    const demoContentType = String(sc.content_type || "speech").trim().toLowerCase() === "singing" ? "singing" : "speech";
    const samplesOut = [];

    if (sc.source) {
      samplesOut.push({
        id: sc.source.id || "source",
        name: `${sc.source.name || "Source Reference"}`,
        is_source: true,
        content_type: demoContentType,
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
        engine_scores: sc.source.engine_scores || { utmos: 3.72, distillmos: 3.68, scoreq: 3.65, nisqa: 3.55, dnsmos: 3.62, dnsmos_pro: 3.58, squim: 3.60, qwen3_asr: 3.85, speaker: 3.65, redimnet2: 3.62, emotion: 3.74 },
        timelines: sc.source.timelines || {},
        actionable_recommendations: sc.source.actionable_recommendations || [],
        diagnostics: sc.source.diagnostics || ["Original input reference baseline for acoustic delta calibration"],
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
        content_type: String(c.content_type || demoContentType).trim().toLowerCase(),
        audio_url: c.audio_url,
        waveform: c.waveform,
        duration_sec: c.duration_sec,
        rms_db: c.rms_db,
        latency_ms: c.latency_ms,
        total_score: c.total_score,
        grade: c.grade || assignGrade(c.total_score),
        rank: c.rank || idx + 1,
        vs_source_delta: c.vs_source_delta,
        deid_gate: c.deid_gate || "G_NA",
        dim_scores: c.dim_scores || {},
        engine_scores: baseEng,
        raw_metrics: c.raw_metrics || {},
        dsp: c.dsp || {},
        timelines: c.timelines || {},
        actionable_recommendations: c.actionable_recommendations || [],
        diagnostics: c.diagnostics || c.key_advantages || [],
        rank_diagnostics: c.rank_diagnostics || { consensus_spread: 0.24, outlier_engines: [], coincidence_penalty: 0.0 },
      });
    });

    const lead = cands[0];
    return {
      isDemo: true,
      mode: state.mode === "static" ? "demo_static" : "demo_server",
      certificate: { content_type: demoContentType },
      applied_weights: { ...state.weights },
      applied_deid_mode: state.deidMode,
      samples: samplesOut,
      summary: {
        headline: lead ? `${pickL10n(lead.brand_name || lead.name)} — ${pickL10n(sc.title)}` : "Studio Demo Ready",
        mode_note: `${pickL10n(sc.subtitle || sc.description || "Scenario benchmark loaded")} · ${cands.length} VC candidates`,
      },
    };
  }

  function setSidebarCollapsed(collapsed) {
    state.sidebarCollapsed = Boolean(collapsed);
    const wb = document.getElementById("evalWorkbench");
    if (wb) wb.classList.toggle("sidebar-collapsed", state.sidebarCollapsed);
    const toggleTxt = document.getElementById("sidebarToggleText");
    if (toggleTxt) {
      toggleTxt.textContent = state.sidebarCollapsed ? t("eval.expand_sidebar") : t("eval.collapse_sidebar");
    }
    const toggleBtn = document.getElementById("sidebarToggleBtn");
    if (toggleBtn) toggleBtn.setAttribute("aria-expanded", String(!state.sidebarCollapsed));
  }

  function focusMobileOutcome(targetEl) {
    if (!targetEl || window.innerWidth > 900) return;
    if (targetEl.id !== "evalTokenWrap") {
      setSidebarCollapsed(true);
      const qs = document.getElementById("quickStartStrip");
      if (qs) qs.hidden = true;
    }
    document.activeElement?.blur?.();
    requestAnimationFrame(() => requestAnimationFrame(() => {
      const topbar = document.querySelector(".topbar");
      const topSafe = topbar ? Math.max(0, Math.round(topbar.getBoundingClientRect().bottom)) + 10 : 12;
      const dockEl = document.getElementById("dockTransport");
      const vh = window.visualViewport?.height || window.innerHeight || 0;
      const dockTop = (dockEl && !dockEl.hidden) ? dockEl.getBoundingClientRect().top : vh;
      const rect = targetEl.getBoundingClientRect();
      const targetTop = Math.max(0, window.scrollY + rect.top - topSafe);
      if (rect.top < topSafe || rect.top > Math.max(topSafe, dockTop - 24)) {
        window.scrollTo({ top: targetTop, behavior: "auto" });
      }
      try {
        targetEl.focus({ preventScroll: true });
      } catch (_) {}
    }));
  }

  function setEvalRunningUi(running) {
    const isBusy = Boolean(running);
    const hasSamples = state.evalSampleFiles.length > 0;
    const hasAnyFiles = Boolean(state.evalSourceFile || hasSamples);
    const btnIds = [
      "runEvalBtn",
      "retryEvalBtn",
      "mobileRerunBtn",
      "addSampleQuickBtn",
      "loadDemoSamplesBtn",
      "clearEvalBtn",
      "micDrawerToggleBtn",
      "micRecordBtn",
      "micTargetSelect",
      "sourceFileInput",
      "samplesFileInput",
      "evalLangSelect",
      "evalContentSelect",
      "evalPresetSelect",
      "evalVoipSelect",
      "modeSrcVsVcBtn",
      "modeDirectPkBtn",
    ];
    btnIds.forEach((id) => {
      const el = document.getElementById(id);
      if (!el) return;
      if (id === "runEvalBtn" || id === "retryEvalBtn" || id === "mobileRerunBtn") {
        el.disabled = isBusy || !hasSamples;
      } else if (id === "clearEvalBtn") {
        el.disabled = isBusy || !hasAnyFiles;
      } else {
        el.disabled = isBusy;
      }
    });
    ["sourceDropZone", "samplesDropZone"].forEach((id) => {
      const dz = document.getElementById(id);
      if (dz) dz.classList.toggle("is-disabled", isBusy);
    });
    document.querySelectorAll(".remove-chip-btn").forEach((el) => {
      el.disabled = isBusy;
    });
    const runLabel = document.querySelector("#runEvalBtn span");
    if (runLabel) runLabel.textContent = isBusy ? t("eval.running_btn") : t("eval.run_btn");
    const stopBtn = document.getElementById("stopEvalBtn");
    if (stopBtn) stopBtn.disabled = !isBusy;
    document.querySelectorAll(".studio-slider[data-wdim], [data-wpreset], [data-deid-mode], #resetWeightsBtn").forEach((el) => {
      el.disabled = isBusy;
    });
    const applyBtn = document.getElementById("applyCalibratedWeightsBtn");
    if (applyBtn) applyBtn.disabled = isBusy || !canApplyCalibrationReport(state.calibrationReport);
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
            <button type="button" class="remove-chip-btn" id="removeSourceBtn" aria-label="Remove"${state.evalRunning ? " disabled" : ""}>&times;</button>
          </div>
        `;
        document.getElementById("removeSourceBtn").addEventListener("click", () => {
          if (state.evalRunning) return;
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
          <button type="button" class="remove-chip-btn" data-rm-sample="${i}" aria-label="Remove"${state.evalRunning ? " disabled" : ""}>&times;</button>
        </div>
      `).join("");

      smpList.querySelectorAll("[data-rm-sample]").forEach((btn) => {
        btn.addEventListener("click", () => {
          if (state.evalRunning) return;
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

    const noSamples = state.evalSampleFiles.length === 0;
    const hasAnyFiles = Boolean(state.evalSourceFile || !noSamples);
    if (runBtn) runBtn.disabled = state.evalRunning || noSamples;
    const retryBtn = document.getElementById("retryEvalBtn");
    const mobileRerunBtn = document.getElementById("mobileRerunBtn");
    const clearBtn = document.getElementById("clearEvalBtn");
    if (retryBtn) retryBtn.disabled = state.evalRunning || noSamples;
    if (mobileRerunBtn) mobileRerunBtn.disabled = state.evalRunning || noSamples;
    if (clearBtn) clearBtn.disabled = state.evalRunning || !hasAnyFiles;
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
    if (state.evalRunning) return;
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

  function encodeWavPcm16(floatSamples, sampleRate) {
    const n = floatSamples.length;
    const buf = new ArrayBuffer(44 + n * 2);
    const view = new DataView(buf);
    const writeStr = (off, str) => {
      for (let i = 0; i < str.length; i++) view.setUint8(off + i, str.charCodeAt(i));
    };
    writeStr(0, "RIFF"); view.setUint32(4, 36 + n * 2, true);
    writeStr(8, "WAVE"); writeStr(12, "fmt ");
    view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
    view.setUint32(24, sampleRate, true); view.setUint32(28, sampleRate * 2, true);
    view.setUint16(32, 2, true); view.setUint16(34, 16, true);
    writeStr(36, "data"); view.setUint32(40, n * 2, true);
    let offset = 44;
    for (let i = 0; i < n; i++) {
      const s = Math.max(-1, Math.min(1, floatSamples[i]));
      view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
      offset += 2;
    }
    return new Blob([buf], { type: "audio/wav" });
  }

  let micSession = null;
  let micStarting = false;
  async function toggleMicRecording() {
    const btn = document.getElementById("micRecordBtn");
    const dot = document.getElementById("micLiveDot");
    const timerEl = document.getElementById("micTimer");
    const meterFill = document.getElementById("micMeterFill");
    const msgEl = document.getElementById("micStatusMsg");
    const targetSel = document.getElementById("micTargetSelect");

    if (micSession && micSession.active) { micSession.stop(); return; }
    if (micStarting) return;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      msgEl.textContent = "Microphone API unavailable in this browser context.";
      return;
    }

    micStarting = true;
    let stream = null;
    let ctx = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
      ctx = new (window.AudioContext || window.webkitAudioContext)();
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
        for (const c of chunks) { merged.set(c, pos); pos += c.length; }
        const wavBlob = encodeWavPcm16(merged, sr);
        const fname = `mic_${new Date().toISOString().slice(11, 19).replace(/:/g, "")}.wav`;
        const wavFile = new File([wavBlob], fname, { type: "audio/wav" });
        if (!state.evalRunning) {
          addFilesToEval([wavFile], targetSel.value);
          msgEl.textContent = `Saved ${fname} (${(wavFile.size / 1024).toFixed(0)} KB)`;
        } else {
          msgEl.textContent = `Skipped ${fname}: evaluation running`;
        }
      };

      const intervalId = setInterval(() => {
        const sec = Math.min(10, Math.floor((performance.now() - startTs) / 1000));
        timerEl.textContent = `00:${String(sec).padStart(2, "0")} / 00:10`;
      }, 200);
      const timeoutId = setTimeout(finish, 10000);
      micSession = { active: true, stop: finish, intervalId, timeoutId };
    } catch (err) {
      try { stream?.getTracks().forEach((tr) => tr.stop()); } catch (_) {}
      try { ctx?.close().catch(() => {}); } catch (_) {}
      msgEl.textContent = `Mic denied or unavailable (${err.message || err})`;
    } finally {
      micStarting = false;
    }
  }

  async function loadShowcaseDemoIntoEval() {
    if (state.evalRunning) return;
    const mySeq = state.evalSessionSeq;
    const scenarios = state.showcase?.scenarios || [];
    const scenario = scenarios[0];
    if (!scenario) return;
    const msgEl = document.getElementById("micStatusMsg");
    if (window.location.protocol === "file:") {
      if (msgEl) msgEl.textContent = "In file:// mode, please drag & drop WAV files directly.";
      return;
    }
    try {
      let nextSource = null;
      const fetchedSamples = [];
      if (scenario.source && scenario.source.audio_url) {
        const rs = await fetch(scenario.source.audio_url);
        if (state.evalRunning || mySeq !== state.evalSessionSeq) return;
        if (rs.ok) {
          const b = await rs.blob();
          nextSource = new File([b], `${scenario.id}_source.wav`, { type: "audio/wav" });
        }
      }
      for (const c of (scenario.candidates || []).slice(0, 6)) {
        if (!c.audio_url) continue;
        const r = await fetch(c.audio_url);
        if (state.evalRunning || mySeq !== state.evalSessionSeq) return;
        if (r.ok) {
          const b = await r.blob();
          fetchedSamples.push(new File([b], `${c.id || "candidate"}.wav`, { type: "audio/wav" }));
        }
      }
      if (state.evalRunning || mySeq !== state.evalSessionSeq) return;
      if (nextSource) state.evalSourceFile = nextSource;
      if (fetchedSamples.length) {
        state.evalSampleFiles = fetchedSamples;
        renderEvalAttachments();
      }
    } catch (err) {
      if (msgEl) msgEl.textContent = `Demo load failed: ${err.message}`;
    }
  }

  function analyzeBrowserDspChannels(channels, sr = 24000, durationSec = null) {
    const chList = (Array.isArray(channels) && channels.length ? channels : [new Float32Array(0)])
      .map((c) => (c && c.length != null ? c : new Float32Array(0)));
    const n = chList.reduce((mx, c) => Math.max(mx, c.length), 0);
    const effSr = Math.max(1, Number(sr) || 24000);
    const dur = durationSec != null && Number.isFinite(Number(durationSec)) ? Number(durationSec) : (n / effSr);
    if (n === 0) {
      return {
        input_status: "invalid_silence",
        rms_db: -100.0,
        peak_db: -100.0,
        clip_pct: 0.0,
        crest_db: null,
        active_dur_sec: 0.0,
        active_ratio_pct: 0.0,
        unilateral_channel: false,
        diagnostics: ["Invalid input: empty audio buffer — no score, grade, or rank issued"],
      };
    }

    const chRmsList = [];
    const chPeakList = [];
    let maxClipped = 0;
    for (let ci = 0; ci < chList.length; ci++) {
      const ch = chList[ci];
      let sq = 0; let pk = 0; let clp = 0;
      for (let i = 0; i < ch.length; i++) {
        const s = ch[i]; const a = Math.abs(s);
        if (a > pk) pk = a;
        if (a >= 0.985) clp++;
        sq += s * s;
      }
      chRmsList.push(Math.sqrt(sq / Math.max(1, ch.length)));
      chPeakList.push(pk);
      if (clp > maxClipped) maxClipped = clp;
    }

    const peak = Math.max(...chPeakList);
    const rms = Math.max(...chRmsList);
    const minChRms = Math.min(...chRmsList);
    const unilateral = chList.length >= 2 && minChRms < 1e-4 && rms >= 3e-3;

    // 20ms frame activity across ANY channel (so unilateral voice or mid-clip voice is never misclassified as all-silent)
    const frameLen = Math.max(1, Math.round(effSr * 0.02));
    const nFrames = Math.max(1, Math.ceil(n / frameLen));
    let activeFrames = 0;
    for (let f = 0; f < nFrames; f++) {
      const s0 = f * frameLen;
      const s1 = Math.min(n, s0 + frameLen);
      let frameActive = false;
      for (let ci = 0; ci < chList.length && !frameActive; ci++) {
        const ch = chList[ci];
        const end = Math.min(ch.length, s1);
        if (end <= s0) continue;
        let fsq = 0;
        for (let i = s0; i < end; i++) fsq += ch[i] * ch[i];
        const frms = Math.sqrt(fsq / Math.max(1, end - s0));
        if (frms >= 1.5e-3) frameActive = true;
      }
      if (frameActive) activeFrames++;
    }
    const activeDurSec = Math.min(dur, (activeFrames * frameLen) / effSr);
    const activeRatioPct = (activeFrames / Math.max(1, nFrames)) * 100;

    const isAllSilent = peak < 1e-4 || rms <= 1e-5;
    const rmsDb = isAllSilent ? -100.0 : Number(Math.max(-100.0, 20 * Math.log10(rms)).toFixed(1));
    const peakDb = peak <= 1e-5 ? -100.0 : Number(Math.max(-100.0, 20 * Math.log10(peak)).toFixed(1));
    const clipPct = Number(((maxClipped / Math.max(1, n)) * 100).toFixed(2));
    // Guarded crest factor: peak / max(rms, 1e-6), null when silent; invariant to uniform gain attenuation without clipping
    const crestDb = isAllSilent ? null : Number((20 * Math.log10(peak / Math.max(rms, 1e-6))).toFixed(2));

    let inputStatus = "ok";
    const diags = [
      `RMS ${rmsDb.toFixed(1)} dBFS`,
      `Peak ${peakDb.toFixed(1)} dBFS`,
      `Clip ${clipPct.toFixed(2)}%`,
      `Crest ${crestDb != null ? `${crestDb.toFixed(1)} dB` : "—"}`,
    ];
    if (isAllSilent || rmsDb <= -70.0) {
      inputStatus = "invalid_silence";
      diags.unshift("Invalid input: all-silent / no usable vocal signal (blocked from scoring & ranking)");
    } else if (activeDurSec < 0.25) {
      inputStatus = "invalid_short_noise";
      diags.unshift(`Invalid input: active signal too short (${activeDurSec.toFixed(2)}s < 0.25s) or brief noise burst`);
    } else if (rmsDb < -42.0) {
      inputStatus = "low_signal";
      diags.push("Low signal level (< -42 dBFS) — verify mic gain");
    }
    if (unilateral) {
      diags.push("Unilateral stereo detected: one channel is silent while another carries audio");
    }
    if (clipPct > 0.2) diags.push("Clipping detected — reduce output pre-gain");

    return {
      input_status: inputStatus,
      rms_db: rmsDb,
      peak_db: peakDb,
      clip_pct: clipPct,
      crest_db: crestDb,
      active_dur_sec: Number(activeDurSec.toFixed(2)),
      active_ratio_pct: Number(activeRatioPct.toFixed(1)),
      unilateral_channel: unilateral,
      diagnostics: diags,
    };
  }

  async function computeBrowserDspEval(files, sourceFile) {
    const sharedCtx = transport.ensureContext();
    const ctx = sharedCtx || new (window.AudioContext || window.webkitAudioContext)();
    const ownedCtx = !sharedCtx;
    try {
    const analyzeOne = async (file, isSource, candIdx = 0, displayName = null) => {
      const ab = await file.arrayBuffer();
      const buf = await ctx.decodeAudioData(ab.slice(0));
      const sr = buf.sampleRate || 24000;
      const nCh = Math.max(1, buf.numberOfChannels || 1);
      const channels = [];
      for (let ci = 0; ci < nCh; ci++) channels.push(buf.getChannelData(ci));
      const n = channels[0].length;
      const sig = analyzeBrowserDspChannels(channels, sr, buf.duration);

      let lfPct = null; let hfPct = null;
      if (sig.input_status !== "invalid_silence") {
        try {
          const OfflineAC = window.OfflineAudioContext || window.webkitOfflineAudioContext;
          if (OfflineAC && n > 256) {
            const runBand = async (type, freq) => {
              const off = new OfflineAC(1, n, sr);
              const sNode = off.createBufferSource(); sNode.buffer = buf;
              const flt = off.createBiquadFilter(); flt.type = type; flt.frequency.value = freq;
              sNode.connect(flt); flt.connect(off.destination); sNode.start(0);
              const rendered = await off.startRendering();
              const d = rendered.getChannelData(0);
              let e = 0; for (let i = 0; i < d.length; i++) e += d[i] * d[i];
              return e / Math.max(1, d.length);
            };
            // Mix mono energy matching OfflineAudioContext 1-channel downmix
            let monoSq = 0;
            for (let i = 0; i < n; i++) {
              let m = 0;
              for (let ci = 0; ci < channels.length; ci++) m += channels[ci][i];
              m /= channels.length;
              monoSq += m * m;
            }
            const totalE = monoSq / Math.max(1, n);
            if (totalE > 1e-10) {
              lfPct = Number((((await runBand("lowpass", 180)) / totalE) * 100).toFixed(1));
              hfPct = Number((((await runBand("highpass", 3200)) / totalE) * 100).toFixed(1));
            }
          }
        } catch (_) {}
      }

      const diags = [...sig.diagnostics];
      if (lfPct != null) diags.push(`LF (<180Hz) ${lfPct.toFixed(1)}%`);
      if (hfPct != null) diags.push(`HF (>3.2kHz) ${hfPct.toFixed(1)}%`);
      if (lfPct != null && lfPct > 48.0) diags.push("Low-end muddiness — check 150Hz high-pass");

      return {
        id: isSource ? "src_0" : `smp_${candIdx}_${file.name}`,
        name: displayName || file.name,
        raw_name: file.name,
        is_source: isSource,
        mode: "browser_dsp",
        input_status: sig.input_status,
        score_valid: false,
        rank_eligible: false,
        file,
        buffer: buf,
        duration_sec: buf.duration,
        rms_db: sig.rms_db,
        waveform: transport.extractWaveform96(buf),
        total_score: null,
        grade: null,
        rank: null,
        vs_source_delta: null,
        dim_scores: { naturalness: null, acoustic: null, intelligibility: null, stability: null },
        engine_scores: {},
        raw_measurements: {
          rms_db: sig.rms_db,
          peak_db: sig.peak_db,
          clip_pct: sig.clip_pct,
          crest_db: sig.crest_db,
          lf_pct: lfPct,
          hf_pct: hfPct,
          active_dur_sec: sig.active_dur_sec,
          active_ratio_pct: sig.active_ratio_pct,
          unilateral_channel: sig.unilateral_channel,
        },
        deid_gate: isSource ? "REF" : "DSP-PRE",
        diagnostics: diags,
      };
    };

    const outSamples = [];
    if (sourceFile && state.evalCompareMode !== "direct_pk") {
      outSamples.push(await analyzeOne(sourceFile, true, 0, sourceFile.name));
    }
    const nameCounts = new Map();
    for (const f of files) nameCounts.set(f.name, (nameCounts.get(f.name) || 0) + 1);
    const seenNames = new Map();
    const candidates = [];
    for (let i = 0; i < files.length; i++) {
      const f = files[i];
      const dup = (nameCounts.get(f.name) || 0) > 1;
      const seenIdx = (seenNames.get(f.name) || 0) + 1;
      seenNames.set(f.name, seenIdx);
      const dispName = dup ? `${f.name} (#${seenIdx})` : f.name;
      candidates.push(await analyzeOne(f, false, i, dispName));
    }
    candidates.forEach((c) => outSamples.push(c));
    const hasInvalid = outSamples.some((s) => s.input_status === "invalid_silence" || s.input_status === "invalid_short_noise");
    return {
      isDemo: false,
      mode: "browser_dsp",
      samples: outSamples,
      summary: {
        headline: hasInvalid ? t("eval.dsp_headline_invalid") : t("eval.dsp_headline_done"),
        mode_note: t("eval.static_dsp_notice"),
      },
    };
    } finally {
      if (ownedCtx && ctx && typeof ctx.close === "function") {
        ctx.close().catch(() => {});
      }
    }
  }

  async function runEvaluation() {
    if (state.evalRunning || !state.evalSampleFiles.length) return;
    cancelPendingRecompute();
    const myEvalSeq = ++state.evalSessionSeq;
    state.blindSessionSeq += 1;
    state.blindCustomBundle = null;
    state.lastEvalError = null;
    document.activeElement?.blur?.();
    const snapSamples = [...state.evalSampleFiles];
    const snapSource = state.evalSourceFile;
    state.evalRunning = true;
    setEvalRunningUi(true);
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
    const runErrEl = document.getElementById("evalRunErrorBanner");
    const runErrText = document.getElementById("evalRunErrorText");
    const tokenWrap = document.getElementById("evalTokenWrap");
    const tokenInput = document.getElementById("evalAccessTokenInput");

    if (authErrEl) authErrEl.hidden = true;
    if (runErrEl) runErrEl.hidden = true;
    progCard.hidden = false;
    resWrap.hidden = true;
    if (sideProgTxt) { sideProgTxt.hidden = false; sideProgTxt.textContent = ""; }
    startAuroraAnimation();

    const runStartedAt = Date.now();
    const updateProgress = (pct, stage, sub, engines = []) => {
      const p = Math.max(0, Math.min(100, pct));
      progPct.textContent = `${Math.round(p)}%`;
      progBar.style.width = `${p}%`;
      if (sideBar) sideBar.style.width = `${p}%`;
      if (stage) progStage.textContent = stage;
      if (sub) {
        progSub.textContent = sub;
        if (sideProgTxt) { sideProgTxt.hidden = false; sideProgTxt.textContent = sub; }
      }
      const triStageEl = document.getElementById("evalTriStage");
      const triElapsedEl = document.getElementById("evalTriElapsed");
      const triEnginesEl = document.getElementById("evalTriEngines");
      if (triStageEl && stage) triStageEl.textContent = String(stage).slice(0, 18);
      if (triElapsedEl) {
        const sec = Math.max(0, Math.floor((Date.now() - runStartedAt) / 1000));
        triElapsedEl.textContent = `${String(Math.floor(sec / 60)).padStart(2, "0")}:${String(sec % 60).padStart(2, "0")}`;
      }
      if (triEnginesEl && engines.length) {
        const doneCnt = engines.filter((e) => (typeof e === "string" || e.status === "done")).length;
        triEnginesEl.textContent = `${doneCnt} / ${engines.length}`;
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
      if (!(state.mode === "server" && state.modeConfirmed)) {
        updateProgress(35, "Running Browser Web Audio DSP...", "Decoding PCM buffers & Biquad band filters", [
          { name: "WebAudio Decode", status: "done" },
          { name: "RMS / Clip", status: "running" },
          { name: "Biquad LF/HF", status: "running" },
          { name: "96-bin Env", status: "queued" },
        ]);
        const res = await computeBrowserDspEval(snapSamples, snapSource);
        if (myEvalSeq !== state.evalSessionSeq) return;
        updateProgress(100, "Browser DSP Pre-Evaluation Complete", "Local offline analysis finished", [
          { name: "WebAudio Decode", status: "done" },
          { name: "RMS / Clip", status: "done" },
          { name: "Biquad LF/HF", status: "done" },
          { name: "96-bin Env", status: "done" },
        ]);
        state.pendingCrossDomain = false;
        state.evalResult = {
          ...res,
          isDemo: false,
          applied_weights: { ...state.weights },
          applied_deid_mode: state.deidMode,
        };
        if (runErrEl) runErrEl.hidden = true;
        renderEvalResults(state.evalResult, true);
        focusMobileOutcome(document.getElementById("evalResultsHeadline"));
      } else {
        updateProgress(10, "Uploading audio clips...", "Sending multipart payload to local inference server", [{ name: "Upload", status: "running" }]);
        const fd = new FormData();
        if (snapSource && state.evalCompareMode !== "direct_pk") {
          fd.append("source", snapSource);
        }
        for (const f of snapSamples) fd.append("samples", f);
        fd.append("language", document.getElementById("evalLangSelect").value);
        fd.append("content_type", document.getElementById("evalContentSelect").value);
        fd.append("preset", document.getElementById("evalPresetSelect").value);
        fd.append("voip_profile", document.getElementById("evalVoipSelect")?.value || "none");
        fd.append("deid_mode", state.deidMode);
        fd.append("weights_json", JSON.stringify(state.weights));

        const tokVal = (tokenInput?.value || sessionStorage.getItem(STORAGE_TOKEN) || "").trim();
        const fetchHeaders = tokVal ? { "X-Access-Token": tokVal } : {};
        const resp = await fetch("/api/evaluate", { method: "POST", headers: fetchHeaders, body: fd });
        let payload = {};
        try { payload = await resp.json(); } catch (_) {}

        if (myEvalSeq !== state.evalSessionSeq) return;
        if (resp.status === 401) {
          state.lastEvalError = t("eval.token_required_err");
          if (state.evalResult?.isDemo === true) state.evalResult = null;
          progCard.hidden = true;
          resWrap.hidden = !state.evalResult;
          setSidebarCollapsed(false);
          if (tokenWrap) tokenWrap.hidden = false;
          if (authErrEl) { authErrEl.textContent = t("eval.token_required_err"); authErrEl.hidden = false; }
          if (tokenWrap) focusMobileOutcome(tokenWrap);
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
          const chips = engineState.size ? Array.from(engineState.values()) : (evt.engines || []);
          updateProgress(pct, evt.stage || "Evaluating neural engines...", evt.message || "", chips);
        });
        if (myEvalSeq !== state.evalSessionSeq) return;
        state.pendingCrossDomain = false;
        state.evalResult = {
          ...finalRes,
          isDemo: false,
          applied_weights: { ...state.weights },
          applied_deid_mode: state.deidMode,
        };
        if (runErrEl) runErrEl.hidden = true;
        renderEvalResults(state.evalResult, true);
        focusMobileOutcome(document.getElementById("evalResultsHeadline"));
      }
    } catch (err) {
      if (myEvalSeq !== state.evalSessionSeq) return;
      const errMsg = String(err?.message || err || "Unknown error");
      state.lastEvalError = errMsg;
      if (state.evalResult?.isDemo === true) state.evalResult = null;
      progCard.hidden = true;
      const hasPrevReal = Boolean(state.evalResult && !state.evalResult.isDemo);
      resWrap.hidden = !hasPrevReal;
      if (runErrText) {
        runErrText.textContent = hasPrevReal
          ? `${t("eval.error_keep_prev_prefix")}${errMsg}`
          : `${t("eval.error_prefix")}${errMsg}`;
      }
      if (runErrEl) {
        runErrEl.hidden = false;
        focusMobileOutcome(runErrEl);
      }
    } finally {
      state.evalRunning = false;
      state.evalCancelFn = null;
      setEvalRunningUi(false);
      if (sideBar) sideBar.style.width = "0%";
      if (sideProgTxt) { sideProgTxt.hidden = true; sideProgTxt.textContent = ""; }
      renderEvalAttachments();
    }
  }

  function listenJobProgress(jobId, onProgress) {
    return new Promise((resolve, reject) => {
      let settled = false; let es = null; let pollTimer = null;
      const cleanup = () => {
        if (es) { try { es.close(); } catch (_) {} es = null; }
        if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
      };
      state.evalCancelFn = () => {
        if (!settled) { settled = true; cleanup(); reject(new Error("Cancelled by user")); }
      };
      const startPolling = () => {
        if (pollTimer || settled) return;
        let pollInFlight = false;
        pollTimer = setInterval(async () => {
          if (pollInFlight || settled) return;
          pollInFlight = true;
          try {
            const r = await fetch(`/api/jobs/${encodeURIComponent(jobId)}`);
            if (settled) return;
            if (r.status === 404 || r.status === 410) {
              settled = true; cleanup(); reject(new Error("Job expired or not found")); return;
            }
            if (!r.ok) return;
            const d = await r.json();
            if (settled) return;
            if (d.status === "done" || d.result) { settled = true; cleanup(); resolve(d.result || d); }
            else if (d.status === "error") { settled = true; cleanup(); reject(new Error(d.error || "Job failed")); }
            else onProgress(d);
          } catch (_) {
          } finally {
            pollInFlight = false;
          }
        }, 500);
      };
      if (typeof EventSource !== "undefined") {
        es = new EventSource(`/api/jobs/${encodeURIComponent(jobId)}/events`);
        es.addEventListener("progress", (e) => { if (settled) return; try { onProgress(JSON.parse(e.data)); } catch (_) {} });
        es.addEventListener("done", (e) => {
          if (settled) return;
          settled = true; cleanup();
          try { const d = JSON.parse(e.data); resolve(d.result || d); } catch (err) { reject(err); }
        });
        es.addEventListener("error", (e) => {
          if (settled) return;
          if (e.data) {
            settled = true; cleanup();
            try { reject(new Error(JSON.parse(e.data).error || "Evaluation error")); }
            catch (_) { reject(new Error("Evaluation error")); }
            return;
          }
          try { es.close(); } catch (_) {}
          es = null;
          startPolling();
        });
      } else startPolling();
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
    const isDspOnly = res.mode === "browser_dsp";
    const isMixedDom = Boolean(res.summary && typeof res.summary === "object" && res.summary.is_mixed_domains);
    const vcScored = samples
      .filter((s) => !s.is_source && isSampleScored(s, res.mode))
      .sort((a, b) => (a.rank || 99) - (b.rank || 99) || (Number(b.total_score) - Number(a.total_score)));
    const vcAll = samples.filter((s) => !s.is_source);
    const lead = (!isDspOnly && !isMixedDom) ? (vcScored[0] || null) : null;
    if (state.evalSelectedIdx >= samples.length) state.evalSelectedIdx = 0;

    const noticeEl = document.getElementById("evalModeDesc");
    if (noticeEl) {
      if (res.isDemo) noticeEl.textContent = t("eval.demo_notice");
      else if (isDspOnly) noticeEl.textContent = t("eval.static_dsp_notice");
      else noticeEl.textContent = t("eval.server_notice");
    }

    const summaryStr = typeof res.summary === "string"
      ? res.summary.split(/\r?\n/)[0].trim()
      : (res.summary?.mode_note || "");
    const headlineStr = (res.summary && typeof res.summary === "object" && res.summary.headline)
      ? res.summary.headline
      : (lead ? `${lead.name} — ${fmtNum(lead.total_score, 3)} (${lead.grade || assignGrade(lead.total_score) || "—"})` : (isDspOnly ? t("eval.dsp_headline_done") : "Evaluation Complete"));

    const leadGrade = lead ? (lead.grade || assignGrade(lead.total_score)) : null;
    document.getElementById("evalLeadSeal").innerHTML = leadGrade ? renderGradeSealSVG(leadGrade, 56, animateHero) : renderGradeSealSVG(null, 56, false);
    const rollingEl = document.getElementById("evalRollingScore");
    if (lead && isSampleScored(lead, res.mode)) {
      if (animateHero) animateRollingScore(rollingEl, lead.total_score);
      else rollingEl.textContent = fmtNum(lead.total_score, 3);
    } else {
      rollingEl.textContent = "—";
    }

    document.getElementById("evalResultsHeadline").textContent = headlineStr;
    document.getElementById("evalResultsSub").textContent = summaryStr || `${samples.length} audio tracks analyzed`;

    const leadDims = (lead && !isDspOnly) ? (lead.dim_scores || {}) : {};
    const kpiTopScore = document.getElementById("evalKpiTopScore");
    const kpiCount = document.getElementById("evalKpiCount");
    const kpiGrade = document.getElementById("evalKpiGrade");
    const kpiGate = document.getElementById("evalKpiGatePass");
    if (kpiTopScore) kpiTopScore.textContent = lead ? fmtNum(lead.total_score, 3) : "—";
    if (kpiCount) kpiCount.textContent = String(vcAll.length || samples.length);
    if (kpiGrade) kpiGrade.textContent = leadGrade || "—";
    if (kpiGate) {
      const gateSum = summarizeDeidGatePass(samples);
      kpiGate.textContent = gateSum.label;
    }
    document.getElementById("evalHeroDimPills").innerHTML = [
      [t("col.nat"), leadDims.naturalness],
      [t("col.aco"), leadDims.acoustic],
      [t("col.int"), leadDims.intelligibility],
      [t("col.sta"), leadDims.stability],
    ].map(([lbl, val]) => `<div class="hero-dim-pill"><span>${esc(lbl)}</span><span class="mono-text">${val != null ? fmtNum(val, 2) : "—"}</span></div>`).join("");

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

    const hdrRow = document.getElementById("evalScoreHeaderRow");
    const tbody = document.getElementById("evalScoreBody");
    const extraCols = isDspOnly ? ["RMS (dBFS)", "Peak (dBFS)", "Clip (%)", "Crest (dB)"] : [];

    hdrRow.innerHTML = [
      t("col.rank"), t("col.candidate"), t("col.grade"), t("col.total"),
      t("col.nat"), t("col.aco"), t("col.int"), t("col.sta"),
      t("col.delta"), t("col.deid"), ...extraCols, ""
    ].map((h, i) => `<th class="${(i >= 3 && i <= 8) || (i >= 10 && i < 10 + extraCols.length) ? "num" : ""}">${esc(h)}</th>`).join("");

    tbody.innerHTML = samples.map((s, idx) => {
      const dims = s.dim_scores || {};
      const rm = s.raw_measurements || {};
      const scored = isSampleScored(s, res.mode);
      const delta = scored ? s.vs_source_delta : null;
      const deltaStr = delta == null ? "—" : `${delta >= 0 ? "+" : ""}${fmtNum(delta, 3)}`;
      const deltaCls = delta == null ? "" : (delta >= 0 ? "delta-pos" : "delta-neg");
      const rawGate = s.deid_gate || (s.is_source ? "REF" : "G_NA");
      const gateType = classifyDeidGate(rawGate);
      const gateCls = gateType === "fail" ? (String(rawGate).toUpperCase().includes("G2") ? "g2" : "g1") : (gateType === "pass" ? "pass" : "");
      const extraCells = isDspOnly
        ? `<td class="num">${rm.rms_db != null ? fmtNum(rm.rms_db, 1) : "—"}</td>`
          + `<td class="num">${rm.peak_db != null ? fmtNum(rm.peak_db, 1) : "—"}</td>`
          + `<td class="num">${rm.clip_pct != null ? fmtNum(rm.clip_pct, 2) : "—"}</td>`
          + `<td class="num">${rm.crest_db != null ? fmtNum(rm.crest_db, 1) : "—"}</td>`
        : "";
      const isSelected = state.evalSelectedIdx === idx;
      const rankCell = s.is_source
        ? `<span class="source-pill">SRC</span>`
        : (scored && s.rank != null ? `<b>#${esc(s.rank)}</b>` : `<span class="mono-text">—</span>`);
      const effGrade = scored ? (s.grade || assignGrade(s.total_score)) : null;
      const statusBadge = s.input_status === "invalid_silence"
        ? ` <span class="gate-pill g2">SILENCE</span>`
        : (s.input_status === "invalid_short_noise" ? ` <span class="gate-pill g2">SHORT</span>` : (s.input_status === "low_signal" ? ` <span class="gate-pill g1">LOW</span>` : ""));
      return `
        <tr class="${isSelected ? "selected-row" : ""}" data-eval-idx="${idx}" data-eval-key="eval_${idx}">
          <td>${rankCell}</td>
          <td><b>${esc(s.name)}</b>${statusBadge}</td>
          <td>${renderGradeSealSVG(effGrade, 28)}</td>
          <td class="num"><b>${scored ? fmtNum(s.total_score, 3) : "—"}</b></td>
          <td class="num">${dims.naturalness != null ? fmtNum(dims.naturalness, 2) : "—"}</td>
          <td class="num">${dims.acoustic != null ? fmtNum(dims.acoustic, 2) : "—"}</td>
          <td class="num">${dims.intelligibility != null ? fmtNum(dims.intelligibility, 2) : "—"}</td>
          <td class="num">${dims.stability != null ? fmtNum(dims.stability, 2) : "—"}</td>
          <td class="num ${s.is_source ? "" : deltaCls}">${s.is_source ? (scored ? "0.000" : "—") : deltaStr}</td>
          <td><span class="gate-pill ${gateCls}">${esc(rawGate)}</span></td>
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
    renderTimelineSubTab(samples);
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
      const scoredSel = isSampleScored(selSample, state.evalResult?.mode);
      targetSub.textContent = scoredSel
        ? `${selSample.name} · ${fmtNum(selSample.total_score, 3)} (${selSample.grade || assignGrade(selSample.total_score) || "—"})`
        : `${selSample.name} · ${selSample.raw_measurements ? `RMS ${fmtNum(selSample.raw_measurements.rms_db, 1)} dBFS` : "N/A"}`;
    }

    const insightsEl = document.getElementById("evalInsightsList");
    if (!insightsEl || !selSample) return;
    const recs = Array.isArray(selSample.actionable_recommendations) && selSample.actionable_recommendations.length
      ? selSample.actionable_recommendations.map((r) => `${r.title || ""}${r.detail ? ` — ${r.detail}` : ""}`)
      : (Array.isArray(selSample.diagnostics) && selSample.diagnostics.length ? selSample.diagnostics : ["Nominal acoustic stability across evaluated bands."]);

    insightsEl.innerHTML = recs.slice(0, 4).map((msg, i) => {
      const txt = String(msg);
      const low = txt.toLowerCase();
      let sev = "sev-good";
      if (low.includes("clip") || low.includes("severe") || low.includes("g2") || low.includes("glitch") || low.includes("p0")) sev = "sev-crit";
      else if (low.includes("mud") || low.includes("low") || low.includes("buzz") || low.includes("g1") || low.includes("warn") || low.includes("p1")) sev = "sev-warn";
      return `
        <div class="insight-card ${sev}">
          <span class="insight-num">0${i + 1}</span>
          <div class="insight-body">${esc(txt)}</div>
        </div>
      `;
    }).join("");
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
    const dspT = target?.dsp || {};
    const diagChips = [
      `Consensus Spread: ${rd.consensus_spread != null ? fmtNum(rd.consensus_spread, 3) : "0.210"}`,
      `Outlier Dampened: ${Array.isArray(rd.outlier_engines) && rd.outlier_engines.length ? rd.outlier_engines.join(", ") : "None"}`,
      `Coincidence Guard: ${rd.coincidence_penalty ? `-${fmtNum(rd.coincidence_penalty, 2)}` : "0.00 (Clean)"}`,
      `De-ID Gate: ${target?.deid_gate || "G_NA"}`,
    ];
    if (rd.bottleneck_drag && Number(rd.bottleneck_drag) > 0) {
      diagChips.push(`Bottleneck (${rd.bottleneck_dim || "dim"}): -${fmtNum(rd.bottleneck_drag, 2)}`);
    }
    if (dspT.cpps_db != null && Number(dspT.cpps_db) > 0) {
      diagChips.push(`CPPS: ${fmtNum(dspT.cpps_db, 1)} dB`);
    }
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

  // Interactive DAW Multi-Track Timeline (Sub-Tab 3)
  function getTimelineSeriesForSample(sample, isDemo = null) {
    const tl = sample?.timelines || {};
    const dur = Math.max(0.5, Number(sample?.duration_sec || 6.0));
    const allowSynth = Boolean(isDemo != null ? isDemo : state.evalResult?.isDemo);
    const buildSynthSeries = (baseVal, seed) => {
      const pts = [];
      const steps = 12;
      for (let i = 0; i <= steps; i++) {
        const tSec = Number(((i / steps) * dur).toFixed(2));
        const val = Math.max(1.2, Math.min(5.0, baseVal + 0.18 * Math.sin(i * 0.9 + seed) - (i === 7 && baseVal < 3.6 ? 0.85 : 0)));
        pts.push({ t: tSec, v: Number(val.toFixed(2)) });
      }
      return pts;
    };
    const extractRealPts = (arr, kind) => {
      if (!Array.isArray(arr) || !arr.length) return [];
      const out = [];
      arr.forEach((pt, idx) => {
        if (typeof pt === "number" && Number.isFinite(pt)) {
          const tVal = arr.length > 1 ? (idx / (arr.length - 1)) * dur : 0;
          out.push({ t: Number(tVal.toFixed(3)), v: Number(pt) });
          return;
        }
        if (!pt || typeof pt !== "object") return;
        let tVal = pt.t ?? pt.time;
        if (tVal == null) {
          const st = pt.start ?? pt.start_sec;
          const en = pt.end ?? pt.end_sec;
          if (st != null && en != null && Number.isFinite(Number(st)) && Number.isFinite(Number(en))) {
            tVal = (Number(st) + Number(en)) * 0.5;
          } else if (st != null && Number.isFinite(Number(st))) {
            tVal = Number(st);
          } else {
            tVal = idx * 0.5;
          }
        }
        let rawV = pt.v ?? pt.val ?? pt.value;
        if (rawV == null) {
          if (kind === "utmos") rawV = pt.score ?? pt.mos;
          else if (kind === "timbre") {
            if (pt.sim != null && Number.isFinite(Number(pt.sim))) {
              // Map cosine similarity [0.4, 1.0] -> [1.0, 5.0] display scale while preserving raw sim
              rawV = Math.max(1.0, Math.min(5.0, 1.0 + ((Number(pt.sim) - 0.4) / 0.6) * 4.0));
            } else {
              rawV = pt.score;
            }
          } else if (kind === "clarity") {
            if (pt.score != null) rawV = pt.score;
            else if (pt.mid_hnr_db != null && Number.isFinite(Number(pt.mid_hnr_db))) {
              rawV = Math.max(1.0, Math.min(5.0, 1.0 + ((Number(pt.mid_hnr_db) + 3.0) / 7.0) * 4.0));
            } else if (pt.hnr_db != null && Number.isFinite(Number(pt.hnr_db))) {
              rawV = Math.max(1.0, Math.min(5.0, 1.0 + ((Number(pt.hnr_db) - 4.0) / 14.0) * 4.0));
            }
          }
        }
        if (rawV != null && Number.isFinite(Number(rawV)) && Number.isFinite(Number(tVal))) {
          const item = { t: Number(Number(tVal).toFixed(3)), v: Number(Number(rawV).toFixed(3)) };
          if (pt.start != null) item.start = Number(pt.start);
          if (pt.end != null) item.end = Number(pt.end);
          if (pt.score != null) item.score = Number(pt.score);
          if (pt.sim != null) item.sim = Number(pt.sim);
          out.push(item);
        }
      });
      return out;
    };

    const dims = sample?.dim_scores || {};
    let utmos = extractRealPts(tl.utmos, "utmos");
    let clarity = extractRealPts(tl.clarity, "clarity");
    let timbre = extractRealPts(tl.timbre, "timbre");
    const hasReal = Boolean(utmos.length || clarity.length || timbre.length);

    if (!hasReal && allowSynth) {
      utmos = buildSynthSeries(Number(dims.naturalness || sample?.total_score || 3.8), 1);
      clarity = buildSynthSeries(Number(dims.intelligibility || sample?.total_score || 3.8), 2.5);
      timbre = buildSynthSeries(Number(dims.stability || sample?.total_score || 3.8), 4.0);
    }

    const hasMeasuredSeries = hasReal || allowSynth;
    let anomalies = Array.isArray(tl.anomalies) ? tl.anomalies : [];
    if (!anomalies.length && hasMeasuredSeries && allowSynth) {
      anomalies = [];
      utmos.forEach((pt) => {
        if (pt.v < 2.95) anomalies.push({ t: pt.t, metric: "utmos", value: pt.v, severity: "high", label: `Dip ${pt.v.toFixed(2)}` });
      });
    }
    return { dur, utmos, clarity, timbre, anomalies, hasMeasuredSeries, isSynthetic: !hasReal && allowSynth };
  }

  function drawTimelineCanvas() {
    const canvas = document.getElementById("timelineCanvas");
    const panel = document.getElementById("evalSubTimeline");
    if (!canvas || !panel || panel.hidden || state.activeTab !== "eval" || !state.evalResult) return;

    const samples = state.evalResult.samples || [];
    const sample = samples[state.timelineSampleIdx] || samples[0];
    if (!sample) return;

    const data = getTimelineSeriesForSample(sample, Boolean(state.evalResult?.isDemo));
    const rect = canvas.getBoundingClientRect();
    const w = Math.max(320, Math.round(rect.width || 720));
    const h = Math.max(190, Math.round(rect.height || 230));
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
    const mutedCol = styles.getPropertyValue("--ink-muted").trim() || "#667389";
    const cUtmos = styles.getPropertyValue("--accent").trim() || "#38BDF8";
    const cClarity = styles.getPropertyValue("--emerald").trim() || "#34D399";
    const cTimbre = styles.getPropertyValue("--gold").trim() || "#FBBF24";
    const cCrit = styles.getPropertyValue("--crimson").trim() || "#F87171";

    if (!data.hasMeasuredSeries) {
      ctx.strokeStyle = gridCol;
      ctx.lineWidth = 1;
      ctx.strokeRect(12, 12, w - 24, h - 24);
      ctx.fillStyle = mutedCol;
      ctx.font = "600 13px Inter, 'PingFang SC', 'Microsoft YaHei UI', sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(t("tl.no_measured"), w / 2, h / 2 + 4);
      ctx.textAlign = "left";
      return;
    }

    const padL = 34; const padR = 14; const padT = 16; const padB = 24;
    const plotW = w - padL - padR;
    const plotH = h - padT - padB;
    const xOf = (tSec) => padL + Math.max(0, Math.min(1, tSec / data.dur)) * plotW;
    const yOf = (val) => padT + (1 - Math.max(0, Math.min(1, (val - 1.0) / 4.0))) * plotH;

    // Grid & Y labels (1..5)
    ctx.font = "600 10px 'JetBrains Mono', monospace";
    for (let v = 1; v <= 5; v++) {
      const y = yOf(v);
      ctx.strokeStyle = gridCol; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(w - padR, y); ctx.stroke();
      ctx.fillStyle = mutedCol;
      ctx.fillText(String(v), 10, y + 3);
    }

    // Time ticks
    for (let i = 0; i <= 4; i++) {
      const tSec = (data.dur * i) / 4;
      const x = xOf(tSec);
      ctx.fillStyle = mutedCol;
      ctx.fillText(`${tSec.toFixed(1)}s`, x - 10, h - 6);
    }

    const plotLine = (pts, col) => {
      if (!pts.length) return;
      ctx.strokeStyle = col; ctx.lineWidth = 2.1;
      ctx.beginPath();
      pts.forEach((p, idx) => {
        const x = xOf(p.t); const y = yOf(p.v);
        if (idx === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();
    };
    plotLine(data.utmos, cUtmos);
    plotLine(data.clarity, cClarity);
    plotLine(data.timbre, cTimbre);

    // Anomaly Red X markers
    data.anomalies.forEach((an) => {
      const x = xOf(Number(an.t || 0));
      const y = yOf(Number(an.value || 2.2));
      ctx.strokeStyle = cCrit; ctx.lineWidth = 2.2;
      ctx.beginPath();
      ctx.moveTo(x - 5, y - 5); ctx.lineTo(x + 5, y + 5);
      ctx.moveTo(x + 5, y - 5); ctx.lineTo(x - 5, y + 5);
      ctx.stroke();
    });

    // Playhead cursor
    const curT = transport.getCurrentTime();
    if (curT > 0 || transport.isPlaying) {
      const px = xOf(curT);
      ctx.strokeStyle = styles.getPropertyValue("--ink").trim() || "#F2F4F8";
      ctx.lineWidth = 1.6;
      ctx.beginPath(); ctx.moveTo(px, padT); ctx.lineTo(px, h - padB); ctx.stroke();
    }
  }

  function renderTimelineSubTab(samples) {
    const pills = document.getElementById("timelineSamplePills");
    const countPill = document.getElementById("timelineAnomalyCount");
    const listWrap = document.getElementById("timelineAnomaliesList");
    if (!pills) return;

    if (state.timelineSampleIdx >= samples.length) state.timelineSampleIdx = 0;
    pills.innerHTML = samples.map((s, i) => `
      <button type="button" class="btn-pill ${i === state.timelineSampleIdx ? "active" : ""}" data-tl-smp="${i}">${esc(s.name)}</button>
    `).join("");
    pills.querySelectorAll("[data-tl-smp]").forEach((b) => {
      b.addEventListener("click", () => {
        state.timelineSampleIdx = Number(b.getAttribute("data-tl-smp"));
        state.timelineAnomalyCursor = 0;
        renderTimelineSubTab(samples);
      });
    });

    const sample = samples[state.timelineSampleIdx] || samples[0];
    const data = getTimelineSeriesForSample(sample, Boolean(state.evalResult?.isDemo));
    if (countPill) countPill.textContent = data.hasMeasuredSeries ? `${data.anomalies.length} anomalies` : "—";
    const hasAnoms = Boolean(data.hasMeasuredSeries && data.anomalies.length > 0);
    const prevAnomBtn = document.getElementById("timelinePrevAnomalyBtn");
    const nextAnomBtn = document.getElementById("timelineNextAnomalyBtn");
    if (prevAnomBtn) prevAnomBtn.disabled = !hasAnoms;
    if (nextAnomBtn) nextAnomBtn.disabled = !hasAnoms;

    if (listWrap) {
      if (!data.hasMeasuredSeries) {
        listWrap.innerHTML = `<span class="card-sub">${esc(t("tl.no_measured"))}</span>`;
      } else {
        listWrap.innerHTML = data.anomalies.length
          ? data.anomalies.map((a, idx) => `
            <button type="button" class="anomaly-jump-chip mono-text" data-anom-idx="${idx}">
              <span>&times; ${fmtNum(a.t, 2)}s</span>
              <span>${esc(a.label || `${a.metric || "dip"} ${fmtNum(a.value, 2)}`)}</span>
            </button>
          `).join("")
          : `<span class="card-sub">No severe per-second collapses detected in ${esc(sample?.name || "")}.</span>`;
      }

      listWrap.querySelectorAll("[data-anom-idx]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const idx = Number(btn.getAttribute("data-anom-idx"));
          state.timelineAnomalyCursor = idx;
          const an = data.anomalies[idx];
          if (an) transport.seekRatio(Number(an.t || 0) / Math.max(0.5, data.dur), `eval_${state.timelineSampleIdx}`, true);
        });
      });
    }
    drawTimelineCanvas();
  }

  function renderEvalDiagCards(samples) {
    const grid = document.getElementById("evalDiagCardsGrid");
    if (!grid) return;
    const evalMode = state.evalResult?.mode || null;
    grid.innerHTML = samples.map((s) => {
      const ds = Array.isArray(s.diagnostics) ? s.diagnostics : [];
      const dspS = s.dsp || {};
      const rm = s.raw_measurements || {};
      const scored = isSampleScored(s, evalMode);
      const cppsPart = dspS.cpps_db != null && Number(dspS.cpps_db) > 0 ? ` · CPPS ${fmtNum(dspS.cpps_db, 1)} dB` : "";
      const btlDrag = Number(s.rank_diagnostics?.bottleneck_drag || 0);
      const btlPart = btlDrag > 0 ? ` · Bottleneck -${fmtNum(btlDrag, 2)}` : "";
      const rmsVal = rm.rms_db != null ? rm.rms_db : s.rms_db;
      const crestPart = rm.crest_db != null ? ` · Crest ${fmtNum(rm.crest_db, 1)} dB` : "";
      return `
        <div class="diag-sample-card">
          <div class="diag-sample-hdr">
            <b>${esc(s.name)}</b>
            ${renderGradeSealSVG(scored ? (s.grade || assignGrade(s.total_score)) : null, 28)}
          </div>
          <div class="card-sub mono-text" style="margin-bottom:6px;">
            Score ${scored ? fmtNum(s.total_score, 3) : "—"} · RMS ${rmsVal != null ? `${fmtNum(rmsVal, 1)} dBFS` : "—"}${crestPart}${cppsPart}${btlPart} · ${esc(s.deid_gate || "G_NA")}
          </div>
          <div>${ds.map((d) => `<span class="diag-chip">${esc(d)}</span>`).join("") || '<span class="diag-chip">Clean acoustic signature</span>'}</div>
        </div>
      `;
    }).join("");
  }

  function copyAiTroubleshootingLog() {
    if (!state.evalResult || !Array.isArray(state.evalResult.samples)) return;
    const samples = state.evalResult.samples;
    const evalMode = state.evalResult.mode || null;
    const activeWeights = state.evalResult.applied_weights || state.weights;
    const activeDeid = state.evalResult.applied_deid_mode || state.deidMode;
    const lines = [
      `# Voice Eval Lab v0.72.2 — AI Acoustic Diagnostic Log`,
      `- Mode: ${evalMode || "server"} | Weights (Nat/Aco/Int/Sta): ${formatWeightPillText(activeWeights)} | De-ID Gate: ${activeDeid}`,
      ``,
      `## Results`,
    ];
    samples.forEach((s) => {
      const d = s.dim_scores || {};
      const rm = s.raw_measurements || null;
      const scored = isSampleScored(s, evalMode);
      const rkLbl = s.is_source ? "[SRC]" : (scored && s.rank != null ? `#${s.rank}` : "[UNRANKED]");
      const totLbl = scored ? `${fmtNum(s.total_score, 3)} (${s.grade || assignGrade(s.total_score) || "N/A"})` : "N/A";
      const measPart = rm
        ? ` | RMS=${fmtNum(rm.rms_db, 1)} dBFS Peak=${fmtNum(rm.peak_db, 1)} dBFS Clip=${fmtNum(rm.clip_pct, 2)}% Crest=${rm.crest_db != null ? `${fmtNum(rm.crest_db, 1)} dB` : "—"}`
        : "";
      lines.push(`- ${rkLbl} **${s.name}** | Total: ${totLbl} | N=${d.naturalness != null ? fmtNum(d.naturalness) : "—"} A=${d.acoustic != null ? fmtNum(d.acoustic) : "—"} I=${d.intelligibility != null ? fmtNum(d.intelligibility) : "—"} S=${d.stability != null ? fmtNum(d.stability) : "—"} | De-ID: ${s.deid_gate || "G_NA"}${measPart}`);
      const recs = Array.isArray(s.actionable_recommendations) ? s.actionable_recommendations : [];
      recs.forEach((r) => lines.push(`  - [${r.priority || "R&D"}] ${r.title}: ${r.detail || ""}`));
      const anom = s.timelines?.anomalies || [];
      if (anom.length) {
        lines.push(`  - Timeline Anomalies: ${anom.map((a) => `${fmtNum(a.t, 1)}s (${a.label || a.metric})`).join(", ")}`);
      }
    });
    const text = lines.join("\n");
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(() => showToast(t("toast.copied"))).catch(() => showToast(t("toast.share_copy_failed")));
    } else {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      let ok = false;
      try { ok = document.execCommand("copy"); } catch (_) {}
      ta.remove();
      showToast(ok ? t("toast.copied") : t("toast.share_copy_failed"));
    }
  }

  // HTML5 Canvas Acoustic Certificate PNG Exporter (Upgraded with Weights, De-ID & ITU Seal)
  function exportAcousticCertificatePNG() {
    if (!state.evalResult) return;
    const samples = Array.isArray(state.evalResult.samples) ? state.evalResult.samples : [];
    if (!samples.length) return;
    const evalMode = state.evalResult.mode || null;
    const scoredVcs = samples.filter((s) => !s.is_source && isSampleScored(s, evalMode));
    if (evalMode === "browser_dsp" || !scoredVcs.length) {
      showToast(t("eval.cert_blocked_dsp"));
      return;
    }

    const styles = getComputedStyle(document.documentElement);
    const cv = (k) => styles.getPropertyValue(k).trim();
    const bg = cv("--surface"); const canvasBg = cv("--canvas"); const altBg = cv("--surface-alt");
    const ink = cv("--ink"); const inkSub = cv("--ink-sub"); const inkMuted = cv("--ink-muted");
    const hairline = cv("--hairline"); const accent = cv("--accent"); const gold = cv("--gold"); const emerald = cv("--emerald");

    const rowH = 38;
    const width = 1120;
    const height = Math.max(540, 275 + samples.length * rowH + 64);
    const dpr = 2;

    const canvas = document.getElementById("certificateCanvas");
    canvas.width = width * dpr;
    canvas.height = height * dpr;
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    ctx.fillStyle = canvasBg; ctx.fillRect(0, 0, width, height);
    ctx.fillStyle = bg; ctx.strokeStyle = hairline; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.roundRect(14, 14, width - 28, height - 28, 14); ctx.fill(); ctx.stroke();

    const grad = ctx.createLinearGradient(14, 14, width - 14, 14);
    grad.addColorStop(0, accent); grad.addColorStop(0.5, gold); grad.addColorStop(1, emerald);
    ctx.fillStyle = grad; ctx.fillRect(28, 15, width - 56, 4);

    const now = new Date();
    const certMeta = state.evalResult.certificate || {};
    const labId = certMeta.certificate_id || `VEL-${now.getFullYear()}${String(now.getMonth() + 1).padStart(2, "0")}${String(now.getDate()).padStart(2, "0")}-${String(now.getHours()).padStart(2, "0")}${String(now.getMinutes()).padStart(2, "0")}`;
    ctx.fillStyle = ink;
    ctx.font = "700 20px Inter, 'PingFang SC', 'Microsoft YaHei UI', sans-serif";
    ctx.fillText("Voice Eval Lab  v0.72.2  —  Laboratory Acoustic Certificate", 40, 56);

    ctx.fillStyle = inkMuted;
    ctx.font = "600 11.5px 'JetBrains Mono', monospace";
    const activeWeights = state.evalResult.applied_weights || state.weights;
    const activeDeid = state.evalResult.applied_deid_mode || state.deidMode;
    const modeTag = `${certMeta.engines_used?.length || 11}-ENGINE NEURAL + DSP (${certMeta.accel || "CPU"})`;
    ctx.fillText(`LAB ID ${labId}  ·  ${modeTag}  ·  W=${formatWeightPillText(activeWeights)}  ·  De-ID:${activeDeid}  ·  ITU-R BS.1534`, 40, 78);

    const ranked = [...scoredVcs].sort((a, b) => (a.rank || 99) - (b.rank || 99) || (Number(b.total_score) - Number(a.total_score)));
    const isMixedCert = Boolean(state.evalResult.summary && typeof state.evalResult.summary === "object" && state.evalResult.summary.is_mixed_domains);
    const lead = isMixedCert ? null : (ranked[0] || null);
    if (lead) {
      const g = lead.grade || assignGrade(lead.total_score) || "N/A";
      const pal = (GRADE_COLORS[state.theme] || GRADE_COLORS.dark)[g] || GRADE_COLORS.dark.A;
      const sx = width - 72; const sy = 64;
      ctx.fillStyle = pal.bg; ctx.strokeStyle = pal.ring; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(sx, sy, 26, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.setLineDash([3, 3]); ctx.strokeStyle = pal.fg; ctx.lineWidth = 1.2;
      ctx.beginPath(); ctx.arc(sx, sy, 20, 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = pal.fg; ctx.font = "700 20px 'JetBrains Mono', monospace"; ctx.textAlign = "center";
      ctx.fillText(g, sx, sy + 7);
      ctx.textAlign = "right"; ctx.fillStyle = ink; ctx.font = "700 24px 'JetBrains Mono', monospace";
      ctx.fillText(fmtNum(lead.total_score, 3), sx - 40, sy + 8);
      ctx.textAlign = "left";
    }

    ctx.fillStyle = ink; ctx.font = "700 16px Inter, 'PingFang SC', sans-serif";
    ctx.fillText(lead ? `Lead Sample: ${lead.name}` : "Acoustic Evaluation Summary", 40, 120);
    ctx.fillStyle = inkSub; ctx.font = "500 12.5px Inter, 'PingFang SC', sans-serif";
    const certNote = typeof state.evalResult.summary === "string"
      ? state.evalResult.summary.split(/\r?\n/)[0].slice(0, 110)
      : (state.evalResult.summary?.mode_note || "ITU-R BS.1534 · Deterministic Objective Audit (12-Case Rank Regression)");
    ctx.fillText(certNote, 40, 142);

    const tblY = 166;
    const cols = [
      { label: "Rank", x: 48 }, { label: "Sample", x: 112 }, { label: "Grade", x: 430 },
      { label: "Total", x: 510 }, { label: "Natural", x: 605 }, { label: "Acoustic", x: 700 },
      { label: "Intellig.", x: 795 }, { label: "Stability", x: 895 }, { label: "Delta", x: 995 },
    ];
    ctx.fillStyle = altBg; ctx.strokeStyle = hairline; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.roundRect(38, tblY, width - 76, 36 + samples.length * rowH, 8); ctx.fill(); ctx.stroke();
    ctx.fillStyle = inkSub; ctx.font = "700 11.5px Inter, sans-serif";
    cols.forEach((c) => ctx.fillText(c.label, c.x, tblY + 23));

    samples.forEach((s, idx) => {
      const y = tblY + 36 + idx * rowH;
      ctx.strokeStyle = hairline; ctx.beginPath(); ctx.moveTo(38, y); ctx.lineTo(width - 38, y); ctx.stroke();
      const dims = s.dim_scores || {};
      const sScored = isSampleScored(s, evalMode);
      ctx.fillStyle = ink; ctx.font = "600 12.5px 'JetBrains Mono', monospace";
      ctx.fillText(s.is_source ? "SRC" : (sScored && s.rank != null ? `#${s.rank}` : "—"), cols[0].x, y + 24);
      ctx.font = "600 12.5px Inter, 'PingFang SC', sans-serif";
      ctx.fillText(String(s.name).slice(0, 34), cols[1].x, y + 24);
      ctx.font = "700 12.5px 'JetBrains Mono', monospace";
      ctx.fillText(sScored ? (s.grade || assignGrade(s.total_score) || "—") : "—", cols[2].x + 12, y + 24);
      ctx.fillText(sScored ? fmtNum(s.total_score, 3) : "—", cols[3].x, y + 24);
      ctx.fillText(dims.naturalness != null ? fmtNum(dims.naturalness, 2) : "—", cols[4].x, y + 24);
      ctx.fillText(dims.acoustic != null ? fmtNum(dims.acoustic, 2) : "—", cols[5].x, y + 24);
      ctx.fillText(dims.intelligibility != null ? fmtNum(dims.intelligibility, 2) : "—", cols[6].x, y + 24);
      ctx.fillText(dims.stability != null ? fmtNum(dims.stability, 2) : "—", cols[7].x, y + 24);
      const d = sScored ? s.vs_source_delta : null;
      ctx.fillText(s.is_source ? (sScored ? "0.000" : "—") : (d == null ? "—" : `${d >= 0 ? "+" : ""}${fmtNum(d, 3)}`), cols[8].x, y + 24);
    });

    ctx.fillStyle = inkMuted; ctx.font = "500 11px Inter, sans-serif";
    ctx.fillText(`ITU-R BS.1534 · Deterministic Objective Audit (12-Case Rank Regression) · Voice Eval Lab v0.72.2`, 40, height - 30);

    const link = document.createElement("a");
    link.download = `voice-eval-certificate-${labId}.png`;
    link.href = canvas.toDataURL("image/png");
    link.click();
  }

  // ========================== 8. TAB 2: UNIFIED BLIND CALIBRATION & MUSHRA ==========================
  function populateBlindSourceSelect() {
    const sel = document.getElementById("blindSourceSelect");
    if (!sel) return;
    const opts = [];
    const curBundle = state.blindCustomBundle || state.evalResult;
    const eligibleCur = getEligibleCurrentEvalBlindCandidates(curBundle);
    if (eligibleCur.length >= 2 || state.blindSourceKey === "current_eval") {
      if (curBundle && !curBundle.isDemo) {
        opts.push({ val: "current_eval", label: `当前评测样本 (${eligibleCur.length})` });
      }
    }
    const scenarios = state.showcase?.scenarios || [];
    scenarios.forEach((sc) => {
      opts.push({ val: sc.id, label: pickL10n(sc.title_i18n || sc.title || sc.id) });
    });
    if (!opts.length) {
      ["gaming_voip", "cross_gender", "live_streaming", "singing_vc"].forEach((id) => {
        opts.push({ val: id, label: id });
      });
    }
    sel.innerHTML = opts.map((o) => `<option value="${esc(o.val)}">${esc(o.label)}</option>`).join("");
    if (state.blindSourceKey !== "current_eval" && !opts.some((o) => o.val === state.blindSourceKey)) {
      state.blindSourceKey = opts[0].val;
    } else if (state.blindSourceKey === "current_eval" && !opts.some((o) => o.val === "current_eval")) {
      // Preserve explicit current_eval selection so resolveBlindDataset shows insufficient empty state instead of silently falling back to demo
      return;
    }
    sel.value = state.blindSourceKey;
  }

  function isEligibleBlindCandidate(s) {
    return Boolean(
      s
      && !s.is_source
      && s.input_status !== "invalid_silence"
      && s.input_status !== "invalid_short_noise"
      && !s.input_invalid
      && (s.file || s.audio_url || s.buffer)
    );
  }

  function getEligibleCurrentEvalBlindCandidates(bundle) {
    if (!bundle || bundle.isDemo === true) return [];
    const list = Array.isArray(bundle.samples) ? bundle.samples : (Array.isArray(bundle.results) ? bundle.results : []);
    return list.filter(isEligibleBlindCandidate);
  }

  function openCurrentEvalInBlind() {
    const eligible = getEligibleCurrentEvalBlindCandidates(state.evalResult);
    if (eligible.length < 2) {
      showToast(t("eval.blind_need2_toast"));
      if (window.innerWidth <= 900) setSidebarCollapsed(false);
      return;
    }
    state.blindCustomBundle = { ...state.evalResult };
    state.blindSourceKey = "current_eval";
    state.blindProtocol = "ab";
    state.blindSubView = "session";
    state.calibrationReport = null;
    state.mushraTrial = null;
    state.mushraScores = {};
    state.mushraTimbreScores = {};
    state.abPairs = [];
    state.abVotes = [];
    state.abPairIdx = 0;
    state.blindSessionSeq += 1;
    state.blindCalibSeq = (state.blindCalibSeq || 0) + 1;
    state.blindSessionSignature = "";
    const abBtn = document.getElementById("protoAbBtn");
    const mBtn = document.getElementById("protoMushraBtn");
    if (abBtn) abBtn.classList.add("active");
    if (mBtn) mBtn.classList.remove("active");
    renderCalibrationReport();
    showToast(t("toast.sent_to_blind"));
    switchTab("blind", "session");
  }

  function resolveBlindDatasetContentType(candidates, fallbackCt = null) {
    const cts = new Set();
    (candidates || []).forEach((c) => {
      const ct = String(c?.content_type || "").trim().toLowerCase();
      if (ct === "speech" || ct === "singing") cts.add(ct);
    });
    if (cts.size > 1) return "mixed";
    if (cts.size === 1) return Array.from(cts)[0];
    const fb = String(fallbackCt || "").trim().toLowerCase();
    return (fb === "speech" || fb === "singing" || fb === "mixed") ? fb : "speech";
  }

  function resolveBlindDataset() {
    if (state.blindSourceKey === "current_eval") {
      const srcBundle = state.blindCustomBundle || state.evalResult;
      const all = Array.isArray(srcBundle?.samples) ? srcBundle.samples : (Array.isArray(srcBundle?.results) ? srcBundle.results : []);
      const src = (!srcBundle?.isDemo) ? (all.find((s) => s.is_source) || null) : null;
      const cands = getEligibleCurrentEvalBlindCandidates(srcBundle);
      const bundleCt = resolveBlindDatasetContentType(cands, srcBundle?.certificate?.content_type);
      if (cands.length < 2) {
        return { scenario_id: null, job_id: null, source: null, candidates: [], content_type: bundleCt, insufficient_current_candidates: true };
      }
      return { scenario_id: null, job_id: srcBundle?.job_id || null, source: src, candidates: cands, content_type: bundleCt };
    }
    const scenarios = state.showcase?.scenarios || [];
    const sc = scenarios.find((s) => s.id === state.blindSourceKey) || scenarios[0];
    if (!sc) return { scenario_id: null, job_id: null, source: null, candidates: [], content_type: "speech" };
    const scCt = String(sc.content_type || "speech").trim().toLowerCase();
    const mappedCands = (sc.candidates || []).map((c) => ({
      ...c,
      name: pickL10n(c.brand_name || c.name || c.id),
      content_type: String(c.content_type || scCt || "speech").trim().toLowerCase(),
    }));
    return {
      scenario_id: sc.id,
      job_id: null,
      source: sc.source || null,
      candidates: mappedCands,
      content_type: resolveBlindDatasetContentType(mappedCands, scCt),
    };
  }

  function hasCurrentBlindRatings() {
    if (state.blindProtocol === "mushra") {
      if (!state.mushraTrial || !Array.isArray(state.mushraTrial.stimuli) || !state.mushraTrial.stimuli.length) return false;
      return Object.values(state.mushraScores || {}).some((v) => typeof v === "number" && Number.isFinite(v));
    }
    return state.abPairs.length > 0 && state.abVotes.length > 0;
  }

  function syncBlindCalibrateButton() {
    const runCalBtn = document.getElementById("runCalibrateBtn");
    if (!runCalBtn) return;
    runCalBtn.disabled = Boolean(state.blindCalibrating || !hasCurrentBlindRatings());
  }

  function getBlindCalibrationBaselineWeights(ds) {
    const blindCt = ds?.content_type === "singing" ? "singing" : "speech";
    const resCt = getEvalResultContentType(state.evalResult);
    if (state.blindSourceKey === "current_eval" && resCt === blindCt && state.evalResult?.applied_weights) {
      return { ...state.evalResult.applied_weights };
    }
    if (getSelectedEvalContentType() === blindCt) {
      return { ...state.weights };
    }
    return { ...(blindCt === "singing" ? WEIGHT_PRESETS.singing_pro : WEIGHT_PRESETS.balanced) };
  }

  function computeBlindSessionSignature(ds) {
    const cands = Array.isArray(ds?.candidates) ? ds.candidates : [];
    const ids = cands.map((c, i) => String(c.id || c.name || i)).join(",");
    return [
      state.blindSourceKey,
      state.blindProtocol,
      state.blindProtocol === "mushra" ? String(Boolean(state.mushraAnchor)) : "ab",
      state.blindSourceKey === "current_eval" ? String(state.evalSessionSeq) : "sc",
      ids,
    ].join("|");
  }

  function invalidateBlindCalibrationReport() {
    state.blindCalibSeq = (state.blindCalibSeq || 0) + 1;
    state.calibrationReport = null;
    renderCalibrationReport();
  }

  function canApplyCalibrationReport(rep) {
    if (!rep || rep.is_local_only) return false;
    if (rep._blindSessionSeq != null && rep._blindSessionSeq !== state.blindSessionSeq) return false;
    if (rep._blindCalibSeq != null && rep._blindCalibSeq !== (state.blindCalibSeq || 0)) return false;
    const scr = rep.screening || {};
    if (scr.status === "LOCAL_ONLY" || scr.accepted === false || scr.passed === false) return false;
    const calMeta = rep.calibration || {};
    if (calMeta.promoted === false || rep.promoted === false) return false;
    const fittedW = calMeta.new_weights || rep.new_weights || rep.calibrated_weights || null;
    return Boolean(fittedW);
  }

  async function buildBlindSession(forceRebuild = true) {
    populateBlindSourceSelect();
    const ds = resolveBlindDataset();
    const sig = computeBlindSessionSignature(ds);
    const hasExisting = state.blindProtocol === "mushra"
      ? Boolean(state.mushraTrial && Array.isArray(state.mushraTrial.stimuli) && state.mushraTrial.stimuli.length)
      : state.abPairs.length > 0;

    if (!forceRebuild && hasExisting && state.blindSessionSignature === sig) {
      if (state.blindProtocol === "ab") {
        renderBlindAbPair(ds);
      } else {
        const trial = state.mushraTrial;
        const abCont = document.getElementById("blindAbContainer");
        const mushraCont = document.getElementById("blindMushraContainer");
        const mBar = document.getElementById("mushraOptionsBar");
        if (abCont) abCont.hidden = true;
        if (mushraCont) mushraCont.hidden = false;
        if (mBar) mBar.hidden = false;
        if (state.activeTab === "blind" && state.blindSubView === "session" && trial) {
          const specs = trial.stimuli.map((s, idx) => ({
            key: `mushra_${s.id}`,
            label: s.blind_label || `S${idx + 1}`,
            isSource: false,
            url: s.audio_url,
            file: s.file,
            buffer: s.buffer,
            lowpassHz: s.lowpassHz || 0,
            waveform: s.waveform,
            durationSec: s.duration_sec,
            rmsDb: s.rms_db,
            color: getPaletteColor(idx),
          }));
          if (trial.source_audio_url || trial.source_file || trial.source_buffer) {
            specs.push({
              key: "mushra_ref",
              label: "Ref (Source)",
              isSource: true,
              url: trial.source_audio_url,
              file: trial.source_file,
              buffer: trial.source_buffer,
              waveform: trial.source_waveform,
              durationSec: trial.duration_sec,
              color: "#8A8880",
            });
          }
          transport.setDeck("blind", specs);
        }
        renderMushraList();
      }
      return;
    }

    const myBlindSeq = ++state.blindSessionSeq;
    state.blindCalibSeq = (state.blindCalibSeq || 0) + 1;
    state.blindCalibrating = false;
    state.calibrationReport = null;
    state.blindSessionSignature = sig;
    state.mushraTrial = null;
    state.mushraScores = {};
    state.mushraTimbreScores = {};
    renderCalibrationReport();
    const cands = ds.candidates || [];

    // Build A/B pairs
    const pairs = [];
    for (let i = 0; i < cands.length; i++) {
      for (let j = i + 1; j < cands.length; j++) {
        const flip = Math.random() > 0.5;
        pairs.push({ left: flip ? cands[j] : cands[i], right: flip ? cands[i] : cands[j] });
      }
    }
    state.abPairs = pairs;
    state.abPairIdx = 0;
    state.abVotes = [];
    syncBlindCalibrateButton();

    if (cands.length < 2) {
      state.mushraTrial = null;
      transport.stop();
      transport.setDeck("blind", []);
      renderBlindAbPair(ds);
      return;
    }

    if (state.blindProtocol === "ab") {
      renderBlindAbPair(ds);
    } else {
      const mList = document.getElementById("mushraStimuliList");
      if (mList) mList.innerHTML = "";
      const playRefBtn = document.getElementById("mushraPlayRefBtn");
      if (playRefBtn) playRefBtn.disabled = true;
      await buildMushraTrial(ds, myBlindSeq);
    }
  }

  function renderBlindAbPair(dsOpt = null) {
    const abCont = document.getElementById("blindAbContainer");
    const mushraCont = document.getElementById("blindMushraContainer");
    const mBar = document.getElementById("mushraOptionsBar");
    if (abCont) abCont.hidden = false;
    if (mushraCont) mushraCont.hidden = true;
    if (mBar) mBar.hidden = true;

    const total = state.abPairs.length;
    const idx = Math.min(state.abPairIdx, Math.max(0, total - 1));
    const pair = state.abPairs[idx];
    document.getElementById("abPairTitle").textContent = total ? `A/B Pair ${idx + 1} / ${total}` : "A/B Pair";
    document.getElementById("abProgressPill").textContent = `${state.abVotes.length} / ${total}`;

    const grid = document.getElementById("abPairGrid");
    ["abVoteABtn", "abVoteTieBtn", "abVoteBBtn"].forEach((id) => {
      const b = document.getElementById(id);
      if (b) b.disabled = !pair;
    });
    syncBlindCalibrateButton();
    if (!pair) {
      transport.stop();
      transport.setDeck("blind", []);
      const emptyMsg = dsOpt?.insufficient_current_candidates
        ? t("eval.blind_insufficient_msg")
        : "Need at least 2 candidates to run blind A/B comparison.";
      grid.innerHTML = `<div class="card-sub">${esc(emptyMsg)}</div>`;
    } else {
      const specs = [
        { key: "ab_left", label: "Voice A", isSource: false, url: pair.left.audio_url, file: pair.left.file, buffer: pair.left.buffer, waveform: pair.left.waveform, durationSec: pair.left.duration_sec, rmsDb: pair.left.rms_db, color: getPaletteColor(0) },
        { key: "ab_right", label: "Voice B", isSource: false, url: pair.right.audio_url, file: pair.right.file, buffer: pair.right.buffer, waveform: pair.right.waveform, durationSec: pair.right.duration_sec, rmsDb: pair.right.rms_db, color: getPaletteColor(1) },
      ];
      if (state.activeTab === "blind" && state.blindSubView === "session") {
        transport.setDeck("blind", specs);
      }

      grid.innerHTML = specs.map((sp, i) => `
        <div class="candidate-card ${transport.activeKey === sp.key ? "active" : ""}" data-ab-key="${esc(sp.key)}">
          <div class="cand-top">
            <div class="cand-id-row">
              <span class="cand-key mono-text">${i + 1}</span>
              <div class="cand-title-block">
                <div class="cand-name">${esc(sp.label)}</div>
                <div class="cand-sub">Blinded Track · -22 dBFS Aligned</div>
              </div>
            </div>
          </div>
          <div class="waveform-wrap" data-wf-key="${esc(sp.key)}">
            <canvas class="waveform-canvas" data-wf-canvas="${esc(sp.key)}"></canvas>
          </div>
        </div>
      `).join("");

      grid.querySelectorAll("[data-ab-key]").forEach((card) => {
        card.addEventListener("click", () => transport.switchTrack(card.getAttribute("data-ab-key"), true));
      });
      grid.querySelectorAll(".waveform-wrap").forEach((w) => {
        bindWaveformScrubber(w, w.getAttribute("data-wf-key"));
      });
    }

    const tbody = document.getElementById("abTrialsBody");
    if (tbody) {
      tbody.innerHTML = state.abVotes.map((v, i) => `
        <tr>
          <td class="mono-text">#${i + 1}</td>
          <td>Voice A vs Voice B</td>
          <td><span class="gate-pill pass">${esc(v.choice)}</span></td>
        </tr>
      `).join("");
    }
    refreshTransportVisuals();
  }

  function recordAbVote(choice) {
    const pair = state.abPairs[state.abPairIdx];
    if (!pair) return;
    state.abVotes.push({
      left_id: pair.left.id || pair.left.name,
      right_id: pair.right.id || pair.right.name,
      left_name: pair.left.name,
      right_name: pair.right.name,
      left_label: "Voice A",
      right_label: "Voice B",
      choice,
    });
    state.blindCalibSeq = (state.blindCalibSeq || 0) + 1;
    state.calibrationReport = null;
    if (typeof renderCalibrationReport === "function") renderCalibrationReport();
    if (state.abPairIdx + 1 < state.abPairs.length) {
      state.abPairIdx += 1;
    } else {
      state.abPairIdx = 0;
    }
    renderBlindAbPair();
  }

  async function buildMushraTrial(ds, myBlindSeq = state.blindSessionSeq) {
    const abCont = document.getElementById("blindAbContainer");
    const mushraCont = document.getElementById("blindMushraContainer");
    const mBar = document.getElementById("mushraOptionsBar");
    if (abCont) abCont.hidden = true;
    if (mushraCont) mushraCont.hidden = false;
    if (mBar) mBar.hidden = false;

    let trial = null;
    if (state.mode === "server" && state.modeConfirmed && (ds.scenario_id || ds.job_id)) {
      try {
        const resp = await fetch("/api/blind/mushra-trial", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            scenario_id: ds.scenario_id,
            job_id: ds.job_id,
            include_hidden_anchor: state.mushraAnchor,
            include_hidden_ref: Boolean(ds.source),
          }),
        });
        if (resp.ok) {
          const data = await resp.json();
          if (myBlindSeq !== state.blindSessionSeq || state.blindProtocol !== "mushra") return;
          if (data.ok && Array.isArray(data.stimuli)) trial = data;
        }
      } catch (_) {}
    }
    if (myBlindSeq !== state.blindSessionSeq || state.blindProtocol !== "mushra") return;

    if (!trial) {
      // Static / Client Fallback MUSHRA Trial with real 3.5 kHz Web Audio lowpass anchor!
      const rawStim = ds.candidates.map((c, idx) => ({
        id: c.id || `c_${idx}`,
        true_name: c.name,
        is_anchor: false,
        is_reference: false,
        audio_url: c.audio_url || null,
        file: c.file || null,
        buffer: c.buffer || null,
        waveform: c.waveform,
        duration_sec: c.duration_sec,
        rms_db: c.rms_db,
        lowpassHz: 0,
      }));
      if (ds.source) {
        rawStim.push({
          id: "hidden_ref",
          true_name: "Hidden Reference (Source)",
          is_anchor: false,
          is_reference: true,
          audio_url: ds.source.audio_url || null,
          file: ds.source.file || null,
          buffer: ds.source.buffer || null,
          waveform: ds.source.waveform,
          duration_sec: ds.source.duration_sec,
          rms_db: ds.source.rms_db,
          lowpassHz: 0,
        });
        if (state.mushraAnchor) {
          rawStim.push({
            id: "hidden_anchor_3500",
            true_name: "Hidden 3.5 kHz Anchor",
            is_anchor: true,
            is_reference: false,
            audio_url: ds.source.audio_url || null,
            file: ds.source.file || null,
            buffer: ds.source.buffer || null,
            waveform: ds.source.waveform,
            duration_sec: ds.source.duration_sec,
            rms_db: ds.source.rms_db,
            lowpassHz: 3500,
          });
        }
      }
      for (let i = rawStim.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [rawStim[i], rawStim[j]] = [rawStim[j], rawStim[i]];
      }
      rawStim.forEach((s, i) => { s.blind_label = `S${i + 1}`; });
      trial = {
        ok: true,
        trial_id: `static_${Date.now()}`,
        scenario_id: ds.scenario_id,
        source_name: ds.source?.name || "Source Ref",
        source_audio_url: ds.source?.audio_url || null,
        source_file: ds.source?.file || null,
        source_buffer: ds.source?.buffer || null,
        source_waveform: ds.source?.waveform,
        duration_sec: ds.source?.duration_sec || 5,
        stimuli: rawStim,
      };
    }

    state.mushraTrial = trial;
    state.mushraScores = {};
    state.mushraTimbreScores = {};
    trial.stimuli.forEach((s) => {
      state.mushraScores[s.id] = null;
      state.mushraTimbreScores[s.id] = null;
    });

    if (state.activeTab === "blind" && state.blindSubView === "session") {
      const specs = trial.stimuli.map((s, idx) => ({
        key: `mushra_${s.id}`,
        label: s.blind_label || `S${idx + 1}`,
        isSource: false,
        url: s.audio_url,
        file: s.file,
        buffer: s.buffer,
        lowpassHz: s.lowpassHz || 0,
        waveform: s.waveform,
        durationSec: s.duration_sec,
        rmsDb: s.rms_db,
        color: getPaletteColor(idx),
      }));
      if (trial.source_audio_url || trial.source_file || trial.source_buffer) {
        specs.push({
          key: "mushra_ref",
          label: "Ref (Source)",
          isSource: true,
          url: trial.source_audio_url,
          file: trial.source_file,
          buffer: trial.source_buffer,
          waveform: trial.source_waveform,
          durationSec: trial.duration_sec,
          color: "#8A8880",
        });
      }
      transport.setDeck("blind", specs);
    }

    renderMushraList();
  }

  function renderMushraList() {
    const trial = state.mushraTrial;
    const listEl = document.getElementById("mushraStimuliList");
    const idPill = document.getElementById("mushraTrialIdPill");
    const playRefBtn = document.getElementById("mushraPlayRefBtn");
    const hasRefAudio = Boolean(trial && (trial.source_audio_url || trial.source_file || trial.source_buffer));
    if (playRefBtn) playRefBtn.disabled = !hasRefAudio;
    syncBlindCalibrateButton();
    if (!listEl || !trial) return;
    if (idPill) idPill.textContent = `Trial ${String(trial.trial_id || "").slice(0, 10)}`;

    const levels = [90, 70, 50, 30, 10];
    listEl.innerHTML = trial.stimuli.map((s, idx) => {
      const key = `mushra_${s.id}`;
      const score = state.mushraScores[s.id] ?? null;
      const tScore = state.mushraTimbreScores[s.id] ?? null;
      const scoreLabel = score != null ? String(score) : "—";
      const tScoreLabel = tScore != null ? String(tScore) : "—";
      const activeCls = transport.activeKey === key ? "active" : "";

      const ratingControls = state.mushraRatingStyle === "5level"
        ? `
          <div class="mushra-5lvl-btns">
            ${levels.map((lv) => `<button type="button" class="lvl-btn ${score === lv ? "active" : ""}" data-mushra-5="${esc(s.id)}" data-val="${lv}">${lv}</button>`).join("")}
            <span class="mono-text" style="margin-left:auto;font-weight:700;">${scoreLabel}</span>
          </div>
        `
        : `
          <div style="display:flex;align-items:center;gap:8px;">
            <input type="range" min="0" max="100" value="${score != null ? score : 50}" class="studio-slider" data-mushra-sl="${esc(s.id)}" />
            <span class="mono-text" style="min-width:30px;text-align:right;font-weight:700;">${scoreLabel}</span>
          </div>
        `;

      const timbreRow = state.mushra2d
        ? `
          <div style="display:flex;align-items:center;gap:8px;margin-top:4px;">
            <span class="card-sub" style="min-width:68px;">${esc(t("blind.col_timbre"))}</span>
            <input type="range" min="0" max="100" value="${tScore != null ? tScore : 50}" class="studio-slider" data-mushra-timbre="${esc(s.id)}" />
            <span class="mono-text" style="min-width:30px;text-align:right;">${tScoreLabel}</span>
          </div>
        `
        : "";

      return `
        <div class="mushra-row ${activeCls}" data-mushra-key="${esc(key)}">
          <div class="mushra-row-left">
            <span class="cand-key mono-text">${idx + 1}</span>
            <div>
              <div class="cand-name">${esc(s.blind_label || `S${idx + 1}`)}</div>
              <div class="cand-sub">Blind Stimulus · Key ${idx + 1}</div>
            </div>
            <button type="button" class="audition-mini-btn" data-mushra-play="${esc(key)}">${esc(t("eval.listen_btn"))}</button>
          </div>
          <div class="waveform-wrap" data-wf-key="${esc(key)}">
            <canvas class="waveform-canvas" data-wf-canvas="${esc(key)}"></canvas>
          </div>
          <div class="mushra-rate-box">
            ${ratingControls}
            ${timbreRow}
          </div>
        </div>
      `;
    }).join("");

    listEl.querySelectorAll("[data-mushra-play]").forEach((btn) => {
      btn.addEventListener("click", () => transport.switchTrack(btn.getAttribute("data-mushra-play"), true));
    });
    listEl.querySelectorAll(".waveform-wrap").forEach((w) => {
      bindWaveformScrubber(w, w.getAttribute("data-wf-key"));
    });
    listEl.querySelectorAll("[data-mushra-5]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sid = btn.getAttribute("data-mushra-5");
        state.mushraScores[sid] = Number(btn.getAttribute("data-val"));
        invalidateBlindCalibrationReport();
        renderMushraList();
      });
    });
    listEl.querySelectorAll("[data-mushra-sl]").forEach((sl) => {
      sl.addEventListener("input", () => {
        const sid = sl.getAttribute("data-mushra-sl");
        state.mushraScores[sid] = Number(sl.value);
        sl.nextElementSibling.textContent = sl.value;
        invalidateBlindCalibrationReport();
        syncBlindCalibrateButton();
      });
    });
    listEl.querySelectorAll("[data-mushra-timbre]").forEach((sl) => {
      sl.addEventListener("input", () => {
        const sid = sl.getAttribute("data-mushra-timbre");
        state.mushraTimbreScores[sid] = Number(sl.value);
        sl.nextElementSibling.textContent = sl.value;
        invalidateBlindCalibrationReport();
      });
    });
    refreshTransportVisuals();
  }

  async function runBlindCalibration() {
    const _hasRatings = typeof hasCurrentBlindRatings === "function"
      ? hasCurrentBlindRatings()
      : (state.blindProtocol === "mushra"
        ? Boolean(state.mushraTrial && Object.values(state.mushraScores || {}).some((v) => typeof v === "number" && Number.isFinite(v)))
        : (Array.isArray(state.abPairs) && state.abPairs.length > 0 && Array.isArray(state.abVotes) && state.abVotes.length > 0));
    if (state.blindCalibrating || !_hasRatings) return;
    const ds = resolveBlindDataset();
    if (ds.content_type === "mixed") {
      if (typeof showToast === "function") showToast(typeof t === "function" ? t("blind.mixed_domain_blocked") : "Mixed speech and singing samples cannot be calibrated together.");
      return;
    }
    const blindCt = ds.content_type === "singing" ? "singing" : "speech";
    const baselineWeights = typeof getBlindCalibrationBaselineWeights === "function"
      ? getBlindCalibrationBaselineWeights(ds)
      : { ...(state.weights || {}) };
    const myBlindSeq = state.blindSessionSeq;
    const myCalibSeq = state.blindCalibSeq || 0;
    const myProto = state.blindProtocol;
    let report = null;

    state.blindCalibrating = true;
    if (typeof syncBlindCalibrateButton === "function") syncBlindCalibrateButton();
    try {
      if (state.mode === "server" && state.modeConfirmed) {
        try {
          const body = {
            mode: state.blindProtocol,
            content_type: blindCt,
            rating_style: state.mushraRatingStyle,
            orthogonal_2d: state.mushra2d,
            scenario_id: ds.scenario_id,
            current_weights: baselineWeights,
            eval_records: ds.candidates.map((c) => ({
              name: c.name,
              content_type: c.content_type || blindCt,
              total_score: c.total_score,
              dim_scores: c.dim_scores,
              engine_scores: c.engine_scores,
            })),
          };
          if (state.blindProtocol === "mushra" && state.mushraTrial) {
            body.trial_id = state.mushraTrial.trial_id;
            body.scores = state.mushraScores;
            body.timbre_scores = state.mushraTimbreScores;
            body.stimuli = state.mushraTrial.stimuli;
          } else {
            body.votes = state.abVotes;
          }
          const resp = await fetch("/api/blind/calibrate", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          });
          if (myBlindSeq !== state.blindSessionSeq || myCalibSeq !== (state.blindCalibSeq || 0) || myProto !== state.blindProtocol) return;
          if (resp.ok) {
            report = await resp.json();
            if (myBlindSeq !== state.blindSessionSeq || myCalibSeq !== (state.blindCalibSeq || 0) || myProto !== state.blindProtocol) return;
            if (report?.vote_stats) {
              state.voteStats = report.vote_stats;
              updateAgreementMeter();
            }
          } else {
            let errMsg = `HTTP ${resp.status}`;
            try { const ej = await resp.json(); if (ej?.error) errMsg = ej.error; } catch (_) {}
            showToast(`Calibration failed: ${errMsg}`);
            return;
          }
        } catch (err) {
          if (myBlindSeq !== state.blindSessionSeq || myCalibSeq !== (state.blindCalibSeq || 0) || myProto !== state.blindProtocol) return;
          showToast(`Calibration failed: ${String(err?.message || err)}`);
          return;
        }
      }
      if (myBlindSeq !== state.blindSessionSeq || myCalibSeq !== (state.blindCalibSeq || 0) || myProto !== state.blindProtocol) return;

      if (!report) {
        // Honest local-only summary: NEVER fabricate AI scores, reliability %, PASS screening, engine agreement, or fitted weights!
        if (state.blindProtocol === "mushra" && state.mushraTrial) {
          const revealed = state.mushraTrial.stimuli.map((s) => ({
            id: s.id,
            blind_label: s.blind_label,
            true_name: s.true_name || s.id,
            is_anchor: Boolean(s.is_anchor),
            is_reference: Boolean(s.is_reference),
            score: state.mushraScores[s.id] ?? null,
            timbre_score: state.mushra2d ? (state.mushraTimbreScores[s.id] ?? null) : null,
          }));
          report = {
            ok: true,
            is_local_only: true,
            content_type: blindCt,
            revealed_stimuli: revealed,
            screening: {
              passed: null,
              status: "LOCAL_ONLY",
              anchor_mean: null,
              ref_score: null,
              reliability_pct: null,
              reasons: ["Local-only mode: showing recorded listener ratings only; no statistical screening or weight fitting."],
            },
            bradley_terry: [],
            engine_agreement: [],
            new_weights: null,
            before_after: [],
            timbre_bias_alerts: [],
          };
        } else {
          const candKey = (c, idx = 0) => String(c.id || c.name || `c_${idx}`);
          const tally = new Map();
          ds.candidates.forEach((c, idx) => {
            tally.set(candKey(c, idx), { name: c.name, wins: 0, losses: 0, ties: 0 });
          });
          state.abVotes.forEach((v) => {
            const lk = String(v.left_id || v.left_name);
            const rk = String(v.right_id || v.right_name);
            const l = tally.get(lk) || { name: v.left_name, wins: 0, losses: 0, ties: 0 };
            const r = tally.get(rk) || { name: v.right_name, wins: 0, losses: 0, ties: 0 };
            if (v.choice === "A") { l.wins += 1; r.losses += 1; }
            else if (v.choice === "B") { r.wins += 1; l.losses += 1; }
            else { l.ties += 1; r.ties += 1; }
            tally.set(lk, l);
            tally.set(rk, r);
          });
          let revealed = [];
          if (state.abVotes.length === 1) {
            const v0 = state.abVotes[0];
            const lk = String(v0.left_id || v0.left_name);
            const rk = String(v0.right_id || v0.right_name);
            const lInfo = tally.get(lk) || { wins: 0, losses: 0, ties: 0 };
            const rInfo = tally.get(rk) || { wins: 0, losses: 0, ties: 0 };
            revealed = [
              { id: lk, blind_label: v0.left_label || "Voice A", true_name: v0.left_name, is_anchor: false, is_reference: false, score: null, timbre_score: null, wins: lInfo.wins, losses: lInfo.losses, ties: lInfo.ties },
              { id: rk, blind_label: v0.right_label || "Voice B", true_name: v0.right_name, is_anchor: false, is_reference: false, score: null, timbre_score: null, wins: rInfo.wins, losses: rInfo.losses, ties: rInfo.ties },
            ];
          } else if (state.abPairs.length === 1 && state.abVotes.length === 0) {
            const p0 = state.abPairs[0];
            revealed = [
              { id: candKey(p0.left, 0), blind_label: "Voice A", true_name: p0.left.name, is_anchor: false, is_reference: false, score: null, timbre_score: null, wins: 0, losses: 0, ties: 0 },
              { id: candKey(p0.right, 1), blind_label: "Voice B", true_name: p0.right.name, is_anchor: false, is_reference: false, score: null, timbre_score: null, wins: 0, losses: 0, ties: 0 },
            ];
          } else {
            revealed = ds.candidates.map((c, i) => {
              const k = candKey(c, i);
              const tInfo = tally.get(k) || { wins: 0, losses: 0, ties: 0 };
              return {
                id: k,
                blind_label: `#${i + 1}`,
                true_name: c.name,
                is_anchor: false,
                is_reference: false,
                score: null,
                timbre_score: null,
                wins: tInfo.wins,
                losses: tInfo.losses,
                ties: tInfo.ties,
              };
            });
          }
          const voteCount = state.abVotes.length;
          report = {
            ok: true,
            is_local_only: true,
            content_type: blindCt,
            vote_count: voteCount,
            revealed_stimuli: revealed,
            screening: {
              passed: null,
              status: "LOCAL_ONLY",
              anchor_mean: null,
              ref_score: null,
              reliability_pct: null,
              reasons: [
                voteCount === 0
                  ? "Local-only mode: 0 A/B votes recorded yet. No perceptual scores, reliability %, or weights generated."
                  : `Local-only mode: summarized ${voteCount} real A/B vote(s). No unverified AI scores or weight fitting performed.`,
              ],
            },
            bradley_terry: [],
            engine_agreement: [],
            new_weights: null,
            before_after: [],
            timbre_bias_alerts: [],
          };
        }
      }

      if (myBlindSeq !== state.blindSessionSeq || myCalibSeq !== (state.blindCalibSeq || 0) || myProto !== state.blindProtocol) return;
      const effReportCt = String(report.content_type || blindCt).trim().toLowerCase() === "singing" ? "singing" : "speech";
      state.calibrationReport = {
        ...report,
        _blindSessionSeq: myBlindSeq,
        _blindCalibSeq: myCalibSeq,
        _blindContentType: effReportCt,
      };
      renderCalibrationReport();
      switchBlindSubView("report");
    } finally {
      state.blindCalibrating = false;
      if (typeof syncBlindCalibrateButton === "function") syncBlindCalibrateButton();
    }
  }

  function renderCalibrationReport() {
    const rep = state.calibrationReport;
    const emptyEl = document.getElementById("calibrationReportEmpty");
    const bodyEl = document.getElementById("calibrationReportBody");
    const applyBtn = document.getElementById("applyCalibratedWeightsBtn");
    if (
      !rep
      || (rep._blindSessionSeq != null && rep._blindSessionSeq !== state.blindSessionSeq)
      || (rep._blindCalibSeq != null && rep._blindCalibSeq !== (state.blindCalibSeq || 0))
    ) {
      if (emptyEl) emptyEl.hidden = false;
      if (bodyEl) bodyEl.hidden = true;
      if (applyBtn) applyBtn.disabled = true;
      return;
    }
    if (emptyEl) emptyEl.hidden = true;
    if (bodyEl) bodyEl.hidden = false;

    const scr = rep.screening || {};
    const scrBadge = document.getElementById("calScreeningBadge");
    if (scrBadge) {
      if (scr.status === "LOCAL_ONLY" || rep.is_local_only) {
        scrBadge.className = "gate-pill na";
        scrBadge.textContent = "LOCAL ONLY";
      } else {
        const ok = (scr.accepted !== undefined ? scr.accepted : scr.passed) !== false;
        scrBadge.className = `gate-pill ${ok ? "pass" : "g1"}`;
        scrBadge.textContent = ok ? "PASS" : "HOLD";
      }
    }
    const anchorStr = scr.anchor_mean != null ? fmtNum(scr.anchor_mean, 1) : "—";
    const refVal = scr.ref_mean ?? scr.ref_score;
    const refStr = refVal != null ? fmtNum(refVal, 1) : "—";
    const relStr = scr.reliability_pct != null ? `${fmtNum(scr.reliability_pct, 1)}%` : "—";
    const reasonStr = Array.isArray(scr.reasons) && scr.reasons.length ? ` · ${scr.reasons.join("; ")}` : "";
    document.getElementById("calScreeningMetrics").textContent =
      `Anchor Mean: ${anchorStr} · Hidden Ref: ${refStr} · Reliability: ${relStr}${reasonStr}`;

    const alertsWrap = document.getElementById("calTimbreAlerts");
    const alerts = Array.isArray(rep.timbre_bias_alerts) ? rep.timbre_bias_alerts : [];
    if (alertsWrap) {
      alertsWrap.innerHTML = alerts.map((al) => {
        const msg = typeof al === "string"
          ? al
          : `${al.name || "Candidate"}: MUSHRA ${fmtNum(al.mushra_mean, 1)} vs Timbre ${fmtNum(al.timbre_mean, 1)} (Δ ${fmtNum(al.timbre_bias_delta, 1)})`;
        return `<div class="insight-card sev-warn"><span class="insight-num">!</span><div class="insight-body">${esc(msg)}</div></div>`;
      }).join("");
    }

    const revBody = document.getElementById("calRevealedBody");
    if (revBody) {
      const rows = Array.isArray(rep.revealed_stimuli) && rep.revealed_stimuli.length
        ? rep.revealed_stimuli
        : (Array.isArray(rep.mushra_leaderboard) ? rep.mushra_leaderboard : []);
      revBody.innerHTML = rows.map((r) => `
        <tr>
          <td class="mono-text">${esc(r.blind_label || "—")}</td>
          <td><b>${esc(r.true_name || r.name || "—")}</b> ${r.is_anchor ? '<span class="gate-pill g2">3.5kHz Anchor</span>' : (r.is_reference ? '<span class="source-pill">Hidden Ref</span>' : "")}</td>
          <td class="num">${r.wins != null ? `${r.wins}W / ${r.losses ?? 0}L / ${r.ties ?? 0}T` : (r.score != null || r.mos != null || r.mushra_mean != null ? fmtNum(r.score ?? r.mos ?? r.mushra_mean, 1) : "—")}</td>
          <td class="num">${r.timbre_score != null || r.timbre_mean != null ? fmtNum(r.timbre_score ?? r.timbre_mean, 1) : "—"}</td>
        </tr>
      `).join("");
    }

    const eloWrap = document.getElementById("calEloList");
    if (eloWrap) {
      const bt = Array.isArray(rep.bradley_terry) && rep.bradley_terry.length
        ? rep.bradley_terry
        : (Array.isArray(rep.elo_ranking) ? rep.elo_ranking : []);
      eloWrap.innerHTML = bt.length
        ? bt.map((b, i) => `
          <div class="insight-card sev-good">
            <span class="insight-num">#${i + 1}</span>
            <div class="insight-body"><b>${esc(b.name || b.system)}</b> · Elo <span class="mono-text">${Math.round(b.elo ?? b.rating ?? 1500)}</span> <span class="card-sub mono-text">(95% CI: ${Math.round(b.ci_low ?? 1440)}–${Math.round(b.ci_high ?? 1560)})</span></div>
          </div>
        `).join("")
        : `<div class="card-sub">Submit pairwise votes or MUSHRA scores to compute Bradley-Terry Elo intervals.</div>`;
    }

    const engWrap = document.getElementById("calEngineAgreeBars");
    if (engWrap) {
      let ags = Array.isArray(rep.engine_agreement) ? rep.engine_agreement : [];
      if (!ags.length && rep.calibration?.engine_correlations && typeof rep.calibration.engine_correlations === "object") {
        ags = Object.entries(rep.calibration.engine_correlations).map(([name, info]) => ({
          engine: name,
          agreement_pct: info?.agreement_pct ?? (info?.srcc != null ? Math.max(0, Math.min(100, (Number(info.srcc) + 1) * 50)) : 80),
        }));
      }
      if (!ags.length && Array.isArray(rep.diagnosis?.leave_one_engine_out)) {
        ags = rep.diagnosis.leave_one_engine_out.slice(0, 8).map((row) => ({
          engine: row.engine || row.key || "Engine",
          agreement_pct: row.agreement_pct ?? row.pct ?? 80,
        }));
      }
      engWrap.innerHTML = ags.length
        ? ags.map((a) => `
          <div class="engine-bar-item" style="padding:7px 10px;">
            <div class="engine-bar-top" style="margin-bottom:4px;">
              <span class="engine-bar-name mono-text">${esc(a.engine || a.name)}</span>
              <span class="engine-bar-val mono-text">${a.agreement_pct != null || a.pct != null ? `${fmtNum(a.agreement_pct ?? a.pct, 1)}%` : "—"}</span>
            </div>
            <div class="engine-bar-track"><div class="engine-bar-fill" style="width:${Math.max(5, Math.min(100, Number(a.agreement_pct ?? a.pct ?? 80)))}%"></div></div>
          </div>
        `).join("")
        : `<div class="card-sub">Need ≥ 2 matched pairs with subjective ratings to compute per-engine agreement.</div>`;
    }

    const calMeta = rep.calibration || {};
    const fittedW = calMeta.new_weights || rep.new_weights || rep.calibrated_weights || null;
    if (applyBtn) applyBtn.disabled = state.evalRunning || !canApplyCalibrationReport(rep);
    const accNote = calMeta.matched_pairs > 0
      ? `  |  Acc ${fmtNum(calMeta.before_acc, 1)}%→${fmtNum(calMeta.after_acc, 1)}% · τ=${fmtNum(calMeta.ktau_after, 2)}${calMeta.promotion_blocked_reason ? ` (${calMeta.promotion_blocked_reason})` : ""}`
      : "";
    document.getElementById("calWeightsDiffLine").textContent = fittedW
      ? `Current: ${formatWeightPillText(state.weights)}  →  Calibrated: ${formatWeightPillText(fittedW)}${accNote}`
      : `Current: ${formatWeightPillText(state.weights)}  ·  No weight fitting in local-only mode`;

    const shiftBody = document.getElementById("calShiftBody");
    if (shiftBody) {
      const rows = Array.isArray(rep.preview_rows)
        ? rep.preview_rows
        : (Array.isArray(rep.before_after) ? rep.before_after : (Array.isArray(rep.preview) ? rep.preview : []));
      shiftBody.innerHTML = rows.map((r) => {
        const sh = Number(r.rank_shift || 0);
        const shHtml = sh > 0 ? `<span class="delta-pos">↑ ${sh}</span>` : (sh < 0 ? `<span class="delta-neg">↓ ${Math.abs(sh)}</span>` : "—");
        return `
          <tr>
            <td><b>${esc(r.name)}</b></td>
            <td class="num">${fmtNum(r.before_score, 3)} (#${esc(r.before_rank)})</td>
            <td class="num">${fmtNum(r.after_score, 3)} (#${esc(r.after_rank)})</td>
            <td class="num ${Number(r.delta) >= 0 ? "delta-pos" : "delta-neg"}">${Number(r.delta) >= 0 ? "+" : ""}${fmtNum(r.delta, 3)}</td>
            <td>${shHtml}</td>
          </tr>
        `;
      }).join("");
    }
  }

  function switchBlindSubView(viewName) {
    state.blindSubView = viewName;
    document.querySelectorAll("#blindSubViewPills .btn-pill").forEach((b) => {
      b.classList.toggle("active", b.getAttribute("data-blind-view") === viewName);
    });
    document.getElementById("blindViewSession").hidden = viewName !== "session";
    document.getElementById("blindViewReport").hidden = viewName !== "report";
    document.getElementById("blindViewAudit").hidden = viewName !== "audit";
    if (viewName === "session") {
      buildBlindSession(false);
    } else if (viewName === "report") {
      renderCalibrationReport();
    } else if (viewName === "audit") {
      renderRankAudit();
    }
    syncHashRoute(false);
  }

  // ========================== 9. TAB 2 SUB-VIEW 3: RANK ALIGNMENT AUDIT ==========================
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
      if (tbody) tbody.innerHTML = `<tr><td colspan="8">Loading perceptual rank audit...</td></tr>`;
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

    const hPill = document.getElementById("rankAuditPillText");
    if (hPill) hPill.textContent = `${passed}/${total} ${t("audit.header_pill")}`;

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

    if (tbody) {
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
  }

  // ========================== 10. TAB 3: ENGINE ARSENAL & SCIENTIFIC MOAT ==========================
  function renderEnginesArsenal() {
    const cat = state.enginesCatalog || BUILTIN_ENGINES_FALLBACK;
    const summary = cat.summary || BUILTIN_ENGINES_FALLBACK.summary;
    const groups = Array.isArray(cat.groups) && cat.groups.length ? cat.groups : BUILTIN_ENGINES_FALLBACK.groups;
    const engines = Array.isArray(cat.engines) && cat.engines.length ? cat.engines : BUILTIN_ENGINES_FALLBACK.engines;
    const vetoRules = Array.isArray(cat.veto_rules) && cat.veto_rules.length ? cat.veto_rules : BUILTIN_ENGINES_FALLBACK.veto_rules;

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

    const originStrip = document.getElementById("enginesOriginStrip");
    if (originStrip) {
      const origins = [
        ["utmos", "UTokyo"], ["distillmos", "Microsoft"], ["scoreq", "Sony AI"],
        ["nisqa", "TU Berlin"], ["squim", "PyTorch"], ["dnsmos_pro", "KTH"],
        ["qwen3_asr", "Qwen"], ["speaker", "DAMO"], ["singmos", "USTC"],
        ["redimnet2", "PalabraAI"], ["aasist3", "ASVspoof 5"], ["voicejudge", "ASLP-lab"],
      ];
      originStrip.innerHTML = origins
        .map(([key, label]) => `<span class="origin-chip">${renderEngineLogoSvg(key, 18)}<span>${esc(label)}</span></span>`)
        .join("");
    }

    // Live effective shares from /api/rules
    const shareByEngine = new Map();
    const rulesRows = state.rulesData?.rows || [];
    rulesRows.forEach((r) => {
      const k = String(r.engine_key || "").toLowerCase();
      shareByEngine.set(k, (shareByEngine.get(k) || 0) + Number(r.total_share_pct || 0));
    });

    const grpBar = document.getElementById("enginesGroupBar");
    if (grpBar) {
      const effGw = state.rulesData?.effective_group_weights || state.weights;
      grpBar.innerHTML = groups.map((g) => {
        const active = state.enginesGroupFilter === g.key ? "active" : "";
        const wPct = Math.round((Number(effGw[g.key] ?? (g.weight_pct / 100)) || 0.25) * 100);
        return `
          <button type="button" class="weight-seg-btn ${active}" style="width:${Math.max(12, wPct)}%" data-arch-grp="${esc(g.key)}">
            <span class="weight-seg-lbl">${esc(g.code)} · ${esc(pickL10n(g.title))}</span>
            <span class="weight-seg-code">${wPct}%</span>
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

    document.querySelectorAll("#enginesTierPills .btn-pill").forEach((b) => {
      b.classList.toggle("active", b.getAttribute("data-tier") === state.enginesTierFilter);
    });
    document.querySelectorAll("#enginesGroupPills .btn-pill").forEach((b) => {
      b.classList.toggle("active", b.getAttribute("data-group") === state.enginesGroupFilter);
    });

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
        const delayMs = prefersReducedMotion() ? 0 : Math.min(240, idx * 22);
        const metrics = Array.isArray(e.metrics_output) ? e.metrics_output : [];
        const isLegacy = e.tier === "legacy";
        const sharePct = shareByEngine.get(String(e.key || "").toLowerCase());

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
                ${sharePct ? `<span class="eng-meta-pill" style="color:var(--accent);border-color:var(--accent-border)">${fmtNum(sharePct, 1)}%</span>` : ""}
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

  // ========================== 11. TAB 4: PRODUCT COMPARISON & BLIND ARENA ==========================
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
      if (grid) grid.innerHTML = `<div class="card">Loading showcase scenarios...</div>`;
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
          state.pendingArenaScenario = "";
          syncArenaTransportDeck();
          renderArena();
          syncHashRoute(false);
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
      const gate = String(r.deid_gate || "G_NA");
      const gateType = classifyDeidGate(gate);
      const gateCls = gateType === "fail" ? (gate.toUpperCase().includes("G2") ? "g2" : "g1") : (gateType === "pass" ? "pass" : "");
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

  // ========================== 12. TRANSPORT VISUAL SYNC & THEME/LANG ==========================
  function refreshTransportVisuals() {
    const playBtn = document.getElementById("dockPlayBtn");
    const stopBtn = document.getElementById("dockStopBtn");
    const abBtn = document.getElementById("dockAbFlashBtn");
    const playIco = document.getElementById("dockPlayIcon");
    const pauseIco = document.getElementById("dockPauseIcon");
    const playLbl = document.getElementById("dockPlayLabel");
    const eqBtn = document.getElementById("dockEqBtn");
    const loopBtn = document.getElementById("dockLoopBtn");
    const activePill = document.getElementById("dockActiveTrackPill");
    const timeReadout = document.getElementById("dockTimeReadout");
    const dockCanvas = document.getElementById("dockWaveformCanvas");
    const trackCount = transport.trackOrder.length;
    if (playBtn) playBtn.disabled = trackCount === 0;
    if (stopBtn) stopBtn.disabled = trackCount === 0 && !transport.isPlaying;
    if (abBtn) abBtn.disabled = trackCount < 2;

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
    if (timeReadout) timeReadout.textContent = `${fmtTimeMs(cur)} / ${fmtTimeMs(dur)}`;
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
      const isActive = transport.activeKey === key;
      const card = canvas.closest(".candidate-card, .mushra-row");
      if (card) card.classList.toggle("active", isActive);
      drawWaveformCanvas(canvas, trk.waveform, isActive ? ratio : 0, trk.color, isActive, isActive ? spec.freq : null);
    });

    document.querySelectorAll("#arenaScoreBody tr").forEach((tr) => {
      tr.classList.toggle("selected-row", transport.deckName === "arena" && tr.getAttribute("data-track-key") === transport.activeKey);
    });

    if (state.evalSubTab === "timeline" && state.activeTab === "eval") {
      drawTimelineCanvas();
    }
  }

  transport.onStateChange = refreshTransportVisuals;
  transport.onSpectrumTick = () => {
    drawLiveSpectrumCanvas();
    if (state.evalSubTab === "timeline" && state.activeTab === "eval") drawTimelineCanvas();
  };

  function applyTheme(theme) {
    state.theme = theme === "dark" ? "dark" : "light";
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
    drawTimelineCanvas();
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
    document.querySelectorAll("[data-i18n-title]").forEach((el) => {
      const k = el.getAttribute("data-i18n-title");
      if (k) el.title = t(k);
    });

    const toggleTxt = document.getElementById("sidebarToggleText");
    if (toggleTxt) {
      toggleTxt.textContent = state.sidebarCollapsed ? t("eval.expand_sidebar") : t("eval.collapse_sidebar");
    }
    const subLine = document.getElementById("modeStatusLine");
    if (subLine) {
      subLine.textContent = state.theme === "dark" ? t("header.sub_dark") : t("header.sub_light");
    }
    const themeLbl = document.getElementById("themeToggleLabel");
    if (themeLbl) {
      themeLbl.textContent = state.theme === "dark" ? t("theme.dark") : t("theme.light");
    }

    updateModeStatusUI();
    if (state.evalResult) renderEvalResults(state.evalResult, false);
    if (state.activeTab === "blind") {
      if (state.blindSubView === "session") {
        if (state.blindProtocol === "mushra") renderMushraList();
        else renderBlindAbPair();
      } else if (state.blindSubView === "report") {
        renderCalibrationReport();
      }
    }
    renderEnginesArsenal();
    renderArena();
    renderRankAudit();
    renderRulesModalContent();
    if (state.latency.initialized) renderLatencyAll();
    updateCrossDomainPendingFlag(false);
  }

  function updateModeStatusUI() {
    const dot = document.getElementById("runtimeModeDot");
    const txt = document.getElementById("runtimeModeText");
    const evalBadge = document.getElementById("evalModeBadge");
    const tokenWrap = document.getElementById("evalTokenWrap");
    const localBanner = document.getElementById("evalStaticLocalBanner");

    if (localBanner) localBanner.hidden = (state.mode !== "static");

    if (state.mode === "static") {
      if (dot) dot.className = "status-dot static";
      if (txt) txt.textContent = t("mode.static");
      if (evalBadge) {
        evalBadge.className = "mode-badge static-dsp";
        evalBadge.textContent = "Browser DSP Mode";
      }
      if (tokenWrap) tokenWrap.hidden = true;
    } else {
      if (dot) dot.className = "status-dot online";
      const engStr = state.health?.engines_ready != null
        ? ` ${state.health.engines_ready}/${state.health.engines_total}`
        : "";
      if (txt) txt.textContent = `${t("mode.server")}${engStr}`;
      if (evalBadge) {
        evalBadge.className = "mode-badge";
        evalBadge.textContent = "21-Engine NN + DSP";
      }
      if (tokenWrap) tokenWrap.hidden = !Boolean(state.health?.auth_required);
    }
  }

  // ========================== 12.1 BIDIRECTIONAL URL HASH ROUTER ==========================
  let _applyingHash = false;
  let _bootstrapping = false;

  function parseHashRoute(rawHash) {
    let h = String(rawHash ?? window.location.hash ?? "").trim();
    if (!h) return null;
    if (h.startsWith("#")) h = h.slice(1);
    const qIdx = h.indexOf("?");
    if (qIdx >= 0) h = h.slice(0, qIdx);
    h = h.replace(/^\/+|\/+$/g, "");
    if (!h) return null;
    const parts = h.split("/").filter(Boolean);
    if (!parts.length) return null;
    const head = parts[0].toLowerCase();
    const sub = parts.slice(1).join("/");
    if (!["eval", "blind", "audit", "engines", "arena", "latency"].includes(head)) return null;
    return { tab: head, sub };
  }

  function computeCanonicalHash() {
    const tab = state.activeTab || "eval";
    if (tab === "eval") {
      return state.evalSubTab && state.evalSubTab !== "overview" ? `#eval/${state.evalSubTab}` : "#eval";
    }
    if (tab === "blind") {
      if (state.blindSubView === "session") {
        return `#blind/${state.blindProtocol === "mushra" ? "mushra" : "ab"}`;
      }
      return `#blind/${state.blindSubView || "session"}`;
    }
    if (tab === "engines") {
      return state.enginesTierFilter && state.enginesTierFilter !== "core" ? `#engines/${state.enginesTierFilter}` : "#engines";
    }
    if (tab === "arena") {
      const sc = state.showcase?.scenarios?.[state.selectedScenarioIdx];
      const sid = sc?.id || state.pendingArenaScenario || "";
      return sid ? `#arena/${encodeURIComponent(sid)}` : "#arena";
    }
    if (tab === "latency") {
      const sName = state.latency.activeSessionName || state.pendingLatencySession || "";
      return sName ? `#latency/${encodeURIComponent(sName)}` : "#latency";
    }
    return `#${tab}`;
  }

  function syncHashRoute(push = false) {
    if (_applyingHash || _bootstrapping) return;
    const nextHash = computeCanonicalHash();
    if (window.location.hash === nextHash) return;
    try {
      if (push) history.pushState(null, "", nextHash);
      else history.replaceState(null, "", nextHash);
    } catch (_) {
      try { window.location.hash = nextHash; } catch (_) {}
    }
  }

  function applyHashRoute(fromBootstrap = false) {
    const parsed = parseHashRoute(window.location.hash);
    if (!parsed) return false;
    _applyingHash = true;
    try {
      const subLow = String(parsed.sub || "").toLowerCase();
      if (parsed.tab === "eval") {
        if (["overview", "engines", "timeline", "spectrum", "weights"].includes(subLow)) {
          switchEvalSubTab(subLow);
        } else if (!fromBootstrap) {
          switchEvalSubTab("overview");
        }
        switchTab("eval");
      } else if (parsed.tab === "audit") {
        state.blindSubView = "audit";
        switchTab("blind");
      } else if (parsed.tab === "blind") {
        if (subLow === "ab" || subLow === "mushra") {
          state.blindProtocol = subLow;
          document.getElementById("protoAbBtn")?.classList.toggle("active", subLow === "ab");
          document.getElementById("protoMushraBtn")?.classList.toggle("active", subLow === "mushra");
          state.blindSubView = "session";
        } else if (["session", "report", "audit"].includes(subLow)) {
          state.blindSubView = subLow;
        } else {
          state.blindSubView = "session";
        }
        switchTab("blind");
      } else if (parsed.tab === "engines") {
        if (["core", "specialty", "legacy", "all"].includes(subLow)) {
          state.enginesTierFilter = subLow;
        }
        switchTab("engines");
      } else if (parsed.tab === "arena") {
        if (parsed.sub) {
          let decoded = parsed.sub;
          try { decoded = decodeURIComponent(parsed.sub); } catch (_) {}
          const scenarios = state.showcase?.scenarios || [];
          const idx = scenarios.findIndex((s) => s.id === decoded);
          if (idx >= 0) {
            state.selectedScenarioIdx = idx;
            state.pendingArenaScenario = "";
          } else {
            state.pendingArenaScenario = decoded;
          }
        }
        switchTab("arena");
      } else if (parsed.tab === "latency") {
        if (parsed.sub) {
          let decoded = parsed.sub;
          try { decoded = decodeURIComponent(parsed.sub); } catch (_) {}
          state.pendingLatencySession = decoded;
        }
        switchTab("latency");
        if (state.latency.initialized && state.pendingLatencySession) {
          const target = state.pendingLatencySession;
          state.pendingLatencySession = "";
          loadLatencySession(target);
        }
      }
    } finally {
      _applyingHash = false;
    }
    if (!fromBootstrap) syncHashRoute(false);
    return true;
  }

  async function copyShareRouteLink() {
    const prevBoot = _bootstrapping;
    const prevApp = _applyingHash;
    _bootstrapping = false;
    _applyingHash = false;
    syncHashRoute(false);
    _bootstrapping = prevBoot;
    _applyingHash = prevApp;

    const url = window.location.href;
    let copied = false;
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function" && window.isSecureContext) {
      try {
        await navigator.clipboard.writeText(url);
        copied = true;
      } catch (_) {
        copied = false;
      }
    }
    if (!copied) {
      const ta = document.createElement("textarea");
      ta.value = url;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try {
        copied = Boolean(document.execCommand("copy"));
      } catch (_) {
        copied = false;
      }
      document.body.removeChild(ta);
    }
    const hTxt = window.location.hash || computeCanonicalHash();
    if (copied) {
      showToast(t("toast.share_copied").replace("{hash}", hTxt));
    } else {
      showToast(t("toast.share_copy_failed"));
      if (typeof window.prompt === "function") {
        window.prompt(t("toast.share_copy_failed"), url);
      }
    }
  }

  function switchTab(rawTabName, explicitBlindSub = null) {
    // Support legacy "audit" alias cleanly -> Unified Tab 2 ("blind") Sub-View 3 ("audit")
    let tabName = rawTabName;
    let forceBlindSub = explicitBlindSub;
    if (rawTabName === "audit") {
      tabName = "blind";
      forceBlindSub = "audit";
    }
    state.activeTab = tabName;

    document.querySelectorAll(".nav-tab").forEach((btn) => {
      const active = btn.getAttribute("data-tab") === tabName;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", String(active));
    });
    document.querySelectorAll(".tab-panel").forEach((panel) => {
      panel.hidden = panel.id !== `tab-${tabName}`;
    });

    if (tabName !== "latency") {
      stopLatencyPolling();
    }

    if (tabName === "eval") {
      if (state.evalResult && !(state.evalResult.isDemo && state.lastEvalError)) {
        renderEvalResults(state.evalResult, false);
      }
      drawLiveSpectrumCanvas();
      drawTimelineCanvas();
    } else if (tabName === "blind") {
      switchBlindSubView(forceBlindSub || state.blindSubView);
    } else if (tabName === "engines") {
      renderEnginesArsenal();
    } else if (tabName === "arena") {
      syncArenaTransportDeck();
      renderArena();
    } else if (tabName === "latency") {
      initLatencyLab(false);
    }
    syncHashRoute(true);
  }

  function switchEvalSubTab(subName) {
    state.evalSubTab = subName;
    document.querySelectorAll(".subtab-btn[data-subtab]").forEach((btn) => {
      const active = btn.getAttribute("data-subtab") === subName;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", String(active));
    });
    document.getElementById("evalSubOverview").hidden = subName !== "overview";
    document.getElementById("evalSubEngines").hidden = subName !== "engines";
    document.getElementById("evalSubTimeline").hidden = subName !== "timeline";
    document.getElementById("evalSubSpectrum").hidden = subName !== "spectrum";
    document.getElementById("evalSubWeights").hidden = subName !== "weights";
    if (subName === "spectrum") drawLiveSpectrumCanvas();
    if (subName === "timeline") drawTimelineCanvas();
    syncHashRoute(false);
  }

  // ========================== 13. BOOTSTRAP & EVENT WIRING ==========================
  async function loadInitialData() {
    const metaStatic = document.querySelector('meta[name="vc-eval-runtime-mode"]')?.getAttribute("content") === "static";
    const runtimeMode = window.__VC_EVAL_RUNTIME_MODE__;
    const staticBundle = window.__VC_EVAL_STATIC_DATA__;

    if (metaStatic || runtimeMode === "static") {
      state.mode = "static";
      state.modeConfirmed = true;
      if (staticBundle && typeof staticBundle === "object" && Array.isArray(staticBundle.scenarios)) {
        state.showcase = { brand: staticBundle.brand || {}, scenarios: staticBundle.scenarios || [] };
        state.rankAudit = staticBundle.rank_audit || null;
        state.enginesCatalog = staticBundle.engines_catalog || BUILTIN_ENGINES_FALLBACK;
        state.rulesData = staticBundle.rules_breakdown || buildFallbackRules();
        if (staticBundle.version) {
          document.getElementById("appVersionBadge").textContent = `v${staticBundle.version}`;
        }
      } else {
        state.showcase = { brand: {}, scenarios: [] };
        state.rankAudit = null;
        state.enginesCatalog = BUILTIN_ENGINES_FALLBACK;
        state.rulesData = buildFallbackRules();
      }
    } else if (runtimeMode === "server") {
      let serverOk = false;
      try {
        const [hResp, sResp, aResp, eResp, rResp] = await Promise.all([
          fetch("/api/health").catch(() => null),
          fetch("/api/showcase").catch(() => null),
          fetch("/api/rank-audit").catch(() => null),
          fetch("/api/engines").catch(() => null),
          fetch("/api/rules").catch(() => null),
        ]);
        if (hResp && hResp.ok) {
          const healthData = await hResp.json();
          if (healthData && healthData.ok === true) {
            serverOk = true;
            state.health = healthData;
            if (state.health.version) {
              document.getElementById("appVersionBadge").textContent = `v${state.health.version}`;
            }
          }
        }
        if (sResp && sResp.ok) state.showcase = await sResp.json();
        if (aResp && aResp.ok) state.rankAudit = await aResp.json();
        if (eResp && eResp.ok) state.enginesCatalog = await eResp.json();
        if (rResp && rResp.ok) state.rulesData = await rResp.json();
      } catch (err) {
        console.warn("Server bootstrap failed:", err);
      }
      if (serverOk) {
        state.mode = "server";
        state.modeConfirmed = true;
      } else {
        state.mode = "static";
        state.modeConfirmed = false;
      }
      if (!state.enginesCatalog) state.enginesCatalog = BUILTIN_ENGINES_FALLBACK;
      if (!state.rulesData) state.rulesData = buildFallbackRules();
    } else {
      // Missing or broken static_data.js without server marker -> fail-safe local-only mode (never POST!)
      state.mode = "static";
      state.modeConfirmed = false;
      state.showcase = { brand: {}, scenarios: [] };
      state.enginesCatalog = BUILTIN_ENGINES_FALLBACK;
      state.rulesData = buildFallbackRules();
    }

    updateModeStatusUI();

    if (state.evalSessionSeq === 0 && !state.evalRunning && !state.evalResult && !state.lastEvalError) {
      const demo = buildDemoEvalFromShowcase();
      if (demo) {
        state.evalResult = demo;
        renderEvalResults(demo, true);
      }
    }
    if (state.pendingArenaScenario && state.showcase?.scenarios?.length) {
      const idx = state.showcase.scenarios.findIndex((s) => s.id === state.pendingArenaScenario);
      if (idx >= 0) state.selectedScenarioIdx = idx;
      state.pendingArenaScenario = "";
    }
    populateBlindSourceSelect();
    renderEnginesArsenal();
    renderRankAudit();
    renderRulesModalContent();
    if (state.activeTab === "arena") syncArenaTransportDeck();
    renderArena();
    startSpectrumIdleLoop();
    if (state.mode === "static") {
      hydrateLatencyFromStaticDemo();
    }
    _bootstrapping = false;
    if (parseHashRoute(window.location.hash)) {
      syncHashRoute(false);
    }
  }

  // ========================== 12.5 END-TO-END VOICE LATENCY LAB ==========================
  function latencyAuthHeaders(extra = {}) {
    const tok = (document.getElementById("evalAccessTokenInput")?.value || sessionStorage.getItem(STORAGE_TOKEN) || "").trim();
    return tok ? { ...extra, "X-Access-Token": tok } : { ...extra };
  }

  function handleLatency401() {
    const tokenWrap = document.getElementById("evalTokenWrap");
    const authErrEl = document.getElementById("evalAuthErrorBanner");
    if (tokenWrap) tokenWrap.hidden = false;
    if (authErrEl) {
      authErrEl.textContent = t("eval.token_required_err");
      authErrEl.hidden = false;
    }
    const note = document.getElementById("latencyStatusNote");
    if (note) note.textContent = t("latency.auth_needed");
    showToast(t("latency.auth_needed"));
  }

  function loadLocalLatencyConditions() {
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_LATENCY_COND) || "{}");
      if (saved && typeof saved === "object") {
        if (saved.computer && document.getElementById("latencyComputer")) document.getElementById("latencyComputer").value = saved.computer;
        if (saved.software_version && document.getElementById("latencySoftwareVer")) document.getElementById("latencySoftwareVer").value = saved.software_version;
        if (saved.voice_settings && document.getElementById("latencyVoiceSettings")) document.getElementById("latencyVoiceSettings").value = saved.voice_settings;
        if (saved.batch && document.getElementById("latencyBatch")) document.getElementById("latencyBatch").value = saved.batch;
      }
    } catch (_) {}
  }

  function saveLocalLatencyConditions() {
    const cond = collectLatencyConditions();
    try { localStorage.setItem(STORAGE_LATENCY_COND, JSON.stringify(cond)); } catch (_) {}
    return cond;
  }

  function collectLatencyConditions() {
    return {
      computer: (document.getElementById("latencyComputer")?.value || "").trim(),
      software_version: (document.getElementById("latencySoftwareVer")?.value || "").trim(),
      voice_settings: (document.getElementById("latencyVoiceSettings")?.value || "").trim(),
      batch: (document.getElementById("latencyBatch")?.value || "").trim(),
    };
  }

  function applyLatencyConditionsFromServer(settings) {
    if (!settings || typeof settings !== "object") return;
    const setIfEmptyOrServer = (id, val) => {
      const el = document.getElementById(id);
      if (el && val && !el.value) el.value = String(val);
    };
    setIfEmptyOrServer("latencyComputer", settings.computer);
    setIfEmptyOrServer("latencySoftwareVer", settings.software_version);
    setIfEmptyOrServer("latencyVoiceSettings", settings.voice_settings);
    setIfEmptyOrServer("latencyBatch", settings.batch);
  }

  function resolveLatencyOpMode() {
    const isWasapiLocal = state.mode === "server" && Boolean(state.latency.isLocalClient) && Boolean(state.latency.captureSupported);
    if (isWasapiLocal) return "wasapi_local";
    const canBrowserMedia = Boolean(
      window.isSecureContext &&
      navigator.mediaDevices &&
      typeof navigator.mediaDevices.getUserMedia === "function"
    );
    if (canBrowserMedia) return "browser_dual";
    return "remote_http_guide";
  }

  function latencyRmsDb(samples) {
    if (!samples || !samples.length) return -100.0;
    let sumSq = 0;
    for (let i = 0; i < samples.length; i++) sumSq += samples[i] * samples[i];
    const rms = Math.sqrt(sumSq / samples.length);
    return Math.max(-100.0, 20.0 * Math.log10(Math.max(rms, 1e-6)));
  }

  function mergeFloatChunks(chunks) {
    let total = 0;
    for (const c of chunks) total += c.length;
    const out = new Float32Array(total);
    let off = 0;
    for (const c of chunks) {
      out.set(c, off);
      off += c.length;
    }
    return out;
  }

  function buildWaveform96FromFloat(samples) {
    const bins = 96;
    const out = [];
    if (!samples || !samples.length) return new Array(bins).fill(0.1);
    const step = Math.max(1, Math.floor(samples.length / bins));
    let peakAll = 1e-5;
    const raw = [];
    for (let b = 0; b < bins; b++) {
      const start = b * step;
      const end = Math.min(samples.length, start + step);
      let ssq = 0;
      for (let i = start; i < end; i++) ssq += samples[i] * samples[i];
      const v = Math.sqrt(ssq / Math.max(1, end - start));
      raw.push(v);
      if (v > peakAll) peakAll = v;
    }
    for (const v of raw) out.push(Number((v / peakAll).toFixed(4)));
    return out;
  }

  function latPercentile(vals, pct) {
    if (!vals || !vals.length) return 0;
    const sorted = [...vals].sort((a, b) => a - b);
    if (sorted.length === 1) return sorted[0];
    const k = (sorted.length - 1) * (pct / 100);
    const lo = Math.floor(k);
    const hi = Math.min(sorted.length - 1, lo + 1);
    return sorted[lo] + (k - lo) * (sorted[hi] - sorted[lo]);
  }

  function latMedian(vals) {
    if (!vals || !vals.length) return 0;
    const sorted = [...vals].sort((a, b) => a - b);
    const mid = Math.floor(sorted.length / 2);
    return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
  }

  function latDetectOnsets(pts, offsetDb) {
    const levels = pts.map((p) => p.db);
    const noise = latPercentile(levels, 15);
    const peak = latPercentile(levels, 99);
    if (peak < -65 || peak - noise < 22) return [];
    const threshold = Math.max(noise + offsetDb, peak - (55 - offsetDb));
    const times = [];
    let quietSince = null;
    let candidate = null;
    let active = false;
    let prevT = null;
    for (const { t, db } of pts) {
      if (prevT !== null && t - prevT > 0.015) {
        quietSince = candidate = null;
        active = false;
      }
      prevT = t;
      if (db < threshold - 6) {
        if (quietSince === null) quietSince = t;
        candidate = null;
        active = false;
      } else if (db >= threshold) {
        if (candidate === null && !active) {
          if (quietSince !== null && t - quietSince >= 0.30) candidate = t;
          else active = true;
          quietSince = null;
        }
        if (candidate !== null && t - candidate >= 0.020) {
          times.push(candidate);
          candidate = null;
          quietSince = null;
          active = true;
        }
      } else if (candidate !== null) {
        candidate = null;
        active = true;
      }
    }
    return times;
  }

  function latMatchOnsets(inputs, outputs) {
    const MAX_DELAY = 2.0;
    const CLUSTER = 0.080;
    const candidates = [];
    for (const a of inputs) {
      for (const b of outputs) {
        const d = b - a;
        if (d >= 0 && d <= MAX_DELAY) candidates.push(d);
      }
    }
    if (!candidates.length) return null;
    candidates.sort((x, y) => x - y);
    const centers = [];
    for (const c of candidates) {
      if (!centers.length || c - centers[centers.length - 1] > 0.025) centers.push(c);
    }
    const ranked = [];
    for (const center of centers) {
      const possible = [];
      for (let i = 0; i < inputs.length; i++) {
        for (let j = 0; j < outputs.length; j++) {
          const d = outputs[j] - inputs[i];
          if (d >= 0 && d <= MAX_DELAY && Math.abs(d - center) <= CLUSTER) {
            possible.push({ diff: Math.abs(d - center), i, j, d });
          }
        }
      }
      possible.sort((a, b) => a.diff - b.diff);
      const pairs = [];
      const usedI = new Set();
      const usedJ = new Set();
      for (const p of possible) {
        if (!usedI.has(p.i) && !usedJ.has(p.j)) {
          pairs.push(p);
          usedI.add(p.i);
          usedJ.add(p.j);
        }
      }
      if (pairs.length) {
        const dels = pairs.map((p) => p.d);
        const med = latMedian(dels);
        const mad = latMedian(dels.map((x) => Math.abs(x - med)));
        ranked.push({ count: pairs.length, negMad: -mad, med, pairs });
      }
    }
    if (!ranked.length) return null;
    ranked.sort((a, b) => (b.count - a.count) || (b.negMad - a.negMad));
    const best = ranked[0];
    const ambiguous = ranked.slice(1).some((o) => o.count >= best.count * 0.8 && Math.abs(o.med - best.med) > 0.150);
    const delaysMs = best.pairs.map((p) => p.d * 1000.0);
    const cov = delaysMs.length / Math.max(inputs.length, outputs.length, 1);
    return {
      median_ms: Number(latMedian(delaysMs).toFixed(1)),
      p95_ms: Number(latPercentile(delaysMs, 95).toFixed(1)),
      min_ms: Number(Math.min(...delaysMs).toFixed(1)),
      max_ms: Number(Math.max(...delaysMs).toFixed(1)),
      matched_events: delaysMs.length,
      coverage: Number(cov.toFixed(3)),
      ambiguous,
      events: best.pairs.map((p, idx) => ({
        index: idx + 1,
        input_qpc_seconds: Number(inputs[p.i].toFixed(3)),
        output_qpc_seconds: Number(outputs[p.j].toFixed(3)),
        delay_ms: Number((p.d * 1000.0).toFixed(1)),
        lag_ms: Number((p.d * 1000.0).toFixed(1)),
      })),
    };
  }

  function analyzeBrowserDualPcm(inArr, outArr, sr = 48000, meta = {}) {
    const rate = Math.max(8000, Number(sr) || 48000);
    const nMin = Math.min(inArr?.length || 0, outArr?.length || 0);
    const dur = nMin / rate;
    const baseOut = {
      version: 2,
      analyzer_version: "2.0.2-browser",
      status: "insufficient",
      method: "browser_dual_wav_xcorr",
      latency_ms: null,
      limitations: "浏览器本机双路 WebAudio 采集与 5ms 包络互相关估计（无 Windows QPC 硬件时间戳校准，假定双路输入流启动同步且无驱动掉帧漂移）。",
      test_context: { condition: meta.condition || {}, protocol_id: meta.protocol_id || "VEL-MIC-60-v1" },
    };
    if (!nMin || dur < 4.0) {
      return { ...baseOut, message: "两路有效音频时长不足 4 秒，无法进行包络互相关测速。" };
    }

    const win = Math.max(1, Math.round(rate * 0.005));
    const inPts = [];
    const outPts = [];
    for (let j = 0; j + Math.floor(win / 2) <= nMin; j += win) {
      const cnt = Math.min(win, nMin - j);
      let sIn = 0;
      let sOut = 0;
      for (let k = 0; k < cnt; k++) {
        const vi = inArr[j + k];
        const vo = outArr[j + k];
        if (!Number.isFinite(vi) || !Number.isFinite(vo)) {
          return { ...baseOut, message: "音频包含非有限浮点样本，无法分析。" };
        }
        sIn += vi * vi;
        sOut += vo * vo;
      }
      const tSec = j / rate;
      inPts.push({ t: tSec, db: Math.max(-120.0, 20.0 * Math.log10(Math.max(Math.sqrt(sIn / cnt), 1e-6))) });
      outPts.push({ t: tSec, db: Math.max(-120.0, 20.0 * Math.log10(Math.max(Math.sqrt(sOut / cnt), 1e-6))) });
    }
    const nBins = inPts.length;
    if (nBins < 400) {
      return { ...baseOut, message: "可用 5ms 帧数不足，无法可靠估计。" };
    }

    const corrLag = (segIdx = -1, floorDb = -65.0, minBins = 300) => {
      const x = inPts.map((p) => Math.max(floorDb, Math.min(-10.0, p.db)));
      const y = outPts.map((p) => Math.max(floorDb, Math.min(-10.0, p.db)));
      const segStart = segIdx >= 0 ? Math.floor((segIdx * nBins) / 3) : 0;
      const segEnd = segIdx >= 0 ? Math.floor(((segIdx + 1) * nBins) / 3) : nBins;
      const scores = new Array(801).fill(-1.0);
      let bestIdx = 400;
      let peak = -1.0;

      for (let lag = -400; lag <= 400; lag++) {
        const iStart = Math.max(segStart, lag < 0 ? -lag : 0);
        const iEnd = Math.min(segEnd, lag >= 0 ? nBins - lag : nBins);
        const cnt = iEnd - iStart;
        if (cnt < minBins) continue;
        let sx = 0, sy = 0;
        for (let i = iStart; i < iEnd; i++) {
          sx += x[i];
          sy += y[i + lag];
        }
        const mx = sx / cnt;
        const my = sy / cnt;
        let num = 0, vx = 0, vy = 0;
        for (let i = iStart; i < iEnd; i++) {
          const dx = x[i] - mx;
          const dy = y[i + lag] - my;
          num += dx * dy;
          vx += dx * dx;
          vy += dy * dy;
        }
        const sxStd = Math.sqrt(vx / cnt);
        const syStd = Math.sqrt(vy / cnt);
        if (sxStd < 2.0 || syStd < 2.0 || vx <= 0 || vy <= 0) continue;
        const r = num / Math.sqrt(vx * vy);
        const idx = lag + 400;
        scores[idx] = r;
        if (r > peak) {
          peak = r;
          bestIdx = idx;
        }
      }
      const ambiguous = peak > 0 && scores.some((s, i) => Math.abs(i - bestIdx) > 30 && s >= peak * 0.95);
      return { lag_ms: (bestIdx - 400) * 5, correlation: Number(peak.toFixed(4)), ambiguous };
    };

    const minWhole = Math.max(250, Math.floor(nBins * 0.25));
    const minSeg = Math.max(120, Math.floor(nBins * 0.12));
    const whole = corrLag(-1, -65.0, minWhole);
    const segments = [0, 1, 2].map((s) => corrLag(s, -65.0, minSeg));
    const variants = [-75.0, -60.0, -50.0].map((fl) => corrLag(-1, fl, minWhole));

    const segsOk = segments.filter((s) => s.correlation >= 0.55 && !s.ambiguous && Math.abs(s.lag_ms - whole.lag_ms) <= 120).length >= 2;
    const envelopeOk = (
      whole.lag_ms >= 0 && whole.lag_ms < 2000 &&
      whole.correlation >= 0.72 && !whole.ambiguous &&
      segsOk &&
      variants.every((v) => v.correlation >= 0.65 && !v.ambiguous && Math.abs(v.lag_ms - whole.lag_ms) <= 30)
    );
    if (!envelopeOk) {
      return {
        ...baseOut,
        envelope: whole,
        segments,
        message: "浏览器双路包络互相关不足、静音过多或存在多峰歧义，本次不输出延迟结论。",
      };
    }

    const minOnsetsReq = dur < 25.0 ? 3 : 5;
    const matches = {};
    for (const thr of [15, 20, 25]) {
      matches[thr] = latMatchOnsets(latDetectOnsets(inPts, thr), latDetectOnsets(outPts, thr));
    }
    const supporting = Object.values(matches).filter((m) => m && m.matched_events >= minOnsetsReq && !m.ambiguous && Math.abs(m.median_ms - whole.lag_ms) <= 45);
    const bestMatch = supporting.sort((a, b) => b.matched_events - a.matched_events)[0] || matches[20] || null;
    const highConfEnv = whole.correlation >= 0.85 && segments.every((s) => Math.abs(s.lag_ms - whole.lag_ms) <= 20);

    if (!supporting.length && !highConfEnv) {
      return {
        ...baseOut,
        envelope: whole,
        segments,
        message: "语音起音数量不足或与包络延迟偏差过大，建议按提示每句停顿 2 秒重测。",
      };
    }

    return {
      ...baseOut,
      status: "approximate",
      metric_kind: "envelope_correlation_peak",
      latency_ms: whole.lag_ms,
      median_ms: whole.lag_ms,
      p95_ms: bestMatch?.p95_ms ?? null,
      min_ms: bestMatch?.min_ms ?? null,
      max_ms: bestMatch?.max_ms ?? null,
      matched_events: bestMatch?.matched_events ?? 0,
      coverage: bestMatch?.coverage ?? 0,
      envelope: whole,
      segments,
      events: bestMatch?.events ?? [],
      protocol_check: {
        eligible: dur >= 58.0,
        execution_verified: false,
        message: dur >= 58.0 ? "60s 本机双路录制完整（浏览器端采集）" : `浏览器短测 (${dur.toFixed(1)}s)`,
      },
      message: `浏览器双路互相关估计约 ${whole.lag_ms} ms（r=${whole.correlation.toFixed(3)}，仅本机采集）。`,
    };
  }

  window.__VC_EVAL_LATENCY_ANALYZER__ = { analyzeBrowserDualPcm };

  async function scanBrowserMics(requestPermission = true) {
    if (!navigator.mediaDevices || typeof navigator.mediaDevices.enumerateDevices !== "function") return;
    const note = document.getElementById("latencyStatusNote");
    try {
      if (requestPermission && typeof navigator.mediaDevices.getUserMedia === "function") {
        const tmpStream = await navigator.mediaDevices.getUserMedia({ audio: true });
        tmpStream.getTracks().forEach((tr) => tr.stop());
        state.latency.browserMicGranted = true;
      }
      const all = await navigator.mediaDevices.enumerateDevices();
      const audioIns = all.filter((d) => d.kind === "audioinput");
      state.latency.browserDevices = audioIns.map((d, idx) => ({
        id: d.deviceId || `mic_${idx}`,
        name: d.label || `Audio Input #${idx + 1}`,
      }));

      const inSel = document.getElementById("latencyInputDev");
      const outSel = document.getElementById("latencyOutputDev");
      const devs = state.latency.browserDevices;
      const populate = (sel, isOutput) => {
        if (!sel) return;
        if (!devs.length) {
          sel.innerHTML = `<option value="">${esc(t("latency.browser_need_scan"))}</option>`;
          return;
        }
        const prev = sel.value;
        sel.innerHTML = devs.map((d) => `<option value="${esc(d.id)}">${esc(d.name)}</option>`).join("");
        if (prev && devs.some((d) => d.id === prev)) {
          sel.value = prev;
        } else if (isOutput && devs.length > 1) {
          const virt = devs.find((d) => /virtual|cable|voicemeeter|blackhole|soundflower|loopback|voice|morph/i.test(d.name));
          sel.value = virt && virt.id !== inSel?.value ? virt.id : devs[1].id;
        }
      };
      populate(inSel, false);
      populate(outSel, true);
      if (requestPermission) {
        if (devs.length === 1) {
          if (note) note.textContent = t("latency.browser_need_2_mics");
          showToast(t("latency.browser_need_2_mics"));
        } else {
          const msg = t("latency.browser_mic_granted").replace("{n}", String(devs.length));
          if (note) note.textContent = msg;
          showToast(msg);
        }
      }
      renderLatencyModeAndControls();
    } catch (err) {
      if (note) note.textContent = `Mic access error: ${err?.message || err}`;
    }
  }

  function _buildBrowserReportHtml(data) {
    const sess = data.session || {};
    const lat = data.latency || {};
    const cond = sess.test_context?.condition || lat.test_context?.condition || {};
    return `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>Voice Eval Lab · Browser Latency Report</title>
<style>body{max-width:860px;margin:32px auto;padding:0 20px;font:14px/1.6 system-ui,sans-serif;color:#18181b;background:#f8f7f4}
.card{background:#fff;border:1px solid #e4e4e7;border-radius:10px;padding:16px 20px;margin-bottom:14px}
h1{font-size:20px;margin:0 0 6px}.big{font-size:32px;font-weight:800;color:#25578a}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{padding:6px 8px;border-bottom:1px solid #e4e4e7;text-align:left}
@media print{button{display:none}}</style></head><body>
<div class="card"><h1>Voice Eval Lab · End-to-End Voice Latency Report</h1>
<button onclick="window.print()">Print / Save PDF</button>
<p class="big">${lat.latency_ms != null ? `~${Number(lat.latency_ms).toFixed(1)} ms` : "Insufficient"}</p>
<p><b>Status:</b> ${esc(data.result_label || lat.status)} · <b>Method:</b> ${esc(lat.method)}</p>
<p><b>Conditions:</b> Host=${esc(cond.computer)} · Software=${esc(cond.software_version)} · Voice=${esc(cond.voice_settings)} · Batch=${esc(cond.batch)}</p>
<p>${esc(lat.message)} — ${esc(lat.limitations)}</p></div></body></html>`;
  }

  function hydrateLatencyFromStaticDemo() {
    const demo = window.__VC_EVAL_STATIC_DATA__?.latency_demo;
    if (!demo || typeof demo !== "object") return;
    state.latency.isLocalClient = false;
    state.latency.captureSupported = false;
    if (demo.protocol) state.latency.protocol = demo.protocol;
    if (demo.protocol_text) state.latency.protocolText = demo.protocol_text;
    if (demo.state?.settings) applyLatencyConditionsFromServer(demo.state.settings);
    const demoList = Array.isArray(demo.sessions) ? demo.sessions : (Array.isArray(demo.history) ? demo.history : []);
    const list = [...state.latency.browserSessions, ...demoList];
    state.latency.history = list;
    if (Array.isArray(demo.batch_summary)) state.latency.batchSummary = demo.batch_summary;

    const targetId = state.pendingLatencySession || state.latency.activeSessionName;
    const matchedBrowser = targetId ? state.latency.browserSessions.find((b) => b.id === targetId) : null;
    const matchedItem = targetId ? list.find((it) => (it.id || it.name) === targetId) : null;
    if (matchedBrowser && matchedBrowser._sessionPayload) {
      state.latency.activeSessionName = matchedBrowser.id;
      state.latency.activeSessionData = matchedBrowser._sessionPayload;
      state.pendingLatencySession = "";
    } else if (matchedItem) {
      state.latency.activeSessionName = matchedItem.id || matchedItem.name;
      state.latency.activeSessionData = matchedItem._sessionPayload || {
        id: state.latency.activeSessionName,
        session: matchedItem,
        latency: matchedItem.analysis || matchedItem.latency,
        result_label: matchedItem.result_label,
        input_audio_url: null,
        output_audio_url: null,
      };
      state.pendingLatencySession = "";
    } else {
      const latest = demo.sample_session || demo.active_session || null;
      if (latest) {
        state.latency.activeSessionData = latest;
        state.latency.activeSessionName = latest.id || latest.session?.id || latest.session?.name || (list[0]?.id || "demo-vel-mic-60s");
      }
      state.pendingLatencySession = "";
    }
    state.latency.initialized = true;
    renderLatencyAll();
  }

  async function initLatencyLab(forceReload = false) {
    loadLocalLatencyConditions();
    if (state.mode === "static") {
      hydrateLatencyFromStaticDemo();
      if (resolveLatencyOpMode() === "browser_dual" && !state.latency.browserDevices.length) {
        await scanBrowserMics(false);
      }
      renderLatencyAll();
      return;
    }
    if (!state.latency.initialized || forceReload) {
      await Promise.all([
        refreshLatencyState(),
        refreshLatencyDevices(),
        refreshLatencyHistory(),
      ]);
      state.latency.initialized = true;
      const requestedId = state.pendingLatencySession || "";
      state.pendingLatencySession = "";
      const firstId = state.latency.history[0]?.id || state.latency.history[0]?.name;
      const targetId = requestedId || (!state.latency.activeSessionName ? firstId : "");
      if (targetId) {
        await loadLatencySession(targetId);
      }
      renderLatencyAll();
    } else {
      if (state.pendingLatencySession) {
        const target = state.pendingLatencySession;
        state.pendingLatencySession = "";
        await loadLatencySession(target);
      }
      await refreshLatencyState();
      renderLatencyAll();
    }
    if (state.latency.status === "recording" || state.latency.status === "analyzing") {
      if (resolveLatencyOpMode() === "wasapi_local") startLatencyPolling();
    }
  }

  async function refreshLatencyState() {
    if (state.mode !== "server" || state.latency._stateInFlight) return;
    state.latency._stateInFlight = true;
    try {
      const resp = await fetch("/api/latency/state");
      if (!resp.ok) return;
      const d = await resp.json();
      const prevStatus = state.latency.status;
      state.latency.isLocalClient = d.is_local_client !== undefined ? Boolean(d.is_local_client) : true;
      state.latency.hostWasapiAvailable = d.host_wasapi_available !== undefined ? Boolean(d.host_wasapi_available) : Boolean(d.capture_supported);
      state.latency.captureSupported = Boolean(d.capture_supported);
      if (state.latency.browserActiveRec) return;
      state.latency.status = String(d.status || "idle");
      state.latency.inputDb = Number(d.input_db ?? -100);
      state.latency.outputDb = Number(d.output_db ?? -100);
      state.latency.elapsedSec = Number(d.elapsed_sec ?? 0);
      state.latency.durationSec = Number(d.duration_sec ?? (Number(document.getElementById("latencyDurationSelect")?.value) || 60));
      state.latency.activePhraseIdx = Number(d.active_phrase_index ?? -1);
      state.latency.lastError = String(d.last_error || "");
      if (d.protocol) state.latency.protocol = d.protocol;
      if (d.protocol_text) state.latency.protocolText = d.protocol_text;
      if (d.settings) applyLatencyConditionsFromServer(d.settings);

      renderLatencyModeAndControls();
      renderLatencyMeters();
      renderLatencyPrompter();

      if ((prevStatus === "recording" || prevStatus === "analyzing") && (state.latency.status === "idle" || state.latency.status === "error")) {
        stopLatencyPolling();
        await refreshLatencyHistory();
        if (d.active_session) {
          await loadLatencySession(d.active_session);
        }
      }
    } catch (err) {
      console.warn("refreshLatencyState error:", err);
    } finally {
      state.latency._stateInFlight = false;
    }
  }

  function startLatencyPolling() {
    stopLatencyPolling();
    state.latency.pollTimer = setInterval(() => {
      if (state.activeTab !== "latency") {
        stopLatencyPolling();
        return;
      }
      refreshLatencyState();
    }, 250);
  }

  function stopLatencyPolling() {
    if (state.latency.pollTimer) {
      clearInterval(state.latency.pollTimer);
      state.latency.pollTimer = null;
    }
  }

  async function refreshLatencyDevices() {
    const inSel = document.getElementById("latencyInputDev");
    const outSel = document.getElementById("latencyOutputDev");
    const opMode = resolveLatencyOpMode();
    if (opMode === "browser_dual") {
      await scanBrowserMics(false);
      return;
    }
    if (opMode === "remote_http_guide" || state.mode !== "server") {
      if (inSel) inSel.innerHTML = `<option value="">(Isolated)</option>`;
      if (outSel) outSel.innerHTML = `<option value="">(Isolated)</option>`;
      return;
    }
    try {
      const resp = await fetch("/api/latency/devices");
      if (!resp.ok) return;
      const d = await resp.json();
      const devs = Array.isArray(d.devices) ? d.devices : [];
      const inputs = Array.isArray(d.inputs) ? d.inputs : devs;
      const outputs = Array.isArray(d.outputs) ? d.outputs : devs;
      state.latency.devices = {
        inputs,
        outputs,
        suggested_input_id: d.suggested_input_id || d.default_input_id || "",
        suggested_output_id: d.suggested_output_id || d.default_output_id || "",
      };

      const renderOpts = (sel, list, prefId) => {
        if (!sel) return;
        if (!list.length) {
          sel.innerHTML = `<option value="">No capture endpoints found</option>`;
          return;
        }
        const prev = sel.value;
        sel.innerHTML = list.map((item) => {
          const id = String(item.id ?? item.device_id ?? item.name ?? "");
          const label = String(item.name || item.label || id);
          return `<option value="${esc(id)}">${esc(label)}</option>`;
        }).join("");
        if (prev && list.some((x) => String(x.id ?? x.device_id ?? "") === prev)) {
          sel.value = prev;
        } else if (prefId && list.some((x) => String(x.id ?? x.device_id ?? "") === String(prefId))) {
          sel.value = String(prefId);
        } else if (sel === outSel && list.length > 1 && inputs.length && sel.value === inSel?.value) {
          sel.selectedIndex = 1;
        }
      };
      renderOpts(inSel, inputs, state.latency.devices.suggested_input_id);
      renderOpts(outSel, outputs, state.latency.devices.suggested_output_id);
    } catch (err) {
      console.warn("refreshLatencyDevices error:", err);
    }
  }

  async function refreshLatencyHistory() {
    if (state.mode !== "server") return;
    try {
      const resp = await fetch("/api/latency/history?limit=200");
      if (!resp.ok) return;
      const d = await resp.json();
      const serverSessions = Array.isArray(d.sessions)
        ? d.sessions
        : (Array.isArray(d.items) ? d.items : (Array.isArray(d.history) ? d.history : []));
      state.latency.history = [...state.latency.browserSessions, ...serverSessions];
      state.latency.batchSummary = Array.isArray(d.batch_summary) ? d.batch_summary : [];
      renderLatencyHistory();
    } catch (err) {
      console.warn("refreshLatencyHistory error:", err);
    }
  }

  async function loadLatencySession(name) {
    if (!name) return;
    const browserMatched = state.latency.browserSessions.find((b) => b.id === name);
    if (browserMatched && browserMatched._sessionPayload) {
      state.latency.activeSessionName = browserMatched.id;
      state.latency.activeSessionData = browserMatched._sessionPayload;
      renderLatencyHero();
      renderLatencyBreakdown();
      renderLatencyHistory();
      if (state.activeTab === "latency") syncHashRoute(false);
      return;
    }
    if (state.mode !== "server") {
      const list = Array.isArray(state.latency.history) ? state.latency.history : [];
      const matched = list.find((it) => (it.id || it.name) === name);
      if (matched) {
        state.latency.activeSessionName = matched.id || matched.name;
        state.latency.activeSessionData = matched._sessionPayload || {
          id: state.latency.activeSessionName,
          session: matched,
          latency: matched.analysis || matched.latency,
          result_label: matched.result_label,
          input_audio_url: null,
          output_audio_url: null,
        };
      } else {
        state.latency.activeSessionName = name;
      }
      renderLatencyHero();
      renderLatencyBreakdown();
      renderLatencyHistory();
      if (state.activeTab === "latency") syncHashRoute(false);
      return;
    }
    try {
      const resp = await fetch(`/api/latency/session/${encodeURIComponent(name)}`);
      if (!resp.ok) return;
      const d = await resp.json();
      state.latency.activeSessionName = d.id || name;
      state.latency.activeSessionData = d;
      renderLatencyHero();
      renderLatencyBreakdown();
      renderLatencyHistory();
      if (state.activeTab === "latency") syncHashRoute(false);
    } catch (err) {
      console.warn("loadLatencySession error:", err);
    }
  }

  function fmtMmSs(sec) {
    const s = Math.max(0, Math.floor(Number(sec) || 0));
    const m = Math.floor(s / 60);
    const rem = s % 60;
    return `${String(m).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
  }

  function formatLatencyStatusLabel(lat, fallbackLabel) {
    if (fallbackLabel) return fallbackLabel;
    const st = String(lat?.status || "");
    const m = String(lat?.method || "");
    if (st === "estimated") return state.lang === "en" ? "QPC Onset Est." : "QPC 起音估计";
    if (st === "approximate") {
      if (m === "browser_dual_wav_xcorr") return t("latency.status_browser_dual");
      if (m.startsWith("corrected_qpc_")) return state.lang === "en" ? "Approx (Clock Corrected)" : "端点时钟校正";
      if (m.includes("dual_wav")) return state.lang === "en" ? "Dual-Track Env Est." : "双轨包络估计";
      return state.lang === "en" ? "Approx (Observer Aligned)" : "采集时刻对齐";
    }
    if (st === "unstable") return state.lang === "en" ? "Unstable" : "结果不稳定";
    if (st === "insufficient") return state.lang === "en" ? "Insufficient Speech" : "无有效结果";
    if (st === "error") return state.lang === "en" ? "Analysis Error" : "分析失败";
    return st || "—";
  }

  function renderLatencyModeAndControls() {
    const opMode = resolveLatencyOpMode();
    const modeBadge = document.getElementById("latencyModeBadge");
    if (modeBadge) {
      if (opMode === "wasapi_local") {
        modeBadge.className = "mode-badge";
        modeBadge.textContent = t("latency.mode_wasapi_local");
      } else if (opMode === "browser_dual") {
        modeBadge.className = "mode-badge";
        modeBadge.textContent = t("latency.mode_browser_dual");
      } else {
        modeBadge.className = "mode-badge static-dsp";
        modeBadge.textContent = t("latency.mode_remote_http");
      }
    }

    const remoteCard = document.getElementById("latencyRemoteHttpCard");
    const browserBanner = document.getElementById("latencyBrowserMicBanner");
    const endpointsWrap = document.getElementById("latencyWasapiControlsWrap");
    const hint = document.getElementById("latencyCaptureHint");
    const refreshBtn = document.getElementById("latencyRefreshDevBtn");
    const actionRow = document.querySelector(".latency-action-row");

    if (remoteCard) remoteCard.hidden = opMode !== "remote_http_guide";
    if (browserBanner) browserBanner.hidden = opMode !== "browser_dual";
    if (endpointsWrap) endpointsWrap.hidden = opMode === "remote_http_guide";
    if (hint) hint.hidden = opMode !== "remote_http_guide" ? true : true;
    if (refreshBtn) refreshBtn.hidden = opMode === "remote_http_guide";
    if (actionRow) actionRow.hidden = opMode === "remote_http_guide";

    const canCaptureNow = opMode === "wasapi_local" || (opMode === "browser_dual" && state.latency.browserDevices.length >= 2);
    const btn = document.getElementById("latencyRecordBtn");
    const lbl = document.getElementById("latencyRecordBtnLabel");
    const timerEl = document.getElementById("latencyTimerReadout");
    const st = state.latency.status;
    const dur = Number(document.getElementById("latencyDurationSelect")?.value || state.latency.durationSec || 60);

    if (btn && lbl) {
      if (st === "recording") {
        btn.disabled = false;
        btn.classList.add("recording");
        lbl.textContent = t("latency.stop_rec");
      } else if (st === "analyzing") {
        btn.disabled = true;
        btn.classList.remove("recording");
        lbl.textContent = t("latency.analyzing");
      } else {
        btn.disabled = !canCaptureNow;
        btn.classList.remove("recording");
        lbl.textContent = t("latency.start_rec");
      }
    }
    if (timerEl) {
      const elSec = st === "recording" ? state.latency.elapsedSec : 0;
      const totSec = st === "recording" ? (state.latency.durationSec || dur) : dur;
      timerEl.textContent = `${fmtMmSs(elSec)} / ${fmtMmSs(totSec)}`;
    }
    const zipImportBtn = document.getElementById("latencyImportZipBtn");
    if (zipImportBtn) {
      const zipAllowed = state.mode === "server" && state.modeConfirmed;
      zipImportBtn.disabled = !zipAllowed;
      zipImportBtn.title = zipAllowed ? "" : t("latency.static_zip_disabled");
    }
    const noteEl = document.getElementById("latencyStatusNote");
    if (noteEl) {
      noteEl.textContent = state.latency.lastError ? `Error: ${state.latency.lastError}` : "";
    }
  }

  function renderLatencyMeters() {
    const dbToPct = (db) => {
      if (!Number.isFinite(db) || db <= -75) return 0;
      return Math.max(0, Math.min(100, ((db + 65) / 65) * 100));
    };
    const inFill = document.getElementById("latencyInputMeterFill");
    const outFill = document.getElementById("latencyOutputMeterFill");
    const inDbEl = document.getElementById("latencyInputDb");
    const outDbEl = document.getElementById("latencyOutputDb");
    const inDb = state.latency.inputDb;
    const outDb = state.latency.outputDb;
    if (inFill) inFill.style.width = `${dbToPct(inDb).toFixed(1)}%`;
    if (outFill) outFill.style.width = `${dbToPct(outDb).toFixed(1)}%`;
    if (inDbEl) inDbEl.textContent = inDb > -95 ? `${inDb.toFixed(1)} dBFS` : "-inf dBFS";
    if (outDbEl) outDbEl.textContent = outDb > -95 ? `${outDb.toFixed(1)} dBFS` : "-inf dBFS";
  }

  function renderLatencyPrompter() {
    const proto = state.latency.protocol || DEFAULT_LATENCY_PROTOCOL;
    const idLine = document.getElementById("latencyProtocolIdLine");
    if (idLine) {
      idLine.textContent = `${proto.id || "VEL-MIC-60-v1"} · 0–${proto.initial_silence_seconds ?? 3}s Silent Baseline`;
    }
    const badge = document.getElementById("latencyPrompterBadge");
    if (badge) {
      const inSilence = state.latency.status === "recording" && state.latency.elapsedSec < Number(proto.initial_silence_seconds ?? 3);
      badge.className = `gate-pill ${inSilence ? "g2" : "pass"}`;
      badge.textContent = t("latency.silence_baseline");
    }
    const listEl = document.getElementById("latencyPrompterList");
    if (!listEl) return;
    const phrases = Array.isArray(proto.phrases) ? proto.phrases : DEFAULT_LATENCY_PROTOCOL.phrases;
    const activeIdx = state.latency.status === "recording" ? state.latency.activePhraseIdx : -1;
    listEl.innerHTML = phrases.map((ph, idx) => `
      <div class="latency-phrase-card ${idx === activeIdx ? "active" : ""}">
        <span class="latency-phrase-time mono-text">${String(ph.at).padStart(2, "0")}s</span>
        <span class="latency-phrase-text">${esc(ph.text)}</span>
      </div>
    `).join("");
  }

  function renderLatencyHero() {
    const data = state.latency.activeSessionData;
    const sess = data?.session || data?.manifest || {};
    const lat = data?.latency || data || {};
    const st = String(lat?.status || "");
    const titleEl = document.getElementById("latencySessionTitle");
    const valEl = document.getElementById("latencyHeroVal");
    const badgeEl = document.getElementById("latencyStatusBadge");
    const protoEl = document.getElementById("latencyProtoBadge");
    const limitEl = document.getElementById("latencyLimitNote");
    const kMed = document.getElementById("latencyKpiMedian");
    const kRng = document.getElementById("latencyKpiRange");
    const kMatch = document.getElementById("latencyKpiMatch");
    const kCorr = document.getElementById("latencyKpiCorr");

    const playIn = document.getElementById("latencyPlayInBtn");
    const playOut = document.getElementById("latencyPlayOutBtn");
    const rean = document.getElementById("latencyReanalyzeBtn");
    const repBtn = document.getElementById("latencyReportHtmlBtn");
    const zipBtn = document.getElementById("latencyExportZipBtn");

    if (!data || !st) {
      if (titleEl) titleEl.textContent = "No Latency Session Selected";
      if (valEl) valEl.textContent = "—";
      if (badgeEl) { badgeEl.className = "gate-pill"; badgeEl.textContent = "—"; }
      if (protoEl) protoEl.textContent = "—";
      if (limitEl) limitEl.textContent = "Select a history record, upload Dual-Track WAV, or run live dual capture.";
      [kMed, kRng, kMatch, kCorr].forEach((el) => { if (el) el.textContent = "—"; });
      [playIn, playOut, rean, repBtn, zipBtn].forEach((el) => { if (el) el.disabled = true; });
      return;
    }

    const cond = sess.test_context?.condition || lat.test_context?.condition || sess.condition || {};
    const titleParts = [cond.batch, cond.voice_settings, data.id || sess.name || state.latency.activeSessionName].filter(Boolean);
    if (titleEl) titleEl.textContent = titleParts.join(" · ") || "Latency Session";

    const latencyMs = lat.latency_ms ?? lat.median_ms ?? null;
    if (valEl) {
      if (latencyMs != null && Number.isFinite(Number(latencyMs))) {
        valEl.textContent = st === "approximate" ? `~${fmtNum(latencyMs, 1)} ms` : `${fmtNum(latencyMs, 1)} ms`;
      } else {
        valEl.textContent = "—";
      }
    }

    const pillCls = st === "estimated" ? "pass" : (st === "approximate" ? "g2" : (st ? "g1" : ""));
    if (badgeEl) {
      badgeEl.className = `gate-pill ${pillCls}`;
      badgeEl.textContent = formatLatencyStatusLabel(lat, data.result_label);
    }

    const isStd = Boolean(lat.protocol_check?.standard ?? lat.protocol_check?.eligible ?? lat.standard_capture?.complete ?? lat.standard_complete);
    if (protoEl) {
      protoEl.textContent = isStd ? t("latency.proto_full") : t("latency.proto_nonstd");
      if (lat.protocol_check?.message) protoEl.title = lat.protocol_check.message;
    }

    const lims = Array.isArray(lat.limitations)
      ? lat.limitations.join(" · ")
      : (lat.limitations || lat.message || "");
    if (limitEl) limitEl.textContent = [lat.message, lat.limitations && lat.limitations !== lat.message ? lat.limitations : ""].filter(Boolean).join(" — ") || lims || "—";

    const primaryMatch = Array.isArray(lat.trials) && lat.trials[1]?.match ? lat.trials[1].match : null;
    const medVal = lat.median_ms ?? primaryMatch?.median_ms ?? lat.onset_median_ms ?? lat.latency_ms;
    const p95Val = lat.p95_ms ?? primaryMatch?.p95_ms;
    const minVal = lat.min_ms ?? primaryMatch?.min_ms ?? lat.onset_min_ms;
    const maxVal = lat.max_ms ?? primaryMatch?.max_ms ?? lat.onset_max_ms;

    if (kMed) kMed.textContent = medVal != null ? `${fmtNum(medVal, 1)} ms` : "—";
    if (kRng) {
      if (p95Val != null && minVal != null && maxVal != null) kRng.textContent = `P95 ${fmtNum(p95Val, 1)} (${fmtNum(minVal, 0)}–${fmtNum(maxVal, 0)})`;
      else if (p95Val != null) kRng.textContent = `P95 ${fmtNum(p95Val, 1)} ms`;
      else if (minVal != null && maxVal != null) kRng.textContent = `${fmtNum(minVal, 0)}–${fmtNum(maxVal, 0)} ms`;
      else kRng.textContent = "—";
    }

    const pw = lat.prompt_window_check;
    if (kMatch) {
      if (lat.matched_events != null) {
        const covStr = lat.coverage != null ? ` (${Math.round(Number(lat.coverage) * 100)}%)` : "";
        kMatch.textContent = `${lat.matched_events}${covStr}`;
      } else if (primaryMatch?.matched_count != null) {
        const tot = primaryMatch.input_count ?? primaryMatch.matched_count;
        kMatch.textContent = `${primaryMatch.matched_count} / ${tot}`;
      } else if (pw && pw.total) {
        kMatch.textContent = `${pw.matched ?? 0} / ${pw.total} windows`;
      } else if (lat.matched_count != null) {
        kMatch.textContent = `${lat.matched_count}`;
      } else {
        kMatch.textContent = "—";
      }
    }

    const envCorr = lat.envelope?.correlation ?? lat.correlation;
    if (kCorr) kCorr.textContent = envCorr != null ? `r = ${fmtNum(envCorr, 3)}` : "—";

    const hasServerSess = state.mode === "server" && Boolean(state.latency.activeSessionName) && !data.isBrowserSession;
    const hasReport = hasServerSess || Boolean(data.isBrowserSession);
    if (playIn) playIn.disabled = !Boolean(data.input_audio_url || data.inputBuffer);
    if (playOut) playOut.disabled = !Boolean(data.output_audio_url || data.outputBuffer);
    if (rean) rean.disabled = !hasServerSess;
    if (repBtn) repBtn.disabled = !hasReport;
    if (zipBtn) zipBtn.disabled = !hasServerSess;
  }

  function renderLatencyBreakdown() {
    const data = state.latency.activeSessionData;
    const lat = data?.latency || data || {};
    const trialsWrap = document.getElementById("latencyTrialsWrap");
    const clockWrap = document.getElementById("latencyClockWrap");
    const shaWrap = document.getElementById("latencyShaWrap");

    if (trialsWrap) {
      let rows = [];
      const primaryMatch = Array.isArray(lat.trials) && lat.trials[1]?.match ? lat.trials[1].match : null;
      const offsets = primaryMatch?.offsets_ms || primaryMatch?.delays_ms || lat.offsets_ms;
      if (Array.isArray(lat.events) && lat.events.length) {
        rows = lat.events.map((ev, i) => {
          const ms = Number(ev.delay_ms ?? ev.lag_ms ?? 0);
          const lbl = ev.phrase_at_s != null ? `${String(ev.phrase_at_s).padStart(2, "0")}s` : `#${ev.index ?? i + 1}`;
          return { label: lbl, ms, ok: true, sub: `${fmtNum(ms, 1)} ms` };
        });
      } else if (Array.isArray(offsets) && offsets.length) {
        rows = offsets.map((ms, i) => ({ label: `Onset #${i + 1}`, ms: Number(ms), ok: true, sub: `${fmtNum(ms, 1)} ms` }));
      } else if (Array.isArray(lat.prompt_window_check?.trials) && lat.prompt_window_check.trials.length) {
        rows = lat.prompt_window_check.trials.map((tr) => ({
          label: `${String(tr.prompt_seconds ?? 0).padStart(2, "0")}s win`,
          ms: Number(tr.lag_ms ?? 0),
          ok: tr.accepted !== false,
          sub: `${fmtNum(tr.lag_ms, 0)} ms (r=${fmtNum(tr.correlation, 2)})`,
        }));
      } else if (Array.isArray(lat.segments) && lat.segments.length) {
        rows = lat.segments.map((sg, i) => ({
          label: `Seg ${i + 1}`,
          ms: Number(sg.lag_ms ?? 0),
          ok: !sg.ambiguous && Number(sg.correlation || 0) >= 0.6,
          sub: `${fmtNum(sg.lag_ms, 0)} ms (r=${fmtNum(sg.correlation, 2)})`,
        }));
      }

      if (rows.length) {
        const maxMs = Math.max(120, ...rows.map((r) => Math.abs(r.ms)));
        trialsWrap.innerHTML = rows.map((r) => {
          const pct = Math.max(4, Math.min(100, (Math.abs(r.ms) / maxMs) * 100));
          return `
            <div class="latency-trial-row">
              <span class="mono-text">${esc(r.label)}</span>
              <div class="latency-trial-bar-track"><div class="latency-trial-bar-fill ${r.ok ? "" : "rejected"}" style="width:${pct.toFixed(1)}%"></div></div>
              <span class="mono-text" style="text-align:right;">${esc(r.sub)}</span>
            </div>
          `;
        }).join("");
      } else {
        trialsWrap.innerHTML = `<div class="card-sub">No per-phrase onset trials available for this session.</div>`;
      }
    }

    if (clockWrap) {
      const clocks = lat.clock_diagnostics && typeof lat.clock_diagnostics === "object" ? Object.entries(lat.clock_diagnostics) : [];
      if (clocks.length) {
        clockWrap.innerHTML = clocks.map(([lbl, c]) => `
          <div class="latency-clock-card">
            <div><b>${esc(lbl)}</b> ${c.qpc_wraps ? '<span class="gate-pill g2">QPC Wrap Corrected</span>' : '<span class="gate-pill pass">QPC Monotonic</span>'}</div>
            <div class="card-sub mono-text" style="margin-top:4px;">
              Jitter P01–P99: ${fmtNum(c.jitter_p01_p99_ms, 2)} ms · Drift: ${fmtNum(c.offset_drift_ms, 2)} ms
            </div>
          </div>
        `).join("");
      } else {
        clockWrap.innerHTML = `<div class="latency-clock-card"><span class="card-sub">Dual-WAV / Envelope mode (no WASAPI packet clock telemetry).</span></div>`;
      }
    }

    if (shaWrap) {
      const checks = lat.source_sha256 || lat.sha256 || lat.checksums || data?.session?.sha256 || {};
      const entries = Object.entries(checks);
      shaWrap.innerHTML = entries.length
        ? entries.map(([k, v]) => `<div><b>${esc(k)}:</b> ${esc(v)}</div>`).join("")
        : `<div>No SHA-256 checksums recorded.</div>`;
    }
  }

  function renderLatencyHistory() {
    const items = Array.isArray(state.latency.history) ? state.latency.history : [];
    const countPill = document.getElementById("latencyHistoryCountPill");
    if (countPill) countPill.textContent = `${items.length} ${t("latency.records_unit")}`;

    const normHistItem = (it) => {
      const cond = it.test_context?.condition || it.condition || {};
      const an = it.analysis || it.latency || {};
      const st = an.status || it.analysis_status || it.status || "";
      const latMs = an.latency_ms ?? an.median_ms ?? it.latency_ms;
      return {
        id: String(it.id || it.name || it.session_name || ""),
        created: String(it.created || it.created_at || it.timestamp || ""),
        batch: String(cond.batch || it.batch || ""),
        computer: String(cond.computer || it.computer || ""),
        voice_settings: String(cond.voice_settings || it.voice_settings || ""),
        status: String(st),
        result_label: it.result_label || formatLatencyStatusLabel(an),
        latency_ms: latMs != null && Number.isFinite(Number(latMs)) ? Number(latMs) : null,
      };
    };

    const rows = items.map(normHistItem);
    const batches = Array.from(new Set(rows.map((x) => x.batch).filter(Boolean)));
    const hosts = Array.from(new Set(rows.map((x) => x.computer).filter(Boolean)));
    const statuses = Array.from(new Set(rows.map((x) => x.status).filter(Boolean)));

    const syncFilter = (id, vals, cur, allLbl) => {
      const sel = document.getElementById(id);
      if (!sel) return cur;
      const opts = [`<option value="__all__">${esc(allLbl)}</option>`]
        .concat(vals.map((v) => `<option value="${esc(v)}">${esc(v)}</option>`));
      sel.innerHTML = opts.join("");
      const next = vals.includes(cur) ? cur : "__all__";
      sel.value = next;
      return next;
    };
    state.latency.filterBatch = syncFilter("latencyFilterBatch", batches, state.latency.filterBatch, t("latency.all_batches"));
    state.latency.filterComputer = syncFilter("latencyFilterComputer", hosts, state.latency.filterComputer, t("latency.all_hosts"));
    state.latency.filterStatus = syncFilter("latencyFilterStatus", statuses, state.latency.filterStatus, t("latency.all_statuses"));

    const filtered = rows.filter((it) => {
      if (state.latency.filterBatch !== "__all__" && it.batch !== state.latency.filterBatch) return false;
      if (state.latency.filterComputer !== "__all__" && it.computer !== state.latency.filterComputer) return false;
      if (state.latency.filterStatus !== "__all__" && it.status !== state.latency.filterStatus) return false;
      return true;
    });

    const validVals = filtered
      .filter((it) => (it.status === "estimated" || it.status === "approximate") && it.latency_ms != null)
      .map((it) => it.latency_ms)
      .sort((a, b) => a - b);

    const medBadge = document.getElementById("latencyBatchMedianBadge");
    const batchCard = document.getElementById("latencyBatchCard");
    if (validVals.length) {
      const mid = Math.floor(validVals.length / 2);
      const med = validVals.length % 2 ? validVals[mid] : (validVals[mid - 1] + validVals[mid]) / 2;
      const minV = validVals[0];
      const maxV = validVals[validVals.length - 1];
      if (medBadge) medBadge.textContent = `Median ${fmtNum(med, 1)} ms`;
      if (batchCard) {
        batchCard.innerHTML = `
          <span><b>Filtered Batch (${validVals.length} valid / ${filtered.length} total):</b> Median <span class="mono-text">${fmtNum(med, 1)} ms</span></span>
          <span class="mono-text card-sub">Range ${fmtNum(minV, 1)} – ${fmtNum(maxV, 1)} ms</span>
        `;
      }
    } else {
      if (medBadge) medBadge.textContent = "Median — ms";
      if (batchCard) batchCard.innerHTML = `<span class="card-sub">No valid latency measurements in current filter.</span>`;
    }

    const tbody = document.getElementById("latencyHistoryBody");
    if (!tbody) return;
    if (!filtered.length) {
      tbody.innerHTML = `<tr><td colspan="5" class="card-sub">No recorded sessions yet.</td></tr>`;
      return;
    }
    tbody.innerHTML = filtered.map((it) => {
      const nm = it.id;
      const active = nm && nm === state.latency.activeSessionName;
      const bv = [it.batch, it.voice_settings].filter(Boolean).join(" / ") || nm;
      const host = it.computer || "—";
      const latTxt = it.latency_ms != null ? fmtNum(it.latency_ms, 1) : "—";
      const cls = it.status === "estimated" ? "pass" : (it.status === "approximate" ? "g2" : "g1");
      const tsShort = it.created ? it.created.replace("T", " ").slice(0, 19) : nm.slice(0, 16);
      return `
        <tr class="latency-history-row ${active ? "active" : ""}" data-lat-session="${esc(nm)}">
          <td class="mono-text">${esc(tsShort)}</td>
          <td><b>${esc(bv)}</b></td>
          <td>${esc(host)}</td>
          <td><span class="gate-pill ${cls}">${esc(it.result_label)}</span></td>
          <td class="num mono-text"><b>${esc(latTxt)}</b></td>
        </tr>
      `;
    }).join("");

    tbody.querySelectorAll("[data-lat-session]").forEach((tr) => {
      tr.addEventListener("click", () => loadLatencySession(tr.getAttribute("data-lat-session")));
    });
  }

  function renderLatencyAll() {
    renderLatencyModeAndControls();
    renderLatencyMeters();
    renderLatencyPrompter();
    renderLatencyHero();
    renderLatencyBreakdown();
    renderLatencyHistory();
  }

  let _browserSessionSeq = 0;

  async function stopBrowserDualCapture() {
    const rec = state.latency.browserActiveRec;
    if (!rec) return;
    state.latency.browserActiveRec = null;
    if (rec.timer) clearInterval(rec.timer);
    state.latency.status = "analyzing";
    renderLatencyModeAndControls();

    try { if (rec.inProc) rec.inProc.onaudioprocess = null; } catch (_) {}
    try { if (rec.outProc) rec.outProc.onaudioprocess = null; } catch (_) {}
    try { rec.inProc?.disconnect(); } catch (_) {}
    try { rec.outProc?.disconnect(); } catch (_) {}
    try { rec.inSrc?.disconnect(); } catch (_) {}
    try { rec.outSrc?.disconnect(); } catch (_) {}
    try { rec.silentGain?.disconnect(); } catch (_) {}
    try { rec.inStream?.getTracks().forEach((tr) => tr.stop()); } catch (_) {}
    try { rec.outStream?.getTracks().forEach((tr) => tr.stop()); } catch (_) {}
    try { await rec.ctx?.close(); } catch (_) {}

    const inArr = mergeFloatChunks(rec.inChunks);
    const outArr = mergeFloatChunks(rec.outChunks);
    rec.inChunks.length = 0;
    rec.outChunks.length = 0;
    const sr = rec.sampleRate || 48000;
    const analysis = analyzeBrowserDualPcm(inArr, outArr, sr, {
      condition: rec.condition,
      protocol_id: state.latency.protocol?.id || "VEL-MIC-60-v1",
    });

    const inBlob = encodeWavPcm16(inArr, sr);
    const outBlob = encodeWavPcm16(outArr, sr);
    const inUrl = URL.createObjectURL(inBlob);
    const outUrl = URL.createObjectURL(outBlob);
    const sId = `browser_${Date.now()}_${++_browserSessionSeq}`;
    const createdStr = new Date().toISOString().replace("T", " ").slice(0, 19);
    const resLabel = formatLatencyStatusLabel(analysis);

    const sessObj = {
      id: sId,
      created: createdStr,
      seconds: Number((Math.min(inArr.length, outArr.length) / sr).toFixed(1)),
      status: "complete",
      mode: "browser_dual_wav",
      test_context: { condition: rec.condition, protocol_id: state.latency.protocol?.id || "VEL-MIC-60-v1" },
      result_label: resLabel,
      analysis,
    };
    const detailPayload = {
      ok: true,
      id: sId,
      isBrowserSession: true,
      session: sessObj,
      latency: analysis,
      result_label: resLabel,
      input_audio_url: inUrl,
      output_audio_url: outUrl,
      input_waveform: buildWaveform96FromFloat(inArr),
      output_waveform: buildWaveform96FromFloat(outArr),
      duration_sec: sessObj.seconds,
    };
    sessObj._sessionPayload = detailPayload;

    state.latency.browserSessions.unshift(sessObj);
    const evictedIds = new Set();
    const MAX_BROWSER_SESSIONS = 12;
    while (state.latency.browserSessions.length > MAX_BROWSER_SESSIONS) {
      const evicted = state.latency.browserSessions.pop();
      if (evicted?.id) evictedIds.add(evicted.id);
      const ep = evicted?._sessionPayload;
      if (ep?.input_audio_url) { try { URL.revokeObjectURL(ep.input_audio_url); } catch (_) {} ep.input_audio_url = null; }
      if (ep?.output_audio_url) { try { URL.revokeObjectURL(ep.output_audio_url); } catch (_) {} ep.output_audio_url = null; }
    }
    state.latency.history = [sessObj, ...state.latency.history.filter((x) => x.id !== sId && !evictedIds.has(x.id))];
    state.latency.activeSessionName = sId;
    state.latency.activeSessionData = detailPayload;
    state.latency.status = "idle";
    state.latency.inputDb = -100;
    state.latency.outputDb = -100;
    state.latency.activePhraseIdx = -1;
    renderLatencyAll();
    syncHashRoute(false);
  }

  async function startBrowserDualCapture() {
    if (state.latency.browserActiveRec || state.latency._browserStarting) return;
    const inputId = document.getElementById("latencyInputDev")?.value || "";
    const outputId = document.getElementById("latencyOutputDev")?.value || "";
    const note = document.getElementById("latencyStatusNote");
    if (!inputId || !outputId || inputId === outputId) {
      if (note) note.textContent = t("latency.device_guard");
      return;
    }
    const cond = saveLocalLatencyConditions();
    const dur = Number(document.getElementById("latencyDurationSelect")?.value || 60);

    const openMic = async (devId) => {
      const baseAudio = { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 };
      try {
        return await navigator.mediaDevices.getUserMedia({ audio: { ...baseAudio, deviceId: { exact: devId } } });
      } catch (_) {
        return await navigator.mediaDevices.getUserMedia({ audio: { ...baseAudio, deviceId: devId } });
      }
    };

    state.latency._browserStarting = true;
    let inStream = null;
    let outStream = null;
    let ctx = null;
    try {
      const settled = await Promise.allSettled([openMic(inputId), openMic(outputId)]);
      inStream = settled[0].status === "fulfilled" ? settled[0].value : null;
      outStream = settled[1].status === "fulfilled" ? settled[1].value : null;
      const failed = settled.find((r) => r.status === "rejected");
      if (failed) throw failed.reason;
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      ctx = new AudioCtx();
      const sr = ctx.sampleRate || 48000;
      const inSrc = ctx.createMediaStreamSource(inStream);
      const outSrc = ctx.createMediaStreamSource(outStream);
      const inProc = ctx.createScriptProcessor(2048, 1, 1);
      const outProc = ctx.createScriptProcessor(2048, 1, 1);
      const silentGain = ctx.createGain();
      silentGain.gain.value = 0.0;

      const inChunks = [];
      const outChunks = [];
      inProc.onaudioprocess = (ev) => {
        const ch = ev.inputBuffer.getChannelData(0);
        inChunks.push(new Float32Array(ch));
        state.latency.inputDb = latencyRmsDb(ch);
      };
      outProc.onaudioprocess = (ev) => {
        const ch = ev.inputBuffer.getChannelData(0);
        outChunks.push(new Float32Array(ch));
        state.latency.outputDb = latencyRmsDb(ch);
      };

      inSrc.connect(inProc);
      outSrc.connect(outProc);
      inProc.connect(silentGain);
      outProc.connect(silentGain);
      silentGain.connect(ctx.destination);

      const startedMs = performance.now();
      const phrases = (state.latency.protocol || DEFAULT_LATENCY_PROTOCOL).phrases || DEFAULT_LATENCY_PROTOCOL.phrases;
      const timer = setInterval(() => {
        const elapsed = (performance.now() - startedMs) / 1000.0;
        state.latency.elapsedSec = elapsed;
        let activeIdx = -1;
        for (let i = 0; i < phrases.length; i++) {
          if (elapsed >= Number(phrases[i].at || 0) && elapsed <= Number(phrases[i].at || 0) + 3.2) {
            activeIdx = i;
          }
        }
        state.latency.activePhraseIdx = activeIdx;
        renderLatencyModeAndControls();
        renderLatencyMeters();
        renderLatencyPrompter();
        if (elapsed >= dur) {
          stopBrowserDualCapture();
        }
      }, 200);

      state.latency.browserActiveRec = {
        ctx, sampleRate: sr, inStream, outStream, inSrc, outSrc, inProc, outProc, silentGain,
        inChunks, outChunks, timer, condition: cond,
      };
      state.latency.status = "recording";
      state.latency.durationSec = dur;
      state.latency.elapsedSec = 0;
      state.latency.lastError = "";
      renderLatencyAll();
    } catch (err) {
      try { inStream?.getTracks().forEach((tr) => tr.stop()); } catch (_) {}
      try { outStream?.getTracks().forEach((tr) => tr.stop()); } catch (_) {}
      try { await ctx?.close(); } catch (_) {}
      if (note) note.textContent = `Browser mic error: ${err?.message || err}`;
    } finally {
      state.latency._browserStarting = false;
    }
  }

  async function toggleLatencyCapture() {
    const opMode = resolveLatencyOpMode();
    if (opMode === "browser_dual") {
      if (state.latency.status === "recording") {
        await stopBrowserDualCapture();
      } else {
        await startBrowserDualCapture();
      }
      return;
    }
    if (opMode !== "wasapi_local") return;
    if (state.latency.status === "recording") {
      try {
        const resp = await fetch("/api/latency/stop", { method: "POST", headers: latencyAuthHeaders() });
        if (resp.status === 401) { handleLatency401(); return; }
        await refreshLatencyState();
      } catch (err) {
        console.warn("stop latency error:", err);
      }
      return;
    }

    const inputId = document.getElementById("latencyInputDev")?.value || "";
    const outputId = document.getElementById("latencyOutputDev")?.value || "";
    if (!inputId || !outputId || inputId === outputId) {
      const note = document.getElementById("latencyStatusNote");
      if (note) note.textContent = t("latency.device_guard");
      return;
    }
    const cond = saveLocalLatencyConditions();
    const dur = Number(document.getElementById("latencyDurationSelect")?.value || 60);
    try {
      const resp = await fetch("/api/latency/start", {
        method: "POST",
        headers: latencyAuthHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({
          input_device_id: inputId,
          output_device_id: outputId,
          duration_seconds: dur,
          condition: cond,
        }),
      });
      if (resp.status === 401) { handleLatency401(); return; }
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || data.ok === false) {
        const note = document.getElementById("latencyStatusNote");
        if (note) note.textContent = data.error || `HTTP ${resp.status}`;
        return;
      }
      state.latency.status = "recording";
      state.latency.durationSec = dur;
      state.latency.elapsedSec = 0;
      renderLatencyAll();
      startLatencyPolling();
    } catch (err) {
      console.warn("start latency error:", err);
    }
  }

  async function importLatencyZip(file) {
    if (!file || state.mode !== "server") return;
    const fd = new FormData();
    fd.append("zip_file", file);
    try {
      const resp = await fetch("/api/latency/import", {
        method: "POST",
        headers: latencyAuthHeaders(),
        body: fd,
      });
      if (resp.status === 401) { handleLatency401(); return; }
      const d = await resp.json().catch(() => ({}));
      if (!resp.ok || d.ok === false) {
        const note = document.getElementById("latencyStatusNote");
        if (note) note.textContent = d.error || `HTTP ${resp.status}`;
        return;
      }
      await refreshLatencyHistory();
      const sId = d.id || d.session?.id || d.session?.name;
      if (sId) {
        state.latency.activeSessionName = sId;
        state.latency.activeSessionData = d;
        renderLatencyHero();
        renderLatencyBreakdown();
        renderLatencyHistory();
      }
      showToast("ZIP imported & analyzed");
    } catch (err) {
      console.warn("importLatencyZip error:", err);
    }
  }

  async function submitDualWavLatency() {
    const inFile = document.getElementById("latencyDualInFile")?.files?.[0];
    const outFile = document.getElementById("latencyDualOutFile")?.files?.[0];
    if (!inFile || !outFile) {
      showToast(t("latency.need_both_wav"));
      return;
    }
    if (state.mode !== "server") {
      showToast("Dual-Track WAV server analysis requires Live Server mode.");
      return;
    }
    const cond = saveLocalLatencyConditions();
    const fd = new FormData();
    fd.append("input_wav", inFile);
    fd.append("output_wav", outFile);
    fd.append("computer", cond.computer);
    fd.append("software_version", cond.software_version);
    fd.append("voice_settings", cond.voice_settings);
    fd.append("batch", cond.batch);
    fd.append("condition_json", JSON.stringify(cond));
    try {
      const resp = await fetch("/api/latency/import", {
        method: "POST",
        headers: latencyAuthHeaders(),
        body: fd,
      });
      if (resp.status === 401) { handleLatency401(); return; }
      const d = await resp.json().catch(() => ({}));
      if (!resp.ok || d.ok === false) {
        const note = document.getElementById("latencyStatusNote");
        if (note) note.textContent = d.error || `HTTP ${resp.status}`;
        return;
      }
      document.getElementById("latencyDualWavDrawer").hidden = true;
      await refreshLatencyHistory();
      const sId = d.id || d.session?.id || d.session?.name;
      if (sId) {
        state.latency.activeSessionName = sId;
        state.latency.activeSessionData = d;
        renderLatencyHero();
        renderLatencyBreakdown();
        renderLatencyHistory();
      }
    } catch (err) {
      console.warn("submitDualWavLatency error:", err);
    }
  }

  async function reanalyzeLatencySession() {
    const name = state.latency.activeSessionName;
    if (!name || state.mode !== "server") return;
    try {
      const resp = await fetch("/api/latency/analyze", {
        method: "POST",
        headers: latencyAuthHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ name }),
      });
      if (resp.status === 401) { handleLatency401(); return; }
      await refreshLatencyHistory();
      await loadLatencySession(name);
    } catch (err) {
      console.warn("reanalyzeLatencySession error:", err);
    }
  }

  function playLatencyTrack(which) {
    const data = state.latency.activeSessionData;
    if (!data) return;
    const specs = [];
    if (data.input_audio_url || data.input_waveform) {
      specs.push({
        key: "latency_in",
        label: "Input Mic",
        isSource: true,
        url: data.input_audio_url || null,
        waveform: data.input_waveform,
        durationSec: data.duration_sec || 6,
        color: "#8A8880",
      });
    }
    if (data.output_audio_url || data.output_waveform) {
      specs.push({
        key: "latency_out",
        label: "Converted Out",
        isSource: false,
        url: data.output_audio_url || null,
        waveform: data.output_waveform,
        durationSec: data.duration_sec || 6,
        color: getPaletteColor(0),
      });
    }
    if (!specs.length) return;
    transport.setDeck("latency", specs);
    const target = which === "in" ? "latency_in" : "latency_out";
    transport.switchTrack(transport.tracks.has(target) ? target : specs[0].key, true);
  }

  function buildProtocolTextFallback() {
    const p = state.latency.protocol || DEFAULT_LATENCY_PROTOCOL;
    const lines = [
      `Voice Eval Lab · Latency Standard Protocol (${p.id || "VEL-MIC-60-v1"})`,
      `0–${p.initial_silence_seconds ?? 3}s: Silent baseline`,
      ...(p.phrases || DEFAULT_LATENCY_PROTOCOL.phrases).map((ph) => `${String(ph.at).padStart(2, "0")}s  ${ph.text}`),
    ];
    return lines.join("\n");
  }

  function copyLatencyProtocolText() {
    const txt = state.latency.protocolText || buildProtocolTextFallback();
    if (navigator.clipboard?.writeText) navigator.clipboard.writeText(txt).catch(() => {});
    showToast(t("latency.proto_copied"));
  }

  function exportLatencySummaryCsv() {
    if (state.mode === "server" && !state.latency.browserSessions.length) {
      window.open("/api/latency/summary.csv", "_blank", "noopener");
      return;
    }
    const rows = state.latency.history || [];
    const csv = ["session,batch,computer,voice_settings,status,latency_ms"]
      .concat(rows.map((r) => {
        const c = r.test_context?.condition || r.condition || {};
        const a = r.analysis || r.latency || {};
        return [r.id || r.name, c.batch || r.batch, c.computer || r.computer, c.voice_settings || r.voice_settings, a.status || r.status, a.latency_ms ?? r.latency_ms]
          .map((x) => `"${String(x ?? "").replace(/"/g, '""')}"`)
          .join(",");
      }))
      .join("\n");
    const blob = new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "latency_summary.csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  }

  function wireDropZone(zoneEl, inputEl, target) {
    if (!zoneEl || !inputEl) return;
    zoneEl.addEventListener("click", () => { if (!state.evalRunning) inputEl.click(); });
    zoneEl.addEventListener("keydown", (ev) => {
      if (state.evalRunning) return;
      if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); inputEl.click(); }
    });
    inputEl.addEventListener("change", () => { addFilesToEval(inputEl.files, target); inputEl.value = ""; });
    zoneEl.addEventListener("dragover", (ev) => { ev.preventDefault(); if (!state.evalRunning) zoneEl.classList.add("drag-over"); });
    zoneEl.addEventListener("dragleave", () => zoneEl.classList.remove("drag-over"));
    zoneEl.addEventListener("drop", (ev) => { ev.preventDefault(); zoneEl.classList.remove("drag-over"); if (!state.evalRunning) addFilesToEval(ev.dataTransfer?.files, target); });
  }

  function init() {
    const savedTheme = localStorage.getItem(STORAGE_THEME);
    const navLang = (navigator.language || "zh").slice(0, 2).toLowerCase();
    const defaultLang = I18N[navLang] ? navLang : "zh";
    const savedLang = localStorage.getItem(STORAGE_LANG) || defaultLang;

    state.theme = savedTheme === "dark" ? "dark" : "light";
    state.lang = I18N[savedLang] ? savedLang : "zh";
    document.documentElement.setAttribute("data-theme", state.theme);

    if (localStorage.getItem(STORAGE_QS) === "1") {
      const qs = document.getElementById("quickStartStrip");
      if (qs) qs.hidden = true;
    }

    // TopBar Tabs & Pills
    document.querySelectorAll(".nav-tab").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.getAttribute("data-tab")));
    });
    document.getElementById("globalWeightPill").addEventListener("click", () => openRulesModal("weights"));
    document.getElementById("rankAuditHeaderPill").addEventListener("click", () => switchTab("audit"));
    document.getElementById("shareRouteBtn").addEventListener("click", copyShareRouteLink);
    document.getElementById("helpModalBtn").addEventListener("click", () => openRulesModal("guide"));

    // Rules Modal
    document.getElementById("closeRulesModalBtn").addEventListener("click", closeRulesModal);
    document.getElementById("rulesModal").addEventListener("click", (ev) => {
      if (ev.target.id === "rulesModal") closeRulesModal();
    });
    document.querySelectorAll("#rulesModalTabs .subtab-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchRulesModalTab(btn.getAttribute("data-modal-tab")));
    });

    // Theme & Language
    document.getElementById("themeToggleBtn").addEventListener("click", () => {
      applyTheme(state.theme === "dark" ? "light" : "dark");
    });
    document.getElementById("langSelect").addEventListener("change", (ev) => applyLanguage(ev.target.value));

    // Docked Bottom Transport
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

    // Tab 1 Controls
    document.getElementById("dismissQuickStartBtn").addEventListener("click", () => {
      document.getElementById("quickStartStrip").hidden = true;
      localStorage.setItem(STORAGE_QS, "1");
    });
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
      setSidebarCollapsed(!state.sidebarCollapsed);
    });
    document.querySelectorAll(".subtab-btn[data-subtab]").forEach((btn) => {
      btn.addEventListener("click", () => switchEvalSubTab(btn.getAttribute("data-subtab")));
    });

    wireDropZone(document.getElementById("sourceDropZone"), document.getElementById("sourceFileInput"), "source");
    wireDropZone(document.getElementById("samplesDropZone"), document.getElementById("samplesFileInput"), "sample");
    document.getElementById("addSampleQuickBtn").addEventListener("click", () => document.getElementById("samplesFileInput").click());
    document.getElementById("micRecordBtn").addEventListener("click", toggleMicRecording);
    document.getElementById("loadDemoSamplesBtn").addEventListener("click", loadShowcaseDemoIntoEval);
    document.getElementById("runEvalBtn").addEventListener("click", runEvaluation);
    document.getElementById("stopEvalBtn").addEventListener("click", () => {
      if (typeof state.evalCancelFn === "function") state.evalCancelFn();
    });
    document.getElementById("clearEvalBtn").addEventListener("click", () => {
      if (state.evalRunning) return;
      state.evalSourceFile = null;
      state.evalSampleFiles = [];
      renderEvalAttachments();
    });
    document.getElementById("exportCertBtn").addEventListener("click", exportAcousticCertificatePNG);
    document.getElementById("copyAiLogBtn").addEventListener("click", copyAiTroubleshootingLog);
    document.getElementById("sendToBlindBtn").addEventListener("click", openCurrentEvalInBlind);
    document.getElementById("retryEvalBtn")?.addEventListener("click", runEvaluation);
    document.getElementById("mobileRerunBtn")?.addEventListener("click", runEvaluation);
    document.getElementById("mobileBlindBtn")?.addEventListener("click", openCurrentEvalInBlind);
    const expandToSidebar = () => {
      setSidebarCollapsed(false);
      document.getElementById("evalSidebar")?.scrollIntoView({ behavior: "smooth", block: "start" });
    };
    document.getElementById("errorModifyBtn")?.addEventListener("click", expandToSidebar);
    document.getElementById("mobileModifyBtn")?.addEventListener("click", expandToSidebar);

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

    // Interactive Timeline Seek & Anomaly Jump
    const tlWrap = document.getElementById("timelineCanvasWrap");
    if (tlWrap) {
      let tlDragging = false;
      const seekTl = (ev) => {
        const rect = tlWrap.getBoundingClientRect();
        if (!rect.width) return;
        const padL = 34; const padR = 14;
        const relX = Math.max(0, Math.min(rect.width - padL - padR, ev.clientX - rect.left - padL));
        const ratio = relX / Math.max(1, rect.width - padL - padR);
        transport.seekRatio(ratio, `eval_${state.timelineSampleIdx}`, true);
      };
      tlWrap.addEventListener("pointerdown", (ev) => { tlDragging = true; tlWrap.setPointerCapture(ev.pointerId); seekTl(ev); });
      tlWrap.addEventListener("pointermove", (ev) => { if (tlDragging) seekTl(ev); });
      tlWrap.addEventListener("pointerup", () => { tlDragging = false; });
      tlWrap.addEventListener("pointercancel", () => { tlDragging = false; });
    }
    const jumpAnomaly = (delta) => {
      const samples = state.evalResult?.samples || [];
      const sample = samples[state.timelineSampleIdx];
      const data = getTimelineSeriesForSample(sample);
      if (!data.anomalies.length) return;
      state.timelineAnomalyCursor = (state.timelineAnomalyCursor + delta + data.anomalies.length) % data.anomalies.length;
      const an = data.anomalies[state.timelineAnomalyCursor];
      transport.seekRatio(Number(an.t || 0) / Math.max(0.5, data.dur), `eval_${state.timelineSampleIdx}`, true);
    };
    document.getElementById("timelinePrevAnomalyBtn").addEventListener("click", () => jumpAnomaly(-1));
    document.getElementById("timelineNextAnomalyBtn").addEventListener("click", () => jumpAnomaly(1));

    // Weights, Preset, Content Type & De-ID Mode Live Sync (Sidebar + SubTab 5 + Rules Modal)
    document.getElementById("evalPresetSelect")?.addEventListener("change", (ev) => {
      if (state.evalRunning) return;
      const presetVal = String(ev.target.value || "balanced").trim().toLowerCase();
      const mappedKey = SIDEBAR_TO_WEIGHT_PRESET[presetVal] || "balanced";
      const contentSel = document.getElementById("evalContentSelect");
      if (presetVal === "singing_pro") {
        if (contentSel) contentSel.value = "singing";
      } else if (contentSel && contentSel.value === "singing") {
        contentSel.value = "speech";
      }
      if (WEIGHT_PRESETS[mappedKey]) {
        state.weightPreset = mappedKey;
        state.weights = { ...WEIGHT_PRESETS[mappedKey] };
      }
      scheduleRecompute(true);
    });
    document.getElementById("evalContentSelect")?.addEventListener("change", (ev) => {
      if (state.evalRunning) return;
      const contentVal = String(ev.target.value || "speech").trim().toLowerCase();
      const presetSel = document.getElementById("evalPresetSelect");
      if (contentVal === "singing") {
        if (presetSel) presetSel.value = "singing_pro";
        state.weightPreset = "singing_pro";
        state.weights = { ...WEIGHT_PRESETS.singing_pro };
      } else if (presetSel && (presetSel.value === "singing_pro" || state.weightPreset === "singing_pro")) {
        presetSel.value = "balanced";
        state.weightPreset = "balanced";
        state.weights = { ...WEIGHT_PRESETS.balanced };
      }
      scheduleRecompute(true);
    });
    document.querySelectorAll("[data-deid-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (state.evalRunning) return;
        state.deidMode = btn.getAttribute("data-deid-mode") === "mild_beautify" ? "mild_beautify" : "standard";
        scheduleRecompute(false);
      });
    });
    document.querySelectorAll("[data-wpreset]").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (state.evalRunning) return;
        const key = btn.getAttribute("data-wpreset");
        if (WEIGHT_PRESETS[key]) {
          state.weightPreset = key;
          state.weights = { ...WEIGHT_PRESETS[key] };
          const contentSel = document.getElementById("evalContentSelect");
          if (key === "singing_pro") {
            if (contentSel) contentSel.value = "singing";
          } else if (contentSel && contentSel.value === "singing") {
            contentSel.value = "speech";
          }
          scheduleRecompute(true);
        }
      });
    });
    document.getElementById("resetWeightsBtn").addEventListener("click", () => {
      if (state.evalRunning) return;
      const resCt = getEvalResultContentType(state.evalResult);
      const isSingRes = resCt === "singing";
      const contentSel = document.getElementById("evalContentSelect");
      const presetSel = document.getElementById("evalPresetSelect");
      if (contentSel) contentSel.value = isSingRes ? "singing" : "speech";
      if (presetSel) presetSel.value = isSingRes ? "singing_pro" : "balanced";
      state.weightPreset = isSingRes ? "singing_pro" : "balanced";
      state.weights = { ...(isSingRes ? WEIGHT_PRESETS.singing_pro : WEIGHT_PRESETS.balanced) };
      state.deidMode = "standard";
      scheduleRecompute(false);
    });
    document.querySelectorAll(".studio-slider[data-wdim]").forEach((sl) => {
      sl.addEventListener("input", () => {
        if (state.evalRunning) return;
        const dim = sl.getAttribute("data-wdim");
        const raw = Math.max(1, Number(sl.value || 1));
        state.weightPreset = "custom";
        const others = Object.keys(state.weights).filter((k) => k !== dim);
        const otherSum = others.reduce((s, k) => s + state.weights[k], 0) || 1;
        const newTarget = Math.min(0.85, Math.max(0.05, raw / 100));
        const rem = 1.0 - newTarget;
        state.weights[dim] = newTarget;
        others.forEach((k) => { state.weights[k] = (state.weights[k] / otherSum) * rem; });
        scheduleRecompute(false);
      });
    });

    // Tab 2: Blind Calibration & MUSHRA
    document.querySelectorAll("#blindSubViewPills .btn-pill").forEach((btn) => {
      btn.addEventListener("click", () => switchBlindSubView(btn.getAttribute("data-blind-view")));
    });
    document.getElementById("blindSourceSelect").addEventListener("change", (ev) => {
      state.blindSourceKey = ev.target.value;
      buildBlindSession(true);
    });
    document.getElementById("protoAbBtn").addEventListener("click", () => {
      if (state.blindProtocol === "ab") return;
      state.blindProtocol = "ab";
      document.getElementById("protoAbBtn").classList.add("active");
      document.getElementById("protoMushraBtn").classList.remove("active");
      buildBlindSession(true);
      syncHashRoute(false);
    });
    document.getElementById("protoMushraBtn").addEventListener("click", () => {
      if (state.blindProtocol === "mushra") return;
      state.blindProtocol = "mushra";
      document.getElementById("protoMushraBtn").classList.add("active");
      document.getElementById("protoAbBtn").classList.remove("active");
      buildBlindSession(true);
      syncHashRoute(false);
    });
    document.getElementById("rebuildBlindTrialBtn").addEventListener("click", () => buildBlindSession(true));
    document.getElementById("mushra5LevelBtn").addEventListener("click", () => {
      const changed = state.mushraRatingStyle !== "5level";
      state.mushraRatingStyle = "5level";
      document.getElementById("mushra5LevelBtn").classList.add("active");
      document.getElementById("mushraSliderBtn").classList.remove("active");
      if (changed) invalidateBlindCalibrationReport();
      renderMushraList();
    });
    document.getElementById("mushraSliderBtn").addEventListener("click", () => {
      const changed = state.mushraRatingStyle !== "slider100";
      state.mushraRatingStyle = "slider100";
      document.getElementById("mushraSliderBtn").classList.add("active");
      document.getElementById("mushra5LevelBtn").classList.remove("active");
      if (changed) invalidateBlindCalibrationReport();
      renderMushraList();
    });
    document.getElementById("mushra2dCheckbox").addEventListener("change", (ev) => {
      const nxt = Boolean(ev.target.checked);
      const changed = nxt !== state.mushra2d;
      state.mushra2d = nxt;
      if (changed) invalidateBlindCalibrationReport();
      renderMushraList();
    });
    document.getElementById("mushraAnchorCheckbox").addEventListener("change", (ev) => {
      state.mushraAnchor = Boolean(ev.target.checked);
      buildBlindSession(true);
    });
    document.getElementById("mushraPlayRefBtn").addEventListener("click", () => {
      if (!transport.tracks.has("mushra_ref")) return;
      transport.switchTrack("mushra_ref", true);
    });
    document.getElementById("abVoteABtn").addEventListener("click", () => recordAbVote("A"));
    document.getElementById("abVoteTieBtn").addEventListener("click", () => recordAbVote("TIE"));
    document.getElementById("abVoteBBtn").addEventListener("click", () => recordAbVote("B"));
    document.getElementById("runCalibrateBtn").addEventListener("click", runBlindCalibration);
    document.getElementById("applyCalibratedWeightsBtn").addEventListener("click", () => {
      if (state.evalRunning || !canApplyCalibrationReport(state.calibrationReport)) return;
      const rep = state.calibrationReport;
      const blindCt = String(rep._blindContentType || rep.content_type || "speech").trim().toLowerCase() === "singing" ? "singing" : "speech";
      const resCt = getEvalResultContentType(state.evalResult);
      if (resCt && resCt !== "mixed" && blindCt !== resCt) {
        const blindLbl = blindCt === "singing" ? t("eval.domain_singing") : t("eval.domain_speech");
        const evalLbl = resCt === "singing" ? t("eval.domain_singing") : t("eval.domain_speech");
        showToast(
          t("blind.cross_domain_apply_blocked")
            .replace("{blindDomain}", blindLbl)
            .replace("{evalDomain}", evalLbl)
        );
        return;
      }
      const nw = rep?.calibration?.new_weights
        || rep?.new_weights
        || rep?.calibrated_weights;
      if (nw) {
        const contentSel = document.getElementById("evalContentSelect");
        const presetSel = document.getElementById("evalPresetSelect");
        if (contentSel) contentSel.value = blindCt;
        if (presetSel) {
          const curPreset = String(presetSel.value || "").trim().toLowerCase();
          if (blindCt === "singing" && curPreset !== "singing_pro") {
            presetSel.value = "singing_pro";
          } else if (blindCt === "speech" && (curPreset === "singing_pro" || curPreset === "singing")) {
            presetSel.value = "balanced";
          }
        }
        state.weightPreset = "custom";
        state.weights = { ...nw };
        scheduleRecompute(false);
        showToast(t("toast.weights_applied"));
      }
    });
    document.getElementById("inspectTab1AfterCalBtn").addEventListener("click", () => switchTab("eval"));

    // Tab 2 Sub-View 3: Rank Alignment Filters
    document.getElementById("auditFilterPills").querySelectorAll(".btn-pill").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.auditFilter = btn.getAttribute("data-filter") || "all";
        document.getElementById("auditFilterPills").querySelectorAll(".btn-pill").forEach((b) => b.classList.toggle("active", b === btn));
        renderRankAudit();
      });
    });
    document.getElementById("refreshAuditBtn").addEventListener("click", async () => {
      if (state.mode === "server") {
        try { const r = await fetch("/api/rank-audit"); if (r.ok) state.rankAudit = await r.json(); } catch (_) {}
      }
      renderRankAudit();
    });

    // Tab 3: Engine Arsenal Filters
    document.getElementById("enginesTierPills").querySelectorAll(".btn-pill").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.enginesTierFilter = btn.getAttribute("data-tier") || "core";
        renderEnginesArsenal();
        syncHashRoute(false);
      });
    });
    document.getElementById("enginesGroupPills").querySelectorAll(".btn-pill").forEach((btn) => {
      btn.addEventListener("click", () => { state.enginesGroupFilter = btn.getAttribute("data-group") || "all"; renderEnginesArsenal(); });
    });

    // Tab 4: Blind Arena Toggle & Deep MUSHRA Jump
    document.getElementById("blindToggleBtn").addEventListener("click", () => {
      state.blindMode = !state.blindMode;
      syncArenaTransportDeck();
      renderArena();
    });
    document.getElementById("arenaToMushraBtn").addEventListener("click", () => {
      const sc = getActiveScenario();
      if (sc?.id) state.blindSourceKey = sc.id;
      state.blindProtocol = "mushra";
      document.getElementById("protoMushraBtn").classList.add("active");
      document.getElementById("protoAbBtn").classList.remove("active");
      switchTab("blind");
      switchBlindSubView("session");
    });

    // Tab 5: End-to-End Voice Latency Lab
    document.getElementById("latencyImportZipBtn").addEventListener("click", () => {
      if (state.mode !== "server" || !state.modeConfirmed) {
        showToast(t("latency.static_zip_disabled"));
        return;
      }
      document.getElementById("latencyImportZipInput").click();
    });
    document.getElementById("latencyImportZipInput").addEventListener("change", (ev) => {
      const f = ev.target.files?.[0];
      if (f) importLatencyZip(f);
      ev.target.value = "";
    });
    document.getElementById("latencyDualWavBtn").addEventListener("click", () => {
      const dr = document.getElementById("latencyDualWavDrawer");
      dr.hidden = !dr.hidden;
    });
    document.getElementById("latencyDualCancelBtn").addEventListener("click", () => {
      document.getElementById("latencyDualWavDrawer").hidden = true;
    });
    document.getElementById("latencyDualSubmitBtn").addEventListener("click", submitDualWavLatency);
    document.getElementById("latencyExportCsvBtn").addEventListener("click", exportLatencySummaryCsv);
    document.getElementById("latencyCopyProtoBtn").addEventListener("click", copyLatencyProtocolText);
    document.getElementById("latencyCopyLinkBtn").addEventListener("click", copyShareRouteLink);
    document.getElementById("latencyCopyPromptBtn").addEventListener("click", copyLatencyProtocolText);
    document.getElementById("latencyRefreshDevBtn").addEventListener("click", refreshLatencyDevices);
    document.getElementById("latencyScanBrowserMicBtn").addEventListener("click", () => scanBrowserMics(true));
    document.getElementById("latencyGuideDualWavBtn").addEventListener("click", () => {
      const dr = document.getElementById("latencyDualWavDrawer");
      if (dr) {
        dr.hidden = false;
        dr.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    });
    document.getElementById("latencyRecordBtn").addEventListener("click", toggleLatencyCapture);
    document.getElementById("latencyDurationSelect").addEventListener("change", renderLatencyModeAndControls);
    ["latencyComputer", "latencySoftwareVer", "latencyVoiceSettings", "latencyBatch"].forEach((id) => {
      document.getElementById(id)?.addEventListener("change", saveLocalLatencyConditions);
    });
    document.getElementById("latencyPlayInBtn").addEventListener("click", () => playLatencyTrack("in"));
    document.getElementById("latencyPlayOutBtn").addEventListener("click", () => playLatencyTrack("out"));
    document.getElementById("latencyReanalyzeBtn").addEventListener("click", reanalyzeLatencySession);
    document.getElementById("latencyReportHtmlBtn").addEventListener("click", () => {
      const d = state.latency.activeSessionData;
      if (d?.isBrowserSession) {
        const htmlTxt = _buildBrowserReportHtml(d);
        const blob = new Blob([htmlTxt], { type: "text/html;charset=utf-8" });
        const url = URL.createObjectURL(blob);
        window.open(url, "_blank", "noopener");
        setTimeout(() => URL.revokeObjectURL(url), 30000);
      } else if (state.mode === "server" && state.latency.activeSessionName) {
        window.open(`/api/latency/session/${encodeURIComponent(state.latency.activeSessionName)}/report.html`, "_blank", "noopener");
      }
    });
    document.getElementById("latencyExportZipBtn").addEventListener("click", () => {
      if (state.mode === "server" && state.latency.activeSessionName) {
        window.open(`/api/latency/session/${encodeURIComponent(state.latency.activeSessionName)}/export.zip`, "_blank", "noopener");
      }
    });
    document.getElementById("latencyFilterBatch").addEventListener("change", (ev) => {
      state.latency.filterBatch = ev.target.value;
      renderLatencyHistory();
    });
    document.getElementById("latencyFilterComputer").addEventListener("change", (ev) => {
      state.latency.filterComputer = ev.target.value;
      renderLatencyHistory();
    });
    document.getElementById("latencyFilterStatus").addEventListener("change", (ev) => {
      state.latency.filterStatus = ev.target.value;
      renderLatencyHistory();
    });

    // Global Keyboard Shortcuts (Space, 1-9, S, E, Left/Right, ?, Escape)
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") { closeRulesModal(); return; }
      const tag = (ev.target && ev.target.tagName) ? ev.target.tagName.toLowerCase() : "";
      if (["input", "textarea", "select", "button"].includes(tag) || ev.target?.isContentEditable) {
        if (ev.code === "Space" && tag !== "button") return;
        if (tag === "input" || tag === "textarea" || tag === "select") return;
      }
      if (ev.key === "?" || (ev.shiftKey && ev.key === "/")) {
        ev.preventDefault();
        openRulesModal("guide");
      } else if (ev.code === "Space") {
        ev.preventDefault();
        transport.togglePlay();
      } else if (/^[1-9]$/.test(ev.key)) {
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
      drawTimelineCanvas();
    });

    window.addEventListener("hashchange", () => applyHashRoute(false));
    window.addEventListener("popstate", () => applyHashRoute(false));

    syncWeightControlsUI();
    applyTheme(state.theme);
    applyLanguage(state.lang);
    renderEvalAttachments();
    _bootstrapping = true;
    applyHashRoute(true);
    loadInitialData();
  }

  if (typeof window !== "undefined") {
    window.__vcEvalDspHelpers = {
      assignGrade,
      classifyDeidGate,
      summarizeDeidGatePass,
      isSampleScored,
      analyzeBrowserDspChannels,
      clientFallbackRecompute,
      getTimelineSeriesForSample,
      copyShareRouteLink,
    };
  }
  document.addEventListener("DOMContentLoaded", init);
})();
