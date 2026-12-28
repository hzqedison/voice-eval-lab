"""Kettu Workbench (Light Default) & Pure Obsidian Charcoal (Dark) semantic token QSS engine for Voice Eval Lab.

Design tokens ("light" default — Quiet Gray Desk + Floating Rounded White Sheets + Surgical Fox Orange):
  - Desk / Canvas:    #F0F0F2 (light) / #0E0E10 (dark pure charcoal, zero blue tint)
  - Floating Sheet:   #FFFFFF (light) / #161618 (dark)
  - Inset / Track:    #F4F4F5 (light) / #212124 (dark)
  - Raised Thumb:     #FFFFFF (light) / #2A2A2D (dark)
  - Ink:              #1F1F22 (light) / #EDEDEF (dark)
  - Primary CTA:      #18181B + #FFFFFF (light) / #F4F4F5 + #141416 (dark)
  - Fox Orange:       #F2581B (surgical beacon accent only)
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QListView,
    QSlider,
    QStyledItemDelegate,
    QTableWidget,
)


THEME_TOKENS: Dict[str, Dict[str, str]] = {
    "light": {
        "canvas": "#F0F0F2",
        "desk": "#F0F0F2",
        "surface": "#FFFFFF",
        "surface_alt": "#F4F4F5",
        "card": "#FAFAFB",
        "inset": "#F4F4F5",
        "raised": "#FFFFFF",
        "hover_bg": "#EAEAEF",
        "selected_bg": "#E6E6EB",
        "hairline": "#E7E7EB",
        "hairline_strong": "#D4D4D8",
        "ink": "#1F1F22",
        "ink_sub": "#52525B",
        "ink_muted": "#71717A",
        "primary_bg": "#18181B",
        "primary_hover": "#27272A",
        "primary_fg": "#FFFFFF",
        "accent": "#F2581B",
        "accent_end": "#EA4C10",
        "accent_hover": "#D9460F",
        "accent_fg": "#FFFFFF",
        "accent_soft": "#FEF1EB",
        "accent_soft_hover": "#FDE2D5",
        "accent_border": "#F5B79B",
        "accent_disabled": "#D4D4D8",
        "accent_text": "#B93D10",
        "accent_pro": "#18181B",
        "accent_pro_border": "#27272A",
        "accent_guided": "#F2581B",
        "accent_guided_border": "#D9460F",
        "blue": "#1D4ED8",
        "blue_soft": "#EFF6FF",
        "blue_border": "#BFDBFE",
        "chart_bar": "#3B82F6",
        "gold": "#B45309",
        "gold_soft": "#FFFBEB",
        "gold_soft_hover": "#FEF3C7",
        "gold_border": "#FDE68A",
        "emerald": "#15803D",
        "emerald_soft": "#ECFDF5",
        "emerald_soft_hover": "#D1FAE5",
        "emerald_border": "#BBF7D0",
        "crimson": "#BE123C",
        "crimson_soft": "#FFF1F2",
        "crimson_soft_hover": "#FFE4E6",
        "crimson_border": "#FECDD3",
        "tooltip_bg": "#18181B",
        "tooltip_border": "#3F3F46",
        "scroll_handle": "#D4D4D8",
        "scroll_hover": "#A1A1AA",
    },
    "dark": {
        "canvas": "#0E0E10",
        "desk": "#0E0E10",
        "surface": "#161618",
        "surface_alt": "#0E0E10",
        "card": "#1D1D20",
        "inset": "#212124",
        "raised": "#2A2A2D",
        "hover_bg": "#242428",
        "selected_bg": "#27272B",
        "hairline": "#26262A",
        "hairline_strong": "#35353B",
        "ink": "#EDEDEF",
        "ink_sub": "#A1A1AA",
        "ink_muted": "#71717A",
        "primary_bg": "#F4F4F5",
        "primary_hover": "#FFFFFF",
        "primary_fg": "#141416",
        "accent": "#F2581B",
        "accent_end": "#FF6A2B",
        "accent_hover": "#FF6A2B",
        "accent_fg": "#FFFFFF",
        "accent_soft": "#2D1B14",
        "accent_soft_hover": "#3A2218",
        "accent_border": "#7C361A",
        "accent_disabled": "#3F3F46",
        "accent_text": "#F2A27C",
        "accent_pro": "#F4F4F5",
        "accent_pro_border": "#D4D4D8",
        "accent_guided": "#F2581B",
        "accent_guided_border": "#FF6A2B",
        "blue": "#93C5FD",
        "blue_soft": "#172133",
        "blue_border": "#2C4369",
        "chart_bar": "#60A5FA",
        "gold": "#FCD34D",
        "gold_soft": "#292112",
        "gold_soft_hover": "#382D17",
        "gold_border": "#5C491F",
        "emerald": "#86EFAC",
        "emerald_soft": "#12261C",
        "emerald_soft_hover": "#183326",
        "emerald_border": "#24523B",
        "crimson": "#FDA4AF",
        "crimson_soft": "#2D161C",
        "crimson_soft_hover": "#3D1E26",
        "crimson_border": "#6B2D3B",
        "tooltip_bg": "#27272A",
        "tooltip_border": "#3F3F46",
        "scroll_handle": "#323238",
        "scroll_hover": "#4A4A52",
    },
}


_CURRENT_THEME: str = "light"


def get_current_theme() -> str:
    """Return the active GUI theme ('light' | 'dark')."""
    return _CURRENT_THEME


def get_theme_tokens(theme: str = "light") -> Dict[str, str]:
    """Return the semantic color palette dictionary for the requested theme ('light' | 'dark')."""
    key = "dark" if str(theme or "").strip().lower() == "dark" else "light"
    return dict(THEME_TOKENS[key])


def _resolve_asset_url(filename: str) -> str:
    """Resolve an asset file into a forward-slash path safe for Qt QSS url(...)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent.parent))
    return (base / "assets" / filename).resolve().as_posix()


