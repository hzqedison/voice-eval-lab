"""Unified Swiss Acoustic Gallery page shell, studio line icons, and acoustic score seal."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .styles import get_current_theme, get_theme_tokens


def make_studio_icon(kind: str, color: str = "#575650", size: int = 14) -> QIcon:
    """Render a crisp 1.5px stroke monochrome vector QIcon (replacing OS color emojis)."""
    px = QPixmap(size * 2, size * 2)
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor(color), 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)

    k = str(kind or "").strip().lower()
    s = float(size * 2)
    if k == "pro":
        # Precision equalizers / sliders (3 crisp vertical faders)
        for x, knob_y in ((s * 0.25, s * 0.34), (s * 0.50, s * 0.66), (s * 0.75, s * 0.42)):
            p.drawLine(QPointF(x, s * 0.16), QPointF(x, s * 0.84))
            p.setBrush(QColor(color))
            p.drawEllipse(QPointF(x, knob_y), s * 0.085, s * 0.085)
            p.setBrush(Qt.NoBrush)
    elif k == "guided":
        # Clean 4-step compass / directional ring
        p.drawEllipse(QRectF(s * 0.14, s * 0.14, s * 0.72, s * 0.72))
        path = QPainterPath()
        path.moveTo(s * 0.62, s * 0.38)
        path.lineTo(s * 0.53, s * 0.53)
        path.lineTo(s * 0.38, s * 0.62)
        path.lineTo(s * 0.47, s * 0.47)
        path.closeSubpath()
        p.drawPath(path)
    elif k == "weights":
        # Precision balance beam (Braun scale)
        p.drawLine(QPointF(s * 0.50, s * 0.20), QPointF(s * 0.50, s * 0.82))
        p.drawLine(QPointF(s * 0.28, s * 0.82), QPointF(s * 0.72, s * 0.82))
        p.drawLine(QPointF(s * 0.16, s * 0.34), QPointF(s * 0.84, s * 0.34))
        p.drawArc(QRectF(s * 0.12, s * 0.34, s * 0.24, s * 0.28), 180 * 16, 180 * 16)
        p.drawArc(QRectF(s * 0.64, s * 0.34, s * 0.24, s * 0.28), 180 * 16, 180 * 16)
    elif k == "waveform":
        # 5 symmetric acoustic bars
        heights = (0.28, 0.56, 0.78, 0.48, 0.32)
        for i, h in enumerate(heights):
            x = s * (0.18 + i * 0.16)
            y1 = s * (0.5 - h * 0.45)
            y2 = s * (0.5 + h * 0.45)
            p.drawLine(QPointF(x, y1), QPointF(x, y2))
    elif k == "history":
        # Precision archive clock / trend arc
        p.drawArc(QRectF(s * 0.18, s * 0.18, s * 0.64, s * 0.64), 35 * 16, 290 * 16)
        p.drawLine(QPointF(s * 0.50, s * 0.30), QPointF(s * 0.50, s * 0.52))
        p.drawLine(QPointF(s * 0.50, s * 0.52), QPointF(s * 0.66, s * 0.60))
    elif k == "models":
        # Modular stacked precision cube / layers
        p.drawRoundedRect(QRectF(s * 0.18, s * 0.18, s * 0.26, s * 0.26), 2.5, 2.5)
        p.drawRoundedRect(QRectF(s * 0.56, s * 0.18, s * 0.26, s * 0.26), 2.5, 2.5)
        p.drawRoundedRect(QRectF(s * 0.18, s * 0.56, s * 0.26, s * 0.26), 2.5, 2.5)
        p.drawRoundedRect(QRectF(s * 0.56, s * 0.56, s * 0.26, s * 0.26), 2.5, 2.5)
    elif k == "mic":
        # Studio condenser capsule
        p.drawRoundedRect(QRectF(s * 0.36, s * 0.14, s * 0.28, s * 0.44), 6.0, 6.0)
        p.drawArc(QRectF(s * 0.26, s * 0.30, s * 0.48, s * 0.38), 180 * 16, 180 * 16)
        p.drawLine(QPointF(s * 0.50, s * 0.68), QPointF(s * 0.50, s * 0.84))
        p.drawLine(QPointF(s * 0.34, s * 0.84), QPointF(s * 0.66, s * 0.84))
    elif k == "sun":
        # Clean minimalist studio sun for switching to light gallery
        p.drawEllipse(QRectF(s * 0.32, s * 0.32, s * 0.36, s * 0.36))
        rays = (
            (0.50, 0.14, 0.50, 0.21),
            (0.50, 0.79, 0.50, 0.86),
            (0.14, 0.50, 0.21, 0.50),
            (0.79, 0.50, 0.86, 0.50),
            (0.24, 0.24, 0.30, 0.30),
            (0.70, 0.70, 0.76, 0.76),
            (0.76, 0.24, 0.70, 0.30),
            (0.30, 0.70, 0.24, 0.76),
        )
        for x1, y1, x2, y2 in rays:
            p.drawLine(QPointF(s * x1, s * y1), QPointF(s * x2, s * y2))
    elif k == "moon":
        # Precision crescent for switching to obsidian dark
        path = QPainterPath()
        path.addEllipse(QRectF(s * 0.20, s * 0.18, s * 0.62, s * 0.62))
        cut = QPainterPath()
        cut.addEllipse(QRectF(s * 0.38, s * 0.12, s * 0.56, s * 0.56))
        crescent = path.subtracted(cut)
        p.drawPath(crescent)
    elif k == "play":
        tri = QPainterPath()
        tri.moveTo(s * 0.30, s * 0.22)
        tri.lineTo(s * 0.78, s * 0.50)
        tri.lineTo(s * 0.30, s * 0.78)
        tri.closeSubpath()
        p.setBrush(QColor(color))
        p.drawPath(tri)
        p.setBrush(Qt.NoBrush)
    elif k == "pause":
        p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(s * 0.28, s * 0.24, s * 0.16, s * 0.52), 2.0, 2.0)
        p.drawRoundedRect(QRectF(s * 0.56, s * 0.24, s * 0.16, s * 0.52), 2.0, 2.0)
        p.setBrush(Qt.NoBrush)
    elif k == "stop":
        p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(s * 0.26, s * 0.26, s * 0.48, s * 0.48), 3.0, 3.0)
        p.setBrush(Qt.NoBrush)
    elif k == "ab":
        # Bidirectional precision swap arrows
        p.drawLine(QPointF(s * 0.20, s * 0.35), QPointF(s * 0.80, s * 0.35))
        p.drawLine(QPointF(s * 0.65, s * 0.22), QPointF(s * 0.80, s * 0.35))
        p.drawLine(QPointF(s * 0.65, s * 0.48), QPointF(s * 0.80, s * 0.35))
        p.drawLine(QPointF(s * 0.80, s * 0.65), QPointF(s * 0.20, s * 0.65))
        p.drawLine(QPointF(s * 0.35, s * 0.52), QPointF(s * 0.20, s * 0.65))
        p.drawLine(QPointF(s * 0.35, s * 0.78), QPointF(s * 0.20, s * 0.65))
    elif k == "certificate":
        p.drawRoundedRect(QRectF(s * 0.18, s * 0.16, s * 0.64, s * 0.68), 4.0, 4.0)
        p.drawLine(QPointF(s * 0.30, s * 0.36), QPointF(s * 0.70, s * 0.36))
        p.drawLine(QPointF(s * 0.30, s * 0.52), QPointF(s * 0.54, s * 0.52))
        p.drawEllipse(QRectF(s * 0.56, s * 0.54, s * 0.18, s * 0.18))
    elif k == "brand":
        # Rounded emblem with symmetric 3 acoustic bars
        p.drawRoundedRect(QRectF(s * 0.12, s * 0.12, s * 0.76, s * 0.76), s * 0.20, s * 0.20)
        p.drawLine(QPointF(s * 0.32, s * 0.38), QPointF(s * 0.32, s * 0.62))
        p.drawLine(QPointF(s * 0.50, s * 0.26), QPointF(s * 0.50, s * 0.74))
        p.drawLine(QPointF(s * 0.68, s * 0.40), QPointF(s * 0.68, s * 0.60))
    else:
        # Clean calibration reticle
        p.drawEllipse(QRectF(s * 0.20, s * 0.20, s * 0.60, s * 0.60))
        p.drawEllipse(QRectF(s * 0.42, s * 0.42, s * 0.16, s * 0.16))

    p.end()
    px.setDevicePixelRatio(2.0)
    return QIcon(px)


def make_brand_badge_pixmap(size: int = 24, theme: Optional[str] = None) -> QPixmap:
    """Render a high-DPI 2x squircle brand emblem with symmetric studio waveform bars."""
    t_name = theme or get_current_theme()
    tok = get_theme_tokens(t_name)
    s = float(size * 2)
    px = QPixmap(size * 2, size * 2)
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing, True)

    grad = QLinearGradient(0.0, 0.0, s, s)
    grad.setColorAt(0.0, QColor(tok["accent"]))
    grad.setColorAt(1.0, QColor(tok["accent_pro"]))
    p.setPen(QPen(QColor(tok["accent_border"]), 1.5))
    p.setBrush(grad)
    p.drawRoundedRect(QRectF(1.5, 1.5, s - 3.0, s - 3.0), s * 0.24, s * 0.24)

    bar_pen = QPen(QColor("#FFFFFF"), max(2.8, s * 0.085), Qt.SolidLine, Qt.RoundCap)
    p.setPen(bar_pen)
    bars = ((0.30, 0.37, 0.63), (0.50, 0.24, 0.76), (0.70, 0.35, 0.65))
    for bx, by1, by2 in bars:
        p.drawLine(QPointF(s * bx, s * by1), QPointF(s * bx, s * by2))

    p.end()
    px.setDevicePixelRatio(2.0)
    return px


class StudioPageHeader(QFrame):
    """Consistent 54px studio page header shared across Batch, Blind, History, Models & Wizard."""

    def __init__(self, title: str, subtitle: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("StudioPageHeader")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)

        root = QHBoxLayout(self)
        root.setContentsMargins(20, 10, 20, 10)
        root.setSpacing(12)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)

        self.lbl_title = QLabel(title)
        self.lbl_title.setObjectName("PageHeaderTitle")
        self.lbl_title.setWordWrap(False)
        text_col.addWidget(self.lbl_title)

        self.lbl_sub = QLabel(subtitle)
        self.lbl_sub.setObjectName("SubHint")
        self.lbl_sub.setWordWrap(False)
        self.lbl_sub.setVisible(bool(subtitle))
        text_col.addWidget(self.lbl_sub)

        root.addLayout(text_col, 1)

        self.actions_lay = QHBoxLayout()
        self.actions_lay.setContentsMargins(0, 0, 0, 0)
        self.actions_lay.setSpacing(8)
        root.addLayout(self.actions_lay)

    def set_title_and_subtitle(self, title: str, subtitle: str = "") -> None:
        self.lbl_title.setText(title)
        self.lbl_sub.setText(subtitle)
        self.lbl_sub.setVisible(bool(subtitle))

    def add_action(self, widget: QWidget) -> None:
        self.actions_lay.addWidget(widget)


class AcousticScoreSeal(QWidget):
    """Precision double-ring acoustic grade seal rendered in Hero KPI header (S / A / B / C)."""

    _GRADE_PALETTE_BY_THEME = {
        "light": {
            "S": ("#1E6F50", "#ECF6F1", "#BFE0CF"),
            "A": ("#25578A", "#EBF2F8", "#BDD2E6"),
            "B": ("#B47B1B", "#FAF6EB", "#E5D3A3"),
            "C": ("#B53838", "#FBF0F0", "#E7C2C2"),
        },
        "dark": {
            "S": ("#34D399", "#122B22", "#255745"),
            "A": ("#4EA1F3", "#19283B", "#2E4C70"),
            "B": ("#EAB308", "#2A2414", "#5C4B1D"),
            "C": ("#F87171", "#2E1719", "#662C30"),
        },
    }

    def __init__(self, parent: Optional[QWidget] = None, size: int = 48) -> None:
        super().__init__(parent)
        self._grade: str = ""
        self._theme: Optional[str] = None
        self._dim: int = max(36, int(size))
        self.setFixedSize(QSize(self._dim, self._dim))

    def set_theme(self, theme: str) -> None:
        self._theme = "dark" if str(theme or "").strip().lower() == "dark" else "light"
        self.update()

    def set_grade(self, grade: str) -> None:
        g = str(grade or "").strip().upper()[:1]
        if g not in ("S", "A", "B", "C"):
            g = ""
        if g != self._grade:
            self._grade = g
            self.update()

    @property
    def grade(self) -> str:
        return self._grade

    def paintEvent(self, _event) -> None:
        if not self._grade:
            return
        t_key = self._theme or get_current_theme()
        pal = self._GRADE_PALETTE_BY_THEME.get(t_key, self._GRADE_PALETTE_BY_THEME["light"])
        fg, bg, ring = pal[self._grade]
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w = float(self.width())
        h = float(self.height())
        side = min(w, h)
        cx, cy = w * 0.5, h * 0.5

        # Soft ceramic seal fill
        r_outer = side * 0.45
        p.setPen(QPen(QColor(ring), 1.4, Qt.SolidLine))
        p.setBrush(QColor(bg))
        p.drawEllipse(QPointF(cx, cy), r_outer, r_outer)

        # Precision hairline calibration ring inside
        r_inner = side * 0.36
        dash_pen = QPen(QColor(fg), 1.0, Qt.DashLine)
        dash_pen.setDashPattern([2.0, 2.5])
        p.setPen(dash_pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(cx, cy), r_inner, r_inner)

        # Grade glyph
        font = QFont("JetBrains Mono", max(12, int(side * 0.36)))
        font.setStyleHint(QFont.Monospace)
        font.setWeight(QFont.Bold)
        p.setFont(font)
        p.setPen(QColor(fg))
        p.drawText(QRectF(0.0, 0.5, w, h), Qt.AlignCenter, self._grade)
        p.end()
