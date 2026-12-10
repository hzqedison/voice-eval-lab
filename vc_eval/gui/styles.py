"""Google Material Design 3 / Google AI Studio inspired QSS stylesheet for Voice Eval Lab.

Design tokens:
  - Canvas:          #FFFFFF
  - Sidebar/Surface: #F8F9FA
  - Hover/Subtle:    #F1F3F4
  - Outline Hairline:#DADCE0
  - Google Blue:     #1A73E8 (hover #1557B0, tonal #E8F0FE / #1967D2)
  - Text Ink:        #202124 (primary), #5F6368 (secondary), #80868B (muted)
"""

from __future__ import annotations

import sys
from pathlib import Path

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


def _resolve_asset_url(filename: str) -> str:
    """Resolve an asset file into a forward-slash path safe for Qt QSS url(...)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent.parent))
    return (base / "assets" / filename).resolve().as_posix()


_RAW_APP_QSS = """
QMainWindow, QWidget {
    background-color: #FFFFFF;
    color: #202124;
    font-family: "PingFang SC", "SF Pro Text", "Microsoft YaHei UI", "Segoe UI", "Roboto", sans-serif;
    font-size: 13px;
}

/* ===== Top-level Google Underline Tabs ===== */
QTabWidget::pane {
    border: none;
    border-top: 1px solid #DADCE0;
    background-color: #FFFFFF;
}

QTabBar {
    background: #FFFFFF;
}

QTabBar::tab {
    background: transparent;
    color: #5F6368;
    padding: 10px 18px;
    margin-right: 4px;
    border: none;
    border-bottom: 2px solid transparent;
    font-weight: 500;
    font-size: 13px;
}

QTabBar::tab:selected {
    color: #1A73E8;
    border-bottom: 2.5px solid #1A73E8;
    font-weight: 600;
}

QTabBar::tab:hover:!selected {
    color: #202124;
    background: #F1F3F4;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
}

/* Sub-tabs inside result area (slightly more compact) */
QTabWidget#SubTabs::pane {
    border: none;
    border-top: 1px solid #E8EAED;
    background-color: #FFFFFF;
}

QTabWidget#SubTabs QTabBar::tab {
    padding: 8px 14px;
    font-size: 12.5px;
}

/* ===== Surfaces & Containers ===== */
QFrame#TopBar {
    background-color: #FFFFFF;
    border-bottom: 1px solid #DADCE0;
}

QFrame#Sidebar {
    background-color: #F8F9FA;
    border-right: 1px solid #DADCE0;
}

QWidget#SidebarInner, QWidget#AccordionBody {
    background: transparent;
}

QFrame#SidebarFooter {
    background-color: #F8F9FA;
    border-top: 1px solid #DADCE0;
}

/* ===== Left App Navigation Sidebar ===== */
QFrame#AppNavSidebar {
    background-color: #F8F9FA;
    border-right: 1px solid #DADCE0;
}

QPushButton#SideNavBtn {
    background-color: transparent;
    color: #3C4043;
    border: none;
    border-radius: 10px;
    padding: 9px 12px;
    text-align: left;
    font-size: 13px;
    font-weight: 500;
}

QPushButton#SideNavBtn:hover {
    background-color: #ECEFF1;
    color: #202124;
}

QPushButton#SideNavBtn:checked {
    background-color: #E8F0FE;
    color: #1967D2;
    font-weight: 700;
}

QPushButton#SideNavBtn[compact="true"] {
    padding: 0;
    text-align: center;
    font-size: 16px;
}

QFrame#ModeSegWrap {
    background-color: #EEF2F6;
    border: 1.5px solid #D2E3FC;
    border-radius: 17px;
}

QPushButton#ModeSegBtnPro, QPushButton#ModeSegBtnGuided {
    background-color: transparent;
    color: #5F6368;
    border: 1px solid transparent;
    border-radius: 13px;
    padding: 0 10px;
    font-size: 12.5px;
    font-weight: 600;
}

