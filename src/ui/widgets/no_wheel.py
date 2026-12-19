from __future__ import annotations

from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QComboBox, QSlider, QSpinBox


class NoWheelComboBox(QComboBox):
    """QComboBox that ignores wheel events so parent scroll areas scroll instead."""

    def wheelEvent(self, event: QWheelEvent) -> None:
        event.ignore()


class NoWheelSlider(QSlider):
    """QSlider that ignores wheel events so parent scroll areas scroll instead."""

    def wheelEvent(self, event: QWheelEvent) -> None:
        event.ignore()


class NoWheelSpinBox(QSpinBox):
    """QSpinBox that ignores wheel events so parent scroll areas scroll instead."""

    def wheelEvent(self, event: QWheelEvent) -> None:
        event.ignore()
