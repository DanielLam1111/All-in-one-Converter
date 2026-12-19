from __future__ import annotations

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from core.models import FileInfo
from core.preview import PreviewResult, generate_preview


class _PreviewSignals(QObject):
    ready = Signal(str, object)  # task_id, PreviewResult


class _PreviewRunnable(QRunnable):
    def __init__(
        self,
        task_id: str,
        file_info: FileInfo,
        ffmpeg_path: str,
        signals: _PreviewSignals,
    ) -> None:
        super().__init__()
        self.task_id = task_id
        self.file_info = file_info
        self.ffmpeg_path = ffmpeg_path
        self.signals = signals

    def run(self) -> None:
        result = generate_preview(self.file_info, ffmpeg_path=self.ffmpeg_path)
        self.signals.ready.emit(self.task_id, result)


class AsyncPreviewLoader(QObject):
    preview_ready = Signal(str, object)  # task_id, PreviewResult

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(2)
        self._signals = _PreviewSignals(self)
        self._signals.ready.connect(self.preview_ready)

    def request_preview(
        self, task_id: str, file_info: FileInfo, ffmpeg_path: str = ""
    ) -> None:
        runnable = _PreviewRunnable(task_id, file_info, ffmpeg_path, self._signals)
        self._pool.start(runnable)