QPushButton#ModeSegBtnPro:hover {
    color: #1A73E8;
    background-color: rgba(26, 115, 232, 0.08);
}

QPushButton#ModeSegBtnGuided:hover {
    color: #4F46E5;
    background-color: rgba(91, 92, 230, 0.08);
}

QPushButton#ModeSegBtnPro:checked {
    background-color: #1A73E8;
    color: #FFFFFF;
    border: 1px solid #1557B0;
    font-weight: 700;
}

QPushButton#ModeSegBtnGuided:checked {
    background-color: #5B5CE6;
    color: #FFFFFF;
    border: 1px solid #4338CA;
    font-weight: 700;
}

QLabel#GuidedModeChip {
    background-color: #EEF0FF;
    color: #4F46E5;
    border: 1px solid #C7D2FE;
    border-radius: 13px;
    padding: 2px 12px;
    font-size: 12px;
    font-weight: 700;
}

QPushButton#SideCollapseBtn {
    background-color: transparent;
    color: #5F6368;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 500;
}

QPushButton#SideCollapseBtn:hover {
    background-color: #ECEFF1;
    color: #202124;
}

/* ===== Quality Eval 4-Step Pipeline Bar ===== */
QFrame#QualityStepperBar {
    background-color: #FFFFFF;
    border-bottom: 1px solid #E8EAED;
}

QPushButton#StepPillBtn {
    background-color: #F1F3F4;
    color: #5F6368;
    border: 1px solid transparent;
    border-radius: 14px;
    padding: 4px 12px;
    font-size: 12.5px;
    font-weight: 600;
}

QPushButton#StepPillBtn:hover {
    background-color: #E8EAED;
    color: #202124;
}

QPushButton#StepPillBtn[stepState="active"] {
    background-color: #1A73E8;
    color: #FFFFFF;
    border-color: #1A73E8;
}

QPushButton#StepPillBtn[stepState="done"] {
    background-color: #E6F4EA;
    color: #137333;
    border-color: #CEEAD6;
}

QFrame#WorkflowActionBar {
    background-color: #F8F9FA;
    border-top: 1px solid #E8EAED;
}

QFrame#Card {
    background-color: #FFFFFF;
    border: 1px solid #DADCE0;
    border-radius: 10px;
}

QFrame#SubtleCard {
    background-color: #F8F9FA;
    border: 1px solid #E8EAED;
    border-radius: 12px;
}

QSplitter::handle {
    background-color: #E8EAED;
}

QSplitter::handle:horizontal {
    width: 1px;
}

QSplitter::handle:vertical {
    height: 1px;
}

QFrame#KpiBar {
    background-color: #FFFFFF;
    border-bottom: 1px solid #E8EAED;
}

QFrame#DropZone {
    background-color: #FFFFFF;
    border: 1px dashed #BDC1C6;
    border-radius: 10px;
}

QFrame#DropZone[dragActive="true"] {
    background-color: #E8F0FE;
    border: 1.5px dashed #1A73E8;
}

QFrame#SourceCard {
    background-color: #FFFFFF;
    border: 1px dashed #BDC1C6;
    border-radius: 10px;
}

QFrame#SourceCard[loaded="true"] {
    background-color: #FEF7E0;
    border: 1px solid #F9AB00;
}

QFrame#SourceCard[dragActive="true"] {
    background-color: #E8F0FE;
    border: 1.5px dashed #1A73E8;
}

QFrame#TargetRefCard {
    background-color: #FFFFFF;
    border: 1px dashed #BDC1C6;
    border-radius: 10px;
}

QFrame#TargetRefCard[loaded="true"] {
    background-color: #E6F4EA;
    border: 1px solid #34A853;
}

QFrame#TargetRefCard[dragActive="true"] {
    background-color: #E8F0FE;
    border: 1.5px dashed #1A73E8;
}

QFrame#PlayerBar {
    background-color: #F8F9FA;
    border-top: 1px solid #DADCE0;
}

