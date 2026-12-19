from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

DEFAULT_LANGUAGE = "en"
_PREFERRED_ORDER = ["en", "zh_TW", "zh_CN", "ja", "ko", "es"]


def _i18n_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "i18n"
    return Path(__file__).resolve().parent


class Translator:
    def __init__(self, language: str = DEFAULT_LANGUAGE) -> None:
        self._strings: dict[str, dict[str, str]] = {}
        self._language = DEFAULT_LANGUAGE
        self._load_all()
        self.set_language(language)

    def _load_all(self) -> None:
        base = _i18n_dir()
        self._strings.clear()
        if not base.is_dir():
            return
        for path in sorted(base.glob("*.json")):
            if path.stem.startswith("tooltips_"):
                continue
            code = path.stem
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self._strings[code] = {str(k): str(v) for k, v in data.items()}
            except Exception:
                continue

    def available_languages(self) -> list[tuple[str, str, str]]:
        """Return list of (code, full_name, short_label) ordered with English first."""
        ordered_codes: list[str] = [c for c in _PREFERRED_ORDER if c in self._strings]
        for c in sorted(self._strings.keys()):
            if c not in ordered_codes:
                ordered_codes.append(c)
        result: list[tuple[str, str, str]] = []
        for code in ordered_codes:
            table = self._strings[code]
            name = table.get("_lang_name", code)
            short = table.get("_lang_short", code.upper())
            result.append((code, name, short))
        return result

    def has_language(self, language: str) -> bool:
        return language in self._strings

    @property
    def language(self) -> str:
        return self._language

    def set_language(self, language: str) -> None:
        if language in self._strings:
            self._language = language
        elif DEFAULT_LANGUAGE in self._strings:
            self._language = DEFAULT_LANGUAGE

    def t(self, key: str, **kwargs: Any) -> str:
        table = self._strings.get(self._language, {})
        text = table.get(key)
        if text is None:
            text = self._strings.get(DEFAULT_LANGUAGE, {}).get(key, key)
        if kwargs:
            try:
                return text.format(**kwargs)
            except Exception:
                return text
        return text


_global_translator = Translator(DEFAULT_LANGUAGE)


def get_translator() -> Translator:
    return _global_translator


def tr(key: str, **kwargs: Any) -> str:
    return _global_translator.t(key, **kwargs)
