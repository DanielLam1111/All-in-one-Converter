from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any


def _i18n_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "i18n"
    return Path(__file__).resolve().parent


class Translator:
    def __init__(self, language: str = "zh_TW") -> None:
        self._strings: dict[str, dict[str, str]] = {}
        self._language = language
        self._load_all()

    def _load_all(self) -> None:
        base = _i18n_dir()
        for lang in ("zh_TW", "en"):
            path = base / f"{lang}.json"
            if path.is_file():
                try:
                    self._strings[lang] = json.loads(path.read_text(encoding="utf-8"))
                except Exception:
                    self._strings[lang] = {}
            else:
                self._strings[lang] = {}

    @property
    def language(self) -> str:
        return self._language

    def set_language(self, language: str) -> None:
        if language in self._strings:
            self._language = language

    def t(self, key: str, **kwargs: Any) -> str:
        table = self._strings.get(self._language, {})
        text = table.get(key)
        if text is None:
            text = self._strings.get("en", {}).get(key, key)
        if kwargs:
            try:
                return text.format(**kwargs)
            except Exception:
                return text
        return text


_global_translator = Translator("zh_TW")


def get_translator() -> Translator:
    return _global_translator


def tr(key: str, **kwargs: Any) -> str:
    return _global_translator.t(key, **kwargs)