_RAW_APP_QSS_TEMPLATE = """
QWidget {
    background-color: transparent;
    color: {{ink}};
    font-family: "PingFang SC", "SF Pro Text", "Microsoft YaHei UI", "Segoe UI", "Roboto", sans-serif;
    font-size: 13px;
}

QMainWindow, QDialog, QMessageBox {
    background-color: {{canvas}};
    color: {{ink}};
}

QWidget[pageRoot="true"], QStackedWidget#MainStack {
    background-color: transparent;
    color: {{ink}};
}

QFrame#FloatingWorkspaceSheet {
    background-color: {{surface}};
    border: 1px solid {{hairline}};
    border-radius: 14px;
}

/* ===== Top-level Tabs & Clean SubTabs ===== */
QTabWidget::pane {
    border: none;
    border-top: 1px solid {{hairline}};
    background-color: transparent;
}

QTabBar {
    background: transparent;
}

QTabBar::tab {
    background: transparent;
    color: {{ink_sub}};
    padding: 9px 16px;
    margin-right: 4px;
    border: none;
    border-bottom: 2px solid transparent;
    font-weight: 500;
    font-size: 13px;
}

QTabBar::tab:selected {
    color: {{ink}};
    border-bottom: 2px solid {{accent}};
    font-weight: 600;
}

QTabBar::tab:hover:!selected {
    color: {{ink}};
    background: {{inset}};
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
}

/* Sub-tabs inside result area */
QTabWidget#SubTabs::pane {
    border: none;
    border-top: 1px solid {{hairline}};
    background-color: transparent;
}

QTabWidget#SubTabs QTabBar::tab {
    padding: 5px 11px;
    margin-right: 2px;
    font-size: 12.5px;
}

/* ===== Surfaces & Kettu Desk / Floating Sheet Chrome ===== */
QFrame#TopBar {
    background-color: {{canvas}};
    border-bottom: none;
}

QFrame#TopBarDivider {
    background-color: {{hairline_strong}};
    border: none;
}

QPushButton[navTab="true"] {
    background-color: transparent;
    color: {{ink_sub}};
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 0px 4px;
    font-size: 12.5px;
    font-weight: 500;
}

QPushButton[navTab="true"][compactNav="true"] {
    padding: 0px 3px;
    font-size: 11px;
}

QPushButton[navTab="true"]:hover {
    background-color: {{hover_bg}};
    color: {{ink}};
}

QPushButton[navTab="true"]:checked {
    background-color: {{selected_bg}};
    color: {{ink}};
    border: 1px solid {{hairline}};
    font-weight: 600;
}

QPushButton#ThemeToggleBtn {
    background-color: {{surface}};
    color: {{ink_sub}};
    border: 1px solid {{hairline_strong}};
    border-radius: 8px;
    padding: 0px;
}

QPushButton#ThemeToggleBtn:hover {
    background-color: {{hover_bg}};
    color: {{ink}};
    border-color: {{ink_muted}};
}

QFrame#StudioPageHeader {
    background-color: transparent;
    border-bottom: 1px solid {{hairline}};
}

QFrame#Sidebar {
    background-color: {{card}};
    border-right: 1px solid {{hairline}};
    border-top-left-radius: 13px;
    border-bottom-left-radius: 13px;
}

QWidget#SidebarInner, QWidget#AccordionBody {
    background: transparent;
}

QFrame#SidebarFooter {
    background-color: {{card}};
    border-top: 1px solid {{hairline}};
    border-bottom-left-radius: 13px;
}

/* ===== Left App Navigation Sidebar (Frameless Kettu Sidebar) ===== */
QFrame#AppNavSidebar {
    background-color: transparent;
    border-right: none;
}

QPushButton#SideNavBtn {
    background-color: transparent;
    color: {{ink_sub}};
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 6px 10px;
    text-align: left;
    font-size: 13px;
    font-weight: 500;
}

QPushButton#SideNavBtn:hover {
    background-color: {{hover_bg}};
    color: {{ink}};
}

QPushButton#SideNavBtn:checked {
    background-color: {{selected_bg}};
    color: {{ink}};
    border: 1px solid {{hairline}};
    font-weight: 600;
}

QPushButton#SideNavBtn[compact="true"] {
    padding: 0;
    border-radius: 8px;
    text-align: center;
    font-size: 14px;
}

/* Kettu Tactile Dual-Mode Segmented Control */
QFrame#ModeSegWrap {
    background-color: {{inset}};
    border: 1px solid {{hairline}};
    border-radius: 9px;
}

QPushButton#ModeSegBtnPro, QPushButton#ModeSegBtnGuided {
    background-color: transparent;
    color: {{ink_sub}};
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 0 5px;
    font-size: 12px;
    font-weight: 500;
}

QPushButton#ModeSegBtnPro:hover, QPushButton#ModeSegBtnGuided:hover {
    color: {{ink}};
    background-color: {{hover_bg}};
}

QPushButton#ModeSegBtnPro:checked, QPushButton#ModeSegBtnGuided:checked {
    background-color: {{raised}};
    color: {{ink}};
    border: 1px solid {{hairline_strong}};
    font-weight: 600;
}

QLabel#GuidedModeChip {
    background-color: {{inset}};
    color: {{accent_guided}};
    border: 1px solid {{hairline_strong}};
    border-radius: 8px;
    padding: 2px 10px;
    font-size: 11.5px;
    font-weight: 600;
}

QPushButton#SideCollapseBtn {
    background-color: transparent;
    color: {{ink_sub}};
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 500;
}

QPushButton#SideCollapseBtn:hover {
    background-color: {{inset}};
    color: {{ink}};
}

/* ===== Quality Eval 4-Step Pipeline Bar ===== */
QFrame#QualityStepperBar {
    background-color: {{surface}};
    border-bottom: 1px solid {{hairline}};
}

QPushButton#StepPillBtn {
    background-color: {{inset}};
    color: {{ink_sub}};
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 4px 12px;
    font-size: 12.5px;
    font-weight: 600;
}

QPushButton#StepPillBtn:hover {
    background-color: {{hover_bg}};
    color: {{ink}};
}

QPushButton#StepPillBtn[stepState="active"] {
    background-color: {{primary_bg}};
    color: {{primary_fg}};
    border-color: {{primary_bg}};
    border-radius: 10px;
}

QPushButton#StepPillBtn[stepState="done"] {
    background-color: {{emerald_soft}};
    color: {{emerald}};
    border-color: {{emerald_border}};
    border-radius: 14px;
}

QFrame#WorkflowActionBar {
    background-color: {{surface}};
    border-top: 1px solid {{hairline}};
}

/* ===== Cloud Indigo Soft-SaaS Cards & Showcase Components ===== */
QFrame#Card {
    background-color: {{surface}};
    border: 1px solid {{hairline}};
    border-radius: 14px;
}

QFrame#SubtleCard {
    background-color: {{surface}};
    border: 1px solid {{hairline}};
    border-radius: 14px;
}

QFrame#HeroKpiCard, QFrame#KpiBar {
    background-color: {{surface}};
    border-bottom: 1px solid {{hairline}};
}

QFrame#EmptyStageCard {
    background-color: {{surface}};
    border: 1px solid {{hairline}};
    border-radius: 16px;
}

QFrame#TriMetricDeck {
    background-color: {{surface}};
    border: 1px solid {{hairline}};
    border-radius: 16px;
}

QFrame#TriMetricDivider {
    background-color: {{hairline}};
    border: none;
}

QFrame#Hairline {
    background-color: {{hairline}};
    border: none;
    max-height: 1px;
}

QFrame#MergedKpiCard {
    background-color: {{surface}};
    border: 1px solid {{hairline}};
    border-radius: 16px;
}

QFrame#MergedKpiCell {
    background: transparent;
    border: none;
    border-bottom: 2.5px solid transparent;
}

QFrame#MergedKpiCellActive {
    background-color: {{accent_soft}};
    border: none;
    border-bottom: 2.5px solid {{accent}};
    border-top-left-radius: 11px;
    border-bottom-left-radius: 11px;
}

QFrame#ApricotNotice, QLabel#ApricotNotice {
    background-color: {{gold_soft}};
    border: 1px solid {{gold_border}};
    border-radius: 14px;
    color: {{gold}};
    padding: 8px 12px;
}

QFrame#StepListCard {
    background-color: {{surface}};
    border: 1px solid {{hairline}};
    border-radius: 18px;
}

QFrame#StepListRow {
    background-color: {{surface}};
    border-bottom: 1px solid {{hairline}};
}

QLabel#StepBadgeActive {
    background-color: {{primary_bg}};
    color: {{primary_fg}};
    border-radius: 10px;
    font-size: 12px;
    font-weight: 700;
}

QLabel#StepBadgeIdle {
    background-color: {{inset}};
    color: {{ink_muted}};
    border: 1px solid {{hairline}};
    border-radius: 12px;
    font-size: 12px;
    font-weight: 600;
}

QFrame#DialogFootNote {
    background-color: {{surface_alt}};
    border: 1px solid {{hairline}};
    border-radius: 14px;
}

QSplitter::handle {
    background-color: {{hairline}};
}

QSplitter::handle:horizontal {
    width: 1px;
}

QSplitter::handle:vertical {
    height: 1px;
}

/* Ceramic Drop Zones: clean solid hairline at rest, dashed highlight ONLY on active drag */
QFrame#DropZone {
    background-color: {{surface}};
    border: 1px solid {{hairline}};
    border-radius: 14px;
}

QFrame#DropZone[dragActive="true"] {
    background-color: {{accent_soft}};
    border: 1.5px dashed {{accent}};
}

QFrame#SourceCard {
    background-color: {{surface}};
    border: 1px solid {{hairline}};
    border-radius: 14px;
}

QFrame#SourceCard[loaded="true"] {
    background-color: {{accent_soft}};
    border: 1.5px solid {{accent_border}};
    border-radius: 14px;
}

QFrame#SourceCard[dragActive="true"] {
    background-color: {{accent_soft}};
    border: 1.5px dashed {{accent}};
}

QFrame#TargetRefCard {
    background-color: {{surface}};
    border: 1px solid {{hairline}};
    border-radius: 14px;
}

QFrame#TargetRefCard[loaded="true"] {
    background-color: {{emerald_soft}};
    border: 1.5px solid {{emerald_border}};
    border-radius: 14px;
}

QFrame#TargetRefCard[dragActive="true"] {
    background-color: {{accent_soft}};
    border: 1.5px dashed {{accent}};
}

QFrame#PlayerBar {
    background-color: {{surface}};
    border: 1px solid {{hairline_strong}};
    border-radius: 14px;
}

QPushButton#TransportIconBtn {
    background-color: {{surface_alt}};
    color: {{ink}};
    border: 1px solid {{hairline_strong}};
    border-radius: 8px;
    padding: 0px 10px;
    font-size: 12px;
    font-weight: 600;
}

QPushButton#TransportIconBtn:hover {
    background-color: {{hover_bg}};
    color: {{ink}};
    border-color: {{ink_muted}};
}

QPushButton#TransportIconBtn[playing="true"] {
    background-color: {{primary_bg}};
    color: {{primary_fg}};
    border-color: {{primary_bg}};
}

QPushButton#TransportABBtn {
    background-color: {{surface_alt}};
    color: {{ink_sub}};
    border: 1px solid {{hairline_strong}};
    border-radius: 8px;
    padding: 0px 10px;
    font-size: 11.5px;
    font-weight: 600;
    font-family: "JetBrains Mono", "IBM Plex Mono", "Cascadia Mono", "Consolas", monospace;
}

QPushButton#TransportABBtn:hover:!disabled {
    background-color: {{accent_soft}};
    color: {{accent}};
    border-color: {{accent_border}};
}

QPushButton#TransportABBtn[activeAB="B"] {
    background-color: {{gold_soft}};
    color: {{gold}};
    border-color: {{gold_border}};
}

QPushButton#TransportABBtn:disabled {
    color: {{ink_muted}};
    background-color: transparent;
    border-color: {{hairline}};
}

QLabel#TransportTimecode {
    color: {{ink_sub}};
    font-family: "JetBrains Mono", "IBM Plex Mono", "Cascadia Mono", "Consolas", monospace;
    font-size: 11.5px;
    font-weight: 600;
    background: transparent;
}

QLabel#TransportTrackLbl {
    color: {{ink}};
    font-size: 12px;
    font-weight: 600;
    background: transparent;
}

QFrame#AccordionCard {
    background-color: {{surface}};
    border: 1px solid {{hairline}};
    border-radius: 14px;
}

/* ===== Typography ===== */
QLabel {
    background: transparent;
}

QLabel#AppTitle {
    font-size: 15.5px;
    font-weight: 700;
    color: {{ink}};
    letter-spacing: -0.2px;
}

QLabel#PageHeaderTitle {
    font-size: 18px;
    font-weight: 700;
    color: {{ink}};
}

QLabel#SectionTitle {
    font-size: 13px;
    font-weight: 600;
    color: {{ink}};
}

QLabel#SubHint {
    font-size: 12px;
    color: {{ink_sub}};
}

QLabel#KpiTitle {
    font-size: 14px;
    font-weight: 700;
    color: {{ink}};
}

QLabel#KpiScore {
    font-size: 22px;
    font-weight: 700;
    color: {{accent}};
    font-family: "JetBrains Mono", "IBM Plex Mono", "Cascadia Mono", "Consolas", monospace;
}

QLabel#HeroMonoScore {
    font-size: 24px;
    font-weight: 700;
    color: {{ink}};
    font-family: "JetBrains Mono", "IBM Plex Mono", "Cascadia Mono", "Consolas", monospace;
}

QLabel#StatusPillReady {
    background-color: {{emerald_soft}};
    color: {{emerald}};
    border: 1px solid {{emerald_border}};
    border-radius: 8px;
    padding: 0px 5px;
    font-size: 11.5px;
    font-weight: 600;
}

QLabel#StatusPillWarn {
    background-color: {{gold_soft}};
    color: {{gold}};
    border: 1px solid {{gold_border}};
    border-radius: 8px;
    padding: 0px 5px;
    font-size: 11.5px;
    font-weight: 600;
}

QPushButton#WeightPillDefault {
    background-color: {{surface_alt}};
    color: {{ink}};
    border: 1px solid {{hairline_strong}};
    border-radius: 8px;
    padding: 0px 5px;
    font-size: 11.5px;
    font-weight: 600;
}
QPushButton#WeightPillDefault:hover {
    background-color: {{accent_soft}};
    color: {{accent}};
    border-color: {{accent_border}};
}

QPushButton#WeightPillCalibrated {
    background-color: {{emerald_soft}};
    color: {{emerald}};
    border: 1px solid {{emerald_border}};
    border-radius: 8px;
    padding: 0px 5px;
    font-size: 11.5px;
    font-weight: 600;
}
QPushButton#WeightPillCalibrated:hover {
    background-color: {{emerald_soft_hover}};
    border-color: {{emerald_border}};
}

QPushButton#WeightPillCustom {
    background-color: {{gold_soft}};
    color: {{gold}};
    border: 1px solid {{gold_border}};
    border-radius: 8px;
    padding: 0px 5px;
    font-size: 11.5px;
    font-weight: 600;
}
QPushButton#WeightPillCustom:hover {
    background-color: {{gold_soft_hover}};
    border-color: {{gold_border}};
}

QPushButton#WeightPillSinging {
    background-color: {{crimson_soft}};
    color: {{crimson}};
    border: 1px solid {{crimson_border}};
    border-radius: 8px;
    padding: 0px 5px;
    font-size: 11.5px;
    font-weight: 600;
}
QPushButton#WeightPillSinging:hover {
    background-color: {{crimson_soft_hover}};
    border-color: {{crimson_border}};
}

QPushButton#UpdatePill {
    background-color: {{gold_soft}};
    color: {{gold}};
    border: 1px solid {{gold_border}};
    border-radius: 8px;
    padding: 0px 10px;
    font-size: 12px;
    font-weight: 700;
}
QPushButton#UpdatePill:hover {
    background-color: {{gold_soft_hover}};
    border-color: {{gold}};
}

/* ===== Precision 3-Tier Studio Buttons (Primary / Secondary / Ghost) ===== */
QPushButton {
    background-color: {{surface}};
    color: {{ink}};
    border: 1px solid {{hairline_strong}};
    border-radius: 8px;
    padding: 5px 14px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: {{inset}};
    border-color: {{ink_muted}};
}

QPushButton:disabled {
    background-color: {{surface_alt}};
    color: {{ink_muted}};
    border-color: {{hairline}};
}

QPushButton#PrimaryBtn {
    background-color: {{primary_bg}};
    color: {{primary_fg}};
    border: 1px solid {{primary_bg}};
    border-radius: 10px;
    min-height: 34px;
    padding: 0px 18px;
    font-size: 13px;
    font-weight: 600;
}

QPushButton#PrimaryBtn:hover {
    background-color: {{primary_hover}};
    border-color: {{primary_hover}};
}

QPushButton#PrimaryBtn:disabled {
    background-color: {{accent_disabled}};
    border-color: {{accent_disabled}};
    color: {{ink_muted}};
}

QPushButton#TonalBtn {
    background-color: {{blue_soft}};
    color: {{blue}};
    border: 1px solid {{blue_border}};
    border-radius: 8px;
    padding: 5px 14px;
    font-weight: 600;
}

QPushButton#TonalBtn:hover {
    background-color: {{hover_bg}};
    border-color: {{blue}};
}

QPushButton#TonalBtn:disabled {
    background-color: {{surface_alt}};
    border-color: {{hairline}};
    color: {{ink_muted}};
}

QPushButton#SuccessBtn {
    background-color: {{emerald_soft}};
    color: {{emerald}};
    border: 1px solid {{emerald_border}};
    border-radius: 8px;
    padding: 5px 14px;
    font-weight: 600;
}

QPushButton#SuccessBtn:hover {
    background-color: {{emerald_soft_hover}};
    border-color: {{emerald}};
}

QPushButton#SuccessBtn:disabled {
    background-color: {{surface_alt}};
    border-color: {{hairline}};
    color: {{ink_muted}};
}

QPushButton#DangerBtn {
    background-color: {{surface}};
    color: {{crimson}};
    border: 1px solid {{crimson_border}};
    border-radius: 8px;
    padding: 5px 12px;
    font-weight: 500;
}

QPushButton#DangerBtn:hover {
    background-color: {{crimson_soft}};
}

QPushButton#TextBtn {
    background: transparent;
    color: {{accent}};
    border: none;
    border-radius: 8px;
    padding: 5px 10px;
    font-weight: 600;
}

QPushButton#TextBtn:hover {
    background: {{accent_soft}};
}

/* Segmented Pill Toggle */
QFrame#SegmentedWrap {
    background-color: {{inset}};
    border: 1px solid {{hairline}};
    border-radius: 8px;
}

QPushButton#ModeBtn {
    background-color: transparent;
    color: {{ink_sub}};
    border: none;
    border-radius: 6px;
    padding: 0px 10px;
    font-weight: 600;
    font-size: 12.5px;
}

QPushButton#ModeBtn:checked {
    background-color: {{raised}};
    color: {{ink}};
    border: 1px solid {{hairline_strong}};
}

QPushButton#AccordionHeader {
    background: transparent;
    color: {{ink}};
    border: none;
    border-radius: 6px;
    padding: 7px 10px;
    text-align: left;
    font-weight: 600;
    font-size: 12.5px;
}

QPushButton#AccordionHeader:hover {
    background: {{inset}};
}

QPushButton#MiniBtn {
    background-color: {{surface}};
    color: {{ink_sub}};
    border: 1px solid {{hairline_strong}};
    border-radius: 7px;
    padding: 3px 9px;
    font-size: 12px;
    font-weight: 500;
}

QPushButton#MiniBtn:hover {
    background-color: {{inset}};
    color: {{ink}};
}

QPushButton#MiniBtn:checked {
    background-color: {{accent_soft}};
    color: {{accent}};
    border: 1.5px solid {{accent}};
    font-weight: 600;
}

QPushButton#MiniBtn:checked:hover {
    background-color: {{accent_soft_hover}};
}

QPushButton#CellBtn {
    background-color: {{surface}};
    color: {{ink_sub}};
    border: 1px solid {{hairline_strong}};
    border-radius: 6px;
    padding: 0px 4px;
    font-size: 11.5px;
    font-weight: 500;
}

QPushButton#CellBtn:hover {
    background-color: {{accent_soft}};
    color: {{accent}};
    border-color: {{accent_border}};
}

/* ===== Inputs & Combos ===== */
QLineEdit, QTextEdit, QPlainTextEdit {
    background-color: {{surface}};
    border: 1px solid {{hairline_strong}};
    border-radius: 8px;
    padding: 6px 10px;
    color: {{ink}};
}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border: 1.5px solid {{accent}};
}

QComboBox {
    background-color: {{surface}};
    color: {{ink}};
    border: 1px solid {{hairline_strong}};
    border-radius: 8px;
    padding: 5px 28px 5px 11px;
    min-height: 20px;
    font-size: 12.5px;
    font-weight: 500;
}

QComboBox:hover {
    background-color: {{surface_alt}};
    border-color: {{accent_border}};
}

QComboBox:focus, QComboBox:on {
    background-color: {{surface}};
    border: 1px solid {{accent}};
}

QComboBox:disabled {
    background-color: {{inset}};
    color: {{ink_muted}};
    border-color: {{hairline}};
}

QComboBox::drop-down {
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 26px;
    border: none;
    border-left: none;
    background: transparent;
}

QComboBox::down-arrow {
    image: url("__CHEVRON_DOWN__");
    width: 12px;
    height: 12px;
}

QComboBox::down-arrow:hover {
    image: url("__CHEVRON_DOWN_BLUE__");
}

QComboBox::down-arrow:on {
    image: url("__CHEVRON_UP_BLUE__");
}

QComboBox::down-arrow:disabled {
    image: url("__CHEVRON_DOWN_DISABLED__");
}

QComboBox#TopLangCombo {
    background-color: {{surface_alt}};
    color: {{ink_sub}};
    border: 1px solid {{hairline}};
    border-radius: 8px;
    padding: 2px 24px 2px 10px;
    min-height: 20px;
    font-size: 12px;
    font-weight: 500;
}

QComboBox#TopLangCombo:hover {
    background-color: {{accent_soft}};
    border-color: {{accent_border}};
    color: {{accent}};
}

QComboBox#TopLangCombo:focus, QComboBox#TopLangCombo:on {
    background-color: {{surface}};
    border: 1px solid {{accent}};
    color: {{accent}};
}

QComboBox#TopLangCombo::drop-down {
    width: 22px;
}

/* ===== Cloud Indigo Minimal Gridless Tables ===== */
QTableWidget {
    background-color: {{surface}};
    alternate-background-color: {{surface}};
    border: 1px solid {{hairline}};
    border-radius: 14px;
    gridline-color: transparent;
    selection-background-color: {{accent_soft}};
    selection-color: {{ink}};
    outline: 0;
}

QTableWidget[frameless="true"] {
    background-color: transparent;
    border: none;
    border-radius: 0px;
}

QTableWidget::item {
    padding: 6px 8px;
    border-bottom: 1px solid {{hairline}};
}

QTableWidget::item:selected {
    background-color: {{accent_soft}};
    color: {{ink}};
}

QTableWidget::item:selected:!active {
    background-color: {{inset}};
    color: {{ink}};
}

QTableWidget::item:focus {
    outline: none;
}

QHeaderView::section {
    background-color: {{surface_alt}};
    color: {{ink_muted}};
    font-weight: 600;
    font-size: 11.5px;
    padding: 9px 8px;
    border: none;
    border-bottom: 1px solid {{hairline}};
}

/* ===== Slim Progress Bar ===== */
QProgressBar {
    border: none;
    border-radius: 2px;
    background-color: {{inset}};
    min-height: 4px;
    max-height: 4px;
    text-align: center;
    color: transparent;
}

QProgressBar::chunk {
    background-color: {{accent}};
    border-radius: 2px;
}

QProgressBar[done="true"]::chunk {
    background-color: {{emerald}};
}

QCheckBox {
    spacing: 6px;
    color: {{ink}};
    background: transparent;
    font-size: 12.5px;
}

QSlider::groove:horizontal {
    height: 4px;
    background: {{hairline_strong}};
    border-radius: 2px;
}

QSlider::sub-page:horizontal {
    background: {{accent}};
    border-radius: 2px;
}

QSlider::handle:horizontal {
    background: {{accent}};
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}

QScrollArea, QScrollArea > QWidget, QScrollArea > QWidget > QWidget {
    border: none;
    background: transparent;
}

QScrollBar:vertical {
    background: transparent;
    width: 7px;
    margin: 2px;
}

QScrollBar::handle:vertical {
    background: {{scroll_handle}};
    border-radius: 3px;
    min-height: 28px;
}

QScrollBar::handle:vertical:hover {
    background: {{scroll_hover}};
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QScrollBar:horizontal {
    background: transparent;
    height: 6px;
    margin: 1px 2px;
}

QScrollBar::handle:horizontal {
    background: {{scroll_handle}};
    border-radius: 3px;
    min-width: 28px;
}

QScrollBar::handle:horizontal:hover {
    background: {{scroll_hover}};
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}

QPushButton#GuidePillBtn {
    background: {{accent_soft}};
    color: {{accent}};
    border: 1px solid {{accent_border}};
    border-radius: 8px;
    padding: 3px 10px;
    font-size: 11.5px;
    font-weight: 600;
}

QPushButton#GuidePillBtn:hover {
    background: {{accent_soft_hover}};
    border-color: {{accent}};
}

QFrame#GuidePopover {
    background: {{surface}};
    border: 1px solid {{accent_border}};
    border-radius: 10px;
}

QComboBox#PlayerDeviceCombo {
    background-color: {{surface_alt}};
    color: {{ink_sub}};
    border: 1px solid {{hairline}};
    border-radius: 8px;
    padding: 1px 24px 1px 10px;
    min-height: 20px;
    font-size: 11.5px;
    font-weight: 500;
}

QComboBox#PlayerDeviceCombo:hover {
    background-color: {{accent_soft}};
    border-color: {{accent_border}};
    color: {{accent}};
}

QComboBox#PlayerDeviceCombo:focus, QComboBox#PlayerDeviceCombo:on {
    background-color: {{surface}};
    border: 1px solid {{accent}};
    color: {{accent}};
}

QComboBox#PlayerDeviceCombo::drop-down {
    width: 22px;
}

QPushButton#BlindPlayActiveBtn {
    background-color: {{accent}};
    color: #FFFFFF;
    border: 1px solid {{accent_hover}};
    border-radius: 8px;
    font-weight: 700;
}

QPushButton#BlindPlayActiveBtn:hover {
    background: {{accent_hover}};
}

QSplitter#OvSplitter::handle:vertical {
    background-color: {{hairline_strong}};
    height: 3px;
    margin: 2px 190px;
    border-radius: 1px;
}
QSplitter#OvSplitter::handle:vertical:hover {
    background-color: {{accent}};
}

/* ===== Popups, Combo Dropdowns & High-Contrast Tooltips ===== */
QToolTip {
    background-color: {{tooltip_bg}};
    color: #FFFFFF;
    border: 1px solid {{tooltip_border}};
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 12px;
}

QComboBox QAbstractItemView {
    background-color: {{surface}};
    color: {{ink}};
    border: 1px solid {{hairline_strong}};
    border-radius: 10px;
    padding: 5px;
    selection-background-color: {{accent_soft}};
    selection-color: {{accent}};
    outline: 0;
}

QComboBox QAbstractItemView::viewport {
    background-color: {{surface}};
    border-radius: 6px;
}

QComboBox QAbstractItemView::item {
    min-height: 28px;
    padding: 0px 10px;
    border-radius: 6px;
    color: {{ink}};
    background-color: transparent;
}

QComboBox QAbstractItemView::item:hover {
    background-color: {{inset}};
    color: {{ink}};
}

QComboBox QAbstractItemView::item:selected {
    background-color: {{accent_soft}};
    color: {{accent}};
    font-weight: 600;
}

QMenu {
    background-color: {{surface}};
    color: {{ink}};
    border: 1px solid {{hairline_strong}};
    border-radius: 8px;
    padding: 4px;
    selection-background-color: {{accent_soft}};
    selection-color: {{accent}};
    outline: 0;
}

QMenu::item {
    padding: 6px 16px;
    border-radius: 4px;
}

QMenu::item:selected {
    background-color: {{accent_soft}};
    color: {{accent}};
}
"""


