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
        lbl = QLabel("历史评测归档")
        lbl.setObjectName("SectionTitle")
        hint = QLabel("每次评测自动保存快照；按 Ctrl 选中 2 条可做跨版本回归对比")
        hint.setObjectName("SubHint")
        title_col.addWidget(lbl)
        title_col.addWidget(hint)

        btn_ref = QPushButton("刷新")
        btn_ref.setObjectName("MiniBtn")
        btn_ref.clicked.connect(self.refresh)
        btn_diff = QPushButton("对比选中的 2 个版本")
        btn_diff.setObjectName("PrimaryBtn")
        btn_diff.setFixedHeight(34)
        btn_diff.clicked.connect(self._compare_selected)
        btn_copy = QPushButton("复制 AI 日志")
        btn_copy.setObjectName("TonalBtn")
        btn_copy.setFixedHeight(34)
        btn_copy.clicked.connect(self._copy_md)
        btn_del = QPushButton("删除")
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
        self.table.setHorizontalHeaderLabels(["时间", "模式", "最佳样本", "评级", "最高分", "摘要"])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        for c, w in [(0, 140), (1, 82), (2, 130), (3, 52), (4, 68)]:
            self.table.setColumnWidth(c, w)
        self.table.itemSelectionChanged.connect(self._on_select_single)

        self.viewer = QTextBrowser()
        self.viewer.setPlainText("点击左侧任意一条历史记录查看结构化日志；按住 Ctrl 选 2 条后点击【对比选中的 2 个版本】。")

        splitter.addWidget(self.table)
        splitter.addWidget(self.viewer)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        lay.addWidget(splitter, 1)

    def refresh(self) -> None:
        self._entries = list_history()
        self.table.setRowCount(len(self._entries))
        for i, e in enumerate(self._entries):
            mode_cn = "原声vs变声" if e.get("mode") == "source_vs_vcs" else "多变声PK"
            vals = [
                str(e.get("timestamp", "")),
                mode_cn,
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
            QMessageBox.information(self, "提示", "请按住 Ctrl 键在左侧恰好选中 2 条历史记录，再点击跨版本对比。")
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
            QMessageBox.information(self, "提示", "右侧暂无可复制的日志内容。")
            return
        QApplication.clipboard().setText(self._current_md)
        QMessageBox.information(self, "已复制", "已复制到剪贴板，可直接粘贴给 AI 编程助手定位版本涨跌与异常原因。")

    def _delete_selected(self) -> None:
        ids = self._selected_run_ids()
        if not ids:
            return
        if QMessageBox.question(self, "确认删除", f"确定删除选中的 {len(ids)} 条历史记录吗？") != QMessageBox.Yes:
            return
        for rid in ids:
            delete_history_run(rid)
        self.refresh()
