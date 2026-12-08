"""Tab 4: Evaluation history archive and cross-version regression diffing (AI-debug ready)."""

from __future__ import annotations

import json
from typing import Any, Dict, List

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..history import build_cross_version_diff_md, delete_history_run, list_history, load_history_run
from ..i18n import tr
from .widgets import HoverGuideButton


class HistoryTab(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._entries: List[Dict[str, Any]] = []
        self._current_md: str = ""
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(12)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        lbl = QLabel(tr("hist.title"))
        lbl.setObjectName("SectionTitle")
        hint = QLabel(tr("hist.hint"))
        hint.setObjectName("SubHint")
        title_col.addWidget(lbl)
        title_col.addWidget(hint)

        btn_ref = QPushButton(tr("hist.btn_refresh"))
        btn_ref.setObjectName("MiniBtn")
        btn_ref.clicked.connect(self.refresh)
        btn_diff = QPushButton(tr("hist.btn_diff"))
        btn_diff.setObjectName("PrimaryBtn")
        btn_diff.setFixedHeight(34)
        btn_diff.clicked.connect(self._compare_selected)
        btn_copy = QPushButton(tr("hist.btn_copy"))
        btn_copy.setObjectName("TonalBtn")
        btn_copy.setFixedHeight(34)
        btn_copy.clicked.connect(self._copy_md)
        btn_del = QPushButton(tr("hist.btn_del"))
        btn_del.setObjectName("DangerBtn")
        btn_del.setFixedHeight(34)
        btn_del.clicked.connect(self._delete_selected)

        self.btn_guide = HoverGuideButton("history")

        bar.addLayout(title_col, 1)
        bar.addWidget(btn_ref)
        bar.addWidget(btn_diff)
        bar.addWidget(btn_copy)
        bar.addWidget(btn_del)
        bar.addWidget(self.btn_guide)
        lay.addLayout(bar)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(8)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(tr("hist.tbl_hdrs").split("|"))
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        for c, w in [(0, 140), (1, 116), (2, 130), (3, 62), (4, 86)]:
            self.table.setColumnWidth(c, w)
        self.table.itemSelectionChanged.connect(self._on_select_single)

        self.viewer = QTextBrowser()
        self.viewer.setPlainText(tr("hist.viewer_idle"))

        splitter.addWidget(self.table)
        splitter.addWidget(self.viewer)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        lay.addWidget(splitter, 1)

    def refresh(self) -> None:
        self._entries = list_history()
        self.table.setRowCount(len(self._entries))
        for i, e in enumerate(self._entries):
            mode_lbl = tr("hist.mode_src") if e.get("mode") == "source_vs_vcs" else tr("hist.mode_pk")
            vals = [
                str(e.get("timestamp", "")),
                mode_lbl,
                str(e.get("best_name", "")),
                str(e.get("best_grade", "-")),
                f"{float(e.get('best_score', 0.0)):.3f}",
                str(e.get("label", "")),
            ]
            for c, txt in enumerate(vals):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                it.setData(Qt.UserRole, e.get("run_id"))
                if c in (1, 3, 4):
                    it.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(i, c, it)

    def _selected_run_ids(self) -> List[str]:
        rows = sorted({idx.row() for idx in self.table.selectedIndexes()})
        ids = []
        for r in rows:
            it = self.table.item(r, 0)
            if it and it.data(Qt.UserRole):
                ids.append(str(it.data(Qt.UserRole)))
        return ids

    def _on_select_single(self) -> None:
        ids = self._selected_run_ids()
        if len(ids) != 1:
            return
        data = load_history_run(ids[0])
        if not data:
            return
        pretty = json.dumps(data, ensure_ascii=False, indent=2)
        self._current_md = pretty
        self.viewer.setPlainText(pretty)

    def _compare_selected(self) -> None:
        ids = self._selected_run_ids()
        if len(ids) != 2:
            QMessageBox.information(self, tr("cmp.msg_warn_title"), tr("hist.msg_need2"))
            return
        # Older first (list is newest-first)
        new_run = load_history_run(ids[0])
        old_run = load_history_run(ids[1])
        if not old_run or not new_run:
            return
        if old_run.get("generated_at", "") > new_run.get("generated_at", ""):
            old_run, new_run = new_run, old_run
        md = build_cross_version_diff_md(old_run, new_run)
        self._current_md = md
        self.viewer.setMarkdown(md)

    def _copy_md(self) -> None:
        if not self._current_md:
            QMessageBox.information(self, tr("cmp.msg_warn_title"), tr("hist.msg_no_copy"))
            return
        QApplication.clipboard().setText(self._current_md)
        QMessageBox.information(self, tr("cmp.msg_copied_title"), tr("hist.msg_copied"))

    def _delete_selected(self) -> None:
        ids = self._selected_run_ids()
        if not ids:
            return
        if QMessageBox.question(self, tr("hist.btn_del"), tr("hist.msg_del_confirm", n=len(ids))) != QMessageBox.Yes:
            return
        for rid in ids:
            delete_history_run(rid)
        self.refresh()
