from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
)

from core.models import FileCategory, FileInfo
from core.preview import PreviewResult, _preview_image, _preview_pdf
from i18n.translator import tr


class PreviewLightboxDialog(QDialog):
    """Enlarged preview dialog opened by clicking the inline preview image."""

    def __init__(
        self,
        file_info: FileInfo,
        fallback_preview: PreviewResult | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("preview.dialog_title", name=file_info.name))
        self.resize(820, 620)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        meta = QLabel(f"{file_info.name}   •   {' • '.join(file_info.summary_tags())}")
        meta.setObjectName("MutedText")
        root.addWidget(meta)

        # Render higher-resolution preview for images/SVG/PDF so lightbox is razor sharp
        hi_res = fallback_preview
        if file_info.category == FileCategory.IMAGE:
            rendered = _preview_image(
                file_info.path, 960, 680, detected_format=file_info.detected_format
            )
            if rendered.kind == "image":
                hi_res = rendered
        elif file_info.detected_format == "pdf":
            rendered = _preview_pdf(file_info.path, 960, 680)
            if rendered.kind == "image":
                hi_res = rendered

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        img_label = QLabel()
        img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        img_label.setStyleSheet("background: transparent;")

        if hi_res and hi_res.kind == "image" and hi_res.image_bytes:
            pm = QPixmap()
            if pm.loadFromData(hi_res.image_bytes):
                scaled = pm.scaled(
                    780,
                    520,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                img_label.setPixmap(scaled)

        scroll.setWidget(img_label)
        root.addWidget(scroll, stretch=1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        close_btn = QPushButton(tr("settings.close"))
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        root.addLayout(btn_row)
