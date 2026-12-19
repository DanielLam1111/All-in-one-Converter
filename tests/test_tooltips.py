from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt

from core.converters import create_default_registry
from core.converters.merge_converter import get_merge_options
from core.models import ChoiceOption, FileCategory, FileInfo
from i18n.tooltips import (
    get_choice_tooltip,
    get_format_tooltip,
    get_option_tooltip,
    get_tooltip_catalog,
)
from i18n.translator import get_translator
from ui.widgets.no_wheel import NoWheelComboBox
from ui.widgets.options_panel import DynamicOptionsForm


def test_tooltip_catalogs_all_6_locales_in_sync() -> None:
    # Ensure translator does not treat tooltips_*.json as UI languages
    ui_langs = {code for code, _n, _s in get_translator().available_languages()}
    assert not any(c.startswith("tooltips_") for c in ui_langs)

    cat = get_tooltip_catalog()
    expected_langs = {"en", "zh_TW", "zh_CN", "ja", "ko", "es"}
    assert expected_langs.issubset(cat.loaded_languages())

    en_keys = cat.all_keys("en")
    assert len(en_keys) > 100
    for lang in expected_langs - {"en"}:
        missing = en_keys - cat.all_keys(lang)
        assert not missing, f"Tooltip catalog '{lang}' missing keys: {sorted(missing)}"


def test_every_converter_format_option_and_choice_has_tooltip() -> None:
    registry = create_default_registry()
    get_translator().set_language("zh_TW")

    missing_items: list[str] = []

    for conv in registry.converters:
        for src_fmt in sorted(conv.supported_inputs):
            dummy = FileInfo(
                path=Path(f"sample.{src_fmt}"),
                extension=src_fmt,
                detected_format=src_fmt,
                category=conv.category,
                size_bytes=1024,
                metadata={"width": 1920, "height": 1080, "duration": 10.0},
            )
            for tgt in conv.get_target_formats(dummy):
                if not get_format_tooltip(tgt):
                    missing_items.append(f"fmt.{tgt}")

                for spec in conv.get_options(dummy, tgt):
                    if not get_option_tooltip(spec.key):
                        missing_items.append(f"opt.{spec.key}")
                    if isinstance(spec, ChoiceOption):
                        for choice_val, _lbl in spec.choices:
                            if not get_choice_tooltip(spec.key, choice_val):
                                missing_items.append(f"choice.{spec.key}.{choice_val}")

    for mtype in ("images_to_pdf", "images_to_gif", "merge_pdfs", "pack_archive"):
        for spec in get_merge_options(mtype):
            if not get_option_tooltip(spec.key):
                missing_items.append(f"merge.opt.{spec.key}")
            if isinstance(spec, ChoiceOption):
                for choice_val, _lbl in spec.choices:
                    if not get_choice_tooltip(spec.key, choice_val):
                        missing_items.append(f"merge.choice.{spec.key}.{choice_val}")

    assert not missing_items, f"Missing tooltips: {sorted(set(missing_items))}"


def test_dynamic_options_form_attaches_item_tooltips(qapp) -> None:
    registry = create_default_registry()
    get_translator().set_language("zh_TW")

    dummy_mp4 = FileInfo(
        path=Path("clip.mp4"),
        extension="mp4",
        detected_format="mp4",
        category=FileCategory.VIDEO,
        size_bytes=2048,
        metadata={"width": 1920, "height": 1080, "duration": 5.0},
    )
    specs = registry.get_options(dummy_mp4, "mp4")
    form = DynamicOptionsForm()
    form.load_specs(specs, {})

    combos = form.findChildren(NoWheelComboBox)
    assert len(combos) >= 4
    for combo in combos:
        for i in range(combo.count()):
            tip = combo.itemData(i, Qt.ItemDataRole.ToolTipRole)
            assert tip and len(str(tip)) > 10, (
                f"Combo item '{combo.itemText(i)}' missing ToolTipRole"
            )
    get_translator().set_language("en")