def build_app_qss(theme: str = "light") -> str:
    """Build the full stylesheet for the given theme with resolved semantic tokens & SVG URLs."""
    tokens = get_theme_tokens(theme)
    qss = _RAW_APP_QSS_TEMPLATE
    for key, val in tokens.items():
        qss = qss.replace(f"{{{{{key}}}}}", val)
    return (
        qss
        .replace("__CHEVRON_DOWN__", _resolve_asset_url("chevron_down.svg"))
        .replace("__CHEVRON_DOWN_BLUE__", _resolve_asset_url("chevron_down_blue.svg"))
        .replace("__CHEVRON_UP_BLUE__", _resolve_asset_url("chevron_up_blue.svg"))
        .replace("__CHEVRON_DOWN_DISABLED__", _resolve_asset_url("chevron_down_disabled.svg"))
    )


def _build_app_qss() -> str:
    """Backward-compatible wrapper returning default light theme QSS."""
    return build_app_qss("light")


APP_QSS: str = build_app_qss("light")


class _ModernComboItemDelegate(QStyledItemDelegate):
    """Consistent 30px item height so Qt6 QListView layout and QComboBox popup sizing agree to the pixel."""

    def sizeHint(self, option, index) -> QSize:
        sz = super().sizeHint(option, index)
        return QSize(sz.width(), max(30, sz.height()))


