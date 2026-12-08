"""Google Material Design 3 / Google AI Studio inspired QSS stylesheet for Voice Eval Lab.

Design tokens:
  - Canvas:          #FFFFFF
  - Sidebar/Surface: #F8F9FA
  - Hover/Subtle:    #F1F3F4
  - Outline Hairline:#DADCE0
  - Google Blue:     #1A73E8 (hover #1557B0, tonal #E8F0FE / #1967D2)
  - Text Ink:        #202124 (primary), #5F6368 (secondary), #80868B (muted)
"""

APP_QSS = """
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
    padding: 0px 12px;
    font-size: 12px;
    font-weight: 600;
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
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox {
    background-color: #FFFFFF;
    border: 1px solid #DADCE0;
    border-radius: 8px;
    padding: 6px 10px;
    color: #202124;
}

QLineEdit:focus, QTextEdit:focus, QComboBox:focus {
    border: 1.5px solid #1A73E8;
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
    background: #F8F9FA;
    border: 1px solid #DADCE0;
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 11.5px;
    color: #3C4043;
}

QComboBox#PlayerDeviceCombo:hover {
    border-color: #1A73E8;
    background: #FFFFFF;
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

/* ===== Popups, Combo Dropdowns & High-Contrast Tooltips ===== */
QToolTip {
    background-color: #202124;
    color: #FFFFFF;
    border: 1px solid #3C4043;
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 12px;
}

QComboBox QAbstractItemView, QMenu {
    background-color: #FFFFFF;
    color: #202124;
    border: 1px solid #DADCE0;
    border-radius: 6px;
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
