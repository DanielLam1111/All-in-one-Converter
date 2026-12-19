from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path
import re
import threading
from typing import Callable

from core.models import ConversionTask, FileCategory, FileInfo, OptionSpec

ProgressCallback = Callable[[int], None]
EtaCallback = Callable[[float | None], None]


class BaseConverter(ABC):
    name: str = "base"
    category: FileCategory = FileCategory.UNKNOWN
    supported_inputs: set[str] = set()

    def can_handle(self, file_info: FileInfo) -> bool:
        return file_info.detected_format in self.supported_inputs

    @abstractmethod
    def get_target_formats(self, file_info: FileInfo) -> list[str]:
        """Return all valid target formats for the given input file."""

    @abstractmethod
    def get_options(self, file_info: FileInfo, target_format: str) -> list[OptionSpec]:
        """Return dynamic OptionSpec list for converting file_info -> target_format."""

    @abstractmethod
    def convert(
        self,
        task: ConversionTask,
        output_path: Path,
        progress_callback: ProgressCallback | None = None,
        cancel_event: threading.Event | None = None,
        ffmpeg_path: str = "",
        eta_callback: EtaCallback | None = None,
    ) -> list[Path]:
        """Execute conversion and return list of created output file paths."""


class ConverterRegistry:
    def __init__(self) -> None:
        self._converters: list[BaseConverter] = []

    def register(self, converter: BaseConverter) -> None:
        self._converters.append(converter)

    @property
    def converters(self) -> list[BaseConverter]:
        return list(self._converters)

    def get_converters_for_file(self, file_info: FileInfo) -> list[BaseConverter]:
        return [c for c in self._converters if c.can_handle(file_info)]

    def get_target_formats(self, file_info: FileInfo) -> list[str]:
        seen: set[str] = set()
        targets: list[str] = []
        for conv in self.get_converters_for_file(file_info):
            for fmt in conv.get_target_formats(file_info):
                if fmt not in seen:
                    seen.add(fmt)
                    targets.append(fmt)
        return targets

    def resolve_converter(
        self, file_info: FileInfo, target_format: str
    ) -> BaseConverter | None:
        for conv in self.get_converters_for_file(file_info):
            if target_format in conv.get_target_formats(file_info):
                return conv
        return None

    def get_options(
        self, file_info: FileInfo, target_format: str
    ) -> list[OptionSpec]:
        conv = self.resolve_converter(file_info, target_format)
        if not conv:
            return []
        return conv.get_options(file_info, target_format)


_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def format_output_stem(
    source_stem: str, target_format: str, naming_template: str = "{name}"
) -> str:
    now = datetime.now()
    tmpl = (naming_template or "{name}").strip() or "{name}"
    try:
        rendered = tmpl.format(
            name=source_stem,
            target=target_format.lstrip("."),
            date=now.strftime("%Y%m%d"),
            time=now.strftime("%H%M%S"),
        )
    except Exception:
        rendered = source_stem
    cleaned = _INVALID_FILENAME_CHARS.sub("_", rendered).strip(" .")
    return cleaned or source_stem


def resolve_output_path(
    source_path: Path,
    target_format: str,
    output_dir: Path | None,
    conflict_policy: str = "rename",
    naming_template: str = "{name}",
) -> Path:
    dest_dir = output_dir if output_dir else source_path.parent
    dest_dir.mkdir(parents=True, exist_ok=True)

    raw_stem = source_path.name
    if raw_stem.lower().endswith(".tar.gz"):
        raw_stem = raw_stem[:-7]
    else:
        raw_stem = source_path.stem

    # Special target: extract archive into a subfolder
    if target_format == "extract":
        base_folder_name = format_output_stem(raw_stem, "extracted", naming_template)
        if base_folder_name == raw_stem:
            base_folder_name = f"{raw_stem}_extracted"
        candidate = dest_dir / base_folder_name
        if not candidate.exists() or conflict_policy in ("overwrite", "skip"):
            return candidate
        index = 1
        while candidate.exists():
            candidate = dest_dir / f"{base_folder_name}_{index}"
            index += 1
        return candidate

    stem = format_output_stem(raw_stem, target_format, naming_template)
    ext = target_format.lstrip(".")
    candidate = dest_dir / f"{stem}.{ext}"

    if not candidate.exists() or conflict_policy == "overwrite":
        if candidate.resolve() == source_path.resolve():
            # Never overwrite the exact source file in-place during same-format re-encoding
            candidate = dest_dir / f"{stem}_converted.{ext}"
        else:
            return candidate

    if conflict_policy == "skip" and candidate.exists():
        return candidate

    # Auto-rename policy
    index = 1
    while candidate.exists() or candidate.resolve() == source_path.resolve():
        candidate = dest_dir / f"{stem}_converted_{index}.{ext}"
        index += 1
    return candidate
