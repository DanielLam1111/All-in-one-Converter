from __future__ import annotations

import os
from pathlib import Path
import sys
from typing import Any

SHELL_KEY_PATH = r"Software\Classes\*\shell\AllInOneConverter"
COMMAND_KEY_PATH = rf"{SHELL_KEY_PATH}\command"


def _get_winreg(winreg_module: Any = None) -> Any:
    if winreg_module is not None:
        return winreg_module
    if os.name != "nt":
        raise RuntimeError("Windows Registry integration is only supported on Windows.")
    import winreg

    return winreg


def get_default_launch_command(main_script: Path | None = None) -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" "%1"'

    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    runner = pythonw if pythonw.is_file() else exe

    if main_script is None:
        main_script = Path(__file__).resolve().parents[1] / "main.py"

    return f'"{runner}" "{main_script}" "%1"'


def is_context_menu_installed(winreg_module: Any = None) -> bool:
    try:
        wr = _get_winreg(winreg_module)
    except RuntimeError:
        return False

    try:
        with wr.OpenKey(wr.HKEY_CURRENT_USER, COMMAND_KEY_PATH):
            return True
    except OSError:
        return False


def install_context_menu(
    label: str = "Convert with All-in-one Converter",
    command: str | None = None,
    icon_path: str | None = None,
    winreg_module: Any = None,
) -> None:
    wr = _get_winreg(winreg_module)
    launch_cmd = command or get_default_launch_command()

    with wr.CreateKey(wr.HKEY_CURRENT_USER, SHELL_KEY_PATH) as key:
        wr.SetValueEx(key, "", 0, wr.REG_SZ, label)
        wr.SetValueEx(key, "MultiSelectModel", 0, wr.REG_SZ, "Document")
        if icon_path:
            wr.SetValueEx(key, "Icon", 0, wr.REG_SZ, str(icon_path))

    with wr.CreateKey(wr.HKEY_CURRENT_USER, COMMAND_KEY_PATH) as cmd_key:
        wr.SetValueEx(cmd_key, "", 0, wr.REG_SZ, launch_cmd)


def uninstall_context_menu(winreg_module: Any = None) -> None:
    wr = _get_winreg(winreg_module)
    for subkey in (COMMAND_KEY_PATH, SHELL_KEY_PATH):
        try:
            wr.DeleteKey(wr.HKEY_CURRENT_USER, subkey)
        except FileNotFoundError:
            pass
        except OSError:
            pass