def _sync_combo_popup_geometry(combo: QComboBox, view: QAbstractItemView, resize_popup: bool = False) -> int:
    """Fit combo popup width & exact pixel height (eliminating Qt6 QListView dead whitespace tail)."""
    fm = combo.fontMetrics()
    max_text_w = 0
    for i in range(combo.count()):
        txt = combo.itemText(i)
        if txt:
            max_text_w = max(max_text_w, fm.horizontalAdvance(txt))
    target_w = min(max(combo.width(), max_text_w + 44), 440)
    view.setMinimumWidth(target_w)

    if not resize_popup:
        return target_w

    popup = view.window()
    n_total = combo.count()
    if popup is not None and popup is not combo.window() and n_total > 0:
        vis_n = min(n_total, max(1, combo.maxVisibleItems()))
        view.doItemsLayout()
        first_rect = view.visualRect(combo.model().index(0, 0))
        last_rect = view.visualRect(combo.model().index(vis_n - 1, 0))
        sp = view.spacing() if isinstance(view, QListView) else 0
        # NOTE: QAbstractItemView.contentsMargins() already includes frameWidth() + QSS padding
        cm = view.contentsMargins()
        if last_rect.isValid() and first_rect.isValid() and last_rect.bottom() > first_rect.top():
            content_h = (last_rect.bottom() - first_rect.top() + 1) + 2 * sp + cm.top() + cm.bottom()
        elif last_rect.isValid() and last_rect.bottom() > 0:
            content_h = last_rect.bottom() + 1 + sp + cm.top() + cm.bottom()
        else:
            row_h = max(30, view.sizeHintForRow(0))
            content_h = vis_n * row_h + (vis_n + 1) * sp + cm.top() + cm.bottom()
        scr = combo.screen() or QApplication.primaryScreen()
        max_h = int(scr.availableGeometry().height() * 0.65) if scr is not None else 480
        target_h = max(40, min(content_h, max_h))
        view.setMinimumHeight(target_h)
        view.setMaximumHeight(target_h)
        popup.setMinimumHeight(target_h)
        popup.setMaximumHeight(target_h)
        popup.resize(max(target_w, popup.width()), target_h)
        if scr is not None:
            ag = scr.availableGeometry()
            px, py = popup.x(), popup.y()
            if px + popup.width() > ag.right() - 4:
                px = max(ag.left() + 4, ag.right() - 4 - popup.width())
            if py + target_h > ag.bottom() - 4:
                above_y = combo.mapToGlobal(combo.rect().topLeft()).y() - target_h - 2
                if above_y >= ag.top() + 4:
                    py = above_y
            if px != popup.x() or py != popup.y():
                popup.move(px, py)
    return target_w


