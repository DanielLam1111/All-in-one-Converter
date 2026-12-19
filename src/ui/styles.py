from __future__ import annotations

DARK_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #0F172A;
    color: #F1F5F9;
    font-family: "Segoe UI", "Microsoft JhengHei UI", "Microsoft JhengHei", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #F1F5F9;
    font-family: "Segoe UI", "Microsoft JhengHei UI", "Microsoft JhengHei", sans-serif;
}

QFrame#TopBar, QFrame#FooterBar {
    background-color: #1E293B;
    border: none;
}

QFrame#TopBar {
    border-bottom: 1px solid #334155;
}

QFrame#FooterBar {
    border-top: 1px solid #334155;
}

QFrame#PanelCard {
    background-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 10px;
}

QFrame#PreviewBox {
    background-color: #0F172A;
    border: 1px solid #334155;
    border-radius: 8px;
}

QPlainTextEdit#PreviewText {
    background-color: transparent;
    color: #CBD5E1;
    border: none;
    font-family: "Cascadia Mono", "Consolas", "Microsoft JhengHei", monospace;
    font-size: 11px;
}

QFrame#MergeBar {
    background-color: #172554;
    border: 1px solid #1D4ED8;
    border-radius: 8px;
}

QFrame#WarningBanner {
    background-color: #451A03;
    border: 1px solid #B45309;
    border-radius: 6px;
}

QLabel#AppTitle {
    font-size: 16px;
    font-weight: 700;
    color: #F8FAFC;
}

QLabel#AppSubtitle {
    font-size: 11px;
    color: #94A3B8;
}

QLabel#SectionHeader {
    font-size: 14px;
    font-weight: 600;
    color: #F8FAFC;
}

QLabel#MutedText {
    color: #94A3B8;
    font-size: 12px;
}

QLabel#HelpText {
    color: #94A3B8;
    font-size: 11px;
}

QFrame#DropZone {
    background-color: #1E293B;
    border: 2px dashed #475569;
    border-radius: 14px;
}

QFrame#DropZone[dragOver="true"] {
    background-color: #172554;
    border: 2px dashed #3B82F6;
}

QPushButton {
    background-color: #334155;
    color: #F8FAFC;
    border: 1px solid #475569;
    border-radius: 6px;
    padding: 6px 14px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #475569;
    border-color: #64748B;
}

QPushButton:pressed {
    background-color: #1E293B;
}

QPushButton:disabled {
    background-color: #1E293B;
    color: #64748B;
    border-color: #334155;
}

QPushButton#PrimaryButton {
    background-color: #2563EB;
    color: #FFFFFF;
    border: 1px solid #3B82F6;
    font-weight: 600;
    padding: 8px 20px;
}

QPushButton#PrimaryButton:hover {
    background-color: #3B82F6;
}

QPushButton#PrimaryButton:pressed {
    background-color: #1D4ED8;
}

QPushButton#PrimaryButton:disabled {
    background-color: #1E3A5F;
    color: #94A3B8;
    border-color: #1E3A5F;
}

QPushButton#DangerButton {
    background-color: #DC2626;
    color: #FFFFFF;
    border: 1px solid #EF4444;
    font-weight: 600;
    padding: 8px 20px;
}

QPushButton#DangerButton:hover {
    background-color: #EF4444;
}

QPushButton#MergeActionButton {
    background-color: #1D4ED8;
    color: #FFFFFF;
    border: 1px solid #3B82F6;
    border-radius: 6px;
    padding: 5px 12px;
    font-size: 12px;
    font-weight: 600;
}

QPushButton#MergeActionButton:hover {
    background-color: #2563EB;
}

QPushButton#SmallIconButton {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 3px 6px;
    color: #CBD5E1;
}

QPushButton#SmallIconButton:hover {
    background-color: #334155;
    border-color: #475569;
    color: #FFFFFF;
}

QComboBox, QSpinBox, QLineEdit {
    background-color: #0F172A;
    color: #F8FAFC;
    border: 1px solid #475569;
    border-radius: 6px;
    padding: 5px 8px;
    min-height: 20px;
}

