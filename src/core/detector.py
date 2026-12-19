from __future__ import annotations

from pathlib import Path
from typing import Any

from core.ffmpeg_utils import probe_media
from core.models import FileCategory, FileInfo

IMAGE_EXTS = {
    "png",
    "jpg",
    "jpeg",
    "webp",
    "bmp",
    "tif",
    "tiff",
    "gif",
    "ico",
    "heic",
    "heif",
    "avif",
    "svg",
}

VIDEO_EXTS = {
    "mp4",
    "mkv",
    "mov",
    "avi",
    "webm",
    "hevc",
    "h265",
    "265",
    "flv",
    "wmv",
    "m4v",
    "ts",
    "mts",
    "mpeg",
    "mpg",
    "3gp",
}

AUDIO_EXTS = {
    "wav",
    "mp3",
    "flac",
    "aac",
    "m4a",
    "ogg",
    "opus",
    "wma",
    "aiff",
    "aif",
}

DOCUMENT_EXTS = {
    "pdf",
    "md",
    "markdown",
    "txt",
    "html",
    "htm",
    "docx",
}

ARCHIVE_EXTS = {
    "zip",
    "7z",
    "tar",
    "tar.gz",
    "tgz",
}

DATA_EXTS = {
    "csv",
    "xlsx",
    "json",
    "yaml",
    "yml",
}

EXT_ALIASES = {
    "jpeg": "jpg",
    "tif": "tiff",
    "h265": "hevc",
    "265": "hevc",
    "markdown": "md",
    "htm": "html",
    "tgz": "tar.gz",
    "yml": "yaml",
    "aif": "aiff",
}


def normalize_extension(path: Path) -> str:
    name_lower = path.name.lower()
    if name_lower.endswith(".tar.gz"):
        return "tar.gz"
    suffix = path.suffix.lower().lstrip(".")
    return EXT_ALIASES.get(suffix, suffix)


def _sniff_magic(path: Path) -> str | None:
    try:
        with path.open("rb") as f:
            header = f.read(512)
    except OSError:
        return None

    if len(header) < 4:
        return None
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if header.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if header.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if header.startswith(b"BM"):
        return "bmp"
    if header.startswith((b"II*\x00", b"MM\x00*")):
        return "tiff"
    if header.startswith(b"RIFF") and len(header) >= 12:
        tag = header[8:12]
        if tag == b"WEBP":
            return "webp"
        if tag == b"WAVE":
            return "wav"
        if tag == b"AVI ":
            return "avi"
    if header.startswith(b"%PDF-"):
        return "pdf"
    if header.startswith(b"7z\xbc\xaf\x27\x1c"):
        return "7z"
    if header.startswith(b"\x1f\x8b"):
        return "tar.gz"
    if header.startswith(b"fLaC"):
        return "flac"
    if header.startswith(b"OggS"):
        return "ogg"
    if header.startswith(b"ID3"):
        return "mp3"
    if len(header) >= 12 and header[4:8] == b"ftyp":
        brand = header[8:12]
        if brand in (b"heic", b"heix", b"hevc", b"mif1", b"msf1"):
            return "heic"
        if brand in (b"avif", b"avis"):
            return "avif"
        if brand in (b"M4A ", b"M4B "):
            return "m4a"
        if brand in (b"qt  ",):
            return "mov"
        return "mp4"
    if header.startswith(b"\x1a\x45\xdf\xa3"):
        return "mkv"
    # Note: ZIP magic (PK\x03\x04) is shared by .zip, .docx, .xlsx so rely on ext for office files
    if header.startswith((b"PK\x03\x04", b"PK\x05\x06")):
        return "zip"
    head_lower = header.lstrip().lower()
    if head_lower.startswith(b"<svg") or (head_lower.startswith(b"<?xml") and b"<svg" in head_lower):
        return "svg"
    return None


def _category_for_format(fmt: str) -> FileCategory:
    if fmt in IMAGE_EXTS:
        return FileCategory.IMAGE
    if fmt in VIDEO_EXTS:
        return FileCategory.VIDEO
    if fmt in AUDIO_EXTS:
        return FileCategory.AUDIO
    if fmt in DOCUMENT_EXTS:
        return FileCategory.DOCUMENT
    if fmt in ARCHIVE_EXTS:
        return FileCategory.ARCHIVE
    if fmt in DATA_EXTS:
        return FileCategory.DATA
    return FileCategory.UNKNOWN


def _probe_image_meta(path: Path, detected_format: str = "") -> dict[str, Any]:
    if detected_format == "svg":
        try:
            import pymupdf

            with pymupdf.open(str(path)) as doc:
                if len(doc) > 0:
                    rect = doc[0].rect
                    return {
                        "width": int(round(rect.width)),
                        "height": int(round(rect.height)),
                        "mode": "SVG",
                    }
        except Exception:
            return {}
        return {}
    try:
        from PIL import Image

        try:
            import pillow_heif

            pillow_heif.register_heif_opener()
        except Exception:
            pass

        with Image.open(path) as img:
            return {
                "width": img.width,
                "height": img.height,
                "mode": img.mode,
                "pillow_format": (img.format or "").lower(),
            }
    except Exception:
        return {}


def _probe_pdf_meta(path: Path) -> dict[str, Any]:
    try:
        import pymupdf

        with pymupdf.open(path) as doc:
            return {"pages": len(doc)}
    except Exception:
        return {}


def detect_file(path: Path | str, configured_ffmpeg_path: str = "") -> FileInfo:
    p = Path(path).resolve()
    ext = normalize_extension(p)
    size = p.stat().st_size if p.is_file() else 0

    sniffed = _sniff_magic(p)
    detected = ext

    # Preserve office zip-based extensions (.docx, .xlsx) instead of calling them zip
    if sniffed == "zip" and ext in ("docx", "xlsx"):
        detected = ext
    elif sniffed == "mkv" and ext == "webm":
        detected = "webm"
    elif sniffed == "mp4" and ext in ("mp4", "m4v", "m4a", "mov", "3gp"):
        detected = ext
    elif sniffed == "heic" and ext in ("heic", "heif"):
        detected = ext
    elif not ext and sniffed:
        detected = sniffed
    elif sniffed and _category_for_format(ext) == FileCategory.UNKNOWN:
        detected = sniffed

    category = _category_for_format(detected)
    metadata: dict[str, Any] = {}

    if category == FileCategory.IMAGE:
        metadata.update(_probe_image_meta(p, detected_format=detected))
    elif category in (FileCategory.VIDEO, FileCategory.AUDIO):
        media_meta = probe_media(p, configured_ffmpeg_path=configured_ffmpeg_path)
        metadata.update(media_meta)
        # If container is mp4/mkv/etc. with HEVC codec, record clearly; if raw .hevc keep hevc
        if category == FileCategory.VIDEO and not media_meta.get("has_video") and media_meta.get("has_audio"):
            # Audio-only container (e.g., audio-only webm)
            category = FileCategory.AUDIO
    elif detected == "pdf":
        metadata.update(_probe_pdf_meta(p))

    return FileInfo(
        path=p,
        extension=ext,
        detected_format=detected,
        category=category,
        size_bytes=size,
        metadata=metadata,
    )
