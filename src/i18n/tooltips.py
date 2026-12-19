from __future__ import annotations

import html
import json
from pathlib import Path
import sys
from typing import Any

from i18n.translator import DEFAULT_LANGUAGE, get_translator


def _i18n_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "i18n"
    return Path(__file__).resolve().parent


class TooltipCatalog:
    def __init__(self) -> None:
        self._catalogs: dict[str, dict[str, str]] = {}
        self._load_all()

    def _load_all(self) -> None:
        base = _i18n_dir()
        self._catalogs.clear()
        if not base.is_dir():
            return
        for path in sorted(base.glob("tooltips_*.json")):
            lang = path.stem[len("tooltips_") :]
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self._catalogs[lang] = {str(k): str(v) for k, v in data.items()}
            except Exception:
                continue

    def raw(self, key: str, language: str | None = None) -> str:
        lang = language or get_translator().language
        val = self._catalogs.get(lang, {}).get(key)
        if val is None:
            val = self._catalogs.get(DEFAULT_LANGUAGE, {}).get(key, "")
        return val

    def all_keys(self, language: str = DEFAULT_LANGUAGE) -> set[str]:
        return set(self._catalogs.get(language, {}).keys())

    def loaded_languages(self) -> set[str]:
        return set(self._catalogs.keys())


_catalog = TooltipCatalog()


def get_tooltip_catalog() -> TooltipCatalog:
    return _catalog


def format_tooltip_html(title: str, description: str) -> str:
    if not description:
        return ""
    esc_desc = html.escape(description)
    if title:
        esc_title = html.escape(title)
        return (
            f"<div style='max-width: 300px;'>"
            f"<b>{esc_title}</b><br/>"
            f"<span>{esc_desc}</span>"
            f"</div>"
        )
    return f"<div style='max-width: 300px;'>{esc_desc}</div>"


def get_format_tooltip(fmt: str, label: str = "") -> str:
    key = f"fmt.{fmt.lower()}"
    desc = _catalog.raw(key)
    if not desc:
        return ""
    return format_tooltip_html(label or fmt.upper(), desc)


def get_option_tooltip(opt_key: str, label: str = "") -> str:
    desc = _catalog.raw(f"opt.{opt_key}")
    if not desc:
        return ""
    return format_tooltip_html(label, desc)


def get_choice_tooltip(opt_key: str, choice_val: Any, choice_label: str = "") -> str:
    val_str = str(choice_val)
    # Try exact option+value first, then shared choice fallback (e.g. resolution/fps/archive_format)
    desc = _catalog.raw(f"choice.{opt_key}.{val_str}")
    if not desc and opt_key == "archive_format":
        desc = _catalog.raw(f"fmt.{val_str.lower()}")
    if not desc and opt_key == "gif_fps":
        desc = _catalog.raw(f"choice.fps.{val_str}")
    if not desc and opt_key == "pdf_paper":
        desc = _catalog.raw(f"choice.pdf_page_size.{val_str}")
    if not desc:
        return ""
    return format_tooltip_html(choice_label, desc)
