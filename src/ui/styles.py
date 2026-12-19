from __future__ import annotations

DARK_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #202020;
    color: #FFFFFF;
    font-family: "Segoe UI Variable", "Segoe UI", "Microsoft JhengHei UI", "Microsoft JhengHei", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #FFFFFF;
    font-family: "Segoe UI Variable", "Segoe UI", "Microsoft JhengHei UI", "Microsoft JhengHei", sans-serif;
}

QFrame#TopBar {
    background-color: #202020;
    border: none;
    border-bottom: 1px solid #323232;
}

QFrame#FooterBar {
    background-color: #242424;
    border: none;
    border-top: 1px solid #323232;
}

QFrame#PanelCard {
    background-color: #2B2B2B;
    border: 1px solid #383838;
    border-radius: 8px;
}

QFrame#PreviewBox {
    background-color: #1F1F1F;
    border: 1px solid #383838;
    border-radius: 6px;
}

QPlainTextEdit#PreviewText {
    background-color: transparent;
    color: #D4D4D4;
    border: none;
    font-family: "Cascadia Mono", "Consolas", "Microsoft JhengHei", monospace;
    font-size: 11px;
}

QFrame#MergeBar {
    background-color: #2B2B2B;
    border: 1px solid #3A3A3A;
    border-radius: 6px;
}

QFrame#WarningBanner {
    background-color: #392E1C;
    border: none;
    border-bottom: 1px solid #594422;
}

QLabel#AppTitle {
    font-size: 15px;
    font-weight: 600;
    color: #FFFFFF;
}

QLabel#AppSubtitle {
    font-size: 11px;
    color: #A0A0A0;
}

QLabel#SectionHeader {
    font-size: 13px;
    font-weight: 600;
    color: #F3F3F3;
}

QLabel#MutedText {
    color: #A0A0A0;
    font-size: 12px;
}

QLabel#HelpText {
    color: #9A9A9A;
    font-size: 11px;
}

QFrame#DropZone {
    background-color: #272727;
    border: 1px dashed #4A4A4A;
    border-radius: 8px;
}

QFrame#DropZone[dragOver="true"] {
    background-color: #253038;
    border: 1px dashed #60CDFF;
}

QPushButton {
    background-color: #323232;
    color: #FFFFFF;
    border: 1px solid #424242;
    border-bottom-color: #3A3A3A;
    border-radius: 4px;
    padding: 5px 12px;
    font-weight: 400;
}

QPushButton:hover {
    background-color: #3B3B3B;
    border-color: #4D4D4D;
}

QPushButton:pressed {
    background-color: #2C2C2C;
    color: #CCCCCC;
}

QPushButton:disabled {
    background-color: #292929;
    color: #6B6B6B;
    border-color: #333333;
}

QPushButton#PrimaryButton {
    background-color: #60CDFF;
    color: #000000;
    border: 1px solid #60CDFF;
    border-radius: 4px;
    font-weight: 600;
    padding: 6px 18px;
}

QPushButton#PrimaryButton:hover {
    background-color: #56BDE8;
    border-color: #56BDE8;
}

QPushButton#PrimaryButton:pressed {
    background-color: #48A8D1;
    border-color: #48A8D1;
}

QPushButton#PrimaryButton:disabled {
    background-color: #3A3A3A;
    color: #777777;
    border-color: #3A3A3A;
}

QPushButton#DangerButton {
    background-color: #C42B1C;
    color: #FFFFFF;
    border: 1px solid #C42B1C;
    border-radius: 4px;
    font-weight: 600;
    padding: 6px 18px;
}

QPushButton#DangerButton:hover {
    background-color: #D13426;
}

QPushButton#MergeActionButton {
    background-color: #353535;
    color: #F3F3F3;
    border: 1px solid #484848;
    border-radius: 4px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 500;
}

QPushButton#MergeActionButton:hover {
    background-color: #404040;
    border-color: #60CDFF;
    color: #FFFFFF;
}

QPushButton#SmallIconButton {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 3px 7px;
    color: #C8C8C8;
    font-size: 12px;
}

