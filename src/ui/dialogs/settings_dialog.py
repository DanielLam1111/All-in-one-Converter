from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)
from ui.widgets.no_wheel import NoWheelComboBox, NoWheelSpinBox

from app.config import AppSettings, get_app_data_dir
from core.ffmpeg_utils import find_ffmpeg
from i18n.tooltips import get_choice_tooltip, get_option_tooltip
from i18n.translator import get_translator, tr
from ui.dialogs.ffmpeg_download_dialog import FFmpegDownloadDialog
from ui.icon_generator import ensure_ico_file
from win_integration.context_menu import (
    install_context_menu,
    is_context_menu_installed,
    uninstall_context_menu,
)


class SettingsDialog(QDialog):
    def __init__(self, settings: AppSettings, parent=None) -> None:
        super().__init__(parent)
        self._settings = replace(settings)
        self.setWindowTitle(tr("settings.title"))
        self.setMinimumWidth(600)

        root = QVBoxLayout(self)
        root.setSpacing(14)
        root.setContentsMargins(18, 18, 18, 18)

        # 1. General & Appearance
        gen_group = QGroupBox(tr("settings.general_group"))
        gen_form = QFormLayout(gen_group)
        gen_form.setSpacing(10)

        self.lang_combo = NoWheelComboBox()
        for code, full_name, _short in get_translator().available_languages():
            self.lang_combo.addItem(full_name, code)
        idx = self.lang_combo.findData(self._settings.language)
        if idx >= 0:
            self.lang_combo.setCurrentIndex(idx)
        gen_form.addRow(tr("settings.language"), self.lang_combo)

        self.theme_combo = NoWheelComboBox()
        self.theme_combo.addItem(tr("settings.theme_dark"), "dark")
        self.theme_combo.set_item_tooltip(0, get_choice_tooltip("theme", "dark", tr("settings.theme_dark")))
        self.theme_combo.addItem(tr("settings.theme_light"), "light")
        self.theme_combo.set_item_tooltip(1, get_choice_tooltip("theme", "light", tr("settings.theme_light")))
        self.theme_combo.set_base_tooltip(get_option_tooltip("theme", tr("settings.theme")))
        idx = self.theme_combo.findData(self._settings.theme)
        if idx >= 0:
            self.theme_combo.setCurrentIndex(idx)
        gen_form.addRow(tr("settings.theme"), self.theme_combo)

        self.updates_cb = QCheckBox(tr("settings.check_updates"))
        self.updates_cb.setChecked(self._settings.check_updates)
        self.updates_cb.setToolTip(get_option_tooltip("check_updates", tr("settings.check_updates")))
        gen_form.addRow("", self.updates_cb)
        root.addWidget(gen_group)

        # 2. Conversion & Performance
        conv_group = QGroupBox(tr("settings.conversion_group"))
        conv_form = QFormLayout(conv_group)
        conv_form.setSpacing(10)

        self.workers_spin = NoWheelSpinBox()
        self.workers_spin.setRange(1, 8)
        self.workers_spin.setValue(self._settings.max_workers)
        self.workers_spin.setToolTip(get_option_tooltip("max_workers", tr("settings.max_workers")))
        conv_form.addRow(tr("settings.max_workers"), self.workers_spin)

        self.conflict_combo = NoWheelComboBox()
        for idx, (c_val, c_key) in enumerate(
            [
                ("rename", "settings.conflict_rename"),
                ("overwrite", "settings.conflict_overwrite"),
                ("skip", "settings.conflict_skip"),
            ]
        ):
            self.conflict_combo.addItem(tr(c_key), c_val)
            self.conflict_combo.set_item_tooltip(idx, get_choice_tooltip("conflict_policy", c_val, tr(c_key)))
        self.conflict_combo.set_base_tooltip(
            get_option_tooltip("conflict_policy", tr("settings.conflict_policy"))
        )
        idx = self.conflict_combo.findData(self._settings.conflict_policy)
        if idx >= 0:
            self.conflict_combo.setCurrentIndex(idx)
        conv_form.addRow(tr("settings.conflict_policy"), self.conflict_combo)

        self.naming_edit = QLineEdit(self._settings.naming_template)
        self.naming_edit.setPlaceholderText(tr("settings.naming_template_ph"))
        self.naming_edit.setToolTip(
            get_option_tooltip("naming_template", tr("settings.naming_template"))
        )
        conv_form.addRow(tr("settings.naming_template"), self.naming_edit)

        ffmpeg_row = QHBoxLayout()
        self.ffmpeg_edit = QLineEdit(self._settings.ffmpeg_path)
        self.ffmpeg_edit.textChanged.connect(self._update_ffmpeg_status)
        browse_ff = QPushButton(tr("settings.browse"))
        browse_ff.clicked.connect(self._browse_ffmpeg)
        self.download_ff_btn = QPushButton(tr("settings.ffmpeg_download"))
        self.download_ff_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.download_ff_btn.clicked.connect(self._download_ffmpeg)
        ffmpeg_row.addWidget(self.ffmpeg_edit, stretch=1)
        ffmpeg_row.addWidget(browse_ff)
        ffmpeg_row.addWidget(self.download_ff_btn)
        conv_form.addRow(tr("settings.ffmpeg_path"), ffmpeg_row)

        self.ffmpeg_status_label = QLabel()
        self.ffmpeg_status_label.setObjectName("HelpText")
        self.ffmpeg_status_label.setWordWrap(True)
        conv_form.addRow(self.ffmpeg_status_label)
        root.addWidget(conv_group)

        # 3. Windows Right-Click Context Menu
        win_group = QGroupBox(tr("settings.windows_group"))
        win_layout = QVBoxLayout(win_group)
        win_layout.setSpacing(10)

        self.ctx_status_label = QLabel()
        self.ctx_status_label.setWordWrap(True)
        win_layout.addWidget(self.ctx_status_label)

        ctx_btn_row = QHBoxLayout()
        self.install_ctx_btn = QPushButton(tr("settings.ctx_install"))
        self.install_ctx_btn.setObjectName("PrimaryButton")
        self.install_ctx_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.install_ctx_btn.clicked.connect(self._install_ctx)

        self.uninstall_ctx_btn = QPushButton(tr("settings.ctx_uninstall"))
        self.uninstall_ctx_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.uninstall_ctx_btn.clicked.connect(self._uninstall_ctx)

        ctx_btn_row.addWidget(self.install_ctx_btn)
        ctx_btn_row.addWidget(self.uninstall_ctx_btn)
        ctx_btn_row.addStretch()
        win_layout.addLayout(ctx_btn_row)
        root.addWidget(win_group)

        # Footer buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton(tr("settings.close"))
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton(tr("settings.save"))
        save_btn.setObjectName("PrimaryButton")
        save_btn.clicked.connect(self._save_and_accept)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        root.addLayout(btn_row)

        self._update_ffmpeg_status()
        self._update_ctx_status()

    def result_settings(self) -> AppSettings:
        return self._settings

    def _browse_ffmpeg(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            tr("settings.ffmpeg_path"),
            "",
            "FFmpeg (ffmpeg.exe);;All Files (*.*)",
        )
        if file_path:
            self.ffmpeg_edit.setText(file_path)

    def _download_ffmpeg(self) -> None:
        dlg = FFmpegDownloadDialog(parent=self)
        if dlg.exec() and dlg.installed_path:
            self.ffmpeg_edit.setText("")
            self._update_ffmpeg_status()

    def _update_ffmpeg_status(self) -> None:
        found = find_ffmpeg(self.ffmpeg_edit.text().strip())
        if found:
            self.ffmpeg_status_label.setText(tr("settings.ffmpeg_status_found", path=found))
            self.ffmpeg_status_label.setStyleSheet("color: #10B981; font-size: 11px;")
        else:
            self.ffmpeg_status_label.setText(tr("settings.ffmpeg_status_missing"))
            self.ffmpeg_status_label.setStyleSheet("color: #F59E0B; font-size: 11px;")

    def _update_ctx_status(self) -> None:
        installed = is_context_menu_installed()
        if installed:
            self.ctx_status_label.setText(tr("settings.ctx_status_installed"))
            self.ctx_status_label.setStyleSheet("color: #10B981;")
            self.uninstall_ctx_btn.setEnabled(True)
        else:
            self.ctx_status_label.setText(tr("settings.ctx_status_not_installed"))
            self.ctx_status_label.setStyleSheet("color: #94A3B8;")
            self.uninstall_ctx_btn.setEnabled(False)

    def _install_ctx(self) -> None:
        try:
            if getattr(sys, "frozen", False):
                icon_path = sys.executable
            else:
                ico_file = ensure_ico_file(get_app_data_dir() / "app.ico")
                icon_path = str(ico_file) if ico_file.is_file() else None

            install_context_menu(
                label=tr("settings.ctx_menu_label"),
                icon_path=icon_path,
            )
            self._update_ctx_status()
            QMessageBox.information(self, tr("settings.title"), tr("settings.ctx_install_ok"))
        except Exception as exc:
            QMessageBox.critical(
                self, tr("settings.title"), tr("settings.ctx_error", error=str(exc))
            )

    def _uninstall_ctx(self) -> None:
        try:
            uninstall_context_menu()
            self._update_ctx_status()
            QMessageBox.information(self, tr("settings.title"), tr("settings.ctx_uninstall_ok"))
        except Exception as exc:
            QMessageBox.critical(
                self, tr("settings.title"), tr("settings.ctx_error", error=str(exc))
            )

    def _save_and_accept(self) -> None:
        self._settings.language = str(self.lang_combo.currentData())
        self._settings.theme = str(self.theme_combo.currentData())
        self._settings.check_updates = bool(self.updates_cb.isChecked())
        self._settings.max_workers = int(self.workers_spin.value())
        self._settings.conflict_policy = str(self.conflict_combo.currentData())
        self._settings.naming_template = self.naming_edit.text().strip() or "{name}"
        self._settings.ffmpeg_path = self.ffmpeg_edit.text().strip()
        self.accept()
