"""Tab 2: Batch directory benchmarking across multiple products (ours vs competitors)."""

from __future__ import annotations

import copy
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
import pandas as pd
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

matplotlib.rcParams["font.sans-serif"] = [
    "PingFang SC",
    "Hiragino Sans GB",
    "Microsoft YaHei",
    "Yu Gothic",
    "Meiryo",
    "Malgun Gothic",
    "SimHei",
    "DejaVu Sans",
]
matplotlib.rcParams["axes.unicode_minus"] = False
from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..badcase_miner import export_badcase_bundle
from ..batch_analytics import (
    BatchCheckpointStore,
    build_batch_analytics,
    compute_batch_config_sig,
    export_batch_analytics_files,
)
from ..engine import ROOT_DIR
from ..i18n import tr
from ..net_env import open_in_file_manager
from ..report import export_artifacts
from ..scoring import (
    DEFAULT_SINGING_WEIGHTS,
    SampleEvalResult,
    assign_grade,
    display_grade,
    display_total_score,
    get_result_content_type,
    infer_sample_content_type,
    normalize_content_type,
)
from .shell import StudioPageHeader
from .styles import get_current_theme, get_theme_tokens
from .widgets import AUDIO_EXTS, HoverGuideButton
from .workers import EvalWorker


class FolderDropList(QFrame):
    """Drop multiple system folders (each folder = one product/version)."""

    changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(6)

        hdr = QHBoxLayout()
        lbl = QLabel(tr("batch.drop_hdr"))
        lbl.setObjectName("SectionTitle")
        lbl.setWordWrap(True)
        lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        btn_add = QPushButton(tr("batch.btn_add_dir"))
        btn_add.setObjectName("TonalBtn")
        btn_add.clicked.connect(self._browse)
        btn_clr = QPushButton(tr("batch.btn_clr"))
        btn_clr.setObjectName("MiniBtn")
        btn_clr.clicked.connect(self.clear_all)
        hdr.addWidget(lbl, 1)
        hdr.addWidget(btn_add)
        hdr.addWidget(btn_clr)

        self.table = QTableWidget(0, 4)
        self.table.setProperty("frameless", True)
        self.table.setHorizontalHeaderLabels(tr("batch.tbl_dirs_hdrs").split("|"))
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setColumnWidth(0, 190)
        self.table.setColumnWidth(1, 72)
        self.table.setColumnWidth(3, 56)
        self.table.setMinimumHeight(86)
        self.table.setMaximumHeight(168)

        lay.addLayout(hdr)
        lay.addWidget(self.table)

    def add_folder(self, folder_path: str, display_name: Optional[str] = None) -> None:
        p = Path(folder_path).resolve()
        if not p.is_dir():
            return
        for r in range(self.table.rowCount()):
            if self.table.item(r, 2).text() == str(p):
                return
        count = sum(1 for f in p.rglob("*") if f.is_file() and f.suffix.lower() in AUDIO_EXTS)
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem((display_name or p.name).strip() or p.name))
        c_it = QTableWidgetItem(str(count))
        c_it.setTextAlignment(Qt.AlignCenter)
        c_it.setFlags(c_it.flags() & ~Qt.ItemIsEditable)
        self.table.setItem(row, 1, c_it)
        p_it = QTableWidgetItem(str(p))
        p_it.setFlags(p_it.flags() & ~Qt.ItemIsEditable)
        self.table.setItem(row, 2, p_it)
        btn_d = QPushButton("×")
        btn_d.setObjectName("MiniBtn")
        btn_d.clicked.connect(lambda _=False, path_str=str(p): self._remove_path(path_str))
        self.table.setCellWidget(row, 3, btn_d)
        self.changed.emit()

    def clear_all(self) -> None:
        self.table.setRowCount(0)
        self.changed.emit()

    def _remove_path(self, path_str: str) -> None:
        for r in range(self.table.rowCount()):
            if self.table.item(r, 2).text() == path_str:
                self.table.removeRow(r)
                self.changed.emit()
                return

    def get_systems(self) -> List[Tuple[str, str]]:
        out = []
        for r in range(self.table.rowCount()):
            name = self.table.item(r, 0).text().strip()
            path = self.table.item(r, 2).text().strip()
            if name and path:
                out.append((name, path))
        return out

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("batch.dlg_pick_sys_dir"))
        if d:
            self.add_folder(d)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.setProperty("dragActive", True)
            self.style().polish(self)

    def dragLeaveEvent(self, event) -> None:
        self.setProperty("dragActive", False)
        self.style().polish(self)

    def dropEvent(self, event: QDropEvent) -> None:
        self.setProperty("dragActive", False)
        self.style().polish(self)
        for u in event.mimeData().urls():
            p = Path(u.toLocalFile())
            if p.is_dir():
                self.add_folder(str(p))


class _BadcaseExportWorker(QThread):
    finished_ok = Signal(dict)
    failed = Signal(str)

    def __init__(self, results: List[SampleEvalResult], out_dir: Path, top_k: int = 5, parent=None) -> None:
        super().__init__(parent)
        self.results = list(results)
        self.out_dir = Path(out_dir)
        self.top_k = int(top_k)

    def run(self) -> None:
        try:
            res = export_badcase_bundle(self.results, self.out_dir, top_k=self.top_k)
            self.finished_ok.emit(res)
        except Exception as exc:
            self.failed.emit(str(exc))