QPushButton#SmallIconButton:hover {
    background-color: #3A3A3A;
    color: #FFFFFF;
}

QComboBox, QSpinBox, QLineEdit {
    background-color: #2D2D2D;
    color: #FFFFFF;
    border: 1px solid #454545;
    border-bottom: 1px solid #666666;
    border-radius: 4px;
    padding: 4px 8px;
    min-height: 20px;
}

QComboBox:hover, QSpinBox:hover, QLineEdit:hover {
    background-color: #333333;
    border-color: #555555;
}

QComboBox:focus, QSpinBox:focus, QLineEdit:focus {
    background-color: #1F1F1F;
    border: 1px solid #454545;
    border-bottom: 2px solid #60CDFF;
}

QComboBox::drop-down {
    border: none;
    width: 22px;
}

QComboBox QAbstractItemView {
    background-color: #2C2C2C;
    color: #FFFFFF;
    border: 1px solid #454545;
    border-radius: 4px;
    padding: 2px;
    selection-background-color: #3D3D3D;
    selection-color: #FFFFFF;
}

QListWidget {
    background-color: #252525;
    border: 1px solid #363636;
    border-radius: 8px;
    padding: 6px;
    outline: none;
}

QListWidget::item {
    background-color: transparent;
    border-radius: 6px;
    margin-bottom: 3px;
}

QListWidget::item:selected {
    background-color: transparent;
}

QFrame#QueueCard {
    background-color: #2C2C2C;
    border: 1px solid #363636;
    border-left: 3px solid transparent;
    border-radius: 6px;
}

QFrame#QueueCard:hover {
    background-color: #323232;
}

QFrame#QueueCard[selected="true"] {
    background-color: #333333;
    border: 1px solid #454545;
    border-left: 3px solid #60CDFF;
}

QProgressBar {
    background-color: #383838;
    border: none;
    border-radius: 2px;
    text-align: center;
    height: 4px;
    color: transparent;
    font-size: 9px;
}

QProgressBar::chunk {
    background-color: #60CDFF;
    border-radius: 2px;
}

QSlider::groove:horizontal {
    height: 4px;
    background: #484848;
    border-radius: 2px;
}

QSlider::sub-page:horizontal {
    background: #60CDFF;
    border-radius: 2px;
}

QSlider::handle:horizontal {
    background: #60CDFF;
    border: 3px solid #3D3D3D;
    width: 12px;
    height: 12px;
    margin: -7px 0;
    border-radius: 9px;
}

QSlider::handle:horizontal:hover {
    background: #82D8FF;
}

QCheckBox {
    spacing: 8px;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 3px;
    border: 1px solid #757575;
    background-color: #242424;
}

QCheckBox::indicator:hover {
    border-color: #A0A0A0;
}

QCheckBox::indicator:checked {
    background-color: #60CDFF;
    border-color: #60CDFF;
}

QGroupBox {
    border: 1px solid #3A3A3A;
    border-radius: 6px;
    margin-top: 12px;
    padding-top: 14px;
    font-weight: 600;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 6px;
    color: #E0E0E0;
}

QScrollArea {
    background-color: transparent;
    border: none;
}

QScrollArea > QWidget > QWidget, QWidget#OptionsFormWidget {
    background-color: transparent;
}

QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 2px 0;
}

QScrollBar::handle:vertical {
    background: #555555;
    border-radius: 3px;
    min-height: 28px;
}

