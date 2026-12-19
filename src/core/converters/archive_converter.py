from __future__ import annotations

from pathlib import Path
import tarfile
import tempfile
import threading
import zipfile

from core.models import (
    ChoiceOption,
    ConversionCancelledError,
    ConversionError,
    ConversionTask,
    FileCategory,
    FileInfo,
    OptionSpec,
)
from core.registry import BaseConverter, EtaCallback, ProgressCallback

ARCHIVE_TARGET_FORMATS = ["extract", "zip", "7z", "tar.gz", "tar"]


def _is_within_directory(base: Path, target: Path) -> bool:
    try:
        target.resolve().relative_to(base.resolve())
        return True
    except ValueError:
        return False


def _safe_extract_archive(archive_path: Path, src_format: str, dest_dir: Path) -> None:
    if src_format == "zip":
        with zipfile.ZipFile(archive_path, "r") as zf:
            for member in zf.infolist():
                target = dest_dir / member.filename
                if not _is_within_directory(dest_dir, target):
                    raise ConversionError(f"Unsafe path in ZIP archive: {member.filename}")
            zf.extractall(dest_dir)
    elif src_format in ("tar", "tar.gz"):
        mode = "r:gz" if src_format == "tar.gz" else "r:*"
        with tarfile.open(archive_path, mode) as tf:
            for member in tf.getmembers():
                target = dest_dir / member.name
                if not _is_within_directory(dest_dir, target):
                    raise ConversionError(f"Unsafe path in TAR archive: {member.name}")
            tf.extractall(dest_dir, filter="data")
    elif src_format == "7z":
        import py7zr

        with py7zr.SevenZipFile(archive_path, mode="r") as sz:
            for name in sz.getnames():
                target = dest_dir / name
                if not _is_within_directory(dest_dir, target):
                    raise ConversionError(f"Unsafe path in 7Z archive: {name}")
            sz.extractall(path=dest_dir)
    else:
        raise ConversionError(f"Unsupported source archive format: {src_format}")


def pack_directory_to_archive(
    source_dir: Path,
    output_path: Path,
    target_format: str,
    compression_level: str = "normal",
    progress_callback: ProgressCallback | None = None,
    cancel_event: threading.Event | None = None,
) -> Path:
    files = [p for p in source_dir.rglob("*") if p.is_file()]
    items = [(p, p.relative_to(source_dir).as_posix()) for p in files]
    return pack_items_to_archive(
        items=items,
        output_path=output_path,
        target_format=target_format,
        compression_level=compression_level,
        progress_callback=progress_callback,
        cancel_event=cancel_event,
    )


def pack_items_to_archive(
    items: list[tuple[Path, str]],
    output_path: Path,
    target_format: str,
    compression_level: str = "normal",
    progress_callback: ProgressCallback | None = None,
    cancel_event: threading.Event | None = None,
) -> Path:
    fmt = target_format.lower()
    total = max(1, len(items))

    if fmt == "zip":
        if compression_level == "store":
            comp = zipfile.ZIP_STORED
            lvl = None
        else:
            comp = zipfile.ZIP_DEFLATED
            lvl = {"fast": 1, "normal": 6, "max": 9}.get(compression_level, 6)

        with zipfile.ZipFile(output_path, "w", compression=comp, compresslevel=lvl) as zf:
            for idx, (src_file, arcname) in enumerate(items):
                if cancel_event and cancel_event.is_set():
                    raise ConversionCancelledError("Conversion cancelled.")
                zf.write(src_file, arcname=arcname)
                if progress_callback:
                    progress_callback(50 + int((idx + 1) / total * 50))
    elif fmt == "tar":
        with tarfile.open(output_path, "w") as tf:
            for idx, (src_file, arcname) in enumerate(items):
                if cancel_event and cancel_event.is_set():
                    raise ConversionCancelledError("Conversion cancelled.")
                tf.add(src_file, arcname=arcname)
                if progress_callback:
                    progress_callback(50 + int((idx + 1) / total * 50))
    elif fmt == "tar.gz":
        lvl = {"store": 0, "fast": 1, "normal": 6, "max": 9}.get(compression_level, 6)
        with tarfile.open(output_path, "w:gz", compresslevel=lvl) as tf:
            for idx, (src_file, arcname) in enumerate(items):
                if cancel_event and cancel_event.is_set():
                    raise ConversionCancelledError("Conversion cancelled.")
                tf.add(src_file, arcname=arcname)
                if progress_callback:
                    progress_callback(50 + int((idx + 1) / total * 50))
    elif fmt == "7z":
        import py7zr

        filters = None
        if compression_level == "store":
            filters = [{"id": py7zr.FILTER_COPY}]
        elif compression_level == "fast":
            filters = [{"id": py7zr.FILTER_LZMA2, "preset": 1}]
        elif compression_level == "max":
            filters = [{"id": py7zr.FILTER_LZMA2, "preset": 9}]

        with py7zr.SevenZipFile(output_path, mode="w", filters=filters) as sz:
            for idx, (src_file, arcname) in enumerate(items):
                if cancel_event and cancel_event.is_set():
                    raise ConversionCancelledError("Conversion cancelled.")
                sz.write(src_file, arcname=arcname)
                if progress_callback:
                    progress_callback(50 + int((idx + 1) / total * 50))
    else:
        raise ConversionError(f"Unsupported target archive format: {fmt}")

    if progress_callback:
        progress_callback(100)
    return output_path


