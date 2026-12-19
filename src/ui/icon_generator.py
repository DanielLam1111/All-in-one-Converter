from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)


def render_app_pixmap(size: int = 256) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    margin = size * 0.06
    rect = QRectF(margin, margin, size - margin * 2, size - margin * 2)
    radius = size * 0.22

    # Restrained Windows 11 Fluent blue gradient
    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    grad.setColorAt(0.0, QColor("#0078D4"))
    grad.setColorAt(1.0, QColor("#005A9E"))

    bg_path = QPainterPath()
    bg_path.addRoundedRect(rect, radius, radius)
    painter.fillPath(bg_path, grad)

    # Subtle inner highlight border
    border_pen = QPen(QColor(255, 255, 255, 45), max(1.0, size * 0.015))
    painter.setPen(border_pen)
    painter.drawPath(bg_path)

    # Draw crisp bidirectional conversion arrows
    stroke = max(2.0, size * 0.085)
    arrow_pen = QPen(QColor("#FFFFFF"), stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(arrow_pen)

    # Top arrow (left -> right)
    y_top = size * 0.37
    x_left = size * 0.25
    x_right = size * 0.75
    head = size * 0.12

    painter.drawLine(QPointF(x_left, y_top), QPointF(x_right, y_top))
    painter.drawLine(QPointF(x_right - head, y_top - head), QPointF(x_right, y_top))
    painter.drawLine(QPointF(x_right - head, y_top + head), QPointF(x_right, y_top))

    # Bottom arrow (right -> left)
    y_bot = size * 0.63
    painter.drawLine(QPointF(x_right, y_bot), QPointF(x_left, y_bot))
    painter.drawLine(QPointF(x_left + head, y_bot - head), QPointF(x_left, y_bot))
    painter.drawLine(QPointF(x_left + head, y_bot + head), QPointF(x_left, y_bot))

    painter.end()
    return pixmap


def create_app_icon() -> QIcon:
    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(render_app_pixmap(sz))
    return icon


def ensure_ico_file(target_path: Path) -> Path:
    """Export a multi-resolution Windows .ico file using Pillow."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if target_path.is_file() and target_path.stat().st_size > 0:
        return target_path

    try:
        from PIL import Image, ImageDraw

        size = 256
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Rounded blue background
        pad = 14
        draw.rounded_rectangle(
            [pad, pad, size - pad, size - pad],
            radius=56,
            fill=(37, 99, 235, 255),
            outline=(96, 165, 250, 255),
            width=4,
        )

        # White conversion arrows
        w = 22
        white = (255, 255, 255, 255)
        # Top arrow (->)
        yt = 94
        draw.line([(62, yt), (190, yt)], fill=white, width=w)
        draw.polygon([(198, yt), (154, yt - 34), (154, yt + 34)], fill=white)

        # Bottom arrow (<-)
        yb = 162
        draw.line([(66, yb), (194, yb)], fill=white, width=w)
        draw.polygon([(58, yb), (102, yb - 34), (102, yb + 34)], fill=white)

        img.save(
            target_path,
            format="ICO",
            sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
        )
    except Exception:
        pass
    return target_path
