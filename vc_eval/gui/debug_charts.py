"""R&D debugging visualizers: clickable timeline quality curves & side-by-side Mel-spectrogram comparison."""

from __future__ import annotations

from typing import List

import librosa
import librosa.display
import matplotlib
import numpy as np
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

matplotlib.use("QtAgg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas

from ..audio_io import load_audio_multi
from ..i18n import tr
from ..scoring import SampleEvalResult

plt.rcParams["font.sans-serif"] = ["PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


class TimelineChartWidget(QWidget):
    """Dual-track timeline (UTMOSv2 naturalness + CAM++ timbre consistency). Click anywhere to seek & audition."""

    seek_play_requested = Signal(str, str, float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._results: List[SampleEvalResult] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(6)

        bar = QHBoxLayout()
        bar.addWidget(QLabel(tr("tl.hint")))
        self.cmb_play_target = QComboBox()
        self.cmb_play_target.setMinimumWidth(180)
        bar.addWidget(self.cmb_play_target)
        bar.addStretch(1)
        lay.addLayout(bar)

        self.fig = plt.Figure(figsize=(7.2, 5.2), dpi=100, facecolor="#FFFFFF")
        self.canvas = FigureCanvas(self.fig)
        self.canvas.mpl_connect("button_press_event", self._on_click)
        lay.addWidget(self.canvas, 1)
        self.show_empty()

    def show_empty(self) -> None:
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        ax.axis("off")
        ax.text(
            0.5,
            0.5,
            tr("tl.empty"),
            ha="center",
            va="center",
            color="#94A3B8",
            fontsize=10.5,
        )
        self.canvas.draw()

    def plot_timelines(self, results: List[SampleEvalResult]) -> None:
        self._results = results
        self.cmb_play_target.clear()
        for r in results:
            self.cmb_play_target.addItem(r.name, r.path)
        # Prefer first non-source VC sample as default click-to-audition target
        for idx, r in enumerate(results):
            if not r.is_source:
                self.cmb_play_target.setCurrentIndex(idx)
                break

        self.fig.clear()
        ax1 = self.fig.add_subplot(311)
        ax_cl = self.fig.add_subplot(312, sharex=ax1)
        ax2 = self.fig.add_subplot(313, sharex=ax1)

        palette = ["#1A73E8", "#1E8E3E", "#F9AB00", "#9334E6", "#D93025", "#00897B"]
        vc_i = 0
        has_ut = False
        has_cl = False
        has_spk = False

        for r in results:
            color = "#80868B" if r.is_source else palette[vc_i % len(palette)]
            ls = "--" if r.is_source else "-"
            if not r.is_source:
                vc_i += 1

            ut = r.timelines.get("utmos") or []
            if ut:
                has_ut = True
                xs = [(p["start"] + p["end"]) / 2.0 for p in ut]
                ys = [p["score"] for p in ut]
                ax1.plot(xs, ys, linestyle=ls, marker="o", markersize=3.6, linewidth=1.7, color=color, label=r.name)
                mean_y = float(np.mean(ys))
                for x, y in zip(xs, ys):
                    if y < 2.2 or (y - mean_y) <= -0.45:
                        ax1.scatter([x], [y], color="#D93025", marker="x", s=48, zorder=5)

            cl = r.timelines.get("clarity") or []
            if cl:
                has_cl = True
                xs = [(p["start"] + p["end"]) / 2.0 for p in cl]
                ys = [p["score"] for p in cl]
                ax_cl.plot(xs, ys, linestyle=ls, linewidth=1.35, color=color, alpha=0.9, label=r.name)
                for pt, x, y in zip(cl, xs, ys):
                    if y < 2.2 or float(pt.get("smear_pct") or 0.0) >= 25.0:
                        ax_cl.scatter([x], [y], color="#D93025", marker="x", s=42, zorder=5)

            sp = r.timelines.get("timbre") or []
            if sp:
                has_spk = True
                xs = [(p["start"] + p["end"]) / 2.0 for p in sp]
                ys = [p["sim"] for p in sp]
                ax2.plot(xs, ys, linestyle=ls, marker="s", markersize=3.0, linewidth=1.7, color=color, label=r.name)
                for x, y in zip(xs, ys):
                    if y < 0.72:
                        ax2.scatter([x], [y], color="#D93025", marker="x", s=48, zorder=5)

        for ax in (ax1, ax_cl, ax2):
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.spines["left"].set_color("#DADCE0")
            ax.spines["bottom"].set_color("#DADCE0")
            ax.tick_params(colors="#5F6368", labelsize=8)
            ax.grid(True, axis="y", color="#F1F3F4", linestyle="-", linewidth=0.9)

        ax1.set_title(tr("tl.utmos_title"), fontsize=9.2, fontweight="bold", color="#202124", loc="left")
        ax1.set_ylabel(tr("tl.utmos_ylabel"), fontsize=8.5, color="#5F6368")
        ax1.set_ylim(1.0, 5.0)
        if has_ut:
            ax1.legend(loc="upper right", fontsize=8, frameon=False)
        else:
            ax1.text(0.5, 0.5, tr("tl.utmos_disabled"), ha="center", va="center", transform=ax1.transAxes, color="#80868B")

        ax_cl.set_title(tr("tl.clarity_title"), fontsize=9.2, fontweight="bold", color="#202124", loc="left")
        ax_cl.set_ylabel(tr("tl.clarity_ylabel"), fontsize=8.5, color="#5F6368")
        ax_cl.set_ylim(0.9, 5.1)
        ax_cl.axhline(2.2, color="#D93025", linestyle=":", linewidth=1.0, alpha=0.65)
        if not has_cl:
            ax_cl.text(0.5, 0.5, tr("tl.clarity_disabled"), ha="center", va="center", transform=ax_cl.transAxes, color="#80868B")

        ax2.set_title(tr("tl.timbre_title"), fontsize=9.2, fontweight="bold", color="#202124", loc="left")
        ax2.set_xlabel(tr("tl.xlabel"), fontsize=8.5, color="#5F6368")
        ax2.set_ylabel(tr("tl.timbre_ylabel"), fontsize=8.5, color="#5F6368")
        ax2.set_ylim(0.45, 1.02)
        ax2.axhline(0.72, color="#D93025", linestyle=":", linewidth=1.0, alpha=0.65)
        if not has_spk:
            ax2.text(0.5, 0.5, tr("tl.timbre_disabled"), ha="center", va="center", transform=ax2.transAxes, color="#80868B")

        self.fig.tight_layout(pad=1.0)
        self.canvas.draw()

    def _on_click(self, event) -> None:
        if event.xdata is None or not self._results:
            return
        idx = self.cmb_play_target.currentIndex()
        if idx < 0:
            return
        path = self.cmb_play_target.itemData(idx)
        name = self.cmb_play_target.itemText(idx)
        sec = max(0.0, float(event.xdata) - 1.0)  # Lead 1s before the clicked dip for context
        if path:
            self.seek_play_requested.emit(str(path), str(name), sec)


class SpectrogramCompareWidget(QWidget):
    """Side-by-side Mel-Spectrogram comparison (0~8kHz) to inspect muffling, noise floor, or vocoder banding."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._results: List[SampleEvalResult] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(6)

        bar = QHBoxLayout()
        bar.addWidget(QLabel(tr("mel.sample_a")))
        self.cmb_a = QComboBox()
        self.cmb_a.setMinimumWidth(150)
        bar.addWidget(self.cmb_a)
        bar.addWidget(QLabel(tr("mel.sample_b")))
        self.cmb_b = QComboBox()
        self.cmb_b.setMinimumWidth(150)
        bar.addWidget(self.cmb_b)
        btn_draw = QPushButton(tr("mel.refresh"))
        btn_draw.setObjectName("MiniBtn")
        btn_draw.clicked.connect(self.render_selected)
        bar.addWidget(btn_draw)
        bar.addStretch(1)
        lay.addLayout(bar)

        self.fig = plt.Figure(figsize=(7.2, 5.2), dpi=100, facecolor="#FFFFFF")
        self.canvas = FigureCanvas(self.fig)
        lay.addWidget(self.canvas, 1)
        self.show_empty()

    def show_empty(self) -> None:
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        ax.axis("off")
        ax.text(
            0.5,
            0.5,
            tr("mel.empty"),
            ha="center",
            va="center",
            color="#94A3B8",
            fontsize=10.5,
        )
        self.canvas.draw()

    def set_results(self, results: List[SampleEvalResult]) -> None:
        self._results = results
        self.cmb_a.clear()
        self.cmb_b.clear()
        for r in results:
            self.cmb_a.addItem(r.name, r.path)
            self.cmb_b.addItem(r.name, r.path)
        if len(results) >= 2:
            self.cmb_a.setCurrentIndex(0)
            self.cmb_b.setCurrentIndex(1)
        self.show_empty()

    def render_selected(self) -> None:
        if not self._results:
            return
        ia = self.cmb_a.currentIndex()
        ib = self.cmb_b.currentIndex()
        pairs = []
        if ia >= 0:
            pairs.append((self.cmb_a.itemText(ia), self.cmb_a.itemData(ia)))
        if ib >= 0 and ib != ia:
            pairs.append((self.cmb_b.itemText(ib), self.cmb_b.itemData(ib)))
        if not pairs:
            return

        self.fig.clear()
        n = len(pairs)
        for idx, (name, path) in enumerate(pairs, 1):
            ax = self.fig.add_subplot(n, 1, idx)
            try:
                _, wav_16k, _, _ = load_audio_multi(str(path))
                S = librosa.feature.melspectrogram(y=wav_16k, sr=16000, n_fft=1024, hop_length=256, n_mels=80, fmax=8000)
                S_db = librosa.power_to_db(S, ref=np.max)
                librosa.display.specshow(S_db, sr=16000, hop_length=256, x_axis="time", y_axis="mel", fmax=8000, ax=ax, cmap="magma")
                ax.set_title(tr("mel.plot_title", name=name), fontsize=9, fontweight="bold")
                ax.set_ylabel("Hz", fontsize=8)
                if idx < n:
                    ax.set_xlabel("")
                else:
                    ax.set_xlabel(tr("mel.xlabel"), fontsize=8.5)
            except Exception as exc:
                ax.axis("off")
                ax.text(0.5, 0.5, f"频谱渲染失败: {exc}", ha="center", va="center", color="#DC2626")

        self.fig.tight_layout(pad=1.1)
        self.canvas.draw()