QFrame#AccordionCard {
    background-color: #FFFFFF;
    border: 1px solid #E8EAED;
    border-radius: 8px;
}

/* ===== Typography ===== */
QLabel {
    background: transparent;
}

QLabel#AppTitle {
    font-size: 16px;
    font-weight: 700;
    color: #202124;
}

QLabel#SectionTitle {
    font-size: 13px;
    font-weight: 600;
    color: #202124;
}

QLabel#SubHint {
    font-size: 12px;
    color: #5F6368;
}

QLabel#KpiTitle {
    font-size: 16px;
    font-weight: 700;
    color: #202124;
}

QLabel#KpiScore {
    font-size: 20px;
    font-weight: 700;
    color: #1A73E8;
}

QLabel#StatusPillReady {
    background-color: #E6F4EA;
    color: #137333;
    border-radius: 13px;
    padding: 0px 12px;
    font-size: 12px;
    font-weight: 600;
}

QLabel#StatusPillWarn {
    background-color: #FEF7E0;
    color: #B06000;
    border-radius: 13px;
    padding: 0px 10px;
    font-size: 12px;
    font-weight: 600;
}

QPushButton#WeightPillDefault {
    background-color: #E8F0FE;
    color: #1967D2;
    border: 1px solid #D2E3FC;
    border-radius: 13px;
    padding: 0px 10px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#WeightPillDefault:hover {
    background-color: #D2E3FC;
    border-color: #AECBFA;
}

QPushButton#WeightPillCalibrated {
    background-color: #E6F4EA;
    color: #137333;
    border: 1px solid #CEEAD6;
    border-radius: 13px;
    padding: 0px 10px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#WeightPillCalibrated:hover {
    background-color: #CEEAD6;
    border-color: #A8DAB5;
}

QPushButton#WeightPillCustom {
    background-color: #FEF7E0;
    color: #B06000;
    border: 1px solid #FDE293;
    border-radius: 13px;
    padding: 0px 10px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#WeightPillCustom:hover {
    background-color: #FEEFC3;
    border-color: #FDD663;
}

QPushButton#WeightPillSinging {
    background-color: #FCE8E6;
    color: #C5221F;
    border: 1px solid #FAD2CF;
    border-radius: 13px;
    padding: 0px 10px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#WeightPillSinging:hover {
    background-color: #FAD2CF;
    border-color: #F6AEA9;
}

QPushButton#UpdatePill {
    background-color: #FEF7E0;
    color: #B06000;
    border: 1px solid #FDE293;
    border-radius: 13px;
    padding: 0px 10px;
    font-size: 12px;
    font-weight: 700;
}
QPushButton#UpdatePill:hover {
    background-color: #FEEFC3;
    border-color: #F9AB00;
}

/* ===== Material 3 Buttons ===== */
QPushButton {
    background-color: #FFFFFF;
    color: #3C4043;
    border: 1px solid #DADCE0;
    border-radius: 8px;
    padding: 6px 14px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #F1F3F4;
    border-color: #BDC1C6;
}

QPushButton:disabled {
    background-color: #F1F3F4;
    color: #9AA0A6;
    border-color: #E8EAED;
}

QPushButton#PrimaryBtn {
    background-color: #1A73E8;
    color: #FFFFFF;
    border: 1px solid #1A73E8;
    border-radius: 18px;
    min-height: 36px;
    padding: 0px 20px;
    font-size: 13.5px;
    font-weight: 600;
}

QPushButton#PrimaryBtn:hover {
    background-color: #1557B0;
    border-color: #1557B0;
}

QPushButton#PrimaryBtn:disabled {
    background-color: #AECBFA;
    border-color: #AECBFA;
    color: #FFFFFF;
}

QPushButton#TonalBtn {
    background-color: #E8F0FE;
    color: #1967D2;
    border: 1px solid #E8F0FE;
    border-radius: 8px;
    padding: 6px 14px;
    font-weight: 600;
}

QPushButton#TonalBtn:hover {
    background-color: #D2E3FC;
    border-color: #D2E3FC;
}