class ArchiveConverter(BaseConverter):
    name = "archive"
    category = FileCategory.ARCHIVE
    supported_inputs = {"zip", "7z", "tar", "tar.gz"}

    def get_target_formats(self, file_info: FileInfo) -> list[str]:
        src = file_info.detected_format
        return [fmt for fmt in ARCHIVE_TARGET_FORMATS if fmt != src]

    def get_options(self, file_info: FileInfo, target_format: str) -> list[OptionSpec]:
        if target_format.lower() in ("tar", "extract"):
            return []
        return [
            ChoiceOption(
                key="compression_level",
                label_key="opt.compression_level",
                choices=[
                    ("store", "opt.comp_store"),
                    ("fast", "opt.comp_fast"),
                    ("normal", "opt.comp_normal"),
                    ("max", "opt.comp_max"),
                ],
                default="normal",
            )
        ]

    def convert(
        self,
        task: ConversionTask,
        output_path: Path,
        progress_callback: ProgressCallback | None = None,
        cancel_event: threading.Event | None = None,
        ffmpeg_path: str = "",
        eta_callback: EtaCallback | None = None,
    ) -> list[Path]:
        if cancel_event and cancel_event.is_set():
            raise ConversionCancelledError("Conversion cancelled.")

        if progress_callback:
            progress_callback(10)

        if task.target_format.lower() == "extract":
            try:
                output_path.mkdir(parents=True, exist_ok=True)
                _safe_extract_archive(
                    task.file_info.path, task.file_info.detected_format, output_path
                )
            except ConversionCancelledError:
                raise
            except ConversionError:
                raise
            except Exception as exc:
                raise ConversionError(f"Archive extraction failed: {exc}") from exc
            if progress_callback:
                progress_callback(100)
            return [output_path]

        try:
            with tempfile.TemporaryDirectory(prefix="aio_arc_") as tmp:
                tmp_dir = Path(tmp)
                _safe_extract_archive(
                    task.file_info.path, task.file_info.detected_format, tmp_dir
                )
                if cancel_event and cancel_event.is_set():
                    raise ConversionCancelledError("Conversion cancelled.")
                if progress_callback:
                    progress_callback(50)

                pack_directory_to_archive(
                    source_dir=tmp_dir,
                    output_path=output_path,
                    target_format=task.target_format,
                    compression_level=str(task.options.get("compression_level", "normal")),
                    progress_callback=progress_callback,
                    cancel_event=cancel_event,
                )
        except ConversionCancelledError:
            raise
        except ConversionError:
            raise
        except Exception as exc:
            raise ConversionError(f"Archive conversion failed: {exc}") from exc

        return [output_path]
