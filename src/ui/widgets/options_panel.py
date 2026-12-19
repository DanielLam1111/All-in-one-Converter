from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, Signal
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

from core.converters.image_converter import estimate_image_output_size
from core.models import (
    BoolOption,
    ChoiceOption,
    ConversionTask,
    FileCategory,
    IntOption,
    OptionSpec,
    SliderOption,
    TextOption,
)
from core.presets import QuickPreset, get_presets_for_file
from core.preview import PreviewResult
from i18n.tooltips import get_choice_tooltip, get_option_tooltip
from i18n.translator import tr
from ui.dialogs.preview_dialog import PreviewLightboxDialog
from ui.widgets.history_drawer import format_size_bytes
from ui.widgets.no_wheel import NoWheelComboBox, NoWheelSlider, NoWheelSpinBox


class _ClickablePreviewLabel(QLabel):
    clicked = Signal()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class _EstimateSignals(QObject):
    done = Signal(int, object)  # token, estimated_bytes | None


class _EstimateRunnable(QRunnable):
    def __init__(
        self,
        token: int,
        task: ConversionTask,
        options_snapshot: dict[str, Any],
        signals: _EstimateSignals,
    ) -> None:
        super().__init__()
        self.token = token
        self.task = task
        self.options_snapshot = options_snapshot
        self.signals = signals

    def run(self) -> None:
        est = estimate_image_output_size(
            path=self.task.file_info.path,
            detected_format=self.task.file_info.detected_format,
            target_format=self.task.target_format,
            options=self.options_snapshot,
        )
        self.signals.done.emit(self.token, est)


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

                def _on_slide(
                    v: int, k: str = spec.key, vl: QLabel = val_lbl, suf: str = spec.suffix
                ) -> None:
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
                if "password" in spec.key:
                    edit.setEchoMode(QLineEdit.EchoMode.Password)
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
    preset_selected = Signal(str, str, dict)  # task_id, target_format, options

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("PanelCard")
        self._current_task: ConversionTask | None = None
        self._current_specs: list[OptionSpec] = []
        self._current_preview: PreviewResult | None = None
        self._same_format_count: int = 0
        self._presets: list[QuickPreset] = []

        self._est_pool = QThreadPool(self)
        self._est_pool.setMaxThreadCount(1)
        self._est_signals = _EstimateSignals(self)
        self._est_signals.done.connect(self._on_estimate_done)
        self._est_token = 0
        self._est_timer = QTimer(self)
        self._est_timer.setSingleShot(True)
        self._est_timer.setInterval(260)
        self._est_timer.timeout.connect(self._run_size_estimate)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(10)

        self.header_label = QLabel()
        self.header_label.setObjectName("SectionHeader")
        outer.addWidget(self.header_label)

        self.file_meta_label = QLabel()
        self.file_meta_label.setObjectName("MutedText")
        self.file_meta_label.setWordWrap(True)
        outer.addWidget(self.file_meta_label)

        # Quick Presets row
        self.preset_row_widget = QWidget()
        preset_row = QHBoxLayout(self.preset_row_widget)
        preset_row.setContentsMargins(0, 0, 0, 0)
        preset_row.setSpacing(6)
        self.preset_lbl = QLabel()
        self.preset_lbl.setObjectName("MutedText")
        self.preset_combo = NoWheelComboBox()
        self.preset_combo.currentIndexChanged.connect(self._on_preset_chosen)
        preset_row.addWidget(self.preset_lbl)
        preset_row.addWidget(self.preset_combo, stretch=1)
        self.preset_row_widget.setVisible(False)
        outer.addWidget(self.preset_row_widget)

        # File preview box (clickable for Lightbox enlarge)
        self.preview_box = QFrame()
        self.preview_box.setObjectName("PreviewBox")
        preview_layout = QVBoxLayout(self.preview_box)
        preview_layout.setContentsMargins(8, 8, 8, 8)
        preview_layout.setSpacing(0)

        self.preview_image_label = _ClickablePreviewLabel()
        self.preview_image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_image_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self.preview_image_label.setStyleSheet("background: transparent;")
        self.preview_image_label.clicked.connect(self._open_lightbox)
        preview_layout.addWidget(self.preview_image_label)

        self.preview_text_edit = QPlainTextEdit()
        self.preview_text_edit.setObjectName("PreviewText")
        self.preview_text_edit.setReadOnly(True)
        self.preview_text_edit.setMaximumHeight(120)
        self.preview_text_edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        preview_layout.addWidget(self.preview_text_edit)

        self.preview_box.setVisible(False)
        outer.addWidget(self.preview_box)

        # Live estimated output size label (for images)
        self.estimate_label = QLabel()
        self.estimate_label.setStyleSheet(
            "color: #6CCB5F; font-size: 11px; font-weight: 500; background: transparent;"
        )
        self.estimate_label.setVisible(False)
        outer.addWidget(self.estimate_label)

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

    def stop_background_jobs(self) -> None:
        self._est_timer.stop()
        self._est_pool.waitForDone(1500)

    def show_empty(self) -> None:
        self._est_timer.stop()
        self._current_task = None
        self._current_specs = []
        self._current_preview = None
        self._presets = []
        self.header_label.setText(tr("options.title"))
        self.file_meta_label.setText(tr("options.empty_selection"))
        self.preset_row_widget.setVisible(False)
        self.preview_box.setVisible(False)
        self.estimate_label.setVisible(False)
        self.form.load_specs([], {})
        if self.form._layout.count() > 0:
            w = self.form._layout.itemAt(0).widget()
            if w:
                w.setVisible(False)
        self.apply_same_btn.setVisible(False)
        self.convert_this_btn.setVisible(False)

    def set_convert_enabled(self, enabled: bool) -> None:
        self.convert_this_btn.setEnabled(enabled)
        self.apply_same_btn.setEnabled(enabled)
        self.preset_combo.setEnabled(enabled)

    def set_preview(self, task_id: str, result: PreviewResult | None) -> None:
        if self._current_task is None or self._current_task.task_id != task_id:
            return
        self._current_preview = result
        if result is None or result.kind == "none":
            self.preview_box.setVisible(False)
            return

        if result.kind == "image" and result.image_bytes:
            pixmap = QPixmap()
            if pixmap.loadFromData(result.image_bytes):
                max_w = max(240, self.width() - 52)
                max_h = 140
                scaled = pixmap.scaled(
                    max_w,
                    max_h,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self.preview_image_label.setPixmap(scaled)
                self.preview_image_label.setToolTip(tr("options.preview_click_hint"))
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

        target_display = (
            tr("queue.target_extract")
            if task.target_format == "extract"
            else task.target_format.upper()
        )
        self.header_label.setText(
            f"{tr('options.title')} — {task.file_info.detected_format.upper()} → {target_display}"
        )
        tags = " • ".join(task.file_info.summary_tags())
        self.file_meta_label.setText(f"{task.file_info.name}\n{tags}")

        # Populate quick presets for this file category
        self._presets = get_presets_for_file(task.file_info)
        self.preset_lbl.setText(tr("options.preset_label"))
        self.preset_combo.blockSignals(True)
        self.preset_combo.clear()
        self.preset_combo.addItem(tr("options.preset_choose"), "")
        for p in self._presets:
            self.preset_combo.addItem(tr(p.label_key), p.preset_id)
        self.preset_combo.setCurrentIndex(0)
        self.preset_combo.blockSignals(False)
        self.preset_row_widget.setVisible(bool(self._presets))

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
        self._schedule_size_estimate()

    def retranslate_ui(self) -> None:
        if self._current_task is None:
            self.show_empty()
        else:
            self.show_task(self._current_task, self._current_specs, self._same_format_count)

    def _schedule_size_estimate(self) -> None:
        self._est_timer.stop()
        if (
            self._current_task is None
            or self._current_task.file_info.category != FileCategory.IMAGE
            or self._current_task.target_format.lower() not in ("jpg", "webp", "png")
        ):
            self.estimate_label.setVisible(False)
            return
        self._est_timer.start()

    def _run_size_estimate(self) -> None:
        if self._current_task is None:
            return
        self._est_token += 1
        runnable = _EstimateRunnable(
            token=self._est_token,
            task=self._current_task,
            options_snapshot=dict(self._current_task.options),
            signals=self._est_signals,
        )
        self._est_pool.start(runnable)

    def _on_estimate_done(self, token: int, est_bytes: object) -> None:
        if token != self._est_token or self._current_task is None:
            return
        if not isinstance(est_bytes, int) or est_bytes <= 0:
            self.estimate_label.setVisible(False)
            return
        src_bytes = self._current_task.file_info.size_bytes
        if src_bytes > 0:
            pct = int(round((est_bytes - src_bytes) / src_bytes * 100.0))
            sign = "+" if pct > 0 else ""
            delta = f"{sign}{pct}%"
            color = "#6CCB5F" if pct <= 0 else "#F59E0B"
        else:
            delta = "—"
            color = "#9A9A9A"
        self.estimate_label.setStyleSheet(
            f"color: {color}; font-size: 11px; font-weight: 500; background: transparent;"
        )
        self.estimate_label.setText(
            tr("options.estimated_size", size=format_size_bytes(est_bytes), delta=delta)
        )
        self.estimate_label.setVisible(True)

    def _open_lightbox(self) -> None:
        if self._current_task is None or self._current_preview is None:
            return
        if self._current_preview.kind != "image":
            return
        dlg = PreviewLightboxDialog(
            file_info=self._current_task.file_info,
            fallback_preview=self._current_preview,
            parent=self,
        )
        dlg.exec()

    def _on_preset_chosen(self, index: int) -> None:
        if self._current_task is None or index <= 0:
            return
        preset_id = str(self.preset_combo.currentData())
        for p in self._presets:
            if p.preset_id == preset_id:
                self.preset_selected.emit(
                    self._current_task.task_id, p.target_format, dict(p.options)
                )
                break

    def _on_form_changed(self, new_opts: dict[str, Any]) -> None:
        if self._current_task is not None:
            self._current_task.options = new_opts
            self.options_updated.emit(self._current_task.task_id, new_opts)
            self._schedule_size_estimate()

    def _on_apply_same_clicked(self) -> None:
        if self._current_task is not None:
            self.apply_to_same_format_requested.emit(self._current_task.task_id)

    def _on_convert_this_clicked(self) -> None:
        if self._current_task is not None:
            self.convert_this_requested.emit(self._current_task.task_id)
