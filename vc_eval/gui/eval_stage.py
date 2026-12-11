"""AI Aurora acoustic-wave progress bar & live evaluation console widget (Style A Light Material 3)."""

from __future__ import annotations

import math
import time
from typing import Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..i18n import tr, tr_engine_meta
from .shell import make_engine_logo_pixmap
from .styles import get_current_theme, get_theme_tokens


def _format_mmss(sec: float) -> str:
    s = max(0, int(round(sec)))
    return f"{s // 60:02d}:{s % 60:02d}"


class FluidWaveProgressBar(QWidget):
    """Drop-in Aurora fluid-gradient progress bar with shimmer & live pulse (QProgressBar API compatible)."""

    def __init__(self, parent=None, height: int = 12, show_eq: bool = True) -> None:
        super().__init__(parent)
        self._min = 0
        self._max = 100
        self._value = 0
        self._display_pct = 0.0
        self._state = "idle"  # idle | running | done | error
        self._phase = 0.0
        self._cache_flash = 0.0
        self._show_eq = bool(show_eq)

        self.setFixedHeight(max(10, int(height)))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._on_tick)

    def setRange(self, lo: int, hi: int) -> None:
        self._min = int(lo)
        self._max = max(self._min + 1, int(hi))
        self.update()

    def value(self) -> int:
        return int(self._value)

    def setValue(self, val: int) -> None:
        clamped = max(self._min, min(self._max, int(val)))
        self._value = clamped
        target_pct = (clamped - self._min) * 100.0 / max(1, self._max - self._min)
        if self._state == "idle" and target_pct > 0.0 and target_pct < 100.0:
            self._state = "running"
            self._ensure_timer(True)
        elif target_pct >= 100.0 and self._state == "running":
            self._state = "done"
        if not self._timer.isActive():
            self._display_pct = target_pct
        self.update()

    def set_state(self, state: str) -> None:
        self._state = state
        if state == "running":
            self._ensure_timer(True)
        elif state in ("idle", "error"):
            self._display_pct = (self._value - self._min) * 100.0 / max(1, self._max - self._min)
            self._ensure_timer(False)
        elif state == "done":
            self._value = self._max
            self._display_pct = 100.0
            self._ensure_timer(False)
        self.update()

    def flash_cache_hit(self) -> None:
        self._cache_flash = 1.0
        self._ensure_timer(True)
        self.update()

    def stop(self) -> None:
        self._ensure_timer(False)

    def _ensure_timer(self, active: bool) -> None:
        if active:
            if not self._timer.isActive() and self.isVisible():
                self._timer.start()
        else:
            if self._timer.isActive():
                self._timer.stop()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._state == "running" or self._cache_flash > 0.02:
            self._ensure_timer(True)

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._ensure_timer(False)

    def _on_tick(self) -> None:
        target_pct = (self._value - self._min) * 100.0 / max(1, self._max - self._min)
        self._phase += 0.16
        # Gentle visual creep within +3.5% ahead of last discrete milestone while running so bar feels alive
        soft_target = target_pct
        if self._state == "running" and target_pct < 96.0:
            soft_target = min(97.0, target_pct + 2.2 * (0.5 + 0.5 * math.sin(self._phase * 0.25)))
        self._display_pct += (soft_target - self._display_pct) * 0.28
        if self._cache_flash > 0.0:
            self._cache_flash = max(0.0, self._cache_flash - 0.055)
        if self._state != "running" and self._cache_flash <= 0.01 and abs(self._display_pct - target_pct) < 0.25:
            self._display_pct = target_pct
            self._ensure_timer(False)
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w = float(self.width())
        h = float(self.height())
        if w <= 2 or h <= 2:
            return

        tok = get_theme_tokens(get_current_theme())
        is_dark = get_current_theme() == "dark"
        left_pad = 0.0
        # Compact 3-bar live acoustic equalizer on the left when actively running
        if self._show_eq and self._state == "running" and w >= 120:
            left_pad = 18.0
            eq_colors = (tok["accent"], tok["accent_guided"], tok["emerald"])
            for idx, col in enumerate(eq_colors):
                amp = 0.30 + 0.70 * abs(math.sin(self._phase * 1.4 + idx * 1.15))
                bh = max(3.0, (h - 2.0) * amp)
                bx = 2.0 + idx * 4.5
                by = (h - bh) * 0.5
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(col))
                p.drawRoundedRect(QRectF(bx, by, 2.8, bh), 1.4, 1.4)

        track_rect = QRectF(left_pad, 1.0, max(4.0, w - left_pad), h - 2.0)
        rad = track_rect.height() * 0.5

        # Studio track slot
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(tok["inset"]))
        p.drawRoundedRect(track_rect, rad, rad)

        frac = max(0.0, min(1.0, self._display_pct / 100.0))
        if frac <= 0.002:
            return

        fill_w = max(track_rect.height(), track_rect.width() * frac)
        fill_rect = QRectF(track_rect.left(), track_rect.top(), min(track_rect.width(), fill_w), track_rect.height())

        clip_path = QPainterPath()
        clip_path.addRoundedRect(fill_rect, rad, rad)
        p.save()
        p.setClipPath(clip_path)

        grad = QLinearGradient(fill_rect.left(), 0.0, fill_rect.right() + 1.0, 0.0)
        if self._state == "done":
            grad.setColorAt(0.0, QColor(tok["emerald"]))
            grad.setColorAt(1.0, QColor("#2BA878" if not is_dark else "#6EE7B7"))
        elif self._state == "error":
            grad.setColorAt(0.0, QColor(tok["crimson"]))
            grad.setColorAt(1.0, QColor("#DC5A5A" if not is_dark else "#FCA5A5"))
        else:
            grad.setColorAt(0.0, QColor(tok["accent"]))
            grad.setColorAt(0.55, QColor(tok["accent_guided"]))
            grad.setColorAt(1.0, QColor("#2E7D7B" if not is_dark else "#38BDF8"))
        p.fillRect(fill_rect, QBrush(grad))

        # Flowing aurora specular shimmer sweep while actively running
        if self._state == "running" and fill_rect.width() > 16.0:
            sh_w = max(36.0, fill_rect.width() * 0.36)
            span = fill_rect.width() + sh_w * 1.4
            pos = ((self._phase * 14.0) % span) - sh_w
            sx = fill_rect.left() + pos
            sh_grad = QLinearGradient(sx, 0.0, sx + sh_w, 0.0)
            sh_grad.setColorAt(0.0, QColor(255, 255, 255, 0))
            sh_grad.setColorAt(0.5, QColor(255, 255, 255, 110 if not is_dark else 75))
            sh_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillRect(QRectF(sx, fill_rect.top(), sh_w, fill_rect.height()), QBrush(sh_grad))

        # Instant mint-cyan flash pulse when cross-run eval cache hits
        if self._cache_flash > 0.01:
            alpha = int(150 * self._cache_flash)
            p.fillRect(fill_rect, QColor(52, 211, 153, alpha))

        p.restore()