QComboBox:hover, QSpinBox:hover, QLineEdit:hover {
    border-color: #64748B;
}

QComboBox:focus, QSpinBox:focus, QLineEdit:focus {
    border-color: #3B82F6;
}

QComboBox::drop-down {
    border: none;
    width: 22px;
}

QComboBox QAbstractItemView {
    background-color: #1E293B;
    color: #F8FAFC;
    border: 1px solid #475569;
    selection-background-color: #2563EB;
    selection-color: #FFFFFF;
}

QListWidget {
    background-color: #0F172A;
    border: 1px solid #334155;
    border-radius: 10px;
    padding: 6px;
    outline: none;
}

QListWidget::item {
    background-color: transparent;
    border-radius: 8px;
    margin-bottom: 4px;
}

QListWidget::item:selected {
    background-color: #1E3A8A;
}

QFrame#QueueCard {
    background-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 8px;
}

QFrame#QueueCard[selected="true"] {
    background-color: #172554;
    border: 1px solid #3B82F6;
}

QProgressBar {
    background-color: #0F172A;
    border: 1px solid #334155;
    border-radius: 5px;
    text-align: center;
    height: 10px;
    color: #F8FAFC;
    font-size: 10px;
}

QProgressBar::chunk {
    background-color: #3B82F6;
    border-radius: 4px;
}

QSlider::groove:horizontal {
    height: 6px;
    background: #334155;
    border-radius: 3px;
}

QSlider::sub-page:horizontal {
    background: #3B82F6;
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background: #F8FAFC;
    border: 2px solid #3B82F6;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 8px;
}

QCheckBox {
    spacing: 8px;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #64748B;
    background-color: #0F172A;
}

QCheckBox::indicator:checked {
    background-color: #2563EB;
    border-color: #3B82F6;
}

QGroupBox {
    border: 1px solid #334155;
    border-radius: 8px;
    margin-top: 12px;
    padding-top: 14px;
    font-weight: 600;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: #93C5FD;
}

QScrollArea {
    background-color: transparent;
    border: none;
}

QScrollArea > QWidget > QWidget, QWidget#OptionsFormWidget {
    background-color: transparent;
}

QScrollBar:vertical {
    background: #0F172A;
    width: 8px;
    border-radius: 4px;
}

QScrollBar::handle:vertical {
    background: #475569;
    border-radius: 4px;
    min-height: 24px;
}

