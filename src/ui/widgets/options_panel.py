from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from ui.widgets.no_wheel import NoWheelComboBox, NoWheelSlider, NoWheelSpinBox

from core.models import (
    BoolOption,
    ChoiceOption,
    ConversionTask,
    IntOption,
    OptionSpec,
    SliderOption,
    TextOption,
)
from core.preview import PreviewResult
from i18n.tooltips import get_choice_tooltip, get_option_tooltip
from i18n.translator import tr


class DynamicOptionsForm(QWidget):
    """Reusable widget that builds form controls dynamically from list[OptionSpec]."""

    options_changed = Signal(dict)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("OptionsFormWidget")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self._specs: list[OptionSpec] = []
        self._values: dict[str, Any] = {}
        self._row_containers: dict[str, QWidget] = {}
        self._building = False

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 4, 0)
        self._layout.setSpacing(12)
        self._layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)

    def load_specs(self, specs: list[OptionSpec], current_values: dict[str, Any]) -> None:
        self._building = True
        self._specs = list(specs)
        self._values = dict(current_values)
        self._row_containers.clear()

        while self._layout.count():
            item = self._layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

        if not specs:
            lbl = QLabel(tr("options.no_options"))
            lbl.setObjectName("MutedText")
            lbl.setWordWrap(True)
            self._layout.addWidget(lbl)
            self._building = False
            return

        for spec in specs:
            val = self._values.get(spec.key, spec.default)
            self._values[spec.key] = val

            container = QWidget()
            c_layout = QVBoxLayout(container)
            c_layout.setContentsMargins(0, 0, 0, 0)
            c_layout.setSpacing(4)
            opt_tip = get_option_tooltip(spec.key, tr(spec.label_key))

            if isinstance(spec, BoolOption):
                cb = QCheckBox(tr(spec.label_key))
                cb.setChecked(bool(val))
                if opt_tip:
                    cb.setToolTip(opt_tip)
                cb.toggled.connect(lambda checked, k=spec.key: self._on_value_changed(k, checked))
                c_layout.addWidget(cb)
            elif isinstance(spec, ChoiceOption):
                lbl = QLabel(tr(spec.label_key))
                lbl.setStyleSheet("font-weight: 500;")
                if opt_tip:
                    lbl.setToolTip(opt_tip)
                combo = NoWheelComboBox()
                selected_idx = 0
                for idx, (choice_val, choice_label) in enumerate(spec.choices):
                    label_text = tr(choice_label)
                    combo.addItem(label_text, choice_val)
                    c_tip = get_choice_tooltip(spec.key, choice_val, label_text)
                    if c_tip:
                        combo.set_item_tooltip(idx, c_tip)
                    if str(choice_val) == str(val):
                        selected_idx = idx
                combo.setCurrentIndex(selected_idx)
                if opt_tip:
                    combo.set_base_tooltip(opt_tip)
                combo.currentIndexChanged.connect(
                    lambda _i, c=combo, k=spec.key: self._on_value_changed(k, c.currentData())
                )
                c_layout.addWidget(lbl)
                c_layout.addWidget(combo)
            elif isinstance(spec, SliderOption):
                header_row = QHBoxLayout()
                lbl = QLabel(tr(spec.label_key))
                lbl.setStyleSheet("font-weight: 500;")
                val_lbl = QLabel(f"{int(val)}{spec.suffix}")
                val_lbl.setStyleSheet("font-weight: 600; color: #9A9A9A;")
                header_row.addWidget(lbl)
                header_row.addStretch()
                header_row.addWidget(val_lbl)

                slider = NoWheelSlider(Qt.Orientation.Horizontal)
                slider.setMinimum(spec.min_value)
                slider.setMaximum(spec.max_value)
                slider.setSingleStep(spec.step)
                slider.setValue(int(val))
                if opt_tip:
                    lbl.setToolTip(opt_tip)
                    slider.setToolTip(opt_tip)

                def _on_slide(v: int, k: str = spec.key, vl: QLabel = val_lbl, suf: str = spec.suffix) -> None:
                    vl.setText(f"{v}{suf}")
                    self._on_value_changed(k, v)

                slider.valueChanged.connect(_on_slide)
                c_layout.addLayout(header_row)
                c_layout.addWidget(slider)
            elif isinstance(spec, IntOption):
                lbl = QLabel(tr(spec.label_key))
                lbl.setStyleSheet("font-weight: 500;")
                spin = NoWheelSpinBox()
                spin.setMinimum(spec.min_value)
                spin.setMaximum(spec.max_value)
                spin.setSingleStep(spec.step)
                if spec.suffix:
                    spin.setSuffix(f" {spec.suffix}")
                spin.setValue(int(val))
                if opt_tip:
                    lbl.setToolTip(opt_tip)
                    spin.setToolTip(opt_tip)
                spin.valueChanged.connect(lambda v, k=spec.key: self._on_value_changed(k, v))
                c_layout.addWidget(lbl)
                c_layout.addWidget(spin)
            elif isinstance(spec, TextOption):
                lbl = QLabel(tr(spec.label_key))
                lbl.setStyleSheet("font-weight: 500;")
                edit = QLineEdit(str(val))
                if spec.placeholder_key:
                    edit.setPlaceholderText(tr(spec.placeholder_key))
                if opt_tip:
                    lbl.setToolTip(opt_tip)
                    edit.setToolTip(opt_tip)
                edit.textChanged.connect(lambda text, k=spec.key: self._on_value_changed(k, text))
                c_layout.addWidget(lbl)
                c_layout.addWidget(edit)

            if spec.help_key:
                help_lbl = QLabel(tr(spec.help_key))
                help_lbl.setObjectName("HelpText")
                help_lbl.setWordWrap(True)
                c_layout.addWidget(help_lbl)

            self._row_containers[spec.key] = container
            self._layout.addWidget(container)

        self._layout.addStretch()
        self._update_dependencies()
        self._building = False

    def values(self) -> dict[str, Any]:
        return dict(self._values)

    def _on_value_changed(self, key: str, value: Any) -> None:
        self._values[key] = value
        self._update_dependencies()
        if not self._building:
            self.options_changed.emit(dict(self._values))

    def _update_dependencies(self) -> None:
        for spec in self._specs:
            if spec.depends_on is not None:
                dep_key, dep_val = spec.depends_on
                visible = str(self._values.get(dep_key)) == str(dep_val)
                container = self._row_containers.get(spec.key)
                if container is not None:
                    container.setVisible(visible)


