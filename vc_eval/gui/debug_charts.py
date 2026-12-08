"""R&D debugging visualizers: clickable timeline quality curves & side-by-side Mel-spectrogram comparison."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import librosa
import librosa.display
import matplotlib
import numpy as np
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

matplotlib.use("QtAgg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas

from ..audio_io import load_audio_multi
from ..i18n import get_ui_language, tr
from ..scoring import SampleEvalResult

plt.rcParams["font.sans-serif"] = ["PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def _fmt_tl_sec(sec: float) -> str:
    ms_tot = max(0, int(round(float(sec) * 1000.0)))
    s = ms_tot // 1000
    rem = ms_tot % 1000
    return f"{s // 60:02d}:{s % 60:02d}.{rem:03d}"


class _HorizontalStripScrollArea(QScrollArea):
    """Single-row horizontal strip that reserves dedicated clearance when its scrollbar appears."""

    def __init__(self, content_height: int, scrollbar_extra: int = 12, parent=None) -> None:
        super().__init__(parent)
        self._content_height = int(content_height)
        self._scrollbar_extra = int(scrollbar_extra)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setStyleSheet("QScrollArea{border:none;background:transparent;}")
        self.horizontalScrollBar().rangeChanged.connect(self._sync_height)
        self.setFixedHeight(self._content_height)

    def _sync_height(self, _min_v: int = 0, max_v: Optional[int] = None) -> None:
        if max_v is None:
            max_v = self.horizontalScrollBar().maximum()
        need_bar = int(max_v) > 0
        target_h = self._content_height + (self._scrollbar_extra if need_bar else 0)
        if self.height() != target_h:
            self.setFixedHeight(target_h)

    def refresh_clearance(self) -> None:
        self._sync_height(0, self.horizontalScrollBar().maximum())

    def wheelEvent(self, event) -> None:
        hb = self.horizontalScrollBar()
        if hb.maximum() > 0:
            delta = event.angleDelta().x() or event.angleDelta().y()
            if delta:
                hb.setValue(hb.value() - int(delta * 0.6))
                event.accept()
                return
        super().wheelEvent(event)


class _PillMainBtn(QPushButton):
    double_clicked = Signal()
    right_clicked = Signal()

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.double_clicked.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.RightButton:
            self.right_clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class _SamplePill(QFrame):
    """Interactive sample pill: click=in-place switch & highlight, eye/right-click=hide/show, double-click=solo."""

    hovered = Signal(str)
    unhovered = Signal(str)
    switch_play_requested = Signal(str)
    toggled_visibility = Signal(str)
    solo_requested = Signal(str)

    def __init__(self, sample_name: str, color: str, index_num: int = 1, is_source: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.sample_name = sample_name
        self.color = color
        self.index_num = index_num
        self.is_source = is_source
        self._visible = True
        self._focused = False
        self._playing = False
        self._suppress_next_click = False

        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.setInterval(190)
        self._click_timer.timeout.connect(lambda: self.switch_play_requested.emit(self.sample_name))

        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 0, 2, 0)
        lay.setSpacing(1)

        self.btn_main = _PillMainBtn(f"{index_num} ● {sample_name}")
        self.btn_main.setCursor(Qt.PointingHandCursor)
        self.btn_main.setToolTip(tr("tl.pill_tip"))
        self.btn_main.setFixedHeight(26)
        self.btn_main.clicked.connect(self._on_main_clicked)
        self.btn_main.double_clicked.connect(self._on_main_dblclick)
        self.btn_main.right_clicked.connect(lambda: self.toggled_visibility.emit(self.sample_name))

        self.btn_eye = QPushButton("👁")
        self.btn_eye.setCursor(Qt.PointingHandCursor)
        self.btn_eye.setFixedSize(24, 24)
        self.btn_eye.setToolTip("显示/隐藏该曲线 (也可右键胶囊)")
        self.btn_eye.clicked.connect(lambda: self.toggled_visibility.emit(self.sample_name))

        lay.addWidget(self.btn_main)
        lay.addWidget(self.btn_eye)
        self.set_state(visible=True, focused=False, playing=False)

    def set_state(self, visible: bool, focused: bool, playing: bool = False) -> None:
        self._visible = bool(visible)
        self._focused = bool(focused) and self._visible
        self._playing = bool(playing) and self._visible
        mark = "▶" if self._playing else "●"
        self.btn_main.setText(f"{self.index_num} {mark} {self.sample_name}")
        self.btn_eye.setText("👁" if self._visible else "⊘")

        if not self._visible:
            self.btn_main.setStyleSheet(
                "QPushButton{background:#F1F3F4;color:#9AA0A6;border:1px dashed #DADCE0;"
                "border-radius:13px;padding:2px 9px;font-size:11.5px;text-decoration:line-through;}"
            )
            self.btn_eye.setStyleSheet(
                "QPushButton{background:#F1F3F4;color:#9AA0A6;border:1px solid #DADCE0;font-size:12px;"
                "padding:0px;border-radius:12px;font-family:'Segoe UI Emoji','Apple Color Emoji',sans-serif;}"
                "QPushButton:hover{background:#E8EAED;}"
            )
        elif self._focused or self._playing:
            self.btn_main.setStyleSheet(
                f"QPushButton{{background:#EEF4FF;color:#202124;border:2.2px solid {self.color};"
                "border-radius:13px;padding:2px 9px;font-size:11.5px;font-weight:700;}}"
            )
            self.btn_eye.setStyleSheet(
                "QPushButton{background:#E8F0FE;color:#1A73E8;border:1px solid #AECBFA;font-size:12px;"
                "padding:0px;border-radius:12px;font-family:'Segoe UI Emoji','Apple Color Emoji',sans-serif;}"
                "QPushButton:hover{background:#D2E3FC;}"
            )
        else:
            self.btn_main.setStyleSheet(
                f"QPushButton{{background:#FFFFFF;color:#202124;border:1.2px solid {self.color};"
                "border-radius:13px;padding:2px 9px;font-size:11.5px;font-weight:600;}}"
                "QPushButton:hover{background:#F8F9FA;}"
            )
            self.btn_eye.setStyleSheet(
                "QPushButton{background:#FFFFFF;color:#5F6368;border:1px solid #DADCE0;font-size:12px;"
                "padding:0px;border-radius:12px;font-family:'Segoe UI Emoji','Apple Color Emoji',sans-serif;}"
                "QPushButton:hover{background:#F1F3F4;}"
            )

    def _on_main_clicked(self) -> None:
        if self._suppress_next_click:
            self._suppress_next_click = False
            return
        self._click_timer.start()

    def _on_main_dblclick(self) -> None:
        self._click_timer.stop()
        self._suppress_next_click = True
        self.solo_requested.emit(self.sample_name)

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self.hovered.emit(self.sample_name)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self.unhovered.emit(self.sample_name)


class TimelineChartWidget(QWidget):
    """DAW-grade interactive 3-track timeline with anomaly quick-jump, A-B region loop & seamless in-place switch."""

    seek_play_requested = Signal(str, str, float)
    switch_sample_requested = Signal(str, str)
    loop_range_changed = Signal(object)
    toggle_sidebar_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._results: List[SampleEvalResult] = []
        self._axes: tuple = ()
        self._series_artists: Dict[str, Dict[str, Any]] = {}
        self._pills: Dict[str, _SamplePill] = {}
        self._sample_order: List[str] = []
        self._ab_pair: List[str] = []
        self._ab_only_mode: bool = False
        self._anomalies_by_sample: Dict[str, List[Dict[str, Any]]] = {}
        self._anom_buttons: List[tuple[float, QPushButton]] = []
        self._crosshairs: List[Any] = []
        self._play_markers: List[Any] = []
        self._loop_spans: List[Any] = []
        self._pill_hovered_name: Optional[str] = None
        self._chart_hovered_name: Optional[str] = None
        self._last_hover_sec: Optional[float] = None
        self._playhead_sec: Optional[float] = None
        self._playhead_dur_sec: Optional[float] = None
        self._playhead_name: Optional[str] = None
        self._loop_range: Optional[tuple[float, float]] = None
        self._pending_loop_a: Optional[float] = None
        self._drag_start_sec: Optional[float] = None
        self._is_dragging_loop: bool = False
        self._sidebar_collapsed: bool = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)

        # Row 1: Focus mode, active target, A/B compare & loop controls
        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.btn_toggle_sidebar = QPushButton(tr("tl.collapse_side"))
        self.btn_toggle_sidebar.setObjectName("MiniBtn")
        self.btn_toggle_sidebar.clicked.connect(self.toggle_sidebar_requested.emit)
        bar.addWidget(self.btn_toggle_sidebar)

        self.cmb_play_target = QComboBox()
        self.cmb_play_target.setMinimumWidth(145)
        self.cmb_play_target.setMaximumWidth(230)
        self.cmb_play_target.activated.connect(lambda _idx: self.switch_to_sample_name(self.cmb_play_target.currentText()))
        bar.addWidget(self.cmb_play_target)

        self.btn_ab_flip = QPushButton(tr("tl.ab_switch"))
        self.btn_ab_flip.setObjectName("TonalBtn")
        self.btn_ab_flip.clicked.connect(self.toggle_ab_sample)
        bar.addWidget(self.btn_ab_flip)

        self.btn_ab_only = QPushButton(tr("tl.ab_only"))
        self.btn_ab_only.setObjectName("MiniBtn")
        self.btn_ab_only.setCheckable(True)
        self.btn_ab_only.toggled.connect(self.set_ab_only_mode)
        bar.addWidget(self.btn_ab_only)

        self.btn_set_a = QPushButton(tr("tl.set_a"))
        self.btn_set_a.setObjectName("MiniBtn")
        self.btn_set_a.clicked.connect(self.set_loop_point_a)
        bar.addWidget(self.btn_set_a)

        self.btn_set_b = QPushButton(tr("tl.set_b"))
        self.btn_set_b.setObjectName("MiniBtn")
        self.btn_set_b.clicked.connect(self.set_loop_point_b)
        bar.addWidget(self.btn_set_b)

        self.btn_clear_loop = QPushButton(tr("tl.clear_loop"))
        self.btn_clear_loop.setObjectName("MiniBtn")
        self.btn_clear_loop.setEnabled(False)
        self.btn_clear_loop.clicked.connect(self.clear_loop_range)
        bar.addWidget(self.btn_clear_loop)

        bar.addStretch(1)
        self.btn_show_all = QPushButton(tr("tl.show_all"))
        self.btn_show_all.setObjectName("MiniBtn")
        self.btn_show_all.clicked.connect(self.show_all_samples)
        bar.addWidget(self.btn_show_all)
        lay.addLayout(bar)

        # Row 2: Interactive colored sample pills bar (expands cleanly when horizontal scrollbar shows)
        self.pill_scroll = _HorizontalStripScrollArea(content_height=34, scrollbar_extra=12)
        self._pill_host = QWidget()
        self._pill_host.setStyleSheet("background:transparent;")
        self._pill_lay = QHBoxLayout(self._pill_host)
        self._pill_lay.setContentsMargins(0, 2, 0, 2)
        self._pill_lay.setSpacing(6)
        self._pill_lay.addStretch(1)
        self.pill_scroll.setWidget(self._pill_host)
        lay.addWidget(self.pill_scroll)

        # Row 3: Anomaly quick-jump strip (Prev / Next + clickable red-X chips for active sample)
        anom_row = QHBoxLayout()
        anom_row.setSpacing(6)
        anom_row.setAlignment(Qt.AlignVCenter)
        self.btn_prev_anom = QPushButton(tr("tl.prev_anom"))
        self.btn_prev_anom.setObjectName("MiniBtn")
        self.btn_prev_anom.clicked.connect(self.jump_prev_anomaly)
        self.btn_next_anom = QPushButton(tr("tl.next_anom"))
        self.btn_next_anom.setObjectName("MiniBtn")
        self.btn_next_anom.clicked.connect(self.jump_next_anomaly)
        anom_row.addWidget(self.btn_prev_anom, 0, Qt.AlignVCenter)
        anom_row.addWidget(self.btn_next_anom, 0, Qt.AlignVCenter)

        self.anom_scroll = _HorizontalStripScrollArea(content_height=30, scrollbar_extra=12)
        self._anom_host = QWidget()
        self._anom_host.setStyleSheet("background:transparent;")
        self._anom_lay = QHBoxLayout(self._anom_host)
        self._anom_lay.setContentsMargins(0, 2, 0, 2)
        self._anom_lay.setSpacing(5)
        self._anom_lay.addStretch(1)
        self.anom_scroll.setWidget(self._anom_host)
        anom_row.addWidget(self.anom_scroll, 1)
        lay.addLayout(anom_row)

        # Row 4: Compact live numeric hover readout bar
        self.lbl_hover_info = QLabel(tr("tl.hover_idle"))
        self.lbl_hover_info.setMinimumHeight(26)
        self.lbl_hover_info.setStyleSheet(
            "background:#F8F9FA;color:#5F6368;border:1px solid #E8EAED;border-radius:6px;"
            "padding:3px 10px;font-size:11.5px;"
        )
        lay.addWidget(self.lbl_hover_info)

        self.fig = plt.Figure(figsize=(7.2, 4.9), dpi=100, facecolor="#FFFFFF")
        self.canvas = FigureCanvas(self.fig)
        self.canvas.setMouseTracking(True)
        self.canvas.mpl_connect("button_press_event", self._on_mouse_press)
        self.canvas.mpl_connect("motion_notify_event", self._on_mouse_move)
        self.canvas.mpl_connect("button_release_event", self._on_mouse_release)
        self.canvas.mpl_connect("figure_leave_event", self._on_mouse_leave)
        lay.addWidget(self.canvas, 1)
        self.show_empty()

    def _clear_anomalies(self) -> None:
        self._anom_buttons.clear()
        while self._anom_lay.count():
            it = self._anom_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._anom_lay.addStretch(1)

    def _clear_pills(self) -> None:
        self._pills.clear()
        while self._pill_lay.count():
            it = self._pill_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._pill_lay.addStretch(1)

    def show_empty(self) -> None:
        self._axes = ()
        self._series_artists.clear()
        self._sample_order.clear()
        self._ab_pair.clear()
        self._ab_only_mode = False
        self.btn_ab_only.blockSignals(True)
        self.btn_ab_only.setChecked(False)
        self.btn_ab_only.blockSignals(False)
        self._anomalies_by_sample.clear()
        self._crosshairs.clear()
        self._play_markers.clear()
        self._loop_spans.clear()
        self._pill_hovered_name = None
        self._chart_hovered_name = None
        self._last_hover_sec = None
        self._playhead_sec = None
        self._playhead_dur_sec = None
        self._playhead_name = None
        self._loop_range = None
        self._pending_loop_a = None
        self.btn_clear_loop.setEnabled(False)
        self._clear_pills()
        self._clear_anomalies()
        self.lbl_hover_info.setText(tr("tl.hover_idle"))
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        ax.axis("off")
        ax.text(0.5, 0.5, tr("tl.empty"), ha="center", va="center", color="#94A3B8", fontsize=10.5)
        self.canvas.draw()

    @staticmethod
    def _merge_sample_anomalies(raw: List[Dict[str, Any]], gap_sec: float = 0.85) -> List[Dict[str, Any]]:
        if not raw:
            return []
        ordered = sorted(raw, key=lambda x: (float(x["sec"]), -int(x.get("prio", 1))))
        merged: List[Dict[str, Any]] = []
        for it in ordered:
            if not merged or (float(it["sec"]) - float(merged[-1]["sec"])) > gap_sec:
                merged.append(dict(it))
            elif int(it.get("prio", 1)) > int(merged[-1].get("prio", 1)):
                merged[-1]["label"] = it["label"]
                merged[-1]["prio"] = it["prio"]
        return merged

    def plot_timelines(self, results: List[SampleEvalResult]) -> None:
        self._results = results
        self._series_artists.clear()
        self._sample_order = [r.name for r in results]
        self._ab_pair.clear()
        self._ab_only_mode = False
        self.btn_ab_only.blockSignals(True)
        self.btn_ab_only.setChecked(False)
        self.btn_ab_only.blockSignals(False)
        self._anomalies_by_sample.clear()
        self._crosshairs.clear()
        self._play_markers.clear()
        self._loop_spans.clear()
        self._pill_hovered_name = None
        self._chart_hovered_name = None
        self._last_hover_sec = None
        self._playhead_sec = None
        self._playhead_dur_sec = None
        self._playhead_name = None
        self._loop_range = None
        self._pending_loop_a = None
        self.btn_clear_loop.setEnabled(False)
        self._clear_pills()
        self.lbl_hover_info.setText(tr("tl.hover_idle"))

        self.cmb_play_target.clear()
        for r in results:
            self.cmb_play_target.addItem(r.name, r.path)
        for idx, r in enumerate(results):
            if not r.is_source:
                self.cmb_play_target.setCurrentIndex(idx)
                break

        # Seed A/B pair with source/primary VC + top competitor if available
        if len(results) >= 2:
            non_src = [r.name for r in results if not r.is_source]
            if len(non_src) >= 2:
                self._ab_pair = [non_src[0], non_src[1]]
            else:
                self._ab_pair = [results[0].name, results[1].name]
        elif len(results) == 1:
            self._ab_pair = [results[0].name]

        self.fig.clear()
        ax1 = self.fig.add_subplot(311)
        ax_cl = self.fig.add_subplot(312, sharex=ax1)
        ax2 = self.fig.add_subplot(313, sharex=ax1)
        self._axes = (ax1, ax_cl, ax2)

        palette = ["#1A73E8", "#1E8E3E", "#F9AB00", "#9334E6", "#D93025", "#00897B"]
        vc_i = 0
        has_ut = False
        has_cl = False
        has_spk = False
        is_zh = get_ui_language() == "zh"

        # Remove trailing stretch from pill layout before inserting pills
        if self._pill_lay.count() > 0:
            self._pill_lay.takeAt(self._pill_lay.count() - 1)

        for p_idx, r in enumerate(results, start=1):
            color = "#5F6368" if r.is_source else palette[vc_i % len(palette)]
            ls = "--" if r.is_source else "-"
            if not r.is_source:
                vc_i += 1

            pill = _SamplePill(r.name, color=color, index_num=p_idx, is_source=r.is_source)
            pill.hovered.connect(self._on_pill_hover)
            pill.unhovered.connect(self._on_pill_unhover)
            pill.switch_play_requested.connect(self.switch_to_sample_name)
            pill.toggled_visibility.connect(self._on_pill_toggle)
            pill.solo_requested.connect(self._on_pill_solo)
            self._pill_lay.addWidget(pill)
            self._pills[r.name] = pill

            s_lines: List[Any] = []
            s_scats: List[Any] = []
            base_lws: List[float] = []
            raw_anoms: List[Dict[str, Any]] = []

            ut = r.timelines.get("utmos") or []
            ut_pts = [((p["start"] + p["end"]) / 2.0, float(p["score"]), p) for p in ut]
            if ut_pts:
                has_ut = True
                xs = [pt[0] for pt in ut_pts]
                ys = [pt[1] for pt in ut_pts]
                (ln,) = ax1.plot(xs, ys, linestyle=ls, marker="o", markersize=3.5, linewidth=1.7, color=color)
                s_lines.append(ln)
                base_lws.append(1.7)
                mean_y = float(np.mean(ys))
                bad_pts = [(x, y) for x, y in zip(xs, ys) if y < 2.2 or (y - mean_y) <= -0.45]
                if bad_pts:
                    sc = ax1.scatter([p[0] for p in bad_pts], [p[1] for p in bad_pts], color="#D93025", marker="x", s=46, zorder=5)
                    s_scats.append(sc)
                    for bx, _ in bad_pts:
                        raw_anoms.append({"sec": float(bx), "label": "UTMOS低谷" if is_zh else "UTMOS dip", "prio": 2})

            cl = r.timelines.get("clarity") or []
            cl_pts = [((p["start"] + p["end"]) / 2.0, float(p["score"]), p) for p in cl]
            if cl_pts:
                has_cl = True
                xs = [pt[0] for pt in cl_pts]
                ys = [pt[1] for pt in cl_pts]
                (ln,) = ax_cl.plot(xs, ys, linestyle=ls, linewidth=1.4, color=color)
                s_lines.append(ln)
                base_lws.append(1.4)
                bad_cl = [
                    (x, y, raw_p)
                    for (_, _, raw_p), x, y in zip(cl_pts, xs, ys)
                    if y < 2.2 or float(raw_p.get("smear_pct") or 0.0) >= 25.0
                ]
                if bad_cl:
                    sc = ax_cl.scatter([p[0] for p in bad_cl], [p[1] for p in bad_cl], color="#D93025", marker="x", s=42, zorder=5)
                    s_scats.append(sc)
                    for bx, _, rp in bad_cl:
                        sm = float(rp.get("smear_pct") or 0.0)
                        lbl = ("湿糊/痰音" if is_zh else "Smear") if sm >= 25.0 else ("发糊低清晰" if is_zh else "Low clarity")
                        raw_anoms.append({"sec": float(bx), "label": lbl, "prio": 3})

            sp = r.timelines.get("timbre") or []
            sp_pts = [((p["start"] + p["end"]) / 2.0, float(p["sim"]), p) for p in sp]
            if sp_pts:
                has_spk = True
                xs = [pt[0] for pt in sp_pts]
                ys = [pt[1] for pt in sp_pts]
                (ln,) = ax2.plot(xs, ys, linestyle=ls, marker="s", markersize=3.0, linewidth=1.7, color=color)
                s_lines.append(ln)
                base_lws.append(1.7)
                bad_pts = [(x, y) for x, y in zip(xs, ys) if y < 0.72]
                if bad_pts:
                    sc = ax2.scatter([p[0] for p in bad_pts], [p[1] for p in bad_pts], color="#D93025", marker="x", s=46, zorder=5)
                    s_scats.append(sc)
                    for bx, _ in bad_pts:
                        raw_anoms.append({"sec": float(bx), "label": "音色漂移" if is_zh else "Timbre drift", "prio": 1})

            self._anomalies_by_sample[r.name] = self._merge_sample_anomalies(raw_anoms)
            self._series_artists[r.name] = {
                "path": r.path,
                "lines": s_lines,
                "scatters": s_scats,
                "base_lws": base_lws,
                "visible": True,
                "color": color,
                "ut_pts": ut_pts,
                "cl_pts": cl_pts,
                "sp_pts": sp_pts,
            }

        self._pill_lay.addStretch(1)

        for ax in (ax1, ax_cl, ax2):
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.spines["left"].set_color("#DADCE0")
            ax.spines["bottom"].set_color("#DADCE0")
            ax.tick_params(colors="#5F6368", labelsize=8)
            ax.grid(True, axis="y", color="#F1F3F4", linestyle="-", linewidth=0.9)
            ch = ax.axvline(0.0, color="#5F6368", linestyle="--", linewidth=0.95, alpha=0.75, visible=False, zorder=8)
            pm = ax.axvline(0.0, color="#1A73E8", linestyle="-", linewidth=1.35, alpha=0.85, visible=False, zorder=9)
            sp_poly = ax.axvspan(0.0, 0.0, color="#1A73E8", alpha=0.14, visible=False, zorder=1)
            self._crosshairs.append(ch)
            self._play_markers.append(pm)
            self._loop_spans.append(sp_poly)

        ax1.set_title(tr("tl.utmos_title"), fontsize=9.1, fontweight="bold", color="#202124", loc="left")
        ax1.set_ylabel(tr("tl.utmos_ylabel"), fontsize=8.5, color="#5F6368")
        ax1.set_ylim(1.0, 5.0)
        if not has_ut:
            ax1.text(0.5, 0.5, tr("tl.utmos_disabled"), ha="center", va="center", transform=ax1.transAxes, color="#80868B")

        max_pt_end = 0.0
        for r in results:
            max_pt_end = max(max_pt_end, float((r.dsp or {}).get("duration_sec") or 0.0))
            for tl_key in ("utmos", "clarity", "timbre"):
                pts = r.timelines.get(tl_key) or []
                if pts:
                    max_pt_end = max(max_pt_end, float(pts[-1].get("end", 0.0)))
        ax1.set_xlim(0.0, max(1.0, max_pt_end))

        ax_cl.set_title(tr("tl.clarity_title"), fontsize=9.1, fontweight="bold", color="#202124", loc="left")
        ax_cl.set_ylabel(tr("tl.clarity_ylabel"), fontsize=8.5, color="#5F6368")
        ax_cl.set_ylim(0.9, 5.1)
        ax_cl.axhline(2.2, color="#D93025", linestyle=":", linewidth=1.0, alpha=0.65)
        if not has_cl:
            ax_cl.text(0.5, 0.5, tr("tl.clarity_disabled"), ha="center", va="center", transform=ax_cl.transAxes, color="#80868B")

        ax2.set_title(tr("tl.timbre_title"), fontsize=9.1, fontweight="bold", color="#202124", loc="left")
        ax2.set_xlabel(tr("tl.xlabel"), fontsize=8.5, color="#5F6368")
        ax2.set_ylabel(tr("tl.timbre_ylabel"), fontsize=8.5, color="#5F6368")
        ax2.set_ylim(0.45, 1.02)
        ax2.axhline(0.72, color="#D93025", linestyle=":", linewidth=1.0, alpha=0.65)
        if not has_spk:
            ax2.text(0.5, 0.5, tr("tl.timbre_disabled"), ha="center", va="center", transform=ax2.transAxes, color="#80868B")

        self.fig.tight_layout(pad=0.9)
        self._apply_visual_state()
        self._refresh_anomaly_bar(self.cmb_play_target.currentText())
        QTimer.singleShot(0, self.pill_scroll.refresh_clearance)
        QTimer.singleShot(0, self.anom_scroll.refresh_clearance)

    def _refresh_anomaly_bar(self, sample_name: Optional[str] = None) -> None:
        self._clear_anomalies()
        target = sample_name or self._playhead_name or self.cmb_play_target.currentText()
        anoms = self._anomalies_by_sample.get(target or "", [])
        if self._anom_lay.count() > 0:
            self._anom_lay.takeAt(self._anom_lay.count() - 1)

        if not anoms:
            lbl = QLabel(tr("tl.no_anom"))
            lbl.setStyleSheet("color:#80868B;font-size:11px;")
            self._anom_lay.addWidget(lbl)
            self._anom_lay.addStretch(1)
            self.btn_prev_anom.setEnabled(False)
            self.btn_next_anom.setEnabled(False)
            return

        self.btn_prev_anom.setEnabled(True)
        self.btn_next_anom.setEnabled(True)
        for it in anoms[:18]:
            sec = float(it["sec"])
            btn = QPushButton(f"⚠ {sec:04.1f}s {it['label']}")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(22)
            btn.setStyleSheet(
                "QPushButton{background:#FCE8E6;color:#C5221F;border:1px solid #F6AEA9;"
                "border-radius:11px;padding:1px 8px;font-size:11px;font-weight:600;}"
                "QPushButton:hover{background:#FAD2CF;}"
            )
            btn.clicked.connect(lambda _=False, s=sec, n=target: self.jump_to_anomaly(s, sample_name=n))
            self._anom_lay.addWidget(btn)
            self._anom_buttons.append((sec, btn))
        self._anom_lay.addStretch(1)
        QTimer.singleShot(0, self.anom_scroll.refresh_clearance)

    def _active_focus_name(self) -> Optional[str]:
        cand = self._pill_hovered_name or self._chart_hovered_name or self._playhead_name
        if cand and self._series_artists.get(cand, {}).get("visible"):
            return cand
        return None

    def _apply_visual_state(self) -> None:
        focus = self._active_focus_name()
        for name, info in self._series_artists.items():
            vis = bool(info["visible"])
            is_foc = bool(focus == name and vis)
            is_playing = bool(self._playhead_name == name and vis)
            dimmed = bool(focus is not None and focus != name)
            alpha = (1.0 if is_foc else (0.16 if dimmed else 0.90)) if vis else 0.0
            z_line = 10 if is_foc else (2 if dimmed else 4)
            z_scat = 11 if is_foc else (3 if dimmed else 5)
            for ln, blw in zip(info["lines"], info["base_lws"]):
                ln.set_visible(vis)
                ln.set_alpha(alpha)
                ln.set_linewidth(blw + (1.3 if is_foc else 0.0))
                ln.set_zorder(z_line)
            for sc in info["scatters"]:
                sc.set_visible(vis)
                sc.set_alpha(alpha)
                sc.set_zorder(z_scat)
            pill = self._pills.get(name)
            if pill is not None:
                pill.set_state(visible=vis, focused=is_foc, playing=is_playing)

        if self._last_hover_sec is not None:
            self._update_hover_readout(self._last_hover_sec, focus_name=focus)
        self.canvas.draw_idle()

    def _select_play_target_by_name(self, name: str) -> None:
        idx = self.cmb_play_target.findText(name)
        if idx >= 0:
            self.cmb_play_target.blockSignals(True)
            self.cmb_play_target.setCurrentIndex(idx)
            self.cmb_play_target.blockSignals(False)

    def _record_ab_history(self, name: str) -> None:
        if not name or name not in self._series_artists:
            return
        rest = [x for x in self._ab_pair if x != name]
        self._ab_pair = [name] + rest[:1]

    def switch_to_sample_name(self, name: str) -> None:
        info = self._series_artists.get(name)
        if not info:
            return
        if not info["visible"] and not self._ab_only_mode:
            info["visible"] = True
        self._record_ab_history(name)
        if self._ab_only_mode:
            keep = set(self._ab_pair)
            for n, d in self._series_artists.items():
                d["visible"] = n in keep
        self._playhead_name = name
        self._select_play_target_by_name(name)
        self._apply_visual_state()
        self._refresh_anomaly_bar(name)
        if info.get("path"):
            self.switch_sample_requested.emit(str(info["path"]), name)

    def switch_to_sample_index(self, one_based_idx: int) -> None:
        if 1 <= one_based_idx <= len(self._sample_order):
            self.switch_to_sample_name(self._sample_order[one_based_idx - 1])

    def toggle_ab_sample(self) -> None:
        if len(self._sample_order) < 2:
            return
        if len(self._ab_pair) < 2:
            self._ab_pair = [self._sample_order[0], self._sample_order[1]]
        cur = self._playhead_name or self.cmb_play_target.currentText()
        target = self._ab_pair[1] if cur == self._ab_pair[0] else self._ab_pair[0]
        self.switch_to_sample_name(target)

    def set_ab_only_mode(self, enabled: bool) -> None:
        self._ab_only_mode = bool(enabled)
        if self._ab_only_mode:
            if len(self._ab_pair) < 2 and len(self._sample_order) >= 2:
                cur = self._playhead_name or self.cmb_play_target.currentText()
                other = next((n for n in self._sample_order if n != cur), self._sample_order[1])
                self._ab_pair = [cur or self._sample_order[0], other]
            keep = set(self._ab_pair)
            for n, d in self._series_artists.items():
                d["visible"] = n in keep
        else:
            for d in self._series_artists.values():
                d["visible"] = True
        self._apply_visual_state()

    def jump_to_anomaly(self, anom_sec: float, sample_name: Optional[str] = None) -> None:
        target = sample_name or self._playhead_name or self.cmb_play_target.currentText()
        info = self._series_artists.get(target or "")
        if not info or not info.get("path"):
            return
        seek_s = max(0.0, float(anom_sec) - 0.4)
        self._playhead_name = target
        self._playhead_sec = seek_s
        self._record_ab_history(target)
        self._select_play_target_by_name(target)
        for pm in self._play_markers:
            pm.set_xdata([seek_s, seek_s])
            pm.set_visible(True)
        self._apply_visual_state()
        for sec_val, btn in self._anom_buttons:
            if abs(sec_val - float(anom_sec)) < 0.05:
                self.anom_scroll.ensureWidgetVisible(btn, 28, 0)
                break
        self.seek_play_requested.emit(str(info["path"]), str(target), seek_s)

    def jump_prev_anomaly(self) -> None:
        target = self._playhead_name or self.cmb_play_target.currentText()
        anoms = self._anomalies_by_sample.get(target or "", [])
        if not anoms:
            return
        cur = float(self._playhead_sec or 0.0)
        prevs = [a["sec"] for a in anoms if (a["sec"] - 0.4) < (cur - 0.35)]
        pick = prevs[-1] if prevs else anoms[-1]["sec"]
        self.jump_to_anomaly(pick, sample_name=target)

    def jump_next_anomaly(self) -> None:
        target = self._playhead_name or self.cmb_play_target.currentText()
        anoms = self._anomalies_by_sample.get(target or "", [])
        if not anoms:
            return
        cur = float(self._playhead_sec or 0.0)
        nexts = [a["sec"] for a in anoms if (a["sec"] - 0.4) > (cur + 0.35)]
        pick = nexts[0] if nexts else anoms[0]["sec"]
        self.jump_to_anomaly(pick, sample_name=target)

    def _update_loop_spans_visual(self, start_sec: Optional[float], end_sec: Optional[float]) -> None:
        if not self._loop_spans:
            return
        if start_sec is None or end_sec is None or abs(end_sec - start_sec) < 0.15:
            for sp in self._loop_spans:
                sp.set_visible(False)
            self.canvas.draw_idle()
            return
        lo = max(0.0, min(start_sec, end_sec))
        hi = max(lo + 0.15, max(start_sec, end_sec))
        for sp in self._loop_spans:
            if hasattr(sp, "set_width"):
                sp.set_x(lo)
                sp.set_width(hi - lo)
            else:
                sp.set_xy([[lo, 0.0], [lo, 1.0], [hi, 1.0], [hi, 0.0], [lo, 0.0]])
            sp.set_visible(True)
        self.canvas.draw_idle()

    def set_loop_range(self, start_sec: Optional[float], end_sec: Optional[float], emit_signal: bool = True) -> None:
        if start_sec is None or end_sec is None or abs(float(end_sec) - float(start_sec)) < 0.15:
            self._loop_range = None
            self._pending_loop_a = None
            self.btn_clear_loop.setEnabled(False)
            self._update_loop_spans_visual(None, None)
            if emit_signal:
                self.loop_range_changed.emit(None)
            return
        lo = max(0.0, min(float(start_sec), float(end_sec)))
        hi = max(lo + 0.15, max(float(start_sec), float(end_sec)))
        self._loop_range = (lo, hi)
        self._pending_loop_a = lo
        self.btn_clear_loop.setEnabled(True)
        self._update_loop_spans_visual(lo, hi)
        if emit_signal:
            self.loop_range_changed.emit((lo, hi))

    def clear_loop_range(self) -> None:
        self.set_loop_range(None, None, emit_signal=True)

    def set_loop_point_a(self) -> None:
        cur = max(0.0, float(self._playhead_sec or 0.0))
        self._pending_loop_a = cur
        if self._loop_range is not None and self._loop_range[1] > cur + 0.15:
            self.set_loop_range(cur, self._loop_range[1], emit_signal=True)

    def set_loop_point_b(self) -> None:
        cur = max(0.0, float(self._playhead_sec or 0.0))
        a = self._pending_loop_a if self._pending_loop_a is not None else max(0.0, cur - 2.5)
        if abs(cur - a) >= 0.15:
            self.set_loop_range(min(a, cur), max(a, cur), emit_signal=True)

    def set_sidebar_collapsed_state(self, collapsed: bool) -> None:
        self._sidebar_collapsed = bool(collapsed)
        self.btn_toggle_sidebar.setText(tr("tl.expand_side") if collapsed else tr("tl.collapse_side"))

    def show_all_samples(self) -> None:
        self._ab_only_mode = False
        self.btn_ab_only.blockSignals(True)
        self.btn_ab_only.setChecked(False)
        self.btn_ab_only.blockSignals(False)
        for d in self._series_artists.values():
            d["visible"] = True
        self._pill_hovered_name = None
        self._chart_hovered_name = None
        self._apply_visual_state()

    def _on_pill_hover(self, name: str) -> None:
        self._pill_hovered_name = name
        self._apply_visual_state()

    def _on_pill_unhover(self, name: str) -> None:
        if self._pill_hovered_name == name:
            self._pill_hovered_name = None
        self._apply_visual_state()

    def _on_pill_toggle(self, name: str) -> None:
        info = self._series_artists.get(name)
        if not info:
            return
        info["visible"] = not info["visible"]
        if not info["visible"] and self._pill_hovered_name == name:
            self._pill_hovered_name = None
        vis_names = [n for n, d in self._series_artists.items() if d["visible"]]
        if len(vis_names) == 1:
            self._select_play_target_by_name(vis_names[0])
        self._apply_visual_state()

    def _on_pill_solo(self, name: str) -> None:
        vis_names = [n for n, d in self._series_artists.items() if d["visible"]]
        already_solo = (len(vis_names) == 1 and vis_names[0] == name)
        if already_solo:
            self.show_all_samples()
            return
        for n, d in self._series_artists.items():
            d["visible"] = (n == name)
        self._select_play_target_by_name(name)
        self._apply_visual_state()

    def _nearest_pt(self, pts: List[tuple], x_sec: float) -> Optional[tuple]:
        if not pts:
            return None
        return min(pts, key=lambda p: abs(float(p[0]) - x_sec))

    def _update_hover_readout(self, x_sec: float, focus_name: Optional[str] = None) -> None:
        target = focus_name
        if not target:
            vis = [n for n, d in self._series_artists.items() if d["visible"]]
            cur = self.cmb_play_target.currentText()
            target = cur if cur in vis else (vis[0] if vis else None)
        if not target or target not in self._series_artists:
            self.lbl_hover_info.setText(f"{_fmt_tl_sec(x_sec)} | —")
            return

        info = self._series_artists[target]
        is_zh = get_ui_language() == "zh"
        parts: List[str] = []

        cl_p = self._nearest_pt(info["cl_pts"], x_sec)
        if cl_p is not None and abs(cl_p[0] - x_sec) <= 1.2:
            raw = cl_p[2]
            mh = raw.get("mid_hnr")
            sm = float(raw.get("smear_pct") or 0.0)
            ex = []
            if mh is not None:
                ex.append(f"MidHNR {float(mh):+.1f} dB")
            if sm >= 15.0:
                ex.append(f"{'湿糊' if is_zh else 'Smear'} {sm:.0f}%")
            tail = f" ({' · '.join(ex)})" if ex else ""
            parts.append(f"{'清脆度' if is_zh else 'Clarity'} {cl_p[1]:.2f}{tail}")

        ut_p = self._nearest_pt(info["ut_pts"], x_sec)
        if ut_p is not None and abs(ut_p[0] - x_sec) <= 3.0:
            parts.append(f"UTMOS {ut_p[1]:.2f}")

        sp_p = self._nearest_pt(info["sp_pts"], x_sec)
        if sp_p is not None and abs(sp_p[0] - x_sec) <= 3.0:
            parts.append(f"{'音色' if is_zh else 'Timbre'} {sp_p[1]:.3f}")

        detail = " · ".join(parts) if parts else ("暂无数据点" if is_zh else "No sample point")
        if self._playhead_sec is not None and abs(x_sec - self._playhead_sec) < 1e-4:
            dur_str = f" / {_fmt_tl_sec(self._playhead_dur_sec)}" if (self._playhead_dur_sec and self._playhead_dur_sec > 0) else ""
            prefix = f"▶ {_fmt_tl_sec(x_sec)}{dur_str}"
        else:
            prefix = _fmt_tl_sec(x_sec)
        self.lbl_hover_info.setText(f"{prefix}  |  {target}:  {detail}")
        self.lbl_hover_info.setStyleSheet(
            f"background:#EEF4FF;color:#202124;border:1px solid {info['color']};"
            "border-radius:6px;padding:0px 10px;font-size:11.5px;font-weight:600;"
            "font-family:Consolas, Menlo, 'Microsoft YaHei', sans-serif;"
        )

    def set_playhead_position(self, path: str, pos_ms: int, dur_ms: int) -> None:
        """Synchronize the 3-track blue playhead line and readout directly from AudioPlayerBar at ms granularity."""
        if not self._axes or not self._series_artists:
            return
        sec = max(0.0, float(pos_ms) / 1000.0)
        dur_sec = max(0.0, float(dur_ms) / 1000.0) if dur_ms > 0 else None
        self._playhead_sec = sec
        self._playhead_dur_sec = dur_sec

        res_p = ""
        try:
            res_p = str(Path(path).resolve()) if path else ""
        except Exception:
            res_p = str(path or "")

        matched_name: Optional[str] = None
        for name, info in self._series_artists.items():
            try:
                cand_p = str(Path(str(info["path"])).resolve())
            except Exception:
                cand_p = str(info["path"])
            if res_p and cand_p == res_p:
                matched_name = name
                break
        if matched_name:
            changed_name = matched_name != self._playhead_name
            self._playhead_name = matched_name
            self._record_ab_history(matched_name)
            if self.cmb_play_target.currentText() != matched_name:
                self._select_play_target_by_name(matched_name)
            if changed_name:
                self._refresh_anomaly_bar(matched_name)
                self._apply_visual_state()

        for pm in self._play_markers:
            pm.set_xdata([sec, sec])
            pm.set_visible(True)

        if self._last_hover_sec is None:
            self._update_hover_readout(sec, focus_name=self._active_focus_name() or self._playhead_name)

        if self.isVisible():
            self.canvas.draw_idle()

    def _on_mouse_move(self, event) -> None:
        if not self._axes or event.inaxes not in self._axes or event.xdata is None:
            if self._crosshairs and any(ch.get_visible() for ch in self._crosshairs):
                self._on_mouse_leave(event)
            return
        x = max(0.0, float(event.xdata))
        if self._drag_start_sec is not None:
            if abs(x - self._drag_start_sec) >= 0.18:
                self._is_dragging_loop = True
                self._update_loop_spans_visual(min(self._drag_start_sec, x), max(self._drag_start_sec, x))
        self._last_hover_sec = x
        for ch in self._crosshairs:
            ch.set_xdata([x, x])
            ch.set_visible(True)

        # Find nearest visible curve on the hovered subplot for subtle chart hover highlight
        ax = event.inaxes
        ax_idx = self._axes.index(ax)
        pt_key = ("ut_pts", "cl_pts", "sp_pts")[ax_idx]
        xmin, xmax = ax.get_xlim()
        ymin, ymax = ax.get_ylim()
        xr = max(1e-6, abs(xmax - xmin))
        yr = max(1e-6, abs(ymax - ymin))
        best_name = None
        best_dist = 0.14
        if event.ydata is not None:
            yd = float(event.ydata)
            for name, info in self._series_artists.items():
                if not info["visible"]:
                    continue
                pts = info[pt_key]
                if len(pts) < 1:
                    continue
                xs = np.array([p[0] for p in pts], dtype=np.float64)
                ys = np.array([p[1] for p in pts], dtype=np.float64)
                y_interp = float(np.interp(x, xs, ys))
                dist = abs(y_interp - yd) / yr
                # Only trigger when x is close to the curve x span
                if x < xs[0] - 0.03 * xr or x > xs[-1] + 0.03 * xr:
                    continue
                if dist < best_dist:
                    best_dist = dist
                    best_name = name

        changed_focus = best_name != self._chart_hovered_name
        self._chart_hovered_name = best_name
        if changed_focus:
            self._apply_visual_state()
        else:
            self._update_hover_readout(x, focus_name=self._active_focus_name())
            self.canvas.draw_idle()

    def _on_mouse_leave(self, event) -> None:
        self._last_hover_sec = None
        self._chart_hovered_name = None
        for ch in self._crosshairs:
            ch.set_visible(False)
        if self._playhead_sec is not None:
            self._update_hover_readout(self._playhead_sec, focus_name=self._playhead_name)
        else:
            self.lbl_hover_info.setText(tr("tl.hover_idle"))
            self.lbl_hover_info.setStyleSheet(
                "background:#F8F9FA;color:#5F6368;border:1px solid #E8EAED;border-radius:6px;"
                "padding:0px 10px;font-size:11.5px;"
            )
        self._apply_visual_state()

    def _on_mouse_press(self, event) -> None:
        if getattr(event, "button", 1) != 1 or event.xdata is None or not self._results or event.inaxes not in self._axes:
            self._drag_start_sec = None
            self._is_dragging_loop = False
            return
        self._drag_start_sec = max(0.0, float(event.xdata))
        self._is_dragging_loop = False

    def _on_mouse_release(self, event) -> None:
        start_s = self._drag_start_sec
        was_drag = self._is_dragging_loop
        self._drag_start_sec = None
        self._is_dragging_loop = False
        if start_s is not None and was_drag and event.xdata is not None:
            end_s = max(0.0, float(event.xdata))
            lo, hi = min(start_s, end_s), max(start_s, end_s)
            self.set_loop_range(lo, hi, emit_signal=True)
            idx = self.cmb_play_target.currentIndex()
            if idx >= 0 and self.cmb_play_target.itemData(idx):
                name = self.cmb_play_target.itemText(idx)
                path = str(self.cmb_play_target.itemData(idx))
                self._playhead_name = name
                self._playhead_sec = lo
                self._record_ab_history(name)
                self._apply_visual_state()
                self.seek_play_requested.emit(path, name, lo)
            return
        self._on_click(event)

    def _on_click(self, event) -> None:
        if getattr(event, "button", 1) != 1 or event.xdata is None or not self._results or event.inaxes not in self._axes:
            return
        click_sec = max(0.0, float(event.xdata))
        self._playhead_sec = click_sec
        for pm in self._play_markers:
            pm.set_xdata([click_sec, click_sec])
            pm.set_visible(True)

        # Prefer hovered curve or active sample; if clicking outside active loop, keep clean
        foc = self._pill_hovered_name or self._chart_hovered_name
        if foc and self._series_artists.get(foc, {}).get("visible"):
            self._playhead_name = foc
            self._record_ab_history(foc)
            self._select_play_target_by_name(foc)
            self._refresh_anomaly_bar(foc)
        elif self.cmb_play_target.currentText():
            self._playhead_name = self.cmb_play_target.currentText()
            self._record_ab_history(self._playhead_name)
        self._apply_visual_state()

        idx = self.cmb_play_target.currentIndex()
        if idx < 0:
            return
        path = self.cmb_play_target.itemData(idx)
        name = self.cmb_play_target.itemText(idx)
        if path:
            self.seek_play_requested.emit(str(path), str(name), click_sec)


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
