"""R&D debugging visualizers: clickable timeline quality curves & side-by-side Mel-spectrogram comparison."""

from __future__ import annotations

import html as html_lib
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import librosa
import librosa.display
import matplotlib
import numpy as np
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

matplotlib.use("QtAgg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas

from ..audio_io import compute_speech_onset_offsets, extract_waveform_envelope, load_audio_single
from ..i18n import get_ui_language, tr
from ..scoring import SampleEvalResult, ensure_canonical_sample_uids, format_disambiguated_sample_labels, get_sample_uid
from .styles import get_current_theme, get_theme_tokens
from .widgets import HoverGuideButton

plt.rcParams["font.sans-serif"] = [
    "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Yu Gothic", "Meiryo", "Malgun Gothic", "SimHei", "DejaVu Sans",
]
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
        try:
            self._sync_height(0, self.horizontalScrollBar().maximum())
        except RuntimeError:
            return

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

        self.btn_eye = QPushButton("◉")
        self.btn_eye.setCursor(Qt.PointingHandCursor)
        self.btn_eye.setFixedSize(26, 26)
        self.btn_eye.setStyleSheet("padding: 0px;")
        self.btn_eye.setToolTip(tr("tl.eye_tip"))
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
        self.btn_eye.setText("◉" if self._visible else "⊘")
        tok = get_theme_tokens(get_current_theme())

        if not self._visible:
            self.btn_main.setStyleSheet(
                f"QPushButton{{background:{tok['inset']};color:{tok['ink_muted']};border:1px dashed {tok['hairline_strong']};"
                "border-radius:13px;padding:2px 9px;font-size:11.5px;text-decoration:line-through;}"
            )
            self.btn_eye.setStyleSheet(
                f"QPushButton{{background:{tok['inset']};color:{tok['ink_muted']};border:1px solid {tok['hairline']};font-size:11px;"
                f"padding:0px;border-radius:12px;}}QPushButton:hover{{background:{tok['hover_bg']};}}"
            )
        elif self._focused or self._playing:
            self.btn_main.setStyleSheet(
                f"QPushButton{{background:{tok['accent_soft']};color:{tok['ink']};border:2px solid {self.color};"
                "border-radius:13px;padding:2px 9px;font-size:11.5px;font-weight:700;}"
            )
            self.btn_eye.setStyleSheet(
                f"QPushButton{{background:{tok['accent_soft']};color:{tok['accent']};border:1px solid {tok['accent_border']};font-size:11px;"
                f"padding:0px;border-radius:12px;}}QPushButton:hover{{background:{tok['accent_soft_hover']};}}"
            )
        else:
            self.btn_main.setStyleSheet(
                f"QPushButton{{background:{tok['surface']};color:{tok['ink']};border:1.2px solid {self.color};"
                f"border-radius:13px;padding:2px 9px;font-size:11.5px;font-weight:600;}}QPushButton:hover{{background:{tok['hover_bg']};}}"
            )
            self.btn_eye.setStyleSheet(
                f"QPushButton{{background:{tok['surface']};color:{tok['ink_sub']};border:1px solid {tok['hairline_strong']};font-size:11px;"
                f"padding:0px;border-radius:12px;}}QPushButton:hover{{background:{tok['inset']};}}"
            )

    def _on_main_clicked(self) -> None:
        if self._suppress_next_click:
            self._suppress_next_click = False
            return
        self.switch_play_requested.emit(self.sample_name)

    def _on_main_dblclick(self) -> None:
        self._suppress_next_click = True
        self.solo_requested.emit(self.sample_name)

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self.hovered.emit(self.sample_name)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self.unhovered.emit(self.sample_name)


class _AnomChipButton(QPushButton):
    """Top anomaly chip pill that syncs hover glow directly with the matching red-X inside the chart."""

    chip_hovered = Signal(float)
    chip_unhovered = Signal()

    def __init__(self, sec: float, text: str, parent=None) -> None:
        super().__init__(text, parent)
        self._sec = float(sec)

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self.chip_hovered.emit(self._sec)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self.chip_unhovered.emit()


class TimelineChartWidget(QWidget):
    """DAW-grade interactive 4-track timeline (3 quality tracks + 1:1 synced waveform scrub bar & onset alignment)."""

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
        self._solo_active_mode: bool = False
        self._align_onset_enabled: bool = False
        self._sample_offsets: Dict[str, float] = {}
        self._key_by_obj: Dict[int, str] = {}
        self._uid_to_key: Dict[str, str] = {}
        self._key_to_uid: Dict[str, str] = {}
        self._waveform_cache: OrderedDict[str, Tuple[np.ndarray, np.ndarray, np.ndarray, float]] = OrderedDict()
        self._wave_ax = None
        self._wave_artists: List[Any] = []
        self._wave_prog_span = None
        self._wave_knob = None
        self._wave_clip_start_disp: float = 0.0
        self._anomalies_by_sample: Dict[str, List[Dict[str, Any]]] = {}
        self._anom_buttons: List[tuple[float, QPushButton]] = []
        self._active_anom_idx: int = -1
        self._anom_halos: List[Any] = []
        self._hovered_anom: Optional[Dict[str, Any]] = None
        self._callout_key: Optional[tuple] = None
        self._crosshairs: List[Any] = []
        self._play_markers: List[Any] = []
        self._loop_spans: List[Any] = []
        self._pill_hovered_name: Optional[str] = None
        self._chart_hovered_name: Optional[str] = None
        self._last_hover_sec: Optional[float] = None
        self._playhead_sec: Optional[float] = None
        self._playhead_raw_sec: Optional[float] = None
        self._playhead_dur_sec: Optional[float] = None
        self._playhead_name: Optional[str] = None
        self._loop_range: Optional[tuple[float, float]] = None
        self._pending_loop_a: Optional[float] = None
        self._drag_start_sec: Optional[float] = None
        self._is_dragging_loop: bool = False
        self._is_scrubbing_wave: bool = False
        self._sidebar_collapsed: bool = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)

        # Hidden internal target selector kept synchronized for state & test compatibility
        self.cmb_play_target = QComboBox()
        self.cmb_play_target.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_play_target.setMinimumContentsLength(8)
        self.cmb_play_target.setVisible(False)
        self.cmb_play_target.activated.connect(self._on_cmb_play_target_activated)

        # Row 1: Sample pills strip + Solo Active / Show All / A-B Flip / Guide
        bar = QHBoxLayout()
        bar.setSpacing(6)
        bar.setAlignment(Qt.AlignVCenter)
        self.btn_toggle_sidebar = QPushButton(tr("tl.collapse_side"))
        self.btn_toggle_sidebar.setObjectName("MiniBtn")
        self.btn_toggle_sidebar.clicked.connect(self.toggle_sidebar_requested.emit)
        self.btn_toggle_sidebar.setVisible(False)
        bar.addWidget(self.btn_toggle_sidebar)

        self.pill_scroll = _HorizontalStripScrollArea(content_height=34, scrollbar_extra=12)
        self._pill_host = QWidget()
        self._pill_host.setStyleSheet("background:transparent;")
        self._pill_lay = QHBoxLayout(self._pill_host)
        self._pill_lay.setContentsMargins(0, 2, 0, 2)
        self._pill_lay.setSpacing(6)
        self._pill_lay.addStretch(1)
        self.pill_scroll.setWidget(self._pill_host)
        bar.addWidget(self.pill_scroll, 1)

        self.btn_solo_active = QPushButton(tr("tl.solo_active"))
        self.btn_solo_active.setObjectName("MiniBtn")
        self.btn_solo_active.setCheckable(True)
        self.btn_solo_active.setToolTip(tr("tl.solo_active_tip"))
        self.btn_solo_active.toggled.connect(self.set_solo_active_mode)
        bar.addWidget(self.btn_solo_active)

        self.btn_show_all = QPushButton(tr("tl.show_all"))
        self.btn_show_all.setObjectName("MiniBtn")
        self.btn_show_all.clicked.connect(self.show_all_samples)
        bar.addWidget(self.btn_show_all)

        self.btn_ab_flip = QPushButton(tr("tl.ab_switch"))
        self.btn_ab_flip.setObjectName("TonalBtn")
        self.btn_ab_flip.clicked.connect(self.toggle_ab_sample)
        bar.addWidget(self.btn_ab_flip)

        self.btn_guide = HoverGuideButton("timeline")
        bar.addWidget(self.btn_guide)
        lay.addLayout(bar)

        # Row 2: Anomaly quick-jump strip (Prev / Progress badge / Next + clickable red-X chips)
        anom_row = QHBoxLayout()
        anom_row.setSpacing(6)
        anom_row.setAlignment(Qt.AlignVCenter)
        self.btn_prev_anom = QPushButton(tr("tl.prev_anom"))
        self.btn_prev_anom.setObjectName("MiniBtn")
        self.btn_prev_anom.clicked.connect(self.jump_prev_anomaly)
        self.lbl_anom_count = QLabel(tr("tl.anom_count_zero"))
        self.lbl_anom_count.setAlignment(Qt.AlignCenter)
        self.lbl_anom_count.setFixedHeight(22)
        self.lbl_anom_count.setStyleSheet(
            "background:#F1F3F4;color:#5F6368;border:1px solid #DADCE0;"
            "border-radius:11px;padding:0px 8px;font-size:11px;font-weight:600;"
        )
        self.btn_next_anom = QPushButton(tr("tl.next_anom"))
        self.btn_next_anom.setObjectName("MiniBtn")
        self.btn_next_anom.clicked.connect(self.jump_next_anomaly)
        anom_row.addWidget(self.btn_prev_anom, 0, Qt.AlignVCenter)
        anom_row.addWidget(self.lbl_anom_count, 0, Qt.AlignVCenter)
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

        # Row 3: Live hover readout + precision loop & onset alignment controls
        tool_row = QHBoxLayout()
        tool_row.setSpacing(6)
        tool_row.setAlignment(Qt.AlignVCenter)
        self.lbl_hover_info = QLabel(tr("tl.hover_idle"))
        self.lbl_hover_info.setFixedHeight(26)
        self.lbl_hover_info.setMinimumWidth(120)
        self.lbl_hover_info.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.lbl_hover_info.setStyleSheet(
            "background:#F8F9FA;color:#5F6368;border:1px solid #E8EAED;border-radius:6px;"
            "padding:0px 10px;font-size:11.5px;"
        )
        tool_row.addWidget(self.lbl_hover_info, 1)

        self.btn_ab_only = QPushButton(tr("tl.ab_only"))
        self.btn_ab_only.setObjectName("MiniBtn")
        self.btn_ab_only.setCheckable(True)
        self.btn_ab_only.setVisible(False)
        self.btn_ab_only.toggled.connect(self.set_ab_only_mode)
        tool_row.addWidget(self.btn_ab_only)

        self.btn_align_onset = QPushButton(tr("tl.align_onset"))
        self.btn_align_onset.setObjectName("MiniBtn")
        self.btn_align_onset.setCheckable(True)
        self.btn_align_onset.setToolTip(tr("tl.align_onset_tip"))
        self.btn_align_onset.toggled.connect(self.set_align_onset_mode)
        tool_row.addWidget(self.btn_align_onset)

        self.btn_set_a = QPushButton(tr("tl.set_a"))
        self.btn_set_a.setObjectName("MiniBtn")
        self.btn_set_a.clicked.connect(self.set_loop_point_a)
        tool_row.addWidget(self.btn_set_a)

        self.btn_set_b = QPushButton(tr("tl.set_b"))
        self.btn_set_b.setObjectName("MiniBtn")
        self.btn_set_b.clicked.connect(self.set_loop_point_b)
        tool_row.addWidget(self.btn_set_b)

        self.btn_clear_loop = QPushButton(tr("tl.clear_loop"))
        self.btn_clear_loop.setObjectName("MiniBtn")
        self.btn_clear_loop.setEnabled(False)
        self.btn_clear_loop.clicked.connect(self.clear_loop_range)
        tool_row.addWidget(self.btn_clear_loop)
        lay.addLayout(tool_row)

        self.fig = plt.Figure(figsize=(7.2, 5.4), dpi=100, facecolor="none")
        self.fig.patch.set_alpha(0.0)
        self.canvas = FigureCanvas(self.fig)
        self.canvas.setStyleSheet("background: transparent;")
        self.canvas.setMouseTracking(True)
        self.canvas.mpl_connect("button_press_event", self._on_mouse_press)
        self.canvas.mpl_connect("motion_notify_event", self._on_mouse_move)
        self.canvas.mpl_connect("button_release_event", self._on_mouse_release)
        self.canvas.mpl_connect("figure_leave_event", self._on_mouse_leave)
        lay.addWidget(self.canvas, 1)

        self._anom_callout = QFrame(self.canvas)
        self._anom_callout.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._anom_callout.setVisible(False)
        self._anom_callout.setStyleSheet(
            "QFrame{background:#1D1D20;border:1px solid #35353B;border-left:4px solid #F2581B;"
            "border-radius:8px;}"
        )
        co_lay = QVBoxLayout(self._anom_callout)
        co_lay.setSizeConstraint(QLayout.SetFixedSize)
        co_lay.setContentsMargins(10, 8, 10, 8)
        co_lay.setSpacing(3)
        self._anom_callout_lbl = QLabel("")
        self._anom_callout_lbl.setTextFormat(Qt.RichText)
        self._anom_callout_lbl.setWordWrap(True)
        self._anom_callout_lbl.setFixedWidth(268)
        self._anom_callout_lbl.setStyleSheet("color:#FFFFFF;font-size:11.5px;background:transparent;border:none;")
        co_lay.addWidget(self._anom_callout_lbl)

        self.apply_theme(get_current_theme())
        self.show_empty()

    def apply_theme(self, theme: Optional[str] = None) -> None:
        tok = get_theme_tokens(theme or get_current_theme())
        self.lbl_hover_info.setStyleSheet(
            f"background:{tok['surface_alt']};color:{tok['ink_sub']};border:1px solid {tok['hairline']};border-radius:6px;"
            "padding:0px 10px;font-size:11.5px;"
        )
        self.lbl_anom_count.setStyleSheet(
            f"background:{tok['inset']};color:{tok['ink_sub']};border:1px solid {tok['hairline_strong']};"
            "border-radius:11px;padding:0px 8px;font-size:11px;font-weight:600;"
        )
        for pill in self._pills.values():
            pill.set_state(visible=pill._visible, focused=pill._focused, playing=pill._playing)
        if self._results:
            self.plot_timelines(self._results)
        else:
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
        self._solo_active_mode = False
        self.btn_ab_only.blockSignals(True)
        self.btn_ab_only.setChecked(False)
        self.btn_ab_only.setVisible(False)
        self.btn_ab_only.blockSignals(False)
        self.btn_solo_active.blockSignals(True)
        self.btn_solo_active.setChecked(False)
        self.btn_solo_active.blockSignals(False)
        self._anomalies_by_sample.clear()
        self._active_anom_idx = -1
        self._anom_halos.clear()
        self._hovered_anom = None
        self._callout_key = None
        if hasattr(self, "_anom_callout"):
            self._anom_callout.setVisible(False)
        self._sample_offsets.clear()
        self._waveform_cache.clear()
        self._wave_ax = None
        self._wave_artists.clear()
        self._wave_prog_span = None
        self._wave_knob = None
        self._crosshairs.clear()
        self._play_markers.clear()
        self._loop_spans.clear()
        self._pill_hovered_name = None
        self._chart_hovered_name = None
        self._last_hover_sec = None
        self._playhead_sec = None
        self._playhead_raw_sec = None
        self._playhead_dur_sec = None
        self._playhead_name = None
        self._loop_range = None
        self._pending_loop_a = None
        self._is_scrubbing_wave = False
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

    def _offset_for(self, sample_name: Optional[str]) -> float:
        if not self._align_onset_enabled or not sample_name:
            return 0.0
        return float(self._sample_offsets.get(sample_name, 0.0))

    def _raw_to_display(self, sample_name: Optional[str], raw_sec: float) -> float:
        return float(raw_sec) - self._offset_for(sample_name)

    def _display_to_raw(self, sample_name: Optional[str], disp_sec: float) -> float:
        return max(0.0, float(disp_sec) + self._offset_for(sample_name))

    def set_align_onset_mode(self, enabled: bool) -> None:
        active = self._playhead_name or self.cmb_play_target.currentText()
        old_off = self._offset_for(active)
        saved_loop_raw = (
            (max(0.0, self._loop_range[0] + old_off), max(0.0, self._loop_range[1] + old_off))
            if self._loop_range is not None
            else None
        )
        self._align_onset_enabled = bool(enabled)
        if not self._results:
            return
        saved_raw = self._playhead_raw_sec
        saved_vis = {n: bool(d["visible"]) for n, d in self._series_artists.items()}
        self._draw_axes_content()
        for n, vis in saved_vis.items():
            if n in self._series_artists:
                self._series_artists[n]["visible"] = vis
        self._refresh_waveform_track(active)
        if saved_loop_raw is not None:
            new_off = self._offset_for(active)
            lo_d = saved_loop_raw[0] - new_off
            hi_d = saved_loop_raw[1] - new_off
            self._loop_range = (lo_d, hi_d)
            self._pending_loop_a = lo_d
            self.btn_clear_loop.setEnabled(True)
            self._update_loop_spans_visual(lo_d, hi_d)
        if saved_raw is not None:
            disp_s = self._raw_to_display(active, saved_raw)
            self._playhead_sec = disp_s
            self._sync_playhead_visuals(disp_s)
            self._update_hover_readout(disp_s, focus_name=active)
        self._apply_visual_state()
        self._refresh_anomaly_bar(active)

    def _key_for_result(self, r: SampleEvalResult) -> str:
        return self._key_by_obj.get(id(r), str(getattr(r, "name", "") or ""))

    def _resolve_sample_key(self, key_or_uid_or_name: str) -> str:
        raw = str(key_or_uid_or_name or "")
        if raw in self._series_artists:
            return raw
        if raw in self._uid_to_key:
            return self._uid_to_key[raw]
        return raw

    def _on_cmb_play_target_activated(self, idx: int) -> None:
        if idx < 0:
            return
        uid = self.cmb_play_target.itemData(idx, Qt.UserRole + 1)
        if uid and str(uid) in self._uid_to_key:
            self.switch_to_sample_key(str(uid))
        else:
            self.switch_to_sample_name(self.cmb_play_target.itemText(idx))

    def plot_timelines(self, results: List[SampleEvalResult]) -> None:
        ensure_canonical_sample_uids(results)
        self._results = results
        self._key_by_obj.clear()
        self._uid_to_key.clear()
        self._key_to_uid.clear()
        disambig = format_disambiguated_sample_labels(results)
        seen_keys: Dict[str, int] = {}
        self._sample_order = []
        for idx_r, r in enumerate(results):
            uid = get_sample_uid(r, idx_r)
            base_k = disambig.get(uid) or str(getattr(r, "name", "") or "")
            if base_k in seen_keys:
                seen_keys[base_k] += 1
                uniq_k = f"{base_k} #{seen_keys[base_k]}"
            else:
                seen_keys[base_k] = 1
                uniq_k = base_k
            self._key_by_obj[id(r)] = uniq_k
            self._uid_to_key[uid] = uniq_k
            self._key_to_uid[uniq_k] = uid
            self._sample_order.append(uniq_k)

        self._ab_pair.clear()
        self._ab_only_mode = False
        self._solo_active_mode = False
        self.btn_ab_only.blockSignals(True)
        self.btn_ab_only.setChecked(False)
        self.btn_ab_only.setVisible(len(results) >= 3)
        self.btn_ab_only.blockSignals(False)
        self.btn_solo_active.blockSignals(True)
        self.btn_solo_active.setChecked(False)
        self.btn_solo_active.blockSignals(False)
        self._active_anom_idx = -1
        self._callout_key = None
        self._waveform_cache.clear()
        self._sample_offsets = compute_speech_onset_offsets(results, key_fn=self._key_for_result)
        self._pill_hovered_name = None
        self._chart_hovered_name = None
        self._last_hover_sec = None
        self._playhead_sec = None
        self._playhead_raw_sec = None
        self._playhead_dur_sec = None
        self._playhead_name = None
        self._loop_range = None
        self._pending_loop_a = None
        self._is_scrubbing_wave = False
        self.btn_clear_loop.setEnabled(False)
        self._clear_pills()
        self.lbl_hover_info.setText(tr("tl.hover_idle"))

        if self._sample_offsets:
            lag_lines = [f"{k}: {v:+.2f}s" for k, v in self._sample_offsets.items()]
            self.btn_align_onset.setToolTip(tr("tl.align_onset_tip") + "\n" + " · ".join(lag_lines))
        else:
            self.btn_align_onset.setToolTip(tr("tl.align_onset_tip"))

        self.cmb_play_target.clear()
        for idx_r, r in enumerate(results):
            sk = self._key_for_result(r)
            uid = get_sample_uid(r, idx_r)
            self.cmb_play_target.addItem(sk, r.path)
            self.cmb_play_target.setItemData(idx_r, uid, Qt.UserRole + 1)
        for idx, r in enumerate(results):
            if not r.is_source:
                self.cmb_play_target.setCurrentIndex(idx)
                break

        # Seed A/B pair with source/primary VC + top competitor if available
        if len(results) >= 2:
            non_src = [self._key_for_result(r) for r in results if not r.is_source]
            if len(non_src) >= 2:
                self._ab_pair = [non_src[0], non_src[1]]
            else:
                self._ab_pair = [self._sample_order[0], self._sample_order[1]]
        elif len(results) == 1:
            self._ab_pair = [self._sample_order[0]]

        palette = ["#F2581B", "#3B82F6", "#16A34A", "#D97706", "#8B5CF6", "#06B6D4"]
        vc_i = 0
        if self._pill_lay.count() > 0:
            self._pill_lay.takeAt(self._pill_lay.count() - 1)
        for p_idx, r in enumerate(results, start=1):
            sk = self._key_for_result(r)
            color = "#5F6368" if r.is_source else palette[vc_i % len(palette)]
            if not r.is_source:
                vc_i += 1
            pill = _SamplePill(sk, color=color, index_num=p_idx, is_source=r.is_source)
            pill.hovered.connect(self._on_pill_hover)
            pill.unhovered.connect(self._on_pill_unhover)
            pill.switch_play_requested.connect(self.switch_to_sample_name)
            pill.toggled_visibility.connect(self._on_pill_toggle)
            pill.solo_requested.connect(self._on_pill_solo)
            self._pill_lay.addWidget(pill)
            self._pills[sk] = pill
        self._pill_lay.addStretch(1)

        self._draw_axes_content()
        active_name = self.cmb_play_target.currentText()
        self._refresh_waveform_track(active_name)
        self._apply_visual_state()
        self._refresh_anomaly_bar(active_name)
        QTimer.singleShot(0, self.pill_scroll, self.pill_scroll.refresh_clearance)
        QTimer.singleShot(0, self.anom_scroll, self.anom_scroll.refresh_clearance)

    def _draw_axes_content(self) -> None:
        self._series_artists.clear()
        self._anomalies_by_sample.clear()
        self._anom_halos.clear()
        self._hovered_anom = None
        if hasattr(self, "_anom_callout"):
            self._anom_callout.setVisible(False)
        self._crosshairs.clear()
        self._play_markers.clear()
        self._loop_spans.clear()
        self._wave_artists.clear()
        self._wave_prog_span = None
        self._wave_knob = None

        self.fig.clear()
        gs = self.fig.add_gridspec(4, 1, height_ratios=[1.0, 1.0, 0.88, 0.60], hspace=0.48)
        ax1 = self.fig.add_subplot(gs[0])
        ax_cl = self.fig.add_subplot(gs[1], sharex=ax1)
        ax2 = self.fig.add_subplot(gs[2], sharex=ax1)
        ax_wav = self.fig.add_subplot(gs[3], sharex=ax1)
        self._axes = (ax1, ax_cl, ax2, ax_wav)
        self._wave_ax = ax_wav

        palette = ["#F2581B", "#3B82F6", "#16A34A", "#D97706", "#8B5CF6", "#06B6D4"]
        vc_i = 0
        has_ut = False
        has_cl = False
        has_spk = False
        is_zh = get_ui_language() == "zh"
        min_disp_x = 0.0
        max_disp_x = 1.0

        for r in self._results:
            sk = self._key_for_result(r)
            color = "#5F6368" if r.is_source else palette[vc_i % len(palette)]
            ls = "--" if r.is_source else "-"
            if not r.is_source:
                vc_i += 1
            off = self._offset_for(sk)
            dur_r = float((r.dsp or {}).get("duration_sec") or 0.0)
            if dur_r > 0:
                max_disp_x = max(max_disp_x, dur_r - off)

            s_lines: List[Any] = []
            s_scats: List[Any] = []
            base_lws: List[float] = []
            raw_anoms: List[Dict[str, Any]] = []
            axis_anoms: Dict[int, List[Dict[str, Any]]] = {0: [], 1: [], 2: []}

            # Track 0: UTMOSv2 (or SingMOS-Pro in Singing Mode when UTMOS absent)
            sm_tl = r.timelines.get("singmos") or []
            ut = r.timelines.get("utmos") or sm_tl
            ut_is_sing = bool(sm_tl) and not bool(r.timelines.get("utmos"))
            ut_pts = [((p["start"] + p["end"]) / 2.0 - off, float(p["score"]), p) for p in ut]
            ut_mean = 0.0
            if ut_pts:
                has_ut = True
                xs = [pt[0] for pt in ut_pts]
                ys = [pt[1] for pt in ut_pts]
                min_disp_x = min(min_disp_x, float(xs[0]))
                max_disp_x = max(max_disp_x, float(ut[-1].get("end", 0.0)) - off)
                (ln,) = ax1.plot(xs, ys, linestyle=ls, marker="o", markersize=3.5, linewidth=1.7, color=color)
                s_lines.append(ln)
                base_lws.append(1.7)
                mean_y = float(np.mean(ys))
                ut_mean = mean_y
                bad_pts = [(x, y) for x, y in zip(xs, ys) if y < 2.2 or (y - mean_y) <= -0.45]
                if bad_pts:
                    sc = ax1.scatter([p[0] for p in bad_pts], [p[1] for p in bad_pts], color="#D93025", marker="x", s=46, zorder=5)
                    s_scats.append(sc)
                    tag_nm = tr("tl.anom_singmos_dip") if ut_is_sing else tr("tl.anom_utmos_dip")
                    for bx, by in bad_pts:
                        raw_anoms.append({"sec": float(bx), "label": tag_nm, "prio": 2})
                        diff_m = float(by) - mean_y
                        detail_txt = tr("tl.callout_utmos", y=by, diff=diff_m)
                        axis_anoms[0].append({
                            "is_anomaly": True,
                            "ax_idx": 0,
                            "x": float(bx),
                            "raw_sec": max(0.0, float(bx) + off),
                            "y": float(by),
                            "sample_name": sk,
                            "color": color,
                            "title": f"⚠ {float(bx):04.1f}s · {tag_nm}",
                            "detail": detail_txt,
                        })

            cl = r.timelines.get("clarity") or []
            cl_pts = [((p["start"] + p["end"]) / 2.0 - off, float(p["score"]), p) for p in cl]
            if cl_pts:
                has_cl = True
                xs = [pt[0] for pt in cl_pts]
                ys = [pt[1] for pt in cl_pts]
                min_disp_x = min(min_disp_x, float(xs[0]))
                max_disp_x = max(max_disp_x, float(cl[-1].get("end", 0.0)) - off)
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
                    for bx, by, rp in bad_cl:
                        sm = float(rp.get("smear_pct") or 0.0)
                        mh = float(rp.get("mid_hnr") or 0.0)
                        lbl = tr("tl.anom_smear") if sm >= 25.0 else tr("tl.anom_low_clarity")
                        raw_anoms.append({"sec": float(bx), "label": lbl, "prio": 3})
                        detail_txt = tr("tl.callout_clarity", y=by, mh=mh, sm=sm)
                        axis_anoms[1].append({
                            "is_anomaly": True,
                            "ax_idx": 1,
                            "x": float(bx),
                            "raw_sec": max(0.0, float(bx) + off),
                            "y": float(by),
                            "sample_name": sk,
                            "color": color,
                            "title": f"⚠ {float(bx):04.1f}s · {lbl}",
                            "detail": detail_txt,
                        })

            sp = r.timelines.get("timbre") or []
            sp_pts = [((p["start"] + p["end"]) / 2.0 - off, float(p["sim"]), p) for p in sp]
            if sp_pts:
                has_spk = True
                xs = [pt[0] for pt in sp_pts]
                ys = [pt[1] for pt in sp_pts]
                min_disp_x = min(min_disp_x, float(xs[0]))
                max_disp_x = max(max_disp_x, float(sp[-1].get("end", 0.0)) - off)
                (ln,) = ax2.plot(xs, ys, linestyle=ls, marker="s", markersize=3.0, linewidth=1.7, color=color)
                s_lines.append(ln)
                base_lws.append(1.7)
                bad_pts = [(x, y) for x, y in zip(xs, ys) if y < 0.72]
                if bad_pts:
                    sc = ax2.scatter([p[0] for p in bad_pts], [p[1] for p in bad_pts], color="#D93025", marker="x", s=46, zorder=5)
                    s_scats.append(sc)
                    lbl_t = tr("tl.anom_timbre_drift")
                    for bx, by in bad_pts:
                        raw_anoms.append({"sec": float(bx), "label": lbl_t, "prio": 1})
                        detail_txt = tr("tl.callout_timbre", y=by)
                        axis_anoms[2].append({
                            "is_anomaly": True,
                            "ax_idx": 2,
                            "x": float(bx),
                            "raw_sec": max(0.0, float(bx) + off),
                            "y": float(by),
                            "sample_name": sk,
                            "color": color,
                            "title": f"⚠ {float(bx):04.1f}s · {lbl_t}",
                            "detail": detail_txt,
                        })

            sing_tl = r.timelines.get("sing_pitch") or []
            bad_sing_pts = []
            for p_item in sing_tl:
                bx = (float(p_item["start"]) + float(p_item["end"])) / 2.0 - off
                sc_val = float(p_item.get("score") or 5.0)
                brk_v = float(p_item.get("break_pct") or 0.0)
                rmse_v = p_item.get("rmse_st")
                if brk_v >= 5.0 or (rmse_v is not None and float(rmse_v) >= 1.5) or sc_val < 2.6:
                    lbl_s = tr("tl.anom_vocal_crack") if brk_v >= 5.0 else tr("tl.anom_off_key")
                    raw_anoms.append({"sec": float(bx), "label": lbl_s, "prio": 3})
                    y_mapped = float(np.clip(0.48 + 0.50 * (sc_val - 1.0) / 4.0, 0.48, 0.98))
                    bad_sing_pts.append((bx, y_mapped, lbl_s, brk_v, rmse_v, sc_val))
            if bad_sing_pts:
                sc_s = ax2.scatter([p[0] for p in bad_sing_pts], [p[1] for p in bad_sing_pts], color="#D93025", marker="x", s=44, zorder=5)
                s_scats.append(sc_s)
                for bx, by_m, lbl_s, brk_v, rmse_v, sc_val in bad_sing_pts:
                    rmse_str = tr("tl.callout_sing_rmse", rmse=float(rmse_v)) if rmse_v is not None else ""
                    detail_txt = tr("tl.callout_sing", sc=sc_val, brk=brk_v, rmse=rmse_str)
                    axis_anoms[2].append({
                        "is_anomaly": True,
                        "ax_idx": 2,
                        "x": float(bx),
                        "raw_sec": max(0.0, float(bx) + off),
                        "y": float(by_m),
                        "sample_name": sk,
                        "color": color,
                        "title": f"⚠ {float(bx):04.1f}s · {lbl_s}",
                        "detail": detail_txt,
                    })

            self._anomalies_by_sample[sk] = self._merge_sample_anomalies(raw_anoms)
            self._series_artists[sk] = {
                "path": r.path,
                "display_name": r.name,
                "sample_uid": self._key_to_uid.get(sk, ""),
                "lines": s_lines,
                "scatters": s_scats,
                "base_lws": base_lws,
                "visible": True,
                "color": color,
                "ut_pts": ut_pts,
                "ut_mean": ut_mean,
                "ut_is_sing": ut_is_sing,
                "cl_pts": cl_pts,
                "sp_pts": sp_pts,
                "axis_anoms": axis_anoms,
            }

        tok = get_theme_tokens(get_current_theme())
        self.fig.patch.set_alpha(0.0)
        for idx_ax, ax in enumerate((ax1, ax_cl, ax2, ax_wav)):
            ax.set_facecolor(tok["surface"])
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.spines["left"].set_color(tok["hairline_strong"])
            ax.spines["bottom"].set_color(tok["hairline_strong"])
            ax.tick_params(colors=tok["ink_sub"], labelsize=8, labelbottom=(idx_ax == 3))
            ax.grid(True, axis="x", color=tok["hairline"], linestyle="-", linewidth=0.7)
            if idx_ax < 3:
                ax.grid(True, axis="y", color=tok["hairline"], linestyle="-", linewidth=0.8)
            ch = ax.axvline(0.0, color=tok["ink_sub"], linestyle="--", linewidth=0.95, alpha=0.75, visible=False, zorder=8)
            pm = ax.axvline(0.0, color=tok["accent"], linestyle="-", linewidth=1.45, alpha=0.88, visible=False, zorder=9)
            sp_poly = ax.axvspan(0.0, 0.0, color=tok["accent"], alpha=0.14, visible=False, zorder=1)
            self._crosshairs.append(ch)
            self._play_markers.append(pm)
            self._loop_spans.append(sp_poly)
            if idx_ax < 3:
                (halo,) = ax.plot(
                    [0.0],
                    [0.0],
                    marker="o",
                    markersize=12,
                    markerfacecolor="none",
                    markeredgecolor=tok["crimson"],
                    markeredgewidth=2.2,
                    visible=False,
                    zorder=15,
                )
                self._anom_halos.append(halo)

        ax1.set_title(tr("tl.utmos_title"), fontsize=9.0, fontweight="bold", color=tok["ink"], loc="left")
        ax1.set_ylabel(tr("tl.utmos_ylabel"), fontsize=8.4, color=tok["ink_sub"])
        ax1.set_ylim(1.0, 5.0)
        if not has_ut:
            ax1.text(0.5, 0.5, tr("tl.utmos_disabled"), ha="center", va="center", transform=ax1.transAxes, color=tok["ink_muted"])

        x_lo = 0.0 if not self._align_onset_enabled else min(0.0, min_disp_x)
        ax1.set_xlim(x_lo, max(1.0, max_disp_x))

        ax_cl.set_title(tr("tl.clarity_title"), fontsize=9.0, fontweight="bold", color=tok["ink"], loc="left")
        ax_cl.set_ylabel(tr("tl.clarity_ylabel"), fontsize=8.4, color=tok["ink_sub"])
        ax_cl.set_ylim(0.9, 5.1)
        ax_cl.axhline(2.2, color=tok["crimson"], linestyle=":", linewidth=1.0, alpha=0.65)
        if not has_cl:
            ax_cl.text(0.5, 0.5, tr("tl.clarity_disabled"), ha="center", va="center", transform=ax_cl.transAxes, color=tok["ink_muted"])

        ax2.set_title(tr("tl.timbre_title"), fontsize=9.0, fontweight="bold", color=tok["ink"], loc="left")
        ax2.set_ylabel(tr("tl.timbre_ylabel"), fontsize=8.4, color=tok["ink_sub"])
        ax2.set_ylim(0.45, 1.02)
        ax2.axhline(0.72, color=tok["crimson"], linestyle=":", linewidth=1.0, alpha=0.65)
        if not has_spk:
            ax2.text(0.5, 0.5, tr("tl.timbre_disabled"), ha="center", va="center", transform=ax2.transAxes, color=tok["ink_muted"])

        ax_wav.set_title(tr("tl.wave_title"), fontsize=9.0, fontweight="bold", color=tok["accent"], loc="left")
        ax_wav.set_ylabel(tr("tl.wave_ylabel"), fontsize=8.4, color=tok["ink_sub"])
        ax_wav.set_xlabel(tr("tl.xlabel"), fontsize=8.4, color=tok["ink_sub"], labelpad=3)
        ax_wav.set_yticks([])
        ax_wav.set_ylim(-1.08, 1.08)
        ax_wav.axhline(0.0, color=tok["hairline_strong"], linewidth=0.8, zorder=1)
        ax_wav.set_facecolor(tok["surface_alt"])

        self.fig.subplots_adjust(left=0.072, right=0.985, top=0.945, bottom=0.115, hspace=0.46)

    def _get_waveform_envelope(self, path: str) -> Tuple[np.ndarray, np.ndarray, np.ndarray, float]:
        res = str(Path(path).resolve()) if path else ""
        if res and res in self._waveform_cache:
            self._waveform_cache.move_to_end(res)
            return self._waveform_cache[res]
        env = extract_waveform_envelope(path, num_bins=640)
        if res:
            self._waveform_cache[res] = env
            self._waveform_cache.move_to_end(res)
            while len(self._waveform_cache) > 32:
                self._waveform_cache.popitem(last=False)
        return env

    def _refresh_waveform_track(self, sample_name: Optional[str]) -> None:
        if self._wave_ax is None:
            return
        for art in self._wave_artists:
            try:
                art.remove()
            except Exception:
                pass
        self._wave_artists.clear()
        self._wave_prog_span = None
        self._wave_knob = None

        target = sample_name or self._playhead_name or self.cmb_play_target.currentText()
        info = self._series_artists.get(target or "")
        if not info:
            self.canvas.draw_idle()
            return

        ax = self._wave_ax
        off = self._offset_for(target)
        color = info["color"]
        ts, env_min, env_max, dur = self._get_waveform_envelope(str(info.get("path") or ""))
        if dur <= 0.0:
            r_obj = next((r for r in self._results if self._key_for_result(r) == target), None)
            dur = float(((r_obj.dsp or {}).get("duration_sec") or 0.0) if r_obj else 0.0)
        clip_start = -off
        clip_end = (dur - off) if dur > 0 else float(ax.get_xlim()[1])
        self._wave_clip_start_disp = clip_start

        if len(ts) > 0:
            ts_disp = ts - off
            poly = ax.fill_between(ts_disp, env_min, env_max, color=color, alpha=0.34, linewidth=0.4, zorder=3)
            self._wave_artists.append(poly)

        tok = get_theme_tokens(get_current_theme())
        x_lo, x_hi = ax.get_xlim()
        if dur > 0 and clip_end < x_hi - 0.05:
            shade = ax.axvspan(clip_end, x_hi, color=tok["inset"], alpha=0.72, zorder=1)
            end_ln = ax.axvline(clip_end, color=tok["ink_muted"], linestyle="--", linewidth=1.0, alpha=0.85, zorder=4)
            end_txt = ax.text(
                clip_end,
                0.86,
                f" {tr('tl.clip_end')}",
                color=tok["ink_sub"],
                fontsize=7.5,
                va="top",
                ha="left",
                zorder=6,
            )
            self._wave_artists.extend([shade, end_ln, end_txt])

        prog_span = ax.axvspan(clip_start, clip_start, color=tok["accent"], alpha=0.14, visible=False, zorder=2)
        (knob,) = ax.plot(
            [clip_start],
            [0.0],
            marker="o",
            markersize=7.5,
            color=tok["accent"],
            markeredgecolor=tok["surface"],
            markeredgewidth=1.4,
            visible=False,
            zorder=10,
        )
        self._wave_prog_span = prog_span
        self._wave_knob = knob
        self._wave_artists.extend([prog_span, knob])
        if self._playhead_sec is not None:
            self._sync_playhead_visuals(self._playhead_sec)
        else:
            self.canvas.draw_idle()

    def _sync_playhead_visuals(self, disp_sec: float) -> None:
        for pm in self._play_markers:
            pm.set_xdata([disp_sec, disp_sec])
            pm.set_visible(True)
        if self._wave_prog_span is not None:
            x0 = self._wave_clip_start_disp
            if disp_sec > x0:
                if hasattr(self._wave_prog_span, "set_x"):
                    self._wave_prog_span.set_x(x0)
                    self._wave_prog_span.set_width(disp_sec - x0)
                else:
                    self._wave_prog_span.set_xy([[x0, -1.08], [x0, 1.08], [disp_sec, 1.08], [disp_sec, -1.08], [x0, -1.08]])
                self._wave_prog_span.set_visible(True)
            else:
                self._wave_prog_span.set_visible(False)
        if self._wave_knob is not None:
            self._wave_knob.set_data([disp_sec], [0.0])
            self._wave_knob.set_visible(True)

    def _refresh_anomaly_bar(self, sample_name: Optional[str] = None) -> None:
        self._clear_anomalies()
        target = sample_name or self._playhead_name or self.cmb_play_target.currentText()
        anoms = self._anomalies_by_sample.get(target or "", [])
        if self._anom_lay.count() > 0:
            self._anom_lay.takeAt(self._anom_lay.count() - 1)

        tok = get_theme_tokens(get_current_theme())
        if not anoms:
            self._active_anom_idx = -1
            self.lbl_anom_count.setText(tr("tl.anom_count_zero"))
            self.lbl_anom_count.setStyleSheet(
                f"background:{tok['inset']};color:{tok['ink_sub']};border:1px solid {tok['hairline_strong']};"
                "border-radius:11px;padding:0px 8px;font-size:11px;font-weight:600;"
            )
            lbl = QLabel(tr("tl.no_anom"))
            lbl.setStyleSheet(f"color:{tok['ink_muted']};font-size:11px;")
            self._anom_lay.addWidget(lbl)
            self._anom_lay.addStretch(1)
            self.btn_prev_anom.setEnabled(False)
            self.btn_next_anom.setEnabled(False)
            return

        self.btn_prev_anom.setEnabled(True)
        self.btn_next_anom.setEnabled(True)
        for it in anoms[:18]:
            sec = float(it["sec"])
            btn = _AnomChipButton(sec, f"⚠ {sec:04.1f}s {it['label']}")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(22)
            btn.clicked.connect(lambda _=False, s=sec, n=target: self.jump_to_anomaly(s, sample_name=n))
            btn.chip_hovered.connect(lambda s, n=target: self._on_chip_hovered(s, n))
            btn.chip_unhovered.connect(lambda: self._show_anom_callout(None))
            self._anom_lay.addWidget(btn)
            self._anom_buttons.append((sec, btn))
        self._anom_lay.addStretch(1)
        if self._active_anom_idx >= len(self._anom_buttons):
            self._active_anom_idx = -1
        self._update_anom_chip_styles()
        QTimer.singleShot(0, self.anom_scroll, self.anom_scroll.refresh_clearance)

    def _update_anom_chip_styles(self) -> None:
        total = len(self._anom_buttons)
        if total == 0:
            tok = get_theme_tokens(get_current_theme())
            self.lbl_anom_count.setText(tr("tl.anom_count_zero"))
            self.lbl_anom_count.setStyleSheet(
                f"background:{tok['inset']};color:{tok['ink_sub']};border:1px solid {tok['hairline_strong']};"
                "border-radius:11px;padding:0px 8px;font-size:11px;font-weight:600;"
            )
            return
        if 0 <= self._active_anom_idx < total:
            self.lbl_anom_count.setText(tr("tl.anom_count", cur=self._active_anom_idx + 1, total=total))
            self.lbl_anom_count.setStyleSheet(
                "background:#D93025;color:#FFFFFF;border:1px solid #B31412;"
                "border-radius:11px;padding:0px 8px;font-size:11px;font-weight:700;"
            )
        else:
            self.lbl_anom_count.setText(tr("tl.anom_count_idle", total=total))
            self.lbl_anom_count.setStyleSheet(
                "background:#FCE8E6;color:#C5221F;border:1px solid #F6AEA9;"
                "border-radius:11px;padding:0px 8px;font-size:11px;font-weight:600;"
            )
        for i, (_sec, btn) in enumerate(self._anom_buttons):
            if i == self._active_anom_idx:
                btn.setStyleSheet(
                    "QPushButton{background:#D93025;color:#FFFFFF;border:1.2px solid #A50E0E;"
                    "border-radius:11px;padding:1px 8px;font-size:11px;font-weight:700;}"
                    "QPushButton:hover{background:#C5221F;}"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton{background:#FCE8E6;color:#C5221F;border:1px solid #F6AEA9;"
                    "border-radius:11px;padding:1px 8px;font-size:11px;font-weight:600;}"
                    "QPushButton:hover{background:#FAD2CF;}"
                )

    def _find_axis_anom_near_sec(self, sample_name: Optional[str], sec: float) -> Optional[Dict[str, Any]]:
        info = self._series_artists.get(sample_name or "")
        if not info or not info.get("visible"):
            return None
        best = None
        best_dx = float("inf")
        for ax_idx in (1, 0, 2):
            for anom in info.get("axis_anoms", {}).get(ax_idx, []):
                dx = abs(float(anom["x"]) - float(sec))
                if dx < best_dx:
                    best_dx = dx
                    best = anom
        return best if best_dx <= 0.9 else None

    def _active_focus_name(self) -> Optional[str]:
        for cand in (self._playhead_name, self._pill_hovered_name, self._chart_hovered_name):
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
                sc.set_visible(vis and not dimmed)
                sc.set_alpha(alpha)
                sc.set_zorder(z_scat)
            pill = self._pills.get(name)
            if pill is not None:
                pill.set_state(visible=vis, focused=is_foc, playing=is_playing)

        if self._last_hover_sec is not None:
            self._update_hover_readout(self._last_hover_sec, focus_name=focus)
        self.canvas.draw_idle()

    def _select_play_target_by_key(self, sample_uid: str) -> None:
        for i in range(self.cmb_play_target.count()):
            if str(self.cmb_play_target.itemData(i, Qt.UserRole + 1) or "") == str(sample_uid):
                self.cmb_play_target.blockSignals(True)
                self.cmb_play_target.setCurrentIndex(i)
                self.cmb_play_target.blockSignals(False)
                return

    def switch_to_sample_key(self, sample_uid: str) -> None:
        sk = self._uid_to_key.get(str(sample_uid), "")
        if sk:
            self.switch_to_sample_name(sk)

    def focus_raw_segment(
        self,
        sample_key_or_uid: str,
        raw_start_sec: Optional[float] = None,
        raw_end_sec: Optional[float] = None,
        raw_focus_sec: Optional[float] = None,
        auto_play: bool = True,
    ) -> None:
        """Select a sample by stable key/uid, align raw->display coordinates, set/clear loop, and emit at most ONE play seek."""
        sk = self._resolve_sample_key(sample_key_or_uid)
        info = self._series_artists.get(sk)
        if not info:
            return
        if self._solo_active_mode:
            for n, d in self._series_artists.items():
                d["visible"] = (n == sk)
        elif not info.get("visible"):
            info["visible"] = True
        self._record_ab_history(sk)
        if self._ab_only_mode and not self._solo_active_mode:
            keep = set(self._ab_pair)
            for n, d in self._series_artists.items():
                d["visible"] = n in keep

        self._playhead_name = sk
        self._chart_hovered_name = None
        self._select_play_target_by_name(sk)
        self._refresh_waveform_track(sk)
        self._refresh_anomaly_bar(sk)

        has_seg = (
            raw_start_sec is not None
            and raw_end_sec is not None
            and (float(raw_end_sec) - float(raw_start_sec)) >= 0.15
        )
        if has_seg:
            r_lo = max(0.0, float(raw_start_sec))
            r_hi = max(r_lo + 0.15, float(raw_end_sec))
            r_foc = float(raw_focus_sec) if raw_focus_sec is not None else r_lo
            d_lo = self._raw_to_display(sk, r_lo)
            d_hi = self._raw_to_display(sk, r_hi)
            d_foc = self._raw_to_display(sk, r_foc)
            self._loop_range = (d_lo, d_hi)
            self._pending_loop_a = d_lo
            self.btn_clear_loop.setEnabled(True)
            self._update_loop_spans_visual(d_lo, d_hi)
            self.loop_range_changed.emit((r_lo, r_hi))
            self._playhead_sec = d_lo
            self._playhead_raw_sec = r_lo
            self._sync_playhead_visuals(d_lo)
            self._show_anom_callout(self._find_axis_anom_near_sec(sk, d_foc))
            seek_raw = r_lo
        else:
            self._loop_range = None
            self._pending_loop_a = None
            self.btn_clear_loop.setEnabled(False)
            self._update_loop_spans_visual(None, None)
            self.loop_range_changed.emit(None)
            d_zero = self._raw_to_display(sk, 0.0)
            self._playhead_sec = d_zero
            self._playhead_raw_sec = 0.0
            self._sync_playhead_visuals(d_zero)
            self._show_anom_callout(None)
            seek_raw = 0.0

        self._apply_visual_state()
        if auto_play and info.get("path"):
            disp_lbl = str(info.get("display_name") or sk)
            self.seek_play_requested.emit(str(info["path"]), disp_lbl, float(seek_raw))

    def _select_play_target_by_name(self, name: str) -> None:
        sk = self._resolve_sample_key(name)
        idx = self.cmb_play_target.findText(sk)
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
        if self._solo_active_mode:
            for n, d in self._series_artists.items():
                d["visible"] = (n == name)
        elif self._ab_only_mode:
            if not info["visible"]:
                info["visible"] = True
        else:
            if not info["visible"]:
                info["visible"] = True
        self._record_ab_history(name)
        if self._ab_only_mode and not self._solo_active_mode:
            keep = set(self._ab_pair)
            for n, d in self._series_artists.items():
                d["visible"] = n in keep
        self._playhead_name = name
        self._chart_hovered_name = None
        self._active_anom_idx = -1
        self._show_anom_callout(None)
        self._select_play_target_by_name(name)
        self._refresh_waveform_track(name)
        self._apply_visual_state()
        self._refresh_anomaly_bar(name)
        if info.get("path"):
            if self._align_onset_enabled and self._playhead_sec is not None:
                target_raw = self._display_to_raw(name, self._playhead_sec)
                self._playhead_raw_sec = target_raw
                if self._loop_range is not None:
                    lo_r = self._display_to_raw(name, self._loop_range[0])
                    hi_r = max(lo_r + 0.15, self._display_to_raw(name, self._loop_range[1]))
                    self.loop_range_changed.emit((lo_r, hi_r))
                self.seek_play_requested.emit(str(info["path"]), name, target_raw)
            else:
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

    def set_solo_active_mode(self, enabled: bool) -> None:
        self._solo_active_mode = bool(enabled)
        self.btn_solo_active.blockSignals(True)
        self.btn_solo_active.setChecked(self._solo_active_mode)
        self.btn_solo_active.blockSignals(False)
        if not self._series_artists:
            return
        if self._solo_active_mode:
            self._ab_only_mode = False
            self.btn_ab_only.blockSignals(True)
            self.btn_ab_only.setChecked(False)
            self.btn_ab_only.blockSignals(False)
            target = (
                self._playhead_name
                or self.cmb_play_target.currentText()
                or (self._sample_order[0] if self._sample_order else None)
            )
            if target and target in self._series_artists:
                self._playhead_name = target
                self._select_play_target_by_name(target)
                for n, d in self._series_artists.items():
                    d["visible"] = (n == target)
                self._refresh_waveform_track(target)
                self._refresh_anomaly_bar(target)
        else:
            for d in self._series_artists.values():
                d["visible"] = True
        self._apply_visual_state()

    def set_ab_only_mode(self, enabled: bool) -> None:
        self._ab_only_mode = bool(enabled)
        if self._ab_only_mode:
            self._solo_active_mode = False
            self.btn_solo_active.blockSignals(True)
            self.btn_solo_active.setChecked(False)
            self.btn_solo_active.blockSignals(False)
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

    def jump_to_anomaly(self, anom_sec: float, sample_name: Optional[str] = None, _anom_idx: Optional[int] = None) -> None:
        target = sample_name or self._playhead_name or self.cmb_play_target.currentText()
        info = self._series_artists.get(target or "")
        if not info:
            return
        if self._solo_active_mode:
            for n, d in self._series_artists.items():
                d["visible"] = (n == target)
        elif not info.get("visible"):
            info["visible"] = True

        changed_target = target != self._playhead_name
        seek_disp = max(0.0, float(anom_sec) - 0.4)
        seek_raw = self._display_to_raw(target, seek_disp)
        self._playhead_name = target
        self._chart_hovered_name = None
        self._playhead_sec = seek_disp
        self._playhead_raw_sec = seek_raw
        self._record_ab_history(target)
        self._select_play_target_by_name(target)
        self._refresh_waveform_track(target)
        self._sync_playhead_visuals(seek_disp)
        self._apply_visual_state()
        if changed_target or not self._anom_buttons:
            self._refresh_anomaly_bar(target)

        matched_idx = -1
        if _anom_idx is not None and 0 <= _anom_idx < len(self._anom_buttons):
            matched_idx = int(_anom_idx)
        elif self._anom_buttons:
            matched_idx = min(
                range(len(self._anom_buttons)),
                key=lambda i: abs(self._anom_buttons[i][0] - float(anom_sec)),
            )
        self._active_anom_idx = matched_idx
        self._update_anom_chip_styles()
        if 0 <= matched_idx < len(self._anom_buttons):
            self.anom_scroll.ensureWidgetVisible(self._anom_buttons[matched_idx][1], 28, 0)

        matched_callout = self._find_axis_anom_near_sec(target, float(anom_sec))
        self._show_anom_callout(matched_callout)

        if info.get("path"):
            self.seek_play_requested.emit(str(info["path"]), str(target), seek_raw)

    def jump_prev_anomaly(self) -> None:
        target = self._playhead_name or self.cmb_play_target.currentText()
        anoms = self._anomalies_by_sample.get(target or "", [])[:18]
        if not anoms:
            return
        if 0 <= self._active_anom_idx < len(anoms):
            idx = (self._active_anom_idx - 1) % len(anoms)
        else:
            cur = float(self._playhead_sec or 0.0)
            prevs = [i for i, a in enumerate(anoms) if (a["sec"] - 0.4) < (cur - 0.35)]
            idx = prevs[-1] if prevs else len(anoms) - 1
        self.jump_to_anomaly(float(anoms[idx]["sec"]), sample_name=target, _anom_idx=idx)

    def jump_next_anomaly(self) -> None:
        target = self._playhead_name or self.cmb_play_target.currentText()
        anoms = self._anomalies_by_sample.get(target or "", [])[:18]
        if not anoms:
            return
        if 0 <= self._active_anom_idx < len(anoms):
            idx = (self._active_anom_idx + 1) % len(anoms)
        else:
            cur = float(self._playhead_sec or 0.0)
            idx = next((i for i, a in enumerate(anoms) if (a["sec"] - 0.4) > (cur + 0.35)), 0)
        self.jump_to_anomaly(float(anoms[idx]["sec"]), sample_name=target, _anom_idx=idx)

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
        lo = min(float(start_sec), float(end_sec))
        hi = max(lo + 0.15, max(float(start_sec), float(end_sec)))
        self._loop_range = (lo, hi)
        self._pending_loop_a = lo
        self.btn_clear_loop.setEnabled(True)
        self._update_loop_spans_visual(lo, hi)
        if emit_signal:
            active = self._playhead_name or self.cmb_play_target.currentText()
            lo_raw = self._display_to_raw(active, lo)
            hi_raw = max(lo_raw + 0.15, self._display_to_raw(active, hi))
            self.loop_range_changed.emit((lo_raw, hi_raw))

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
        self._solo_active_mode = False
        self.btn_ab_only.blockSignals(True)
        self.btn_ab_only.setChecked(False)
        self.btn_ab_only.blockSignals(False)
        self.btn_solo_active.blockSignals(True)
        self.btn_solo_active.setChecked(False)
        self.btn_solo_active.blockSignals(False)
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
        if len(vis_names) != 1 and self._solo_active_mode:
            self._solo_active_mode = False
            self.btn_solo_active.blockSignals(True)
            self.btn_solo_active.setChecked(False)
            self.btn_solo_active.blockSignals(False)
        if len(vis_names) == 1:
            self._select_play_target_by_name(vis_names[0])
        self._apply_visual_state()

    def _on_pill_solo(self, name: str) -> None:
        vis_names = [n for n, d in self._series_artists.items() if d["visible"]]
        already_solo = (len(vis_names) == 1 and vis_names[0] == name)
        if already_solo:
            self.show_all_samples()
            return
        self._ab_only_mode = False
        self.btn_ab_only.blockSignals(True)
        self.btn_ab_only.setChecked(False)
        self.btn_ab_only.blockSignals(False)
        self._solo_active_mode = True
        self.btn_solo_active.blockSignals(True)
        self.btn_solo_active.setChecked(True)
        self.btn_solo_active.blockSignals(False)
        for n, d in self._series_artists.items():
            d["visible"] = (n == name)
        self._playhead_name = name
        self._chart_hovered_name = None
        self._active_anom_idx = -1
        self._show_anom_callout(None)
        self._select_play_target_by_name(name)
        self._refresh_waveform_track(name)
        self._refresh_anomaly_bar(name)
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
                ex.append(tr("tl.readout_smear", sm=sm))
            tail = f" ({' · '.join(ex)})" if ex else ""
            parts.append(f"{tr('tl.readout_clarity', v=cl_p[1])}{tail}")

        ut_p = self._nearest_pt(info["ut_pts"], x_sec)
        if ut_p is not None and abs(ut_p[0] - x_sec) <= 3.0:
            parts.append(f"UTMOS {ut_p[1]:.2f}")

        sp_p = self._nearest_pt(info["sp_pts"], x_sec)
        if sp_p is not None and abs(sp_p[0] - x_sec) <= 3.0:
            parts.append(tr("tl.readout_timbre", v=sp_p[1]))

        detail = " · ".join(parts) if parts else tr("tl.no_point")
        if self._playhead_sec is not None and abs(x_sec - self._playhead_sec) < 1e-4:
            dur_str = f" / {_fmt_tl_sec(self._playhead_dur_sec)}" if (self._playhead_dur_sec and self._playhead_dur_sec > 0) else ""
            raw_s = self._playhead_raw_sec if self._playhead_raw_sec is not None else self._display_to_raw(target, x_sec)
            if self._align_onset_enabled:
                prefix = f"▶ {tr('tl.aligned_prefix')} {_fmt_tl_sec(x_sec)} ({tr('tl.file_prefix')} {_fmt_tl_sec(raw_s)}{dur_str})"
            else:
                prefix = f"▶ {_fmt_tl_sec(raw_s)}{dur_str}"
        else:
            raw_h = self._display_to_raw(target, x_sec)
            if self._align_onset_enabled:
                prefix = f"{tr('tl.aligned_prefix')} {_fmt_tl_sec(x_sec)} ({tr('tl.file_prefix')} {_fmt_tl_sec(raw_h)})"
            else:
                prefix = _fmt_tl_sec(x_sec)
        self.lbl_hover_info.setText(f"{prefix}  |  {target}:  {detail}")
        tok = get_theme_tokens(get_current_theme())
        self.lbl_hover_info.setStyleSheet(
            f"background:{tok['accent_soft']};color:{tok['ink']};border:1px solid {info['color']};"
            "border-radius:6px;padding:0px 10px;font-size:11.5px;font-weight:600;"
            "font-family:Consolas, Menlo, 'Microsoft YaHei', sans-serif;"
        )

    def set_playhead_position(self, path: str, pos_ms: int, dur_ms: int) -> None:
        """Synchronize the 4-track blue playhead line, 1:1 waveform knob, and readout at ms granularity."""
        if not self._axes or not self._series_artists:
            return
        raw_sec = max(0.0, float(pos_ms) / 1000.0)
        dur_sec = max(0.0, float(dur_ms) / 1000.0) if dur_ms > 0 else None
        self._playhead_raw_sec = raw_sec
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
                self._refresh_waveform_track(matched_name)
                self._refresh_anomaly_bar(matched_name)
                self._apply_visual_state()

        active_name = matched_name or self._playhead_name or self.cmb_play_target.currentText()
        disp_sec = self._raw_to_display(active_name, raw_sec)
        self._playhead_sec = disp_sec
        self._sync_playhead_visuals(disp_sec)

        if self._last_hover_sec is None:
            self._update_hover_readout(disp_sec, focus_name=self._active_focus_name() or self._playhead_name)

        if self.isVisible():
            self.canvas.draw_idle()

    def _on_mouse_move(self, event) -> None:
        if not self._axes or event.inaxes not in self._axes or event.xdata is None:
            if self._crosshairs and any(ch.get_visible() for ch in self._crosshairs):
                self._on_mouse_leave(event)
            return
        x = float(event.xdata)
        if self._is_scrubbing_wave:
            self._playhead_sec = x
            self._sync_playhead_visuals(x)
            self._update_hover_readout(x, focus_name=self._playhead_name or self.cmb_play_target.currentText())
            self.canvas.draw_idle()
            return
        if self._drag_start_sec is not None:
            if abs(x - self._drag_start_sec) >= 0.18:
                self._is_dragging_loop = True
                self._update_loop_spans_visual(min(self._drag_start_sec, x), max(self._drag_start_sec, x))
        self._last_hover_sec = x
        for ch in self._crosshairs:
            ch.set_xdata([x, x])
            ch.set_visible(True)

        # Only highlight curves on hover while no active voice is locked
        ax = event.inaxes
        ax_idx = self._axes.index(ax)
        locked_name = (
            self._playhead_name
            if (self._playhead_name and self._series_artists.get(self._playhead_name, {}).get("visible"))
            else None
        )
        best_name = None
        if locked_name is None and ax_idx < 3 and event.ydata is not None:
            pt_key = ("ut_pts", "cl_pts", "sp_pts")[ax_idx]
            xmin, xmax = ax.get_xlim()
            ymin, ymax = ax.get_ylim()
            xr = max(1e-6, abs(xmax - xmin))
            yr = max(1e-6, abs(ymax - ymin))
            best_dist = 0.14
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
                if x < xs[0] - 0.03 * xr or x > xs[-1] + 0.03 * xr:
                    continue
                if dist < best_dist:
                    best_dist = dist
                    best_name = name

        changed_focus = best_name != self._chart_hovered_name
        self._chart_hovered_name = best_name
        inspect_name = locked_name or self._active_focus_name()
        if not inspect_name:
            cur_t = self.cmb_play_target.currentText()
            if cur_t and self._series_artists.get(cur_t, {}).get("visible"):
                inspect_name = cur_t

        target_callout = None
        if ax_idx < 3 and event.ydata is not None:
            near_anom = self._find_nearest_axis_anomaly(ax_idx, x, event.ydata, focus_name=inspect_name)
            near_pt = (
                None
                if near_anom is not None
                else self._find_nearest_axis_point(ax_idx, x, event.ydata, sample_name=inspect_name)
            )
            target_callout = near_anom or near_pt

        if self._callout_identity(target_callout) != self._callout_key:
            self._show_anom_callout(target_callout)
        if changed_focus:
            self._apply_visual_state()
        else:
            self._update_hover_readout(x, focus_name=inspect_name)
            self.canvas.draw_idle()

    def _on_chip_hovered(self, sec: float, sample_name: Optional[str]) -> None:
        target = sample_name or self._playhead_name or self.cmb_play_target.currentText()
        self._show_anom_callout(self._find_axis_anom_near_sec(target, sec))

    @staticmethod
    def _callout_identity(callout: Optional[Dict[str, Any]]) -> Optional[tuple]:
        if not callout:
            return None
        return (
            bool(callout.get("is_anomaly", True)),
            int(callout.get("ax_idx", -1)),
            str(callout.get("sample_name", "")),
            round(float(callout.get("x", 0.0)), 4),
            round(float(callout.get("y", 0.0)), 4),
        )

    def _find_nearest_axis_anomaly(
        self,
        ax_idx: int,
        x: float,
        yd: Optional[float],
        focus_name: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        if not self._axes or ax_idx < 0 or ax_idx >= 3 or ax_idx >= len(self._axes):
            return None
        ax = self._axes[ax_idx]
        xmin, xmax = ax.get_xlim()
        ymin, ymax = ax.get_ylim()
        xr = max(1e-6, abs(xmax - xmin))
        yr = max(1e-6, abs(ymax - ymin))
        max_dx = max(0.55, 0.04 * xr)

        locked = focus_name or (
            self._playhead_name
            if (self._playhead_name and self._series_artists.get(self._playhead_name, {}).get("visible"))
            else None
        )
        candidates: List[str] = []
        if locked and self._series_artists.get(locked, {}).get("visible"):
            candidates = [locked]
        else:
            cur_t = self.cmb_play_target.currentText()
            if cur_t and self._series_artists.get(cur_t, {}).get("visible"):
                candidates.append(cur_t)
            for n, info in self._series_artists.items():
                if n not in candidates and info.get("visible"):
                    candidates.append(n)

        best_item: Optional[Dict[str, Any]] = None
        best_score = float("inf")
        for name in candidates:
            info = self._series_artists.get(name, {})
            anoms = info.get("axis_anoms", {}).get(ax_idx, [])
            is_pref = name == candidates[0]
            for anom in anoms:
                dx = abs(float(anom["x"]) - float(x))
                if dx > max_dx:
                    continue
                if yd is not None:
                    dy_norm = abs(float(anom["y"]) - float(yd)) / yr
                    if dy_norm > 0.24:
                        continue
                else:
                    dy_norm = 0.0
                dist = (dx / xr) * 1.4 + dy_norm
                if is_pref:
                    dist *= 0.65
                if dist < best_score:
                    best_score = dist
                    best_item = anom
        return best_item

    def _find_nearest_axis_point(
        self,
        ax_idx: int,
        x: float,
        yd: Optional[float],
        sample_name: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        if not self._axes or ax_idx < 0 or ax_idx >= 3 or ax_idx >= len(self._axes):
            return None
        target = sample_name or self._playhead_name or self.cmb_play_target.currentText()
        info = self._series_artists.get(target or "")
        if not info or not info.get("visible"):
            return None

        pt_key = ("ut_pts", "cl_pts", "sp_pts")[ax_idx]
        pts = info.get(pt_key) or []
        if not pts:
            return None

        ax = self._axes[ax_idx]
        xmin, xmax = ax.get_xlim()
        ymin, ymax = ax.get_ylim()
        xr = max(1e-6, abs(xmax - xmin))
        yr = max(1e-6, abs(ymax - ymin))
        max_dx = max(0.55, 0.03 * xr) if ax_idx == 1 else max(0.75, 0.045 * xr)
        max_dy = 0.20 if ax_idx == 1 else 0.22

        best_pt = None
        best_score = float("inf")
        for pt in pts:
            px_v = float(pt[0])
            py_v = float(pt[1])
            dx = abs(px_v - float(x))
            if dx > max_dx:
                continue
            if yd is not None:
                dy_norm = abs(py_v - float(yd)) / yr
                if dy_norm > max_dy:
                    continue
            else:
                dy_norm = 0.0
            dist = (dx / xr) * 1.4 + dy_norm
            if dist < best_score:
                best_score = dist
                best_pt = pt

        if best_pt is None:
            return None

        px_v = float(best_pt[0])
        py_v = float(best_pt[1])
        raw_p = best_pt[2] if len(best_pt) > 2 and isinstance(best_pt[2], dict) else {}
        if ax_idx == 0:
            ut_mean = float(info.get("ut_mean") or py_v)
            title_txt = tr("tl.point_utmos_title", t=px_v, y=py_v)
            detail_txt = tr("tl.point_utmos_detail", y=py_v, diff=py_v - ut_mean)
        elif ax_idx == 1:
            mh = float(raw_p.get("mid_hnr") or 0.0)
            sm = float(raw_p.get("smear_pct") or 0.0)
            title_txt = tr("tl.point_clarity_title", t=px_v, y=py_v)
            detail_txt = tr("tl.point_clarity_detail", mh=mh, sm=sm)
        else:
            title_txt = tr("tl.point_timbre_title", t=px_v, y=py_v)
            detail_txt = tr("tl.point_timbre_detail", y=py_v)

        return {
            "is_anomaly": False,
            "ax_idx": ax_idx,
            "x": px_v,
            "y": py_v,
            "sample_name": target,
            "color": info["color"],
            "title": title_txt,
            "detail": detail_txt,
            "hint": tr("tl.point_click_hint"),
        }

    def _show_anom_callout(self, anom: Optional[Dict[str, Any]]) -> None:
        self._hovered_anom = anom
        self._callout_key = self._callout_identity(anom)
        for h in self._anom_halos:
            h.set_visible(False)
        if anom is None or not self._axes:
            self._anom_callout.setVisible(False)
            if self.isVisible():
                self.canvas.draw_idle()
            return

        is_anom = bool(anom.get("is_anomaly", True))
        col_hex = str(anom.get("color", "#F2581B"))
        accent = "#D93025" if is_anom else col_hex
        title_color = "#FCA5A5" if is_anom else "#F8FAFC"

        ax_idx = int(anom["ax_idx"])
        if 0 <= ax_idx < len(self._anom_halos):
            halo = self._anom_halos[ax_idx]
            halo.set_markeredgecolor(accent)
            halo.set_data([anom["x"]], [anom["y"]])
            halo.set_visible(True)

        self._anom_callout.setStyleSheet(
            f"QFrame{{background:#1D1D20;border:1px solid #35353B;border-left:4px solid {accent};"
            "border-radius:8px;}"
        )
        col_esc = html_lib.escape(col_hex)
        sname = html_lib.escape(str(anom.get("sample_name", "")))
        title_s = html_lib.escape(str(anom.get("title", "")))
        detail_s = str(anom.get("detail", ""))
        click_hint = html_lib.escape(
            tr("tl.anom_click_hint") if is_anom else str(anom.get("hint") or tr("tl.point_click_hint"))
        )
        self._anom_callout_lbl.setText(
            f"<div style='font-weight:700;color:{title_color};margin-bottom:2px;'>{title_s}</div>"
            f"<div style='color:#E8EAED;font-size:11px;margin-bottom:3px;'>"
            f"<span style='color:{col_esc};font-weight:700;'>●</span> {sname}：{detail_s}</div>"
            f"<div style='color:#8AB4F8;font-size:10.5px;'>{click_hint}</div>"
        )
        self._anom_callout_lbl.adjustSize()
        self._anom_callout.adjustSize()

        cw = max(120, self._anom_callout.width())
        ch = max(44, self._anom_callout.height())
        canv_w = max(240, self.canvas.width())
        canv_h = max(180, self.canvas.height())

        ax = self._axes[ax_idx]
        try:
            disp_x, disp_y = ax.transData.transform((float(anom["x"]), float(anom["y"])))
            dpr = max(1.0, float(self.canvas.devicePixelRatioF() or 1.0))
            px = float(disp_x) / dpr
            py = float(canv_h) - (float(disp_y) / dpr)
        except Exception:
            px, py = canv_w * 0.5, canv_h * 0.4

        pos_x = px + 14.0
        if pos_x + cw > canv_w - 8.0:
            pos_x = px - cw - 14.0
        pos_x = max(8.0, min(canv_w - cw - 8.0, pos_x))

        pos_y = py - ch - 12.0
        if pos_y < 8.0:
            pos_y = py + 14.0
        pos_y = max(8.0, min(canv_h - ch - 8.0, pos_y))

        self._anom_callout.move(int(round(pos_x)), int(round(pos_y)))
        self._anom_callout.raise_()
        self._anom_callout.setVisible(True)
        if self.isVisible():
            self.canvas.draw_idle()

    def _on_mouse_leave(self, event) -> None:
        self._last_hover_sec = None
        self._chart_hovered_name = None
        self._show_anom_callout(None)
        for ch in self._crosshairs:
            ch.set_visible(False)
        if self._playhead_sec is not None:
            self._update_hover_readout(self._playhead_sec, focus_name=self._playhead_name)
        else:
            tok = get_theme_tokens(get_current_theme())
            self.lbl_hover_info.setText(tr("tl.hover_idle"))
            self.lbl_hover_info.setStyleSheet(
                f"background:{tok['surface_alt']};color:{tok['ink_sub']};border:1px solid {tok['hairline']};border-radius:6px;"
                "padding:0px 10px;font-size:11.5px;"
            )
        self._apply_visual_state()

    def _on_mouse_press(self, event) -> None:
        if getattr(event, "button", 1) != 1 or event.xdata is None or not self._results or event.inaxes not in self._axes:
            self._drag_start_sec = None
            self._is_dragging_loop = False
            self._is_scrubbing_wave = False
            return
        if self._wave_ax is not None and event.inaxes is self._wave_ax:
            self._is_scrubbing_wave = True
            self._drag_start_sec = None
            self._is_dragging_loop = False
            x = float(event.xdata)
            self._playhead_sec = x
            self._sync_playhead_visuals(x)
            self.canvas.draw_idle()
            return
        self._is_scrubbing_wave = False
        self._drag_start_sec = float(event.xdata)
        self._is_dragging_loop = False

    def _on_mouse_release(self, event) -> None:
        if self._is_scrubbing_wave:
            self._is_scrubbing_wave = False
            self._on_click(event)
            return
        start_s = self._drag_start_sec
        was_drag = self._is_dragging_loop
        self._drag_start_sec = None
        self._is_dragging_loop = False
        if start_s is not None and was_drag and event.xdata is not None:
            end_s = float(event.xdata)
            lo, hi = min(start_s, end_s), max(start_s, end_s)
            self.set_loop_range(lo, hi, emit_signal=True)
            idx = self.cmb_play_target.currentIndex()
            if idx >= 0 and self.cmb_play_target.itemData(idx):
                uid = str(self.cmb_play_target.itemData(idx, Qt.UserRole + 1) or "")
                sk = self._uid_to_key.get(uid, self.cmb_play_target.itemText(idx))
                info_cur = self._series_artists.get(sk) or {}
                path = str(info_cur.get("path") or self.cmb_play_target.itemData(idx))
                disp_lbl = str(info_cur.get("display_name") or sk)
                lo_raw = self._display_to_raw(sk, lo)
                self._playhead_name = sk
                self._playhead_sec = lo
                self._playhead_raw_sec = lo_raw
                self._record_ab_history(sk)
                self._sync_playhead_visuals(lo)
                self._apply_visual_state()
                self.seek_play_requested.emit(path, disp_lbl, lo_raw)
            return
        if self._hovered_anom is not None and bool(self._hovered_anom.get("is_anomaly", True)) and event.inaxes in self._axes[:3]:
            anom = self._hovered_anom
            self.jump_to_anomaly(float(anom["x"]), sample_name=str(anom["sample_name"]))
            return
        self._on_click(event)

    def _on_click(self, event) -> None:
        if getattr(event, "button", 1) != 1 or event.xdata is None or not self._results or event.inaxes not in self._axes:
            return
        click_disp = float(event.xdata)
        self._playhead_sec = click_disp

        # If a voice is already selected and visible, stay locked onto it on chart click
        if self._playhead_name and self._series_artists.get(self._playhead_name, {}).get("visible"):
            self._record_ab_history(self._playhead_name)
        else:
            foc = (self._pill_hovered_name or self._chart_hovered_name) if event.inaxes is not self._wave_ax else None
            if foc and self._series_artists.get(foc, {}).get("visible"):
                self._playhead_name = foc
                self._record_ab_history(foc)
                self._select_play_target_by_name(foc)
                self._refresh_waveform_track(foc)
                self._refresh_anomaly_bar(foc)
            elif self.cmb_play_target.currentText():
                self._playhead_name = self.cmb_play_target.currentText()
                self._record_ab_history(self._playhead_name)

        target_name = self._playhead_name or self.cmb_play_target.currentText()
        click_raw = self._display_to_raw(target_name, click_disp)
        self._playhead_raw_sec = click_raw
        self._sync_playhead_visuals(click_disp)
        self._apply_visual_state()

        idx = self.cmb_play_target.currentIndex()
        if idx < 0:
            return
        uid = str(self.cmb_play_target.itemData(idx, Qt.UserRole + 1) or "")
        sk = self._uid_to_key.get(uid, self.cmb_play_target.itemText(idx))
        info_cur = self._series_artists.get(sk) or {}
        path = info_cur.get("path") or self.cmb_play_target.itemData(idx)
        disp_lbl = str(info_cur.get("display_name") or sk)
        if path:
            self.seek_play_requested.emit(str(path), disp_lbl, click_raw)


class SpectrogramCompareWidget(QWidget):
    """Side-by-side Mel-Spectrogram comparison (0~16 kHz) with A-B residual heatmap & click-to-audition."""

    seek_play_requested = Signal(str, str, float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._results: List[SampleEvalResult] = []
        self._axes_targets: List[Tuple[Any, str, str]] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(6)

        bar1 = QHBoxLayout()
        bar1.setSpacing(6)
        bar1.addWidget(QLabel(tr("mel.sample_a")))
        self.cmb_a = QComboBox()
        self.cmb_a.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_a.setMinimumContentsLength(8)
        self.cmb_a.setMinimumWidth(115)
        bar1.addWidget(self.cmb_a, 1)
        bar1.addWidget(QLabel(tr("mel.sample_b")))
        self.cmb_b = QComboBox()
        self.cmb_b.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_b.setMinimumContentsLength(8)
        self.cmb_b.setMinimumWidth(115)
        bar1.addWidget(self.cmb_b, 1)
        btn_draw = QPushButton(tr("mel.refresh"))
        btn_draw.setObjectName("MiniBtn")
        btn_draw.clicked.connect(self.render_selected)
        bar1.addWidget(btn_draw)
        lay.addLayout(bar1)

        bar2 = QHBoxLayout()
        bar2.setSpacing(8)
        bar2.addWidget(QLabel(tr("mel.fmax_lbl")))
        self.cmb_fmax = QComboBox()
        self.cmb_fmax.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_fmax.setMinimumContentsLength(13)
        self.cmb_fmax.addItem(tr("mel.fmax_16k"), 16000)
        self.cmb_fmax.addItem(tr("mel.fmax_8k"), 8000)
        bar2.addWidget(self.cmb_fmax)
        self.chk_residual = QCheckBox(tr("mel.chk_residual"))
        self.chk_residual.setChecked(True)
        bar2.addWidget(self.chk_residual)
        bar2.addStretch(1)
        lay.addLayout(bar2)

        self.cmb_a.currentIndexChanged.connect(lambda _i: self.render_selected())
        self.cmb_b.currentIndexChanged.connect(lambda _i: self.render_selected())
        self.cmb_fmax.currentIndexChanged.connect(lambda _i: self.render_selected())
        self.chk_residual.toggled.connect(lambda _c: self.render_selected())

        self.fig = plt.Figure(figsize=(7.2, 5.2), dpi=100, facecolor="none")
        self.fig.patch.set_alpha(0.0)
        self.canvas = FigureCanvas(self.fig)
        self.canvas.setStyleSheet("background: transparent;")
        self.canvas.mpl_connect("button_press_event", self._on_canvas_click)
        lay.addWidget(self.canvas, 1)

        self.lbl_hint = QLabel(tr("mel.click_hint"))
        self.lbl_hint.setObjectName("SubHint")
        self.lbl_hint.setWordWrap(False)
        lay.addWidget(self.lbl_hint)
        self._spec_cache: OrderedDict[tuple, np.ndarray] = OrderedDict()
        self.show_empty()

    def _compute_cached_mel_db(
        self, path: str, spec_sr: int, n_fft: int, hop: int, n_mels: int, fmax: int
    ) -> np.ndarray:
        p = Path(path)
        try:
            st = p.stat()
            cache_key = (str(p.resolve()), st.st_mtime_ns, st.st_size, int(fmax))
        except OSError:
            cache_key = (str(path), 0, 0, int(fmax))
        cached = self._spec_cache.get(cache_key)
        if cached is not None:
            self._spec_cache.move_to_end(cache_key)
            return cached
        y_in, _ = load_audio_single(str(path), target_sr=spec_sr)
        S = librosa.feature.melspectrogram(
            y=y_in, sr=spec_sr, n_fft=n_fft, hop_length=hop, n_mels=n_mels, fmax=float(fmax)
        )
        S_db = librosa.power_to_db(S, ref=np.max).astype(np.float32, copy=False)
        self._spec_cache[cache_key] = S_db
        self._spec_cache.move_to_end(cache_key)
        while len(self._spec_cache) > 16:
            self._spec_cache.popitem(last=False)
        return S_db

    def apply_theme(self, _theme: Optional[str] = None) -> None:
        if self._results:
            self.render_selected()
        else:
            self.show_empty()

    def _on_canvas_click(self, event) -> None:
        if getattr(event, "button", 1) != 1 or event.xdata is None or event.inaxes is None:
            return
        t_sec = max(0.0, float(event.xdata))
        for ax, name, path in self._axes_targets:
            if event.inaxes is ax and path:
                self.seek_play_requested.emit(str(path), str(name), t_sec)
                return

    def show_empty(self) -> None:
        self._axes_targets.clear()
        self.fig.clear()
        self.fig.patch.set_alpha(0.0)
        tok = get_theme_tokens(get_current_theme())
        ax = self.fig.add_subplot(111)
        ax.patch.set_alpha(0.0)
        ax.axis("off")
        ax.text(
            0.5,
            0.5,
            tr("mel.empty"),
            ha="center",
            va="center",
            color=tok["ink_muted"],
            fontsize=10.5,
        )
        self.canvas.draw()

    def set_results(self, results: List[SampleEvalResult]) -> None:
        self._results = results
        self.cmb_a.blockSignals(True)
        self.cmb_b.blockSignals(True)
        self.cmb_a.clear()
        self.cmb_b.clear()
        for r in results:
            self.cmb_a.addItem(r.name, r.path)
            self.cmb_b.addItem(r.name, r.path)
        if len(results) >= 2:
            self.cmb_a.setCurrentIndex(0)
            self.cmb_b.setCurrentIndex(1)
        elif len(results) == 1:
            self.cmb_a.setCurrentIndex(0)
            self.cmb_b.setCurrentIndex(0)
        self.cmb_a.blockSignals(False)
        self.cmb_b.blockSignals(False)
        if results:
            self.render_selected()
        else:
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

        fmax = int(self.cmb_fmax.currentData() or 16000)
        use_48k = fmax > 8000
        spec_sr = 48000 if use_48k else 16000
        n_fft = 2048 if use_48k else 1024
        hop = 512 if use_48k else 256
        n_mels = 96 if use_48k else 80
        khz_lbl = int(fmax // 1000)

        show_res = len(pairs) == 2 and self.chk_residual.isChecked()
        total_rows = len(pairs) + (1 if show_res else 0)

        self._axes_targets.clear()
        self.fig.clear()
        self.fig.patch.set_alpha(0.0)
        tok = get_theme_tokens(get_current_theme())
        specs_db: List[np.ndarray] = []

        for idx, (name, path) in enumerate(pairs, 1):
            ax = self.fig.add_subplot(total_rows, 1, idx)
            self._axes_targets.append((ax, str(name), str(path)))
            try:
                S_db = self._compute_cached_mel_db(str(path), spec_sr, n_fft, hop, n_mels, fmax)
                specs_db.append(S_db)
                librosa.display.specshow(
                    S_db, sr=spec_sr, hop_length=hop, x_axis="time", y_axis="mel", fmax=float(fmax), ax=ax, cmap="magma"
                )
                ax.set_title(tr("mel.plot_title_bw", name=name, khz=khz_lbl), fontsize=9, fontweight="bold", color=tok["ink"])
                ax.set_ylabel("Hz", fontsize=8, color=tok["ink_sub"])
                ax.tick_params(colors=tok["ink_sub"], labelsize=7.5)
                for sp_k in ("top", "right", "left", "bottom"):
                    ax.spines[sp_k].set_color(tok["hairline_strong"])
                if idx < total_rows:
                    ax.set_xlabel("")
                else:
                    ax.set_xlabel(tr("mel.xlabel"), fontsize=8.5, color=tok["ink_sub"])
            except Exception as exc:
                ax.axis("off")
                ax.text(0.5, 0.5, tr("mel.render_err", err=exc), ha="center", va="center", color=tok["crimson"])

        if show_res and len(specs_db) == 2:
            ax_d = self.fig.add_subplot(total_rows, 1, 3)
            self._axes_targets.append((ax_d, str(pairs[1][0]), str(pairs[1][1])))
            min_t = min(specs_db[0].shape[1], specs_db[1].shape[1])
            if min_t > 0:
                diff_db = np.clip(specs_db[0][:, :min_t] - specs_db[1][:, :min_t], -24.0, 24.0)
                mel_freqs = librosa.mel_frequencies(n_mels=n_mels, fmin=0.0, fmax=float(fmax))
                hi_mask = mel_freqs >= 4000.0
                mean_db = float(np.mean(diff_db))
                hi_db = float(np.mean(diff_db[hi_mask, :])) if np.any(hi_mask) else mean_db
                librosa.display.specshow(
                    diff_db,
                    sr=spec_sr,
                    hop_length=hop,
                    x_axis="time",
                    y_axis="mel",
                    fmax=float(fmax),
                    ax=ax_d,
                    cmap="RdBu_r",
                    vmin=-24.0,
                    vmax=24.0,
                )
                ax_d.set_title(tr("mel.diff_title", mean_db=mean_db, hi_db=hi_db), fontsize=8.5, fontweight="bold", color=tok["ink"])
                ax_d.set_ylabel("Hz", fontsize=8, color=tok["ink_sub"])
                ax_d.tick_params(colors=tok["ink_sub"], labelsize=7.5)
                ax_d.set_xlabel(tr("mel.xlabel"), fontsize=8.5, color=tok["ink_sub"])
                for sp_k in ("top", "right", "left", "bottom"):
                    ax_d.spines[sp_k].set_color(tok["hairline_strong"])

        self.fig.tight_layout(pad=0.8, h_pad=0.7)
        self.canvas.draw()
