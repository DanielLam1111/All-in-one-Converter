from __future__ import annotations

from pathlib import Path
import threading

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from core.ffmpeg_downloader import download_ffmpeg
from core.models import ConversionCancelledError
from i18n.translator import tr


class _DownloadThread(QThread):
    progress_changed = Signal(int, str)
    succeeded = Signal(str)
    failed = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.cancel_event = threading.Event()

    def run(self) -> None:
        try:
            exe_path = download_ffmpeg(
                progress_callback=lambda pct, stage: self.progress_changed.emit(pct, stage),
                cancel_event=self.cancel_event,
            )
            self.succeeded.emit(str(exe_path))
        except ConversionCancelledError:
            self.failed.emit("Cancelled")
        except Exception as exc:
            self.failed.emit(str(exc))


class FFmpegDownloadDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.installed_path: Path | None = None
        self.setWindowTitle(tr("ffmpeg.download_title"))
        self.setMinimumWidth(440)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        self.status_label = QLabel(tr("ffmpeg.downloading", pct=0))
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.cancel_btn = QPushButton(tr("merge.cancel"))
        self.cancel_btn.clicked.connect(self._on_cancel)
        btn_row.addWidget(self.cancel_btn)
        layout.addLayout(btn_row)

        self._thread = _DownloadThread(self)
        self._thread.progress_changed.connect(self._on_progress)
        self._thread.succeeded.connect(self._on_succeeded)
        self._thread.failed.connect(self._on_failed)
        self._thread.start()

    def _on_progress(self, pct: int, stage: str) -> None:
        self.progress_bar.setValue(pct)
        if stage == "extracting":
            self.status_label.setText(tr("ffmpeg.extracting"))
        else:
            self.status_label.setText(tr("ffmpeg.downloading", pct=pct))

    def _on_succeeded(self, path_str: str) -> None:
        self.installed_path = Path(path_str)
        self.progress_bar.setValue(100)
        QMessageBox.information(
            self,
            tr("ffmpeg.download_title"),
            tr("ffmpeg.download_done", path=path_str),
        )
        self.accept()

    def _on_failed(self, err: str) -> None:
        if err != "Cancelled":
            QMessageBox.critical(
                self,
                tr("ffmpeg.download_title"),
                tr("ffmpeg.download_failed", error=err),
            )
        self.reject()

    def _on_cancel(self) -> None:
        self._thread.cancel_event.set()
        self.cancel_btn.setEnabled(False)

    def closeEvent(self, event) -> None:
        if self._thread.isRunning():
            self._thread.cancel_event.set()
            self._thread.wait(3000)
        super().closeEvent(event)
