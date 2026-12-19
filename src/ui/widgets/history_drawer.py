from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QMimeData, Qt, QUrl, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from i18n.translator import tr

IMAGE_CLIPBOARD_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}


def format_size_bytes(size_bytes: int) -> str:
    size = float(max(0, size_bytes))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(size)} {unit}"
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size_bytes} B"


def format_size_delta(before_bytes: int, after_bytes: int) -> tuple[str, bool]:
    """Return (formatted_delta_str, is_smaller)."""
    before_str = format_size_bytes(before_bytes)
    after_str = format_size_bytes(after_bytes)
    if before_bytes > 0:
        pct = int(round((after_bytes - before_bytes) / before_bytes * 100.0))
        sign = "+" if pct > 0 else ""
        return f"{before_str} → {after_str} ({sign}{pct}%)", pct <= 0
    return f"{before_str} → {after_str}", True


def copy_file_to_clipboard(path: Path) -> bool:
    """Copy a file to the Windows clipboard (both file URL and QImage if it's an image)."""
    if not path.is_file():
        return False
    clipboard = QApplication.clipboard()
    if clipboard is None:
        return False
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(path.resolve()))])
    if path.suffix.lower() in IMAGE_CLIPBOARD_EXTS:
        img = QImage(str(path))
        if not img.isNull():
            mime.setImageData(img)
    clipboard.setMimeData(mime)
    return True


@dataclass
class HistoryEntry:
    source_name: str
    source_size: int
    output_path: Path
    output_size: int
    source_format: str
    target_format: str


class _HistoryRowWidget(QFrame):
    copy_clicked = Signal(Path)
    open_clicked = Signal(Path)

    def __init__(self, entry: HistoryEntry, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("QueueCard")
        self.entry = entry

        row = QHBoxLayout(self)
        row.setContentsMargins(10, 6, 10, 6)
        row.setSpacing(8)

        info_col = QVBoxLayout()
        info_col.setSpacing(2)

        name_lbl = QLabel(entry.output_path.name)
        name_lbl.setStyleSheet("font-weight: 600; font-size: 12px; background: transparent;")
        name_lbl.setToolTip(str(entry.output_path))
        name_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        delta_text, is_smaller = format_size_delta(entry.source_size, entry.output_size)
        color = "#10B981" if is_smaller else "#F59E0B"
        meta_lbl = QLabel(
            f"{entry.source_format.upper()} → {entry.target_format.upper()} • {delta_text}"
        )
        meta_lbl.setStyleSheet(f"color: {color}; font-size: 11px; font-weight: 500; background: transparent;")
        meta_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        info_col.addWidget(name_lbl)
        info_col.addWidget(meta_lbl)
        row.addLayout(info_col, stretch=1)

        self.copy_btn = QPushButton()
        self.copy_btn.setObjectName("SmallIconButton")
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.clicked.connect(lambda: self.copy_clicked.emit(self.entry.output_path))

        self.open_btn = QPushButton("📂")
        self.open_btn.setObjectName("SmallIconButton")
        self.open_btn.setFixedWidth(30)
        self.open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_btn.clicked.connect(lambda: self.open_clicked.emit(self.entry.output_path))

        row.addWidget(self.copy_btn)
        row.addWidget(self.open_btn)
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        self.copy_btn.setText(f"📋 {tr('history.copy_file')}")
        self.open_btn.setToolTip(tr("history.open_folder"))


class HistoryDrawerWidget(QFrame):
    copy_file_requested = Signal(Path)
    open_folder_requested = Signal(Path)
    close_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("PanelCard")
        self._entries: list[HistoryEntry] = []
        self._row_widgets: list[_HistoryRowWidget] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        header_row = QHBoxLayout()
        self.title_lbl = QLabel()
        self.title_lbl.setObjectName("SectionHeader")
        header_row.addWidget(self.title_lbl)
        header_row.addStretch()

        self.clear_btn = QPushButton()
        self.clear_btn.setObjectName("SmallIconButton")
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.clicked.connect(self.clear_entries)
        header_row.addWidget(self.clear_btn)

        close_btn = QPushButton("✕")
        close_btn.setObjectName("SmallIconButton")
        close_btn.setFixedWidth(26)
        close_btn.clicked.connect(self.close_requested.emit)
        header_row.addWidget(close_btn)
        layout.addLayout(header_row)

        self.empty_lbl = QLabel()
        self.empty_lbl.setObjectName("MutedText")
        self.empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.empty_lbl)

        self.list_widget = QListWidget()
        self.list_widget.setSpacing(3)
        self.list_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list_widget.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list_widget.setMaximumHeight(165)
        self.list_widget.setVisible(False)
        layout.addWidget(self.list_widget)

        self.retranslate_ui()

    @property
    def count(self) -> int:
        return len(self._entries)

    def add_entry(self, entry: HistoryEntry) -> None:
        self._entries.insert(0, entry)
        if len(self._entries) > 50:
            self._entries.pop()
            self.list_widget.takeItem(self.list_widget.count() - 1)
            self._row_widgets.pop()

        row_w = _HistoryRowWidget(entry)
        row_w.copy_clicked.connect(self.copy_file_requested.emit)
        row_w.open_clicked.connect(self.open_folder_requested.emit)

        item = QListWidgetItem()
        item.setSizeHint(row_w.sizeHint())
        self.list_widget.insertItem(0, item)
        self.list_widget.setItemWidget(item, row_w)
        self._row_widgets.insert(0, row_w)
        self._refresh_visibility()

    def clear_entries(self) -> None:
        self._entries.clear()
        self._row_widgets.clear()
        self.list_widget.clear()
        self._refresh_visibility()

    def _refresh_visibility(self) -> None:
        has_items = len(self._entries) > 0
        self.empty_lbl.setVisible(not has_items)
        self.list_widget.setVisible(has_items)
        self.clear_btn.setEnabled(has_items)
        self.title_lbl.setText(tr("history.title", count=len(self._entries)))

    def retranslate_ui(self) -> None:
        self.title_lbl.setText(tr("history.title", count=len(self._entries)))
        self.clear_btn.setText(tr("history.clear"))
        self.empty_lbl.setText(tr("history.empty"))
        for rw in self._row_widgets:
            rw.retranslate_ui()
