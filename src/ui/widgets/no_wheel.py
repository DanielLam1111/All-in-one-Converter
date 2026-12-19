from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication, QWheelEvent
from PySide6.QtWidgets import QComboBox, QSlider, QSpinBox, QToolTip


class NoWheelComboBox(QComboBox):
    """QComboBox that ignores wheel events and shows instant rich tooltips on popup item hover."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._base_tooltip: str = ""
        self.view().setMouseTracking(True)
        self.highlighted.connect(self._on_item_highlighted)
        self.currentIndexChanged.connect(self._sync_closed_tooltip)

    def set_base_tooltip(self, html_text: str) -> None:
        self._base_tooltip = html_text
        self._sync_closed_tooltip(self.currentIndex())

    def set_item_tooltip(self, index: int, html_text: str) -> None:
        if html_text:
            self.setItemData(index, html_text, Qt.ItemDataRole.ToolTipRole)
        if index == self.currentIndex():
            self._sync_closed_tooltip(index)

    def _sync_closed_tooltip(self, index: int) -> None:
        item_tip = self.itemData(index, Qt.ItemDataRole.ToolTipRole) if index >= 0 else ""
        parts = [p for p in (self._base_tooltip, str(item_tip or "")) if p]
        self.setToolTip("<hr style='border:0; border-top:1px solid #4A4A4A; margin:4px 0;'/>".join(parts))

    def _on_item_highlighted(self, index: int) -> None:
        view = self.view()
        if not view.isVisible():
            return
        tip = self.itemData(index, Qt.ItemDataRole.ToolTipRole)
        if not tip:
            QToolTip.hideText()
            return
        model_idx = self.model().index(index, self.modelColumn(), self.rootModelIndex())
        rect = view.visualRect(model_idx)
        vp = view.viewport()
        right_pt = vp.mapToGlobal(rect.topRight()) + QPoint(10, -4)

        screen = QGuiApplication.screenAt(right_pt) or QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            # If near the right edge of the screen, place tooltip cleanly to the left of the popup
            if right_pt.x() + 320 > avail.right():
                left_pt = vp.mapToGlobal(rect.topLeft()) - QPoint(325, 4)
                pos = QPoint(max(avail.left() + 8, left_pt.x()), right_pt.y())
            else:
                pos = right_pt
        else:
            pos = right_pt

        QToolTip.showText(pos, str(tip), view)

    def hidePopup(self) -> None:
        QToolTip.hideText()
        super().hidePopup()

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
