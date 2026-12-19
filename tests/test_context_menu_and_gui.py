from __future__ import annotations

import os
from pathlib import Path

from PIL import Image

from app.config import AppSettings, load_settings, save_settings
from i18n.translator import Translator
from win_integration.context_menu import (
    COMMAND_KEY_PATH,
    SHELL_KEY_PATH,
    install_context_menu,
    is_context_menu_installed,
    uninstall_context_menu,
)


class _MockKey:
    def __init__(self, store: dict, path: str) -> None:
        self.store = store
        self.path = path

    def __enter__(self) -> "_MockKey":
        return self

    def __exit__(self, *args) -> None:
        pass


class _MockWinReg:
    HKEY_CURRENT_USER = "HKCU"
    REG_SZ = 1

    def __init__(self) -> None:
        self.keys: dict[str, dict[str, str]] = {}

    def CreateKey(self, root, subkey: str) -> _MockKey:
        self.keys.setdefault(subkey, {})
        return _MockKey(self.keys, subkey)

    def OpenKey(self, root, subkey: str) -> _MockKey:
        if subkey not in self.keys:
            raise FileNotFoundError(subkey)
        return _MockKey(self.keys, subkey)

    def SetValueEx(self, key: _MockKey, name: str, reserved: int, rtype: int, value: str) -> None:
        self.keys[key.path][name] = value

    def DeleteKey(self, root, subkey: str) -> None:
        if subkey not in self.keys:
            raise FileNotFoundError(subkey)
        del self.keys[subkey]


def test_context_menu_install_and_uninstall_mock() -> None:
    mock_wr = _MockWinReg()
    assert not is_context_menu_installed(winreg_module=mock_wr)

    install_context_menu(
        label="使用 All-in-one Converter 轉換",
        command='"C:\\App\\AllInOneConverter.exe" "%1"',
        icon_path="C:\\App\\app.ico",
        winreg_module=mock_wr,
    )
    assert is_context_menu_installed(winreg_module=mock_wr)
    assert mock_wr.keys[SHELL_KEY_PATH][""] == "使用 All-in-one Converter 轉換"
    assert mock_wr.keys[SHELL_KEY_PATH]["MultiSelectModel"] == "Document"
    assert mock_wr.keys[COMMAND_KEY_PATH][""] == '"C:\\App\\AllInOneConverter.exe" "%1"'

    uninstall_context_menu(winreg_module=mock_wr)
    assert not is_context_menu_installed(winreg_module=mock_wr)
    assert SHELL_KEY_PATH not in mock_wr.keys
    assert COMMAND_KEY_PATH not in mock_wr.keys


def test_settings_and_i18n(tmp_path: Path) -> None:
    cfg_file = tmp_path / "settings.json"
    s = AppSettings(language="en", theme="light", max_workers=4, conflict_policy="overwrite")
    save_settings(s, cfg_file)
    loaded = load_settings(cfg_file)
    assert loaded.language == "en"
    assert loaded.theme == "light"
    assert loaded.max_workers == 4
    assert loaded.conflict_policy == "overwrite"

    t = Translator("zh_TW")
    assert "轉換" in t.t("footer.convert_all")
    t.set_language("en")
    assert t.t("footer.convert_all") == "Convert All"


