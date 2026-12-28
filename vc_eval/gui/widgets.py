"""Google Material 3 style reusable widgets: collapsible drawers, compact drag-and-drop cards, audio bar, and radar chart."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple

import matplotlib
import numpy as np
from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QCursor, QDragEnterEvent, QDropEvent, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtMultimedia import QAudioDevice, QAudioOutput, QMediaDevices, QMediaPlayer
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

matplotlib.use("QtAgg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas

from ..audio_io import AUDIO_EXTS, VIDEO_EXTS, ensure_playable_audio_path, extract_audio_tracks_to_wav, extract_waveform_envelope
from ..audio_player import PortAudioPlayer, compute_equal_loudness_gain, list_audio_output_devices
from ..i18n import tr
from .guides import get_feature_guide
from .shell import make_studio_icon
from .styles import get_current_theme, get_theme_tokens

plt.rcParams["font.sans-serif"] = [
    "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Yu Gothic", "Meiryo", "Malgun Gothic", "SimHei", "DejaVu Sans",
]
plt.rcParams["axes.unicode_minus"] = False

AUDIO_FILTER = (
    "Media Files (*.wav *.mp3 *.flac *.m4a *.ogg *.aac *.opus *.mp4 *.mov *.mkv *.webm *.avi *.flv *.ts *.m4v);;"
    "Audio Files (*.wav *.mp3 *.flac *.m4a *.ogg *.aac *.opus);;"
    "Video Files (*.mp4 *.mov *.mkv *.webm *.avi *.flv *.ts *.m4v);;"
    "All Files (*.*)"
)
VIDEO_FILTER = "Video Files (*.mp4 *.mov *.mkv *.webm *.avi *.flv *.ts *.m4v *.3gp *.wmv);;All Files (*.*)"


def get_audio_filter() -> str:
    return tr("drop.filter_media")


def get_video_filter() -> str:
    return tr("drop.filter_video")

# Kettu harmonious acoustic chart palette (8 distinct high-contrast hues)
GOOGLE_PALETTE = ["#F2581B", "#3B82F6", "#16A34A", "#D97706", "#8B5CF6", "#06B6D4", "#EC4899", "#52525B"]


def make_rank_badge_icon(color_hex: str, rank_text: str = "") -> QIcon:
    """Create a crisp color dot icon (or pill with rank label like '#1') for sample alignment."""
    col = QColor(color_hex)
    if not rank_text:
        pm = QPixmap(14, 14)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawEllipse(2, 2, 10, 10)
        p.end()
        return QIcon(pm)

    w, h = 40, 18
    pm = QPixmap(w, h)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    bg = QColor(col)
    bg.setAlpha(28)
    bd = QColor(col)
    bd.setAlpha(135)
    p.setPen(QPen(bd, 1.0))
    p.setBrush(bg)
    p.drawRoundedRect(1, 1, w - 2, h - 2, 8.0, 8.0)

    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawEllipse(6, 6, 6, 6)

    p.setPen(col.lighter(135) if get_current_theme() == "dark" else col.darker(115))
    f = QFont()
    f.setPointSize(8)
    f.setBold(True)
    p.setFont(f)
    p.drawText(14, 0, w - 16, h, Qt.AlignCenter, rank_text[:3])
    p.end()
    return QIcon(pm)


def _fmt_ms(ms: int) -> str:
    m_tot = max(0, int(ms))
    sec = m_tot // 1000
    rem_ms = m_tot % 1000
    return f"{sec // 60:02d}:{sec % 60:02d}.{rem_ms:03d}"


class _WaveformScrubBar(QWidget):
    """Studio Transport Deck live mini-waveform scrub bar with full QSlider API compatibility."""

    sliderPressed = Signal()
    sliderMoved = Signal(int)
    sliderReleased = Signal()

    def __init__(self, _orientation=Qt.Horizontal, parent=None) -> None:
        super().__init__(parent)
        self._min: int = 0
        self._max: int = 0
        self._val: int = 0
        self._dragging: bool = False
        self._peaks: List[float] = []
        self._hover_ratio: Optional[float] = None
        self.setFixedHeight(32)
        self.setMinimumWidth(140)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)

    def minimum(self) -> int:
        return self._min

    def maximum(self) -> int:
        return self._max

    def value(self) -> int:
        return self._val

    def isSliderDown(self) -> bool:
        return self._dragging

    def setRange(self, lo: int, hi: int) -> None:
        lo_i = int(lo)
        hi_i = max(lo_i, int(hi))
        if lo_i != self._min or hi_i != self._max:
            self._min = lo_i
            self._max = hi_i
            self._val = max(self._min, min(self._max, self._val))
            self.update()

    def setValue(self, val: int) -> None:
        v = max(self._min, min(self._max, int(val)))
        if v != self._val:
            self._val = v
            self.update()

    def set_envelope(self, peaks: Optional[List[float]]) -> None:
        self._peaks = list(peaks or [])
        self.update()

    def _x_to_val(self, x: float) -> int:
        if self._max <= self._min:
            return self._min
        pad_x = 4.0
        usable = max(1.0, float(self.width()) - pad_x * 2.0)
        ratio = max(0.0, min(1.0, (x - pad_x) / usable))
        return int(round(self._min + ratio * (self._max - self._min)))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._max > self._min:
            self._dragging = True
            val = self._x_to_val(float(event.position().x()))
            self.setValue(val)
            self.sliderPressed.emit()
            self.sliderMoved.emit(val)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        pad_x = 4.0
        usable = max(1.0, float(self.width()) - pad_x * 2.0)
        self._hover_ratio = max(0.0, min(1.0, (float(event.position().x()) - pad_x) / usable))
        if self._dragging and self._max > self._min:
            val = self._x_to_val(float(event.position().x()))
            self.setValue(val)
            self.sliderMoved.emit(val)
            event.accept()
            return
        self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._dragging:
            self._dragging = False
            if self._max > self._min:
                val = self._x_to_val(float(event.position().x()))
                self.setValue(val)
            self.sliderReleased.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_ratio = None
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event) -> None:
        tok = get_theme_tokens(get_current_theme())
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w = float(self.width())
        h = float(self.height())
        pad_x = 4.0
        usable = max(12.0, w - pad_x * 2.0)
        mid_y = h * 0.5

        # Recessed studio track slot
        slot_rect = QRectF(1.0, 2.0, max(10.0, w - 2.0), h - 4.0)
        p.setPen(QPen(QColor(tok["hairline"]), 1.0))
        p.setBrush(QColor(tok["surface_alt"]))
        p.drawRoundedRect(slot_rect, 7.0, 7.0)

        span = self._max - self._min
        progress = max(0.0, min(1.0, float(self._val - self._min) / float(span))) if span > 0 else 0.0
        play_x = pad_x + usable * progress

        accent_c = QColor(tok["accent"])
        played_c = QColor(tok["ink"])
        unplayed_c = QColor(tok["hairline_strong"])
        muted_c = QColor(tok["hairline"])

        if self._peaks and len(self._peaks) >= 12:
            n_bars = len(self._peaks)
            step = usable / float(n_bars)
            bar_w = max(1.4, min(3.2, step * 0.56))
            max_half = (h - 10.0) * 0.5
            for idx, pk in enumerate(self._peaks):
                bx = pad_x + (idx + 0.5) * step - bar_w * 0.5
                bh_half = max(1.5, min(max_half, float(pk) * max_half))
                is_played = span > 0 and (bx + bar_w * 0.5) <= play_x
                p.setPen(Qt.NoPen)
                p.setBrush(played_c if is_played else unplayed_c)
                p.drawRoundedRect(QRectF(bx, mid_y - bh_half, bar_w, bh_half * 2.0), 1.0, 1.0)
        else:
            # Clean idle precision rule ticks + centerline
            p.setPen(QPen(muted_c, 1.0))
            p.drawLine(QPointF(pad_x + 4, mid_y), QPointF(w - pad_x - 4, mid_y))
            n_ticks = max(18, int(usable // 12))
            for i in range(n_ticks):
                tx = pad_x + 4 + (usable - 8) * (i / max(1, n_ticks - 1))
                th = 5.0 if i % 4 == 0 else 2.5
                p.setPen(QPen(unplayed_c if i % 4 == 0 else muted_c, 1.0))
                p.drawLine(QPointF(tx, mid_y - th), QPointF(tx, mid_y + th))

        if span > 0:
            # Crisp playhead needle
            p.setPen(QPen(accent_c, 1.8))
            p.drawLine(QPointF(play_x, 4.0), QPointF(play_x, h - 4.0))
            p.setBrush(accent_c)
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(play_x, 5.5), 2.8, 2.8)

        if self._hover_ratio is not None and span > 0:
            hx = pad_x + usable * self._hover_ratio
            hc = QColor(tok["ink_muted"])
            hc.setAlpha(120)
            p.setPen(QPen(hc, 1.0, Qt.DashLine))
            p.drawLine(QPointF(hx, 4.0), QPointF(hx, h - 4.0))

        p.end()


_ClickSeekSlider = _WaveformScrubBar


class CollapsibleSection(QFrame):
    """Minimal Google-style accordion drawer so sidebar options never overflow the viewport."""

    def __init__(self, title: str, expanded: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("AccordionCard")
        self._title = title
        self._expanded = expanded

        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(0)

        self.btn_header = QPushButton()
        self.btn_header.setObjectName("AccordionHeader")
        self.btn_header.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.btn_header.setMinimumWidth(140)
        self.btn_header.clicked.connect(self.toggle)
        lay.addWidget(self.btn_header)

        self.body = QWidget()
        self.body.setObjectName("AccordionBody")
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(10, 6, 10, 12)
        self.body_layout.setSpacing(6)
        self.body.setVisible(expanded)
        lay.addWidget(self.body)

        self._sync_header()

    def set_title(self, title: str) -> None:
        self._title = title
        self._sync_header()

    def set_expanded(self, expanded: bool) -> None:
        self._expanded = bool(expanded)
        self.body.setVisible(self._expanded)
        self._sync_header()

    def toggle(self) -> None:
        self.set_expanded(not self._expanded)

    def _sync_header(self) -> None:
        arrow = "－" if self._expanded else "＋"
        self.btn_header.setText(f"{arrow}  {self._title}")


class AudioPlayerBar(QFrame):
    """Studio Transport Deck (52px) with live waveform scrub, A/B quick switch, PortAudio WASAPI/CoreAudio & LUFS lock."""

    position_updated = Signal(str, int, int)       # (resolved_path, pos_ms, dur_ms)
    loop_range_changed = Signal(object)            # (start_sec, end_sec) or None
    playback_state_changed = Signal(str, bool)     # (resolved_path, is_playing)
    playback_error = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("PlayerBar")
        self.setFixedHeight(48)

        # Primary engine: low-latency stereo PortAudio (macOS Core Audio / Windows WASAPI)
        self._pa_player = PortAudioPlayer()
        self._active_engine: str = "none"  # "portaudio" | "qt" | "none"

        # Secondary fallback engine: hardened QtMultimedia
        self.player = QMediaPlayer(self)
        self.audio_out = QAudioOutput(self)
        self.audio_out.setVolume(0.90)
        self.player.setAudioOutput(self.audio_out)
        self._media_devices = QMediaDevices(self)
        self._media_devices.audioOutputsChanged.connect(self._on_audio_devices_changed)

        self._seeking = False
        self._current_path: Optional[str] = None
        self._current_label: str = ""
        self._pending_seek_ms: int = 0
        self._loop_range_ms: Optional[tuple[int, int]] = None
        self._loudness_db_cache: dict[str, float] = {}
        self._waveform_cache: dict[str, List[float]] = {}
        self._ab_pair: Optional[Tuple[Tuple[str, str], Tuple[str, str]]] = None
        self._ab_active_slot: str = "A"
        self._selected_device_id: Optional[str] = None
        self._sync_timer = QTimer(self)
        self._sync_timer.setInterval(45)
        self._sync_timer.timeout.connect(self._poll_playhead)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 5, 14, 5)
        lay.setSpacing(8)

        self.btn_toggle = QPushButton(tr("player.play"))
        self.btn_toggle.setObjectName("TransportIconBtn")
        self.btn_toggle.setFixedHeight(30)
        self.btn_toggle.setIconSize(QSize(12, 12))
        self.btn_toggle.setMinimumWidth(68)
        self.btn_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_toggle.clicked.connect(self.toggle_play)

        self.btn_stop = QPushButton(tr("player.stop"))
        self.btn_stop.setObjectName("TransportIconBtn")
        self.btn_stop.setFixedHeight(30)
        self.btn_stop.setIconSize(QSize(11, 11))
        self.btn_stop.setMinimumWidth(58)
        self.btn_stop.setCursor(Qt.PointingHandCursor)
        self.btn_stop.clicked.connect(self.stop)

        self.btn_ab_toggle = QPushButton(tr("player.ab_btn"))
        self.btn_ab_toggle.setObjectName("TransportABBtn")
        self.btn_ab_toggle.setFixedHeight(28)
        self.btn_ab_toggle.setIconSize(QSize(12, 12))
        self.btn_ab_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_ab_toggle.setEnabled(False)
        self.btn_ab_toggle.setToolTip(tr("player.ab_tip"))
        self.btn_ab_toggle.clicked.connect(self.toggle_ab_compare)

        self.lbl_now = QLabel(tr("player.idle"))
        self.lbl_now.setObjectName("SubHint")
        self.lbl_now.setMinimumWidth(140)

        self.slider = _WaveformScrubBar(Qt.Horizontal)
        self.slider.setRange(0, 0)
        self.slider.sliderPressed.connect(lambda: setattr(self, "_seeking", True))
        self.slider.sliderMoved.connect(self._on_seek_moved)
        self.slider.sliderReleased.connect(self._on_seek_release)

        self.lbl_loop = QLabel("")
        self.lbl_loop.setVisible(False)

        self.cmb_device = QComboBox()
        self.cmb_device.setObjectName("PlayerDeviceCombo")
        self.cmb_device.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_device.setMinimumContentsLength(9)
        self.cmb_device.setFixedWidth(176)
        self.cmb_device.setFixedHeight(28)
        self.cmb_device.setToolTip(tr("player.dev_tip"))
        self._populate_device_combo(refresh_pa=False)
        self.cmb_device.currentIndexChanged.connect(self._on_device_combo_changed)

        self.chk_norm = QCheckBox(tr("player.equal_loudness"))
        self.chk_norm.setChecked(True)
        self.chk_norm.setToolTip(tr("player.equal_loudness_tip"))
        self.chk_norm.stateChanged.connect(self._apply_volume_for_current)

        self.lbl_time = QLabel("00:00.000 / 00:00.000")
        self.lbl_time.setObjectName("TransportTimecode")
        self.lbl_time.setFixedWidth(148)
        self.lbl_time.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        lay.addWidget(self.btn_toggle)
        lay.addWidget(self.btn_stop)
        lay.addWidget(self.btn_ab_toggle)
        lay.addWidget(self.lbl_now, 2)
        lay.addWidget(self.slider, 3)
        lay.addWidget(self.lbl_loop)
        lay.addWidget(self.cmb_device)
        lay.addWidget(self.chk_norm)
        lay.addWidget(self.lbl_time)

        self.apply_theme(get_current_theme())

        self.player.positionChanged.connect(self._on_pos)
        self.player.durationChanged.connect(self._on_dur)
        self.player.playbackStateChanged.connect(self._on_state)
        self.player.mediaStatusChanged.connect(self._on_media_status)
        if hasattr(self.player, "errorOccurred"):
            self.player.errorOccurred.connect(self._on_qt_media_error)

    def _sync_transport_icons(self, playing: bool) -> None:
        tok = get_theme_tokens(get_current_theme())
        self.btn_toggle.setProperty("playing", bool(playing))
        self.btn_toggle.setIcon(
            make_studio_icon("pause" if playing else "play", color=tok["primary_fg"] if playing else tok["ink"], size=12)
        )
        self.btn_toggle.setText(tr("player.pause") if playing else tr("player.play"))
        self.btn_toggle.style().unpolish(self.btn_toggle)
        self.btn_toggle.style().polish(self.btn_toggle)
        self.btn_stop.setIcon(make_studio_icon("stop", color=tok["ink_sub"], size=11))
        self.btn_ab_toggle.setIcon(
            make_studio_icon("ab", color=tok["gold"] if self._ab_active_slot == "B" else tok["ink_sub"], size=12)
        )

    def apply_theme(self, theme: Optional[str] = None) -> None:
        t_name = theme or get_current_theme()
        tok = get_theme_tokens(t_name)
        playing = self.is_playing_any()
        self._sync_transport_icons(playing)
        self.lbl_loop.setStyleSheet(
            f"background:{tok['accent_soft']};color:{tok['accent']};border:1px solid {tok['accent_border']};"
            "border-radius:8px;padding:2px 8px;font-size:11px;font-weight:600;"
        )
        if self._current_path:
            self.lbl_now.setStyleSheet(f"color: {tok['accent']}; font-weight: 600;")
        else:
            self.lbl_now.setStyleSheet("")
        self.slider.update()

    def set_ab_pair(
        self,
        a_path: Optional[str],
        a_label: str,
        b_path: Optional[str],
        b_label: str,
    ) -> None:
        """Register A/B quick-toggle reference pair (typically Source vs Top Candidate)."""
        pa = str(Path(a_path).resolve()) if a_path and Path(a_path).is_file() else ""
        pb = str(Path(b_path).resolve()) if b_path and Path(b_path).is_file() else ""
        if pa and pb and pa != pb:
            self._ab_pair = ((pa, a_label or Path(pa).name), (pb, b_label or Path(pb).name))
            self.btn_ab_toggle.setEnabled(True)
            self.btn_ab_toggle.setToolTip(tr("player.ab_active_tip", a=self._ab_pair[0][1], b=self._ab_pair[1][1]))
            self._sync_ab_badge()
        else:
            self._ab_pair = None
            self.btn_ab_toggle.setEnabled(False)
            self.btn_ab_toggle.setProperty("activeAB", "A")
            self.btn_ab_toggle.setToolTip(tr("player.ab_tip"))
            self.btn_ab_toggle.style().unpolish(self.btn_ab_toggle)
            self.btn_ab_toggle.style().polish(self.btn_ab_toggle)

    def _sync_ab_badge(self) -> None:
        if self._ab_pair and self._current_path == self._ab_pair[1][0]:
            self._ab_active_slot = "B"
        else:
            self._ab_active_slot = "A"
        self.btn_ab_toggle.setProperty("activeAB", self._ab_active_slot)
        self.btn_ab_toggle.style().unpolish(self.btn_ab_toggle)
        self.btn_ab_toggle.style().polish(self.btn_ab_toggle)
        tok = get_theme_tokens(get_current_theme())
        self.btn_ab_toggle.setIcon(
            make_studio_icon("ab", color=tok["gold"] if self._ab_active_slot == "B" else tok["ink_sub"], size=12)
        )

    def toggle_ab_compare(self) -> None:
        if not self._ab_pair:
            return
        (pa, la), (pb, lb) = self._ab_pair
        if self._current_path == pa:
            target_p, target_l = pb, lb
        else:
            target_p, target_l = pa, la
        self.switch_sample_in_place(target_p, target_l)

    def _load_waveform_peaks(self, path: str) -> List[float]:
        if path in self._waveform_cache:
            return self._waveform_cache[path]
        try:
            _t, env_min, env_max, _dur = extract_waveform_envelope(path, num_bins=96)
            if len(env_max) > 0:
                amp = np.maximum(np.abs(env_min), np.abs(env_max))
                mx = float(np.max(amp))
                if mx > 1e-6:
                    norm = np.clip(amp / mx, 0.08, 1.0)
                else:
                    norm = np.full_like(amp, 0.12)
                peaks = [float(x) for x in norm.tolist()]
                self._waveform_cache[path] = peaks
                return peaks
        except Exception:
            pass
        return []

    def _populate_device_combo(self, refresh_pa: bool = False) -> None:
        devs = list_audio_output_devices(refresh=refresh_pa)
        target_id = self._selected_device_id or ""
        self.cmb_device.blockSignals(True)
        self.cmb_device.clear()
        self.cmb_device.addItem(tr("player.dev_default"), "")
        restored_idx = 0
        for dev in devs:
            prefix = "✓ " if dev.is_default else ""
            self.cmb_device.addItem(f"{prefix}{dev.name}", dev.id)
            if target_id and dev.id == target_id:
                restored_idx = self.cmb_device.count() - 1
        self.cmb_device.addItem(tr("player.dev_refresh"), "__refresh__")
        self.cmb_device.setCurrentIndex(restored_idx)
        self.cmb_device.blockSignals(False)

    def _resolve_qt_device(self, device_id: Optional[str]) -> QAudioDevice:
        try:
            outs = QMediaDevices.audioOutputs()
        except Exception:
            outs = []
        if device_id and outs:
            name_part = device_id.split("::")[-1].strip().lower()
            for dev in outs:
                if name_part and name_part in dev.description().lower():
                    return dev
        try:
            return QMediaDevices.defaultAudioOutput()
        except Exception:
            return QAudioDevice()

    def _on_audio_devices_changed(self) -> None:
        self._populate_device_combo(refresh_pa=True)
        try:
            self.audio_out.setDevice(self._resolve_qt_device(self._selected_device_id))
        except Exception:
            pass

    def _on_device_combo_changed(self, idx: int) -> None:
        data = self.cmb_device.itemData(idx)
        if data == "__refresh__":
            self._populate_device_combo(refresh_pa=True)
            return
        dev_id = str(data) if data else None
        was_playing = self.is_playing_any()
        cur_sec = self.current_position_sec() if self._current_path else 0.0
        cur_path = self._current_path
        cur_lbl = self._current_label
        self.set_output_device(dev_id)
        if was_playing and cur_path:
            self.play_file(cur_path, label=cur_lbl, start_sec=cur_sec)

    def set_output_device(self, device_id: Optional[str]) -> None:
        self._selected_device_id = device_id or None
        self._pa_player.set_output_device(self._selected_device_id)
        try:
            self.audio_out.setDevice(self._resolve_qt_device(self._selected_device_id))
        except Exception:
            pass
        if self.cmb_device.count() > 0:
            self.cmb_device.blockSignals(True)
            matched = 0
            if self._selected_device_id:
                for i in range(self.cmb_device.count()):
                    if self.cmb_device.itemData(i) == self._selected_device_id:
                        matched = i
                        break
            self.cmb_device.setCurrentIndex(matched)
            self.cmb_device.blockSignals(False)

    def get_output_device_id(self) -> Optional[str]:
        return self._selected_device_id

    def is_playing_any(self) -> bool:
        if self._active_engine == "portaudio":
            return self._pa_player.is_playing
        return self.player.playbackState() == QMediaPlayer.PlayingState

    def is_playing_path(self, path: str) -> bool:
        if not path or not self._current_path or not self.is_playing_any():
            return False
        try:
            return str(Path(path).resolve()) == self._current_path
        except Exception:
            return str(path) == self._current_path

    def register_loudness(self, path: str, active_rms_db: float) -> None:
        try:
            val = float(active_rms_db)
            if not np.isfinite(val):
                return
            rp = str(Path(path).resolve())
            self._loudness_db_cache[rp] = val
            if len(self._loudness_db_cache) > 512:
                self._loudness_db_cache.pop(next(iter(self._loudness_db_cache)), None)
            self._pa_player.register_loudness(rp, val)
        except Exception:
            pass

    def _estimate_active_rms_db(self, resolved_path: str) -> Optional[float]:
        if resolved_path in self._loudness_db_cache:
            return self._loudness_db_cache[resolved_path]
        try:
            from ..audio_io import load_audio_single

            wav16, _ = load_audio_single(resolved_path, target_sr=16000)
            if wav16.size == 0:
                db = -100.0
            else:
                frame_len = 400
                n_f = len(wav16) // frame_len
                if n_f > 0:
                    f_rms = np.sqrt(np.mean(wav16[: n_f * frame_len].reshape(n_f, frame_len) ** 2, axis=1) + 1e-10)
                    act = f_rms[f_rms > 0.01]
                    rms = float(np.sqrt(np.mean((act if len(act) else f_rms) ** 2) + 1e-10))
                else:
                    rms = float(np.sqrt(np.mean(wav16 ** 2) + 1e-10))
                db = float(20.0 * np.log10(rms + 1e-10))
            if not np.isfinite(db):
                db = -100.0
            self._loudness_db_cache[resolved_path] = db
            if len(self._loudness_db_cache) > 512:
                self._loudness_db_cache.pop(next(iter(self._loudness_db_cache)), None)
            self._pa_player.register_loudness(resolved_path, db)
            return db
        except Exception:
            return None

    def _apply_volume_for_current(self) -> None:
        enabled = self.chk_norm.isChecked()
        self._pa_player.set_equal_loudness(enabled)
        db = self._estimate_active_rms_db(self._current_path) if self._current_path else None
        linear = compute_equal_loudness_gain(db, enabled)
        self.audio_out.setVolume(float(np.clip(linear, 0.20, 1.0)))
        self._refresh_status_tooltip()

    def _refresh_status_tooltip(self) -> None:
        if self._active_engine == "portaudio":
            diag = self._pa_player.get_diagnostics()
            msg = (
                f"{diag['backend']} | {diag['device_name']} | {diag['sample_rate']} Hz"
                f" | gain {diag['gain']:.2f}x"
            )
            if diag.get("notice"):
                msg += f" ({diag['notice']})"
        elif self._active_engine == "qt":
            msg = f"QtMultimedia Fallback | gain {self.audio_out.volume():.2f}x"
        else:
            msg = tr("player.dev_tip")
        self.lbl_now.setToolTip(msg)
        self.cmb_device.setToolTip(msg)

    def current_position_sec(self) -> float:
        if self._active_engine == "portaudio":
            return max(0.0, float(self._pa_player.position_ms) / 1000.0)
        ms = self._pending_seek_ms if self._pending_seek_ms > 0 else int(self.player.position())
        return max(0.0, float(ms) / 1000.0)

    def clear_loop_range(self) -> None:
        self.set_loop_range(None, None)

    def set_loop_range(self, start_sec: Optional[float], end_sec: Optional[float]) -> None:
        if start_sec is None or end_sec is None or abs(float(end_sec) - float(start_sec)) < 0.15:
            self._loop_range_ms = None
            self._pa_player.set_loop_range_ms(None)
            self.lbl_loop.setVisible(False)
            self.lbl_loop.setText("")
            self.loop_range_changed.emit(None)
            return
        lo = max(0, int(round(min(float(start_sec), float(end_sec)) * 1000.0)))
        hi = max(lo + 150, int(round(max(float(start_sec), float(end_sec)) * 1000.0)))
        self._loop_range_ms = (lo, hi)
        self._pa_player.set_loop_range_ms(self._loop_range_ms)
        self.lbl_loop.setText(f"🔁 {_fmt_ms(lo)}–{_fmt_ms(hi)}")
        self.lbl_loop.setVisible(True)
        self.loop_range_changed.emit((lo / 1000.0, hi / 1000.0))
        if self._active_engine == "qt" and self.player.playbackState() == QMediaPlayer.PlayingState:
            cur = int(self.player.position())
            if cur < lo or cur >= hi:
                self.player.setPosition(lo)

    def switch_sample_in_place(self, path: str, label: str, fallback_sec: Optional[float] = None) -> None:
        """Switch sample while keeping current millisecond position (or A-B loop bounds) intact."""
        has_pos = bool(self._current_path and (self.current_position_sec() > 0.0 or self._pending_seek_ms > 0))
        target_sec = self.current_position_sec() if has_pos else max(0.0, float(fallback_sec or 0.0))
        if self._loop_range_ms is not None:
            lo_s = self._loop_range_ms[0] / 1000.0
            hi_s = max(lo_s, (self._loop_range_ms[1] - 80) / 1000.0)
            if target_sec < lo_s or target_sec > hi_s:
                target_sec = lo_s
        self.play_file(path, label=label, start_sec=target_sec)

    def replay_current_segment(self) -> None:
        if not self._current_path:
            return
        if self._loop_range_ms is not None:
            target = self._loop_range_ms[0]
        else:
            target = max(0, int(round(self.current_position_sec() * 1000.0)) - 2500)
        if self._active_engine == "portaudio":
            self._pa_player.seek_ms(target)
            if not self._pa_player.is_playing:
                self._pa_player.resume()
            self._sync_timer.start()
            self.btn_toggle.setText(tr("player.pause"))
            self.playback_state_changed.emit(self._current_path, True)
        else:
            self.player.setPosition(target)
            self.player.play()

    def play_file(self, path: str, label: Optional[str] = None, start_sec: float = 0.0) -> None:
        p = Path(path)
        if not p.exists():
            return
        self._sync_timer.stop()
        self._pa_player.stop()
        self.player.stop()

        self._current_path = str(p.resolve())
        self._current_label = label or p.name
        self._pending_seek_ms = max(0, int(round(max(0.0, float(start_sec)) * 1000)))
        self._pa_player.set_loop_range_ms(self._loop_range_ms)
        self._apply_volume_for_current()
        self.slider.set_envelope(self._load_waveform_peaks(self._current_path))
        self._sync_ab_badge()
        tok = get_theme_tokens(get_current_theme())

        # 1. Try PortAudio (macOS Core Audio / Windows WASAPI) first
        ok_pa, _pa_err = self._pa_player.load_and_play(self._current_path, start_sec=start_sec)
        if ok_pa:
            self._active_engine = "portaudio"
            self._pending_seek_ms = 0
            dur_ms = self._pa_player.duration_ms
            pos_ms = self._pa_player.position_ms
            self.slider.setRange(0, max(0, dur_ms))
            self.slider.setValue(pos_ms)
            self.lbl_time.setText(f"{_fmt_ms(pos_ms)} / {_fmt_ms(dur_ms)}")
            self.lbl_now.setText(tr("player.now", label=self._current_label, sec=""))
            self.lbl_now.setStyleSheet(f"color: {tok['accent']}; font-weight: 600;")
            self._sync_transport_icons(True)
            self._sync_timer.start()
            self._refresh_status_tooltip()
            self.position_updated.emit(self._current_path, pos_ms, dur_ms)
            self.playback_state_changed.emit(self._current_path, True)
            return

        # 2. Fallback to hardened QtMultimedia (canonical stereo PCM16 WAV)
        self._active_engine = "qt"
        try:
            playable_path = ensure_playable_audio_path(self._current_path)
        except Exception as exc:
            self._active_engine = "none"
            err_msg = tr("player.decode_err", label=self._current_label, err=exc)
            self.lbl_now.setText(err_msg)
            self.lbl_now.setStyleSheet(f"color: {tok['crimson']}; font-weight: 600;")
            self._sync_transport_icons(False)
            self.playback_error.emit(err_msg)
            self.playback_state_changed.emit(self._current_path, False)
            return

        try:
            self.audio_out.setDevice(self._resolve_qt_device(self._selected_device_id))
        except Exception:
            pass
        self.player.setAudioOutput(self.audio_out)
        self.player.setSource(QUrl())
        self.player.setSource(QUrl.fromLocalFile(playable_path))
        self.player.play()
        if self._pending_seek_ms > 0 and int(self.player.duration()) > 0:
            self.player.setPosition(self._pending_seek_ms)
            self._pending_seek_ms = 0
        self.lbl_now.setText(tr("player.now", label=self._current_label, sec=""))
        self.lbl_now.setStyleSheet(f"color: {tok['accent']}; font-weight: 600;")
        self._sync_transport_icons(True)
        self._refresh_status_tooltip()
        self.position_updated.emit(self._current_path, self._pending_seek_ms, int(self.player.duration()))
        self.playback_state_changed.emit(self._current_path, True)

    def toggle_play(self) -> None:
        if self._active_engine == "portaudio":
            if self._pa_player.is_playing:
                self._pa_player.pause()
                self._sync_timer.stop()
                self._sync_transport_icons(False)
                self.playback_state_changed.emit(self._current_path or "", False)
            elif self._current_path:
                ok, _ = self._pa_player.resume()
                if ok:
                    self._sync_timer.start()
                    self._sync_transport_icons(True)
                    self.playback_state_changed.emit(self._current_path, True)
            return

        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        elif self._current_path:
            self.player.play()

    def stop(self) -> None:
        self._sync_timer.stop()
        self._pa_player.stop()
        self.player.stop()
        self._sync_transport_icons(False)
        self.slider.setValue(0)
        if self._current_path:
            dur = self._pa_player.duration_ms if self._active_engine == "portaudio" else int(self.player.duration())
            self.lbl_time.setText(f"00:00.000 / {_fmt_ms(dur)}")
            self.position_updated.emit(self._current_path, 0, dur)
            self.playback_state_changed.emit(self._current_path, False)

    def cleanup(self) -> None:
        """Release PortAudio streams and Qt media handles deterministically before rebuild or exit."""
        self._sync_timer.stop()
        try:
            self._pa_player.close()
        except Exception:
            pass
        try:
            self.player.stop()
            self.player.setSource(QUrl())
        except Exception:
            pass
        self._active_engine = "none"
        self._sync_transport_icons(False)
        self.playback_state_changed.emit("", False)

    def _enforce_loop_wrap(self, pos: int) -> None:
        if (
            self._loop_range_ms is not None
            and self.player.playbackState() == QMediaPlayer.PlayingState
            and not self._seeking
        ):
            lo, hi = self._loop_range_ms
            if pos >= hi:
                self.player.setPosition(lo)

    def _poll_playhead(self) -> None:
        if not self._current_path:
            return
        if self._active_engine == "portaudio":
            pos = self._pa_player.position_ms
            dur = self._pa_player.duration_ms
            playing = self._pa_player.is_playing
            if not self._seeking:
                self.slider.setRange(0, max(0, dur))
                self.slider.setValue(pos)
                self.lbl_time.setText(f"{_fmt_ms(pos)} / {_fmt_ms(dur)}")
                self.position_updated.emit(self._current_path, pos, dur)
            if not playing:
                self._sync_timer.stop()
                self._sync_transport_icons(False)
                self.playback_state_changed.emit(self._current_path, False)
            return

        pos = int(self.player.position())
        dur = int(self.player.duration())
        self._enforce_loop_wrap(pos)
        if not self._seeking:
            self.slider.setValue(pos)
            self.lbl_time.setText(f"{_fmt_ms(pos)} / {_fmt_ms(dur)}")
            self.position_updated.emit(self._current_path, pos, dur)

    def _on_seek_moved(self, val: int) -> None:
        dur = self._pa_player.duration_ms if self._active_engine == "portaudio" else int(self.player.duration())
        self.lbl_time.setText(f"{_fmt_ms(val)} / {_fmt_ms(dur)}")
        if self._current_path:
            self.position_updated.emit(self._current_path, int(val), dur)

    def _on_seek_release(self) -> None:
        self._seeking = False
        val = int(self.slider.value())
        if self._active_engine == "portaudio":
            self._pa_player.seek_ms(val)
            dur = self._pa_player.duration_ms
        else:
            self.player.setPosition(val)
            dur = int(self.player.duration())
        if self._current_path:
            self.position_updated.emit(self._current_path, val, dur)

    def _on_pos(self, pos: int) -> None:
        if self._active_engine == "portaudio":
            return
        self._enforce_loop_wrap(int(pos))
        if not self._seeking:
            self.slider.setValue(pos)
        dur = int(self.player.duration())
        self.lbl_time.setText(f"{_fmt_ms(pos)} / {_fmt_ms(dur)}")
        if self._current_path and not self._seeking:
            self.position_updated.emit(self._current_path, int(pos), dur)

    def _on_dur(self, dur: int) -> None:
        if self._active_engine == "portaudio":
            return
        self.slider.setRange(0, max(0, dur))
        if self._pending_seek_ms > 0 and dur > 0:
            target = min(self._pending_seek_ms, max(0, dur - 20))
            self._pending_seek_ms = 0
            self.player.setPosition(target)
        pos = int(self.player.position())
        self.lbl_time.setText(f"{_fmt_ms(pos)} / {_fmt_ms(dur)}")
        if self._current_path:
            self.position_updated.emit(self._current_path, pos, int(dur))

    def _on_media_status(self, status) -> None:
        if self._active_engine == "portaudio":
            return
        if status == QMediaPlayer.LoadedMedia and self._pending_seek_ms > 0:
            dur = int(self.player.duration())
            if dur > 0:
                target = min(self._pending_seek_ms, max(0, dur - 20))
                self._pending_seek_ms = 0
                self.player.setPosition(target)
        elif status == QMediaPlayer.EndOfMedia and self._current_path:
            if self._loop_range_ms is not None:
                self.player.setPosition(self._loop_range_ms[0])
                self.player.play()
            else:
                self.playback_state_changed.emit(self._current_path, False)

    def _on_qt_media_error(self, _err, err_str: str) -> None:
        if self._active_engine != "qt":
            return
        msg = f"{self._current_label}: {err_str or 'playback error'}"
        self.lbl_now.setText(msg)
        self.lbl_now.setStyleSheet("color: #C5221F; font-weight: 600;")
        self.playback_error.emit(msg)
        self.playback_state_changed.emit(self._current_path or "", False)

    def _on_state(self, state) -> None:
        if self._active_engine == "portaudio":
            return
        playing = state == QMediaPlayer.PlayingState
        self._sync_transport_icons(playing)
        if playing:
            self._sync_timer.start()
        else:
            self._sync_timer.stop()
        if self._current_path:
            self.playback_state_changed.emit(self._current_path, playing)


class SingleAudioDropCard(QFrame):
    """Compact single-row reference audio drop slot (source or optional target voice)."""

    play_requested = Signal(str, str)
    changed = Signal()

    def __init__(
        self,
        parent=None,
        title_key: str = "drop.source_title",
        hint_key: str = "drop.source_hint",
        card_object_name: str = "SourceCard",
        browse_title: Optional[str] = None,
        play_prefix: Optional[str] = None,
        loaded_color: str = "#9A6708",
    ) -> None:
        super().__init__(parent)
        self._hint_key = hint_key
        self._browse_title = browse_title or tr("drop.browse_src")
        self._play_prefix = play_prefix or tr("drop.play_src_prefix")
        self._loaded_color = loaded_color
        self.setObjectName(card_object_name)
        self.setAcceptDrops(True)
        self._path: Optional[str] = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(4)

        top = QHBoxLayout()
        top.setSpacing(5)
        title = QLabel(tr(title_key))
        title.setObjectName("SectionTitle")
        self.btn_pick = QPushButton(tr("drop.choose"))
        self.btn_pick.setObjectName("MiniBtn")
        self.btn_pick.clicked.connect(self._browse)
        self.btn_play = QPushButton(tr("drop.listen"))
        self.btn_play.setObjectName("MiniBtn")
        self.btn_play.setEnabled(False)
        self.btn_play.clicked.connect(self._emit_play)
        self.btn_clear = QPushButton(tr("drop.clear"))
        self.btn_clear.setObjectName("MiniBtn")
        self.btn_clear.setEnabled(False)
        self.btn_clear.clicked.connect(self.clear)
        for _sb in (self.btn_pick, self.btn_play, self.btn_clear):
            _sb.setStyleSheet("padding: 3px 6px; font-size: 11.5px;")

        top.addWidget(title, 1)
        top.addWidget(self.btn_pick)
        top.addWidget(self.btn_play)
        top.addWidget(self.btn_clear)

        self.lbl_file = QLabel(tr(self._hint_key))
        self.lbl_file.setObjectName("SubHint")
        self.lbl_file.setWordWrap(True)
        self.lbl_file.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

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
        self.lbl_file.setText(p.name)
        self.lbl_file.setToolTip(self._path)
        self.lbl_file.setStyleSheet(f"font-size: 12px; color: {self._loaded_color}; font-weight: 600;")
        self.setProperty("loaded", True)
        self.style().polish(self)
        self.btn_play.setEnabled(True)
        self.btn_clear.setEnabled(True)
        self.changed.emit()

    def clear(self) -> None:
        self._path = None
        self.lbl_file.setText(tr(self._hint_key))
        self.lbl_file.setToolTip("")
        self.lbl_file.setStyleSheet("")
        self.setProperty("loaded", False)
        self.style().polish(self)
        self.btn_play.setEnabled(False)
        self.btn_clear.setEnabled(False)
        self.changed.emit()

    def _browse(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(self, self._browse_title, "", get_audio_filter())
        if fp:
            self.set_file(fp)

    def _emit_play(self) -> None:
        if self._path:
            self.play_requested.emit(self._path, f"{self._play_prefix} ({Path(self._path).name})")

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
    """Clean drag-and-drop list for multiple candidate audio clips with per-sample Speech/Singing type."""

    play_requested = Signal(str, str)
    changed = Signal()
    sample_selected = Signal(str, str)
    content_types_changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self._paths: List[str] = []
        self._rank_order_map: Dict[str, Tuple[int, str, str]] = {}
        self._default_content_type: str = "speech"
        self._content_types: Dict[str, str] = {}

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(6)

        hdr1 = QHBoxLayout()
        hdr1.setSpacing(5)
        self.lbl_title = QLabel(tr("drop.target_title", n=0))
        self.lbl_title.setObjectName("SectionTitle")
        self.btn_add = QPushButton(tr("drop.add"))
        self.btn_add.setObjectName("MiniBtn")
        self.btn_add.clicked.connect(self._browse)
        self.btn_clear = QPushButton(tr("drop.clear"))
        self.btn_clear.setObjectName("MiniBtn")
        self.btn_clear.clicked.connect(self.clear)
        hdr1.addWidget(self.lbl_title, 1)
        hdr1.addWidget(self.btn_add)
        hdr1.addWidget(self.btn_clear)

        hdr2 = QHBoxLayout()
        hdr2.setSpacing(4)
        self.btn_extract_vid = QPushButton(tr("drop.extract_video"))
        self.btn_extract_vid.setObjectName("MiniBtn")
        self.btn_extract_vid.setToolTip(tr("drop.extract_tip"))
        self.btn_extract_vid.clicked.connect(self._extract_videos_dialog)
        self.btn_sort_rank = QPushButton(tr("drop.sort_rank"))
        self.btn_sort_rank.setObjectName("MiniBtn")
        self.btn_sort_rank.setToolTip(tr("drop.sort_rank_tip"))
        self.btn_sort_rank.setEnabled(False)
        self.btn_sort_rank.clicked.connect(self.sort_by_rank)
        self.btn_all_speech = QPushButton(tr("drop.all_speech"))
        self.btn_all_speech.setObjectName("MiniBtn")
        self.btn_all_speech.setToolTip(tr("drop.all_speech_tip"))
        self.btn_all_speech.clicked.connect(lambda: self.set_all_content_type("speech"))
        self.btn_all_singing = QPushButton(tr("drop.all_singing"))
        self.btn_all_singing.setObjectName("MiniBtn")
        self.btn_all_singing.setToolTip(tr("drop.all_singing_tip"))
        self.btn_all_singing.clicked.connect(lambda: self.set_all_content_type("singing"))
        for _hb in (
            self.btn_extract_vid,
            self.btn_add,
            self.btn_sort_rank,
            self.btn_all_speech,
            self.btn_all_singing,
            self.btn_clear,
        ):
            _hb.setStyleSheet("padding: 3px 6px;")
        hdr2.addWidget(self.btn_extract_vid)
        hdr2.addWidget(self.btn_sort_rank)
        hdr2.addStretch(1)

        hdr3 = QHBoxLayout()
        hdr3.setSpacing(4)
        hdr3.addWidget(self.btn_all_speech, 1)
        hdr3.addWidget(self.btn_all_singing, 1)

        self.table = QTableWidget(0, 4)
        self.table.setProperty("frameless", True)
        self.table.setHorizontalHeaderLabels(
            [tr("drop.col_name"), tr("drop.col_type"), tr("drop.col_play"), tr("drop.col_del")]
        )
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Fixed)
        self.table.setColumnWidth(1, 66)
        self.table.setColumnWidth(2, 44)
        self.table.setColumnWidth(3, 36)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setIconSize(QSize(40, 18))
        self.table.itemSelectionChanged.connect(self._on_selection_changed)

        self.lbl_empty = QLabel(tr("drop.multi_hint"))
        self.lbl_empty.setObjectName("SubHint")
        self.lbl_empty.setWordWrap(True)
        self.lbl_empty.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_empty.setAlignment(Qt.AlignCenter)
        self.lbl_empty.setStyleSheet("padding: 8px 6px;")

        lay.addLayout(hdr1)
        lay.addLayout(hdr2)
        lay.addLayout(hdr3)
        lay.addWidget(self.table, 0)
        lay.addWidget(self.lbl_empty)
        self._sync_table_height()

    def _sync_table_height(self) -> None:
        """Hide empty table & fit populated table tightly (up to 6 rows) with zero dead white void."""
        n = self.table.rowCount()
        if n <= 0:
            self.table.setVisible(False)
        else:
            self.table.setVisible(True)
            hdr_h = max(30, self.table.horizontalHeader().sizeHint().height())
            vis_rows = min(n, 6)
            self.table.setFixedHeight(max(102, hdr_h + vis_rows * 34 + 4))

    def _sync_count(self) -> None:
        n = self.table.rowCount()
        self.lbl_title.setText(tr("drop.target_title", n=n))
        self.lbl_empty.setVisible(n == 0)
        self._sync_table_height()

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
        self._sync_count()
        if added:
            self.changed.emit()

    def add_named_items(self, entries: List[Tuple[str, ...]]) -> None:
        """Append pre-labeled `(file_path, display_name[, content_type])` audio entries while deduplicating paths."""
        existing = {str(Path(p).resolve()) for p in self._paths}
        added = False
        for entry in entries:
            if not entry or len(entry) < 2:
                continue
            raw_path = entry[0]
            display_name = entry[1]
            item_ct = str(entry[2]) if len(entry) >= 3 and entry[2] is not None else None
            p = Path(raw_path)
            if not p.is_file() or p.suffix.lower() not in AUDIO_EXTS:
                continue
            res = str(p.resolve())
            if res in existing:
                continue
            existing.add(res)
            self._paths.append(res)
            self._append_row(res, (display_name or p.stem).strip() or p.stem, content_type=item_ct)
            added = True
        self._sync_count()
        if added:
            self.changed.emit()

    def set_default_content_type(self, content_type: str) -> None:
        self._default_content_type = "singing" if str(content_type or "").strip().lower() == "singing" else "speech"

    def set_all_content_type(self, content_type: str) -> None:
        ct = "singing" if str(content_type or "").strip().lower() == "singing" else "speech"
        changed = False
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            cmb = self.table.cellWidget(r, 1)
            if it:
                p = str(it.data(Qt.UserRole) or "")
                if self._content_types.get(p) != ct:
                    self._content_types[p] = ct
                    changed = True
            if isinstance(cmb, QComboBox):
                target_idx = 1 if ct == "singing" else 0
                if cmb.currentIndex() != target_idx:
                    cmb.blockSignals(True)
                    cmb.setCurrentIndex(target_idx)
                    cmb.blockSignals(False)
                    changed = True
        if changed:
            self.content_types_changed.emit()

    def set_row_content_type(self, path: str, content_type: str) -> None:
        ct = "singing" if str(content_type or "").strip().lower() == "singing" else "speech"
        res_target = str(Path(path).resolve()) if path else ""
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if it and str(Path(str(it.data(Qt.UserRole) or "")).resolve()) == res_target:
                p = str(it.data(Qt.UserRole) or "")
                self._content_types[p] = ct
                cmb = self.table.cellWidget(r, 1)
                if isinstance(cmb, QComboBox):
                    cmb.blockSignals(True)
                    cmb.setCurrentIndex(1 if ct == "singing" else 0)
                    cmb.blockSignals(False)
                self.content_types_changed.emit()
                return

    def _on_row_type_changed(self, path: str, cmb: QComboBox) -> None:
        ct = str(cmb.currentData() or "speech")
        self._content_types[path] = ct
        self.content_types_changed.emit()

    def _append_row(self, path: str, display_name: str, content_type: Optional[str] = None) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        item = QTableWidgetItem(display_name)
        item.setToolTip(path)
        item.setData(Qt.UserRole, path)
        self.table.setItem(row, 0, item)

        ct = (
            ("singing" if str(content_type).strip().lower() == "singing" else "speech")
            if content_type
            else self._content_types.get(path, self._default_content_type)
        )
        self._content_types[path] = ct
        cmb_t = QComboBox()
        cmb_t.addItem(tr("drop.type_speech"), "speech")
        cmb_t.addItem(tr("drop.type_singing"), "singing")
        cmb_t.setCurrentIndex(1 if ct == "singing" else 0)
        cmb_t.setStyleSheet("padding: 1px 4px; font-size: 11.5px;")
        cmb_t.currentIndexChanged.connect(lambda _i=0, p=path, c=cmb_t: self._on_row_type_changed(p, c))
        self.table.setCellWidget(row, 1, cmb_t)

        btn_p = QPushButton(tr("drop.listen"))
        btn_p.setObjectName("CellBtn")
        btn_p.clicked.connect(lambda _=False, p=path: self._play_by_path(p))
        self.table.setCellWidget(row, 2, btn_p)

        btn_d = QPushButton("×")
        btn_d.setObjectName("CellBtn")
        btn_d.clicked.connect(lambda _=False, p=path: self._remove_by_path(p))
        self.table.setCellWidget(row, 3, btn_d)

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
                self._content_types.pop(path, None)
                self._rank_order_map.pop(str(Path(path).resolve()), None)
                self.btn_sort_rank.setEnabled(bool(self._rank_order_map and self.table.rowCount() > 1))
                self._sync_count()
                self.changed.emit()
                return

    def _on_selection_changed(self) -> None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return
        it = self.table.item(rows[0].row(), 0)
        if it:
            p = str(it.data(Qt.UserRole) or "")
            name = it.text().strip() or Path(p).stem
            if p:
                self.sample_selected.emit(p, name)

    def set_rank_badges(self, rank_map: Dict[str, Tuple[int, str, str]]) -> None:
        """Attach unified color-coded rank pills (e.g. '#1') to candidate rows."""
        self._rank_order_map = dict(rank_map or {})
        matched = 0
        self.table.blockSignals(True)
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if not it:
                continue
            p_res = str(Path(str(it.data(Qt.UserRole) or "")).resolve())
            info = self._rank_order_map.get(p_res)
            if info:
                _ord, badge_txt, color_hex = info
                it.setIcon(make_rank_badge_icon(color_hex, badge_txt))
                matched += 1
            else:
                it.setIcon(QIcon())
        self.table.blockSignals(False)
        self.btn_sort_rank.setEnabled(matched > 0 and self.table.rowCount() > 1)

    def select_by_path(self, path: str) -> None:
        """Highlight the candidate matching path without re-emitting selection signals."""
        target_res = str(Path(path).resolve()) if path else ""
        self.table.blockSignals(True)
        try:
            for r in range(self.table.rowCount()):
                it = self.table.item(r, 0)
                if it and str(Path(str(it.data(Qt.UserRole) or "")).resolve()) == target_res:
                    self.table.selectRow(r)
                    self.table.scrollToItem(it)
                    return
            self.table.clearSelection()
        finally:
            self.table.blockSignals(False)

    def sort_by_rank(self) -> None:
        """Reorder sidebar candidates by the latest evaluation rank (#1 first)."""
        items = self.get_items_with_types()
        if not items or not self._rank_order_map:
            return
        items_sorted = sorted(
            items,
            key=lambda pnt: self._rank_order_map.get(str(Path(pnt[0]).resolve()), (999999, "", ""))[0],
        )
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self._paths = [p for p, _n, _t in items_sorted]
        for p, n, t in items_sorted:
            self._append_row(p, n, content_type=t)
        self.table.blockSignals(False)
        self.set_rank_badges(self._rank_order_map)

    def get_items(self) -> List[Tuple[str, str]]:
        out: List[Tuple[str, str]] = []
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if it:
                p = str(it.data(Qt.UserRole))
                name = it.text().strip() or Path(p).stem
                out.append((p, name))
        return out

    def get_items_with_types(self) -> List[Tuple[str, str, str]]:
        out: List[Tuple[str, str, str]] = []
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if it:
                p = str(it.data(Qt.UserRole))
                name = it.text().strip() or Path(p).stem
                cmb = self.table.cellWidget(r, 1)
                ct = str(cmb.currentData() or "speech") if isinstance(cmb, QComboBox) else self._content_types.get(p, "speech")
                out.append((p, name, ct))
        return out

    def clear(self) -> None:
        self.table.setRowCount(0)
        self._paths.clear()
        self._content_types.clear()
        self._rank_order_map.clear()
        self.btn_sort_rank.setEnabled(False)
        self._sync_count()
        self.changed.emit()

    def _browse(self) -> None:
        fps, _ = QFileDialog.getOpenFileNames(self, tr("drop.browse_multi"), "", get_audio_filter())
        if fps:
            self.add_paths(fps)

    def _extract_videos_dialog(self) -> None:
        fps, _ = QFileDialog.getOpenFileNames(self, tr("drop.browse_video"), "", get_video_filter())
        if not fps:
            return
        out_dir = QFileDialog.getExistingDirectory(self, tr("drop.pick_wav_dir"), str(Path(fps[0]).parent))
        if not out_dir:
            return
        summary = extract_audio_tracks_to_wav(fps, out_dir, target_sr=48000)
        ext = summary["extracted"]
        fail = summary["failed"]
        notes = summary["multi_track_notes"]
        lines = [tr("drop.vid_extracted", n=len(ext), out_dir=summary["out_dir"])]
        if notes:
            lines.append(tr("drop.vid_multitrack", notes="; ".join(notes[:3])))
        if fail:
            lines.append(tr("drop.vid_skipped", n=len(fail), name=Path(fail[0]["path"]).name))
        if not ext:
            QMessageBox.warning(self, tr("drop.vid_none_title"), "\n".join(lines))
            return
        lines.append(tr("drop.vid_ask_add"))
        ans = QMessageBox.question(self, tr("drop.vid_done_title"), "\n".join(lines), QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if ans == QMessageBox.Yes:
            self.add_paths([x["wav"] for x in ext])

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
    """Clean studio radar chart comparing candidates across 4 capability groups (Light & Dark aware)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.fig = plt.Figure(figsize=(4.4, 2.7), dpi=100, facecolor="none")
        self.fig.patch.set_alpha(0.0)
        self.canvas = FigureCanvas(self.fig)
        self.canvas.setStyleSheet("background: transparent;")
        self._last_plotted_names: List[str] = []
        self._last_truncated_note: str = ""
        self._last_results: list = []
        self._last_highlight: Optional[str] = None
        self._last_max_vc: int = 4
        lay.addWidget(self.canvas, 1)
        self.lbl_note = QLabel("")
        self.lbl_note.setObjectName("SubHint")
        self.lbl_note.setAlignment(Qt.AlignCenter)
        self.lbl_note.setWordWrap(False)
        self.lbl_note.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.lbl_note.setStyleSheet("font-size: 10.5px; padding: 0 4px 2px 4px;")
        self.lbl_note.setVisible(False)
        lay.addWidget(self.lbl_note)
        self.show_empty()

    def apply_theme(self, _theme: Optional[str] = None) -> None:
        if self._last_results:
            self.plot_results(self._last_results, highlight_name=self._last_highlight, max_vc=self._last_max_vc)
        else:
            self.show_empty()

    def show_empty(self) -> None:
        self._last_results = []
        self._last_plotted_names = []
        self._last_truncated_note = ""
        self.lbl_note.setText("")
        self.lbl_note.setVisible(False)
        tok = get_theme_tokens(get_current_theme())
        self.fig.clear()
        self.fig.patch.set_alpha(0.0)
        ax = self.fig.add_subplot(111)
        ax.patch.set_alpha(0.0)
        ax.axis("off")
        ax.text(0.5, 0.5, tr("radar.empty"), ha="center", va="center", color=tok["ink_muted"], fontsize=10)
        self.canvas.draw()

    def plot_results(
        self,
        results: list,
        highlight_name: Optional[str] = None,
        max_vc: int = 4,
    ) -> None:
        from ..scoring import GROUP_META

        self._last_results = list(results or [])
        self._last_highlight = highlight_name
        self._last_max_vc = int(max_vc)
        tok = get_theme_tokens(get_current_theme())
        is_dark = get_current_theme() == "dark"

        self.fig.clear()
        self.fig.patch.set_alpha(0.0)
        # Expanded polar radar embedded seamlessly on ceramic/obsidian card surface with safe left/right margins
        ax = self.fig.add_axes([0.17, 0.18, 0.37, 0.64], polar=True)
        ax.patch.set_alpha(0.0)
        ax.spines["polar"].set_color(tok["hairline_strong"])
        ax.spines["polar"].set_linewidth(0.9)

        short_labels = {
            "naturalness": tr("radar.naturalness"),
            "acoustic": tr("radar.acoustic"),
            "intelligibility": tr("radar.intelligibility"),
            "stability": tr("radar.stability"),
        }
        keys = [k for k, _, _ in GROUP_META]
        labels = [short_labels.get(k, lbl) for k, lbl, _ in GROUP_META]
        n = len(labels)
        angles = np.linspace(0, 2 * np.pi, n, endpoint=False).tolist()
        angles += angles[:1]

        ax.set_theta_offset(np.pi / 2)
        ax.set_theta_direction(-1)
        ax.set_thetagrids(np.degrees(angles[:-1]), labels, fontsize=7.0, fontweight="bold", color=tok["ink_sub"])
        for lbl in ax.get_xticklabels():
            lbl.set_linespacing(1.12)
        ax.tick_params(axis="x", pad=8)
        ax.set_ylim(1.0, 5.0)
        ax.set_yticks([2.0, 3.0, 4.0, 5.0])
        ax.set_yticklabels(["2", "3", "4", "5"], fontsize=7.0, color=tok["ink_muted"])
        ax.grid(color=tok["hairline"], linestyle="-", linewidth=0.75)

        def _short_lbl(name: str, max_units: float = 16.0) -> str:
            s = str(name or "")
            units = 0.0
            out_chars: List[str] = []
            for ch in s:
                cu = 1.75 if ord(ch) > 127 else 1.0
                if units + cu > max_units:
                    return "".join(out_chars).rstrip() + "…"
                units += cu
                out_chars.append(ch)
            return s

        src_rows = [r for r in results if r.is_source]
        vc_rows = [r for r in results if not r.is_source]
        cap = max(1, int(max_vc))
        chosen_vcs: List[Tuple[int, object]] = [(i, r) for i, r in enumerate(vc_rows[:cap])]
        if highlight_name:
            for i, r in enumerate(vc_rows[cap:], start=cap):
                if r.name == highlight_name:
                    chosen_vcs.append((i, r))
                    break

        dark_palette = ["#6382FF", "#34D399", "#60A5FA", "#F87171", "#8178FF", "#2DD4BF", "#FBBF24", "#9CA3AF"]
        active_pal = dark_palette if is_dark else GOOGLE_PALETTE

        plotted_names: List[str] = []
        for r in src_rows:
            vals = [float(r.dim_scores.get(k) or 1.0) for k in keys]
            vals += vals[:1]
            ax.plot(angles, vals, linestyle="--", linewidth=1.6, color=tok["ink_muted"], label=_short_lbl(r.name))
            plotted_names.append(str(r.name))

        for vc_idx, r in chosen_vcs:
            vals = [float(r.dim_scores.get(k) or 1.0) for k in keys]
            vals += vals[:1]
            color = active_pal[vc_idx % len(active_pal)]
            is_hl = bool(highlight_name and r.name == highlight_name)
            lw = 2.5 if is_hl else (1.65 if highlight_name else 1.85)
            alpha = 0.16 if (is_hl and is_dark) else (0.14 if is_hl else (0.07 if highlight_name else 0.10))
            ax.plot(angles, vals, linewidth=lw, color=color, label=_short_lbl(r.name), zorder=5 if is_hl else 3)
            ax.fill(angles, vals, color=color, alpha=alpha, zorder=4 if is_hl else 2)
            plotted_names.append(str(r.name))

        self._last_plotted_names = plotted_names
        truncated = len(vc_rows) > cap
        self._last_truncated_note = (
            tr("radar.top_n_note", shown=len(chosen_vcs), total=len(vc_rows)) if truncated else ""
        )
        self.lbl_note.setText(self._last_truncated_note)
        self.lbl_note.setToolTip(self._last_truncated_note)
        self.lbl_note.setVisible(bool(self._last_truncated_note))

        handles, leg_labels = ax.get_legend_handles_labels()
        leg = self.fig.legend(
            handles,
            leg_labels,
            loc="center left",
            bbox_to_anchor=(0.695, 0.50),
            ncol=1,
            frameon=False,
            fontsize=6.9,
            handlelength=1.10,
            handletextpad=0.35,
            labelspacing=0.55,
        )
        if leg is not None:
            for txt in leg.get_texts():
                txt.set_color(tok["ink"])
        self.canvas.draw()


class HoverGuidePopover(QFrame):
    """Floating non-activating rich-text guide card shown when hovering a HoverGuideButton."""

    def __init__(self, on_enter_cb, on_leave_cb, parent=None) -> None:
        super().__init__(parent)
        self._on_enter_cb = on_enter_cb
        self._on_leave_cb = on_leave_cb
        self.setObjectName("GuidePopover")
        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedWidth(490)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 10)
        lay.setSpacing(6)

        self.lbl_title = QLabel("")
        self.lbl_title.setStyleSheet("font-size:13.5px;font-weight:700;background:transparent;")
        self.lbl_sub = QLabel("")
        self.lbl_sub.setObjectName("SubHint")
        self.lbl_sub.setWordWrap(True)

        self.browser = QTextBrowser()
        self.browser.setReadOnly(True)
        self.browser.setOpenExternalLinks(False)
        self.browser.setFrameShape(QFrame.NoFrame)
        self.browser.setStyleSheet("background:transparent;border:none;")

        self.lbl_hint = QLabel(tr("guide.pin_hint"))
        self.lbl_hint.setAlignment(Qt.AlignRight)
        self.lbl_hint.setStyleSheet("font-size:11px;background:transparent;")

        lay.addWidget(self.lbl_title)
        lay.addWidget(self.lbl_sub)
        lay.addWidget(self.browser, 1)
        lay.addWidget(self.lbl_hint)

    def set_content(self, title: str, subtitle: str, html: str) -> None:
        self.lbl_title.setText(title)
        self.lbl_sub.setText(subtitle)
        self.lbl_sub.setVisible(bool(subtitle))
        self.browser.setHtml(html)
        self.browser.document().setTextWidth(458)
        doc_h = int(round(self.browser.document().size().height())) + 14
        view_h = max(175, min(430, doc_h))
        self.browser.setFixedHeight(view_h)
        self.lbl_hint.setText(tr("guide.pin_hint"))
        self.adjustSize()

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        if callable(self._on_enter_cb):
            self._on_enter_cb()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        if callable(self._on_leave_cb):
            self._on_leave_cb()


class HoverGuideButton(QPushButton):
    """Compact pill button: hover opens rich guide & before/after table, click pins a readable dialog."""

    def __init__(self, guide_key: str, label: Optional[str] = None, parent=None) -> None:
        raw_txt = label or tr("guide.pill")
        super().__init__(raw_txt.replace("&&", "&").replace("&", "&&"), parent)
        self._guide_key = guide_key
        self._popover: Optional[HoverGuidePopover] = None

        self.setObjectName("GuidePillBtn")
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tr("guide.pill_tip"))

        self._show_timer = QTimer(self)
        self._show_timer.setSingleShot(True)
        self._show_timer.setInterval(140)
        self._show_timer.timeout.connect(self.show_popover_now)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.setInterval(210)
        self._hide_timer.timeout.connect(self._check_and_hide_popover)

        self.clicked.connect(self._open_pinned_dialog)
        self.destroyed.connect(self.hide_popover)

    def _ensure_popover(self) -> HoverGuidePopover:
        if self._popover is None:
            self._popover = HoverGuidePopover(
                on_enter_cb=self._hide_timer.stop,
                on_leave_cb=self._hide_timer.start,
                parent=None,
            )
        return self._popover

    def show_popover_now(self) -> None:
        self._hide_timer.stop()
        g = get_feature_guide(self._guide_key)
        pop = self._ensure_popover()
        pop.set_content(g.get("title", ""), g.get("subtitle", ""), g.get("html", ""))

        anchor = self.mapToGlobal(QPoint(0, 0)) if self.isVisible() else QPoint(200, 120)
        scr = QApplication.screenAt(anchor) or QApplication.primaryScreen()
        avail = scr.availableGeometry() if scr is not None else self.geometry()
        pw, ph = pop.width(), pop.height()
        x = anchor.x() + max(0, self.width()) - pw
        y = anchor.y() + max(24, self.height()) + 6
        if x + pw > avail.right() - 8:
            x = avail.right() - pw - 8
        if x < avail.left() + 8:
            x = avail.left() + 8
        if y + ph > avail.bottom() - 8:
            above_y = anchor.y() - ph - 6
            y = above_y if above_y >= avail.top() + 8 else max(avail.top() + 8, avail.bottom() - ph - 8)
        pop.move(int(x), int(y))
        pop.show()

    def hide_popover(self) -> None:
        self._show_timer.stop()
        self._hide_timer.stop()
        if self._popover is not None:
            try:
                self._popover.hide()
            except Exception:
                pass

    def _check_and_hide_popover(self) -> None:
        cur = QCursor.pos()
        if self.isVisible() and self.rect().contains(self.mapFromGlobal(cur)):
            return
        if self._popover is not None and self._popover.isVisible():
            if self._popover.rect().contains(self._popover.mapFromGlobal(cur)):
                return
            self._popover.hide()

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hide_timer.stop()
        self._show_timer.start()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._show_timer.stop()
        self._hide_timer.start()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.hide_popover()

    def _open_pinned_dialog(self) -> None:
        self.hide_popover()
        g = get_feature_guide(self._guide_key)
        dlg = QDialog(self.window())
        dlg.setWindowTitle(g.get("title", tr("guide.pill")))
        dlg.resize(540, 440)
        dl = QVBoxLayout(dlg)
        dl.setContentsMargins(16, 14, 16, 14)
        dl.setSpacing(8)
        tok = get_theme_tokens(get_current_theme())
        if g.get("subtitle"):
            sub = QLabel(g["subtitle"])
            sub.setStyleSheet(f"color:{tok['ink_sub']};font-size:12px;")
            sub.setWordWrap(True)
            dl.addWidget(sub)
        br = QTextBrowser()
        br.setStyleSheet(f"border:1px solid {tok['hairline']};border-radius:8px;padding:6px;background:{tok['surface']};color:{tok['ink']};")
        br.setHtml(g.get("html", ""))
        dl.addWidget(br, 1)
        btn_close = QPushButton(tr("btn.close"))
        btn_close.setObjectName("TonalBtn")
        btn_close.clicked.connect(dlg.accept)
        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_row.addWidget(btn_close)
        dl.addLayout(btn_row)
        dlg.exec()
