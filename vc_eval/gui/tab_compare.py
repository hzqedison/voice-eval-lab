"""Tab 1: Single-group voice comparison (Mode 1: Source vs VCs | Mode 2: VC vs VC) with R&D debug views."""

from __future__ import annotations

import copy
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import yaml
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..diagnostics_ai import build_ai_debug_markdown, detect_timeline_anomalies
from ..engine import ENGINE_CATALOG, ROOT_DIR
from ..history import save_run_to_history
from ..report import export_artifacts
from ..scoring import (
    GROUP_META,
    METRIC_TOOLTIPS,
    SampleEvalResult,
    assign_grade,
    compare_pair,
    generate_plain_summary,
    recompute_all,
)
from .debug_charts import SpectrogramCompareWidget, TimelineChartWidget
from .widgets import MultiAudioDropList, RadarChartWidget, SingleAudioDropCard
from .workers import EvalWorker


def _fmt(v, digits: int = 3) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.{digits}f}"
    return str(v)


def _apply_header_tooltips(table: QTableWidget) -> None:
    for c in range(table.columnCount()):
        hi = table.horizontalHeaderItem(c)
        if hi and hi.text() in METRIC_TOOLTIPS:
            hi.setToolTip(METRIC_TOOLTIPS[hi.text()])


class CompareTab(QWidget):
    play_requested = Signal(str, str)
    seek_play_requested = Signal(str, str, float)
    results_updated = Signal(list)
    history_saved = Signal()
    weights_saved = Signal(dict)

    def __init__(self, cfg: dict, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.results: List[SampleEvalResult] = []
        self.worker: Optional[EvalWorker] = None
        self._last_ref_text: Optional[str] = None
        self._last_source_path: Optional[str] = None
        self._updating_sliders = False

        self._build_ui()
        self._set_mode(1)

    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(10)

        splitter = QSplitter(Qt.Horizontal)
        root.addWidget(splitter)

        # ================= LEFT CONFIG PANEL =================
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        left_scroll.setMinimumWidth(420)
        left_scroll.setMaximumWidth(480)

        left_box = QWidget()
        left_lay = QVBoxLayout(left_box)
        left_lay.setContentsMargins(4, 4, 8, 4)
        left_lay.setSpacing(10)

        # 1. Mode Switch Card
        mode_card = QFrame()
        mode_card.setObjectName("Card")
        ml = QVBoxLayout(mode_card)
        ml.setContentsMargins(12, 10, 12, 10)
        ml.setSpacing(8)
        m_title = QLabel("1. 选择对比模式")
        m_title.setObjectName("SectionTitle")
        ml.addWidget(m_title)

        btn_row = QHBoxLayout()
        self.btn_mode1 = QPushButton("模式一：原声 vs 多变声")
        self.btn_mode1.setObjectName("ModeBtn")
        self.btn_mode1.setCheckable(True)
        self.btn_mode2 = QPushButton("模式二：多变声直接 PK")
        self.btn_mode2.setObjectName("ModeBtn")
        self.btn_mode2.setCheckable(True)
        self.mode_group = QButtonGroup(self)
        self.mode_group.addButton(self.btn_mode1, 1)
        self.mode_group.addButton(self.btn_mode2, 2)
        self.btn_mode1.clicked.connect(lambda: self._set_mode(1))
        self.btn_mode2.clicked.connect(lambda: self._set_mode(2))
        btn_row.addWidget(self.btn_mode1)
        btn_row.addWidget(self.btn_mode2)
        ml.addLayout(btn_row)

        self.lbl_mode_desc = QLabel("")
        self.lbl_mode_desc.setObjectName("SubHint")
        self.lbl_mode_desc.setWordWrap(True)
        ml.addWidget(self.lbl_mode_desc)
        left_lay.addWidget(mode_card)

        # 2. Source Audio Drop Card (Mode 1 only)
        self.source_card = SingleAudioDropCard()
        self.source_card.play_requested.connect(self.play_requested.emit)
        left_lay.addWidget(self.source_card)

        # 3. Multi VC Drop List
        self.vc_list = MultiAudioDropList()
        self.vc_list.play_requested.connect(self.play_requested.emit)
        left_lay.addWidget(self.vc_list, 1)

        # 4. Optional Reference Text & Hotwords
        txt_card = QFrame()
        txt_card.setObjectName("Card")
        tl = QVBoxLayout(txt_card)
        tl.setContentsMargins(12, 10, 12, 10)
        tl.setSpacing(6)
        t_hdr = QLabel("2. 标准文案与热词（可选，查吞字/错音）")
        t_hdr.setObjectName("SectionTitle")
        self.txt_ref = QTextEdit()
        self.txt_ref.setPlaceholderText("粘贴音频里朗读的原文案（留空也能测，系统会自动转写展示）...")
        self.txt_ref.setFixedHeight(60)
        self.inp_hotwords = QLineEdit()
        self.inp_hotwords.setPlaceholderText("专有名词热词（空格分隔，如：产品名 术语 Safari）")
        tl.addWidget(t_hdr)
        tl.addWidget(self.txt_ref)
        tl.addWidget(self.inp_hotwords)
        left_lay.addWidget(txt_card)

        # 5. Open-Source Engine Selector (8 projects)
        eng_card = QFrame()
        eng_card.setObjectName("Card")
        el = QVBoxLayout(eng_card)
        el.setContentsMargins(12, 10, 12, 10)
        el.setSpacing(6)
        eh = QHBoxLayout()
        elbl = QLabel("3. 参与打分的开源项目（串行释显存）")
        elbl.setObjectName("SectionTitle")
        btn_all = QPushButton("全选 8 项")
        btn_all.setObjectName("MiniBtn")
        btn_all.clicked.connect(lambda: self._select_preset("all"))
        btn_fast = QPushButton("极速 4 项")
        btn_fast.setObjectName("MiniBtn")
        btn_fast.clicked.connect(lambda: self._select_preset("fast"))
        eh.addWidget(elbl, 1)
        eh.addWidget(btn_all)
        eh.addWidget(btn_fast)
        el.addLayout(eh)

        grid = QGridLayout()
        grid.setSpacing(6)
        self.engine_checks: Dict[str, QCheckBox] = {}
        cfg_eng = self.cfg.get("runtime", {}).get("engines", {})
        for idx, (key, name, desc, default_on) in enumerate(ENGINE_CATALOG):
            cb = QCheckBox(name)
            cb.setToolTip(desc)
            cb.setChecked(bool(cfg_eng.get(key, default_on)))
            self.engine_checks[key] = cb
            grid.addWidget(cb, idx // 2, idx % 2)
        el.addLayout(grid)
        left_lay.addWidget(eng_card)

        # 6. Action & Progress
        act_row = QHBoxLayout()
        self.btn_run = QPushButton("开始一键对比评测")
        self.btn_run.setObjectName("PrimaryBtn")
        self.btn_run.clicked.connect(self.start_eval)
        self.btn_cancel = QPushButton("停止")
        self.btn_cancel.setObjectName("DangerBtn")
        self.btn_cancel.setFixedWidth(70)
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self.cancel_eval)
        act_row.addWidget(self.btn_run, 1)
        act_row.addWidget(self.btn_cancel)
        left_lay.addLayout(act_row)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.lbl_status = QLabel("就绪：拖入音频后点击开始即可跑出 100% 确定性分数（自动保存历史记录）。")
        self.lbl_status.setObjectName("SubHint")
        self.lbl_status.setWordWrap(True)
        left_lay.addWidget(self.progress)
        left_lay.addWidget(self.lbl_status)

        left_scroll.setWidget(left_box)
        splitter.addWidget(left_scroll)

        # ================= RIGHT RESULT PANEL =================
        right_box = QWidget()
        right_lay = QVBoxLayout(right_box)
        right_lay.setContentsMargins(6, 4, 4, 4)
        right_lay.setSpacing(10)

        # Top Plain-Language Summary Card
        self.summary_card = QFrame()
        self.summary_card.setObjectName("SummaryCard")
        sl = QVBoxLayout(self.summary_card)
        sl.setContentsMargins(14, 12, 14, 12)
        sl.setSpacing(4)
        self.lbl_headline = QLabel("等待开始评测 — 拖入音频点击左侧【开始一键对比评测】")
        self.lbl_headline.setObjectName("Headline")
        self.lbl_headline.setWordWrap(True)
        self.lbl_bullets = QLabel("提示：鼠标悬停在任意指标表头上可看大白话说明；跑完支持一键复制完整日志发给 AI 排障。")
        self.lbl_bullets.setStyleSheet("color: #334155; font-size: 12.5px; background: transparent;")
        self.lbl_bullets.setWordWrap(True)
        sl.addWidget(self.lbl_headline)
        sl.addWidget(self.lbl_bullets)
        right_lay.addWidget(self.summary_card)

        # Sub-tabs for clean layered results + R&D debug charts
        self.res_tabs = QTabWidget()
        right_lay.addWidget(self.res_tabs, 1)

        # --- Sub-tab 1: Overview Ranking + Radar ---
        tab_ov = QWidget()
        ov_lay = QHBoxLayout(tab_ov)
        ov_lay.setContentsMargins(8, 8, 8, 8)
        ov_lay.setSpacing(10)

        self.tbl_rank = QTableWidget(0, 9)
        self.tbl_rank.setHorizontalHeaderLabels(
            ["排名", "样本名称", "试听", "评级", "自然度", "声学", "清晰", "稳定", "综合总分"]
        )
        _apply_header_tooltips(self.tbl_rank)
        self.tbl_rank.verticalHeader().setVisible(False)
        self.tbl_rank.setAlternatingRowColors(True)
        self.tbl_rank.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        for col, w in [(0, 58), (2, 38), (3, 44), (4, 50), (5, 48), (6, 48), (7, 48), (8, 66)]:
            self.tbl_rank.horizontalHeader().setSectionResizeMode(col, QHeaderView.Fixed)
            self.tbl_rank.setColumnWidth(col, w)

        self.radar = RadarChartWidget()
        self.radar.setMinimumWidth(290)
        self.radar.setMaximumWidth(330)

        ov_lay.addWidget(self.tbl_rank, 3)
        ov_lay.addWidget(self.radar, 2)
        self.res_tabs.addTab(tab_ov, "综合排名与雷达图")

        # --- Sub-tab 2: A/B Matrix & 8-Project Raw Scores ---
        tab_det = QWidget()
        det_lay = QVBoxLayout(tab_det)
        det_lay.setContentsMargins(8, 8, 8, 8)
        det_lay.setSpacing(8)

        lbl_ab = QLabel("A/B 分维度胜负矩阵（当有 2 个及以上变声时展示前两名 PK）")
        lbl_ab.setObjectName("SectionTitle")
        self.tbl_ab = QTableWidget(0, 5)
        self.tbl_ab.setHorizontalHeaderLabels(["能力维度", "样本 A", "样本 B", "分差", "客观判定"])
        self.tbl_ab.verticalHeader().setVisible(False)
        self.tbl_ab.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_ab.setMaximumHeight(195)

        lbl_eng = QLabel("各开源项目独立打分表（均折算 1~5 分，鼠标悬停表头可看项目说明）")
        lbl_eng.setObjectName("SectionTitle")
        self.tbl_eng = QTableWidget(0, 10)
        self.tbl_eng.setHorizontalHeaderLabels(
            ["样本", "UTMOSv2", "NISQA-TTS", "Audiobox", "NISQA v2", "DNSMOS", "SQUIM", "ASR CER", "CAM++", "F0韵律"]
        )
        _apply_header_tooltips(self.tbl_eng)
        self.tbl_eng.verticalHeader().setVisible(False)
        self.tbl_eng.setAlternatingRowColors(True)
        self.tbl_eng.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for c in range(1, 10):
            self.tbl_eng.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeToContents)

        det_lay.addWidget(lbl_ab)
        det_lay.addWidget(self.tbl_ab)
        det_lay.addWidget(lbl_eng)
        det_lay.addWidget(self.tbl_eng, 1)
        self.res_tabs.addTab(tab_det, "8 引擎分项明细")

        # --- Sub-tab 3: R&D Timeline Curves (Click to Seek & Audition) ---
        self.timeline_widget = TimelineChartWidget()
        self.timeline_widget.seek_play_requested.connect(self.seek_play_requested.emit)
        self.res_tabs.addTab(self.timeline_widget, "秒级波动排障")

        # --- Sub-tab 4: R&D Mel-Spectrogram Comparison ---
        self.spec_widget = SpectrogramCompareWidget()
        self.res_tabs.addTab(self.spec_widget, "梅尔频谱对比")

        # --- Sub-tab 5: Diagnostics, ASR Diff & AI Debug Log ---
        tab_diag = QWidget()
        dg_lay = QVBoxLayout(tab_diag)
        dg_lay.setContentsMargins(8, 8, 8, 8)
        self.txt_diag = QTextBrowser()
        self.txt_diag.setOpenExternalLinks(True)
        self.txt_diag.setHtml(
            "<p style='color:#64748B;'>运行评测后，此处将显示逐样本的 ASR 实测转写、吞字/错音标红、秒级异常时间点清单及频段剖面。</p>"
        )
        dg_lay.addWidget(self.txt_diag)
        self.res_tabs.addTab(tab_diag, "吞字与异常切片")

        # --- Sub-tab 6: Real-Time Weight Sliders ---
        tab_w = QWidget()
        wl = QVBoxLayout(tab_w)
        wl.setContentsMargins(14, 14, 14, 14)
        wl.setSpacing(12)
        wh = QLabel("拖动滑块即可 0.1 秒实时重算综合得分与排名（无需重跑模型）")
        wh.setObjectName("SectionTitle")
        wl.addWidget(wh)

        self.weight_sliders: Dict[str, QSlider] = {}
        self.weight_labels: Dict[str, QLabel] = {}
        cur_w = self.cfg.get("weights", {})
        for key, label, desc in GROUP_META:
            row = QHBoxLayout()
            lbl = QLabel(f"{label}\n({desc})")
            lbl.setFixedWidth(250)
            sl_w = QSlider(Qt.Horizontal)
            sl_w.setRange(0, 100)
            sl_w.setValue(int(round(float(cur_w.get(key, 0.25)) * 100)))
            sl_w.valueChanged.connect(self._on_weight_slider_changed)
            val_lbl = QLabel(f"{sl_w.value()}%")
            val_lbl.setFixedWidth(56)
            val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            val_lbl.setStyleSheet("font-weight: 700; color: #1D4ED8;")
            row.addWidget(lbl)
            row.addWidget(sl_w, 1)
            row.addWidget(val_lbl)
            wl.addLayout(row)
            self.weight_sliders[key] = sl_w
            self.weight_labels[key] = val_lbl

        w_btns = QHBoxLayout()
        btn_save_w = QPushButton("保存为默认权重 (config.yaml)")
        btn_save_w.setObjectName("SuccessBtn")
        btn_save_w.clicked.connect(self._save_weights_to_config)
        btn_reset_w = QPushButton("恢复默认权重")
        btn_reset_w.clicked.connect(self._reset_default_weights)
        w_btns.addWidget(btn_save_w)
        w_btns.addWidget(btn_reset_w)
        w_btns.addStretch(1)
        wl.addLayout(w_btns)
        wl.addStretch(1)
        self.res_tabs.addTab(tab_w, "权重实时调优")

        # Bottom Export & AI-Debug Bar
        exp_row = QHBoxLayout()
        self.btn_copy_ai = QPushButton("复制完整日志给 AI 排障")
        self.btn_copy_ai.setObjectName("SuccessBtn")
        self.btn_copy_ai.setEnabled(False)
        self.btn_copy_ai.clicked.connect(self.copy_ai_debug_log)

        self.btn_export = QPushButton("导出完整报告 (MD + Excel + AI日志)")
        self.btn_export.setEnabled(False)
        self.btn_export.clicked.connect(self.export_current)

        self.btn_open_dir = QPushButton("打开报告目录")
        self.btn_open_dir.clicked.connect(self._open_results_dir)

        exp_row.addWidget(self.btn_copy_ai)
        exp_row.addWidget(self.btn_export)
        exp_row.addWidget(self.btn_open_dir)
        exp_row.addStretch(1)
        right_lay.addLayout(exp_row)

        splitter.addWidget(right_box)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)

    def _set_mode(self, mode: int) -> None:
        self.current_mode = mode
        if mode == 1:
            self.btn_mode1.setChecked(True)
            self.source_card.setVisible(True)
            self.lbl_mode_desc.setText("模式一：拖入 1 个原声 + 多个变声。自动测【原声天花板参照线 + 去原声彻底度 + F0 语调保真】。")
        else:
            self.btn_mode2.setChecked(True)
            self.source_card.setVisible(False)
            self.lbl_mode_desc.setText("模式二：无需原声，直接拖入 2 个或多个变声样本横向盲测 PK（如：方案A vs 竞品B）。")

    def _select_preset(self, mode: str) -> None:
        fast_set = {"utmos", "nisqa", "dnsmos", "asr"}
        for key, cb in self.engine_checks.items():
            cb.setChecked(True if mode == "all" else (key in fast_set))

    def get_current_weights(self) -> Dict[str, float]:
        raw = {k: max(0, sl.value()) for k, sl in self.weight_sliders.items()}
        total = sum(raw.values())
        if total <= 0:
            return {k: 0.25 for k in raw}
        return {k: round(v / total, 4) for k, v in raw.items()}

    def apply_external_weights(self, new_weights: Dict[str, float]) -> None:
        self._updating_sliders = True
        try:
            for k, sl in self.weight_sliders.items():
                if k in new_weights:
                    sl.setValue(int(round(float(new_weights[k]) * 100)))
        finally:
            self._updating_sliders = False
        self._on_weight_slider_changed()

    def _on_weight_slider_changed(self) -> None:
        if self._updating_sliders:
            return
        norm = self.get_current_weights()
        for k, lbl in self.weight_labels.items():
            lbl.setText(f"{norm[k]*100:.0f}%")
        if self.results:
            recompute_all(self.results, self.cfg, weights_override=norm)
            self._render_results()

    def _save_weights_to_config(self) -> None:
        norm = self.get_current_weights()
        self.cfg["weights"] = norm
        cfg_path = ROOT_DIR / "config.yaml"
        with open(cfg_path, "w", encoding="utf-8") as f:
            yaml.safe_dump(self.cfg, f, allow_unicode=True, sort_keys=False)
        self.weights_saved.emit(norm)
        QMessageBox.information(self, "保存成功", f"已将当前归一化权重写入 {cfg_path.name}。")

    def _reset_default_weights(self) -> None:
        self.apply_external_weights({"naturalness": 0.30, "acoustic": 0.30, "intelligibility": 0.20, "stability": 0.20})

    def get_selected_engines(self) -> Dict[str, bool]:
        return {k: cb.isChecked() for k, cb in self.engine_checks.items()}

    def get_loaded_vc_items(self) -> List[tuple]:
        return self.vc_list.get_items()

    def start_eval(self) -> None:
        vc_items = self.vc_list.get_items()
        if not vc_items:
            QMessageBox.warning(self, "提示", "请先拖入至少 1 个待测变声音频文件！")
            return
        src_path = self.source_card.file_path if self.current_mode == 1 else None
        if self.current_mode == 1 and not src_path:
            ret = QMessageBox.question(
                self,
                "未拖入原声",
                "当前处于【模式一：原声 vs 多变声】，但尚未拖入原声音频。\n是否直接按【模式二：多变声直接 PK】继续运行？",
            )
            if ret != QMessageBox.Yes:
                return
            self._set_mode(2)

        selected = self.get_selected_engines()
        if not any(selected.values()):
            QMessageBox.warning(self, "提示", "请至少勾选 1 个开源评测项目！")
            return

        ref_text = self.txt_ref.toPlainText().strip() or None
        hotwords = self.inp_hotwords.text().strip() or None
        self._last_ref_text = ref_text
        self._last_source_path = src_path

        items = [
            {
                "path": p,
                "name": name,
                "group": name,
                "ref_text": ref_text,
                "hotwords": hotwords,
                "source_path": src_path,
                "target_path": None,
                "is_source": False,
            }
            for p, name in vc_items
        ]

        run_cfg = copy.deepcopy(self.cfg)
        run_cfg["weights"] = self.get_current_weights()

        self.btn_run.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self.btn_export.setEnabled(False)
        self.btn_copy_ai.setEnabled(False)
        self.progress.setValue(2)
        self.lbl_status.setText("正在启动串行多引擎评测流水线...")

        self.worker = EvalWorker(
            run_cfg,
            items,
            selected_engines=selected,
            include_source_baseline=bool(src_path),
            parent=self,
        )
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_finished)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def cancel_eval(self) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.request_cancel()
            self.lbl_status.setText("正在安全停止当前评测任务...")

    def _on_progress(self, pct: int, msg: str) -> None:
        self.progress.setValue(pct)
        self.lbl_status.setText(msg)

    def _on_finished(self, results: List[SampleEvalResult], save_history: bool = True) -> None:
        self.results = results
        self.btn_run.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.btn_export.setEnabled(True)
        self.btn_copy_ai.setEnabled(True)
        self.progress.setValue(100)
        self.lbl_status.setText(
            f"评测完成（{datetime.now().strftime('%H:%M:%S')}），已自动归档历史记录，可点击【秒级波动排障】跳秒复听。"
        )
        self._render_results()
        if save_history and results:
            try:
                run_cfg = copy.deepcopy(self.cfg)
                run_cfg["weights"] = self.get_current_weights()
                save_run_to_history(
                    results,
                    run_cfg,
                    ref_text=self._last_ref_text,
                    source_path=self._last_source_path,
                )
                self.history_saved.emit()
            except Exception:
                pass
        self.results_updated.emit(results)

    def _on_failed(self, err: str) -> None:
        self.btn_run.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.lbl_status.setText(f"评测中止: {err.splitlines()[0]}")
        if "取消" not in err:
            QMessageBox.critical(self, "评测失败", err)

    def _render_results(self) -> None:
        if not self.results:
            return
        run_cfg = copy.deepcopy(self.cfg)
        run_cfg["weights"] = self.get_current_weights()

        # 1. Plain-language headline card
        summary = generate_plain_summary(self.results, run_cfg)
        self.lbl_headline.setText(f"结论：{summary['headline']}")
        bullets_txt = "\n".join(f"• {b}" for b in summary.get("bullets", []))
        self.lbl_bullets.setText(bullets_txt or "评测完成。")

        # 2. Ranking table with S/A/B/C grade badges
        src_rows = [r for r in self.results if r.is_source]
        vc_ranked = sorted([r for r in self.results if not r.is_source], key=lambda r: r.total_score, reverse=True)
        display_rows = src_rows + vc_ranked

        self.tbl_rank.setRowCount(len(display_rows))
        for row_idx, r in enumerate(display_rows):
            rank_str = "原声" if r.is_source else f"第 {row_idx - len(src_rows) + 1} 名"
            grade_letter, grade_desc, g_fg, g_bg = assign_grade(r.total_score)
            vals = [
                rank_str,
                r.name,
                "",
                grade_letter,
                _fmt(r.dim_scores.get("naturalness"), 2),
                _fmt(r.dim_scores.get("acoustic"), 2),
                _fmt(r.dim_scores.get("intelligibility"), 2),
                _fmt(r.dim_scores.get("stability"), 2),
                _fmt(r.total_score, 3),
            ]
            for c, val in enumerate(vals):
                if c == 2:
                    btn = QPushButton("听")
                    btn.setObjectName("MiniBtn")
                    btn.clicked.connect(lambda _=False, p=r.path, n=r.name: self.play_requested.emit(p, n))
                    self.tbl_rank.setCellWidget(row_idx, c, btn)
                    continue
                item = QTableWidgetItem(val)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                if c != 1:
                    item.setTextAlignment(Qt.AlignCenter)
                if c == 3:
                    f = QFont()
                    f.setBold(True)
                    item.setFont(f)
                    item.setForeground(QColor(g_fg))
                    item.setBackground(QColor(g_bg))
                    item.setToolTip(f"{grade_letter} 级：{grade_desc}")
                elif r.is_source:
                    item.setBackground(QColor("#FEFCE8"))
                elif row_idx == len(src_rows) and c in (0, 1, 8):
                    f = QFont()
                    f.setBold(True)
                    item.setFont(f)
                    item.setForeground(QColor("#1D4ED8"))
                self.tbl_rank.setItem(row_idx, c, item)

        # 3. Radar, Timeline & Spectrogram charts
        self.radar.plot_results(display_rows)
        self.timeline_widget.plot_timelines(display_rows)
        self.spec_widget.set_results(display_rows)

        # 4. A/B Matrix (Top 1 vs Top 2 VC)
        self.tbl_ab.setRowCount(0)
        if len(vc_ranked) >= 2:
            ab_rows = compare_pair(vc_ranked[0], vc_ranked[1], run_cfg)
            self.tbl_ab.setHorizontalHeaderLabels(["能力维度", vc_ranked[0].name, vc_ranked[1].name, "分差", "客观判定"])
            self.tbl_ab.setRowCount(len(ab_rows))
            for i, row in enumerate(ab_rows):
                diff_s = f"{row['diff']:+.3f}" if row["diff"] is not None else "-"
                for c, txt in enumerate([row["dim"], _fmt(row["a"], 3), _fmt(row["b"], 3), diff_s, row["winner"]]):
                    it = QTableWidgetItem(txt)
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                    if c > 0:
                        it.setTextAlignment(Qt.AlignCenter)
                    if c == 4 and "胜" in txt:
                        it.setForeground(QColor("#059669"))
                        f = QFont()
                        f.setBold(True)
                        it.setFont(f)
                    self.tbl_ab.setItem(i, c, it)

        # 5. 8-Engine Normalized Table
        eng_keys = ["utmos", "nisqa_tts", "audiobox", "nisqa", "dnsmos", "squim", "asr", "campp", "prosody"]
        self.tbl_eng.setRowCount(len(display_rows))
        for i, r in enumerate(display_rows):
            it0 = QTableWidgetItem(r.name)
            it0.setFlags(it0.flags() & ~Qt.ItemIsEditable)
            self.tbl_eng.setItem(i, 0, it0)
            for c, ek in enumerate(eng_keys, 1):
                it = QTableWidgetItem(_fmt(r.engine_scores.get(ek), 3))
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                it.setTextAlignment(Qt.AlignCenter)
                self.tbl_eng.setItem(i, c, it)

        # 6. Diagnostics, ASR Diff & Timestamped Anomalies HTML
        html_parts = []
        for r in display_rows:
            g_l, g_desc, g_fg, g_bg = assign_grade(r.total_score)
            badge = "<span style='background:#FEF08A;color:#854D0E;padding:2px 6px;border-radius:4px;'>原声基准</span> " if r.is_source else ""
            g_badge = f"<span style='background:{g_bg};color:{g_fg};padding:2px 7px;border-radius:4px;font-weight:700;'>{g_l} 级</span>"
            html_parts.append(f"<h3 style='color:#0F172A;margin-bottom:4px;'>{badge}{r.name} &nbsp;{g_badge} （总分：{r.total_score:.4f}）</h3>")
            m = r.raw_metrics
            dsp = r.dsp
            src_sim_txt = f" | 原声相似度: <b>{m['src_speaker_sim']:.3f}</b>" if m.get("src_speaker_sim") is not None else ""
            f0_txt = f" | F0 韵律: <b>{m['prosody_f0_corr']:.3f}</b>" if m.get("prosody_f0_corr") is not None else ""
            band_txt = (
                f" | 频段 低/中/高: <b>{dsp.get('band_low_60_300_pct')}% / {dsp.get('band_mid_300_3k_pct')}% / {dsp.get('band_high_3k_7k5_pct')}%</b>"
                if dsp.get("band_low_60_300_pct") is not None
                else ""
            )
            html_parts.append(
                f"<p style='color:#475569;margin-top:0;'>时长: {dsp.get('duration_sec')}s | 底噪: {dsp.get('noise_floor_db')} dBFS{src_sim_txt}{f0_txt}{band_txt}</p>"
            )
            if r.asr_text:
                html_parts.append(f"<p><b>ASR 实测转写：</b><code style='background:#F1F5F9;padding:2px 4px;'>{r.asr_text}</code></p>")
            if r.asr_diff:
                diff_html = " &nbsp; ".join(
                    f"<span style='background:#FEE2E2;color:#B91C1C;padding:2px 6px;border-radius:4px;font-weight:600;'>{d}</span>"
                    for d in r.asr_diff
                )
                html_parts.append(f"<p><b>逐字吞错明细：</b>{diff_html}</p>")

            anoms = detect_timeline_anomalies(r)
            if anoms:
                li = "".join(
                    f"<li style='color:#B45309;'><code>{a['time_range']}</code> <b>{a['type']}</b> (数值={a['value']}) — {a['hint']}</li>"
                    for a in anoms
                )
                html_parts.append(f"<p><b>秒级异常时间切片（可在【秒级波动排障】页点曲线跳听）：</b></p><ul style='margin-top:2px;'>{li}</ul>")
            elif r.diagnostics:
                li = "".join(f"<li style='color:#B45309;'>{d}</li>" for d in r.diagnostics)
                html_parts.append(f"<p><b>自动检出告警：</b></p><ul style='margin-top:2px;'>{li}</ul>")
            else:
                html_parts.append("<p style='color:#059669;'><b>✓ 未触发客观告警与秒级异常低谷</b></p>")
            html_parts.append("<hr style='border:none;border-top:1px solid #E2E8F0;'>")
        self.txt_diag.setHtml("".join(html_parts))

    def copy_ai_debug_log(self) -> None:
        if not self.results:
            return
        run_cfg = copy.deepcopy(self.cfg)
        run_cfg["weights"] = self.get_current_weights()
        md = build_ai_debug_markdown(
            self.results,
            run_cfg,
            ref_text=self._last_ref_text,
            source_path=self._last_source_path,
        )
        QApplication.clipboard().setText(md)
        QMessageBox.information(
            self,
            "已复制到剪贴板",
            "已复制【AI 研发排障完整日志】（含 8 引擎原分、样本逐维 Diff、秒级异常时间点、频段剖面与 ASR 吞错明细），\n直接粘贴给 AI 编程助手即可分析定位问题。",
        )

    def export_current(self) -> None:
        if not self.results:
            return
        run_cfg = copy.deepcopy(self.cfg)
        run_cfg["weights"] = self.get_current_weights()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out = export_artifacts(
            self.results,
            run_cfg,
            out_dir=str(ROOT_DIR / "results"),
            prefix=f"GUI对比报告_{stamp}",
            ref_text=self._last_ref_text,
            source_path=self._last_source_path,
        )
        QMessageBox.information(
            self,
            "导出成功",
            f"全部报告与 AI 调试日志已生成：\n\n"
            f"可视化报告 (MD): {out['md']}\n"
            f"表格汇总 (Excel): {out['xlsx']}\n"
            f"AI 排障日志 (MD): {out['ai_debug_md']}\n"
            f"AI 结构化日志 (JSON): {out['ai_debug_json']}",
        )

    def _open_results_dir(self) -> None:
        res_dir = ROOT_DIR / "results"
        res_dir.mkdir(exist_ok=True)
        try:
            os.startfile(str(res_dir))
        except Exception:
            pass
