"""Guided 4-step Quality Evaluation workflow pages:
  Step 1: Unified Material Import & Settings (shared by Blind / Machine Eval / Final Report)
  Step 2: Double-Blind Listening (reuses BlindCalibrationTab with true randomization)
  Step 3: Machine Evaluation & Weight Calibration Hub
  Step 4: Final Report & Diagnostics (Batch leaderboard / Single-clip deep debug)
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, List, Optional, Tuple

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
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
    QSizePolicy,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..i18n import tr
from .widgets import AUDIO_EXTS, MultiAudioDropList, SingleAudioDropCard


class QualityStepperBar(QFrame):
    """Compact 4-step progress header shown at the top of the Quality Evaluation unit."""

    step_clicked = Signal(int)  # 0..3
    report_view_requested = Signal(str)  # "batch" | "single"

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("QualityStepperBar")
        self.setFixedHeight(38)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 3, 14, 3)
        lay.setSpacing(6)

        self.step_btns: List[QPushButton] = []
        labels = [tr("wf.step1"), tr("wf.step2"), tr("wf.step3"), tr("wf.step4")]
        for idx, text in enumerate(labels):
            btn = QPushButton(text)
            btn.setObjectName("StepPillBtn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(28)
            btn.setProperty("stepState", "active" if idx == 0 else "pending")
            btn.clicked.connect(lambda _=False, i=idx: self.step_clicked.emit(i))
            self.step_btns.append(btn)
            lay.addWidget(btn)
            if idx < len(labels) - 1:
                arr = QLabel("→")
                arr.setStyleSheet("color:#9AA0A6; font-weight:700; font-size:12px;")
                lay.addWidget(arr)

        lay.addStretch(1)

        # Inline contextual quick-actions (keeps vertical viewport generous at 1280x720)
        self.btn_blind_next = QPushButton(tr("wf.btn_to_eval"))
        self.btn_blind_next.setObjectName("TonalBtn")
        self.btn_blind_next.setFixedHeight(26)
        self.btn_blind_next.setVisible(False)
        self.btn_blind_next.clicked.connect(lambda: self.step_clicked.emit(2))

        self.btn_view_batch = QPushButton(tr("wf.btn_view_batch"))
        self.btn_view_batch.setObjectName("MiniBtn")
        self.btn_view_batch.setCheckable(True)
        self.btn_view_batch.setFixedHeight(26)
        self.btn_view_batch.setVisible(False)
        self.btn_view_batch.clicked.connect(lambda: self.report_view_requested.emit("batch"))

        self.btn_view_single = QPushButton(tr("wf.btn_view_single"))
        self.btn_view_single.setObjectName("MiniBtn")
        self.btn_view_single.setCheckable(True)
        self.btn_view_single.setFixedHeight(26)
        self.btn_view_single.setVisible(False)
        self.btn_view_single.clicked.connect(lambda: self.report_view_requested.emit("single"))

        self.lbl_mode_badge = QLabel("")
        self.lbl_mode_badge.setObjectName("SubHint")
        self.lbl_mode_badge.setStyleSheet(
            "background:#F1F3F4; color:#3C4043; border-radius:11px; padding:3px 10px; font-size:11.5px; font-weight:600;"
        )
        self._lay = lay
        lay.addWidget(self.btn_blind_next)
        lay.addWidget(self.btn_view_batch)
        lay.addWidget(self.btn_view_single)
        lay.addWidget(self.lbl_mode_badge)

    def mount_weight_pill(self, widget: QWidget) -> None:
        """Embed the live weight & rules pill directly inside the Quality Evaluation stepper bar."""
        self._lay.addWidget(widget)

    def set_step_state(self, active_step: int, max_reached: int = 0, report_view: str = "") -> None:
        for i, btn in enumerate(self.step_btns):
            if i == active_step:
                st = "active"
            elif i < active_step or i <= max_reached:
                st = "done"
            else:
                st = "pending"
            if btn.property("stepState") != st:
                btn.setProperty("stepState", st)
                btn.style().unpolish(btn)
                btn.style().polish(btn)
                btn.update()
        self.btn_blind_next.setVisible(active_step == 1)
        show_rep = active_step == 3
        self.btn_view_batch.setVisible(show_rep)
        self.btn_view_single.setVisible(show_rep)
        if show_rep:
            self.btn_view_batch.setChecked(report_view == "batch")
            self.btn_view_single.setChecked(report_view == "single")
        self.lbl_mode_badge.setVisible(not (active_step in (1, 3)) and bool(self.lbl_mode_badge.text()))

    def set_mode_summary(self, text: str) -> None:
        self.lbl_mode_badge.setText(text)
        self.lbl_mode_badge.setVisible(
            not (self.btn_blind_next.isVisible() or self.btn_view_batch.isVisible()) and bool(text)
        )


class _UnifiedFolderDropBox(QFrame):
    """Drag-and-drop multiple product folders (1 folder = 1 product/version) for Step 1."""

    folders_changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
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
        self.table.setHorizontalHeaderLabels(tr("batch.tbl_dirs_hdrs").split("|"))
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setColumnWidth(0, 190)
        self.table.setColumnWidth(1, 72)
        self.table.setColumnWidth(3, 56)
        self.table.setMinimumHeight(110)
        self.table.setMaximumHeight(180)
        self.table.itemChanged.connect(lambda _it: self.folders_changed.emit())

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
        self.table.blockSignals(True)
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
        self.table.blockSignals(False)
        self.folders_changed.emit()

    def clear_all(self) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self.table.blockSignals(False)
        self.folders_changed.emit()

    def _remove_path(self, path_str: str) -> None:
        for r in range(self.table.rowCount()):
            if self.table.item(r, 2).text() == path_str:
                self.table.blockSignals(True)
                self.table.removeRow(r)
                self.table.blockSignals(False)
                self.folders_changed.emit()
                return

    def get_systems(self) -> List[Tuple[str, str]]:
        out: List[Tuple[str, str]] = []
        for r in range(self.table.rowCount()):
            name = self.table.item(r, 0).text().strip()
            path = self.table.item(r, 2).text().strip()
            if name and path:
                out.append((name, path))
        return out

    def total_clips(self) -> int:
        tot = 0
        for r in range(self.table.rowCount()):
            try:
                tot += int(self.table.item(r, 1).text())
            except Exception:
                pass
        return tot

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


class WorkflowImportPage(QWidget):
    """Step 1: Unified Material Import & Evaluation Configuration."""

    next_blind_requested = Signal()
    skip_to_eval_requested = Signal()
    materials_changed = Signal()

    def __init__(
        self,
        get_compare_tab_fn: Callable,
        get_batch_tab_fn: Callable,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.get_compare_tab = get_compare_tab_fn
        self.get_batch_tab = get_batch_tab_fn
        self.material_mode: str = "batch"  # "batch" | "single"
        self._syncing = False
        self._build_ui()
        self.pull_settings_from_compare()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(scroll, 1)

        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(12)

        # Header + Material Mode Switcher
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(10)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        lbl_t = QLabel(tr("wf.import_title"))
        lbl_t.setStyleSheet("font-size:16px; font-weight:700; color:#202124;")
        lbl_s = QLabel(tr("wf.import_sub"))
        lbl_s.setObjectName("SubHint")
        lbl_s.setWordWrap(True)
        title_box.addWidget(lbl_t)
        title_box.addWidget(lbl_s)

        seg = QFrame()
        seg.setObjectName("SegmentedWrap")
        seg.setFixedHeight(34)
        sgl = QHBoxLayout(seg)
        sgl.setContentsMargins(3, 3, 3, 3)
        sgl.setSpacing(3)
        self.btn_mode_batch = QPushButton(tr("wf.mode_batch"))
        self.btn_mode_batch.setObjectName("ModeBtn")
        self.btn_mode_batch.setCheckable(True)
        self.btn_mode_batch.setChecked(True)
        self.btn_mode_batch.setFixedHeight(26)
        self.btn_mode_batch.clicked.connect(lambda: self.set_material_mode("batch"))
        self.btn_mode_single = QPushButton(tr("wf.mode_single"))
        self.btn_mode_single.setObjectName("ModeBtn")
        self.btn_mode_single.setCheckable(True)
        self.btn_mode_single.setFixedHeight(26)
        self.btn_mode_single.clicked.connect(lambda: self.set_material_mode("single"))
        sgl.addWidget(self.btn_mode_batch)
        sgl.addWidget(self.btn_mode_single)

        hdr_row.addLayout(title_box, 1)
        hdr_row.addWidget(seg)
        lay.addLayout(hdr_row)

        # Dual Mode Stack (Batch vs Single)
        self.mode_stack = QStackedWidget()

        # --- Page A: Multi-Product Batch ---
        p_batch = QWidget()
        bl = QVBoxLayout(p_batch)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(10)

        self.folder_box = _UnifiedFolderDropBox()
        self.folder_box.folders_changed.connect(self._on_batch_materials_edited)
        bl.addWidget(self.folder_box)

        opt_card = QFrame()
        opt_card.setObjectName("Card")
        ol = QVBoxLayout(opt_card)
        ol.setContentsMargins(14, 10, 14, 10)
        ol.setSpacing(8)

        r1 = QHBoxLayout()
        lbl_src = QLabel(tr("batch.lbl_src_dir"))
        lbl_src.setMinimumWidth(84)
        self.inp_src_dir = QLineEdit()
        self.inp_src_dir.setPlaceholderText(tr("batch.ph_src_dir"))
        self.inp_src_dir.textChanged.connect(self._on_batch_materials_edited)
        btn_src = QPushButton(tr("batch.btn_pick_dir"))
        btn_src.setObjectName("MiniBtn")
        btn_src.clicked.connect(self._pick_src_dir)
        r1.addWidget(lbl_src)
        r1.addWidget(self.inp_src_dir, 1)
        r1.addWidget(btn_src)

        r2 = QHBoxLayout()
        lbl_txt = QLabel(tr("batch.lbl_texts"))
        lbl_txt.setMinimumWidth(84)
        self.inp_texts = QLineEdit()
        self.inp_texts.setPlaceholderText(tr("batch.ph_texts"))
        self.inp_texts.textChanged.connect(self._on_batch_materials_edited)
        btn_txt = QPushButton(tr("batch.btn_pick_file"))
        btn_txt.setObjectName("MiniBtn")
        btn_txt.clicked.connect(self._pick_texts)
        self.inp_hw = QLineEdit()
        self.inp_hw.setPlaceholderText(tr("batch.ph_hw"))
        self.inp_hw.setFixedWidth(180)
        self.inp_hw.textChanged.connect(self._on_batch_materials_edited)
        r2.addWidget(lbl_txt)
        r2.addWidget(self.inp_texts, 1)
        r2.addWidget(btn_txt)
        r2.addWidget(self.inp_hw)

        ol.addLayout(r1)
        ol.addLayout(r2)
        bl.addWidget(opt_card)
        self.mode_stack.addWidget(p_batch)

        # --- Page B: Single-Clip Detail ---
        p_single = QWidget()
        sl = QVBoxLayout(p_single)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(10)

        self.single_source = SingleAudioDropCard()
        self.single_source.changed.connect(self._on_single_materials_edited)
        self.single_vc_list = MultiAudioDropList()
        self.single_vc_list.setMinimumHeight(140)
        self.single_vc_list.changed.connect(self._on_single_materials_edited)
        sl.addWidget(self.single_source)
        sl.addWidget(self.single_vc_list, 1)
        self.mode_stack.addWidget(p_single)

        lay.addWidget(self.mode_stack)

        # Shared Evaluation Configuration Card
        cfg_card = QFrame()
        cfg_card.setObjectName("SubtleCard")
        cl = QVBoxLayout(cfg_card)
        cl.setContentsMargins(14, 10, 14, 10)
        cl.setSpacing(8)

        lbl_cfg = QLabel(tr("wf.cfg_title"))
        lbl_cfg.setObjectName("SectionTitle")
        cl.addWidget(lbl_cfg)

        grid = QGridLayout()
        grid.setSpacing(10)

        self.cmb_scene = QComboBox()
        self.cmb_scene.addItem(tr("cmp.content_speech"), "speech")
        self.cmb_scene.addItem(tr("cmp.content_singing"), "singing")
        self.cmb_scene.currentIndexChanged.connect(self._push_settings_to_compare)

        self.cmb_lang = QComboBox()
        cmp_tab = self.get_compare_tab()
        if cmp_tab is not None and hasattr(cmp_tab, "cmb_lang"):
            for i in range(cmp_tab.cmb_lang.count()):
                self.cmb_lang.addItem(cmp_tab.cmb_lang.itemText(i), cmp_tab.cmb_lang.itemData(i))
        self.cmb_lang.currentIndexChanged.connect(self._push_settings_to_compare)

        self.cmb_voip = QComboBox()
        for v_code, v_key in (
            ("none", "cmp.voip_none"),
            ("discord_32k", "cmp.voip_discord32"),
            ("discord_64k", "cmp.voip_discord64"),
            ("game_voip_24k", "cmp.voip_game24"),
            ("tiktok_live_48k", "cmp.voip_live48"),
        ):
            self.cmb_voip.addItem(tr(v_key), v_code)
        self.cmb_voip.currentIndexChanged.connect(self._push_settings_to_compare)

        self.cmb_preset = QComboBox()
        self.cmb_preset.addItem(tr("wf.preset_core"), "all")
        self.cmb_preset.addItem(tr("wf.preset_fast"), "fast")
        self.cmb_preset.addItem(tr("wf.preset_singing"), "singing")
        self.cmb_preset.currentIndexChanged.connect(self._on_preset_changed)

        grid.addWidget(QLabel(tr("wf.lbl_scene")), 0, 0)
        grid.addWidget(self.cmb_scene, 0, 1)
        grid.addWidget(QLabel(tr("wf.lbl_lang")), 0, 2)
        grid.addWidget(self.cmb_lang, 0, 3)
        grid.addWidget(QLabel(tr("wf.lbl_voip")), 1, 0)
        grid.addWidget(self.cmb_voip, 1, 1)
        grid.addWidget(QLabel(tr("wf.lbl_preset")), 1, 2)
        grid.addWidget(self.cmb_preset, 1, 3)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        cl.addLayout(grid)
        lay.addWidget(cfg_card)
        lay.addStretch(1)

        scroll.setWidget(host)

        # Bottom Action Bar
        bar = QFrame()
        bar.setObjectName("WorkflowActionBar")
        bar.setFixedHeight(52)
        al = QHBoxLayout(bar)
        al.setContentsMargins(20, 6, 20, 6)
        al.setSpacing(10)

        self.lbl_ready = QLabel(tr("wf.ready_empty"))
        self.lbl_ready.setObjectName("SubHint")
        self.lbl_ready.setWordWrap(True)

        self.btn_skip_blind = QPushButton(tr("wf.btn_skip_blind"))
        self.btn_skip_blind.setObjectName("TonalBtn")
        self.btn_skip_blind.setFixedHeight(36)
        self.btn_skip_blind.clicked.connect(self._on_skip_clicked)

        self.btn_next_blind = QPushButton(tr("wf.btn_next_blind"))
        self.btn_next_blind.setObjectName("PrimaryBtn")
        self.btn_next_blind.setFixedHeight(36)
        self.btn_next_blind.clicked.connect(self._on_next_blind_clicked)

        al.addWidget(self.lbl_ready, 1)
        al.addWidget(self.btn_skip_blind)
        al.addWidget(self.btn_next_blind)
        outer.addWidget(bar)

    def set_material_mode(self, mode: str) -> None:
        m = "single" if str(mode).lower() == "single" else "batch"
        self.material_mode = m
        self.btn_mode_batch.setChecked(m == "batch")
        self.btn_mode_single.setChecked(m == "single")
        self.mode_stack.setCurrentIndex(1 if m == "single" else 0)
        self._refresh_ready_summary()
        self.materials_changed.emit()

    def _pick_src_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("batch.dlg_src_dir"))
        if d:
            self.inp_src_dir.setText(d)

    def _pick_texts(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, tr("batch.dlg_texts"), "", tr("batch.texts_filter"))
        if f:
            self.inp_texts.setText(f)

    def pull_settings_from_compare(self) -> None:
        cmp_tab = self.get_compare_tab()
        if cmp_tab is None:
            return
        self._syncing = True
        try:
            c_idx = self.cmb_scene.findData(cmp_tab.get_content_type())
            if c_idx >= 0:
                self.cmb_scene.setCurrentIndex(c_idx)
            l_idx = self.cmb_lang.findData(cmp_tab.get_language())
            if l_idx >= 0:
                self.cmb_lang.setCurrentIndex(l_idx)
            v_idx = self.cmb_voip.findData(cmp_tab.get_voip_profile())
            if v_idx >= 0:
                self.cmb_voip.setCurrentIndex(v_idx)
            p_idx = self.cmb_preset.findData("singing" if cmp_tab.get_content_type() == "singing" else "all")
            if p_idx >= 0:
                self.cmb_preset.setCurrentIndex(p_idx)
        finally:
            self._syncing = False

    def _push_settings_to_compare(self) -> None:
        if self._syncing:
            return
        cmp_tab = self.get_compare_tab()
        if cmp_tab is None:
            return
        self._syncing = True
        try:
            scene = str(self.cmb_scene.currentData() or "speech")
            ci = cmp_tab.cmb_content_type.findData(scene)
            if ci >= 0 and cmp_tab.cmb_content_type.currentIndex() != ci:
                cmp_tab.cmb_content_type.setCurrentIndex(ci)
                pi = self.cmb_preset.findData("singing" if scene == "singing" else "all")
                if pi >= 0:
                    self.cmb_preset.setCurrentIndex(pi)
            lang = str(self.cmb_lang.currentData() or "zh")
            li = cmp_tab.cmb_lang.findData(lang)
            if li >= 0 and cmp_tab.cmb_lang.currentIndex() != li:
                cmp_tab.cmb_lang.setCurrentIndex(li)
            voip = str(self.cmb_voip.currentData() or "none")
            cmb_vp = getattr(cmp_tab, "cmb_voip_profile", None)
            if cmb_vp is not None:
                vi = cmb_vp.findData(voip)
                if vi >= 0 and cmb_vp.currentIndex() != vi:
                    cmb_vp.setCurrentIndex(vi)
            bt = self.get_batch_tab(create=False)
            if bt is not None and hasattr(bt, "cmb_voip"):
                bvi = bt.cmb_voip.findData(voip)
                if bvi >= 0 and bt.cmb_voip.currentIndex() != bvi:
                    bt.cmb_voip.setCurrentIndex(bvi)
        finally:
            self._syncing = False

    def _on_preset_changed(self) -> None:
        if self._syncing:
            return
        cmp_tab = self.get_compare_tab()
        if cmp_tab is None:
            return
        key = str(self.cmb_preset.currentData() or "all")
        if hasattr(cmp_tab, "_select_preset"):
            cmp_tab._select_preset(key)

    def _on_batch_materials_edited(self) -> None:
        self._refresh_ready_summary()
        self.materials_changed.emit()

    def _on_single_materials_edited(self) -> None:
        self._refresh_ready_summary()
        self.materials_changed.emit()

    def sync_materials_to_underlying_tabs(self) -> None:
        """Mirror Step 1 materials into BatchTab / CompareTab so all downstream pages reuse them."""
        if self.material_mode == "batch":
            bt = self.get_batch_tab(create=True)
            bt.folder_list.clear_all()
            for sys_name, folder in self.folder_box.get_systems():
                bt.folder_list.add_folder(folder, display_name=sys_name)
            bt.inp_src_dir.setText(self.inp_src_dir.text().strip())
            bt.inp_texts.setText(self.inp_texts.text().strip())
            bt.inp_hw.setText(self.inp_hw.text().strip())
            voip = str(self.cmb_voip.currentData() or "none")
            bvi = bt.cmb_voip.findData(voip)
            if bvi >= 0:
                bt.cmb_voip.setCurrentIndex(bvi)
        else:
            ct = self.get_compare_tab()
            if ct is not None:
                if self.single_source.file_path:
                    ct.source_card.set_file(self.single_source.file_path)
                else:
                    ct.source_card.clear()
                ct.vc_list.clear_all()
                entries = self.single_vc_list.get_items()
                if entries:
                    ct.vc_list.add_named_items(entries)

    def load_batch_from_external(
        self, systems: List[Tuple[str, str]], source_dir: str = "", texts_csv: str = ""
    ) -> None:
        self.set_material_mode("batch")
        self.folder_box.clear_all()
        for name, folder in systems:
            if Path(folder).is_dir():
                self.folder_box.add_folder(folder, display_name=name)
        self.inp_src_dir.setText(source_dir or "")
        self.inp_texts.setText(texts_csv or "")
        self._refresh_ready_summary()

    def load_single_from_external(
        self, source_path: str, vc_entries: List[Tuple[str, str]]
    ) -> None:
        self.set_material_mode("single")
        if source_path and Path(source_path).is_file():
            self.single_source.set_file(source_path)
        else:
            self.single_source.clear()
        self.single_vc_list.clear_all()
        valid_entries = [(p, nm) for p, nm in vc_entries if p and Path(p).is_file()]
        if valid_entries:
            self.single_vc_list.add_named_items(valid_entries)
        self._refresh_ready_summary()

    def has_enough_materials(self) -> bool:
        if self.material_mode == "batch":
            return len(self.folder_box.get_systems()) >= 1 and self.folder_box.total_clips() >= 1
        return len(self.single_vc_list.get_items()) >= 1

    def get_summary_badge(self) -> str:
        if self.material_mode == "batch":
            n = len(self.folder_box.get_systems())
            clips = self.folder_box.total_clips()
            return f"{tr('wf.mode_batch')} · {n}" if n else tr("wf.mode_batch")
        n = len(self.single_vc_list.get_items())
        return f"{tr('wf.mode_single')} · {n}" if n else tr("wf.mode_single")

    def _refresh_ready_summary(self) -> None:
        if self.material_mode == "batch":
            n = len(self.folder_box.get_systems())
            clips = self.folder_box.total_clips()
            if n == 0:
                self.lbl_ready.setText(tr("wf.ready_empty"))
            else:
                src_s = tr("wf.ready_src_yes") if self.inp_src_dir.text().strip() else ""
                self.lbl_ready.setText(tr("wf.ready_batch", n=n, clips=clips, src=src_s))
        else:
            n = len(self.single_vc_list.get_items())
            if n == 0:
                self.lbl_ready.setText(tr("wf.ready_empty"))
            else:
                src_s = tr("wf.ready_src_yes") if self.single_source.file_path else ""
                self.lbl_ready.setText(tr("wf.ready_single", n=n, src=src_s))

    def _on_next_blind_clicked(self) -> None:
        if self.material_mode == "batch" and len(self.folder_box.get_systems()) < 2:
            QMessageBox.information(self, tr("wf.step1"), tr("wf.need_materials"))
            return
        if self.material_mode == "single" and len(self.single_vc_list.get_items()) < 2:
            QMessageBox.information(self, tr("wf.step1"), tr("wf.need_materials"))
            return
        self.sync_materials_to_underlying_tabs()
        self.next_blind_requested.emit()

    def _on_skip_clicked(self) -> None:
        if not self.has_enough_materials():
            QMessageBox.information(self, tr("wf.step1"), tr("wf.need_materials"))
            return
        self.sync_materials_to_underlying_tabs()
        self.skip_to_eval_requested.emit()


class WorkflowEvalCalibPage(QWidget):
    """Step 3: Machine Evaluation & Human-Weight Calibration Hub."""

    back_blind_requested = Signal()
    open_report_requested = Signal()
    run_machine_eval_requested = Signal()
    reveal_blind_requested = Signal()
    apply_calib_requested = Signal()
    apply_preset_requested = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._eval_done = False
        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(scroll, 1)

        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(12)

        lbl_t = QLabel(tr("wf.eval_title"))
        lbl_t.setStyleSheet("font-size:16px; font-weight:700; color:#202124;")
        lbl_s = QLabel(tr("wf.eval_sub"))
        lbl_s.setObjectName("SubHint")
        lbl_s.setWordWrap(True)
        lay.addWidget(lbl_t)
        lay.addWidget(lbl_s)

        # Summary Status Card
        sum_card = QFrame()
        sum_card.setObjectName("SubtleCard")
        s_outer = QHBoxLayout(sum_card)
        s_outer.setContentsMargins(14, 12, 14, 12)
        s_outer.setSpacing(10)
        sl = QVBoxLayout()
        sl.setSpacing(6)
        self.lbl_mat_info = QLabel("")
        self.lbl_mat_info.setStyleSheet("font-weight:600; color:#202124;")
        self.lbl_mat_info.setWordWrap(True)
        self.lbl_blind_info = QLabel("")
        self.lbl_blind_info.setObjectName("SubHint")
        self.lbl_blind_info.setWordWrap(True)
        sl.addWidget(self.lbl_mat_info)
        sl.addWidget(self.lbl_blind_info)
        s_outer.addLayout(sl, 1)
        self.btn_open_weights_dlg = QPushButton(tr("guide.tab_weights"))
        self.btn_open_weights_dlg.setObjectName("MiniBtn")
        self.btn_open_weights_dlg.setFixedHeight(30)
        s_outer.addWidget(self.btn_open_weights_dlg)
        lay.addWidget(sum_card)

        # Action Control Card
        act_card = QFrame()
        act_card.setObjectName("Card")
        al = QVBoxLayout(act_card)
        al.setContentsMargins(14, 12, 14, 12)
        al.setSpacing(10)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        self.btn_reveal_calib = QPushButton(tr("wf.btn_reveal_calib"))
        self.btn_reveal_calib.setObjectName("TonalBtn")
        self.btn_reveal_calib.setFixedHeight(36)
        self.btn_reveal_calib.clicked.connect(self.reveal_blind_requested.emit)

        self.btn_apply_calib = QPushButton(tr("wf.btn_apply_calib"))
        self.btn_apply_calib.setObjectName("SuccessBtn")
        self.btn_apply_calib.setFixedHeight(36)
        self.btn_apply_calib.setEnabled(False)
        self.btn_apply_calib.clicked.connect(self.apply_calib_requested.emit)

        self.btn_run_eval = QPushButton(tr("wf.btn_run_eval_only"))
        self.btn_run_eval.setObjectName("PrimaryBtn")
        self.btn_run_eval.setFixedHeight(38)
        self.btn_run_eval.clicked.connect(self.run_machine_eval_requested.emit)

        btn_row.addWidget(self.btn_reveal_calib)
        btn_row.addWidget(self.btn_apply_calib)
        btn_row.addStretch(1)
        btn_row.addWidget(self.btn_run_eval)
        al.addLayout(btn_row)

        # Quick scenario weight presets (0s recompute)
        preset_row = QHBoxLayout()
        preset_row.setSpacing(6)
        lbl_p = QLabel(tr("wf.preset_quick_lbl"))
        lbl_p.setObjectName("SubHint")
        preset_row.addWidget(lbl_p)
        for pkey, tkey in (
            ("balanced", "top.wpill_balanced"),
            ("singing", "top.wpill_singing"),
            ("gaming", "top.wpill_gaming"),
            ("entertainment", "top.wpill_ent"),
        ):
            bp = QPushButton(tr(tkey))
            bp.setObjectName("MiniBtn")
            bp.clicked.connect(lambda _=False, k=pkey: self.apply_preset_requested.emit(k))
            preset_row.addWidget(bp)
        preset_row.addStretch(1)
        al.addLayout(preset_row)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.lbl_eval_status = QLabel(tr("wf.eval_idle"))
        self.lbl_eval_status.setObjectName("SubHint")
        self.lbl_eval_status.setWordWrap(True)
        al.addWidget(self.progress)
        al.addWidget(self.lbl_eval_status)
        lay.addWidget(act_card)

        # Calibration & Evaluation Preview Browser
        self.txt_preview = QTextBrowser()
        self.txt_preview.setMinimumHeight(180)
        self.txt_preview.setHtml(f"<p style='color:#5F6368;'>{tr('wf.eval_idle')}</p>")
        lay.addWidget(self.txt_preview, 1)

        scroll.setWidget(host)

        # Bottom Navigation Bar
        bar = QFrame()
        bar.setObjectName("WorkflowActionBar")
        bar.setFixedHeight(52)
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(20, 6, 20, 6)
        bl.setSpacing(10)

        self.btn_back = QPushButton(tr("wf.btn_back_blind"))
        self.btn_back.setFixedHeight(36)
        self.btn_back.clicked.connect(self.back_blind_requested.emit)

        self.btn_next_report = QPushButton(tr("wf.btn_to_report"))
        self.btn_next_report.setObjectName("PrimaryBtn")
        self.btn_next_report.setFixedHeight(36)
        self.btn_next_report.clicked.connect(self.open_report_requested.emit)

        bl.addWidget(self.btn_back)
        bl.addStretch(1)
        bl.addWidget(self.btn_next_report)
        outer.addWidget(bar)

    def refresh_context(
        self,
        material_summary: str,
        rated_count: int,
        weights_str: str,
        has_fit: bool,
        calib_html: str = "",
    ) -> None:
        self.lbl_mat_info.setText(material_summary or tr("wf.need_materials"))
        if rated_count > 0:
            self.lbl_blind_info.setText(tr("wf.blind_status_done", n=rated_count))
            self.btn_reveal_calib.setVisible(True)
            self.btn_apply_calib.setVisible(True)
            self.btn_apply_calib.setEnabled(bool(has_fit))
        else:
            self.lbl_blind_info.setText(tr("wf.blind_status_skip", w=weights_str))
            self.btn_reveal_calib.setVisible(False)
            self.btn_apply_calib.setVisible(False)
        if calib_html:
            self.txt_preview.setHtml(calib_html)

    def set_running(self, pct: int, msg: str) -> None:
        self.progress.setValue(max(0, min(100, int(pct))))
        self.lbl_eval_status.setText(msg)
        self.btn_run_eval.setEnabled(False)

    def set_done(self, summary_html: str = "") -> None:
        self._eval_done = True
        self.progress.setValue(100)
        self.lbl_eval_status.setText(tr("wf.eval_done"))
        self.btn_run_eval.setEnabled(True)
        if summary_html:
            self.txt_preview.setHtml(summary_html)
