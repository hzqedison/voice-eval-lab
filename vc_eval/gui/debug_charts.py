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
        bar.addWidget(QLabel("点击曲线上任意时间点，自动从该秒跳转试听样本："))
        self.cmb_play_target = QComboBox()
        self.cmb_play_target.setMinimumWidth(180)
        bar.addWidget(self.cmb_play_target)
        bar.addStretch(1)
        lay.addLayout(bar)

        self.fig = plt.Figure(figsize=(7.2, 4.2), dpi=100, facecolor="#FFFFFF")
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
            "运行评测后此处生成【秒级自然度 & 音色稳定波动曲线】\n点击低谷处可直接跳到那一秒复听排障",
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
        ax1 = self.fig.add_subplot(211)
        ax2 = self.fig.add_subplot(212, sharex=ax1)

        palette = ["#1A73E8", "#1E8E3E", "#F9AB00", "#9334E6", "#D93025", "#00897B"]
        vc_i = 0
        has_ut = False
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
                ax1.plot(xs, ys, linestyle=ls, marker="o", markersize=3.8, linewidth=1.8, color=color, label=r.name)
                mean_y = float(np.mean(ys))
                for x, y in zip(xs, ys):
                    if y < 2.2 or (y - mean_y) <= -0.45:
                        ax1.scatter([x], [y], color="#D93025", marker="x", s=50, zorder=5)

            sp = r.timelines.get("timbre") or []
            if sp:
                has_spk = True
                xs = [(p["start"] + p["end"]) / 2.0 for p in sp]
                ys = [p["sim"] for p in sp]
                ax2.plot(xs, ys, linestyle=ls, marker="s", markersize=3.2, linewidth=1.8, color=color, label=r.name)
                for x, y in zip(xs, ys):
                    if y < 0.72:
                        ax2.scatter([x], [y], color="#D93025", marker="x", s=50, zorder=5)

        for ax in (ax1, ax2):
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.spines["left"].set_color("#DADCE0")
            ax.spines["bottom"].set_color("#DADCE0")
            ax.tick_params(colors="#5F6368", labelsize=8)
            ax.grid(True, axis="y", color="#F1F3F4", linestyle="-", linewidth=0.9)

        ax1.set_title("自然度时间轴 (UTMOSv2 · 红叉为异常低谷)", fontsize=9.5, fontweight="bold", color="#202124", loc="left")
        ax1.set_ylabel("分值", fontsize=8.5, color="#5F6368")
        ax1.set_ylim(1.0, 5.0)
        if has_ut:
            ax1.legend(loc="upper right", fontsize=8, frameon=False)
        else:
            ax1.text(0.5, 0.5, "未启用 UTMOSv2", ha="center", va="center", transform=ax1.transAxes, color="#80868B")

        ax2.set_title("音色一致性时间轴 (CAM++ · 低于 0.72 标记漂移)", fontsize=9.5, fontweight="bold", color="#202124", loc="left")
        ax2.set_xlabel("时间 (秒) · 单击曲线任意位置跳转试听", fontsize=8.5, color="#5F6368")
        ax2.set_ylabel("相似度", fontsize=8.5, color="#5F6368")
        ax2.set_ylim(0.45, 1.02)
        ax2.axhline(0.72, color="#D93025", linestyle=":", linewidth=1.0, alpha=0.65)
        if not has_spk:
            ax2.text(0.5, 0.5, "未启用 CAM++ 或音频短于 5 秒", ha="center", va="center", transform=ax2.transAxes, color="#80868B")

        self.fig.tight_layout(pad=1.2)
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
        bar.addWidget(QLabel("对比样本 A："))
        self.cmb_a = QComboBox()
        self.cmb_a.setMinimumWidth(150)
        bar.addWidget(self.cmb_a)
        bar.addWidget(QLabel("对比样本 B："))
        self.cmb_b = QComboBox()
        self.cmb_b.setMinimumWidth(150)
        bar.addWidget(self.cmb_b)
        btn_draw = QPushButton("刷新梅尔频谱对比")
        btn_draw.setObjectName("MiniBtn")
        btn_draw.clicked.connect(self.render_selected)
        bar.addWidget(btn_draw)
        bar.addStretch(1)
        lay.addLayout(bar)

        self.fig = plt.Figure(figsize=(7.2, 4.2), dpi=100, facecolor="#FFFFFF")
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
            "评测完成后点击【刷新梅尔频谱对比】\n可直观排查高频截断发闷、周期电音条纹与静音底噪",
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
                ax.set_title(f"{name} — 梅尔频谱 (0~8kHz，上方暗=高频闷，底噪亮=降噪不净)", fontsize=9, fontweight="bold")
                ax.set_ylabel("Hz", fontsize=8)
                if idx < n:
                    ax.set_xlabel("")
                else:
                    ax.set_xlabel("时间 (秒)", fontsize=8.5)
            except Exception as exc:
                ax.axis("off")
                ax.text(0.5, 0.5, f"频谱渲染失败: {exc}", ha="center", va="center", color="#DC2626")

        self.fig.tight_layout(pad=1.1)
        self.canvas.draw()
