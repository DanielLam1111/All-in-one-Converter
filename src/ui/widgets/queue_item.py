from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)
from ui.widgets.no_wheel import NoWheelComboBox

from core.models import ConversionTask, FileCategory, TaskStatus
from i18n.tooltips import get_format_tooltip
from i18n.translator import tr


class _ClickableStatusLabel(QLabel):
    clicked = Signal()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

CATEGORY_ACCENTS = {
    FileCategory.IMAGE: "#6CCB5F",     # Win11 muted green
    FileCategory.VIDEO: "#9E8CFC",     # Soft violet
    FileCategory.AUDIO: "#FCE100",     # Warm amber
    FileCategory.DOCUMENT: "#FF99A4",  # Soft coral
    FileCategory.ARCHIVE: "#60CDFF",   # Win11 cyan
    FileCategory.DATA: "#4CC2FF",      # Soft sky
    FileCategory.UNKNOWN: "#A0A0A0",   # Neutral grey
}


class QueueItemWidget(QFrame):
    target_changed = Signal(str, str)  # task_id, new_target
    remove_requested = Signal(str)     # task_id
    move_up_requested = Signal(str)    # task_id
    move_down_requested = Signal(str)  # task_id
    open_output_requested = Signal(str)  # task_id

    def __init__(self, task: ConversionTask, target_formats: list[str], parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("QueueCard")
        self.setProperty("selected", False)
        self.task = task
        self.target_formats = list(target_formats)
        self._eta_text: str = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(6)

        top_row = QHBoxLayout()
        top_row.setSpacing(10)

        # Restrained Fluent format badge (upgraded to thumbnail automatically for images/videos/PDFs)
        accent_color = CATEGORY_ACCENTS.get(task.file_info.category, "#A0A0A0")
        self.badge = QLabel(task.file_info.detected_format.upper() or "?")
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.badge.setFixedSize(54, 34)
        self.badge.setStyleSheet(
            f"background-color: rgba(128, 128, 128, 28); color: {accent_color}; "
            f"border: 1px solid rgba(128, 128, 128, 55); font-weight: 600; "
            f"font-family: 'Cascadia Mono', 'Consolas', monospace; "
            f"font-size: 10px; border-radius: 4px; padding: 2px 4px;"
        )
        top_row.addWidget(self.badge)

        # File name & metadata
        info_col = QVBoxLayout()
        info_col.setSpacing(2)
        self.name_label = QLabel(task.file_info.name)
        self.name_label.setStyleSheet("font-weight: 600; font-size: 13px; background: transparent;")
        self.name_label.setToolTip(str(task.file_info.path))
        self.name_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        self.meta_label = QLabel(" • ".join(task.file_info.summary_tags()))
        self.meta_label.setObjectName("MutedText")
        self.meta_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        info_col.addWidget(self.name_label)
        info_col.addWidget(self.meta_label)
        top_row.addLayout(info_col, stretch=1)

        # Target format selector
        self.target_label = QLabel()
        self.target_label.setObjectName("MutedText")
        top_row.addWidget(self.target_label)

        self.target_combo = NoWheelComboBox()
        self.target_combo.setFixedWidth(92)
        if target_formats:
            for idx, fmt in enumerate(target_formats):
                display = tr("queue.target_extract") if fmt == "extract" else fmt.upper()
                self.target_combo.addItem(display, fmt)
                self.target_combo.set_item_tooltip(idx, get_format_tooltip(fmt, display))
            idx = self.target_combo.findData(task.target_format)
            if idx >= 0:
                self.target_combo.setCurrentIndex(idx)
            self.target_combo.currentIndexChanged.connect(self._on_target_changed)
        else:
            self.target_combo.addItem("—", "")
            self.target_combo.setEnabled(False)
        top_row.addWidget(self.target_combo)

        # Status badge (clickable when FAILED to inspect/copy full error log)
        self.status_label = _ClickableStatusLabel()
        self.status_label.setMinimumWidth(68)
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.clicked.connect(self._on_status_clicked)
        top_row.addWidget(self.status_label)

        # Reorder & action buttons
        self.up_btn = QPushButton("↑")
        self.up_btn.setObjectName("SmallIconButton")
        self.up_btn.setFixedWidth(26)
        self.up_btn.clicked.connect(lambda: self.move_up_requested.emit(self.task.task_id))

        self.down_btn = QPushButton("↓")
        self.down_btn.setObjectName("SmallIconButton")
        self.down_btn.setFixedWidth(26)
        self.down_btn.clicked.connect(lambda: self.move_down_requested.emit(self.task.task_id))

        self.open_btn = QPushButton("↗")
        self.open_btn.setObjectName("SmallIconButton")
        self.open_btn.setFixedWidth(26)
        self.open_btn.setVisible(False)
        self.open_btn.clicked.connect(lambda: self.open_output_requested.emit(self.task.task_id))

        self.remove_btn = QPushButton("✕")
        self.remove_btn.setObjectName("SmallIconButton")
        self.remove_btn.setFixedWidth(26)
        self.remove_btn.clicked.connect(lambda: self.remove_requested.emit(self.task.task_id))

        top_row.addWidget(self.up_btn)
        top_row.addWidget(self.down_btn)
        top_row.addWidget(self.open_btn)
        top_row.addWidget(self.remove_btn)
        root.addLayout(top_row)

        # Per-file progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(6)
        self.progress_bar.setVisible(False)
        root.addWidget(self.progress_bar)

        self.retranslate_ui()
        self.refresh_status()

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)

    def set_thumbnail(self, image_bytes: bytes | None) -> None:
        if not image_bytes:
            return
        pixmap = QPixmap()
        if not pixmap.loadFromData(image_bytes):
            return
        scaled = pixmap.scaled(
            54,
            34,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.badge.setText("")
        self.badge.setPixmap(scaled)
        self.badge.setStyleSheet(
            "background-color: rgba(0, 0, 0, 40); border: 1px solid rgba(128, 128, 128, 60); border-radius: 4px; padding: 1px;"
        )

    def set_target_format_silent(self, target_format: str) -> None:
        self.target_combo.blockSignals(True)
        idx = self.target_combo.findData(target_format)
        if idx >= 0:
            self.target_combo.setCurrentIndex(idx)
        self.target_combo.blockSignals(False)

    def set_controls_enabled(self, enabled: bool) -> None:
        self.target_combo.setEnabled(enabled and bool(self.target_formats))
        self.up_btn.setEnabled(enabled)
        self.down_btn.setEnabled(enabled)
        self.remove_btn.setEnabled(enabled)

    def set_eta(self, eta_text: str) -> None:
        self._eta_text = eta_text
        if self.task.status == TaskStatus.RUNNING:
            self.refresh_status()

    def refresh_status(self) -> None:
        st = self.task.status
        self.status_label.setCursor(Qt.CursorShape.ArrowCursor)
        if not self.target_formats:
            self.status_label.setText(tr("queue.unsupported"))
            self.status_label.setStyleSheet(
                "color: #F87171; font-size: 11px; font-weight: 600; background: transparent;"
            )
            self.progress_bar.setVisible(False)
            self.open_btn.setVisible(False)
            return

        if st == TaskStatus.PENDING:
            self._eta_text = ""
            self.status_label.setText(tr("status.pending"))
            self.status_label.setStyleSheet("color: #94A3B8; font-size: 11px; background: transparent;")
            self.progress_bar.setVisible(False)
            self.open_btn.setVisible(False)
        elif st == TaskStatus.RUNNING:
            txt = f"{self.task.progress}%"
            if self._eta_text:
                txt = f"{self.task.progress}% · {self._eta_text}"
            self.status_label.setText(txt)
            self.status_label.setStyleSheet(
                "color: #60CDFF; font-size: 11px; font-weight: 700; background: transparent;"
            )
            self.progress_bar.setVisible(True)
            self.progress_bar.setValue(self.task.progress)
            self.open_btn.setVisible(False)
        elif st == TaskStatus.COMPLETED:
            self._eta_text = ""
            self.status_label.setText(tr("status.completed"))
            self.status_label.setStyleSheet(
                "color: #6CCB5F; font-size: 11px; font-weight: 700; background: transparent;"
            )
            self.progress_bar.setVisible(True)
            self.progress_bar.setValue(100)
            self.open_btn.setVisible(True)
            if self.task.output_path:
                self.status_label.setToolTip(str(self.task.output_path))
        elif st == TaskStatus.FAILED:
            self._eta_text = ""
            self.status_label.setText(f"{tr('status.failed')} ⓘ")
            self.status_label.setCursor(Qt.CursorShape.PointingHandCursor)
            self.status_label.setStyleSheet(
                "color: #FF6B6B; font-size: 11px; font-weight: 700; background: transparent;"
            )
            self.status_label.setToolTip(self.task.error_message)
            self.progress_bar.setVisible(False)
            self.open_btn.setVisible(False)
        elif st == TaskStatus.CANCELLED:
            self._eta_text = ""
            self.status_label.setText(tr("status.cancelled"))
            self.status_label.setStyleSheet("color: #F59E0B; font-size: 11px; background: transparent;")
            self.progress_bar.setVisible(False)
            self.open_btn.setVisible(False)

    def _on_status_clicked(self) -> None:
        if self.task.status != TaskStatus.FAILED or not self.task.error_message:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("queue.error_dialog_title"))
        dlg.resize(520, 300)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        header = QLabel(f"{self.task.file_info.name} → {self.task.target_format.upper()}")
        header.setStyleSheet("font-weight: 600;")
        lay.addWidget(header)

        box = QPlainTextEdit(self.task.error_message)
        box.setReadOnly(True)
        lay.addWidget(box, stretch=1)

        row = QHBoxLayout()
        status_note = QLabel("")
        status_note.setObjectName("MutedText")
        row.addWidget(status_note)
        row.addStretch()

        copy_btn = QPushButton(tr("queue.copy_error"))

        def _copy() -> None:
            cb = QApplication.clipboard()
            if cb is not None:
                cb.setText(self.task.error_message)
                status_note.setText(tr("queue.error_copied"))

        copy_btn.clicked.connect(_copy)
        close_btn = QPushButton(tr("settings.close"))
        close_btn.clicked.connect(dlg.accept)
        row.addWidget(copy_btn)
        row.addWidget(close_btn)
        lay.addLayout(row)
        dlg.exec()

    def retranslate_ui(self) -> None:
        self.target_label.setText(tr("queue.target_label"))
        for idx in range(self.target_combo.count()):
            fmt = self.target_combo.itemData(idx)
            if fmt:
                display = tr("queue.target_extract") if str(fmt) == "extract" else str(fmt).upper()
                self.target_combo.setItemText(idx, display)
                self.target_combo.set_item_tooltip(idx, get_format_tooltip(str(fmt), display))
        self.up_btn.setToolTip(tr("queue.move_up"))
        self.down_btn.setToolTip(tr("queue.move_down"))
        self.open_btn.setToolTip(tr("queue.open_output"))
        self.remove_btn.setToolTip(tr("queue.remove"))
        self.refresh_status()

    def _on_target_changed(self, _index: int) -> None:
        new_fmt = self.target_combo.currentData()
        if new_fmt:
            self.target_changed.emit(self.task.task_id, str(new_fmt))