QPushButton#TonalBtn:disabled {
    background-color: #F1F3F4;
    border-color: #F1F3F4;
    color: #9AA0A6;
}

QPushButton#SuccessBtn {
    background-color: #E6F4EA;
    color: #137333;
    border: 1px solid #E6F4EA;
    border-radius: 8px;
    padding: 6px 14px;
    font-weight: 600;
}

QPushButton#SuccessBtn:hover {
    background-color: #CEEAD6;
    border-color: #CEEAD6;
}

QPushButton#SuccessBtn:disabled {
    background-color: #F1F3F4;
    border-color: #F1F3F4;
    color: #9AA0A6;
}

QPushButton#DangerBtn {
    background-color: #FFFFFF;
    color: #C5221F;
    border: 1px solid #FAD2CF;
    border-radius: 8px;
    padding: 6px 12px;
    font-weight: 500;
}

QPushButton#DangerBtn:hover {
    background-color: #FCE8E6;
}

QPushButton#TextBtn {
    background: transparent;
    color: #1A73E8;
    border: none;
    border-radius: 8px;
    padding: 5px 10px;
    font-weight: 600;
}

QPushButton#TextBtn:hover {
    background: #E8F0FE;
}

/* Segmented Pill Toggle */
QFrame#SegmentedWrap {
    background-color: #E8EAED;
    border: 1px solid #E8EAED;
    border-radius: 17px;
}

QPushButton#ModeBtn {
    background-color: transparent;
    color: #5F6368;
    border: none;
    border-radius: 14px;
    padding: 0px 10px;
    font-weight: 600;
    font-size: 12.5px;
}

QPushButton#ModeBtn:checked {
    background-color: #FFFFFF;
    color: #1A73E8;
}

QPushButton#AccordionHeader {
    background: transparent;
    color: #3C4043;
    border: none;
    border-radius: 6px;
    padding: 7px 10px;
    text-align: left;
    font-weight: 600;
    font-size: 12.5px;
}

QPushButton#AccordionHeader:hover {
    background: #F1F3F4;
}

QPushButton#MiniBtn {
    background-color: #FFFFFF;
    color: #3C4043;
    border: 1px solid #DADCE0;
    border-radius: 6px;
    padding: 3px 9px;
    font-size: 12px;
    font-weight: 500;
}

QPushButton#MiniBtn:hover {
    background-color: #F1F3F4;
}

QPushButton#MiniBtn:checked {
    background-color: #E8F0FE;
    color: #1967D2;
    border: 1.5px solid #1A73E8;
    font-weight: 600;
}

QPushButton#MiniBtn:checked:hover {
    background-color: #D2E3FC;
}

QPushButton#CellBtn {
    background-color: #FFFFFF;
    color: #3C4043;
    border: 1px solid #DADCE0;
    border-radius: 6px;
    padding: 0px 4px;
    font-size: 11.5px;
    font-weight: 500;
}

QPushButton#CellBtn:hover {
    background-color: #E8F0FE;
    color: #1A73E8;
    border-color: #AECBFA;
}

/* ===== Inputs & Combos ===== */
QLineEdit, QTextEdit, QPlainTextEdit {
    background-color: #FFFFFF;
    border: 1px solid #DADCE0;
    border-radius: 8px;
    padding: 6px 10px;
    color: #202124;
}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border: 1.5px solid #1A73E8;
}

QComboBox {
    background-color: #FFFFFF;
    color: #202124;
    border: 1px solid #DADCE0;
    border-radius: 8px;
    padding: 5px 28px 5px 11px;
    min-height: 20px;
    font-size: 12.5px;
    font-weight: 500;
}

QComboBox:hover {
    background-color: #F8FAFD;
    border-color: #8AB4F8;
}

QComboBox:focus, QComboBox:on {
    background-color: #FFFFFF;
    border: 1px solid #1A73E8;
}

