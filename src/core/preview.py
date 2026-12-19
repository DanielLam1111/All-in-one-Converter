from __future__ import annotations

from dataclasses import dataclass
import io
from pathlib import Path
import subprocess
from typing import Literal

from core.converters.image_converter import ensure_heif_registered
from core.ffmpeg_utils import CREATE_NO_WINDOW, find_ffmpeg
from core.models import FileCategory, FileInfo

PreviewKind = Literal["image", "text", "none"]


@dataclass(frozen=True)
class PreviewResult:
    kind: PreviewKind
    image_bytes: bytes | None = None
    text: str = ""


# Simple in-memory cache keyed by (resolved_path, mtime_ns)
_PREVIEW_CACHE: dict[tuple[str, int], PreviewResult] = {}
_MAX_CACHE_ENTRIES = 128


def clear_preview_cache() -> None:
    _PREVIEW_CACHE.clear()


def _make_checkerboard_composite(img) -> bytes:
    """Composite RGBA image onto a subtle dark checkerboard so transparency is visible."""
    from PIL import Image, ImageDraw

    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        w, h = rgba.size
        bg = Image.new("RGB", (w, h), (30, 41, 59))
        draw = ImageDraw.Draw(bg)
        tile = 10
        for y in range(0, h, tile):
            for x in range(0, w, tile):
                if ((x // tile) + (y // tile)) % 2 == 0:
                    draw.rectangle([x, y, x + tile - 1, y + tile - 1], fill=(51, 65, 85))
        bg.paste(rgba, mask=rgba.split()[3])
        out = bg
    else:
        out = img.convert("RGB")

    buf = io.BytesIO()
    out.save(buf, format="PNG")
    return buf.getvalue()


def _preview_image(path: Path, max_w: int, max_h: int, detected_format: str = "") -> PreviewResult:
    from PIL import Image, ImageOps

    if detected_format == "svg" or path.suffix.lower() == ".svg":
        try:
            import pymupdf

            with pymupdf.open(str(path)) as doc:
                if len(doc) == 0:
                    return PreviewResult(kind="none")
                page = doc[0]
                rect = page.rect
                scale = min(max_w / max(1.0, rect.width), max_h / max(1.0, rect.height), 4.0)
                scale = max(0.3, scale)
                pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=True)
                img = Image.frombytes("RGBA", [pix.width, pix.height], pix.samples)
                return PreviewResult(kind="image", image_bytes=_make_checkerboard_composite(img))
        except Exception:
            return PreviewResult(kind="none")

    ensure_heif_registered()
    try:
        with Image.open(path) as raw:
            img = ImageOps.exif_transpose(raw)
            img.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
            return PreviewResult(kind="image", image_bytes=_make_checkerboard_composite(img))
    except Exception:
        return PreviewResult(kind="none")


def _preview_video(
    file_info: FileInfo, max_w: int, max_h: int, ffmpeg_path: str = ""
) -> PreviewResult:
    ffmpeg = find_ffmpeg(ffmpeg_path)
    if not ffmpeg:
        return PreviewResult(kind="none")

    dur = float(file_info.metadata.get("duration") or 0.0)
    seek_times = [min(1.0, dur * 0.15), 0.0] if dur > 0.5 else [0.0]

    for ts in seek_times:
        cmd = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{ts:.2f}",
            "-i",
            str(file_info.path),
            "-frames:v",
            "1",
            "-vf",
            f"scale='min({max_w},iw)':'min({max_h},ih)':force_original_aspect_ratio=decrease",
            "-f",
            "image2pipe",
            "-vcodec",
            "png",
            "pipe:1",
        ]
        try:
            res = subprocess.run(
                cmd,
                capture_output=True,
                timeout=8,
                creationflags=CREATE_NO_WINDOW,
            )
            if res.returncode == 0 and res.stdout.startswith(b"\x89PNG"):
                return PreviewResult(kind="image", image_bytes=res.stdout)
        except Exception:
            continue

    return PreviewResult(kind="none")


def _preview_audio(
    file_info: FileInfo, max_w: int, max_h: int, ffmpeg_path: str = ""
) -> PreviewResult:
    ffmpeg = find_ffmpeg(ffmpeg_path)
    if not ffmpeg:
        return PreviewResult(kind="none")

    wave_h = min(110, max_h)
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(file_info.path),
        "-filter_complex",
        f"aformat=channel_layouts=mono,showwavespic=s={max_w}x{wave_h}:colors=#3B82F6",
        "-frames:v",
        "1",
        "-f",
        "image2pipe",
        "-vcodec",
        "png",
        "pipe:1",
    ]
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            timeout=8,
            creationflags=CREATE_NO_WINDOW,
        )
        if res.returncode == 0 and res.stdout.startswith(b"\x89PNG"):
            return PreviewResult(kind="image", image_bytes=res.stdout)
    except Exception:
        pass
    return PreviewResult(kind="none")


def _preview_pdf(path: Path, max_w: int, max_h: int) -> PreviewResult:
    try:
        import pymupdf

        with pymupdf.open(str(path)) as doc:
            if len(doc) == 0:
                return PreviewResult(kind="none")
            page = doc[0]
            rect = page.rect
            scale = min(max_w / max(1.0, rect.width), max_h / max(1.0, rect.height), 2.0)
            scale = max(0.2, scale)
            pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
            return PreviewResult(kind="image", image_bytes=pix.tobytes("png"))
    except Exception:
        return PreviewResult(kind="none")


