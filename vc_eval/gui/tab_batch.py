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
from ..scoring import SampleEvalResult, assign_grade
from .shell import StudioPageHeader
from .styles import get_current_theme, get_theme_tokens
from .widgets import AUDIO_EXTS, HoverGuideButton
from .workers import EvalWorker


class FolderDropList(QFrame):
    """Drop multiple system folders (each folder = one product/version)."""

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

    def clear_all(self) -> None:
        self.table.setRowCount(0)

    def _remove_path(self, path_str: str) -> None:
        for r in range(self.table.rowCount()):
            if self.table.item(r, 2).text() == path_str:
                self.table.removeRow(r)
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
    ) -> None:
        super().__init__(parent)
        self.setProperty("pageRoot", True)
        self.cfg = cfg
        self.get_engines_fn = get_engines_fn
        self.get_weights_fn = get_weights_fn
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
        lay.addWidget(self.folder_list)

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
        self.tbl_sum.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for ci_f, w_f in ((0, 70), (2, 56), (3, 58), (4, 58), (5, 58), (6, 58), (7, 72)):
            self.tbl_sum.horizontalHeader().setSectionResizeMode(ci_f, QHeaderView.Fixed)
            self.tbl_sum.setColumnWidth(ci_f, w_f)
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

    def _load_text_map(self, path: str) -> Dict[str, str]:
        p = Path(path)
        if not p.is_file():
            return {}
        sep = "\t" if p.suffix.lower() == ".tsv" else ","
        df = pd.read_csv(p, sep=sep, header=None)
        m = {}
        for _, row in df.iterrows():
            if len(row) >= 2 and pd.notna(row[0]) and pd.notna(row[1]):
                k, v = str(row[0]).strip(), str(row[1]).strip()
                m[k] = v
                m[Path(k).stem] = v
        return m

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

        src_map: Dict[str, str] = {}
        sd = self.inp_src_dir.text().strip()
        if sd and Path(sd).is_dir():
            sd_root = Path(sd).resolve()
            for f in sorted(sd_root.rglob("*")):
                if f.is_file() and f.suffix.lower() in AUDIO_EXTS:
                    rel = str(f.relative_to(sd_root)).replace("\\", "/")
                    src_map[rel] = str(f.resolve())
                    src_map.setdefault(f.name, str(f.resolve()))
                    src_map.setdefault(f.stem, str(f.resolve()))

        txt_map = self._load_text_map(self.inp_texts.text().strip()) if self.inp_texts.text().strip() else {}
        hw = self.inp_hw.text().strip() or None

        items: List[Dict[str, Optional[str]]] = []
        for sys_name, folder in systems:
            f_root = Path(folder).resolve()
            for f in sorted(f_root.rglob("*")):
                if f.is_file() and f.suffix.lower() in AUDIO_EXTS:
                    rel = str(f.relative_to(f_root)).replace("\\", "/")
                    items.append(
                        {
                            "path": str(f.resolve()),
                            "name": f"{sys_name}/{rel}",
                            "group": sys_name,
                            "ref_text": txt_map.get(rel) or txt_map.get(f.name) or txt_map.get(f.stem),
                            "hotwords": hw,
                            "source_path": src_map.get(rel) or src_map.get(f.name) or src_map.get(f.stem),
                            "target_path": None,
                            "is_source": False,
                        }
                    )

        if not items:
            QMessageBox.warning(self, tr("cmp.msg_warn_title"), tr("batch.msg_no_audio"))
            return

        lang = self.get_language_fn()
        ctype = self.get_content_type_fn()
        raw_voip = str(self.cmb_voip.currentData() or "follow_compare")
        voip_p = str(self.get_voip_profile_fn() or "none") if raw_voip == "follow_compare" else raw_voip
        run_cfg = copy.deepcopy(self.cfg)
        run_cfg["weights"] = self.get_weights_fn()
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
                tr("batch.rank_fmt", n=row["rank"]),
                str(row["system"]),
                str(int(row["count"])),
                f"{row['dim_naturalness']:.3f}" if row.get("dim_naturalness") is not None else "-",
                f"{row['dim_acoustic']:.3f}" if row.get("dim_acoustic") is not None else "-",
                f"{row['dim_intelligibility']:.3f}" if row.get("dim_intelligibility") is not None else "-",
                f"{row['dim_stability']:.3f}" if row.get("dim_stability") is not None else "-",
                f"{row['total_score']:.4f}",
                gate_perf_str,
            ]
            for c, txt in enumerate(vals):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                it.setTextAlignment(Qt.AlignCenter if c != 1 else (Qt.AlignVCenter | Qt.AlignLeft))
                if c == 8 and (g2c > 0 or row.get("s8_pass_clean") is False):
                    it.setForeground(QColor("#C5221F"))
                elif c == 8 and g1c > 0:
                    it.setForeground(QColor("#B06000"))
                self.tbl_sum.setItem(i, c, it)

        self._populate_matrix_tab(analytics)
        self._render_pareto_tab(analytics)
        self._populate_sig_tab(analytics)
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

    def _update_batch_kpi_card(self, analytics: dict) -> None:
        if not hasattr(self, "batch_kpi_card"):
            return
        sys_sum = analytics.get("system_summary") or []
        if not sys_sum:
            self.batch_kpi_card.setVisible(False)
            return
        top = sys_sum[0]
        tot_clips = sum(int(r.get("count") or 0) for r in sys_sum)
        g_letter, _gd, _fg, _bg = assign_grade(float(top.get("total_score") or 0.0))
        fail_g2 = sum(int(r.get("deid_g2_count") or 0) for r in sys_sum)
        s8_fail = any(r.get("s8_pass_clean") is False for r in sys_sum)
        gate_txt = "PASS" if (fail_g2 == 0 and not s8_fail) else f"G2:{fail_g2}"
        vals = [
            f"{len(sys_sum)} / {tot_clips}",
            f"{float(top.get('total_score') or 0.0):.3f}",
            f"{g_letter} · {top.get('system', '-')}",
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
        with_lat = [p for p in pts if p.get("avg_latency_ms") is not None]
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
            rows = analytics.get("system_summary") or []
            if rows:
                xs = [float(r.get("dim_acoustic") or 0.0) for r in rows]
                ys = [float(r.get("dim_naturalness") or 0.0) for r in rows]
                ax.scatter(xs, ys, s=140, c=tok["accent"], alpha=0.84, edgecolors=tok["ink"])
                for r, x, y in zip(rows, xs, ys):
                    ax.annotate(f"{r['system']} ({r['total_score']:.2f})", (x, y), xytext=(6, 4), textcoords="offset points", fontsize=9, color=tok["ink"])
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
