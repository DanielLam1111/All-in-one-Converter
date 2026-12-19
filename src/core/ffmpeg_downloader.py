from __future__ import annotations

import os
from pathlib import Path
import shutil
import tempfile
import threading
from typing import Callable
import urllib.request
import zipfile

from core.models import ConversionCancelledError, ConversionError

FFMPEG_DOWNLOAD_URLS = [
    "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip",
    "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip",
]


def get_local_ffmpeg_bin_dir() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        dest = Path(local_app_data) / "AllInOneConverter" / "bin"
    else:
        dest = Path.home() / ".allinoneconverter" / "bin"
    dest.mkdir(parents=True, exist_ok=True)
    return dest


def extract_ffmpeg_from_zip(zip_path: Path, dest_dir: Path) -> Path:
    """Extract ffmpeg.exe and ffprobe.exe from a downloaded FFmpeg ZIP archive."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    extracted_ffmpeg: Path | None = None

    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            if member.is_dir():
                continue
            fname = Path(member.filename).name.lower()
            if fname in ("ffmpeg.exe", "ffprobe.exe"):
                target = dest_dir / fname
                with zf.open(member, "r") as src, target.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                if fname == "ffmpeg.exe":
                    extracted_ffmpeg = target

    if extracted_ffmpeg is None or not extracted_ffmpeg.is_file():
        raise ConversionError("Downloaded archive did not contain ffmpeg.exe.")
    return extracted_ffmpeg


def download_ffmpeg(
    dest_dir: Path | None = None,
    progress_callback: Callable[[int, str], None] | None = None,
    cancel_event: threading.Event | None = None,
    urls: list[str] | None = None,
) -> Path:
    """Download and extract FFmpeg + FFprobe into local app bin folder."""
    target_dir = dest_dir or get_local_ffmpeg_bin_dir()
    candidate_urls = urls or FFMPEG_DOWNLOAD_URLS
    last_error: Exception | None = None

    with tempfile.TemporaryDirectory(prefix="aio_ffmpeg_dl_") as tmp:
        zip_path = Path(tmp) / "ffmpeg.zip"

        for url in candidate_urls:
            if cancel_event and cancel_event.is_set():
                raise ConversionCancelledError("FFmpeg download cancelled.")
            try:
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": "All-in-one-Converter/1.1.0"},
                )
                with urllib.request.urlopen(req, timeout=30) as resp:
                    total_header = resp.headers.get("Content-Length")
                    total_bytes = int(total_header) if total_header and total_header.isdigit() else 0
                    downloaded = 0
                    chunk_size = 128 * 1024

                    with zip_path.open("wb") as out_f:
                        while True:
                            if cancel_event and cancel_event.is_set():
                                raise ConversionCancelledError("FFmpeg download cancelled.")
                            chunk = resp.read(chunk_size)
                            if not chunk:
                                break
                            out_f.write(chunk)
                            downloaded += len(chunk)
                            if progress_callback:
                                if total_bytes > 0:
                                    pct = min(90, int(downloaded * 90 / total_bytes))
                                else:
                                    pct = min(90, int(downloaded / (1024 * 1024)))
                                progress_callback(pct, "downloading")

                if progress_callback:
                    progress_callback(92, "extracting")
                ffmpeg_exe = extract_ffmpeg_from_zip(zip_path, target_dir)
                if progress_callback:
                    progress_callback(100, "done")
                return ffmpeg_exe
            except ConversionCancelledError:
                raise
            except Exception as exc:
                last_error = exc
                continue

    raise ConversionError(f"Unable to download FFmpeg: {last_error}")