class OptionsPanel(QFrame):
    options_updated = Signal(str, dict)  # task_id, options
    apply_to_same_format_requested = Signal(str)  # task_id
    convert_this_requested = Signal(str)  # task_id

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("PanelCard")
        self._current_task: ConversionTask | None = None
        self._current_specs: list[OptionSpec] = []
        self._same_format_count: int = 0

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(12)

        self.header_label = QLabel()
        self.header_label.setObjectName("SectionHeader")
        outer.addWidget(self.header_label)

        # Selected file metadata summary box
        self.file_meta_label = QLabel()
        self.file_meta_label.setObjectName("MutedText")
        self.file_meta_label.setWordWrap(True)
        outer.addWidget(self.file_meta_label)

        # File preview box (hidden automatically for non-previewable files like ZIP)
        self.preview_box = QFrame()
        self.preview_box.setObjectName("PreviewBox")
        preview_layout = QVBoxLayout(self.preview_box)
        preview_layout.setContentsMargins(8, 8, 8, 8)
        preview_layout.setSpacing(0)

        self.preview_image_label = QLabel()
        self.preview_image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_image_label.setStyleSheet("background: transparent;")
        preview_layout.addWidget(self.preview_image_label)

        self.preview_text_edit = QPlainTextEdit()
        self.preview_text_edit.setObjectName("PreviewText")
        self.preview_text_edit.setReadOnly(True)
        self.preview_text_edit.setMaximumHeight(125)
        self.preview_text_edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        preview_layout.addWidget(self.preview_text_edit)

        self.preview_box.setVisible(False)
        outer.addWidget(self.preview_box)

        # Scrollable dynamic form
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.viewport().setAutoFillBackground(False)
        self.form = DynamicOptionsForm()
        self.form.options_changed.connect(self._on_form_changed)
        scroll.setWidget(self.form)
        outer.addWidget(scroll, stretch=1)

        # Batch apply button
        self.apply_same_btn = QPushButton()
        self.apply_same_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.apply_same_btn.clicked.connect(self._on_apply_same_clicked)
        self.apply_same_btn.setVisible(False)
        outer.addWidget(self.apply_same_btn)

        # Convert only this selected file button
        self.convert_this_btn = QPushButton()
        self.convert_this_btn.setObjectName("PrimaryButton")
        self.convert_this_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.convert_this_btn.clicked.connect(self._on_convert_this_clicked)
        self.convert_this_btn.setVisible(False)
        outer.addWidget(self.convert_this_btn)

        self.show_empty()

    def show_empty(self) -> None:
        self._current_task = None
        self._current_specs = []
        self.header_label.setText(tr("options.title"))
        self.file_meta_label.setText(tr("options.empty_selection"))
        self.preview_box.setVisible(False)
        self.form.load_specs([], {})
        # Hide the "no_options" text when nothing is selected
        if self.form._layout.count() > 0:
            w = self.form._layout.itemAt(0).widget()
            if w:
                w.setVisible(False)
        self.apply_same_btn.setVisible(False)
        self.convert_this_btn.setVisible(False)

    def set_convert_enabled(self, enabled: bool) -> None:
        self.convert_this_btn.setEnabled(enabled)
        self.apply_same_btn.setEnabled(enabled)

    def set_preview(self, task_id: str, result: PreviewResult | None) -> None:
        if self._current_task is None or self._current_task.task_id != task_id:
            return
        if result is None or result.kind == "none":
            self.preview_box.setVisible(False)
            return

        if result.kind == "image" and result.image_bytes:
            pixmap = QPixmap()
            if pixmap.loadFromData(result.image_bytes):
                max_w = max(240, self.width() - 52)
                max_h = 145
                scaled = pixmap.scaled(
                    max_w,
                    max_h,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self.preview_image_label.setPixmap(scaled)
                self.preview_image_label.setVisible(True)
                self.preview_text_edit.setVisible(False)
                self.preview_box.setVisible(True)
                return
        elif result.kind == "text" and result.text:
            self.preview_text_edit.setPlainText(result.text)
            self.preview_image_label.setVisible(False)
            self.preview_text_edit.setVisible(True)
            self.preview_box.setVisible(True)
            return

        self.preview_box.setVisible(False)

    def show_task(
        self,
        task: ConversionTask,
        specs: list[OptionSpec],
        same_format_count: int = 1,
    ) -> None:
        self._current_task = task
        self._current_specs = specs
        self._same_format_count = same_format_count

        self.header_label.setText(
            f"{tr('options.title')} — {task.file_info.detected_format.upper()} → {task.target_format.upper()}"
        )
        tags = " • ".join(task.file_info.summary_tags())
        self.file_meta_label.setText(f"{task.file_info.name}\n{tags}")
        self.form.load_specs(specs, task.options)

        if same_format_count > 1 and specs:
            self.apply_same_btn.setText(
                tr("options.apply_same_format", fmt=task.file_info.detected_format.upper())
            )
            self.apply_same_btn.setVisible(True)
        else:
            self.apply_same_btn.setVisible(False)

        self.convert_this_btn.setText(tr("options.convert_this"))
        self.convert_this_btn.setVisible(bool(task.target_format))

    def retranslate_ui(self) -> None:
        if self._current_task is None:
            self.show_empty()
        else:
            self.show_task(self._current_task, self._current_specs, self._same_format_count)

    def _on_form_changed(self, new_opts: dict[str, Any]) -> None:
        if self._current_task is not None:
            self._current_task.options = new_opts
            self.options_updated.emit(self._current_task.task_id, new_opts)

    def _on_apply_same_clicked(self) -> None:
        if self._current_task is not None:
            self.apply_to_same_format_requested.emit(self._current_task.task_id)

    def _on_convert_this_clicked(self) -> None:
        if self._current_task is not None:
            self.convert_this_requested.emit(self._current_task.task_id)
