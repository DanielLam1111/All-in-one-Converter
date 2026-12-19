from __future__ import annotations

from pathlib import Path
import sys

# Ensure src/ is on sys.path when launched directly via `python src/main.py`
_SRC_DIR = Path(__file__).resolve().parent
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from PySide6.QtWidgets import QApplication

from app.config import APP_NAME, load_settings
from i18n.translator import get_translator
from ui.main_window import MainWindow
from win_integration.ipc import SingleInstanceServer, send_files_to_existing_instance


def _parse_cli_paths(argv: list[str]) -> list[str]:
    paths: list[str] = []
    for arg in argv[1:]:
        if arg.startswith("-"):
            continue
        p = Path(arg)
        if p.exists():
            paths.append(str(p.resolve()))
    return paths


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv
    initial_paths = _parse_cli_paths(args)

    app = QApplication(args)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("AllInOneConverter")

    # Single-instance check: forward files from Windows multi-select right-click to existing window
    if send_files_to_existing_instance(initial_paths):
        return 0

    settings = load_settings()
    get_translator().set_language(settings.language)

    ipc_server = SingleInstanceServer()
    ipc_server.start()

    window = MainWindow(settings)
    ipc_server.files_received.connect(window.add_paths)
    window.show()

    if initial_paths:
        window.add_paths(initial_paths)

    exit_code = app.exec()
    ipc_server.close()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
