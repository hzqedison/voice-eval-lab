"""Clean modern light-theme QSS stylesheet for vc-eval desktop workstation."""

APP_QSS = """
QMainWindow, QWidget {
    background-color: #F4F6FA;
    color: #1E293B;
    font-family: "Microsoft YaHei UI", "PingFang SC", "Segoe UI", sans-serif;
    font-size: 13px;
}

QTabWidget::pane {
    border: 1px solid #E2E8F0;
    border-radius: 10px;
    background-color: #F4F6FA;
    top: -1px;
}

QTabBar::tab {
    background: #E2E8F0;
    color: #475569;
    padding: 10px 22px;
    margin-right: 6px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-weight: 600;
    font-size: 13px;
}

QTabBar::tab:selected {
    background: #FFFFFF;
    color: #1D4ED8;
    border: 1px solid #E2E8F0;
    border-bottom: 2px solid #2563EB;
}

QTabBar::tab:hover:!selected {
    background: #CBD5E1;
}

QFrame#Card {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
}

QFrame#SummaryCard {
    background-color: #EFF6FF;
    border: 1px solid #BFDBFE;
    border-radius: 10px;
}

QFrame#DropZone {
    background-color: #F8FAFC;
    border: 2px dashed #94A3B8;
    border-radius: 10px;
}

QFrame#DropZone[dragActive="true"] {
    background-color: #EFF6FF;
    border: 2px dashed #2563EB;
}

QFrame#SourceCard {
    background-color: #FEFCE8;
    border: 2px dashed #EAB308;
    border-radius: 10px;
}

QFrame#SourceCard[dragActive="true"] {
    background-color: #FEF9C3;
    border: 2px dashed #CA8A04;
}

QLabel#SectionTitle {
    font-size: 14px;
    font-weight: 700;
    color: #0F172A;
    background: transparent;
}

QLabel#SubHint {
    font-size: 12px;
    color: #64748B;
    background: transparent;
}

QLabel#Headline {
    font-size: 16px;
    font-weight: 700;
    color: #1E3A8A;
    background: transparent;
}

QPushButton {
    background-color: #FFFFFF;
    color: #334155;
    border: 1px solid #CBD5E1;
    border-radius: 7px;
    padding: 6px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #F1F5F9;
    border-color: #94A3B8;
}

QPushButton:disabled {
    background-color: #E2E8F0;
    color: #94A3B8;
    border-color: #CBD5E1;
}

QPushButton#PrimaryBtn {
    background-color: #2563EB;
    color: #FFFFFF;
    border: none;
    padding: 10px 18px;
    font-size: 14px;
    font-weight: 700;
    border-radius: 8px;
}

QPushButton#PrimaryBtn:hover {
    background-color: #1D4ED8;
}

QPushButton#PrimaryBtn:disabled {
    background-color: #93C5FD;
}

QPushButton#SuccessBtn {
    background-color: #059669;
    color: #FFFFFF;
    border: none;
    padding: 8px 16px;
    font-weight: 700;
    border-radius: 8px;
}

QPushButton#SuccessBtn:hover {
    background-color: #047857;
}

QPushButton#DangerBtn {
    background-color: #FEF2F2;
    color: #DC2626;
    border: 1px solid #FECACA;
}

QPushButton#DangerBtn:hover {
    background-color: #FEE2E2;
}

QPushButton#ModeBtn {
    background-color: #F1F5F9;
    color: #475569;
    border: 1px solid #CBD5E1;
    padding: 8px 12px;
    border-radius: 7px;
    font-weight: 600;
}

QPushButton#ModeBtn:checked {
    background-color: #2563EB;
    color: #FFFFFF;
    border-color: #2563EB;
}

QPushButton#MiniBtn {
    padding: 3px 8px;
    font-size: 12px;
    border-radius: 5px;
}

QLineEdit, QTextEdit, QPlainTextEdit {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 6px 8px;
    color: #0F172A;
}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border-color: #2563EB;
}

QTableWidget {
    background-color: #FFFFFF;
    alternate-background-color: #F8FAFC;
    border: 1px solid #E2E8F0;
    border-radius: 8px;
    gridline-color: #E2E8F0;
    selection-background-color: #DBEAFE;
    selection-color: #1E3A8A;
}

QHeaderView::section {
    background-color: #F1F5F9;
    color: #334155;
    font-weight: 700;
    padding: 7px 8px;
    border: none;
    border-bottom: 1px solid #CBD5E1;
    border-right: 1px solid #E2E8F0;
}

QProgressBar {
    border: 1px solid #CBD5E1;
    border-radius: 7px;
    background-color: #E2E8F0;
    text-align: center;
    height: 20px;
    font-weight: 600;
    color: #0F172A;
}

QProgressBar::chunk {
    background-color: #2563EB;
    border-radius: 6px;
}

QCheckBox {
    spacing: 6px;
    background: transparent;
}

QSlider::groove:horizontal {
    height: 6px;
    background: #CBD5E1;
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background: #2563EB;
    width: 16px;
    height: 16px;
    margin: -5px 0;
    border-radius: 8px;
}

QScrollArea {
    border: none;
    background: transparent;
}
"""
