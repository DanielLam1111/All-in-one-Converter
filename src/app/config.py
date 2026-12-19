from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path

from i18n.translator import DEFAULT_LANGUAGE, get_translator

APP_NAME = "All-in-one Converter"
APP_ID = "AllInOneConverter"
APP_VERSION = "1.3.0"


def get_app_data_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        base = Path(appdata) / APP_ID
    else:
        base = Path.home() / f".{APP_ID.lower()}"
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_settings_path() -> Path:
    return get_app_data_dir() / "settings.json"


def get_clipboard_save_dir() -> Path:
    """Return a user-accessible folder for saving pasted clipboard images."""
    pictures = Path.home() / "Pictures" / APP_ID
    try:
        pictures.mkdir(parents=True, exist_ok=True)
        return pictures
    except OSError:
        fallback = get_app_data_dir() / "Clipboard"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


@dataclass
class AppSettings:
    language: str = DEFAULT_LANGUAGE
    theme: str = "dark"
    output_mode: str = "same_dir"  # "same_dir" or "custom_dir"
    custom_output_dir: str = ""
    conflict_policy: str = "rename"  # "rename", "overwrite", "skip"
    naming_template: str = "{name}"  # supports {name}, {target}, {date}, {time}
    max_workers: int = 2
    ffmpeg_path: str = ""
    check_updates: bool = True
    preferred_targets: dict[str, str] = field(default_factory=dict)
    window_width: int = 1100
    window_height: int = 720
    splitter_sizes: list[int] = field(default_factory=lambda: [690, 370])

    def resolved_output_dir(self) -> Path | None:
        if self.output_mode == "custom_dir" and self.custom_output_dir.strip():
            return Path(self.custom_output_dir.strip())
        return None


def load_settings(path: Path | None = None) -> AppSettings:
    cfg_path = path or get_settings_path()
    if not cfg_path.is_file():
        return AppSettings()
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return AppSettings()
        defaults = asdict(AppSettings())
        filtered = {k: raw.get(k, v) for k, v in defaults.items()}
        filtered["max_workers"] = max(1, min(8, int(filtered.get("max_workers", 2))))
        if not get_translator().has_language(str(filtered.get("language", ""))):
            filtered["language"] = DEFAULT_LANGUAGE
        if filtered["theme"] not in ("dark", "light"):
            filtered["theme"] = "dark"
        if filtered["output_mode"] not in ("same_dir", "custom_dir"):
            filtered["output_mode"] = "same_dir"
        if filtered["conflict_policy"] not in ("rename", "overwrite", "skip"):
            filtered["conflict_policy"] = "rename"
        tmpl = str(filtered.get("naming_template") or "{name}").strip()
        filtered["naming_template"] = tmpl if tmpl else "{name}"
        filtered["check_updates"] = bool(filtered.get("check_updates", True))

        pref = filtered.get("preferred_targets")
        if isinstance(pref, dict):
            filtered["preferred_targets"] = {
                str(k).lower(): str(v).lower() for k, v in pref.items() if k and v
            }
        else:
            filtered["preferred_targets"] = {}

        filtered["window_width"] = max(860, min(3840, int(filtered.get("window_width", 1100))))
        filtered["window_height"] = max(560, min(2160, int(filtered.get("window_height", 720))))

        split = filtered.get("splitter_sizes")
        if isinstance(split, list) and len(split) == 2 and all(isinstance(x, int) and x > 100 for x in split):
            filtered["splitter_sizes"] = [int(split[0]), int(split[1])]
        else:
            filtered["splitter_sizes"] = [690, 370]

        return AppSettings(**filtered)
    except Exception:
        return AppSettings()


def save_settings(settings: AppSettings, path: Path | None = None) -> None:
    cfg_path = path or get_settings_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(
        json.dumps(asdict(settings), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