class BatchTab(QWidget):
    results_updated = Signal(list)

    def __init__(
        self,
        cfg: dict,
        get_engines_fn,
        get_weights_fn,
        get_language_fn=None,
        parent=None,
        get_content_type_fn=None,
        get_voip_profile_fn=None,
        get_whisper_model_fn=None,
        get_voicejudge_mode_fn=None,
        get_singing_weights_fn=None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("pageRoot", True)
        self.cfg = cfg
        self.get_engines_fn = get_engines_fn
        self.get_weights_fn = get_weights_fn
        self.get_singing_weights_fn = get_singing_weights_fn or (
            lambda: dict(self.cfg.get("singing_weights") or DEFAULT_SINGING_WEIGHTS)
        )
        self.get_language_fn = get_language_fn or (lambda: "zh")
        self.get_content_type_fn = get_content_type_fn or (lambda: "speech")
        self.get_voip_profile_fn = get_voip_profile_fn or (lambda: "none")
        self.get_whisper_model_fn = get_whisper_model_fn or (lambda: "small")
        self.get_voicejudge_mode_fn = get_voicejudge_mode_fn or (
            lambda: str(self.cfg.get("runtime", {}).get("voicejudge_mode", "win6s")).strip().lower() or "win6s"
        )
        self.worker: Optional[EvalWorker] = None
        self._badcase_worker: Optional[QThread] = None
        self.results: List[SampleEvalResult] = []
        self._last_html_path: str = ""
        self._last_workbook_path: str = ""
        self._last_analytics: Optional[Dict[str, Any]] = None
        self._clip_type_overrides: Dict[str, str] = {}
        self._resolved_clip_types: Dict[str, str] = {}
        self._clip_source_matched: Dict[str, Optional[str]] = {}
        self._clip_has_src_dir: bool = False
        self._ckpt_path: Path = ROOT_DIR / "results" / ".batch_checkpoint.jsonl"
        self._build_ui()
        self._refresh_resume_state()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.page_header = StudioPageHeader(tr("batch.page_title"), tr("batch.page_sub"))
        self.btn_guide = HoverGuideButton("batch")
        self.page_header.add_action(self.btn_guide)
        outer.addWidget(self.page_header)

        self._page_scroll = QScrollArea()
        self._page_scroll.setWidgetResizable(True)
        self._page_scroll.setFrameShape(QFrame.NoFrame)
        self._page_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(self._page_scroll, 1)

        page_host = QWidget()
        lay = QVBoxLayout(page_host)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(12)

        self.folder_list = FolderDropList()
        self.folder_list.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        self.folder_list.changed.connect(self._refresh_clip_type_table)
        lay.addWidget(self.folder_list)

        # Unified Per-Clip Speech / Singing Type Panel (synced across all product folders)
        self.clip_type_card = QFrame()
        self.clip_type_card.setObjectName("Card")
        ct_lay = QVBoxLayout(self.clip_type_card)
        ct_lay.setContentsMargins(14, 10, 14, 10)
        ct_lay.setSpacing(6)

        ct_hdr = QHBoxLayout()
        ct_hdr.setSpacing(6)
        self.lbl_clip_types = QLabel(tr("batch.clip_types_title", total=0, speech=0, singing=0))
        self.lbl_clip_types.setObjectName("SectionTitle")
        self.chk_auto_singing = QCheckBox(tr("batch.chk_auto_singing"))
        self.chk_auto_singing.setChecked(True)
        self.chk_auto_singing.setToolTip(tr("batch.chk_auto_singing_tip"))
        self.chk_auto_singing.toggled.connect(self._refresh_clip_type_table)
        self.btn_sel_singing = QPushButton(tr("batch.btn_sel_singing"))
        self.btn_sel_singing.setObjectName("MiniBtn")
        self.btn_sel_singing.clicked.connect(lambda: self._apply_checked_clip_type("singing"))
        self.btn_sel_speech = QPushButton(tr("batch.btn_sel_speech"))
        self.btn_sel_speech.setObjectName("MiniBtn")
        self.btn_sel_speech.clicked.connect(lambda: self._apply_checked_clip_type("speech"))
        self.btn_all_speech = QPushButton(tr("batch.btn_all_speech"))
        self.btn_all_speech.setObjectName("MiniBtn")
        self.btn_all_speech.clicked.connect(lambda: self._apply_all_clip_type("speech"))
        self.btn_all_singing = QPushButton(tr("batch.btn_all_singing"))
        self.btn_all_singing.setObjectName("MiniBtn")
        self.btn_all_singing.clicked.connect(lambda: self._apply_all_clip_type("singing"))
        ct_hdr.addWidget(self.lbl_clip_types, 1)
        ct_hdr.addWidget(self.chk_auto_singing)
        ct_hdr.addWidget(self.btn_sel_singing)
        ct_hdr.addWidget(self.btn_sel_speech)
        ct_hdr.addWidget(self.btn_all_speech)
        ct_hdr.addWidget(self.btn_all_singing)
        ct_lay.addLayout(ct_hdr)

        self.lbl_clip_empty = QLabel(tr("batch.clip_types_empty"))
        self.lbl_clip_empty.setObjectName("SubHint")
        self.lbl_clip_empty.setWordWrap(True)
        ct_lay.addWidget(self.lbl_clip_empty)

        self.tbl_clip_types = QTableWidget(0, 5)
        self.tbl_clip_types.setProperty("frameless", True)
        self.tbl_clip_types.setHorizontalHeaderLabels(tr("batch.clip_hdrs").split("|"))
        self.tbl_clip_types.verticalHeader().setVisible(False)
        self.tbl_clip_types.verticalHeader().setDefaultSectionSize(32)
        self.tbl_clip_types.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        for ci_c, w_c in ((0, 36), (2, 72), (3, 88), (4, 82)):
            self.tbl_clip_types.horizontalHeader().setSectionResizeMode(ci_c, QHeaderView.Fixed)
            self.tbl_clip_types.setColumnWidth(ci_c, w_c)
        self.tbl_clip_types.setAlternatingRowColors(True)
        self.tbl_clip_types.setMinimumHeight(88)
        self.tbl_clip_types.setMaximumHeight(184)
        self.tbl_clip_types.setVisible(False)
        for _w_ct in (
            self.chk_auto_singing,
            self.btn_sel_singing,
            self.btn_sel_speech,
            self.btn_all_speech,
            self.btn_all_singing,
        ):
            _w_ct.setVisible(False)
        ct_lay.addWidget(self.tbl_clip_types)
        lay.addWidget(self.clip_type_card)

        # Optional Source Dir & Texts TSV
        self.opt_card = QFrame()
        opt_card = self.opt_card
        opt_card.setObjectName("Card")
        ol = QVBoxLayout(opt_card)
        ol.setContentsMargins(14, 12, 14, 12)
        ol.setSpacing(8)

        r1 = QHBoxLayout()
        lbl_src = QLabel(tr("batch.lbl_src_dir"))
        lbl_src.setMinimumWidth(88)
        self.inp_src_dir = QLineEdit()
        self.inp_src_dir.setPlaceholderText(tr("batch.ph_src_dir"))
        self.inp_src_dir.textChanged.connect(self._refresh_clip_type_table)
        btn_s = QPushButton(tr("batch.btn_pick_dir"))
        btn_s.setObjectName("MiniBtn")
        btn_s.clicked.connect(self._pick_src_dir)
        r1.addWidget(lbl_src)
        r1.addWidget(self.inp_src_dir, 1)
        r1.addWidget(btn_s)

        r2 = QHBoxLayout()
        lbl_txt = QLabel(tr("batch.lbl_texts"))
        lbl_txt.setMinimumWidth(88)
        self.inp_texts = QLineEdit()
        self.inp_texts.setPlaceholderText(tr("batch.ph_texts"))
        self.inp_texts.textChanged.connect(self._refresh_clip_type_table)
        btn_t = QPushButton(tr("batch.btn_pick_file"))
        btn_t.setObjectName("MiniBtn")
        btn_t.clicked.connect(self._pick_texts)
        self.inp_hw = QLineEdit()
        self.inp_hw.setPlaceholderText(tr("batch.ph_hw"))
        self.inp_hw.setFixedWidth(180)
        r2.addWidget(lbl_txt)
        r2.addWidget(self.inp_texts, 1)
        r2.addWidget(btn_t)
        r2.addWidget(self.inp_hw)
        lbl_vp = QLabel(tr("batch.voip_lbl"))
        lbl_vp.setObjectName("SubHint")
        lbl_vp.setStyleSheet("font-size:12px;")
        self.cmb_voip = QComboBox()
        self.cmb_voip.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_voip.setMinimumContentsLength(15)
        for v_code, v_key in (
            ("follow_compare", "batch.voip_follow"),
            ("none", "cmp.voip_none"),
            ("discord_32k", "cmp.voip_discord32"),
            ("discord_32k_loss5", "cmp.voip_discord32_loss5"),
            ("discord_64k", "cmp.voip_discord64"),
            ("game_voip_24k", "cmp.voip_game24"),
            ("game_voip_24k_loss10", "cmp.voip_game24_loss10"),
            ("tiktok_live_48k", "cmp.voip_live48"),
        ):
            self.cmb_voip.addItem(tr(v_key), v_code)
        r2.addWidget(lbl_vp)
        r2.addWidget(self.cmb_voip)

        ol.addLayout(r1)
        ol.addLayout(r2)
        lay.addWidget(opt_card)

        act = QHBoxLayout()
        act.setSpacing(10)
        self.btn_run = QPushButton(tr("batch.btn_run"))
        self.btn_run.setObjectName("PrimaryBtn")
        self.btn_run.setFixedHeight(38)
        self.btn_run.clicked.connect(lambda: self.start_batch(resume=False))
        self.btn_resume = QPushButton(tr("batch.btn_resume", done=0, tot=0))
        self.btn_resume.setObjectName("TonalBtn")
        self.btn_resume.setFixedHeight(36)
        self.btn_resume.setVisible(False)
        self.btn_resume.clicked.connect(lambda: self.start_batch(resume=True))
        self.btn_cancel = QPushButton(tr("batch.btn_stop"))
        self.btn_cancel.setObjectName("DangerBtn")
        self.btn_cancel.setFixedHeight(36)
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self.cancel_batch)
        self.btn_export_badcases = QPushButton(tr("batch.btn_badcases"))
        self.btn_export_badcases.setObjectName("TonalBtn")
        self.btn_export_badcases.setFixedHeight(36)
        self.btn_export_badcases.setEnabled(False)
        self.btn_export_badcases.clicked.connect(self._export_badcases)
        self.btn_open_wb = QPushButton(tr("batch.btn_open_wb"))
        self.btn_open_wb.setObjectName("TonalBtn")
        self.btn_open_wb.setFixedHeight(36)
        self.btn_open_wb.setEnabled(False)
        self.btn_open_wb.clicked.connect(self._open_workbook)
        self.btn_open_html = QPushButton(tr("batch.btn_html"))
        self.btn_open_html.setObjectName("TonalBtn")
        self.btn_open_html.setFixedHeight(36)
        self.btn_open_html.setEnabled(False)
        self.btn_open_html.clicked.connect(self._open_html_report)
        self.btn_open = QPushButton(tr("batch.btn_open"))
        self.btn_open.setFixedHeight(36)
        self.btn_open.clicked.connect(self._open_dir)
        act.addWidget(self.btn_run)
        act.addWidget(self.btn_resume)
        act.addWidget(self.btn_cancel)
        act.addStretch(1)
        act.addWidget(self.btn_export_badcases)
        act.addWidget(self.btn_open_wb)
        act.addWidget(self.btn_open_html)
        act.addWidget(self.btn_open)
        lay.addLayout(act)

        self._sep_line = QFrame()
        self._sep_line.setObjectName("Hairline")
        self._sep_line.setFixedHeight(1)
        self.progress = QProgressBar()
        self.progress.setFixedHeight(3)
        self.progress.setVisible(False)
        self.lbl_status = QLabel(tr("batch.status_idle"))
        self.lbl_status.setObjectName("SubHint")
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        lay.addWidget(self._sep_line)
        lay.addWidget(self.progress)
        lay.addWidget(self.lbl_status)

        # Screenshot-4 Merged Soft-SaaS KPI Summary Card (shown once batch results arrive)
        self.batch_kpi_card = QFrame()
        self.batch_kpi_card.setObjectName("MergedKpiCard")
        self.batch_kpi_card.setVisible(False)
        bk_lay = QHBoxLayout(self.batch_kpi_card)
        bk_lay.setContentsMargins(0, 0, 0, 0)
        bk_lay.setSpacing(0)
        self._bk_cells: List[Tuple[QFrame, QLabel, QLabel]] = []
        for idx_k, key_k in enumerate(
            ("batch.kpi_systems", "batch.kpi_top_score", "batch.kpi_top_grade", "batch.kpi_gate_pass")
        ):
            if idx_k > 0:
                div_k = QFrame()
                div_k.setObjectName("TriMetricDivider")
                div_k.setFixedSize(1, 36)
                bk_lay.addWidget(div_k, 0, Qt.AlignVCenter)
            cell = QFrame()
            cell.setObjectName("MergedKpiCellActive" if idx_k == 0 else "MergedKpiCell")
            cl_v = QVBoxLayout(cell)
            cl_v.setContentsMargins(16, 10, 16, 10)
            cl_v.setSpacing(3)
            lk = QLabel(tr(key_k))
            lv = QLabel("-")
            cl_v.addWidget(lk)
            cl_v.addWidget(lv)
            bk_lay.addWidget(cell, 1)
            self._bk_cells.append((cell, lk, lv))
        lay.addWidget(self.batch_kpi_card)

        self.res_tabs = QTabWidget()
        self.res_tabs.setMinimumHeight(230)

        # Tab 1: Leaderboard & Perf (9 non-clipping columns incl. G4 Stab & Gate/Perf)
        tab_lead = QWidget()
        ll = QVBoxLayout(tab_lead)
        ll.setContentsMargins(6, 6, 6, 6)
        self.tbl_sum = QTableWidget(0, 9)
        self.tbl_sum.setHorizontalHeaderLabels(tr("batch.sum_hdrs_v3").split("|"))
        self.tbl_sum.verticalHeader().setVisible(False)
        self.tbl_sum.verticalHeader().setDefaultSectionSize(42)
        self.tbl_sum.setSelectionBehavior(QTableWidget.SelectRows)
        self._apply_sum_table_column_widths(has_mixed_dom=False, has_src_base=False)
        self.tbl_sum.setAlternatingRowColors(True)
        ll.addWidget(self.tbl_sum, 1)
        self.res_tabs.addTab(tab_lead, tr("batch.tab_leader"))

        # Tab 2: Multi-Dimensional Condition x Language x Gender Heatmap
        tab_mat = QWidget()
        ml = QVBoxLayout(tab_mat)
        ml.setContentsMargins(6, 6, 6, 6)
        self.lbl_matrix_hint = QLabel(tr("batch.matrix_empty"))
        self.lbl_matrix_hint.setObjectName("SubHint")
        self.lbl_matrix_hint.setWordWrap(True)
        self.lbl_matrix_hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.tbl_matrix = QTableWidget(0, 2)
        self.tbl_matrix.verticalHeader().setVisible(False)
        self.tbl_matrix.verticalHeader().setDefaultSectionSize(30)
        self.tbl_matrix.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_matrix.setAlternatingRowColors(True)
        ml.addWidget(self.lbl_matrix_hint)
        ml.addWidget(self.tbl_matrix, 1)
        self.res_tabs.addTab(tab_mat, tr("batch.tab_matrix"))

        # Tab 3: Quality x Latency x CPU/GPU Pareto Frontier
        tab_par = QWidget()
        pl = QVBoxLayout(tab_par)
        pl.setContentsMargins(6, 6, 6, 6)
        self.lbl_pareto_hint = QLabel(tr("batch.pareto_hint"))
        self.lbl_pareto_hint.setObjectName("SubHint")
        self.lbl_pareto_hint.setWordWrap(True)
        self.lbl_pareto_hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.pareto_fig = Figure(figsize=(7.5, 3.0), dpi=100, facecolor="none")
        self.pareto_fig.patch.set_alpha(0.0)
        self.pareto_canvas = FigureCanvasQTAgg(self.pareto_fig)
        self.pareto_canvas.setStyleSheet("background: transparent;")
        self.pareto_canvas.setMinimumHeight(180)
        pl.addWidget(self.lbl_pareto_hint)
        pl.addWidget(self.pareto_canvas, 1)
        self.res_tabs.addTab(tab_par, tr("batch.tab_pareto"))

        # Tab 4: Holm-Bonferroni Significance & De-ID / S8 Gate Summary
        tab_sig = QWidget()
        sl = QVBoxLayout(tab_sig)
        sl.setContentsMargins(6, 6, 6, 6)
        sl.setSpacing(6)
        self.lbl_sig_summary = QLabel(tr("batch.sig_empty"))
        self.lbl_sig_summary.setObjectName("SubHint")
        self.lbl_sig_summary.setWordWrap(True)
        self.tbl_sig = QTableWidget(0, 6)
        self.tbl_sig.setHorizontalHeaderLabels(tr("batch.sig_hdrs").split("|"))
        self.tbl_sig.verticalHeader().setVisible(False)
        self.tbl_sig.verticalHeader().setDefaultSectionSize(38)
        self.tbl_sig.setSelectionBehavior(QTableWidget.SelectRows)
        self.tbl_sig.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_sig.horizontalHeader().setSectionResizeMode(1, QHeaderView.Fixed)
        self.tbl_sig.setColumnWidth(1, 56)
        self.tbl_sig.setAlternatingRowColors(True)
        sl.addWidget(self.lbl_sig_summary)
        sl.addWidget(self.tbl_sig, 1)
        self.res_tabs.addTab(tab_sig, tr("batch.tab_sig"))

        # Tab 5: Per-Clip Scores, Relative Retention & 3-Bucket Defect Attribution
        tab_clips = QWidget()
        cl_lay = QVBoxLayout(tab_clips)
        cl_lay.setContentsMargins(6, 6, 6, 6)
        cl_lay.setSpacing(6)
        self.lbl_clips_hint = QLabel(tr("batch.clips_empty"))
        self.lbl_clips_hint.setObjectName("SubHint")
        self.lbl_clips_hint.setWordWrap(True)
        self.tbl_clips = QTableWidget(0, 9)
        self.tbl_clips.setHorizontalHeaderLabels(tr("batch.clips_hdrs").split("|"))
        self.tbl_clips.verticalHeader().setVisible(False)
        self.tbl_clips.verticalHeader().setDefaultSectionSize(36)
        self.tbl_clips.setSelectionBehavior(QTableWidget.SelectRows)
        self.tbl_clips.setAlternatingRowColors(True)
        self.tbl_clips.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for ci_cl, w_cl in ((0, 128), (2, 54), (3, 56), (4, 58), (5, 142)):
            self.tbl_clips.horizontalHeader().setSectionResizeMode(ci_cl, QHeaderView.Fixed)
            self.tbl_clips.setColumnWidth(ci_cl, w_cl)
        cl_lay.addWidget(self.lbl_clips_hint)
        cl_lay.addWidget(self.tbl_clips, 1)
        self.res_tabs.addTab(tab_clips, tr("batch.tab_clips"))

        lay.addWidget(self.res_tabs, 1)
        self._page_scroll.setWidget(page_host)

    def _pick_src_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("batch.dlg_src_dir"))
        if d:
            self.inp_src_dir.setText(d)

    def _pick_texts(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, tr("batch.dlg_texts"), "", tr("batch.texts_filter"))
        if f:
            self.inp_texts.setText(f)

    def _load_text_and_type_maps(self, path: str) -> Tuple[Dict[str, str], Dict[str, str]]:
        p = Path(path)
        if not p.is_file():
            return {}, {}
        sep = "\t" if p.suffix.lower() == ".tsv" else ","
        try:
            df = pd.read_csv(p, sep=sep, header=None)
        except Exception:
            return {}, {}
        txt_m: Dict[str, str] = {}
        type_m: Dict[str, str] = {}
        for _, row in df.iterrows():
            if len(row) >= 1 and pd.notna(row[0]):
                k = str(row[0]).strip().replace("\\", "/")
                if not k:
                    continue
                if len(row) >= 2 and pd.notna(row[1]):
                    v = str(row[1]).strip()
                    if v:
                        txt_m[k] = v
                        txt_m[Path(k).name] = v
                        txt_m[Path(k).stem] = v
                if len(row) >= 3 and pd.notna(row[2]):
                    raw_ct = str(row[2]).strip()
                    if raw_ct:
                        ct = normalize_content_type(raw_ct, default="speech")
                        type_m[k] = ct
                        type_m[Path(k).name] = ct
                        type_m[Path(k).stem] = ct
        return txt_m, type_m

    def _load_text_map(self, path: str) -> Dict[str, str]:
        txt_m, _ = self._load_text_and_type_maps(path)
        return txt_m

    def _resolve_clip_type_with_source(
        self,
        rel: str,
        tsv_types: Optional[Dict[str, str]] = None,
    ) -> Tuple[str, str]:
        if rel in self._clip_type_overrides:
            return self._clip_type_overrides[rel], "manual"
        if tsv_types:
            p_rel = Path(rel)
            explicit = tsv_types.get(rel) or tsv_types.get(p_rel.name) or tsv_types.get(p_rel.stem)
            if explicit:
                return normalize_content_type(explicit, default="speech"), "tsv"
        auto_on = bool(self.chk_auto_singing.isChecked()) if hasattr(self, "chk_auto_singing") else True
        inferred = infer_sample_content_type(rel, auto_detect=auto_on)
        if inferred == "singing":
            return "singing", "auto"
        return "speech", "default"

    @staticmethod
    def _build_source_index(src_dir: str) -> Tuple[Dict[str, Any], List[Tuple[str, str]]]:
        """Build directory-aware unique source lookup index (same relative dir first, ambiguity-safe cross-dir)."""
        src_map: Dict[str, Any] = {}
        stem_entries: Dict[str, str] = {}
        by_rel: Dict[str, Tuple[str, str]] = {}
        by_dir_name: Dict[Tuple[str, str], List[Tuple[str, str]]] = {}
        by_dir_stem: Dict[Tuple[str, str], List[Tuple[str, str]]] = {}
        by_global_name: Dict[str, List[Tuple[str, str]]] = {}
        by_global_stem: Dict[str, List[Tuple[str, str]]] = {}

        sd = (src_dir or "").strip()
        if sd and Path(sd).is_dir():
            sd_root = Path(sd).resolve()
            for f in sorted(sd_root.rglob("*")):
                if f.is_file() and f.suffix.lower() in AUDIO_EXTS:
                    rel = str(f.relative_to(sd_root)).replace("\\", "/")
                    rel_low = rel.lower()
                    parent_raw = str(Path(rel).parent).replace("\\", "/")
                    parent_low = "" if parent_raw in (".", "") else parent_raw.lower()
                    fname_low = f.name.lower()
                    stem_low = f.stem.strip().lower()
                    res_p = str(f.resolve())
                    rec = (res_p, rel)

                    src_map[rel] = res_p
                    by_rel[rel_low] = rec
                    by_dir_name.setdefault((parent_low, fname_low), []).append(rec)
                    by_global_name.setdefault(fname_low, []).append(rec)
                    if stem_low:
                        by_dir_stem.setdefault((parent_low, stem_low), []).append(rec)
                        by_global_stem.setdefault(stem_low, []).append(rec)
                        stem_entries.setdefault(stem_low, res_p)

        by_dir_stems_desc: Dict[str, List[Tuple[str, List[Tuple[str, str]]]]] = {}
        for (p_dir, s_low), recs in by_dir_stem.items():
            by_dir_stems_desc.setdefault(p_dir, []).append((s_low, recs))
        for p_dir in by_dir_stems_desc:
            by_dir_stems_desc[p_dir].sort(key=lambda kv: len(kv[0]), reverse=True)
        global_stems_desc = sorted(by_global_stem.items(), key=lambda kv: len(kv[0]), reverse=True)

        if by_rel:
            src_map["__dir_index__"] = {
                "by_rel": by_rel,
                "by_dir_name": by_dir_name,
                "by_dir_stem": by_dir_stem,
                "by_dir_stems_desc": by_dir_stems_desc,
                "by_global_name": by_global_name,
                "by_global_stem": by_global_stem,
                "global_stems_desc": global_stems_desc,
            }
        stems_desc = sorted(stem_entries.items(), key=lambda kv: len(kv[0]), reverse=True)
        return src_map, stems_desc

    @staticmethod
    def _stem_token_matches(vc_low: str, s_low: str) -> bool:
        if len(s_low) < 2:
            return False
        seps = {"_", "-", " ", "/", ".", "(", "[", "（", "【"}
        if vc_low == s_low:
            return True
        if vc_low.endswith(s_low):
            prev_ch = vc_low[len(vc_low) - len(s_low) - 1]
            if prev_ch in seps:
                return True
        idx = vc_low.find(s_low)
        if idx >= 0:
            left_ok = (idx == 0) or (vc_low[idx - 1] in seps)
            end_i = idx + len(s_low)
            right_ok = (end_i == len(vc_low)) or (vc_low[end_i] in seps)
            if left_ok and right_ok:
                return True
        return False

    @classmethod
    def _match_source_detailed(
        cls,
        rel: str,
        fname: str,
        fstem: str,
        src_map: Dict[str, Any],
        stems_desc: List[Tuple[str, str]],
    ) -> Tuple[Optional[str], Optional[str], bool]:
        """Match VC clip to source: same relative dir first -> unique cross-dir -> ambiguous=(None, None, True)."""
        idx = src_map.get("__dir_index__") if isinstance(src_map, dict) else None
        if not isinstance(idx, dict):
            # Legacy fallback when callers pass a bare dict
            direct = src_map.get(rel) or src_map.get(fname) or src_map.get(fstem) if isinstance(src_map, dict) else None
            if direct:
                return str(direct), str(rel).replace("\\", "/"), False
            vc_low = (fstem or "").strip().lower()
            for s_low, s_path in stems_desc or []:
                if cls._stem_token_matches(vc_low, s_low):
                    return s_path, s_low, False
            return None, None, False

        rel_norm = str(rel or "").replace("\\", "/")
        rel_low = rel_norm.lower()
        parent_raw = str(Path(rel_norm).parent).replace("\\", "/")
        parent_low = "" if parent_raw in (".", "") else parent_raw.lower()
        fname_low = str(fname or "").lower()
        vc_low = (fstem or "").strip().lower()

        # 1. Exact relative path match
        exact_rel = idx["by_rel"].get(rel_low)
        if exact_rel is not None:
            return exact_rel[0], exact_rel[1], False

        # 2. Same relative parent directory (exact filename -> exact stem -> boundary-delimited token)
        same_dir_name = idx["by_dir_name"].get((parent_low, fname_low)) or []
        if len(same_dir_name) == 1:
            return same_dir_name[0][0], same_dir_name[0][1], False
        if len(same_dir_name) > 1:
            return None, None, True

        if vc_low:
            same_dir_stem = idx["by_dir_stem"].get((parent_low, vc_low)) or []
            if len(same_dir_stem) == 1:
                return same_dir_stem[0][0], same_dir_stem[0][1], False
            if len(same_dir_stem) > 1:
                return None, None, True

            for s_low, recs in idx["by_dir_stems_desc"].get(parent_low, []):
                if cls._stem_token_matches(vc_low, s_low):
                    uniq = list(dict.fromkeys(recs))
                    if len(uniq) == 1:
                        return uniq[0][0], uniq[0][1], False
                    return None, None, True

        # 3. Cross-directory match ONLY when globally unambiguous
        glob_name = idx["by_global_name"].get(fname_low) or []
        if len(glob_name) == 1:
            return glob_name[0][0], glob_name[0][1], False
        if len(glob_name) > 1:
            return None, None, True

        if vc_low:
            glob_stem = idx["by_global_stem"].get(vc_low) or []
            if len(glob_stem) == 1:
                return glob_stem[0][0], glob_stem[0][1], False
            if len(glob_stem) > 1:
                return None, None, True

            matched_cands: List[Tuple[str, str]] = []
            best_len: Optional[int] = None
            for s_low, recs in idx["global_stems_desc"]:
                if best_len is not None and len(s_low) < best_len:
                    break
                if cls._stem_token_matches(vc_low, s_low):
                    best_len = len(s_low)
                    matched_cands.extend(recs)
            uniq_cands = list(dict.fromkeys(matched_cands))
            if len(uniq_cands) == 1:
                return uniq_cands[0][0], uniq_cands[0][1], False
            if len(uniq_cands) > 1:
                return None, None, True

        return None, None, False

    @classmethod
    def _match_source_path(
        cls,
        rel: str,
        fname: str,
        fstem: str,
        src_map: Dict[str, Any],
        stems_desc: List[Tuple[str, str]],
    ) -> Optional[str]:
        """Match VC clip to its source file via same relative directory first, then unique cross-dir match."""
        matched_path, _src_rel, _ambig = cls._match_source_detailed(rel, fname, fstem, src_map, stems_desc)
        return matched_path

    def _refresh_clip_type_table(self, *_args) -> None:
        if not hasattr(self, "tbl_clip_types"):
            return
        systems = self.folder_list.get_systems()
        clip_sys_counts: Dict[str, int] = {}
        for _sys_name, folder in systems:
            f_root = Path(folder).resolve()
            if not f_root.is_dir():
                continue
            seen_in_sys = set()
            for f in sorted(f_root.rglob("*")):
                if f.is_file() and f.suffix.lower() in AUDIO_EXTS:
                    rel = str(f.relative_to(f_root)).replace("\\", "/")
                    if rel not in seen_in_sys:
                        seen_in_sys.add(rel)
                        clip_sys_counts[rel] = clip_sys_counts.get(rel, 0) + 1

        txt_path = self.inp_texts.text().strip() if hasattr(self, "inp_texts") else ""
        _, tsv_types = self._load_text_and_type_maps(txt_path) if txt_path else ({}, {})
        src_dir_str = self.inp_src_dir.text().strip() if hasattr(self, "inp_src_dir") else ""
        src_map, stems_desc = self._build_source_index(src_dir_str)
        has_src_dir = bool(src_map)

        rels = sorted(clip_sys_counts.keys())
        self._resolved_clip_types.clear()
        self._clip_source_matched.clear()
        self._clip_has_src_dir = has_src_dir
        self.tbl_clip_types.blockSignals(True)
        self.tbl_clip_types.setRowCount(len(rels))
        n_sp = 0
        n_sg = 0
        n_paired_src = 0
        src_label_map = {
            "default": tr("batch.src_default"),
            "auto": tr("batch.src_auto"),
            "tsv": tr("batch.src_tsv"),
            "manual": tr("batch.src_manual"),
        }
        tot_sys = max(1, len(systems))
        for r_idx, rel in enumerate(rels):
            ct, src_k = self._resolve_clip_type_with_source(rel, tsv_types=tsv_types)
            self._resolved_clip_types[rel] = ct
            if ct == "singing":
                n_sg += 1
            else:
                n_sp += 1
            p_rel = Path(rel)
            matched_src = self._match_source_path(rel, p_rel.name, p_rel.stem, src_map, stems_desc) if has_src_dir else None
            self._clip_source_matched[rel] = matched_src
            if matched_src:
                n_paired_src += 1

            chk_it = QTableWidgetItem("")
            chk_it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable)
            chk_it.setCheckState(Qt.Unchecked)
            chk_it.setData(Qt.UserRole, rel)
            self.tbl_clip_types.setItem(r_idx, 0, chk_it)

            rel_it = QTableWidgetItem(rel)
            rel_it.setFlags(rel_it.flags() & ~Qt.ItemIsEditable)
            rel_it.setToolTip(
                f"{rel}\n{tr('batch.tip_paired_src', name=Path(matched_src).name)}" if matched_src else rel
            )
            self.tbl_clip_types.setItem(r_idx, 1, rel_it)

            cnt_it = QTableWidgetItem(f"{clip_sys_counts[rel]}/{tot_sys}")
            cnt_it.setFlags(cnt_it.flags() & ~Qt.ItemIsEditable)
            cnt_it.setTextAlignment(Qt.AlignCenter)
            self.tbl_clip_types.setItem(r_idx, 2, cnt_it)

            cmb = QComboBox()
            cmb.addItem(tr("drop.type_speech"), "speech")
            cmb.addItem(tr("drop.type_singing"), "singing")
            cmb.setCurrentIndex(1 if ct == "singing" else 0)
            cmb.setStyleSheet("padding: 1px 6px; font-size: 12px;")
            cmb.currentIndexChanged.connect(lambda _i=0, key=rel, c=cmb: self._on_clip_row_type_changed(key, c))
            self.tbl_clip_types.setCellWidget(r_idx, 3, cmb)

            src_txt = src_label_map.get(src_k, src_k)
            if has_src_dir:
                src_txt = f"{src_txt} · ✓" if matched_src else f"{src_txt} · ✗"
            src_it = QTableWidgetItem(src_txt)
            src_it.setFlags(src_it.flags() & ~Qt.ItemIsEditable)
            src_it.setTextAlignment(Qt.AlignCenter)
            if matched_src:
                src_it.setToolTip(str(matched_src))
            self.tbl_clip_types.setItem(r_idx, 4, src_it)

        self.tbl_clip_types.blockSignals(False)
        hdr_title = tr("batch.clip_types_title", total=len(rels), speech=n_sp, singing=n_sg)
        if has_src_dir and rels:
            hdr_title += tr("batch.paired_src_suffix", paired=n_paired_src, total=len(rels))
        self.lbl_clip_types.setText(hdr_title)
        has_rows = len(rels) > 0
        self.tbl_clip_types.setVisible(has_rows)
        self.lbl_clip_empty.setVisible(not has_rows)
        for _w_ct in (
            self.chk_auto_singing,
            self.btn_sel_singing,
            self.btn_sel_speech,
            self.btn_all_speech,
            self.btn_all_singing,
        ):
            _w_ct.setVisible(has_rows)

    def _on_clip_row_type_changed(self, rel: str, cmb: QComboBox) -> None:
        ct = normalize_content_type(cmb.currentData(), default="speech")
        self._clip_type_overrides[rel] = ct
        self._resolved_clip_types[rel] = ct
        matched_src = self._clip_source_matched.get(rel)
        for r in range(self.tbl_clip_types.rowCount()):
            it0 = self.tbl_clip_types.item(r, 0)
            if it0 and it0.data(Qt.UserRole) == rel:
                src_it = self.tbl_clip_types.item(r, 4)
                if src_it:
                    src_txt = tr("batch.src_manual")
                    if self._clip_has_src_dir:
                        src_txt = f"{src_txt} · ✓" if matched_src else f"{src_txt} · ✗"
                    src_it.setText(src_txt)
                break
        n_sg = sum(1 for v in self._resolved_clip_types.values() if v == "singing")
        n_tot = len(self._resolved_clip_types)
        hdr_title = tr("batch.clip_types_title", total=n_tot, speech=n_tot - n_sg, singing=n_sg)
        if self._clip_has_src_dir and n_tot > 0:
            n_paired = sum(1 for k in self._resolved_clip_types if self._clip_source_matched.get(k))
            hdr_title += tr("batch.paired_src_suffix", paired=n_paired, total=n_tot)
        self.lbl_clip_types.setText(hdr_title)

    def _apply_checked_clip_type(self, content_type: str) -> None:
        ct = normalize_content_type(content_type, default="speech")
        changed = False
        for r in range(self.tbl_clip_types.rowCount()):
            it0 = self.tbl_clip_types.item(r, 0)
            if it0 and it0.checkState() == Qt.Checked:
                rel = str(it0.data(Qt.UserRole) or "")
                if rel:
                    self._clip_type_overrides[rel] = ct
                    changed = True
        if changed:
            self._refresh_clip_type_table()

    def _apply_all_clip_type(self, content_type: str) -> None:
        ct = normalize_content_type(content_type, default="speech")
        for r in range(self.tbl_clip_types.rowCount()):
            it0 = self.tbl_clip_types.item(r, 0)
            if it0:
                rel = str(it0.data(Qt.UserRole) or "")
                if rel:
                    self._clip_type_overrides[rel] = ct
        self._refresh_clip_type_table()

    def set_clip_type(self, rel: str, content_type: str) -> None:
        """Programmatically set a clip's speech/singing type across all systems."""
        self._clip_type_overrides[str(rel).replace("\\", "/")] = normalize_content_type(content_type, default="speech")
        self._refresh_clip_type_table()

    def get_clip_types(self) -> Dict[str, str]:
        return dict(self._resolved_clip_types)

    def _apply_sum_table_column_widths(
        self,
        has_mixed_dom: bool = False,
        has_src_base: bool = False,
    ) -> Tuple[Optional[int], int]:
        """Single source of truth for Batch leaderboard dynamic column widths (prevents truncation)."""
        hdr = self.tbl_sum.horizontalHeader()
        col_cnt = self.tbl_sum.columnCount()
        hdr.setMinimumSectionSize(48)
        for ci in range(col_cnt):
            hdr.setSectionResizeMode(ci, QHeaderView.Fixed)
        if col_cnt > 1:
            hdr.setSectionResizeMode(1, QHeaderView.Stretch)  # Product / Version stretches cleanly
        # Generous non-clipping widths so 3-decimal scores & PASS never truncate to "..."
        col_widths: Dict[int, int] = {0: 68, 2: 58, 3: 70, 4: 70, 5: 70, 6: 70}
        cur_c = 7
        if has_mixed_dom:
            col_widths[cur_c] = 74
            col_widths[cur_c + 1] = 74
            cur_c += 2
        col_widths[cur_c] = 84  # Total
        cur_c += 1
        rel_col_idx: Optional[int] = None
        if has_src_base:
            rel_col_idx = cur_c
            col_widths[cur_c] = 148
            cur_c += 1
        gate_col_idx = cur_c
        col_widths[gate_col_idx] = 108
        for ci_f, w_f in col_widths.items():
            if 0 <= ci_f < col_cnt:
                self.tbl_sum.setColumnWidth(ci_f, w_f)
        return rel_col_idx, gate_col_idx

    def _refresh_resume_state(self) -> None:
        if not self._ckpt_path.is_file():
            self.btn_resume.setVisible(False)
            return
        store = BatchCheckpointStore(self._ckpt_path)
        ok_n = len(store.get_completed_results())
        err_n = len(store.get_errors())
        if ok_n or err_n:
            tot_n = ok_n + err_n
            self.btn_resume.setText(tr("batch.btn_resume", done=ok_n, tot=tot_n))
            self.btn_resume.setVisible(True)
            if not self.results:
                self.lbl_status.setText(tr("batch.status_resume", done=ok_n, pending=err_n or "?"))
        else:
            self.btn_resume.setVisible(False)

    @staticmethod
    def _worker_running(worker: Optional[QThread]) -> bool:
        if worker is None:
            return False
        try:
            return bool(worker.isRunning())
        except RuntimeError:
            return False

    def _delete_finished_worker(self, w: QThread) -> None:
        try:
            if w.isRunning():
                if not w.wait(250):
                    QTimer.singleShot(50, self, lambda _w=w: self._delete_finished_worker(_w))
                    return
            w.deleteLater()
        except RuntimeError:
            pass

    def _on_worker_finished(self) -> None:
        w = self.sender()
        if not isinstance(w, QThread):
            return
        if self.worker is w:
            self.worker = None
        if self._badcase_worker is w:
            self._badcase_worker = None
        self._delete_finished_worker(w)

    def _bind_worker(self, worker: EvalWorker) -> None:
        prev = self.worker
        if prev is not None and prev is not worker and not self._worker_running(prev):
            try:
                prev.deleteLater()
            except RuntimeError:
                pass
        self.worker = worker
        worker.finished.connect(self._on_worker_finished)

    def _on_worker_progress(self, pct: int, msg: str) -> None:
        self.progress.setValue(pct)
        self.lbl_status.setText(msg)

    def _on_worker_summary(self, summary: dict) -> None:
        self._last_batch_summary = dict(summary)

    def start_batch(self, resume: bool = False) -> None:
        if self._worker_running(self.worker):
            return
        systems = self.folder_list.get_systems()
        if not systems:
            QMessageBox.warning(self, tr("cmp.msg_warn_title"), tr("batch.msg_need_dir"))
            return

        src_map, stems_desc = self._build_source_index(self.inp_src_dir.text().strip())

        txt_path = self.inp_texts.text().strip()
        txt_map, tsv_types = self._load_text_and_type_maps(txt_path) if txt_path else ({}, {})
        hw = self.inp_hw.text().strip() or None

        items: List[Dict[str, Any]] = []
        ambiguous_count = 0
        for sys_name, folder in systems:
            f_root = Path(folder).resolve()
            for f in sorted(f_root.rglob("*")):
                if f.is_file() and f.suffix.lower() in AUDIO_EXTS:
                    rel = str(f.relative_to(f_root)).replace("\\", "/")
                    item_ct = self._resolved_clip_types.get(rel)
                    if not item_ct:
                        item_ct, _ = self._resolve_clip_type_with_source(rel, tsv_types=tsv_types)
                    matched_src, matched_rel, is_ambig = self._match_source_detailed(
                        rel, f.name, f.stem, src_map, stems_desc
                    )
                    if is_ambig:
                        ambiguous_count += 1
                    items.append(
                        {
                            "path": str(f.resolve()),
                            "name": f"{sys_name}/{rel}",
                            "group": sys_name,
                            "ref_text": txt_map.get(rel) or txt_map.get(f.name) or txt_map.get(f.stem),
                            "hotwords": hw,
                            "source_path": matched_src,
                            "source_rel_path": matched_rel,
                            "source_match_ambiguous": is_ambig,
                            "target_path": None,
                            "is_source": False,
                            "content_type": item_ct,
                        }
                    )
        if ambiguous_count > 0:
            self.lbl_status.setText(tr("batch.src_ambiguous_warn", n=ambiguous_count))

        if not items:
            QMessageBox.warning(self, tr("cmp.msg_warn_title"), tr("batch.msg_no_audio"))
            return

        lang = self.get_language_fn()
        has_singing = any(it.get("content_type") == "singing" for it in items)
        has_speech = any(it.get("content_type") != "singing" for it in items)
        ctype = "mixed" if (has_singing and has_speech) else ("singing" if has_singing else "speech")
        raw_voip = str(self.cmb_voip.currentData() or "follow_compare")
        voip_p = str(self.get_voip_profile_fn() or "none") if raw_voip == "follow_compare" else raw_voip
        run_cfg = copy.deepcopy(self.cfg)
        run_cfg["weights"] = self.get_weights_fn()
        run_cfg["singing_weights"] = self.get_singing_weights_fn()
        run_cfg.setdefault("runtime", {})["language"] = lang
        run_cfg.setdefault("runtime", {})["content_type"] = ctype
        run_cfg.setdefault("runtime", {})["voip_profile"] = voip_p
        run_cfg.setdefault("runtime", {})["whisper_model"] = self.get_whisper_model_fn()
        run_cfg.setdefault("runtime", {})["voicejudge_mode"] = self.get_voicejudge_mode_fn()
        self._last_batch_runtime = dict(run_cfg["runtime"])
        self._last_batch_summary = {}
        self.btn_run.setEnabled(False)
        self.btn_resume.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self.btn_export_badcases.setEnabled(False)
        self.btn_open_wb.setEnabled(False)
        self.btn_open_html.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setValue(2)
        self.lbl_status.setText(tr("batch.status_running", n=len(items), lang=lang))

        worker = EvalWorker(
            run_cfg,
            items,
            selected_engines=self.get_engines_fn(),
            include_source_baseline=False,
            language=lang,
            parent=self,
            checkpoint_path=str(self._ckpt_path),
            resume=bool(resume),
            retry_failed=True,
        )
        self._bind_worker(worker)
        worker.progress.connect(self._on_worker_progress)
        worker.finished_summary.connect(self._on_worker_summary)
        worker.finished_ok.connect(self._on_done)
        worker.failed.connect(self._on_err)
        worker.start()

    def cancel_batch(self) -> None:
        if self._worker_running(self.worker) and self.worker is not None:
            self.worker.request_cancel()

    def _on_done(self, results: List[SampleEvalResult]) -> None:
        self.results = results
        self.btn_run.setEnabled(True)
        self.btn_resume.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.btn_export_badcases.setEnabled(bool(results))
        self.progress.setValue(100)
        self.progress.setVisible(False)

        run_cfg = copy.deepcopy(self.cfg)
        run_cfg["weights"] = self.get_weights_fn()
        run_cfg["singing_weights"] = self.get_singing_weights_fn()
        if getattr(self, "_last_batch_runtime", None):
            run_cfg.setdefault("runtime", {}).update(self._last_batch_runtime)
        else:
            raw_voip = str(self.cmb_voip.currentData() or "follow_compare")
            run_cfg.setdefault("runtime", {})["voip_profile"] = (
                str(self.get_voip_profile_fn() or "none") if raw_voip == "follow_compare" else raw_voip
            )
            run_cfg["runtime"]["language"] = self.get_language_fn()
            run_cfg["runtime"]["content_type"] = self.get_content_type_fn()
            run_cfg["runtime"]["whisper_model"] = self.get_whisper_model_fn()
            run_cfg["runtime"]["voicejudge_mode"] = self.get_voicejudge_mode_fn()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        sys_dirs = {name: folder for name, folder in self.folder_list.get_systems()}
        analytics = build_batch_analytics(results, system_dirs=sys_dirs)
        self._last_analytics = analytics

        out = export_artifacts(
            results,
            run_cfg,
            str(ROOT_DIR / "results"),
            prefix=f"batch_report_{stamp}",
            batch_analytics=analytics,
        )
        an_out = export_batch_analytics_files(
            analytics, ROOT_DIR / "results", prefix=f"batch_report_{stamp}", results=results
        )
        self._last_html_path = out.get("html", "")
        self._last_workbook_path = an_out.get("workbook_xlsx", "")
        self.btn_open_html.setEnabled(bool(self._last_html_path))
        self.btn_open_wb.setEnabled(bool(self._last_workbook_path))

        summary_rows = analytics.get("system_summary", [])
        pd.DataFrame(summary_rows).to_csv(
            str(ROOT_DIR / "results" / tr("batch.csv_summary_filename", stamp=stamp)),
            index=False,
            encoding="utf-8-sig",
        )

        has_mixed_dom = bool(analytics.get("has_mixed_domains"))
        has_src_base = bool(analytics.get("has_source_baseline"))
        base_hdrs = tr("batch.sum_hdrs_mixed").split("|") if has_mixed_dom else tr("batch.sum_hdrs_v3").split("|")
        # Build non-clipping header layout: insert "vs Source" right after Total when paired sources exist
        if has_src_base:
            sum_hdrs = base_hdrs[:-1] + [tr("batch.col_vs_src"), base_hdrs[-1]]
        else:
            sum_hdrs = list(base_hdrs)

        self.tbl_sum.setColumnCount(len(sum_hdrs))
        self.tbl_sum.setHorizontalHeaderLabels(sum_hdrs)
        rel_col_idx, gate_col_idx = self._apply_sum_table_column_widths(
            has_mixed_dom=has_mixed_dom,
            has_src_base=has_src_base,
        )

        tok = get_theme_tokens(get_current_theme())
        self.tbl_sum.setRowCount(len(summary_rows))
        for i, row in enumerate(summary_rows):
            lat_s = (
                f"{row['avg_latency_ms']:.1f}ms"
                + (f" ({row['cpu_avg_pct']:.0f}%)" if row.get("cpu_avg_pct") is not None else "")
                + (" ★" if row.get("is_pareto") else "")
                if row.get("avg_latency_ms") is not None
                else "-"
            )
            g1c = int(row.get("deid_g1_count") or 0)
            g2c = int(row.get("deid_g2_count") or 0)
            gate_bits: List[str] = []
            if g1c or g2c:
                gate_bits.append(f"G1:{g1c}/G2:{g2c}")
            if row.get("s8_hallucination_pct") is not None:
                gate_bits.append(f"S8:{float(row['s8_hallucination_pct']):.1f}%")
            if lat_s != "-":
                gate_bits.append(lat_s)
            gate_perf_str = " · ".join(gate_bits) if gate_bits else "PASS"

            vals = [
                tr("batch.rank_fmt", n=row["rank"]) if row.get("rank") is not None else "—",
                str(row["system"]),
                str(int(row["count"])),
                f"{row['dim_naturalness']:.2f}" if row.get("dim_naturalness") is not None else "-",
                f"{row['dim_acoustic']:.2f}" if row.get("dim_acoustic") is not None else "-",
                f"{row['dim_intelligibility']:.2f}" if row.get("dim_intelligibility") is not None else "-",
                f"{row['dim_stability']:.2f}" if row.get("dim_stability") is not None else "-",
            ]
            if has_mixed_dom:
                vals.extend([
                    f"{row['speech_mean_score']:.3f}" if row.get("speech_mean_score") is not None else "-",
                    f"{row['singing_mean_score']:.3f}" if row.get("singing_mean_score") is not None else "-",
                ])
            vals.append(f"{row['total_score']:.3f}" if row.get("total_score") is not None else "N/A")
            if has_src_base:
                if row.get("avg_retention_pct") is not None and row.get("rel_tier"):
                    t_lbl = tr(f"rel.tier_{row['rel_tier']}")
                    vals.append(f"{t_lbl} {float(row['avg_retention_pct']):.0f}% ({float(row['avg_delta_vs_source']):+.2f})")
                else:
                    vals.append("-")
            vals.append(gate_perf_str)
            for c, txt in enumerate(vals):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                it.setTextAlignment(Qt.AlignCenter if c != 1 else (Qt.AlignVCenter | Qt.AlignLeft))
                if rel_col_idx is not None and c == rel_col_idx and row.get("rel_tier"):
                    rc_k = str(row.get("rel_color") or "accent")
                    it.setForeground(QColor(tok.get(rc_k, tok["accent"])))
                    f_rel = it.font()
                    f_rel.setBold(True)
                    it.setFont(f_rel)
                    it.setToolTip(
                        tr(
                            "batch.sys_rel_tip",
                            src=float(row.get("avg_source_score") or 0.0),
                            ret=float(row.get("avg_retention_pct") or 0.0),
                            delta=float(row.get("avg_delta_vs_source") or 0.0),
                            m_cnt=int(row.get("model_issue_count") or 0),
                            s_cnt=int(row.get("source_inherited_count") or 0),
                        )
                    )
                elif c == gate_col_idx and (g2c > 0 or row.get("s8_pass_clean") is False):
                    it.setForeground(QColor("#C5221F"))
                elif c == gate_col_idx and g1c > 0:
                    it.setForeground(QColor("#B06000"))
                self.tbl_sum.setItem(i, c, it)

        self._populate_matrix_tab(analytics)
        self._render_pareto_tab(analytics)
        self._populate_sig_tab(analytics)
        self._populate_clip_details_tab(results)
        self._update_batch_kpi_card(analytics)
        self._refresh_resume_state()
        b_sum = getattr(self, "_last_batch_summary", {}) or {}
        err_n = int(b_sum.get("error_count") or 0)
        if err_n > 0:
            self.lbl_status.setText(tr("batch.status_done_err", ok=len(results), err=err_n))
        else:
            self.lbl_status.setText(tr("batch.status_done"))
        self.results_updated.emit(results)

    def _populate_sig_tab(self, analytics: dict) -> None:
        pw_sig = analytics.get("pairwise_significance") or []
        s8_sum = analytics.get("noise_hallucination_summary") or []
        sys_sum = analytics.get("system_summary") or []

        gate_notes: List[str] = []
        for s in sys_sum:
            g1c = int(s.get("deid_g1_count") or 0)
            g2c = int(s.get("deid_g2_count") or 0)
            if g1c or g2c:
                gate_notes.append(f"{s['system']}: De-ID {g1c} G1 / {g2c} G2")
        for r8 in s8_sum:
            st_lbl = "PASS" if r8.get("pass_clean") else "TRIGGERED"
            gate_notes.append(
                f"{r8['system']} S8: {r8['avg_hallucination_voiced_pct']:.1f}% ({st_lbl})"
            )

        if gate_notes or pw_sig:
            self.lbl_sig_summary.setText(" | ".join(gate_notes) if gate_notes else tr("batch.sig_empty"))
        else:
            self.lbl_sig_summary.setText(tr("batch.sig_empty"))

        tok = get_theme_tokens(get_current_theme())
        self.tbl_sig.setRowCount(len(pw_sig))
        for ri, ps in enumerate(pw_sig):
            p_adj = float(ps.get("wilcoxon_p_adj", ps.get("wilcoxon_p", 1.0)))
            if ps.get("practical_significant"):
                verd = tr("batch.sig_yes_prac")
                v_col = QColor(tok["emerald"])
            elif ps.get("significant_p05"):
                verd = tr("batch.sig_yes")
                v_col = QColor(tok["accent"])
            elif ps.get("underpowered_n_lt_6"):
                verd = tr("batch.sig_low_power")
                v_col = QColor(tok["gold"])
            else:
                verd = tr("batch.sig_no")
                v_col = QColor(tok["ink_sub"])
            row_vals = [
                f"{ps['sys_a']} vs {ps['sys_b']}",
                str(int(ps.get("n_paired") or 0)),
                f"{float(ps.get('mean_diff') or 0.0):+.4f}",
                f"[{float(ps.get('ci95_low') or 0.0):+.3f}, {float(ps.get('ci95_high') or 0.0):+.3f}]",
                f"{p_adj:.4f}",
                verd,
            ]
            for ci, txt in enumerate(row_vals):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                it.setTextAlignment(Qt.AlignCenter if ci > 0 else (Qt.AlignVCenter | Qt.AlignLeft))
                if ci == 5:
                    it.setForeground(v_col)
                self.tbl_sig.setItem(ri, ci, it)

    def _populate_matrix_tab(self, analytics: dict) -> None:
        sys_names = [s["system"] for s in analytics.get("system_summary", [])]
        rows: List[Tuple[str, Dict[str, float]]] = []
        if analytics.get("has_mixed_domains"):
            for dom, mp in (analytics.get("domain_matrix") or {}).items():
                dom_lbl = tr("cmp.type_badge_singing") if dom == "singing" else tr("cmp.type_badge_speech")
                rows.append((f"Domain:{dom_lbl}", mp))
        for cond, mp in (analytics.get("condition_matrix") or {}).items():
            if cond != "Other" or len(analytics.get("condition_matrix", {})) == 1:
                rows.append((f"Cond:{cond}", mp))
        for lng, mp in (analytics.get("language_matrix") or {}).items():
            if lng != "unknown":
                rows.append((f"Lang:{lng}", mp))
        for gen, mp in (analytics.get("gender_matrix") or {}).items():
            if gen != "U":
                rows.append((f"{tr('batch.slice_sex')}:{gen}", mp))

        self.tbl_matrix.setColumnCount(1 + len(sys_names))
        self.tbl_matrix.setHorizontalHeaderLabels([tr("batch.col_slice")] + sys_names)
        self.tbl_matrix.setRowCount(len(rows))
        self.lbl_matrix_hint.setVisible(len(rows) == 0)
        for ri, (slice_lbl, mp) in enumerate(rows):
            it0 = QTableWidgetItem(slice_lbl)
            it0.setFlags(it0.flags() & ~Qt.ItemIsEditable)
            self.tbl_matrix.setItem(ri, 0, it0)
            for ci, sn in enumerate(sys_names, 1):
                val = mp.get(sn)
                it = QTableWidgetItem(f"{val:.3f}" if val is not None else "-")
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                it.setTextAlignment(Qt.AlignCenter)
                tok = get_theme_tokens(get_current_theme())
                if val is not None:
                    if val >= 4.15:
                        it.setBackground(QColor(tok["emerald_soft"]))
                        it.setForeground(QColor(tok["emerald"]))
                    elif val >= 3.65:
                        it.setBackground(QColor(tok["accent_soft"]))
                        it.setForeground(QColor(tok["accent"]))
                    elif val < 3.20:
                        it.setBackground(QColor(tok["crimson_soft"]))
                        it.setForeground(QColor(tok["crimson"]))
                self.tbl_matrix.setItem(ri, ci, it)

    def _populate_clip_details_tab(self, results: List[SampleEvalResult]) -> None:
        if not hasattr(self, "tbl_clips"):
            return
        vcs = [r for r in (results or []) if not r.is_source]
        self.lbl_clips_hint.setVisible(len(vcs) == 0)
        tok = get_theme_tokens(get_current_theme())
        self.tbl_clips.setRowCount(len(vcs))
        for ri, r in enumerate(vcs):
            clip_name = str(r.name or "")
            if r.group and clip_name.startswith(f"{r.group}/"):
                clip_name = clip_name[len(r.group) + 1 :]
            r_ct = get_result_content_type(r, self.cfg)
            ct_lbl = tr("cmp.type_badge_singing") if r_ct == "singing" else tr("cmp.type_badge_speech")

            rel = r.relative_to_source if isinstance(r.relative_to_source, dict) else None
            src_s = f"{float(rel['source_score']):.2f}" if (rel and rel.get("source_score") is not None) else "-"
            rel_s = (
                f"{tr(rel['label_key'])} {float(rel['retention_pct']):.0f}% ({float(rel['delta']):+.2f})"
                if rel
                else "-"
            )

            attr = r.defect_attribution if isinstance(r.defect_attribution, dict) else None
            if attr is not None:
                m_msgs = [str(x.get("message", "")) for x in (attr.get("model_issues") or [])]
                u_msgs = [str(x.get("message", "")) for x in (attr.get("unattributed_or_unknown") or [])]
                s_msgs = [str(x.get("message", "")) for x in (attr.get("source_inherited") or [])]
                p_msgs = [str(x.get("message", "")) for x in (attr.get("model_improved") or [])]
            else:
                m_msgs = []
                u_msgs = [str(d) for d in (r.diagnostics or [])]
                s_msgs = []
                p_msgs = []

            if m_msgs:
                m_txt = tr("batch.clip_issues_fmt", n=len(m_msgs), first=m_msgs[0][:28])
            elif u_msgs:
                m_txt = tr("batch.attr_unattributed", n=len(u_msgs), first=u_msgs[0][:24])
            else:
                m_txt = tr("batch.clip_issues_none")
            if m_msgs and u_msgs:
                m_txt = f"{m_txt} | " + tr("batch.attr_unattributed", n=len(u_msgs), first=u_msgs[0][:18])
            s_txt = tr("batch.clip_issues_fmt", n=len(s_msgs), first=s_msgs[0][:24]) if s_msgs else "-"
            p_txt = tr("batch.clip_issues_fmt", n=len(p_msgs), first=p_msgs[0][:24]) if p_msgs else "-"

            disp_tot_c = display_total_score(r, self.cfg)
            row_vals = [
                str(r.group),
                clip_name,
                ct_lbl,
                src_s,
                f"{disp_tot_c:.3f}" if disp_tot_c is not None else "N/A",
                rel_s,
                m_txt,
                s_txt,
                p_txt,
            ]
            for ci, txt in enumerate(row_vals):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                it.setTextAlignment(Qt.AlignCenter if ci in (2, 3, 4, 5) else (Qt.AlignVCenter | Qt.AlignLeft))
                if ci == 5 and rel is not None:
                    rc_k = str(rel.get("color") or "accent")
                    it.setForeground(QColor(tok.get(rc_k, tok["accent"])))
                    f_b = it.font()
                    f_b.setBold(True)
                    it.setFont(f_b)
                elif ci == 6 and m_msgs:
                    it.setForeground(QColor(tok["crimson"]))
                    it.setToolTip("\n".join(m_msgs))
                elif ci == 7 and s_msgs:
                    it.setForeground(QColor(tok["ink_sub"]))
                    it.setToolTip("\n".join(s_msgs))
                elif ci == 8 and p_msgs:
                    it.setForeground(QColor(tok["emerald"]))
                    it.setToolTip("\n".join(p_msgs))
                elif ci == 1:
                    it.setToolTip(str(r.path or r.name))
                self.tbl_clips.setItem(ri, ci, it)

    def _update_batch_kpi_card(self, analytics: dict) -> None:
        if not hasattr(self, "batch_kpi_card"):
            return
        sys_sum = analytics.get("system_summary") or []
        if not sys_sum:
            self.batch_kpi_card.setVisible(False)
            return
        top_valid = next((r for r in sys_sum if r.get("total_score") is not None), None)
        tot_clips = sum(int(r.get("count") or 0) for r in sys_sum)
        fail_g2 = sum(int(r.get("deid_g2_count") or 0) for r in sys_sum)
        s8_fail = any(r.get("s8_pass_clean") is False for r in sys_sum)
        gate_txt = "PASS" if (fail_g2 == 0 and not s8_fail) else f"G2:{fail_g2}"
        if top_valid is not None:
            g_letter, _gd, _fg, _bg = assign_grade(float(top_valid["total_score"]))
            if top_valid.get("rel_tier") and top_valid.get("avg_retention_pct") is not None:
                rel_t_lbl = tr(f"rel.tier_{top_valid['rel_tier']}")
                top_badge = f"{rel_t_lbl} {float(top_valid['avg_retention_pct']):.0f}% · {top_valid.get('system', '-')}"
            else:
                top_badge = f"{g_letter} · {top_valid.get('system', '-')}"
            top_score_txt = f"{float(top_valid['total_score']):.3f}"
        else:
            top_badge = "N/A"
            top_score_txt = "N/A"
        vals = [
            f"{len(sys_sum)} / {tot_clips}",
            top_score_txt,
            top_badge,
            gate_txt,
        ]
        tok = get_theme_tokens(get_current_theme())
        for idx_k, ((_cell, lk, lv), v_txt) in enumerate(zip(self._bk_cells, vals)):
            lk.setStyleSheet(f"font-size: 11.5px; color: {tok['ink_sub']}; background: transparent;")
            col_v = tok["emerald"] if (idx_k == 3 and gate_txt == "PASS") else (tok["crimson"] if idx_k == 3 else tok["ink"])
            lv.setStyleSheet(
                f"font-size: 20px; font-weight: 700; color: {col_v}; "
                "font-family: 'JetBrains Mono','Consolas',monospace; background: transparent;"
            )
            lv.setText(v_txt)
        self.batch_kpi_card.setVisible(True)

    def apply_theme(self, _theme: Optional[str] = None) -> None:
        if getattr(self, "_last_analytics", None):
            self._populate_sig_tab(self._last_analytics)
            self._populate_matrix_tab(self._last_analytics)
            self._render_pareto_tab(self._last_analytics)
            self._update_batch_kpi_card(self._last_analytics)

    def _render_pareto_tab(self, analytics: dict) -> None:
        tok = get_theme_tokens(get_current_theme())
        self.pareto_fig.clear()
        self.pareto_fig.patch.set_alpha(0.0)
        ax = self.pareto_fig.add_subplot(111)
        ax.set_facecolor(tok["surface"])
        pts = analytics.get("pareto_points") or []
        with_lat = [p for p in pts if p.get("avg_latency_ms") is not None and p.get("total_score") is not None]
        if with_lat:
            self.lbl_pareto_hint.setVisible(False)
            xs = [float(p["avg_latency_ms"]) for p in with_lat]
            ys = [float(p["total_score"]) for p in with_lat]
            sizes = [max(90.0, min(420.0, float(p.get("cpu_avg_pct") or 12.0) * 9.0)) for p in with_lat]
            colors = [tok["emerald"] if p.get("is_pareto") else tok["accent"] for p in with_lat]
            ax.scatter(xs, ys, s=sizes, c=colors, alpha=0.84, edgecolors=tok["ink"], linewidths=1.0)
            for p, x, y in zip(with_lat, xs, ys):
                ax.annotate(f"{p['system']} ({'★' if p.get('is_pareto') else ''})", (x, y), xytext=(6, 4), textcoords="offset points", fontsize=9, color=tok["ink"])
            front = sorted([p for p in with_lat if p.get("is_pareto")], key=lambda z: float(z["avg_latency_ms"]))
            if len(front) >= 2:
                ax.plot([float(p["avg_latency_ms"]) for p in front], [float(p["total_score"]) for p in front], "--", color=tok["emerald"], linewidth=1.4)
            ax.set_xlabel(tr("batch.pareto_xlabel_lat"), color=tok["ink_sub"])
            ax.set_ylabel(tr("batch.pareto_ylabel_qual"), color=tok["ink_sub"])
            ax.set_title(tr("batch.pareto_title_lat"), color=tok["ink"])
        else:
            self.lbl_pareto_hint.setVisible(True)
            rows = [
                r for r in (analytics.get("system_summary") or [])
                if r.get("dim_acoustic") is not None or r.get("dim_naturalness") is not None
            ]
            if rows:
                xs = [float(r.get("dim_acoustic") or 0.0) for r in rows]
                ys = [float(r.get("dim_naturalness") or 0.0) for r in rows]
                ax.scatter(xs, ys, s=140, c=tok["accent"], alpha=0.84, edgecolors=tok["ink"])
                for r, x, y in zip(rows, xs, ys):
                    tot_lbl = f"{float(r['total_score']):.2f}" if r.get("total_score") is not None else "N/A"
                    ax.annotate(f"{r['system']} ({tot_lbl})", (x, y), xytext=(6, 4), textcoords="offset points", fontsize=9, color=tok["ink"])
                ax.set_xlabel(tr("batch.pareto_xlabel_aco"), color=tok["ink_sub"])
                ax.set_ylabel(tr("batch.pareto_ylabel_nat"), color=tok["ink_sub"])
                ax.set_title(tr("batch.pareto_title_pos"), color=tok["ink"])
        ax.tick_params(colors=tok["ink_sub"])
        for sp_k in ("top", "right", "left", "bottom"):
            ax.spines[sp_k].set_color(tok["hairline_strong"])
        ax.grid(True, linestyle=":", color=tok["hairline"], alpha=0.75)
        self.pareto_fig.tight_layout()
        self.pareto_canvas.draw_idle()

    def _export_badcases(self) -> None:
        if not self.results or self._worker_running(self._badcase_worker):
            return
        prev = self._badcase_worker
        if prev is not None and not self._worker_running(prev):
            try:
                prev.deleteLater()
            except RuntimeError:
                pass
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_dir = ROOT_DIR / "results" / f"batch_badcases_{stamp}"
        self.btn_export_badcases.setEnabled(False)
        self.lbl_status.setText(tr("batch.btn_badcases") + " ...")
        worker = _BadcaseExportWorker(list(self.results), out_dir, top_k=5, parent=self)
        self._badcase_worker = worker
        worker.finished.connect(self._on_worker_finished)
        worker.finished_ok.connect(self._on_badcase_done)
        worker.failed.connect(self._on_badcase_err)
        worker.start()

    def _on_badcase_done(self, res: dict) -> None:
        self.btn_export_badcases.setEnabled(bool(self.results))
        self.lbl_status.setText(tr("batch.status_done"))
        open_in_file_manager(res["out_dir"])
        QMessageBox.information(
            self,
            tr("cmp.badcases_done_title"),
            tr("cmp.badcases_done_body", n=res["exported_count"], out_dir=res["out_dir"]),
        )

    def _on_badcase_err(self, err: str) -> None:
        self.btn_export_badcases.setEnabled(bool(self.results))
        self.lbl_status.setText(tr("batch.status_aborted", msg=err.splitlines()[0] if err else "error"))
        QMessageBox.critical(self, tr("cmp.msg_warn_title"), err or "Badcase export failed.")

    def _open_html_report(self) -> None:
        if self._last_html_path and Path(self._last_html_path).is_file():
            if open_in_file_manager(Path(self._last_html_path)):
                return
        QMessageBox.warning(
            self,
            tr("cmp.msg_warn_title"),
            f"HTML report not available or failed to open:\n{self._last_html_path or '(not generated)'}",
        )

    def _open_workbook(self) -> None:
        if self._last_workbook_path and Path(self._last_workbook_path).is_file():
            if open_in_file_manager(Path(self._last_workbook_path)):
                return
        QMessageBox.warning(
            self,
            tr("cmp.msg_warn_title"),
            f"Excel workbook not available or failed to open:\n{self._last_workbook_path or '(not generated)'}",
        )

    def _on_err(self, err: str) -> None:
        self.btn_run.setEnabled(True)
        self.btn_resume.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.btn_export_badcases.setEnabled(bool(self.results))
        self.btn_open_html.setEnabled(bool(self._last_html_path))
        self.btn_open_wb.setEnabled(bool(self._last_workbook_path))
        self.progress.setVisible(False)
        self._refresh_resume_state()
        self.lbl_status.setText(tr("batch.status_aborted", msg=err.splitlines()[0]))
        if "取消" not in err and "cancel" not in err.lower():
            QMessageBox.critical(self, tr("batch.msg_err_title"), err)

    def load_from_wizard(self, systems: List[Tuple[str, str]], source_dir: str = "", texts_csv: str = "") -> None:
        """Populate systems, reference source dir & texts CSV directly from the Step-by-Step Test Wizard."""
        self.folder_list.clear_all()
        for sys_name, folder in systems:
            if Path(folder).is_dir():
                self.folder_list.add_folder(folder, display_name=sys_name)
        if source_dir and Path(source_dir).is_dir():
            self.inp_src_dir.setText(str(Path(source_dir).resolve()))
        if texts_csv and Path(texts_csv).is_file():
            self.inp_texts.setText(str(Path(texts_csv).resolve()))
        self.lbl_status.setText(tr("batch.status_from_wiz", n=len(systems)))

    def set_report_only_mode(self, enabled: bool) -> None:
        """Toggle streamlined report view inside Step 4 workflow."""
        if hasattr(self, "page_header"):
            self.page_header.setVisible(not enabled)
        self.folder_list.setVisible(not enabled)
        self.opt_card.setVisible(not enabled)

    def _open_dir(self) -> None:
        open_in_file_manager(ROOT_DIR / "results")