QComboBox:disabled {
    background-color: #F1F3F4;
    color: #9AA0A6;
    border-color: #E8EAED;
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
    background-color: #F8F9FA;
    color: #3C4043;
    border: 1px solid #E0E3E7;
    border-radius: 14px;
    padding: 2px 24px 2px 11px;
    min-height: 20px;
    font-size: 12px;
    font-weight: 500;
}

QComboBox#TopLangCombo:hover {
    background-color: #EEF3FD;
    border-color: #AECBFA;
    color: #1967D2;
}

QComboBox#TopLangCombo:focus, QComboBox#TopLangCombo:on {
    background-color: #FFFFFF;
    border: 1px solid #1A73E8;
    color: #1967D2;
}

QComboBox#TopLangCombo::drop-down {
    width: 22px;
}

/* ===== Clean Borderless-Grid Google Tables ===== */
QTableWidget {
    background-color: #FFFFFF;
    alternate-background-color: #FAFAFA;
    border: 1px solid #E8EAED;
    border-radius: 8px;
    gridline-color: #F1F3F4;
    selection-background-color: #E8F0FE;
    selection-color: #1967D2;
    outline: 0;
}

QTableWidget::item {
    padding: 4px 6px;
}

QTableWidget::item:selected {
    background-color: #E8F0FE;
    color: #1967D2;
}

QTableWidget::item:selected:!active {
    background-color: #F1F3F4;
    color: #202124;
}

QTableWidget::item:focus {
    outline: none;
}

QHeaderView::section {
    background-color: #F8F9FA;
    color: #5F6368;
    font-weight: 600;
    font-size: 12px;
    padding: 7px 6px;
    border: none;
    border-bottom: 1px solid #DADCE0;
}

/* ===== Slim Material Progress Bar ===== */
QProgressBar {
    border: none;
    border-radius: 2px;
    background-color: #E8EAED;
    min-height: 4px;
    max-height: 4px;
    text-align: center;
    color: transparent;
}

QProgressBar::chunk {
    background-color: #1A73E8;
    border-radius: 2px;
}

QCheckBox {
    spacing: 6px;
    color: #3C4043;
    background: transparent;
    font-size: 12.5px;
}

QSlider::groove:horizontal {
    height: 4px;
    background: #DADCE0;
    border-radius: 2px;
}

QSlider::sub-page:horizontal {
    background: #1A73E8;
    border-radius: 2px;
}

QSlider::handle:horizontal {
    background: #1A73E8;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}

QScrollArea {
    border: none;
    background: transparent;
}

QScrollBar:vertical {
    background: transparent;
    width: 7px;
    margin: 2px;
}

QScrollBar::handle:vertical {
    background: #DADCE0;
    border-radius: 3px;
    min-height: 28px;
}

QScrollBar::handle:vertical:hover {
    background: #BDC1C6;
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
    background: #DADCE0;
    border-radius: 3px;
    min-width: 28px;
}

QScrollBar::handle:horizontal:hover {
    background: #BDC1C6;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}

QPushButton#GuidePillBtn {
    background: #E8F0FE;
    color: #1967D2;
    border: 1px solid #C6DAF8;
    border-radius: 12px;
    padding: 3px 10px;
    font-size: 11.5px;
    font-weight: 600;
}

QPushButton#GuidePillBtn:hover {
    background: #D2E3FC;
    border-color: #AECBFA;
    color: #174EA6;
}

QFrame#GuidePopover {
    background: #FFFFFF;
    border: 1px solid #C6DAF8;
    border-radius: 10px;
}

QComboBox#PlayerDeviceCombo {
    background-color: #F8F9FA;
    color: #3C4043;
    border: 1px solid #E0E3E7;
    border-radius: 13px;
    padding: 1px 24px 1px 10px;
    min-height: 20px;
    font-size: 11.5px;
    font-weight: 500;
}

QComboBox#PlayerDeviceCombo:hover {
    background-color: #EEF3FD;
    border-color: #AECBFA;
    color: #1967D2;
}

