"""Reusable PySide6 widgets: drag-and-drop zones, built-in audio player, and radar chart."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Tuple

import matplotlib
import numpy as np
from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

matplotlib.use("QtAgg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

AUDIO_EXTS = {".wav", ".mp3", ".flac", ".m4a", ".ogg", ".aac", ".opus"}
AUDIO_FILTER = "音频文件 (*.wav *.mp3 *.flac *.m4a *.ogg *.aac *.opus);;所有文件 (*.*)"


def _fmt_ms(ms: int) -> str:
    sec = max(0, ms // 1000)
    return f"{sec // 60:02d}:{sec % 60:02d}"


class AudioPlayerBar(QFrame):
    """Shared audio player bar allowing instant auditioning of any audio clip inside the desktop app."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.player = QMediaPlayer(self)
        self.audio_out = QAudioOutput(self)
        self.audio_out.setVolume(0.95)
        self.player.setAudioOutput(self.audio_out)

        self._seeking = False
        self._current_path: Optional[str] = None
        self._pending_seek_ms: int = 0

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(10)

        self.btn_toggle = QPushButton("播放")
        self.btn_toggle.setObjectName("MiniBtn")
        self.btn_toggle.setFixedWidth(64)
        self.btn_toggle.clicked.connect(self.toggle_play)

        self.btn_stop = QPushButton("停止")
        self.btn_stop.setObjectName("MiniBtn")
        self.btn_stop.setFixedWidth(56)
        self.btn_stop.clicked.connect(self.stop)

        self.lbl_now = QLabel("未选择试听音频（点击任意样本旁的【听】即可边听边看分）")
        self.lbl_now.setObjectName("SubHint")
        self.lbl_now.setMinimumWidth(220)

        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 0)
        self.slider.sliderPressed.connect(lambda: setattr(self, "_seeking", True))
        self.slider.sliderReleased.connect(self._on_seek_release)

        self.lbl_time = QLabel("00:00 / 00:00")
        self.lbl_time.setObjectName("SubHint")
        self.lbl_time.setFixedWidth(92)
        self.lbl_time.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        lay.addWidget(self.btn_toggle)
        lay.addWidget(self.btn_stop)
        lay.addWidget(self.lbl_now, 2)
        lay.addWidget(self.slider, 3)
        lay.addWidget(self.lbl_time)

        self.player.positionChanged.connect(self._on_pos)
        self.player.durationChanged.connect(self._on_dur)
        self.player.playbackStateChanged.connect(self._on_state)

    def play_file(self, path: str, label: Optional[str] = None, start_sec: float = 0.0) -> None:
        p = Path(path)
        if not p.exists():
            return
        self._current_path = str(p.resolve())
        self._pending_seek_ms = max(0, int(start_sec * 1000))
        self.player.stop()
        self.player.setSource(QUrl.fromLocalFile(self._current_path))
        self.player.play()
        if self._pending_seek_ms > 0:
            self.player.setPosition(self._pending_seek_ms)
        sec_hint = f"（从 {int(start_sec)}s 起）" if start_sec > 0.1 else ""
        self.lbl_now.setText(f"正在试听：{label or p.name}{sec_hint}")
        self.lbl_now.setStyleSheet("color: #1D4ED8; font-weight: 600;")

    def toggle_play(self) -> None:
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        elif self._current_path:
            self.player.play()

    def stop(self) -> None:
        self.player.stop()
        self.btn_toggle.setText("播放")

    def _on_seek_release(self) -> None:
        self._seeking = False
        self.player.setPosition(self.slider.value())

    def _on_pos(self, pos: int) -> None:
        if not self._seeking:
            self.slider.setValue(pos)
        dur = self.player.duration()
        self.lbl_time.setText(f"{_fmt_ms(pos)} / {_fmt_ms(dur)}")

    def _on_dur(self, dur: int) -> None:
        self.slider.setRange(0, max(0, dur))
        if self._pending_seek_ms > 0 and dur > 0:
            target = min(self._pending_seek_ms, max(0, dur - 200))
            self._pending_seek_ms = 0
            self.player.setPosition(target)
        self.lbl_time.setText(f"{_fmt_ms(self.player.position())} / {_fmt_ms(dur)}")

    def _on_state(self, state) -> None:
        if state == QMediaPlayer.PlayingState:
            self.btn_toggle.setText("暂停")
        else:
            self.btn_toggle.setText("播放")