class _ComboPopupResizeFilter(QObject):
    """Ensure combo popup expands to fit labels and trims out Qt6 empty bottom void."""

    def __init__(self, combo: QComboBox, view: QAbstractItemView) -> None:
        super().__init__(combo)
        self._combo = combo
        self._view = view

    def _sync_if_visible(self) -> None:
        try:
            if self._view is not None and self._view.isVisible():
                _sync_combo_popup_geometry(self._combo, self._view, resize_popup=True)
        except RuntimeError:
            pass

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Show:
            _sync_combo_popup_geometry(self._combo, self._view, resize_popup=True)
            QTimer.singleShot(0, self, self._sync_if_visible)
        return super().eventFilter(obj, event)


def polish_table(table: QTableWidget) -> None:
    """Enforce clean full-row selection instead of jarring single-cell blue blocks."""
    if not isinstance(table, QTableWidget) or table.property("_vc_polished_table"):
        return
    table.setProperty("_vc_polished_table", True)
    if not table.property("_vc_allow_cell_select"):
        table.setSelectionBehavior(QAbstractItemView.SelectRows)


def polish_combobox(combo: QComboBox) -> None:
    """Apply rounded-row delegate, smooth scrolling, and translucent popup styling."""
    if not isinstance(combo, QComboBox) or combo.property("_vc_modern_combo"):
        return
    combo.setProperty("_vc_modern_combo", True)
    combo.setCursor(Qt.PointingHandCursor)
    combo.setMaxVisibleItems(12)

    view = combo.view()
    if view is not None:
        view.setItemDelegate(_ModernComboItemDelegate(view))
        view.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        if isinstance(view, QListView):
            view.setSpacing(2)
            view.setUniformItemSizes(True)
        _sync_combo_popup_geometry(combo, view, resize_popup=False)

        popup = view.window()
        if popup is not None and popup is not combo.window():
            popup.setObjectName("ComboPopupContainer")
            popup.setWindowFlags(popup.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
            popup.setAttribute(Qt.WA_TranslucentBackground, True)
            popup.setStyleSheet("#ComboPopupContainer { background: transparent; border: none; }")
            resize_filter = _ComboPopupResizeFilter(combo, view)
            popup.installEventFilter(resize_filter)
            combo._vc_popup_resize_filter = resize_filter


class ModernComboBoxFilter(QObject):
    """Application-level event filter: polishes QComboBox/QTableWidget & prevents wheel traps."""

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        et = event.type()
        if isinstance(obj, QComboBox):
            if et in (QEvent.Polish, QEvent.Show):
                polish_combobox(obj)
            elif et == QEvent.Wheel:
                view = obj.view()
                if view is None or not view.isVisible():
                    event.ignore()
                    return True
        elif isinstance(obj, QTableWidget):
            if et in (QEvent.Polish, QEvent.Show):
                polish_table(obj)
        elif isinstance(obj, QSlider) and et == QEvent.Wheel:
            if not obj.hasFocus():
                event.ignore()
                return True
        return super().eventFilter(obj, event)


def apply_app_theme(app: QApplication, theme: str = "light", force: bool = False) -> None:
    """Install QSS stylesheet and automatic QComboBox/QTableWidget polishing idempotently."""
    global _CURRENT_THEME
    norm = "dark" if str(theme or "").strip().lower() == "dark" else "light"
    _CURRENT_THEME = norm
    qss = APP_QSS if norm == "light" else build_app_qss(norm)
    if force or getattr(app, "_vc_applied_theme", None) != norm or app.styleSheet() != qss:
        app.setStyleSheet(qss)
        app._vc_applied_theme = norm
    if not getattr(app, "_vc_combo_filter", None):
        flt = ModernComboBoxFilter(app)
        app.installEventFilter(flt)
        app._vc_combo_filter = flt
    for widget in app.allWidgets():
        if isinstance(widget, QComboBox):
            polish_combobox(widget)
        elif isinstance(widget, QTableWidget):
            polish_table(widget)
