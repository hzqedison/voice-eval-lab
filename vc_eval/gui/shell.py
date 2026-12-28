"""Unified Swiss Acoustic Gallery page shell, studio line icons, and acoustic score seal."""

from __future__ import annotations

from typing import Dict, Optional, Tuple

from PySide6.QtCore import QByteArray, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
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
    """Render a crisp Kettu-style 2x squircle brand emblem with Fox Orange center bar."""
    t_name = "dark" if str(theme or get_current_theme()).strip().lower() == "dark" else "light"
    s = float(size * 2)
    px = QPixmap(size * 2, size * 2)
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing, True)

    bg_col = QColor("#27272A" if t_name == "dark" else "#18181B")
    bd_col = QColor("#3F3F46" if t_name == "dark" else "#18181B")
    p.setPen(QPen(bd_col, 1.4))
    p.setBrush(bg_col)
    p.drawRoundedRect(QRectF(1.5, 1.5, s - 3.0, s - 3.0), s * 0.24, s * 0.24)

    bar_w = max(2.8, s * 0.09)
    p.setPen(QPen(QColor("#FFFFFF"), bar_w, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(s * 0.30, s * 0.37), QPointF(s * 0.30, s * 0.63))
    p.drawLine(QPointF(s * 0.70, s * 0.35), QPointF(s * 0.70, s * 0.65))
    p.setPen(QPen(QColor("#F2581B"), bar_w, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(s * 0.50, s * 0.24), QPointF(s * 0.50, s * 0.76))

    p.end()
    px.setDevicePixelRatio(2.0)
    return px


_ENGINE_LOGO_CANONICAL_KEYS = (
    "distillmos",
    "dnsmos_pro",
    "dnsmos",
    "wavlm_sv",
    "utmos",
    "scoreq",
    "nisqa_tts",
    "nisqa",
    "squim",
    "audiobox",
    "qwen3_asr",
    "speaker",
    "asr",
    "singmos",
    "emotion",
    "redimnet2",
    "aasist3",
    "voicejudge",
    "whisper",
    "speech_bert",
    "authenticity",
    "sing_pitch",
)

_ENGINE_LOGO_ALIASES: Dict[str, str] = {
    "campp": "speaker",
    "prosody": "speaker",
    "campp_sim": "speaker",
    "f0_prosody": "speaker",
    "speaker_sim": "speaker",
    "utmosv2": "utmos",
    "utmos_mos": "utmos",
    "nisqa_v2": "nisqa",
    "nisqa_mos": "nisqa",
    "nisqa_tts_mos": "nisqa_tts",
    "distillmos_mos": "distillmos",
    "dnsmos_ovrl": "dnsmos",
    "dnsmos_sig": "dnsmos",
    "dnsmos_bak": "dnsmos",
    "dnsmos_pro_mos": "dnsmos_pro",
    "scoreq_mos": "scoreq",
    "squim_mos": "squim",
    "squim_pesq": "squim",
    "squim_stoi": "squim",
    "squim_si_sdr": "squim",
    "audiobox_mos": "audiobox",
    "audiobox_ce": "audiobox",
    "audiobox_pc": "audiobox",
    "audiobox_pq": "audiobox",
    "audiobox_cu": "audiobox",
    "singmos_mos": "singmos",
    "singmos_pro": "singmos",
    "aasist3_score": "aasist3",
    "voicejudge_score": "voicejudge",
    "voicejudge_avg5": "voicejudge",
    "authenticity_score": "authenticity",
    "ai_authenticity": "authenticity",
    "qwen3_asr_cer": "qwen3_asr",
    "qwen3_asr_wer": "qwen3_asr",
    "qwen_asr": "qwen3_asr",
    "whisper_wer": "whisper",
    "whisper_cer": "whisper",
    "asr_cer": "asr",
    "funasr": "asr",
    "speech_bert_score": "speech_bert",
    "speechbert": "speech_bert",
    "wavlm": "wavlm_sv",
    "wavlm_sim": "wavlm_sv",
    "redimnet": "redimnet2",
    "redimnet2_sim": "redimnet2",
    "emotion_sim": "emotion",
    "emotion2vec": "emotion",
    "sing_pitch_score": "sing_pitch",
}

_ENGINE_LOGO_PREFIX_ORDER = tuple(sorted(_ENGINE_LOGO_CANONICAL_KEYS, key=len, reverse=True))
_ENGINE_LOGO_PIXMAP_CACHE: Dict[Tuple[str, int, str], QPixmap] = {}
_ENGINE_LOGO_ICON_CACHE: Dict[Tuple[str, int, str], QIcon] = {}


def resolve_engine_logo_key(raw: str) -> str:
    """Normalize any engine key, score column key, or metric alias to one of the 21 emblem keys."""
    k = str(raw or "").strip().lower()
    if not k:
        return "sing_pitch"
    if k in _ENGINE_LOGO_CANONICAL_KEYS:
        return k
    if k in _ENGINE_LOGO_ALIASES:
        return _ENGINE_LOGO_ALIASES[k]
    for cand in _ENGINE_LOGO_PREFIX_ORDER:
        if k.startswith(cand):
            return cand
    if "campp" in k or "prosody" in k:
        return "speaker"
    if "utmos" in k:
        return "utmos"
    if "qwen" in k:
        return "qwen3_asr"
    if "whisper" in k:
        return "whisper"
    if "dnsmos_pro" in k:
        return "dnsmos_pro"
    if "dnsmos" in k:
        return "dnsmos"
    return "sing_pitch"


def _build_engine_logo_svg(norm_key: str, theme_norm: str) -> str:
    """Build SVG Tiny 1.2 markup matching Web Studio renderEngineLogoSvg with explicit theme hex colors."""
    tok = get_theme_tokens(theme_norm)
    is_dark = theme_norm == "dark"

    if norm_key in ("distillmos", "dnsmos", "wavlm_sv"):
        # Microsoft 4-color window tiles
        svg_body = (
            "<rect x='2' y='2' width='9' height='9' rx='1.2' fill='#F25022'/>"
            "<rect x='13' y='2' width='9' height='9' rx='1.2' fill='#7FBA00'/>"
            "<rect x='2' y='13' width='9' height='9' rx='1.2' fill='#00A4EF'/>"
            "<rect x='13' y='13' width='9' height='9' rx='1.2' fill='#FFB900'/>"
        )
    elif norm_key == "utmos":
        # UTokyo / VoiceMOS golden ginkgo-crest emblem
        svg_body = (
            "<circle cx='12' cy='12' r='10.2' fill='#005BAC'/>"
            "<path d='M12 18.5V13.2M12 13.5C8.5 13.2 6.2 10.4 6.6 7.5C8.8 7.5 10.6 8.8 12 11"
            "C13.4 8.8 15.2 7.5 17.4 7.5C17.8 10.4 15.5 13.2 12 13.5Z' "
            "fill='#F5B800' stroke='#F5B800' stroke-width='1.1' stroke-linejoin='round' stroke-linecap='round'/>"
        )
    elif norm_key == "scoreq":
        # Sony / Surrey NeurIPS geometric S-wave mark
        bg_hex = tok["canvas"] if is_dark else "#0F172A"
        svg_body = (
            f"<rect x='2' y='2' width='20' height='20' rx='5' fill='{bg_hex}' stroke='#38BDF8' stroke-width='1.2'/>"
            "<path d='M16.2 7.6C14.7 6.5 10.4 6.4 8.8 7.9C7.4 9.2 8.2 11.2 12 12"
            "C15.8 12.8 16.6 14.8 15.2 16.1C13.6 17.6 9.3 17.5 7.8 16.4' "
            "fill='none' stroke='#38BDF8' stroke-width='2.3' stroke-linecap='round'/>"
        )
    elif norm_key in ("nisqa", "nisqa_tts"):
        # TU Berlin crimson TU architectural monogram
        svg_body = (
            "<rect x='2' y='2' width='20' height='20' rx='4.5' fill='#C50E1F'/>"
            "<path d='M5 7.5h6.5M8.25 7.5v9M13.5 7.5v6.2a2.6 2.6 0 0 0 5.2 0V7.5' "
            "fill='none' stroke='#FFFFFF' stroke-width='2.1' stroke-linecap='round' stroke-linejoin='round'/>"
        )
    elif norm_key == "squim":
        # PyTorch flame emblem
        svg_body = (
            "<path d='M15.8 7.6a6.2 6.2 0 1 1-7.6 0L12 3.6l1.7 1.7-3.4 3.4a3.6 3.6 0 1 0 5.1 5.1"
            " 3.6 3.6 0 0 0 .4-4.7l1.5-1.5Z' fill='#EE4C2C'/>"
            "<circle cx='15.4' cy='5.4' r='1.4' fill='#EE4C2C'/>"
        )
    elif norm_key == "audiobox":
        # Meta infinity loop emblem
        meta_blue = "#3897FF" if is_dark else "#0668E1"
        svg_body = (
            "<path d='M4.2 13.5c0-3.2 2.2-6 4.4-6 1.6 0 2.6 1.2 3.4 2.7.8-1.5 1.8-2.7 3.4-2.7"
            " 2.2 0 4.4 2.8 4.4 6 0 2.3-1.4 3.6-3.2 3.6-1.6 0-2.8-1.2-4.6-4.1"
            "-1.8 2.9-3 4.1-4.6 4.1-1.8 0-3.2-1.3-3.2-3.6Z' "
            f"fill='none' stroke='{meta_blue}' stroke-width='2.2' stroke-linejoin='round'/>"
        )
    elif norm_key == "dnsmos_pro":
        # KTH Royal Institute blue crown/shield emblem
        svg_body = (
            "<path d='M12 2.5L20 5.8v5.8c0 5-3.4 8.6-8 10-4.6-1.4-8-5-8-10V5.8L12 2.5Z' fill='#1954A6'/>"
            "<path d='M7.2 13.5L8.5 8.8l3.5 2.5 3.5-2.5 1.3 4.7H7.2Z' fill='#FFFFFF'/>"
        )
    elif norm_key == "qwen3_asr":
        # Alibaba Qwen violet 6-petal star
        svg_body = (
            "<path d='M12 2.4l2.1 5.1 5.3-1.3-3.3 4.4 4.1 3.6-5.4-.3-1.1 5.3-1.7-5.1"
            "-5.2 1.8 3.2-4.4-4-3.7 5.4.4L12 2.4Z' "
            "fill='#7C3AED' stroke='#A78BFA' stroke-width='0.9' stroke-linejoin='round'/>"
            "<circle cx='12' cy='11.8' r='2.2' fill='#FFFFFF'/>"
        )
    elif norm_key in ("speaker", "asr"):
        # Alibaba DAMO / ModelScope orange-indigo wave cube
        svg_body = (
            "<polygon points='12,2.4 20.5,7.2 12,12 3.5,7.2' fill='#FF6A00'/>"
            "<polygon points='3.5,7.2 12,12 12,21.6 3.5,16.8' fill='#624AFF'/>"
            "<polygon points='20.5,7.2 12,12 12,21.6 20.5,16.8' fill='#8B5CF6'/>"
        )
    elif norm_key in ("singmos", "emotion"):
        # USTC blue academic emblem (note for singmos, wave for emotion)
        inner_mark = (
            "<path d='M10.5 15.2V8.2l5-1.2v6.6' fill='none' stroke='#FFFFFF' stroke-width='1.7' "
            "stroke-linecap='round' stroke-linejoin='round'/>"
            "<circle cx='9.2' cy='15.4' r='1.6' fill='#FFFFFF'/>"
            "<circle cx='14.2' cy='14' r='1.6' fill='#FFFFFF'/>"
            if norm_key == "singmos"
            else "<path d='M5.5 12c1.4-3.2 2.8-3.2 4.2 0s2.8 3.2 4.2 0 2.6-2.5 4.2 0' "
                 "fill='none' stroke='#FFFFFF' stroke-width='1.9' stroke-linecap='round'/>"
        )
        svg_body = f"<circle cx='12' cy='12' r='10' fill='#0052CC'/>{inner_mark}"
    elif norm_key == "redimnet2":
        # PalabraAI / WeSpeaker dual-ring voiceprint emblem
        svg_body = (
            "<circle cx='12' cy='12' r='9.5' fill='none' stroke='#10B981' stroke-width='2.1'/>"
            "<circle cx='12' cy='12' r='5.5' fill='none' stroke='#06B6D4' stroke-width='1.9' stroke-dasharray='3,2'/>"
            "<circle cx='12' cy='12' r='2.2' fill='#10B981'/>"
        )
    elif norm_key == "aasist3":
        # ASVspoof 5 / Lab260 spectral shield emblem
        svg_body = (
            "<path d='M12 2.4L19.6 5.6v5.6c0 4.8-3.2 8.4-7.6 9.8-4.4-1.4-7.6-5-7.6-9.8V5.6L12 2.4Z' fill='#8B5CF6'/>"
            "<path d='M7.5 12h2.2l1.4-3.6 2 7.2 1.4-3.6h2' fill='none' stroke='#F472B6' "
            "stroke-width='1.9' stroke-linecap='round' stroke-linejoin='round'/>"
        )
    elif norm_key == "voicejudge":
        # ASLP-lab / VoiceJudge 5-dimension precision reward balance mark
        svg_body = (
            "<rect x='2' y='2' width='20' height='20' rx='5.5' fill='#312E81' stroke='#818CF8' stroke-width='1.2'/>"
            "<path d='M6 16.5v-4.5M9 16.5v-7.5M12 16.5v-10M15 16.5v-6M18 16.5v-8.5' "
            "stroke='#FBBF24' stroke-width='1.9' stroke-linecap='round'/>"
            "<circle cx='12' cy='5.2' r='1.2' fill='#A5B4FC'/>"
        )
    elif norm_key == "whisper":
        # OpenAI geometric floral knot
        fill_op = "0.22" if is_dark else "0.16"
        svg_body = (
            f"<circle cx='12' cy='12' r='9.6' fill='#10A37F' fill-opacity='{fill_op}' stroke='#10A37F' stroke-width='1.5'/>"
            "<path d='M12 6.5l4.8 2.8v5.4L12 17.5l-4.8-2.8V9.3L12 6.5Z' "
            "fill='none' stroke='#10A37F' stroke-width='1.8' stroke-linejoin='round'/>"
            "<circle cx='12' cy='12' r='2' fill='#10A37F'/>"
        )
    elif norm_key == "speech_bert":
        # CMU Tartan crimson crest
        svg_body = (
            "<rect x='2.5' y='2.5' width='19' height='19' rx='4' fill='#C41230'/>"
            "<path d='M7 3v18M17 3v18M3 7h18M3 17h18' stroke='#FFFFFF' stroke-opacity='0.35' stroke-width='1.3'/>"
            "<path d='M8.5 10.2a3.5 3.5 0 1 1 0 3.6' fill='none' stroke='#FFFFFF' stroke-width='2.1' stroke-linecap='round'/>"
        )
    elif norm_key == "authenticity":
        # MelodyMachine amber waveform mark
        fill_op = "0.22" if is_dark else "0.18"
        svg_body = (
            f"<rect x='2.2' y='2.2' width='19.6' height='19.6' rx='5' fill='#F59E0B' fill-opacity='{fill_op}' stroke='#F59E0B' stroke-width='1.4'/>"
            "<path d='M6 14V10M9.5 16.5v-9M13.5 15V9M17.5 13.5v-3' stroke='#F59E0B' stroke-width='2.1' stroke-linecap='round'/>"
        )
    else:
        # Voice Eval Lab cobalt 3-bar acoustic squircle (sing_pitch & fallback)
        sq_fill = tok["accent_pro"] if is_dark else tok["accent"]
        sq_stroke = tok["accent"] if is_dark else "#4EA1F3"
        svg_body = (
            f"<rect x='2' y='2' width='20' height='20' rx='5.5' fill='{sq_fill}' stroke='{sq_stroke}' stroke-width='1.1'/>"
            "<path d='M7.5 9.2v5.6M12 6.2v11.6M16.5 8.8v6.4' stroke='#FFFFFF' stroke-width='2.1' stroke-linecap='round'/>"
        )

    return f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'>{svg_body}</svg>"


def make_engine_logo_pixmap(engine_key: str, size: int = 20, theme: Optional[str] = None) -> QPixmap:
    """Render a crisp 2x HiDPI institutional/model SVG logo pixmap for the given engine key."""
    norm_key = resolve_engine_logo_key(engine_key)
    px_size = max(12, int(size))
    theme_norm = "dark" if str(theme or get_current_theme()).strip().lower() == "dark" else "light"
    cache_key = (norm_key, px_size, theme_norm)
    cached = _ENGINE_LOGO_PIXMAP_CACHE.get(cache_key)
    if cached is not None and not cached.isNull():
        return cached

    svg_markup = _build_engine_logo_svg(norm_key, theme_norm)
    renderer = QSvgRenderer(QByteArray(svg_markup.encode("utf-8")))
    dim = px_size * 2
    px = QPixmap(dim, dim)
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    renderer.render(p, QRectF(0.0, 0.0, float(dim), float(dim)))
    p.end()
    px.setDevicePixelRatio(2.0)
    _ENGINE_LOGO_PIXMAP_CACHE[cache_key] = px
    return px


def make_engine_logo_icon(engine_key: str, size: int = 18, theme: Optional[str] = None) -> QIcon:
    """Return a cached 2x HiDPI QIcon for the given engine key and theme."""
    norm_key = resolve_engine_logo_key(engine_key)
    px_size = max(12, int(size))
    theme_norm = "dark" if str(theme or get_current_theme()).strip().lower() == "dark" else "light"
    cache_key = (norm_key, px_size, theme_norm)
    cached = _ENGINE_LOGO_ICON_CACHE.get(cache_key)
    if cached is not None and not cached.isNull():
        return cached

    icon = QIcon(make_engine_logo_pixmap(norm_key, size=px_size, theme=theme_norm))
    _ENGINE_LOGO_ICON_CACHE[cache_key] = icon
    return icon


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
        self.lbl_title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        text_col.addWidget(self.lbl_title)

        self.lbl_sub = QLabel(subtitle)
        self.lbl_sub.setObjectName("SubHint")
        self.lbl_sub.setWordWrap(False)
        self.lbl_sub.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_sub.setToolTip(subtitle)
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
        self.lbl_sub.setToolTip(subtitle)
        self.lbl_sub.setVisible(bool(subtitle))

    def add_action(self, widget: QWidget) -> None:
        widget.setSizePolicy(QSizePolicy.Fixed, widget.sizePolicy().verticalPolicy())
        self.actions_lay.addWidget(widget)


class AcousticScoreSeal(QWidget):
    """Precision double-ring acoustic grade seal rendered in Hero KPI header (S / A / B / C)."""

    _GRADE_PALETTE_BY_THEME = {
        "light": {
            "S": ("#15803D", "#ECFDF5", "#BBF7D0"),
            "A": ("#1D4ED8", "#EFF6FF", "#BFDBFE"),
            "B": ("#B45309", "#FFFBEB", "#FDE68A"),
            "C": ("#BE123C", "#FFF1F2", "#FECDD3"),
        },
        "dark": {
            "S": ("#86EFAC", "#12261C", "#24523B"),
            "A": ("#93C5FD", "#172133", "#2C4369"),
            "B": ("#FCD34D", "#292112", "#5C491F"),
            "C": ("#FDA4AF", "#2D161C", "#6B2D3B"),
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