class AuroraWaveCanvas(QWidget):
    """Light-mode AI Aurora multi-layer acoustic wave & central KPI visualizer (30fps QPainter)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._phase = 0.0
        self._pct = 0.0
        self._target_pct = 0.0
        self._active = False
        self._status_badge = ""
        self._parallel_count = 0
        self._cache_spark = 0.0

        self.setFixedHeight(106)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

    def set_metrics(
        self,
        pct: float,
        badge_text: str = "",
        active: bool = True,
        parallel_count: int = 0,
    ) -> None:
        self._target_pct = max(0.0, min(100.0, float(pct)))
        self._status_badge = badge_text
        self._active = bool(active)
        self._parallel_count = max(0, int(parallel_count))
        if self._active and self.isVisible():
            if not self._timer.isActive():
                self._timer.start()
        elif not self._active:
            self._pct = self._target_pct
            if self._timer.isActive():
                self._timer.stop()
        self.update()

    def trigger_cache_spark(self) -> None:
        self._cache_spark = 1.0
        self.update()

    def stop(self) -> None:
        self._active = False
        if self._timer.isActive():
            self._timer.stop()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._active and not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        if self._timer.isActive():
            self._timer.stop()

    def _tick(self) -> None:
        self._phase += 0.14
        self._pct += (self._target_pct - self._pct) * 0.16
        if self._cache_spark > 0.0:
            self._cache_spark = max(0.0, self._cache_spark - 0.06)
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w = float(self.width())
        h = float(self.height())
        if w < 10 or h < 10:
            return

        tok = get_theme_tokens(get_current_theme())
        is_dark = get_current_theme() == "dark"

        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        card_path = QPainterPath()
        card_path.addRoundedRect(rect, 12.0, 12.0)

        p.save()
        p.setClipPath(card_path)

        # Dual-theme acoustic surface backdrop (Swiss Mist vs Obsidian Mastering)
        bg = QLinearGradient(0.0, 0.0, w, h)
        if is_dark:
            bg.setColorAt(0.0, QColor("#11141B"))
            bg.setColorAt(0.5, QColor("#151923"))
            bg.setColorAt(1.0, QColor("#101720"))
        else:
            bg.setColorAt(0.0, QColor("#F5F7FA"))
            bg.setColorAt(0.5, QColor("#F8F9FB"))
            bg.setColorAt(1.0, QColor("#F2F7F8"))
        p.fillRect(rect, QBrush(bg))

        # Subtle floating aurora radial glow orbs
        ac_c = QColor(tok["accent"])
        em_c = QColor(tok["emerald"])
        g1_x = w * (0.24 + 0.06 * math.sin(self._phase * 0.28))
        g1 = QRadialGradient(QPointF(g1_x, h * 0.25), max(w * 0.28, 120.0))
        g1.setColorAt(0.0, QColor(ac_c.red(), ac_c.green(), ac_c.blue(), 42 if is_dark else 26))
        g1.setColorAt(1.0, QColor(ac_c.red(), ac_c.green(), ac_c.blue(), 0))
        p.fillRect(rect, QBrush(g1))

        g2_x = w * (0.76 + 0.06 * math.cos(self._phase * 0.24))
        g2 = QRadialGradient(QPointF(g2_x, h * 0.72), max(w * 0.26, 110.0))
        g2.setColorAt(0.0, QColor(em_c.red(), em_c.green(), em_c.blue(), 40 if self._cache_spark <= 0.05 else 78))
        g2.setColorAt(1.0, QColor(em_c.red(), em_c.green(), em_c.blue(), 0))
        p.fillRect(rect, QBrush(g2))

        mid_y = h * 0.52

        # Soft baseline hairline
        p.setPen(QPen(QColor(ac_c.red(), ac_c.green(), ac_c.blue(), 44 if is_dark else 28), 1.0))
        p.drawLine(QPointF(16.0, mid_y), QPointF(w - 16.0, mid_y))

        # 36 delicate spectrum bars centered on baseline
        n_bars = 36
        bar_step = (w - 40.0) / n_bars
        energy_boost = 1.0 + 0.18 * min(3, self._parallel_count)
        gd_c = QColor(tok["accent_guided"])
        p.setPen(Qt.NoPen)
        for bi in range(n_bars):
            u = bi / max(1, n_bars - 1)
            env = math.sin(u * math.pi) ** 1.15
            amp = (0.26 + 0.74 * abs(math.sin(self._phase * 1.1 + bi * 0.38))) * env * (h * 0.28) * energy_boost
            bx = 20.0 + bi * bar_step + bar_step * 0.28
            bw = max(2.4, min(4.5, bar_step * 0.40))
            a_bar = 76 if is_dark else 64
            col = QColor(gd_c.red(), gd_c.green(), gd_c.blue(), a_bar) if bi % 2 == 0 else QColor(ac_c.red(), ac_c.green(), ac_c.blue(), a_bar + 6)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(bx, mid_y - amp, bw, amp * 2.0), bw * 0.5, bw * 0.5)

        # 3 layered smooth acoustic sine waves (with translucent fill under primary wave)
        waves = [
            (QColor(em_c.red(), em_c.green(), em_c.blue(), 165 if is_dark else 145), 1.7, 0.85, 2.5, h * 0.22, 0.4, False),
            (QColor(gd_c.red(), gd_c.green(), gd_c.blue(), 190 if is_dark else 170), 2.1, 1.20, 3.3, h * 0.26, 1.8, False),
            (QColor(ac_c.red(), ac_c.green(), ac_c.blue(), 240), 2.6, 1.55, 2.8, h * 0.30, 3.1, True),
        ]
        n_pts = 72
        for col, width_px, spd, freq, amp_px, offset, fill_under in waves:
            path = QPainterPath()
            for idx_p in range(n_pts):
                u = idx_p / (n_pts - 1)
                x = 12.0 + u * (w - 24.0)
                env = math.sin(u * math.pi) ** 1.4
                y = mid_y + math.sin(u * math.pi * freq + self._phase * spd + offset) * amp_px * env
                if idx_p == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            if fill_under:
                area = QPainterPath(path)
                area.lineTo(w - 12.0, h)
                area.lineTo(12.0, h)
                area.closeSubpath()
                fgrad = QLinearGradient(0.0, mid_y - amp_px, 0.0, h)
                fgrad.setColorAt(0.0, QColor(ac_c.red(), ac_c.green(), ac_c.blue(), 42 if is_dark else 30))
                fgrad.setColorAt(1.0, QColor(ac_c.red(), ac_c.green(), ac_c.blue(), 2))
                p.fillPath(area, QBrush(fgrad))
            p.setPen(QPen(col, width_px, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)

        # Center translucent frosted KPI pill showing live % & active badge
        pill_w = min(w - 36.0, 296.0)
        pill_h = 54.0
        pill_rect = QRectF((w - pill_w) * 0.5, (h - pill_h) * 0.5, pill_w, pill_h)
        pill_bg = QColor(tok["surface"])
        pill_bg.setAlpha(235 if is_dark else 238)
        pill_bd = QColor(tok["accent_border"])
        pill_bd.setAlpha(220)
        p.setPen(QPen(pill_bd, 1.2))
        p.setBrush(pill_bg)
        p.drawRoundedRect(pill_rect, 27.0, 27.0)

        # Live pulsing dot on left of pill
        dot_r = 4.5 + 1.4 * math.sin(self._phase * 2.0)
        dot_cx = pill_rect.left() + 24.0
        dot_cy = pill_rect.center().y()
        dot_col = em_c if self._pct >= 99.5 else ac_c
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(dot_col.red(), dot_col.green(), dot_col.blue(), 60))
        p.drawEllipse(QPointF(dot_cx, dot_cy), dot_r + 3.5, dot_r + 3.5)
        p.setBrush(dot_col)
        p.drawEllipse(QPointF(dot_cx, dot_cy), dot_r, dot_r)

        # Crisp Percentage + concise badge text
        f_pct = QFont("JetBrains Mono", 15)
        f_pct.setStyleHint(QFont.Monospace)
        f_pct.setBold(True)
        p.setFont(f_pct)
        p.setPen(dot_col)
        pct_rect = QRectF(pill_rect.left() + 38.0, pill_rect.top() + 5.0, 68.0, pill_h - 10.0)
        p.drawText(pct_rect, Qt.AlignVCenter | Qt.AlignLeft, f"{int(round(self._pct))}%")

        f_sub = QFont()
        f_sub.setPointSize(9)
        f_sub.setBold(True)
        p.setFont(f_sub)
        p.setPen(QColor(tok["ink"]))
        sub_rect = QRectF(pill_rect.left() + 106.0, pill_rect.top() + 6.0, pill_w - 120.0, pill_h - 12.0)
        elided = p.fontMetrics().elidedText(self._status_badge, Qt.ElideRight, int(sub_rect.width()))
        p.drawText(sub_rect, Qt.AlignVCenter | Qt.AlignLeft, elided)

        p.restore()

        # Subtle outer rounded border
        p.setPen(QPen(QColor(tok["hairline_strong"] if is_dark else tok["accent_border"]), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, 12.0, 12.0)


class LiveEvalStageWidget(QWidget):
    """Right-canvas real-time evaluation stage console: Aurora waves, live engine wall & anti-anxiety guide."""

    peek_results_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._start_ts = 0.0
        self._running = False
        self._total_engines = 0
        self._completed_engines = 0
        self._non_cached_done = 0
        self._non_cached_elapsed_sum = 0.0
        self._running_keys: List[str] = []
        self._theme_name: str = get_current_theme()
        self._chip_logo_map: Dict[str, QLabel] = {}
        self._chip_map: Dict[str, Tuple[QFrame, QLabel, QLabel, str]] = {}
        self._chip_states: Dict[str, Tuple[str, float]] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        root.addWidget(scroll, 1)

        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(18, 12, 18, 14)
        lay.setSpacing(9)

        # ---- Header Row: Title + Hardware Pill + Elapsed/ETA + Peek Button ----
        hdr = QHBoxLayout()
        hdr.setSpacing(10)

        hdr_left = QVBoxLayout()
        hdr_left.setSpacing(3)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        self.lbl_title = QLabel(tr("stage.title_running"))
        self.lbl_title.setStyleSheet("font-size: 15.5px; font-weight: 700;")
        self.lbl_hw_pill = QLabel("")
        title_row.addWidget(self.lbl_title)
        title_row.addWidget(self.lbl_hw_pill)
        title_row.addStretch(1)

        self.lbl_meta = QLabel("")
        self.lbl_meta.setObjectName("SubHint")
        self.lbl_meta.setWordWrap(True)
        self.lbl_meta.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

        hdr_left.addLayout(title_row)
        hdr_left.addWidget(self.lbl_meta)
        hdr.addLayout(hdr_left, 1)

        self.lbl_timer = QLabel("00:00")
        hdr.addWidget(self.lbl_timer)

        self.btn_peek_results = QPushButton(tr("stage.btn_peek"))
        self.btn_peek_results.setObjectName("MiniBtn")
        self.btn_peek_results.clicked.connect(self.peek_results_requested.emit)
        hdr.addWidget(self.btn_peek_results)
        lay.addLayout(hdr)

        # ---- Hero Aurora Acoustic Wave Visualizer ----
        self.wave_canvas = AuroraWaveCanvas()
        lay.addWidget(self.wave_canvas)

        # ---- Wide Fluid Shimmer Progress Bar + Exact Status Line ----
        self.stage_bar = FluidWaveProgressBar(height=13, show_eq=True)
        lay.addWidget(self.stage_bar)

        self.lbl_live_msg = QLabel(tr("stage.msg_preparing"))
        self.lbl_live_msg.setWordWrap(True)
        self.lbl_live_msg.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        lay.addWidget(self.lbl_live_msg)

        # ---- "What AI Is Listening For" Anti-Anxiety Explanation Card ----
        tip_card = QFrame()
        tip_card.setObjectName("SubtleCard")
        tc_l = QVBoxLayout(tip_card)
        tc_l.setContentsMargins(14, 10, 14, 10)
        tc_l.setSpacing(4)

        self.lbl_listen_hdr = QLabel(tr("stage.listen_hdr"))
        self.lbl_listen_hdr.setObjectName("SubHint")
        self.lbl_listen_body = QLabel(tr("stage.tip_default"))
        self.lbl_listen_body.setWordWrap(True)
        self.lbl_listen_body.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

        self.lbl_warmup_hint = QLabel(tr("stage.warmup_reassure"))
        self.lbl_warmup_hint.setWordWrap(True)
        self.lbl_warmup_hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_warmup_hint.setVisible(False)

        tc_l.addWidget(self.lbl_listen_hdr)
        tc_l.addWidget(self.lbl_listen_body)
        tc_l.addWidget(self.lbl_warmup_hint)
        lay.addWidget(tip_card)

        # ---- Real-Time Engine Pipeline Wall ----
        wall_hdr_row = QHBoxLayout()
        self.lbl_wall_hdr = QLabel(tr("stage.wall_hdr", done=0, total=0))
        self.lbl_wall_hdr.setObjectName("SectionTitle")
        self.lbl_wall_legend = QLabel(tr("stage.wall_legend"))
        self.lbl_wall_legend.setObjectName("SubHint")
        wall_hdr_row.addWidget(self.lbl_wall_hdr)
        wall_hdr_row.addStretch(1)
        wall_hdr_row.addWidget(self.lbl_wall_legend)
        lay.addLayout(wall_hdr_row)

        self.wall_box = QWidget()
        self.wall_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        self.wall_grid = QGridLayout(self.wall_box)
        self.wall_grid.setContentsMargins(0, 0, 0, 0)
        self.wall_grid.setHorizontalSpacing(8)
        self.wall_grid.setVerticalSpacing(7)
        lay.addWidget(self.wall_box)

        lay.addStretch(1)
        scroll.setWidget(body)
        self.apply_theme(get_current_theme())

        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(500)
        self._clock_timer.timeout.connect(self._tick_clock)

    def apply_theme(self, theme: Optional[str] = None) -> None:
        t_name = theme or get_current_theme()
        self._theme_name = t_name
        tok = get_theme_tokens(t_name)
        self.lbl_title.setStyleSheet(f"font-size: 15.5px; font-weight: 700; color: {tok['ink']};")
        self.lbl_hw_pill.setStyleSheet(
            f"background:{tok['accent_soft']};color:{tok['accent']};border:1px solid {tok['accent_border']};"
            "border-radius:8px;padding:2px 9px;font-size:11px;font-weight:600;"
        )
        self.lbl_timer.setStyleSheet(
            f"background:{tok['inset']};color:{tok['ink']};border:1px solid {tok['hairline']};"
            "border-radius:8px;padding:4px 10px;font-size:12px;font-weight:700;"
            "font-family:'JetBrains Mono','Consolas',monospace;"
        )
        self.lbl_live_msg.setStyleSheet(f"font-size: 12.5px; font-weight: 600; color: {tok['accent']};")
        self.lbl_listen_hdr.setStyleSheet(f"font-size: 11.5px; font-weight: 700; color: {tok['ink_sub']};")
        self.lbl_listen_body.setStyleSheet(f"font-size: 12.5px; color: {tok['ink']};")
        self.lbl_warmup_hint.setStyleSheet(
            f"font-size: 11.5px; color: {tok['emerald']}; background: {tok['emerald_soft']};"
            f"border: 1px solid {tok['emerald_border']}; border-radius: 6px; padding: 5px 8px; margin-top: 4px;"
        )
        for eng_key, lbl_logo in list(self._chip_logo_map.items()):
            lbl_logo.setPixmap(make_engine_logo_pixmap(eng_key, size=18, theme=t_name))
        for key, (st, el) in list(self._chip_states.items()):
            self._set_chip_state(key, st, el)
        self.wave_canvas.update()
        self.stage_bar.update()

    def _clear_wall(self) -> None:
        self._chip_logo_map.clear()
        self._chip_map.clear()
        self._chip_states.clear()
        while self.wall_grid.count():
            item = self.wall_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _build_chips(self, engine_specs: Sequence[Dict[str, object]]) -> None:
        self._clear_wall()
        cols = 3
        for idx, sp in enumerate(engine_specs):
            key = str(sp.get("key", ""))
            raw_name = str(sp.get("name", key))
            raw_desc = str(sp.get("desc", ""))
            raw_src = str(sp.get("source", ""))
            loc_name, loc_desc, _ = tr_engine_meta(key, raw_name, raw_desc, raw_src)

            chip = QFrame()
            chip.setObjectName("EngineChipQueued")
            chip.setFixedHeight(32)
            chip.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            chip.setToolTip(loc_desc)
            cl = QHBoxLayout(chip)
            cl.setContentsMargins(8, 0, 10, 0)
            cl.setSpacing(6)

            lbl_logo = QLabel()
            lbl_logo.setFixedSize(18, 18)
            lbl_logo.setAlignment(Qt.AlignCenter)
            lbl_logo.setStyleSheet("border: none; background: transparent;")
            lbl_logo.setPixmap(make_engine_logo_pixmap(key, size=18, theme=self._theme_name))

            lbl_name = QLabel(f"○  {loc_name}")
            lbl_name.setMinimumWidth(0)
            lbl_name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            lbl_stat = QLabel(tr("stage.chip_queued"))
            lbl_stat.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

            cl.addWidget(lbl_logo)
            cl.addWidget(lbl_name, 1)
            cl.addWidget(lbl_stat)

            self.wall_grid.addWidget(chip, idx // cols, idx % cols)
            self._chip_logo_map[key] = lbl_logo
            self._chip_map[key] = (chip, lbl_name, lbl_stat, loc_name)
            self._set_chip_state(key, "queued", 0.0)
        for c in range(cols):
            self.wall_grid.setColumnStretch(c, 1)

    def _set_chip_state(self, key: str, state: str, elapsed_sec: float = 0.0) -> None:
        self._chip_states[key] = (state, float(elapsed_sec))
        entry = self._chip_map.get(key)
        if entry is None:
            return
        chip, lbl_name, lbl_stat, loc_name = entry
        tok = get_theme_tokens(self._theme_name or get_current_theme())
        if state == "running":
            chip.setStyleSheet(
                f"QFrame {{ background:{tok['accent_soft']}; border:1.5px solid {tok['accent']}; border-radius:8px; }}"
            )
            lbl_name.setText(f"◉  {loc_name}")
            lbl_name.setStyleSheet(f"font-size: 12px; font-weight: 700; color: {tok['accent']}; border: none; background: transparent;")
            lbl_stat.setText(tr("stage.chip_running"))
            lbl_stat.setStyleSheet(f"font-size: 11px; font-weight: 600; color: {tok['accent']}; border: none; background: transparent;")
        elif state == "cached":
            chip.setStyleSheet(
                f"QFrame {{ background:{tok['surface_alt']}; border:1px solid {tok['accent_border']}; border-radius:8px; }}"
            )
            lbl_name.setText(f"◆  {loc_name}")
            lbl_name.setStyleSheet(f"font-size: 12px; font-weight: 600; color: {tok['accent']}; border: none; background: transparent;")
            lbl_stat.setText("0.0s")
            lbl_stat.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {tok['accent']}; border: none; background: transparent;")
        elif state == "done":
            chip.setStyleSheet(
                f"QFrame {{ background:{tok['emerald_soft']}; border:1px solid {tok['emerald_border']}; border-radius:8px; }}"
            )
            lbl_name.setText(f"✓  {loc_name}")
            lbl_name.setStyleSheet(f"font-size: 12px; font-weight: 600; color: {tok['emerald']}; border: none; background: transparent;")
            lbl_stat.setText(f"{elapsed_sec:.1f}s")
            lbl_stat.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {tok['emerald']}; border: none; background: transparent;")
        elif state == "error":
            chip.setStyleSheet(
                f"QFrame {{ background:{tok['gold_soft']}; border:1px solid {tok['gold_border']}; border-radius:8px; }}"
            )
            lbl_name.setText(f"⚠  {loc_name}")
            lbl_name.setStyleSheet(f"font-size: 12px; font-weight: 600; color: {tok['gold']}; border: none; background: transparent;")
            lbl_stat.setText(tr("stage.chip_skipped"))
            lbl_stat.setStyleSheet(f"font-size: 11px; font-weight: 600; color: {tok['gold']}; border: none; background: transparent;")
        else:
            chip.setStyleSheet(
                f"QFrame {{ background:{tok['surface']}; border:1px solid {tok['hairline']}; border-radius:8px; }}"
            )
            lbl_name.setText(f"○  {loc_name}")
            lbl_name.setStyleSheet(f"font-size: 12px; font-weight: 500; color: {tok['ink_sub']}; border: none; background: transparent;")
            lbl_stat.setText(tr("stage.chip_queued"))
            lbl_stat.setStyleSheet(f"font-size: 11px; color: {tok['ink_muted']}; border: none; background: transparent;")

    def _update_listen_tip(self, active_key: Optional[str]) -> None:
        if not active_key:
            self.lbl_listen_body.setText(tr("stage.tip_default"))
            return
        tip_key = f"stage.tip_{active_key}"
        txt = tr(tip_key)
        if txt == tip_key:
            txt = tr("stage.tip_default")
        self.lbl_listen_body.setText(txt)

    def _refresh_wave_badge(self, pct: float) -> None:
        n_run = len(self._running_keys)
        if pct >= 99.5:
            badge = tr("stage.badge_done")
        elif n_run >= 2:
            badge = tr("stage.badge_parallel", n=n_run)
        elif n_run == 1:
            k = self._running_keys[0]
            loc_name = self._chip_map[k][3] if k in self._chip_map else k
            badge = loc_name
        elif pct >= 96:
            badge = tr("stage.badge_scoring")
        else:
            badge = tr("stage.badge_prep")
        self.wave_canvas.set_metrics(pct, badge_text=badge, active=self._running, parallel_count=n_run)

    def _tick_clock(self) -> None:
        if not self._running:
            return
        elapsed = max(0.0, time.perf_counter() - self._start_ts)
        rem_cnt = max(0, self._total_engines - self._completed_engines)
        if self._non_cached_done >= 1 and rem_cnt > 0:
            avg_s = self._non_cached_elapsed_sum / max(1, self._non_cached_done)
            eta_s = max(1, int(round(avg_s * rem_cnt * 0.85)))
            self.lbl_timer.setText(tr("stage.timer_eta", elapsed=_format_mmss(elapsed), eta=eta_s))
        else:
            self.lbl_timer.setText(tr("stage.timer_elapsed", elapsed=_format_mmss(elapsed)))
        if elapsed >= 10.0 and not self.lbl_warmup_hint.isVisible():
            self.lbl_warmup_hint.setVisible(True)

    def start_run(
        self,
        engine_specs: Sequence[Dict[str, object]],
        sample_count: int = 1,
        has_prev_results: bool = False,
    ) -> None:
        self._start_ts = time.perf_counter()
        self._running = True
        self._total_engines = len(engine_specs)
        self._completed_engines = 0
        self._non_cached_done = 0
        self._non_cached_elapsed_sum = 0.0
        self._running_keys = []

        self.lbl_title.setText(tr("stage.title_running"))
        self.lbl_hw_pill.setText(tr("stage.hw_detecting"))
        self.lbl_meta.setText(tr("stage.meta_line", samples=sample_count, engines=self._total_engines))
        self.lbl_live_msg.setText(tr("stage.msg_preparing"))
        self.lbl_wall_hdr.setText(tr("stage.wall_hdr", done=0, total=self._total_engines))
        self.lbl_timer.setText(tr("stage.timer_elapsed", elapsed="00:00"))
        self.lbl_warmup_hint.setVisible(False)
        self.btn_peek_results.setText(tr("stage.btn_peek_prev") if has_prev_results else tr("stage.btn_peek"))

        self._build_chips(engine_specs)
        self._update_listen_tip(None)
        self.stage_bar.set_state("running")
        self.stage_bar.setValue(4)
        self._refresh_wave_badge(4)
        self._clock_timer.start()

    def update_progress(self, pct: int, msg: str) -> None:
        self.stage_bar.setValue(pct)
        self.lbl_live_msg.setText(msg)
        self._refresh_wave_badge(pct)

    def handle_stage_event(self, ev: Dict[str, object]) -> None:
        etype = str(ev.get("type", ""))
        if etype == "run_start":
            engines = ev.get("engines")
            if isinstance(engines, list) and engines:
                self._total_engines = len(engines)
                new_keys = [str(sp.get("key", "")) for sp in engines]
                if new_keys != list(self._chip_map.keys()):
                    self._build_chips(engines)
            dev = str(ev.get("device", "cpu"))
            par = bool(ev.get("parallel", False))
            accel_badge = str(ev.get("accel_badge") or "").strip()
            if accel_badge:
                self.lbl_hw_pill.setText(accel_badge)
            elif dev.startswith("cuda") and par:
                self.lbl_hw_pill.setText(tr("stage.hw_cuda_par"))
            elif dev == "mps" and par:
                self.lbl_hw_pill.setText(tr("stage.hw_mps_par"))
            elif dev.startswith("cuda"):
                self.lbl_hw_pill.setText(tr("stage.hw_cuda"))
            else:
                self.lbl_hw_pill.setText(tr("stage.hw_cpu"))
            sc = int(ev.get("sample_count", 1) or 1)
            self.lbl_meta.setText(tr("stage.meta_line", samples=sc, engines=self._total_engines))
            self.lbl_wall_hdr.setText(tr("stage.wall_hdr", done=0, total=self._total_engines))
        elif etype == "stage_preprocess":
            self._update_listen_tip("preprocess")
            self._refresh_wave_badge(int(ev.get("pct", 3) or 3))
        elif etype == "engine_start":
            key = str(ev.get("key", ""))
            if key and key not in self._running_keys:
                self._running_keys.append(key)
            self._set_chip_state(key, "running")
            self._update_listen_tip(key)
            self._refresh_wave_badge(int(ev.get("pct", self.stage_bar.value()) or 0))
        elif etype == "engine_done":
            key = str(ev.get("key", ""))
            status = str(ev.get("status", "done"))
            el = float(ev.get("elapsed_sec", 0.0) or 0.0)
            if key in self._running_keys:
                self._running_keys.remove(key)
            self._completed_engines = int(ev.get("completed", self._completed_engines + 1) or 0)
            if status == "done":
                self._non_cached_done += 1
                self._non_cached_elapsed_sum += el
            elif status == "cached":
                self.stage_bar.flash_cache_hit()
                self.wave_canvas.trigger_cache_spark()
            self._set_chip_state(key, status, elapsed_sec=el)
            self.lbl_wall_hdr.setText(
                tr("stage.wall_hdr", done=self._completed_engines, total=max(self._total_engines, self._completed_engines))
            )
            if self._running_keys:
                self._update_listen_tip(self._running_keys[-1])
            pct_now = int(ev.get("pct", self.stage_bar.value()) or 0)
            self.stage_bar.setValue(pct_now)
            self._refresh_wave_badge(pct_now)
            self._tick_clock()
        elif etype == "stage_scoring":
            self._running_keys.clear()
            self._update_listen_tip("scoring")
            self.stage_bar.setValue(98)
            self._refresh_wave_badge(98)
        elif etype == "run_done":
            self.finish_run(ok=True)

    def finish_run(self, ok: bool = True) -> None:
        self._running = False
        self._running_keys.clear()
        self._clock_timer.stop()
        if ok:
            self.lbl_title.setText(tr("stage.title_done"))
            self.stage_bar.set_state("done")
            self._refresh_wave_badge(100)
        else:
            self.stage_bar.set_state("error")
            self.wave_canvas.stop()

    def stop_animations(self) -> None:
        self._running = False
        self._clock_timer.stop()
        self.stage_bar.stop()
        self.wave_canvas.stop()
