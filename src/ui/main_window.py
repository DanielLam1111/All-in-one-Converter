from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import subprocess
import webbrowser

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import (
    QDragEnterEvent,
    QDragLeaveEvent,
    QDropEvent,
    QKeySequence,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.config import APP_VERSION, AppSettings, get_clipboard_save_dir, save_settings
from core.converters import create_default_registry
from core.detector import detect_file
from core.ffmpeg_utils import find_ffmpeg
from core.models import (
    ConversionTask,
    FileCategory,
    TaskStatus,
    default_options_from_specs,
)
from core.preview import PreviewResult
from core.updater import AsyncUpdateChecker
from core.worker import ConversionWorkerManager
from i18n.tooltips import format_tooltip_html, get_choice_tooltip, get_option_tooltip
from i18n.translator import get_translator, tr
from ui.dialogs.ffmpeg_download_dialog import FFmpegDownloadDialog
from ui.dialogs.merge_dialog import MergeDialog
from ui.dialogs.settings_dialog import SettingsDialog
from ui.icon_generator import create_app_icon, render_app_pixmap
from ui.preview_loader import AsyncPreviewLoader
from ui.styles import get_stylesheet
from ui.widgets.drop_zone import DropZoneWidget
from ui.widgets.history_drawer import (
    HistoryDrawerWidget,
    HistoryEntry,
    copy_file_to_clipboard,
    format_size_delta,
)
from ui.widgets.no_wheel import NoWheelComboBox
from ui.widgets.options_panel import OptionsPanel
from ui.widgets.queue_item import QueueItemWidget


def _apply_win11_titlebar_theme(window: QMainWindow, dark: bool) -> None:
    """Sync native Windows 11 title bar with Dark/Light mode via DWM API."""
    if os.name != "nt":
        return
    try:
        import ctypes

        hwnd = int(window.winId())
        value = ctypes.c_int(1 if dark else 0)
        # DWMWA_USE_IMMERSIVE_DARK_MODE = 20 (Win10 2004+ / Win11)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, 20, ctypes.byref(value), ctypes.sizeof(value)
        )
    except Exception:
        pass


def _reveal_in_explorer(path: Path) -> None:
    try:
        if os.name == "nt":
            if path.is_file():
                subprocess.Popen(["explorer", "/select,", str(path)])
            elif path.is_dir():
                os.startfile(str(path))
    except Exception:
        pass