def test_gui_main_window_smoke(tmp_path: Path, monkeypatch, qapp) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))
    from ui.main_window import MainWindow

    app = qapp

    img1 = tmp_path / "a.png"
    img2 = tmp_path / "b.png"
    Image.new("RGB", (100, 80), (255, 0, 0)).save(img1, format="PNG")
    Image.new("RGB", (100, 80), (0, 255, 0)).save(img2, format="PNG")

    win = MainWindow(AppSettings(language="zh_TW", theme="dark"))
    win.add_paths([img1, img2])

    assert len(win._tasks) == 2
    assert win.left_stack.currentIndex() == 1
    assert not win.merge_bar.isHidden()
    assert not win.merge_img_pdf_btn.isHidden()

    # Switch target format dynamically and check options panel updates
    first_id = win._tasks[0].task_id
    win._on_item_target_changed(first_id, "jpg")
    assert win._tasks[0].target_format == "jpg"
    assert "quality" in win._tasks[0].options

    # Switch language live via language combo (zh_TW -> en -> ja) and ensure UI updates cleanly
    en_idx = win.lang_combo.findData("en")
    assert en_idx >= 0
    win.lang_combo.setCurrentIndex(en_idx)
    assert win.settings.language == "en"
    assert win.convert_btn.text() == "Convert All"

    ja_idx = win.lang_combo.findData("ja")
    assert ja_idx >= 0
    win.lang_combo.setCurrentIndex(ja_idx)
    assert win.settings.language == "ja"
    assert win.convert_btn.text() == "すべて変換"

    # Switch back to English before running conversion checks
    win.lang_combo.setCurrentIndex(en_idx)

    # 1. Convert ONLY the currently selected file -> should convert 1 file and remove it from queue
    from PySide6.QtCore import QEventLoop, QTimer
    from core.models import TaskStatus

    win.queue_list.setCurrentRow(0)
    loop1 = QEventLoop()
    win.worker_manager.signals.batch_finished.connect(loop1.quit)
    QTimer.singleShot(10000, loop1.quit)
    win._on_convert_selected_clicked()
    loop1.exec()
    win.worker_manager.signals.batch_finished.disconnect(loop1.quit)

    assert win._batch_ok == 1
    assert win._batch_fail == 0
    assert len(win._tasks) == 1
    assert win._tasks[0].file_info.path == img2.resolve()
    assert win._last_output_path is not None and win._last_output_path.is_file()
    assert win.history_drawer.count == 1

    # 2. Convert remaining file via Convert All -> should stay in queue with COMPLETED status
    loop2 = QEventLoop()
    win.worker_manager.signals.batch_finished.connect(loop2.quit)
    QTimer.singleShot(10000, loop2.quit)
    win._on_convert_or_cancel()
    loop2.exec()

    assert win._batch_ok == 1
    assert win._batch_fail == 0
    assert len(win._tasks) == 1
    assert win._tasks[0].status == TaskStatus.COMPLETED
    assert win._tasks[0].output_path is not None and win._tasks[0].output_path.is_file()

    win.close()
    app.processEvents()


def test_gui_paste_from_clipboard(tmp_path: Path, monkeypatch, qapp) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))

    from PySide6.QtCore import QMimeData, QUrl
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication
    from ui.main_window import MainWindow

    app = qapp
    clipboard = QApplication.clipboard()
    win = MainWindow(AppSettings(language="zh_TW", theme="dark"))

    # 1. Paste file URL (Explorer Ctrl+C)
    f1 = tmp_path / "copied.png"
    Image.new("RGB", (64, 64), (10, 200, 100)).save(f1, format="PNG")
    mime_url = QMimeData()
    mime_url.setUrls([QUrl.fromLocalFile(str(f1))])
    clipboard.setMimeData(mime_url)
    assert win.paste_from_clipboard() >= 1
    assert len(win._tasks) == 1

    # 2. Paste raw screenshot image (Win+Shift+S / Copy Image) — redirect HOME so Pictures stays in tmp_path
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    qimg = QImage(80, 60, QImage.Format.Format_RGBA8888)
    qimg.fill(0xFF2563EB)
    clipboard.setImage(qimg)
    assert win.paste_from_clipboard() >= 1
    assert len(win._tasks) == 2
    assert win._tasks[1].file_info.detected_format == "png"

    # 3. Paste quoted path text (Explorer "Copy as path")
    f2 = tmp_path / "quoted.txt"
    f2.write_text("hello", encoding="utf-8")
    clipboard.setText(f'"{f2}"')
    assert win.paste_from_clipboard() >= 1
    assert len(win._tasks) == 3

    clipboard.clear()
    win.close()
    app.processEvents()
