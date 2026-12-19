from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any
import uuid


class FileCategory(str, Enum):
    IMAGE = "image"
    VIDEO = "video"
    AUDIO = "audio"
    DOCUMENT = "document"
    ARCHIVE = "archive"
    DATA = "data"
    UNKNOWN = "unknown"


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ConversionError(Exception):
    """Raised when a file conversion fails."""


class ConversionCancelledError(ConversionError):
    """Raised when a conversion task is cancelled by the user."""


@dataclass
class FileInfo:
    path: Path
    extension: str
    detected_format: str
    category: FileCategory
    size_bytes: int
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def name(self) -> str:
        return self.path.name

    def format_size(self) -> str:
        size = float(self.size_bytes)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if size < 1024.0 or unit == "TB":
                if unit == "B":
                    return f"{int(size)} {unit}"
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{self.size_bytes} B"

    def summary_tags(self) -> list[str]:
        tags = [self.detected_format.upper(), self.format_size()]
        meta = self.metadata
        if "width" in meta and "height" in meta and meta["width"] and meta["height"]:
            tags.append(f"{meta['width']}×{meta['height']}")
        if "video_codec" in meta and meta["video_codec"]:
            codec = str(meta["video_codec"]).upper()
            if codec != self.detected_format.upper():
                tags.append(codec)
        if "duration" in meta and meta["duration"]:
            dur = float(meta["duration"])
            mins, secs = divmod(int(round(dur)), 60)
            hrs, mins = divmod(mins, 60)
            if hrs > 0:
                tags.append(f"{hrs:02d}:{mins:02d}:{secs:02d}")
            else:
                tags.append(f"{mins:02d}:{secs:02d}")
        if "sample_rate" in meta and meta["sample_rate"] and self.category == FileCategory.AUDIO:
            sr = int(meta["sample_rate"])
            tags.append(f"{sr / 1000:.1f} kHz" if sr % 1000 else f"{sr // 1000} kHz")
        if "pages" in meta and meta["pages"]:
            tags.append(f"{meta['pages']}p")
        return tags


@dataclass
class OptionSpec:
    key: str
    label_key: str
    default: Any
    help_key: str | None = None
    depends_on: tuple[str, Any] | None = None


@dataclass
class ChoiceOption(OptionSpec):
    # Each choice is (value, label_key_or_literal)
    choices: list[tuple[Any, str]] = field(default_factory=list)


@dataclass
class SliderOption(OptionSpec):
    min_value: int = 1
    max_value: int = 100
    step: int = 1
    suffix: str = ""


@dataclass
class IntOption(OptionSpec):
    min_value: int = 1
    max_value: int = 10000
    step: int = 1
    suffix: str = ""


@dataclass
class BoolOption(OptionSpec):
    pass


@dataclass
class TextOption(OptionSpec):
    placeholder_key: str = ""


def default_options_from_specs(specs: list[OptionSpec]) -> dict[str, Any]:
    return {spec.key: spec.default for spec in specs}


@dataclass
class ConversionTask:
    file_info: FileInfo
    target_format: str
    options: dict[str, Any] = field(default_factory=dict)
    task_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    output_path: Path | None = None
    extra_outputs: list[Path] = field(default_factory=list)
    status: TaskStatus = TaskStatus.PENDING
    progress: int = 0
    error_message: str = ""


@dataclass
class MergeTask:
    merge_type: str  # "images_to_pdf", "images_to_gif", "merge_pdfs", "pack_archive"
    input_files: list[FileInfo]
    target_format: str
    output_path: Path
    options: dict[str, Any] = field(default_factory=dict)
    task_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    status: TaskStatus = TaskStatus.PENDING
    progress: int = 0
    error_message: str = ""