class MainWindow(QMainWindow):
    def __init__(self, settings: AppSettings) -> None:
        super().__init__()
        self.settings = settings
        self.registry = create_default_registry()
        self.worker_manager = ConversionWorkerManager(
            self.registry, max_workers=self.settings.max_workers, parent=self
        )
        self._tasks: list[ConversionTask] = []
        self._item_widgets: dict[str, QueueItemWidget] = {}
        self._previews: dict[str, PreviewResult] = {}
        self.preview_loader = AsyncPreviewLoader(self)
        self.preview_loader.preview_ready.connect(self._on_preview_ready)
        self._last_output_path: Path | None = None
        self._last_delta_text: str = ""
        self._update_url: str = ""
        self._update_version: str = ""
        self._active_batch_tasks: list[ConversionTask] = []
        self._remove_on_success: bool = False
        self._batch_total = 0
        self._batch_done = 0
        self._batch_ok = 0
        self._batch_fail = 0
        self.update_checker = AsyncUpdateChecker(self)
        self.update_checker.update_available.connect(self._on_update_available)

        self.setWindowTitle(tr("app.title"))
        self.setWindowIcon(create_app_icon())
        self.resize(self.settings.window_width, self.settings.window_height)
        self.setMinimumSize(860, 560)
        self.setAcceptDrops(True)

        self._build_ui()
        self._setup_shortcuts()
        self._connect_worker_signals()
        self._apply_theme_and_language()
        self._refresh_ffmpeg_banner()
        self._refresh_queue_state()

        if self.settings.check_updates and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            QTimer.singleShot(1500, lambda: self.update_checker.start_check(APP_VERSION))

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ── Top Toolbar ───────────────────────────────────────────────────────
        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(16, 10, 16, 10)
        top_layout.setSpacing(10)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(render_app_pixmap(34))
        icon_lbl.setFixedSize(34, 34)
        top_layout.addWidget(icon_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(0)
        self.app_title_lbl = QLabel()
        self.app_title_lbl.setObjectName("AppTitle")
        self.app_subtitle_lbl = QLabel()
        self.app_subtitle_lbl.setObjectName("AppSubtitle")
        title_col.addWidget(self.app_title_lbl)
        title_col.addWidget(self.app_subtitle_lbl)
        top_layout.addLayout(title_col)

        top_layout.addStretch()

        self.add_files_btn = QPushButton()
        self.add_files_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_files_btn.clicked.connect(self._browse_files)

        self.add_folder_btn = QPushButton()
        self.add_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_folder_btn.clicked.connect(self._browse_folder)

        self.paste_btn = QPushButton()
        self.paste_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.paste_btn.clicked.connect(self.paste_from_clipboard)

        self.clear_btn = QPushButton()
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.clicked.connect(self._clear_queue)

        self.history_btn = QPushButton()
        self.history_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.history_btn.clicked.connect(self._toggle_history_drawer)

        self.lang_combo = NoWheelComboBox()
        self.lang_combo.setFixedWidth(86)
        self.lang_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        for idx, (code, full_name, short) in enumerate(get_translator().available_languages()):
            self.lang_combo.addItem(short, code)
            self.lang_combo.set_item_tooltip(idx, format_tooltip_html(full_name, code))
        lang_idx = self.lang_combo.findData(self.settings.language)
        if lang_idx >= 0:
            self.lang_combo.setCurrentIndex(lang_idx)
        self.lang_combo.currentIndexChanged.connect(self._on_language_combo_changed)

        self.settings_btn = QPushButton()
        self.settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_btn.clicked.connect(self._open_settings)

        top_layout.addWidget(self.add_files_btn)
        top_layout.addWidget(self.add_folder_btn)
        top_layout.addWidget(self.paste_btn)
        top_layout.addWidget(self.clear_btn)
        top_layout.addWidget(self.history_btn)
        top_layout.addWidget(self.lang_combo)
        top_layout.addWidget(self.settings_btn)
        main_layout.addWidget(top_bar)

        # ── FFmpeg Missing Banner ─────────────────────────────────────────────
        self.ffmpeg_banner = QFrame()
        self.ffmpeg_banner.setObjectName("WarningBanner")
        banner_layout = QHBoxLayout(self.ffmpeg_banner)
        banner_layout.setContentsMargins(14, 6, 14, 6)
        self.ffmpeg_banner_lbl = QLabel()
        self.ffmpeg_banner_lbl.setStyleSheet("color: #FBBF24; font-weight: 500; background: transparent;")
        self.ffmpeg_dl_btn = QPushButton()
        self.ffmpeg_dl_btn.setObjectName("PrimaryButton")
        self.ffmpeg_dl_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ffmpeg_dl_btn.clicked.connect(self._download_ffmpeg_from_banner)
        banner_layout.addWidget(self.ffmpeg_banner_lbl)
        banner_layout.addStretch()
        banner_layout.addWidget(self.ffmpeg_dl_btn)
        self.ffmpeg_banner.setVisible(False)
        main_layout.addWidget(self.ffmpeg_banner)

        # ── GitHub Update Available Banner ────────────────────────────────────
        self.update_banner = QFrame()
        self.update_banner.setObjectName("MergeBar")
        upd_layout = QHBoxLayout(self.update_banner)
        upd_layout.setContentsMargins(14, 6, 14, 6)
        self.update_banner_lbl = QLabel()
        self.update_banner_lbl.setStyleSheet("font-weight: 500; background: transparent;")
        self.update_open_btn = QPushButton()
        self.update_open_btn.setObjectName("PrimaryButton")
        self.update_open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_open_btn.clicked.connect(lambda: webbrowser.open(self._update_url) if self._update_url else None)
        upd_close_btn = QPushButton("✕")
        upd_close_btn.setObjectName("SmallIconButton")
        upd_close_btn.setFixedWidth(26)
        upd_close_btn.clicked.connect(lambda: self.update_banner.setVisible(False))
        upd_layout.addWidget(self.update_banner_lbl)
        upd_layout.addStretch()
        upd_layout.addWidget(self.update_open_btn)
        upd_layout.addWidget(upd_close_btn)
        self.update_banner.setVisible(False)
        main_layout.addWidget(self.update_banner)

        # ── Center Split Workspace ────────────────────────────────────────────
        body_wrap = QWidget()
        body_layout = QVBoxLayout(body_wrap)
        body_layout.setContentsMargins(14, 14, 14, 14)
        body_layout.setSpacing(10)

        self.main_splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter = self.main_splitter

        # Left column: DropZone / Queue + Batch Merge Bar
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 6, 0)
        left_layout.setSpacing(8)

        self.queue_header_lbl = QLabel()
        self.queue_header_lbl.setObjectName("SectionHeader")
        self.queue_header_lbl.setVisible(False)
        left_layout.addWidget(self.queue_header_lbl)

        self.left_stack = QStackedWidget()
        self.drop_zone = DropZoneWidget()
        self.drop_zone.browse_clicked.connect(self._browse_files)

        self.queue_list = QListWidget()
        self.queue_list.setSpacing(4)
        self.queue_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.queue_list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.queue_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.queue_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.queue_list.model().rowsMoved.connect(self._on_queue_rows_moved)
        self.queue_list.currentRowChanged.connect(self._on_queue_selection_changed)

        self.left_stack.addWidget(self.drop_zone)
        self.left_stack.addWidget(self.queue_list)
        left_layout.addWidget(self.left_stack, stretch=1)

        # Batch Merge Action Bar (auto-appears when 2+ compatible files exist)
        self.merge_bar = QFrame()
        self.merge_bar.setObjectName("MergeBar")
        merge_layout = QHBoxLayout(self.merge_bar)
        merge_layout.setContentsMargins(10, 8, 10, 8)
        merge_layout.setSpacing(8)

        self.merge_bar_lbl = QLabel()
        self.merge_bar_lbl.setStyleSheet("font-weight: 600; font-size: 12px; background: transparent;")
        merge_layout.addWidget(self.merge_bar_lbl)

        self.merge_img_pdf_btn = QPushButton()
        self.merge_img_pdf_btn.setObjectName("MergeActionButton")
        self.merge_img_pdf_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.merge_img_pdf_btn.clicked.connect(lambda: self._open_merge_dialog("images_to_pdf"))

        self.merge_img_gif_btn = QPushButton()
        self.merge_img_gif_btn.setObjectName("MergeActionButton")
        self.merge_img_gif_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.merge_img_gif_btn.clicked.connect(lambda: self._open_merge_dialog("images_to_gif"))

        self.merge_pdfs_btn = QPushButton()
        self.merge_pdfs_btn.setObjectName("MergeActionButton")
        self.merge_pdfs_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.merge_pdfs_btn.clicked.connect(lambda: self._open_merge_dialog("merge_pdfs"))

        self.merge_pack_btn = QPushButton()
        self.merge_pack_btn.setObjectName("MergeActionButton")
        self.merge_pack_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.merge_pack_btn.clicked.connect(lambda: self._open_merge_dialog("pack_archive"))

        merge_layout.addWidget(self.merge_img_pdf_btn)
        merge_layout.addWidget(self.merge_img_gif_btn)
        merge_layout.addWidget(self.merge_pdfs_btn)
        merge_layout.addWidget(self.merge_pack_btn)
        merge_layout.addStretch()
        self.merge_bar.setVisible(False)
        left_layout.addWidget(self.merge_bar)

        # Recent Conversions History Drawer (toggled via top bar History button)
        self.history_drawer = HistoryDrawerWidget()
        self.history_drawer.copy_file_requested.connect(self._on_history_copy_file)
        self.history_drawer.open_folder_requested.connect(_reveal_in_explorer)
        self.history_drawer.close_requested.connect(lambda: self.history_drawer.setVisible(False))
        self.history_drawer.setVisible(False)
        left_layout.addWidget(self.history_drawer)

        # Right column: Dynamic Options Panel
        self.options_panel = OptionsPanel()
        self.options_panel.setMinimumWidth(310)
        self.options_panel.apply_to_same_format_requested.connect(
            self._apply_options_to_same_format
        )
        self.options_panel.convert_this_requested.connect(self._convert_single_task)
        self.options_panel.preset_selected.connect(self._on_preset_selected)

        splitter.addWidget(left_widget)
        splitter.addWidget(self.options_panel)
        splitter.setStretchFactor(0, 65)
        splitter.setStretchFactor(1, 35)
        splitter.setSizes(self.settings.splitter_sizes)

        body_layout.addWidget(splitter)
        main_layout.addWidget(body_wrap, stretch=1)

        # ── Footer Bar ────────────────────────────────────────────────────────
        footer = QFrame()
        footer.setObjectName("FooterBar")
        footer_outer = QVBoxLayout(footer)
        footer_outer.setContentsMargins(16, 10, 16, 12)
        footer_outer.setSpacing(8)

        # Output location row
        out_row = QHBoxLayout()
        out_row.setSpacing(8)

        self.output_lbl = QLabel()
        self.output_lbl.setStyleSheet("font-weight: 500; background: transparent;")
        out_row.addWidget(self.output_lbl)

        self.output_mode_combo = NoWheelComboBox()
        self.output_mode_combo.setFixedWidth(180)
        self.output_mode_combo.addItem("", "same_dir")
        self.output_mode_combo.addItem("", "custom_dir")
        idx = self.output_mode_combo.findData(self.settings.output_mode)
        if idx >= 0:
            self.output_mode_combo.setCurrentIndex(idx)
        self.output_mode_combo.currentIndexChanged.connect(self._on_output_mode_changed)
        out_row.addWidget(self.output_mode_combo)

        self.custom_dir_lbl = QLabel(self.settings.custom_output_dir)
        self.custom_dir_lbl.setObjectName("MutedText")
        out_row.addWidget(self.custom_dir_lbl)

        self.browse_dir_btn = QPushButton()
        self.browse_dir_btn.clicked.connect(self._browse_output_dir)
        out_row.addWidget(self.browse_dir_btn)
        out_row.addStretch()

        footer_outer.addLayout(out_row)

        # Progress & Action row
        action_row = QHBoxLayout()
        action_row.setSpacing(12)

        self.status_lbl = QLabel()
        self.status_lbl.setObjectName("MutedText")
        action_row.addWidget(self.status_lbl)

        self.overall_progress = QProgressBar()
        self.overall_progress.setRange(0, 100)
        self.overall_progress.setValue(0)
        self.overall_progress.setFixedHeight(12)
        action_row.addWidget(self.overall_progress, stretch=1)

        self.open_folder_btn = QPushButton()
        self.open_folder_btn.setVisible(False)
        self.open_folder_btn.clicked.connect(self._open_last_output_folder)
        action_row.addWidget(self.open_folder_btn)

        self.convert_selected_btn = QPushButton()
        self.convert_selected_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.convert_selected_btn.clicked.connect(self._on_convert_selected_clicked)
        action_row.addWidget(self.convert_selected_btn)

        self.convert_btn = QPushButton()
        self.convert_btn.setObjectName("PrimaryButton")
        self.convert_btn.setMinimumWidth(140)
        self.convert_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.convert_btn.clicked.connect(self._on_convert_or_cancel)
        action_row.addWidget(self.convert_btn)

        footer_outer.addLayout(action_row)
        main_layout.addWidget(footer)

    def _setup_shortcuts(self) -> None:
        self._paste_shortcut = QShortcut(QKeySequence.StandardKey.Paste, self)
        self._paste_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._paste_shortcut.activated.connect(self._on_paste_shortcut)

        self._delete_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Delete), self)
        self._delete_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._delete_shortcut.activated.connect(self._on_delete_shortcut)

        self._convert_shortcut = QShortcut(QKeySequence("Ctrl+Return"), self)
        self._convert_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._convert_shortcut.activated.connect(self._on_convert_shortcut)

        self._cancel_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self._cancel_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._cancel_shortcut.activated.connect(self._on_cancel_shortcut)

    def _is_focus_in_text_input(self) -> bool:
        focus = QApplication.focusWidget()
        return isinstance(focus, (QLineEdit, QPlainTextEdit, QSpinBox)) and not getattr(
            focus, "isReadOnly", lambda: False
        )()

    def _on_paste_shortcut(self) -> None:
        if self._is_focus_in_text_input():
            return
        self.paste_from_clipboard()

    def _on_delete_shortcut(self) -> None:
        if self._is_focus_in_text_input() or self.worker_manager.is_running:
            return
        row = self.queue_list.currentRow()
        if 0 <= row < len(self._tasks):
            self._remove_task(self._tasks[row].task_id)

    def _on_convert_shortcut(self) -> None:
        if not self.worker_manager.is_running and self.convert_btn.isEnabled():
            self._on_convert_or_cancel()

    def _on_cancel_shortcut(self) -> None:
        if self.worker_manager.is_running:
            self.worker_manager.cancel_all()

    def paste_from_clipboard(self) -> int:
        if self.worker_manager.is_running:
            return 0
        clipboard = QApplication.clipboard()
        if clipboard is None:
            return 0
        mime = clipboard.mimeData()
        if mime is None:
            return 0

        pasted_paths: list[Path] = []

        # 1. Copied files/folders from Windows Explorer
        if mime.hasUrls():
            for url in mime.urls():
                if url.isLocalFile():
                    p = Path(url.toLocalFile())
                    if p.exists():
                        pasted_paths.append(p)

        # 2. Copied image / screenshot (e.g. Win+Shift+S or browser "Copy image")
        if not pasted_paths and mime.hasImage():
            qimg = clipboard.image()
            if not qimg.isNull():
                clip_dir = get_clipboard_save_dir()
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:19]
                img_path = clip_dir / f"clipboard_{stamp}.png"
                if qimg.save(str(img_path), "PNG"):
                    pasted_paths.append(img_path)

        # 3. Copied file path(s) as text (e.g. Explorer "Copy as path")
        if not pasted_paths and mime.hasText():
            for raw_line in mime.text().splitlines():
                cleaned = raw_line.strip().strip('"').strip("'")
                if not cleaned:
                    continue
                try:
                    p = Path(cleaned)
                    if p.exists():
                        pasted_paths.append(p)
                except OSError:
                    continue

        if pasted_paths:
            before = len(self._tasks)
            self.add_paths(pasted_paths)
            added = max(len(self._tasks) - before, len(pasted_paths))
            self.status_lbl.setText(tr("footer.pasted_notice", count=added))
            return added

        self.status_lbl.setText(tr("footer.clipboard_empty"))
        return 0

    def _connect_worker_signals(self) -> None:
        sig = self.worker_manager.signals
        sig.task_started.connect(self._on_task_started)
        sig.task_progress.connect(self._on_task_progress)
        sig.task_eta.connect(self._on_task_eta)
        sig.task_finished.connect(self._on_task_finished)
        sig.task_failed.connect(self._on_task_failed)
        sig.task_cancelled.connect(self._on_task_cancelled)
        sig.batch_finished.connect(self._on_batch_finished)

    # ── Drag & Drop ───────────────────────────────────────────────────────────

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.drop_zone.set_drag_over(True)
        else:
            event.ignore()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        self.drop_zone.set_drag_over(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        self.drop_zone.set_drag_over(False)
        urls = event.mimeData().urls()
        paths = [u.toLocalFile() for u in urls if u.isLocalFile()]
        if paths:
            self.add_paths(paths)
            event.acceptProposedAction()

    # ── Adding & Managing Queue ───────────────────────────────────────────────

    def add_paths(self, paths: list[str | Path]) -> None:
        expanded: list[Path] = []
        for raw in paths:
            p = Path(raw)
            if p.is_file():
                expanded.append(p.resolve())
            elif p.is_dir():
                for child in sorted(p.iterdir()):
                    if child.is_file():
                        expanded.append(child.resolve())

        if not expanded:
            return

        existing_paths = {t.file_info.path for t in self._tasks}
        added_any = False

        for file_path in expanded:
            if file_path in existing_paths:
                continue
            existing_paths.add(file_path)

            info = detect_file(file_path, configured_ffmpeg_path=self.settings.ffmpeg_path)
            targets = self.registry.get_target_formats(info)
            preferred = self.settings.preferred_targets.get(info.detected_format)
            if preferred and preferred in targets:
                default_target = preferred
            else:
                default_target = targets[0] if targets else ""
            specs = self.registry.get_options(info, default_target) if default_target else []
            opts = default_options_from_specs(specs)

            task = ConversionTask(
                file_info=info,
                target_format=default_target,
                options=opts,
            )
            self._tasks.append(task)
            self._append_queue_widget(task, targets)
            self.preview_loader.request_preview(
                task.task_id, info, self.settings.ffmpeg_path
            )
            added_any = True

        if added_any:
            self._refresh_queue_state()
            if self.queue_list.currentRow() < 0 and self.queue_list.count() > 0:
                self.queue_list.setCurrentRow(0)
            else:
                # Refresh "apply to same format" visibility on currently selected item
                self._on_queue_selection_changed(self.queue_list.currentRow())

        # Bring window to front when triggered via Windows right-click IPC
        self.raise_()
        self.activateWindow()

    def _append_queue_widget(self, task: ConversionTask, targets: list[str]) -> None:
        widget = QueueItemWidget(task, targets)
        widget.target_changed.connect(self._on_item_target_changed)
        widget.remove_requested.connect(self._remove_task)
        widget.move_up_requested.connect(lambda tid: self._move_task(tid, -1))
        widget.move_down_requested.connect(lambda tid: self._move_task(tid, +1))
        widget.open_output_requested.connect(self._open_task_output)

        item = QListWidgetItem(self.queue_list)
        item.setData(Qt.ItemDataRole.UserRole, task.task_id)
        item.setSizeHint(widget.sizeHint())
        self.queue_list.addItem(item)
        self.queue_list.setItemWidget(item, widget)
        self._item_widgets[task.task_id] = widget

        cached = self._previews.get(task.task_id)
        if cached and cached.kind == "image" and self._should_show_queue_thumb(task):
            widget.set_thumbnail(cached.image_bytes)

    def _rebuild_queue_list(self, keep_selected_id: str | None = None) -> None:
        self.queue_list.blockSignals(True)
        self.queue_list.clear()
        self._item_widgets.clear()
        select_row = -1
        for idx, task in enumerate(self._tasks):
            targets = self.registry.get_target_formats(task.file_info)
            self._append_queue_widget(task, targets)
            if task.task_id == keep_selected_id:
                select_row = idx
        self.queue_list.blockSignals(False)

        if select_row >= 0:
            self.queue_list.setCurrentRow(select_row)
        elif self.queue_list.count() > 0:
            self.queue_list.setCurrentRow(0)
        else:
            self.options_panel.show_empty()
        self._update_convert_selected_enabled()
        self._refresh_queue_state()

    def _find_task_index(self, task_id: str) -> int:
        for i, t in enumerate(self._tasks):
            if t.task_id == task_id:
                return i
        return -1

    def _remove_task(self, task_id: str) -> None:
        if self.worker_manager.is_running:
            return
        idx = self._find_task_index(task_id)
        if idx < 0:
            return
        self._tasks.pop(idx)
        self._item_widgets.pop(task_id, None)
        self._previews.pop(task_id, None)
        self.queue_list.takeItem(idx)
        self._refresh_queue_state()
        if self._tasks:
            new_row = min(idx, len(self._tasks) - 1)
            self.queue_list.setCurrentRow(new_row)
            self._on_queue_selection_changed(new_row)
        else:
            self.options_panel.show_empty()
        self._update_convert_selected_enabled()

    def _move_task(self, task_id: str, delta: int) -> None:
        if self.worker_manager.is_running:
            return
        idx = self._find_task_index(task_id)
        new_idx = idx + delta
        if idx < 0 or not (0 <= new_idx < len(self._tasks)):
            return
        self._tasks[idx], self._tasks[new_idx] = self._tasks[new_idx], self._tasks[idx]
        self._rebuild_queue_list(keep_selected_id=task_id)

    def _on_queue_rows_moved(self, *_args) -> None:
        if self.worker_manager.is_running:
            return
        by_id = {t.task_id: t for t in self._tasks}
        new_order: list[ConversionTask] = []
        selected_id: str | None = None
        cur_row = self.queue_list.currentRow()
        for row in range(self.queue_list.count()):
            item = self.queue_list.item(row)
            if item is None:
                continue
            tid = str(item.data(Qt.ItemDataRole.UserRole) or "")
            if tid in by_id:
                new_order.append(by_id[tid])
                if row == cur_row:
                    selected_id = tid
        if len(new_order) == len(self._tasks):
            self._tasks = new_order
            # Rebuild on next tick so QListWidget finishes its internal drop cleanup first
            QTimer.singleShot(0, lambda sid=selected_id: self._rebuild_queue_list(keep_selected_id=sid))

    def _clear_queue(self) -> None:
        if self.worker_manager.is_running:
            return
        self._tasks.clear()
        self._item_widgets.clear()
        self._previews.clear()
        self.queue_list.clear()
        self.options_panel.show_empty()
        self.overall_progress.setValue(0)
        self.status_lbl.setText(tr("footer.ready"))
        self.open_folder_btn.setVisible(False)
        self._refresh_queue_state()

    def _on_queue_selection_changed(self, row: int) -> None:
        for i, task in enumerate(self._tasks):
            w = self._item_widgets.get(task.task_id)
            if w is not None:
                w.set_selected(i == row)

        if 0 <= row < len(self._tasks):
            task = self._tasks[row]
            if task.target_format:
                specs = self.registry.get_options(task.file_info, task.target_format)
                same_count = sum(
                    1
                    for t in self._tasks
                    if t.file_info.detected_format == task.file_info.detected_format
                )
                self.options_panel.show_task(task, specs, same_format_count=same_count)
                cached = self._previews.get(task.task_id)
                self.options_panel.set_preview(task.task_id, cached)
                if cached is None:
                    self.preview_loader.request_preview(
                        task.task_id, task.file_info, self.settings.ffmpeg_path
                    )
            else:
                self.options_panel.show_empty()
        else:
            self.options_panel.show_empty()
        self._update_convert_selected_enabled()

    def _should_show_queue_thumb(self, task: ConversionTask) -> bool:
        return (
            task.file_info.category in (FileCategory.IMAGE, FileCategory.VIDEO)
            or task.file_info.detected_format == "pdf"
        )

    def _on_preview_ready(self, task_id: str, result: PreviewResult) -> None:
        idx = self._find_task_index(task_id)
        if idx < 0:
            return
        task = self._tasks[idx]
        self._previews[task_id] = result

        if result.kind == "image" and self._should_show_queue_thumb(task):
            w = self._item_widgets.get(task_id)
            if w is not None:
                w.set_thumbnail(result.image_bytes)

        self.options_panel.set_preview(task_id, result)

    def _on_item_target_changed(self, task_id: str, new_target: str) -> None:
        idx = self._find_task_index(task_id)
        if idx < 0:
            return
        task = self._tasks[idx]
        task.target_format = new_target
        specs = self.registry.get_options(task.file_info, new_target)
        task.options = default_options_from_specs(specs)
        task.status = TaskStatus.PENDING
        task.progress = 0
        task.error_message = ""

        # Remember preferred target format for this source extension
        self.settings.preferred_targets[task.file_info.detected_format] = new_target
        save_settings(self.settings)

        w = self._item_widgets.get(task_id)
        if w:
            w.set_target_format_silent(new_target)
            w.refresh_status()

        # Auto-select the edited row so the dynamic options panel immediately updates
        self.queue_list.setCurrentRow(idx)
        self._on_queue_selection_changed(idx)

    def _on_preset_selected(
        self, task_id: str, target_format: str, preset_options: dict
    ) -> None:
        idx = self._find_task_index(task_id)
        if idx < 0:
            return
        task = self._tasks[idx]
        targets = self.registry.get_target_formats(task.file_info)
        if target_format not in targets:
            return
        task.target_format = target_format
        specs = self.registry.get_options(task.file_info, target_format)
        merged_opts = default_options_from_specs(specs)
        merged_opts.update(preset_options)
        task.options = merged_opts
        task.status = TaskStatus.PENDING
        task.progress = 0
        task.error_message = ""

        self.settings.preferred_targets[task.file_info.detected_format] = target_format
        save_settings(self.settings)

        w = self._item_widgets.get(task_id)
        if w:
            w.set_target_format_silent(target_format)
            w.refresh_status()
        self.queue_list.setCurrentRow(idx)
        self._on_queue_selection_changed(idx)

    def _apply_options_to_same_format(self, source_task_id: str) -> None:
        idx = self._find_task_index(source_task_id)
        if idx < 0:
            return
        src_task = self._tasks[idx]
        src_fmt = src_task.file_info.detected_format
        applied = 0
        for task in self._tasks:
            if task.file_info.detected_format == src_fmt:
                task.target_format = src_task.target_format
                task.options = dict(src_task.options)
                task.status = TaskStatus.PENDING
                task.progress = 0
                w = self._item_widgets.get(task.task_id)
                if w:
                    w.set_target_format_silent(src_task.target_format)
                    w.refresh_status()
                applied += 1
        self.status_lbl.setText(
            tr("options.applied_notice", count=applied, fmt=src_fmt.upper())
        )

    def _refresh_queue_state(self) -> None:
        count = len(self._tasks)
        has_items = count > 0
        self.left_stack.setCurrentIndex(1 if has_items else 0)
        self.queue_header_lbl.setVisible(has_items)
        self.queue_header_lbl.setText(tr("queue.header", count=count))
        self.clear_btn.setEnabled(has_items and not self.worker_manager.is_running)

        convertible = [t for t in self._tasks if t.target_format]
        if not self.worker_manager.is_running:
            self.convert_btn.setEnabled(bool(convertible))
            self._update_convert_selected_enabled()

        # Update Batch Merge Action Bar
        images = [t for t in self._tasks if t.file_info.category == FileCategory.IMAGE]
        pdfs = [t for t in self._tasks if t.file_info.detected_format == "pdf"]

        show_merge = count >= 2 and not self.worker_manager.is_running
        self.merge_bar.setVisible(show_merge)
        if show_merge:
            self.merge_img_pdf_btn.setVisible(len(images) >= 2)
            self.merge_img_pdf_btn.setText(tr("merge.images_to_pdf", count=len(images)))
            self.merge_img_gif_btn.setVisible(len(images) >= 2)
            self.merge_img_gif_btn.setText(tr("merge.images_to_gif", count=len(images)))
            self.merge_pdfs_btn.setVisible(len(pdfs) >= 2)
            self.merge_pdfs_btn.setText(tr("merge.merge_pdfs", count=len(pdfs)))
            self.merge_pack_btn.setVisible(count >= 2)
            self.merge_pack_btn.setText(tr("merge.pack_archive", count=count))

    def _update_convert_selected_enabled(self) -> None:
        row = self.queue_list.currentRow()
        can_convert = (
            not self.worker_manager.is_running
            and 0 <= row < len(self._tasks)
            and bool(self._tasks[row].target_format)
        )
        self.convert_selected_btn.setEnabled(can_convert)

    def _on_convert_selected_clicked(self) -> None:
        if self.worker_manager.is_running:
            return
        row = self.queue_list.currentRow()
        if 0 <= row < len(self._tasks):
            self._convert_single_task(self._tasks[row].task_id)

    def _convert_single_task(self, task_id: str) -> None:
        if self.worker_manager.is_running:
            return
        idx = self._find_task_index(task_id)
        if idx < 0:
            return
        task = self._tasks[idx]
        if not task.target_format:
            return
        self._start_conversion_tasks([task], remove_on_success=True)

    # ── Batch Execution ───────────────────────────────────────────────────────

    def _on_convert_or_cancel(self) -> None:
        if self.worker_manager.is_running:
            self.worker_manager.cancel_all()
            self.convert_btn.setEnabled(False)
            return

        to_run = [t for t in self._tasks if t.target_format]
        if not to_run:
            return
        self._start_conversion_tasks(to_run, remove_on_success=False)

    def _start_conversion_tasks(
        self, to_run: list[ConversionTask], remove_on_success: bool
    ) -> None:
        if not to_run or self.worker_manager.is_running:
            return

        for task in to_run:
            task.status = TaskStatus.PENDING
            task.progress = 0
            task.error_message = ""
            w = self._item_widgets.get(task.task_id)
            if w:
                w.refresh_status()

        for w in self._item_widgets.values():
            w.set_controls_enabled(False)

        self._active_batch_tasks = list(to_run)
        self._remove_on_success = remove_on_success
        self._batch_total = len(to_run)
        self._batch_done = 0
        self._batch_ok = 0
        self._batch_fail = 0
        self._last_output_path = None

        self.overall_progress.setValue(0)
        self.open_folder_btn.setVisible(False)
        self.status_lbl.setText(tr("footer.progress_summary", done=0, total=self._batch_total))

        self.convert_btn.setObjectName("DangerButton")
        self.convert_btn.setText(tr("footer.cancel"))
        self.convert_btn.style().unpolish(self.convert_btn)
        self.convert_btn.style().polish(self.convert_btn)
        self.convert_selected_btn.setEnabled(False)
        self.options_panel.set_convert_enabled(False)
        self.add_files_btn.setEnabled(False)
        self.add_folder_btn.setEnabled(False)
        self.paste_btn.setEnabled(False)
        self.clear_btn.setEnabled(False)
        self.merge_bar.setVisible(False)

        self.worker_manager.start_batch(
            tasks=to_run,
            output_dir=self.settings.resolved_output_dir(),
            conflict_policy=self.settings.conflict_policy,
            ffmpeg_path=self.settings.ffmpeg_path,
            naming_template=self.settings.naming_template,
        )

    def _on_task_started(self, task_id: str) -> None:
        w = self._item_widgets.get(task_id)
        if w:
            w.refresh_status()

    def _on_task_progress(self, task_id: str, pct: int) -> None:
        w = self._item_widgets.get(task_id)
        if w:
            w.refresh_status()
        self._update_overall_progress()

    def _on_task_eta(self, task_id: str, eta_text: str) -> None:
        w = self._item_widgets.get(task_id)
        if w:
            w.set_eta(eta_text)
        if eta_text and self._batch_total > 0:
            self.status_lbl.setText(
                f"{tr('footer.progress_summary', done=self._batch_done, total=self._batch_total)}"
                f"  •  {tr('queue.eta_prefix')} {eta_text}"
            )

    def _on_task_finished(self, task_id: str, outputs: list) -> None:
        self._batch_done += 1
        self._batch_ok += 1
        idx = self._find_task_index(task_id)
        task_obj = self._tasks[idx] if idx >= 0 else None

        if outputs:
            first_out = Path(outputs[0])
            self._last_output_path = first_out
            if task_obj is not None:
                out_size = sum(
                    Path(p).stat().st_size for p in outputs if Path(p).is_file()
                )
                delta_text, _ = format_size_delta(task_obj.file_info.size_bytes, out_size)
                self._last_delta_text = delta_text
                self.history_drawer.add_entry(
                    HistoryEntry(
                        source_name=task_obj.file_info.name,
                        source_size=task_obj.file_info.size_bytes,
                        output_path=first_out,
                        output_size=out_size,
                        source_format=task_obj.file_info.detected_format,
                        target_format=task_obj.target_format,
                    )
                )
                self.history_btn.setText(tr("toolbar.history", count=self.history_drawer.count))

        if self._remove_on_success:
            if idx >= 0:
                self._tasks.pop(idx)
                self._item_widgets.pop(task_id, None)
                self._previews.pop(task_id, None)
                self.queue_list.takeItem(idx)
        else:
            w = self._item_widgets.get(task_id)
            if w:
                w.refresh_status()
        self._update_overall_progress()

    def _on_task_failed(self, task_id: str, _err: str) -> None:
        self._batch_done += 1
        self._batch_fail += 1
        w = self._item_widgets.get(task_id)
        if w:
            w.refresh_status()
        self._update_overall_progress()

    def _on_task_cancelled(self, task_id: str) -> None:
        self._batch_done += 1
        w = self._item_widgets.get(task_id)
        if w:
            w.refresh_status()
        self._update_overall_progress()

    def _update_overall_progress(self) -> None:
        if self._batch_total <= 0 or not self._active_batch_tasks:
            return
        total_pct = sum(t.progress for t in self._active_batch_tasks) / self._batch_total
        self.overall_progress.setValue(int(round(total_pct)))
        self.status_lbl.setText(
            tr("footer.progress_summary", done=self._batch_done, total=self._batch_total)
        )

    def _on_batch_finished(self) -> None:
        for w in self._item_widgets.values():
            w.set_controls_enabled(True)

        self.convert_btn.setObjectName("PrimaryButton")
        self.convert_btn.setText(tr("footer.convert_all"))
        self.convert_btn.setEnabled(True)
        self.convert_btn.style().unpolish(self.convert_btn)
        self.convert_btn.style().polish(self.convert_btn)

        self.options_panel.set_convert_enabled(True)
        self.add_files_btn.setEnabled(True)
        self.add_folder_btn.setEnabled(True)
        self.paste_btn.setEnabled(True)

        if self._remove_on_success and self._batch_ok == 1 and self._batch_fail == 0 and self._last_output_path:
            self.status_lbl.setText(
                tr(
                    "footer.single_done_removed",
                    name=self._last_output_path.name,
                    delta=self._last_delta_text or "",
                )
            )
            if self._tasks:
                new_row = max(0, min(self.queue_list.currentRow(), len(self._tasks) - 1))
                self.queue_list.setCurrentRow(new_row)
                self._on_queue_selection_changed(new_row)
            else:
                self.options_panel.show_empty()
        else:
            self.status_lbl.setText(
                tr("footer.done_summary", ok=self._batch_ok, fail=self._batch_fail)
            )

        if self._last_output_path is not None:
            self.open_folder_btn.setVisible(True)
        self._refresh_queue_state()

    # ── Multi-File Merge Dialog ───────────────────────────────────────────────

    def _open_merge_dialog(self, merge_type: str) -> None:
        if merge_type in ("images_to_pdf", "images_to_gif"):
            files = [t.file_info for t in self._tasks if t.file_info.category == FileCategory.IMAGE]
        elif merge_type == "merge_pdfs":
            files = [t.file_info for t in self._tasks if t.file_info.detected_format == "pdf"]
        else:
            files = [t.file_info for t in self._tasks]

        if len(files) < 2:
            return

        default_dir = self.settings.resolved_output_dir() or files[0].path.parent
        dlg = MergeDialog(
            merge_type=merge_type,
            input_files=files,
            default_dir=default_dir,
            worker_manager=self.worker_manager,
            parent=self,
        )
        if dlg.exec() and dlg.created_output:
            self._last_output_path = dlg.created_output
            self.open_folder_btn.setVisible(True)

    # ── Dialogs, Output & Settings ────────────────────────────────────────────

    def _browse_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, tr("toolbar.add_files"), "", "All Files (*.*)"
        )
        if paths:
            self.add_paths(paths)

    def _browse_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr("toolbar.add_folder"))
        if folder:
            self.add_paths([folder])

    def _on_output_mode_changed(self, _index: int) -> None:
        mode = str(self.output_mode_combo.currentData())
        self.settings.output_mode = mode
        is_custom = mode == "custom_dir"
        self.custom_dir_lbl.setVisible(is_custom)
        self.browse_dir_btn.setVisible(is_custom)
        if is_custom and not self.settings.custom_output_dir:
            self._browse_output_dir()
        save_settings(self.settings)

    def _browse_output_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, tr("footer.browse_dir"), self.settings.custom_output_dir
        )
        if folder:
            self.settings.custom_output_dir = folder
            self.custom_dir_lbl.setText(folder)
            save_settings(self.settings)

    def _open_task_output(self, task_id: str) -> None:
        idx = self._find_task_index(task_id)
        if idx >= 0 and self._tasks[idx].output_path:
            _reveal_in_explorer(self._tasks[idx].output_path)

    def _open_last_output_folder(self) -> None:
        if self._last_output_path:
            _reveal_in_explorer(self._last_output_path)

    def _on_update_available(self, version: str, url: str) -> None:
        self._update_version = version
        self._update_url = url
        self.update_banner_lbl.setText(tr("update.banner_text", version=version))
        self.update_open_btn.setText(tr("update.download_btn"))
        self.update_banner.setVisible(True)

    def _toggle_history_drawer(self) -> None:
        self.history_drawer.setVisible(not self.history_drawer.isVisible())

    def _on_history_copy_file(self, path: Path) -> None:
        if copy_file_to_clipboard(path):
            self.status_lbl.setText(tr("history.copied_notice", name=path.name))

    def _on_language_combo_changed(self, _index: int) -> None:
        lang = str(self.lang_combo.currentData())
        if lang and lang != self.settings.language:
            self.settings.language = lang
            save_settings(self.settings)
            self._apply_theme_and_language()

    def _download_ffmpeg_from_banner(self) -> None:
        dlg = FFmpegDownloadDialog(parent=self)
        if dlg.exec() and dlg.installed_path:
            self._refresh_ffmpeg_banner()

    def _open_settings(self) -> None:
        dlg = SettingsDialog(self.settings, parent=self)
        if dlg.exec():
            self.settings = dlg.result_settings()
            save_settings(self.settings)
            self.worker_manager.set_max_workers(self.settings.max_workers)
            self._apply_theme_and_language()
            self._refresh_ffmpeg_banner()

    def _refresh_ffmpeg_banner(self) -> None:
        found = find_ffmpeg(self.settings.ffmpeg_path)
        self.ffmpeg_banner.setVisible(found is None)

    def _apply_theme_and_language(self) -> None:
        get_translator().set_language(self.settings.language)
        self.lang_combo.blockSignals(True)
        idx = self.lang_combo.findData(self.settings.language)
        if idx >= 0:
            self.lang_combo.setCurrentIndex(idx)
        self.lang_combo.blockSignals(False)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(get_stylesheet(self.settings.theme))
        _apply_win11_titlebar_theme(self, dark=(self.settings.theme != "light"))
        self._retranslate_ui()

    def _retranslate_ui(self) -> None:
        self.setWindowTitle(tr("app.title"))
        self.app_title_lbl.setText(tr("app.title"))
        self.app_subtitle_lbl.setText(tr("app.subtitle"))
        self.add_files_btn.setText(tr("toolbar.add_files"))
        self.add_folder_btn.setText(tr("toolbar.add_folder"))
        self.paste_btn.setText(tr("toolbar.paste"))
        self.clear_btn.setText(tr("toolbar.clear"))
        self.history_btn.setText(tr("toolbar.history", count=self.history_drawer.count))
        self.settings_btn.setText(tr("toolbar.settings"))
        self.ffmpeg_banner_lbl.setText(tr("footer.ffmpeg_missing"))
        self.ffmpeg_dl_btn.setText(tr("footer.ffmpeg_download_btn"))
        if self._update_version:
            self.update_banner_lbl.setText(tr("update.banner_text", version=self._update_version))
        self.update_open_btn.setText(tr("update.download_btn"))

        self.merge_bar_lbl.setText(tr("merge.bar_label"))
        self.output_lbl.setText(tr("footer.output_label"))

        self.output_mode_combo.blockSignals(True)
        self.output_mode_combo.setItemText(0, tr("footer.output_same"))
        self.output_mode_combo.setItemText(1, tr("footer.output_custom"))
        self.output_mode_combo.set_item_tooltip(
            0, get_choice_tooltip("output_mode", "same_dir", tr("footer.output_same"))
        )
        self.output_mode_combo.set_item_tooltip(
            1, get_choice_tooltip("output_mode", "custom_dir", tr("footer.output_custom"))
        )
        self.output_mode_combo.set_base_tooltip(
            get_option_tooltip("output_mode", tr("footer.output_label").rstrip(":："))
        )
        self.output_mode_combo.blockSignals(False)

        is_custom = self.settings.output_mode == "custom_dir"
        self.custom_dir_lbl.setVisible(is_custom)
        self.browse_dir_btn.setVisible(is_custom)
        self.browse_dir_btn.setText(tr("footer.browse_dir"))
        self.open_folder_btn.setText(tr("footer.open_folder"))
        self.convert_selected_btn.setText(tr("footer.convert_selected"))

        if self.worker_manager.is_running:
            self.convert_btn.setText(tr("footer.cancel"))
        else:
            self.convert_btn.setText(tr("footer.convert_all"))
            if self._batch_total == 0:
                self.status_lbl.setText(tr("footer.ready"))

        self.drop_zone.retranslate_ui()
        self.options_panel.retranslate_ui()
        self.history_drawer.retranslate_ui()
        for w in self._item_widgets.values():
            w.retranslate_ui()
        self._refresh_queue_state()

    def closeEvent(self, event) -> None:
        self.settings.window_width = self.width()
        self.settings.window_height = self.height()
        sizes = self.main_splitter.sizes()
        if len(sizes) == 2 and all(s > 100 for s in sizes):
            self.settings.splitter_sizes = sizes
        try:
            save_settings(self.settings)
        except Exception:
            pass
        self.worker_manager.cancel_all()
        self.worker_manager.pool.waitForDone(2000)
        self.preview_loader._pool.waitForDone(2000)
        self.options_panel.stop_background_jobs()
        self.update_checker.stop()
        super().closeEvent(event)