class SingleAudioDropCard(QFrame):
    """Drag-and-drop card dedicated to the source reference audio (Mode 1)."""

    play_requested = Signal(str, str)
    changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("SourceCard")
        self.setAcceptDrops(True)
        self._path: Optional[str] = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(6)

        top = QHBoxLayout()
        title = QLabel("原声基准（拖放 1 个原声）")
        title.setStyleSheet("font-weight: 700; color: #854D0E; background: transparent;")
        self.btn_pick = QPushButton("选择")
        self.btn_pick.setObjectName("MiniBtn")
        self.btn_pick.clicked.connect(self._browse)
        self.btn_play = QPushButton("听")
        self.btn_play.setObjectName("MiniBtn")
        self.btn_play.setFixedWidth(34)
        self.btn_play.setToolTip("试听原声")
        self.btn_play.setEnabled(False)
        self.btn_play.clicked.connect(self._emit_play)
        self.btn_clear = QPushButton("删")
        self.btn_clear.setObjectName("MiniBtn")
        self.btn_clear.setFixedWidth(34)
        self.btn_clear.setToolTip("清空原声")
        self.btn_clear.setEnabled(False)
        self.btn_clear.clicked.connect(self.clear)

        top.addWidget(title, 1)
        top.addWidget(self.btn_pick)
        top.addWidget(self.btn_play)
        top.addWidget(self.btn_clear)

        self.lbl_file = QLabel("尚未拖入原声 — 拖入后将自动测【去原声彻底度 + F0 语调保真 + 原声天花板参照线】")
        self.lbl_file.setWordWrap(True)
        self.lbl_file.setStyleSheet("font-size: 12px; color: #713F12; background: transparent;")

        lay.addLayout(top)
        lay.addWidget(self.lbl_file)

    @property
    def file_path(self) -> Optional[str]:
        return self._path

    def set_file(self, path: str) -> None:
        p = Path(path)
        if not p.is_file() or p.suffix.lower() not in AUDIO_EXTS:
            return
        self._path = str(p.resolve())
        self.lbl_file.setText(f"已加载原声：{p.name}   ({p.parent})")
        self.btn_play.setEnabled(True)
        self.btn_clear.setEnabled(True)
        self.changed.emit()

    def clear(self) -> None:
        self._path = None
        self.lbl_file.setText("尚未拖入原声 — 拖入后将自动测【去原声彻底度 + F0 语调保真 + 原声天花板参照线】")
        self.btn_play.setEnabled(False)
        self.btn_clear.setEnabled(False)
        self.changed.emit()

    def _browse(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(self, "选择原声音频", "", AUDIO_FILTER)
        if fp:
            self.set_file(fp)

    def _emit_play(self) -> None:
        if self._path:
            self.play_requested.emit(self._path, f"原声基准 ({Path(self._path).name})")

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
        for url in event.mimeData().urls():
            p = Path(url.toLocalFile())
            if p.is_file() and p.suffix.lower() in AUDIO_EXTS:
                self.set_file(str(p))
                break


class MultiAudioDropList(QFrame):
    """Drag-and-drop list for multiple voice-converted audio clips (supports inline rename & audition)."""

    play_requested = Signal(str, str)
    changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self._paths: List[str] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(6)

        hdr = QHBoxLayout()
        lbl = QLabel("待测变声（拖入多文件或目录）")
        lbl.setStyleSheet("font-weight: 700; color: #0F172A; background: transparent;")
        self.btn_add = QPushButton("+ 添加")
        self.btn_add.setObjectName("MiniBtn")
        self.btn_add.clicked.connect(self._browse)
        self.btn_clear = QPushButton("清空")
        self.btn_clear.setObjectName("MiniBtn")
        self.btn_clear.clicked.connect(self.clear)
        hdr.addWidget(lbl, 1)
        hdr.addWidget(self.btn_add)
        hdr.addWidget(self.btn_clear)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["显示名称（双击可改）", "试听", "移除"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Fixed)
        self.table.setColumnWidth(1, 64)
        self.table.setColumnWidth(2, 52)
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(150)
        self.table.setAlternatingRowColors(True)

        self.hint = QLabel("提示：可同时选中多个音频拖进上方表格，双击名称可改为“方案A / 竞品B”方便看报告。")
        self.hint.setObjectName("SubHint")
        self.hint.setWordWrap(True)

        lay.addLayout(hdr)
        lay.addWidget(self.table, 1)
        lay.addWidget(self.hint)

    def add_paths(self, paths: List[str]) -> None:
        existing = {str(Path(p).resolve()) for p in self._paths}
        added = False
        for raw in paths:
            p = Path(raw)
            candidates = (
                [f for f in sorted(p.iterdir()) if f.is_file() and f.suffix.lower() in AUDIO_EXTS]
                if p.is_dir()
                else ([p] if p.is_file() and p.suffix.lower() in AUDIO_EXTS else [])
            )
            for f in candidates:
                res = str(f.resolve())
                if res in existing:
                    continue
                existing.add(res)
                self._paths.append(res)
                self._append_row(res, f.stem)
                added = True
        if added:
            self.changed.emit()

    def _append_row(self, path: str, display_name: str) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        item = QTableWidgetItem(display_name)
        item.setToolTip(path)
        item.setData(Qt.UserRole, path)
        self.table.setItem(row, 0, item)

        btn_p = QPushButton("听")
        btn_p.setObjectName("MiniBtn")
        btn_p.clicked.connect(lambda _=False, p=path: self._play_by_path(p))
        self.table.setCellWidget(row, 1, btn_p)

        btn_d = QPushButton("删")
        btn_d.setObjectName("MiniBtn")
        btn_d.clicked.connect(lambda _=False, p=path: self._remove_by_path(p))
        self.table.setCellWidget(row, 2, btn_d)

    def _play_by_path(self, path: str) -> None:
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if it and it.data(Qt.UserRole) == path:
                self.play_requested.emit(path, it.text().strip() or Path(path).name)
                return

    def _remove_by_path(self, path: str) -> None:
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if it and it.data(Qt.UserRole) == path:
                self.table.removeRow(r)
                if path in self._paths:
                    self._paths.remove(path)
                self.changed.emit()
                return

    def get_items(self) -> List[Tuple[str, str]]:
        """Return list of (file_path, display_name)."""
        out: List[Tuple[str, str]] = []
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if it:
                p = str(it.data(Qt.UserRole))
                name = it.text().strip() or Path(p).stem
                out.append((p, name))
        return out

    def clear(self) -> None:
        self.table.setRowCount(0)
        self._paths.clear()
        self.changed.emit()

    def _browse(self) -> None:
        fps, _ = QFileDialog.getOpenFileNames(self, "添加待测变声音频", "", AUDIO_FILTER)
        if fps:
            self.add_paths(fps)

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
        self.add_paths([u.toLocalFile() for u in event.mimeData().urls()])


class RadarChartWidget(QWidget):
    """Embedded Matplotlib radar chart comparing samples across the 4 capability groups."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.fig = plt.Figure(figsize=(4.4, 3.6), dpi=100, facecolor="#FFFFFF")
        self.canvas = FigureCanvas(self.fig)
        lay.addWidget(self.canvas)
        self.show_empty()

    def show_empty(self) -> None:
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        ax.axis("off")
        ax.text(0.5, 0.5, "运行评测后此处生成\n多维度能力雷达图", ha="center", va="center", color="#94A3B8", fontsize=11)
        self.canvas.draw()

    def plot_results(self, results: list) -> None:
        from ..scoring import GROUP_META

        self.fig.clear()
        ax = self.fig.add_subplot(111, polar=True)
        short_labels = {
            "naturalness": "自然度\n与听感",
            "acoustic": "声学重建\n与抗噪",
            "intelligibility": "清晰度\n不吞字",
            "stability": "稳定·去原声\n与韵律",
        }
        keys = [k for k, _, _ in GROUP_META]
        labels = [short_labels.get(k, lbl) for k, lbl, _ in GROUP_META]
        n = len(labels)
        angles = np.linspace(0, 2 * np.pi, n, endpoint=False).tolist()
        angles += angles[:1]

        ax.set_theta_offset(np.pi / 2)
        ax.set_theta_direction(-1)
        ax.set_thetagrids(np.degrees(angles[:-1]), labels, fontsize=8.5, fontweight="bold", color="#334155")
        ax.tick_params(axis="x", pad=12)
        ax.set_ylim(1.0, 5.0)
        ax.set_yticks([2.0, 3.0, 4.0, 5.0])
        ax.set_yticklabels(["2", "3", "4", "5"], fontsize=7.5, color="#64748B")
        ax.grid(color="#CBD5E1", linestyle="--", linewidth=0.7)

        palette = ["#2563EB", "#059669", "#D97706", "#7C3AED", "#DC2626", "#0891B2"]
        vc_idx = 0
        for r in results:
            vals = [float(r.dim_scores.get(k) or 1.0) for k in keys]
            vals += vals[:1]
            if r.is_source:
                ax.plot(angles, vals, linestyle="--", linewidth=2.0, color="#64748B", label=r.name)
            else:
                color = palette[vc_idx % len(palette)]
                ax.plot(angles, vals, linewidth=2.2, color=color, label=r.name)
                ax.fill(angles, vals, color=color, alpha=0.12)
                vc_idx += 1

        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.24), ncol=2, frameon=False, fontsize=8.5)
        self.fig.subplots_adjust(top=0.84, bottom=0.29, left=0.24, right=0.76)
        self.canvas.draw()