QScrollBar::handle:vertical:hover {
    background: #707070;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}

QScrollBar:horizontal {
    background: transparent;
    height: 6px;
}

QScrollBar::handle:horizontal {
    background: #555555;
    border-radius: 3px;
    min-width: 28px;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}

QSplitter::handle {
    background-color: transparent;
    width: 6px;
}

QToolTip {
    background-color: #2C2C2C;
    color: #F3F3F3;
    border: 1px solid #4A4A4A;
    border-radius: 6px;
    padding: 8px 10px;
    font-family: "Segoe UI Variable", "Segoe UI", "Microsoft JhengHei UI", "Microsoft JhengHei", sans-serif;
    font-size: 12px;
}
"""

LIGHT_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #F3F3F3;
    color: #1A1A1A;
    font-family: "Segoe UI Variable", "Segoe UI", "Microsoft JhengHei UI", "Microsoft JhengHei", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #1A1A1A;
    font-family: "Segoe UI Variable", "Segoe UI", "Microsoft JhengHei UI", "Microsoft JhengHei", sans-serif;
}

QFrame#TopBar {
    background-color: #F3F3F3;
    border: none;
    border-bottom: 1px solid #E2E2E2;
}

QFrame#FooterBar {
    background-color: #F9F9F9;
    border: none;
    border-top: 1px solid #E2E2E2;
}

QFrame#PanelCard {
    background-color: #FBFBFB;
    border: 1px solid #E5E5E5;
    border-radius: 8px;
}

QFrame#PreviewBox {
    background-color: #F2F2F2;
    border: 1px solid #E5E5E5;
    border-radius: 6px;
}

QPlainTextEdit#PreviewText {
    background-color: transparent;
    color: #333333;
    border: none;
    font-family: "Cascadia Mono", "Consolas", "Microsoft JhengHei", monospace;
    font-size: 11px;
}

QFrame#MergeBar {
    background-color: #FBFBFB;
    border: 1px solid #E2E2E2;
    border-radius: 6px;
}

QFrame#WarningBanner {
    background-color: #FFF4CE;
    border: none;
    border-bottom: 1px solid #EBD794;
}

QLabel#AppTitle {
    font-size: 15px;
    font-weight: 600;
    color: #1A1A1A;
}

QLabel#AppSubtitle {
    font-size: 11px;
    color: #666666;
}

QLabel#SectionHeader {
    font-size: 13px;
    font-weight: 600;
    color: #1A1A1A;
}

QLabel#MutedText {
    color: #616161;
    font-size: 12px;
}

QLabel#HelpText {
    color: #6E6E6E;
    font-size: 11px;
}

QFrame#DropZone {
    background-color: #FBFBFB;
    border: 1px dashed #C8C8C8;
    border-radius: 8px;
}

QFrame#DropZone[dragOver="true"] {
    background-color: #EEF6FC;
    border: 1px dashed #0067C0;
}

QPushButton {
    background-color: #FFFFFF;
    color: #1A1A1A;
    border: 1px solid #D6D6D6;
    border-bottom-color: #BDBDBD;
    border-radius: 4px;
    padding: 5px 12px;
    font-weight: 400;
}

QPushButton:hover {
    background-color: #F7F7F7;
    border-color: #C7C7C7;
}

QPushButton:pressed {
    background-color: #EFEFEF;
    color: #555555;
}

QPushButton:disabled {
    background-color: #F5F5F5;
    color: #A0A0A0;
    border-color: #E5E5E5;
}

QPushButton#PrimaryButton {
    background-color: #0067C0;
    color: #FFFFFF;
    border: 1px solid #0067C0;
    border-radius: 4px;
    font-weight: 600;
    padding: 6px 18px;
}

QPushButton#PrimaryButton:hover {
    background-color: #1975C5;
    border-color: #1975C5;
}

QPushButton#PrimaryButton:pressed {
    background-color: #005A9E;
    border-color: #005A9E;
}

QPushButton#PrimaryButton:disabled {
    background-color: #C7DDF0;
    color: #FFFFFF;
    border-color: #C7DDF0;
}

QPushButton#DangerButton {
    background-color: #C42B1C;
    color: #FFFFFF;
    border: 1px solid #C42B1C;
    border-radius: 4px;
    font-weight: 600;
    padding: 6px 18px;
}

QPushButton#MergeActionButton {
    background-color: #FFFFFF;
    color: #1A1A1A;
    border: 1px solid #D4D4D4;
    border-radius: 4px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 500;
}

QPushButton#MergeActionButton:hover {
    background-color: #EEF6FC;
    border-color: #0067C0;
    color: #005A9E;
}

QPushButton#SmallIconButton {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 3px 7px;
    color: #555555;
    font-size: 12px;
}

QPushButton#SmallIconButton:hover {
    background-color: #EAEAEA;
    color: #1A1A1A;
}

QComboBox, QSpinBox, QLineEdit {
    background-color: #FFFFFF;
    color: #1A1A1A;
    border: 1px solid #D6D6D6;
    border-bottom: 1px solid #9E9E9E;
    border-radius: 4px;
    padding: 4px 8px;
    min-height: 20px;
}

QComboBox:hover, QSpinBox:hover, QLineEdit:hover {
    background-color: #FAFAFA;
}

QComboBox:focus, QSpinBox:focus, QLineEdit:focus {
    border: 1px solid #D6D6D6;
    border-bottom: 2px solid #0067C0;
}

QComboBox::drop-down {
    border: none;
    width: 22px;
}

QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #1A1A1A;
    border: 1px solid #D6D6D6;
    border-radius: 4px;
    padding: 2px;
    selection-background-color: #EAEAEA;
    selection-color: #1A1A1A;
}

QListWidget {
    background-color: #FBFBFB;
    border: 1px solid #E5E5E5;
    border-radius: 8px;
    padding: 6px;
    outline: none;
}

QListWidget::item {
    background-color: transparent;
    border-radius: 6px;
    margin-bottom: 3px;
}

QListWidget::item:selected {
    background-color: transparent;
}

QFrame#QueueCard {
    background-color: #FFFFFF;
    border: 1px solid #EAEAEA;
    border-left: 3px solid transparent;
    border-radius: 6px;
}

QFrame#QueueCard:hover {
    background-color: #F7F7F7;
}

QFrame#QueueCard[selected="true"] {
    background-color: #F0F6FC;
    border: 1px solid #D2E3F4;
    border-left: 3px solid #0067C0;
}

QProgressBar {
    background-color: #E5E5E5;
    border: none;
    border-radius: 2px;
    text-align: center;
    height: 4px;
    color: transparent;
    font-size: 9px;
}

QProgressBar::chunk {
    background-color: #0067C0;
    border-radius: 2px;
}

QSlider::groove:horizontal {
    height: 4px;
    background: #D0D0D0;
    border-radius: 2px;
}

QSlider::sub-page:horizontal {
    background: #0067C0;
    border-radius: 2px;
}

QSlider::handle:horizontal {
    background: #0067C0;
    border: 3px solid #FFFFFF;
    width: 12px;
    height: 12px;
    margin: -7px 0;
    border-radius: 9px;
}

QCheckBox {
    spacing: 8px;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 3px;
    border: 1px solid #8A8A8A;
    background-color: #FFFFFF;
}

QCheckBox::indicator:checked {
    background-color: #0067C0;
    border-color: #0067C0;
}

QGroupBox {
    border: 1px solid #E0E0E0;
    border-radius: 6px;
    margin-top: 12px;
    padding-top: 14px;
    font-weight: 600;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 6px;
    color: #333333;
}

QScrollArea {
    background-color: transparent;
    border: none;
}

QScrollArea > QWidget > QWidget, QWidget#OptionsFormWidget {
    background-color: transparent;
}

QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 2px 0;
}

QScrollBar::handle:vertical {
    background: #C2C2C2;
    border-radius: 3px;
    min-height: 28px;
}

QScrollBar::handle:vertical:hover {
    background: #9E9E9E;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}

QScrollBar:horizontal {
    background: transparent;
    height: 6px;
}

QScrollBar::handle:horizontal {
    background: #C2C2C2;
    border-radius: 3px;
    min-width: 28px;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}

QSplitter::handle {
    background-color: transparent;
    width: 6px;
}

QToolTip {
    background-color: #FFFFFF;
    color: #1A1A1A;
    border: 1px solid #D4D4D4;
    border-radius: 6px;
    padding: 8px 10px;
    font-family: "Segoe UI Variable", "Segoe UI", "Microsoft JhengHei UI", "Microsoft JhengHei", sans-serif;
    font-size: 12px;
}
"""


def get_stylesheet(theme: str) -> str:
    return LIGHT_STYLESHEET if theme == "light" else DARK_STYLESHEET
