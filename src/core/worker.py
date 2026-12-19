from __future__ import annotations

from pathlib import Path
import threading
from typing import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from core.converters.merge_converter import run_merge_task
from core.ffmpeg_utils import format_eta
from core.models import (
    ConversionCancelledError,
    ConversionTask,
    MergeTask,
    TaskStatus,
)
from core.registry import ConverterRegistry, resolve_output_path


class _ConversionRunnable(QRunnable):
    def __init__(
        self,
        task: ConversionTask,
        registry: ConverterRegistry,
        output_dir: Path | None,
        conflict_policy: str,
        ffmpeg_path: str,
        cancel_event: threading.Event,
        signals: "WorkerSignals",
        on_done_callback: Callable[[], None] | None = None,
        naming_template: str = "{name}",
    ) -> None:
        super().__init__()
        self.task = task
        self.registry = registry
        self.output_dir = output_dir
        self.conflict_policy = conflict_policy
        self.ffmpeg_path = ffmpeg_path
        self.cancel_event = cancel_event
        self.signals = signals
        self.on_done_callback = on_done_callback
        self.naming_template = naming_template

    def run(self) -> None:
        try:
            self._run_inner()
        finally:
            if self.on_done_callback is not None:
                self.on_done_callback()

    def _run_inner(self) -> None:
        tid = self.task.task_id
        if self.cancel_event.is_set():
            self.task.status = TaskStatus.CANCELLED
            self.signals.task_cancelled.emit(tid)
            return

        self.task.status = TaskStatus.RUNNING
        self.task.progress = 0
        self.task.error_message = ""
        self.signals.task_started.emit(tid)

        try:
            conv = self.registry.resolve_converter(
                self.task.file_info, self.task.target_format
            )
            if not conv:
                raise RuntimeError(
                    f"No converter for {self.task.file_info.detected_format} -> {self.task.target_format}"
                )

            out_path = resolve_output_path(
                source_path=self.task.file_info.path,
                target_format=self.task.target_format,
                output_dir=self.output_dir,
                conflict_policy=self.conflict_policy,
                naming_template=self.naming_template,
            )

            if self.conflict_policy == "skip" and out_path.exists():
                self.task.output_path = out_path
                self.task.progress = 100
                self.task.status = TaskStatus.COMPLETED
                self.signals.task_progress.emit(tid, 100)
                self.signals.task_finished.emit(tid, [str(out_path)])
                return

            def _on_progress(pct: int) -> None:
                clamped = max(0, min(100, int(pct)))
                self.task.progress = clamped
                self.signals.task_progress.emit(tid, clamped)

            def _on_eta(eta_sec: float | None) -> None:
                self.signals.task_eta.emit(tid, format_eta(eta_sec))

            outputs = conv.convert(
                task=self.task,
                output_path=out_path,
                progress_callback=_on_progress,
                cancel_event=self.cancel_event,
                ffmpeg_path=self.ffmpeg_path,
                eta_callback=_on_eta,
            )
            self.task.output_path = outputs[0] if outputs else out_path
            self.task.extra_outputs = outputs[1:] if len(outputs) > 1 else []
            self.task.progress = 100
            self.task.status = TaskStatus.COMPLETED
            self.signals.task_finished.emit(tid, [str(p) for p in outputs])
        except ConversionCancelledError:
            self.task.status = TaskStatus.CANCELLED
            self.signals.task_cancelled.emit(tid)
        except Exception as exc:
            self.task.status = TaskStatus.FAILED
            self.task.error_message = str(exc)
            self.signals.task_failed.emit(tid, str(exc))


class _MergeRunnable(QRunnable):
    def __init__(
        self,
        task: MergeTask,
        cancel_event: threading.Event,
        signals: "WorkerSignals",
    ) -> None:
        super().__init__()
        self.task = task
        self.cancel_event = cancel_event
        self.signals = signals

    def run(self) -> None:
        try:
            def _on_progress(pct: int) -> None:
                self.signals.merge_progress.emit(max(0, min(100, int(pct))))

            out_path = run_merge_task(
                task=self.task,
                progress_callback=_on_progress,
                cancel_event=self.cancel_event,
            )
            self.signals.merge_finished.emit(str(out_path))
        except ConversionCancelledError:
            self.signals.merge_failed.emit("Cancelled")
        except Exception as exc:
            self.signals.merge_failed.emit(str(exc))


class WorkerSignals(QObject):
    task_started = Signal(str)
    task_progress = Signal(str, int)
    task_eta = Signal(str, str)
    task_finished = Signal(str, list)
    task_failed = Signal(str, str)
    task_cancelled = Signal(str)
    batch_finished = Signal()

    merge_progress = Signal(int)
    merge_finished = Signal(str)
    merge_failed = Signal(str)


class ConversionWorkerManager(QObject):
    def __init__(
        self,
        registry: ConverterRegistry,
        max_workers: int = 2,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.registry = registry
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(max(1, max_workers))
        self.signals = WorkerSignals(self)
        self._cancel_event = threading.Event()
        self._remaining = 0
        self._lock = threading.Lock()
        self._running = False

    @property
    def is_running(self) -> bool:
        return self._running

    def set_max_workers(self, count: int) -> None:
        self.pool.setMaxThreadCount(max(1, min(8, count)))

    def start_batch(
        self,
        tasks: list[ConversionTask],
        output_dir: Path | None,
        conflict_policy: str,
        ffmpeg_path: str,
        naming_template: str = "{name}",
    ) -> None:
        if not tasks:
            return
        self._cancel_event.clear()
        with self._lock:
            self._remaining = len(tasks)
            self._running = True

        for task in tasks:
            runnable = _ConversionRunnable(
                task=task,
                registry=self.registry,
                output_dir=output_dir,
                conflict_policy=conflict_policy,
                ffmpeg_path=ffmpeg_path,
                cancel_event=self._cancel_event,
                signals=self.signals,
                on_done_callback=self._on_one_done,
                naming_template=naming_template,
            )
            self.pool.start(runnable)

    def start_merge(self, task: MergeTask) -> None:
        self._cancel_event.clear()
        runnable = _MergeRunnable(
            task=task,
            cancel_event=self._cancel_event,
            signals=self.signals,
        )
        self.pool.start(runnable)

    def cancel_all(self) -> None:
        self._cancel_event.set()

    def _on_one_done(self) -> None:
        finished = False
        with self._lock:
            self._remaining = max(0, self._remaining - 1)
            if self._remaining == 0 and self._running:
                self._running = False
                finished = True
        if finished:
            self.signals.batch_finished.emit()