QComboBox#PlayerDeviceCombo:focus, QComboBox#PlayerDeviceCombo:on {
    background-color: #FFFFFF;
    border: 1px solid #1A73E8;
    color: #1967D2;
}

QComboBox#PlayerDeviceCombo::drop-down {
    width: 22px;
}

QPushButton#BlindPlayActiveBtn {
    background: #1A73E8;
    color: #FFFFFF;
    border: 1px solid #1557B0;
    border-radius: 8px;
    font-weight: 700;
}

QPushButton#BlindPlayActiveBtn:hover {
    background: #1765CC;
}

QSplitter#OvSplitter::handle:vertical {
    background-color: #DADCE0;
    height: 4px;
    margin: 2px 170px;
    border-radius: 2px;
}
QSplitter#OvSplitter::handle:vertical:hover {
    background-color: #1A73E8;
}

/* ===== Popups, Combo Dropdowns & High-Contrast Tooltips ===== */
QToolTip {
    background-color: #202124;
    color: #FFFFFF;
    border: 1px solid #3C4043;
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 12px;
}

QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #202124;
    border: 1px solid #DADCE0;
    border-radius: 10px;
    padding: 5px;
    selection-background-color: #E8F0FE;
    selection-color: #1967D2;
    outline: 0;
}

QComboBox QAbstractItemView::viewport {
    background-color: #FFFFFF;
    border-radius: 6px;
}

QComboBox QAbstractItemView::item {
    min-height: 28px;
    padding: 0px 10px;
    border-radius: 6px;
    color: #202124;
    background-color: transparent;
}

QComboBox QAbstractItemView::item:hover {
    background-color: #F1F3F4;
    color: #202124;
}

QComboBox QAbstractItemView::item:selected {
    background-color: #E8F0FE;
    color: #1967D2;
    font-weight: 600;
}

QMenu {
    background-color: #FFFFFF;
    color: #202124;
    border: 1px solid #DADCE0;
    border-radius: 8px;
    padding: 4px;
    selection-background-color: #E8F0FE;
    selection-color: #1967D2;
    outline: 0;
}

QMenu::item {
    padding: 6px 16px;
    border-radius: 4px;
}

QMenu::item:selected {
    background-color: #E8F0FE;
    color: #1967D2;
}
"""


def _build_app_qss() -> str:
    """Build the full Material 3 stylesheet with resolved chevron SVG asset URLs."""
    return (
        _RAW_APP_QSS
        .replace("__CHEVRON_DOWN__", _resolve_asset_url("chevron_down.svg"))
        .replace("__CHEVRON_DOWN_BLUE__", _resolve_asset_url("chevron_down_blue.svg"))
        .replace("__CHEVRON_UP_BLUE__", _resolve_asset_url("chevron_up_blue.svg"))
        .replace("__CHEVRON_DOWN_DISABLED__", _resolve_asset_url("chevron_down_disabled.svg"))
    )


APP_QSS: str = _build_app_qss()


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

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Show:
            _sync_combo_popup_geometry(self._combo, self._view, resize_popup=True)
            QTimer.singleShot(
                0,
                lambda: _sync_combo_popup_geometry(self._combo, self._view, resize_popup=True)
                if self._view.isVisible()
                else None,
            )
        return super().eventFilter(obj, event)


def polish_table(table: QTableWidget) -> None:
    """Enforce clean full-row Material 3 selection instead of jarring single-cell blue blocks."""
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


def apply_app_theme(app: QApplication) -> None:
    """Install APP_QSS and automatic QComboBox/QTableWidget polishing idempotently on a QApplication."""
    app.setStyleSheet(APP_QSS)
    if not getattr(app, "_vc_combo_filter", None):
        flt = ModernComboBoxFilter(app)
        app.installEventFilter(flt)
        app._vc_combo_filter = flt
    for widget in app.allWidgets():
        if isinstance(widget, QComboBox):
            polish_combobox(widget)
        elif isinstance(widget, QTableWidget):
            polish_table(widget)
