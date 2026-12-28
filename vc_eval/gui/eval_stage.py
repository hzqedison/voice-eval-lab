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
            grad.setColorAt(0.55, QColor(tok.get("accent_end", tok["accent_guided"])))
            grad.setColorAt(1.0, QColor(tok.get("chart_bar", "#3B82F6")))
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

        self.setFixedHeight(158)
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

        # Kettu Ambient Dot-Matrix Surface Backdrop (Pure Charcoal in Dark, Quiet White in Light)
        bg = QLinearGradient(0.0, 0.0, w, h)
        if is_dark:
            bg.setColorAt(0.0, QColor("#141416"))
            bg.setColorAt(0.5, QColor("#161618"))
            bg.setColorAt(1.0, QColor("#1A1A1D"))
        else:
            bg.setColorAt(0.0, QColor("#FAFAFB"))
            bg.setColorAt(0.5, QColor("#FFFFFF"))
            bg.setColorAt(1.0, QColor("#F6F6F7"))
        p.fillRect(rect, QBrush(bg))

        # Subtle Soft-SaaS dot lattice reminiscent of Cloud Indigo map/grid
        dot_col = QColor(tok["ink_muted"])
        dot_col.setAlpha(28 if is_dark else 26)
        p.setPen(Qt.NoPen)
        p.setBrush(dot_col)
        step_xy = 16.0
        for gx in range(int(w // step_xy) + 1):
            px_g = gx * step_xy + 8.0
            for gy in range(int(h // step_xy) + 1):
                py_g = gy * step_xy + 8.0
                if abs(px_g - w * 0.5) > 58.0 or abs(py_g - h * 0.5) > 58.0:
                    p.drawEllipse(QPointF(px_g, py_g), 1.15, 1.15)

        ac_c = QColor(tok["accent"])
        gd_c = QColor(tok.get("accent_end", tok["accent_guided"]))
        em_c = QColor(tok["emerald"])
        cx, cy = w * 0.5, h * 0.5
        ring_r = min(60.0, max(46.0, h * 0.39))

        # Quiet left/right acoustic wave trails behind the centered glowing ring
        mid_y = cy
        n_pts = 64
        for col_w, w_px, amp_px, freq, off in (
            (QColor(gd_c.red(), gd_c.green(), gd_c.blue(), 75 if is_dark else 65), 1.5, h * 0.16, 2.8, 0.6),
            (QColor(ac_c.red(), ac_c.green(), ac_c.blue(), 115 if is_dark else 90), 2.0, h * 0.21, 3.2, 2.1),
        ):
            wpath = QPainterPath()
            for idx_p in range(n_pts):
                u = idx_p / (n_pts - 1)
                x = 18.0 + u * (w - 36.0)
                env = math.sin(u * math.pi) ** 1.3
                y = mid_y + math.sin(u * math.pi * freq + self._phase * 1.15 + off) * amp_px * env
                if idx_p == 0:
                    wpath.moveTo(x, y)
                else:
                    wpath.lineTo(x, y)
            p.setPen(QPen(col_w, w_px, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(wpath)

        # Screenshot-1 Signature Component: Centered Electric Indigo Luminous Particle Energy Ring
        halo = QRadialGradient(QPointF(cx, cy), ring_r * 1.65)
        halo.setColorAt(0.0, QColor(ac_c.red(), ac_c.green(), ac_c.blue(), 52 if is_dark else 38))
        halo.setColorAt(0.58, QColor(gd_c.red(), gd_c.green(), gd_c.blue(), 68 if is_dark else 52))
        halo.setColorAt(1.0, QColor(gd_c.red(), gd_c.green(), gd_c.blue(), 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(halo))
        p.drawEllipse(QPointF(cx, cy), ring_r * 1.65, ring_r * 1.65)

        # Frosted white / obsidian inner orb
        orb_fill = QColor(tok["surface"])
        orb_fill.setAlpha(236 if is_dark else 244)
        p.setBrush(orb_fill)
        p.drawEllipse(QPointF(cx, cy), ring_r - 2.0, ring_r - 2.0)

        # Swirling glowing indigo/violet dotted particle corona around inner perimeter (kept outside text core)
        n_particles = 56
        energy_boost = 1.0 + 0.14 * min(3, self._parallel_count)
        for pi in range(n_particles):
            ang = (2.0 * math.pi * pi / n_particles) + self._phase * 0.22 * (1 if pi % 2 == 0 else -0.6)
            radial_j = ((pi * 37) % 13) / 13.0 * 4.5 * energy_boost
            pr = ring_r - 2.6 - radial_j
            px_p = cx + math.cos(ang) * pr
            py_p = cy + math.sin(ang) * pr
            dot_c = ac_c if pi % 3 != 0 else gd_c
            alpha_p = int(115 + 115 * (0.5 + 0.5 * math.sin(self._phase * 1.8 + pi * 0.7)))
            p.setBrush(QColor(dot_c.red(), dot_c.green(), dot_c.blue(), min(230, alpha_p)))
            p.drawEllipse(QPointF(px_p, py_p), 1.35 if pi % 2 == 0 else 1.0, 1.35 if pi % 2 == 0 else 1.0)

        # Luminous gradient outer ring stroke + crisp inner shimmer arc
        ring_grad = QLinearGradient(cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r)
        ring_grad.setColorAt(0.0, ac_c)
        ring_grad.setColorAt(1.0, gd_c)
        p.setPen(QPen(QBrush(ring_grad), 2.8, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(cx, cy), ring_r, ring_r)

        if self._active:
            sweep_start = int((-self._phase * 95.0) * 16) % (360 * 16)
            p.setPen(QPen(em_c if self._cache_spark > 0.1 else QColor(255, 255, 255, 190 if is_dark else 235), 2.2, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(cx - ring_r, cy - ring_r, ring_r * 2.0, ring_r * 2.0), sweep_start, 70 * 16)

        # Inside Orb: Studio Waveform Icon + Live Emerald Pulse Dot + Big Crisp Percentage + Status Text
        bar_col = ac_c
        p.setPen(QPen(bar_col, 2.2, Qt.SolidLine, Qt.RoundCap))
        for dx, bh in ((-9.0, 7.0), (-3.0, 13.0), (3.0, 17.0), (9.0, 9.0)):
            p.drawLine(QPointF(cx + dx, cy - 21.0 - bh * 0.5), QPointF(cx + dx, cy - 21.0 + bh * 0.5))

        dot_r = 3.6 + (0.9 * math.sin(self._phase * 2.2) if self._active else 0.0)
        p.setPen(Qt.NoPen)
        p.setBrush(em_c if self._pct >= 99.5 or self._active else QColor(tok["ink_muted"]))
        p.drawEllipse(QPointF(cx + 18.0, cy - 21.0), dot_r, dot_r)

        f_pct = QFont("JetBrains Mono", 16)
        f_pct.setStyleHint(QFont.Monospace)
        f_pct.setBold(True)
        p.setFont(f_pct)
        p.setPen(QColor(tok["ink"]))
        p.drawText(QRectF(cx - ring_r + 12.0, cy - 11.0, (ring_r - 12.0) * 2.0, 26.0), Qt.AlignCenter, f"{int(round(self._pct))}%")

        f_sub = QFont()
        f_sub.setPointSize(7)
        f_sub.setWeight(QFont.DemiBold)
        p.setFont(f_sub)
        p.setPen(QColor(tok["ink_sub"]))
        inner_chord_half = max(28.0, ring_r - 12.0)
        badge_rect = QRectF(cx - inner_chord_half, cy + 16.0, inner_chord_half * 2.0, 17.0)
        elided = p.fontMetrics().elidedText(self._status_badge or "Ready", Qt.ElideRight, int(badge_rect.width()))
        p.drawText(badge_rect, Qt.AlignCenter, elided)

        p.restore()

        # Subtle outer rounded hairline border
        p.setPen(QPen(QColor(tok["hairline_strong"] if is_dark else tok["hairline"]), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, 14.0, 14.0)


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

        # ---- Hero Cloud Indigo Particle Ring Visualizer ----
        self.wave_canvas = AuroraWaveCanvas()
        lay.addWidget(self.wave_canvas)

        # ---- Screenshot-1 Tri-Metric White Deck ----
        self.tri_deck = QFrame()
        self.tri_deck.setObjectName("TriMetricDeck")
        self.tri_deck.setFixedHeight(56)
        td_lay = QHBoxLayout(self.tri_deck)
        td_lay.setContentsMargins(12, 6, 12, 6)
        td_lay.setSpacing(0)

        def _make_tri_cell(lbl_key: str, init_val: str) -> Tuple[QWidget, QLabel, QLabel]:
            cw = QWidget()
            cl_v = QVBoxLayout(cw)
            cl_v.setContentsMargins(8, 2, 8, 2)
            cl_v.setSpacing(2)
            lh = QLabel(tr(lbl_key))
            lh.setAlignment(Qt.AlignCenter)
            lv = QLabel(init_val)
            lv.setAlignment(Qt.AlignCenter)
            cl_v.addWidget(lh)
            cl_v.addWidget(lv)
            return cw, lh, lv

        c1_w, self._lbl_tri_h1, self.lbl_tri_status = _make_tri_cell("stage.tri_stage", tr("stage.badge_prep"))
        d1 = QFrame()
        d1.setObjectName("TriMetricDivider")
        d1.setFixedSize(1, 30)
        c2_w, self._lbl_tri_h2, self.lbl_tri_elapsed = _make_tri_cell("stage.tri_elapsed", "00:00")
        d2 = QFrame()
        d2.setObjectName("TriMetricDivider")
        d2.setFixedSize(1, 30)
        c3_w, self._lbl_tri_h3, self.lbl_tri_done = _make_tri_cell("stage.tri_engines", "0 / 0")
        td_lay.addWidget(c1_w, 1)
        td_lay.addWidget(d1)
        td_lay.addWidget(c2_w, 1)
        td_lay.addWidget(d2)
        td_lay.addWidget(c3_w, 1)
        lay.addWidget(self.tri_deck)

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
            f"font-size: 11.5px; color: {tok['gold']}; background: {tok['gold_soft']};"
            f"border: 1px solid {tok['gold_border']}; border-radius: 10px; padding: 6px 10px; margin-top: 4px;"
        )
        for lh in (self._lbl_tri_h1, self._lbl_tri_h2, self._lbl_tri_h3):
            lh.setStyleSheet(f"font-size: 11px; font-weight: 500; color: {tok['ink_muted']}; background: transparent;")
        self.lbl_tri_status.setStyleSheet(
            f"font-size: 15px; font-weight: 700; color: {tok['emerald']}; background: transparent;"
        )
        self.lbl_tri_elapsed.setStyleSheet(
            f"font-size: 16px; font-weight: 700; color: {tok['ink']}; font-family: 'JetBrains Mono','Consolas',monospace; background: transparent;"
        )
        self.lbl_tri_done.setStyleSheet(
            f"font-size: 16px; font-weight: 700; color: {tok['ink']}; font-family: 'JetBrains Mono','Consolas',monospace; background: transparent;"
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
        if hasattr(self, "lbl_tri_status"):
            self.lbl_tri_status.setText(badge)
        if hasattr(self, "lbl_tri_done"):
            self.lbl_tri_done.setText(f"{self._completed_engines} / {max(self._total_engines, self._completed_engines)}")

    def _tick_clock(self) -> None:
        if not self._running:
            return
        elapsed = max(0.0, time.perf_counter() - self._start_ts)
        if hasattr(self, "lbl_tri_elapsed"):
            self.lbl_tri_elapsed.setText(_format_mmss(elapsed))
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
        if hasattr(self, "lbl_tri_elapsed"):
            self.lbl_tri_elapsed.setText("00:00")
        if hasattr(self, "lbl_tri_done"):
            self.lbl_tri_done.setText(f"0 / {self._total_engines}")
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
