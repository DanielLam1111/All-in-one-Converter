from __future__ import annotations

from dataclasses import dataclass
import json
import re
import urllib.request

from PySide6.QtCore import QObject, QThread, Signal

GITHUB_LATEST_RELEASE_API = (
    "https://api.github.com/repos/DanielLam1111/All-in-one-Converter/releases/latest"
)


@dataclass(frozen=True)
class UpdateInfo:
    latest_version: str
    release_url: str


def parse_version_tuple(version_str: str) -> tuple[int, ...]:
    cleaned = version_str.strip().lstrip("vV")
    nums = re.findall(r"\d+", cleaned)
    return tuple(int(n) for n in nums[:4]) if nums else (0,)


def is_newer_version(current: str, candidate: str) -> bool:
    cur = parse_version_tuple(current)
    cand = parse_version_tuple(candidate)
    max_len = max(len(cur), len(cand))
    cur_pad = cur + (0,) * (max_len - len(cur))
    cand_pad = cand + (0,) * (max_len - len(cand))
    return cand_pad > cur_pad


def check_for_update(
    current_version: str,
    api_url: str = GITHUB_LATEST_RELEASE_API,
    timeout_sec: float = 4.0,
) -> UpdateInfo | None:
    try:
        req = urllib.request.Request(
            api_url,
            headers={
                "User-Agent": f"All-in-one-Converter/{current_version}",
                "Accept": "application/vnd.github+json",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        tag = str(data.get("tag_name") or "").strip()
        html_url = str(data.get("html_url") or "").strip()
        if tag and html_url and is_newer_version(current_version, tag):
            return UpdateInfo(latest_version=tag.lstrip("vV"), release_url=html_url)
    except Exception:
        return None
    return None


class _UpdateCheckThread(QThread):
    found = Signal(str, str)

    def __init__(self, current_version: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._current_version = current_version

    def run(self) -> None:
        info = check_for_update(self._current_version)
        if info is not None:
            self.found.emit(info.latest_version, info.release_url)


class AsyncUpdateChecker(QObject):
    update_available = Signal(str, str)  # version, url

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._thread: _UpdateCheckThread | None = None

    def start_check(self, current_version: str) -> None:
        if self._thread is not None and self._thread.isRunning():
            return
        self._thread = _UpdateCheckThread(current_version, self)
        self._thread.found.connect(self.update_available)
        self._thread.start()

    def stop(self) -> None:
        if self._thread is not None and self._thread.isRunning():
            self._thread.wait(1000)
