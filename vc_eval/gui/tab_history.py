"""Tab 4: Evaluation history archive and cross-version regression diffing (AI-debug ready)."""

from __future__ import annotations

import json
from typing import Any, Dict, List

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..history import build_cross_version_diff_md, build_history_trend_series, delete_history_run, list_history, load_history_run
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
        lbl.setWordWrap(True)
        lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        hint = QLabel(tr("hist.hint"))
        hint.setObjectName("SubHint")
        hint.setWordWrap(True)
        hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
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

        self.right_tabs = QTabWidget()
        self.viewer = QTextBrowser()
        self.viewer.setPlainText(tr("hist.viewer_idle"))
        self.right_tabs.addTab(self.viewer, tr("hist.tab_detail"))

        trend_box = QWidget()
        tl = QVBoxLayout(trend_box)
        tl.setContentsMargins(8, 8, 8, 8)
        tl.setSpacing(6)
        self.inp_trend_filter = QLineEdit()
        self.inp_trend_filter.setPlaceholderText(tr("hist.trend_filter_ph"))
        self.inp_trend_filter.textChanged.connect(lambda _s: self._render_trend_chart())
        self.lbl_trend_empty = QLabel(tr("hist.trend_empty"))
        self.lbl_trend_empty.setObjectName("SubHint")
        self.lbl_trend_empty.setWordWrap(True)
        self.lbl_trend_empty.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.trend_fig = Figure(figsize=(6.4, 3.6), dpi=100)
        self.trend_canvas = FigureCanvasQTAgg(self.trend_fig)
        self.trend_canvas.setMinimumHeight(230)
        tl.addWidget(self.inp_trend_filter)
        tl.addWidget(self.lbl_trend_empty)
        tl.addWidget(self.trend_canvas, 1)
        self.right_tabs.addTab(trend_box, tr("hist.tab_trend"))

        splitter.addWidget(self.table)
        splitter.addWidget(self.right_tabs)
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
        self._render_trend_chart()

    def _render_trend_chart(self) -> None:
        if not hasattr(self, "trend_fig"):
            return
        self.trend_fig.clear()
        ax = self.trend_fig.add_subplot(111)
        flt = self.inp_trend_filter.text() if hasattr(self, "inp_trend_filter") else ""
        pts = build_history_trend_series(self._entries, limit=25, name_filter=flt)
        if len(pts) < 2:
            self.lbl_trend_empty.setVisible(True)
            self.trend_canvas.draw_idle()
            return
        self.lbl_trend_empty.setVisible(False)
        xs = list(range(len(pts)))
        ax.plot(xs, [p["total_score"] for p in pts], marker="o", linewidth=2.2, color="#1A73E8", label="Total")
        for dim, col_hex, lbl in (
            ("naturalness", "#0F9D58", "Nat"),
            ("acoustic", "#F4B400", "Aco"),
            ("intelligibility", "#9334E6", "Intg"),
            ("stability", "#EA4335", "Stab"),
        ):
            vals = [p.get(dim) for p in pts]
            if any(v is not None for v in vals):
                ax.plot(
                    [x for x, v in zip(xs, vals) if v is not None],
                    [float(v) for v in vals if v is not None],
                    linestyle="--",
                    marker=".",
                    alpha=0.82,
                    color=col_hex,
                    label=lbl,
                )
        ax.set_xticks(xs)
        ax.set_xticklabels([p["run_id"].replace("run_", "")[-6:] for p in pts], rotation=28, fontsize=8)
        ax.set_ylim(1.0, 5.05)
        ax.set_ylabel("Score (1-5)")
        ax.set_title("Cross-Version Evaluation Trend")
        ax.grid(True, linestyle=":", alpha=0.45)
        ax.legend(loc="lower right", fontsize=8, ncol=3)
        self.trend_fig.tight_layout()
        self.trend_canvas.draw_idle()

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