def _truncate_lines(text: str, max_lines: int = 10, max_chars: int = 700) -> str:
    lines = text.splitlines()
    clipped = "\n".join(lines[:max_lines])
    if len(clipped) > max_chars:
        clipped = clipped[:max_chars].rstrip() + "…"
    elif len(lines) > max_lines:
        clipped = clipped.rstrip() + "\n…"
    return clipped.strip()


def _preview_text_or_data(file_info: FileInfo) -> PreviewResult:
    fmt = file_info.detected_format
    path = file_info.path

    try:
        if fmt == "docx":
            import docx

            doc = docx.Document(str(path))
            lines = [p.text for p in doc.paragraphs if p.text.strip()][:12]
            snippet = _truncate_lines("\n".join(lines))
            return PreviewResult(kind="text", text=snippet) if snippet else PreviewResult(kind="none")

        if fmt == "xlsx":
            import openpyxl

            wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
            try:
                ws = wb.active
                rows = []
                for idx, row in enumerate(ws.iter_rows(values_only=True)):
                    if idx >= 8:
                        break
                    cells = ["" if v is None else str(v) for v in row[:8]]
                    rows.append(" | ".join(cells))
                snippet = _truncate_lines("\n".join(rows), max_lines=8)
                return PreviewResult(kind="text", text=snippet) if snippet else PreviewResult(kind="none")
            finally:
                wb.close()

        # Plain text / Markdown / HTML / CSV / JSON / YAML
        raw_bytes = path.read_bytes()[:8192]
        text = None
        for enc in ("utf-8-sig", "utf-8", "cp950", "gbk", "latin-1"):
            try:
                text = raw_bytes.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if not text:
            return PreviewResult(kind="none")
        snippet = _truncate_lines(text)
        return PreviewResult(kind="text", text=snippet) if snippet else PreviewResult(kind="none")
    except Exception:
        return PreviewResult(kind="none")


def _fmt_bytes(n: int) -> str:
    size = float(max(0, n))
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024.0 or unit == "GB":
            return f"{int(size)} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{n} B"


def _preview_archive(file_info: FileInfo) -> PreviewResult:
    fmt = file_info.detected_format
    path = file_info.path
    entries: list[tuple[str, int]] = []
    try:
        if fmt == "zip":
            import zipfile

            with zipfile.ZipFile(path, "r") as zf:
                for info in zf.infolist():
                    if not info.is_dir():
                        entries.append((info.filename, info.file_size))
        elif fmt in ("tar", "tar.gz"):
            import tarfile

            mode = "r:gz" if fmt == "tar.gz" else "r:*"
            with tarfile.open(path, mode) as tf:
                for m in tf.getmembers():
                    if m.isfile():
                        entries.append((m.name, m.size))
        elif fmt == "7z":
            import py7zr

            with py7zr.SevenZipFile(path, mode="r") as sz:
                for info in sz.list():
                    if not info.is_directory:
                        entries.append((info.filename, info.uncompressed))
        else:
            return PreviewResult(kind="none")
    except Exception:
        return PreviewResult(kind="none")

    if not entries:
        return PreviewResult(kind="none")

    max_show = 18
    lines = [f"{name}  ({_fmt_bytes(sz)})" for name, sz in entries[:max_show]]
    if len(entries) > max_show:
        lines.append(f"… +{len(entries) - max_show} more files (total: {len(entries)})")
    return PreviewResult(kind="text", text="\n".join(lines))


def generate_preview(
    file_info: FileInfo,
    ffmpeg_path: str = "",
    max_width: int = 420,
    max_height: int = 180,
) -> PreviewResult:
    """Generate a cached visual or text preview for previewable file types."""
    if file_info.category == FileCategory.UNKNOWN:
        return PreviewResult(kind="none")

    try:
        mtime_ns = file_info.path.stat().st_mtime_ns
    except OSError:
        return PreviewResult(kind="none")

    cache_key = (str(file_info.path), mtime_ns)
    cached = _PREVIEW_CACHE.get(cache_key)
    if cached is not None:
        return cached

    if file_info.category == FileCategory.IMAGE:
        result = _preview_image(
            file_info.path, max_width, max_height, detected_format=file_info.detected_format
        )
    elif file_info.category == FileCategory.VIDEO:
        result = _preview_video(file_info, max_width, max_height, ffmpeg_path=ffmpeg_path)
    elif file_info.category == FileCategory.AUDIO:
        result = _preview_audio(file_info, max_width, max_height, ffmpeg_path=ffmpeg_path)
    elif file_info.detected_format == "pdf":
        result = _preview_pdf(file_info.path, max_width, max_height)
    elif file_info.category == FileCategory.ARCHIVE:
        result = _preview_archive(file_info)
    elif file_info.category in (FileCategory.DOCUMENT, FileCategory.DATA):
        result = _preview_text_or_data(file_info)
    else:
        result = PreviewResult(kind="none")

    if len(_PREVIEW_CACHE) >= _MAX_CACHE_ENTRIES:
        _PREVIEW_CACHE.pop(next(iter(_PREVIEW_CACHE)))
    _PREVIEW_CACHE[cache_key] = result
    return result