QScrollBar::handle:vertical:hover {
    background: #64748B;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}

QScrollBar:horizontal {
    background: #0F172A;
    height: 8px;
    border-radius: 4px;
}

QScrollBar::handle:horizontal {
    background: #475569;
    border-radius: 4px;
    min-width: 24px;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}

QSplitter::handle {
    background-color: #1E293B;
    width: 4px;
}
"""

LIGHT_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #F8FAFC;
    color: #0F172A;
    font-family: "Segoe UI", "Microsoft JhengHei UI", "Microsoft JhengHei", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #0F172A;
    font-family: "Segoe UI", "Microsoft JhengHei UI", "Microsoft JhengHei", sans-serif;
}

QFrame#TopBar, QFrame#FooterBar {
    background-color: #FFFFFF;
    border: none;
}

QFrame#TopBar {
    border-bottom: 1px solid #E2E8F0;
}

QFrame#FooterBar {
    border-top: 1px solid #E2E8F0;
}

QFrame#PanelCard {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
}

QFrame#PreviewBox {
    background-color: #F1F5F9;
    border: 1px solid #E2E8F0;
    border-radius: 8px;
}

QPlainTextEdit#PreviewText {
    background-color: transparent;
    color: #334155;
    border: none;
    font-family: "Cascadia Mono", "Consolas", "Microsoft JhengHei", monospace;
    font-size: 11px;
}

QFrame#MergeBar {
    background-color: #EFF6FF;
    border: 1px solid #93C5FD;
    border-radius: 8px;
}

QFrame#WarningBanner {
    background-color: #FEF3C7;
    border: 1px solid #F59E0B;
    border-radius: 6px;
}

QLabel#AppTitle {
    font-size: 16px;
    font-weight: 700;
    color: #0F172A;
}

QLabel#AppSubtitle {
    font-size: 11px;
    color: #64748B;
}

QLabel#SectionHeader {
    font-size: 14px;
    font-weight: 600;
    color: #0F172A;
}

QLabel#MutedText {
    color: #64748B;
    font-size: 12px;
}

QLabel#HelpText {
    color: #64748B;
    font-size: 11px;
}

QFrame#DropZone {
    background-color: #FFFFFF;
    border: 2px dashed #CBD5E1;
    border-radius: 14px;
}

QFrame#DropZone[dragOver="true"] {
    background-color: #EFF6FF;
    border: 2px dashed #2563EB;
}

QPushButton {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 6px 14px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #F1F5F9;
    border-color: #94A3B8;
}

QPushButton:disabled {
    background-color: #F1F5F9;
    color: #94A3B8;
    border-color: #E2E8F0;
}

QPushButton#PrimaryButton {
    background-color: #2563EB;
    color: #FFFFFF;
    border: 1px solid #1D4ED8;
    font-weight: 600;
    padding: 8px 20px;
}

QPushButton#PrimaryButton:hover {
    background-color: #1D4ED8;
}

QPushButton#PrimaryButton:disabled {
    background-color: #93C5FD;
    border-color: #93C5FD;
}

QPushButton#DangerButton {
    background-color: #DC2626;
    color: #FFFFFF;
    border: 1px solid #B91C1C;
    font-weight: 600;
    padding: 8px 20px;
}

QPushButton#MergeActionButton {
    background-color: #2563EB;
    color: #FFFFFF;
    border: 1px solid #1D4ED8;
    border-radius: 6px;
    padding: 5px 12px;
    font-size: 12px;
    font-weight: 600;
}

QPushButton#MergeActionButton:hover {
    background-color: #1D4ED8;
}

QPushButton#SmallIconButton {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 3px 6px;
    color: #475569;
}

QPushButton#SmallIconButton:hover {
    background-color: #E2E8F0;
    color: #0F172A;
}

QComboBox, QSpinBox, QLineEdit {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 5px 8px;
    min-height: 20px;
}

QComboBox:focus, QSpinBox:focus, QLineEdit:focus {
    border-color: #2563EB;
}

QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    selection-background-color: #2563EB;
    selection-color: #FFFFFF;
}

QListWidget {
    background-color: #F1F5F9;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
    padding: 6px;
    outline: none;
}

QListWidget::item {
    background-color: transparent;
    border-radius: 8px;
    margin-bottom: 4px;
}

QFrame#QueueCard {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 8px;
}

QFrame#QueueCard[selected="true"] {
    background-color: #EFF6FF;
    border: 1px solid #2563EB;
}

QProgressBar {
    background-color: #E2E8F0;
    border: none;
    border-radius: 5px;
    text-align: center;
    height: 10px;
    color: #0F172A;
    font-size: 10px;
}

QProgressBar::chunk {
    background-color: #2563EB;
    border-radius: 5px;
}

QSlider::groove:horizontal {
    height: 6px;
    background: #CBD5E1;
    border-radius: 3px;
}

QSlider::sub-page:horizontal {
    background: #2563EB;
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background: #FFFFFF;
    border: 2px solid #2563EB;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 8px;
}

QGroupBox {
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    margin-top: 12px;
    padding-top: 14px;
    font-weight: 600;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: #2563EB;
}

QScrollArea {
    background-color: transparent;
    border: none;
}

QScrollArea > QWidget > QWidget, QWidget#OptionsFormWidget {
    background-color: transparent;
}

QScrollBar:vertical {
    background: #F1F5F9;
    width: 8px;
    border-radius: 4px;
}

QScrollBar::handle:vertical {
    background: #CBD5E1;
    border-radius: 4px;
    min-height: 24px;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}

QScrollBar:horizontal {
    background: #F1F5F9;
    height: 8px;
    border-radius: 4px;
}

QScrollBar::handle:horizontal {
    background: #CBD5E1;
    border-radius: 4px;
    min-width: 24px;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}
"""


def get_stylesheet(theme: str) -> str:
    return LIGHT_STYLESHEET if theme == "light" else DARK_STYLESHEET
