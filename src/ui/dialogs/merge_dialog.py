from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from core.converters.merge_converter import get_merge_options
from core.models import FileInfo, MergeTask, default_options_from_specs
from core.worker import ConversionWorkerManager
from i18n.translator import tr
from ui.widgets.options_panel import DynamicOptionsForm


class MergeDialog(QDialog):
    def __init__(
        self,
        merge_type: str,
        input_files: list[FileInfo],
        default_dir: Path,
        worker_manager: ConversionWorkerManager,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.merge_type = merge_type
        self.input_files = list(input_files)
        self.worker_manager = worker_manager
        self.created_output: Path | None = None
        self._running = False

        self.setWindowTitle(tr("merge.dialog_title"))
        self.setMinimumWidth(520)

        root = QVBoxLayout(self)
        root.setSpacing(12)
        root.setContentsMargins(18, 18, 18, 18)

        # File list preview
        header = QLabel(tr("merge.files_included", count=len(self.input_files)))
        header.setStyleSheet("font-weight: 600;")
        root.addWidget(header)

        file_list = QListWidget()
        file_list.setMaximumHeight(130)
        for idx, info in enumerate(self.input_files, start=1):
            file_list.addItem(f"{idx}. {info.name}  ({info.detected_format.upper()})")
        root.addWidget(file_list)

        # Dynamic merge options
        specs = get_merge_options(merge_type)
        defaults = default_options_from_specs(specs)
        self.options_form = DynamicOptionsForm()
        self.options_form.load_specs(specs, defaults)
        self.options_form.options_changed.connect(self._on_options_changed)
        root.addWidget(self.options_form)

        # Output file path selector
        out_label = QLabel(tr("merge.output_file"))
        out_label.setStyleSheet("font-weight: 500;")
        root.addWidget(out_label)

        out_row = QHBoxLayout()
        default_path = self._build_default_output_path(default_dir, defaults)
        self.output_edit = QLineEdit(str(default_path))
        browse_btn = QPushButton(tr("merge.browse"))
        browse_btn.clicked.connect(self._browse_output)
        out_row.addWidget(self.output_edit, stretch=1)
        out_row.addWidget(browse_btn)
        root.addLayout(out_row)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        root.addWidget(self.progress_bar)

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.cancel_btn = QPushButton(tr("merge.cancel"))
        self.cancel_btn.clicked.connect(self._on_cancel)
        self.start_btn = QPushButton(tr("merge.start"))
        self.start_btn.setObjectName("PrimaryButton")
        self.start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_btn.clicked.connect(self._start_merge)
        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.start_btn)
        root.addLayout(btn_row)

        self.worker_manager.signals.merge_progress.connect(self._on_progress)
        self.worker_manager.signals.merge_finished.connect(self._on_finished)
        self.worker_manager.signals.merge_failed.connect(self._on_failed)

    def _default_extension(self, opts: dict[str, Any]) -> str:
        if self.merge_type in ("images_to_pdf", "merge_pdfs"):
            return "pdf"
        if self.merge_type == "images_to_gif":
            return "gif"
        if self.merge_type == "pack_archive":
            return str(opts.get("archive_format", "zip"))
        return "out"

    def _build_default_output_path(self, default_dir: Path, opts: dict[str, Any]) -> Path:
        base_names = {
            "images_to_pdf": "merged_images",
            "images_to_gif": "combined_animation",
            "merge_pdfs": "merged_document",
            "pack_archive": "packed_files",
        }
        stem = base_names.get(self.merge_type, "merged_output")
        ext = self._default_extension(opts)
        candidate = default_dir / f"{stem}.{ext}"
        idx = 1
        while candidate.exists():
            candidate = default_dir / f"{stem}_{idx}.{ext}"
            idx += 1
        return candidate

    def _on_options_changed(self, opts: dict[str, Any]) -> None:
        if self.merge_type == "pack_archive":
            new_ext = self._default_extension(opts)
            cur = Path(self.output_edit.text().strip())
            name = cur.name
            for old_ext in (".tar.gz", ".zip", ".7z", ".tar"):
                if name.lower().endswith(old_ext):
                    name = name[: -len(old_ext)]
                    break
            else:
                name = cur.stem
            self.output_edit.setText(str(cur.with_name(f"{name}.{new_ext}")))

    def _browse_output(self) -> None:
        opts = self.options_form.values()
        ext = self._default_extension(opts)
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            tr("merge.output_file"),
            self.output_edit.text().strip(),
            f"{ext.upper()} (*.{ext});;All Files (*.*)",
        )
        if file_path:
            self.output_edit.setText(file_path)

    def _start_merge(self) -> None:
        out_str = self.output_edit.text().strip()
        if not out_str:
            return
        opts = self.options_form.values()
        ext = self._default_extension(opts)
        task = MergeTask(
            merge_type=self.merge_type,
            input_files=self.input_files,
            target_format=ext,
            output_path=Path(out_str),
            options=opts,
        )
        self._running = True
        self.start_btn.setEnabled(False)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(True)
        self.worker_manager.start_merge(task)

    def _on_progress(self, pct: int) -> None:
        if self._running:
            self.progress_bar.setValue(pct)

    def _on_finished(self, out_path: str) -> None:
        if not self._running:
            return
        self._running = False
        self.created_output = Path(out_path)
        self.progress_bar.setValue(100)
        self._disconnect_signals()
        QMessageBox.information(
            self, tr("merge.dialog_title"), tr("merge.success", path=out_path)
        )
        self.accept()

    def _on_failed(self, err: str) -> None:
        if not self._running:
            return
        self._running = False
        self.start_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        QMessageBox.critical(
            self, tr("merge.dialog_title"), tr("merge.failed", error=err)
        )

    def _on_cancel(self) -> None:
        if self._running:
            self.worker_manager.cancel_all()
        self._disconnect_signals()
        self.reject()

    def _disconnect_signals(self) -> None:
        try:
            self.worker_manager.signals.merge_progress.disconnect(self._on_progress)
            self.worker_manager.signals.merge_finished.disconnect(self._on_finished)
            self.worker_manager.signals.merge_failed.disconnect(self._on_failed)
        except Exception:
            pass

    def closeEvent(self, event) -> None:
        self._disconnect_signals()
        super().closeEvent(event)
