from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
from typing import Any, Callable

from core.models import ConversionCancelledError, ConversionError

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def _candidate_bin_dirs() -> list[Path]:
    dirs: list[Path] = []
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        dirs.append(exe_dir / "bin")
        dirs.append(exe_dir)
    else:
        repo_root = Path(__file__).resolve().parents[2]
        dirs.append(repo_root / "bin")
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        dirs.append(Path(local_app_data) / "AllInOneConverter" / "bin")
        dirs.append(Path(local_app_data) / "yt-dlp")
    return dirs


def find_ffmpeg(configured_path: str = "") -> str | None:
    if configured_path:
        p = Path(configured_path)
        if p.is_file():
            return str(p)
        if p.is_dir():
            cand = p / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
            if cand.is_file():
                return str(cand)

    exe_name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    for d in _candidate_bin_dirs():
        cand = d / exe_name
        if cand.is_file():
            return str(cand)

    found = shutil.which("ffmpeg")
    if found:
        return found
    return None


def find_ffprobe(configured_ffmpeg_path: str = "") -> str | None:
    probe_name = "ffprobe.exe" if os.name == "nt" else "ffprobe"
    ffmpeg = find_ffmpeg(configured_ffmpeg_path)
    if ffmpeg:
        sibling = Path(ffmpeg).with_name(probe_name)
        if sibling.is_file():
            return str(sibling)

    for d in _candidate_bin_dirs():
        cand = d / probe_name
        if cand.is_file():
            return str(cand)

    return shutil.which("ffprobe")


def _parse_fps(rate_str: str | None) -> float | None:
    if not rate_str or rate_str in ("0/0", "N/A"):
        return None
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        try:
            d = float(den)
            if d > 0:
                return round(float(num) / d, 2)
        except ValueError:
            return None
    try:
        return round(float(rate_str), 2)
    except ValueError:
        return None


def probe_media(file_path: Path, configured_ffmpeg_path: str = "") -> dict[str, Any]:
    ffprobe = find_ffprobe(configured_ffmpeg_path)
    if not ffprobe:
        return {}

    cmd = [
        ffprobe,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(file_path),
    ]
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception:
        return {}

    if res.returncode != 0 or not res.stdout.strip():
        return {}

    try:
        data = json.loads(res.stdout)
    except json.JSONDecodeError:
        return {}

    meta: dict[str, Any] = {}
    fmt = data.get("format") or {}
    if fmt.get("duration"):
        try:
            meta["duration"] = float(fmt["duration"])
        except ValueError:
            pass
    if fmt.get("bit_rate"):
        try:
            meta["bitrate"] = int(fmt["bit_rate"])
        except ValueError:
            pass
    if fmt.get("format_name"):
        meta["container"] = str(fmt["format_name"])

    streams = data.get("streams") or []
    has_video = False
    has_audio = False
    for stream in streams:
        codec_type = stream.get("codec_type")
        if codec_type == "video" and not has_video:
            # Skip attached cover art (mjpeg/png with attached_pic disposition)
            disp = stream.get("disposition") or {}
            if disp.get("attached_pic") == 1:
                continue
            has_video = True
            meta["video_codec"] = stream.get("codec_name")
            if stream.get("width"):
                meta["width"] = int(stream["width"])
            if stream.get("height"):
                meta["height"] = int(stream["height"])
            fps = _parse_fps(stream.get("avg_frame_rate") or stream.get("r_frame_rate"))
            if fps:
                meta["fps"] = fps
            if "duration" not in meta and stream.get("duration"):
                try:
                    meta["duration"] = float(stream["duration"])
                except ValueError:
                    pass
        elif codec_type == "audio" and not has_audio:
            has_audio = True
            meta["audio_codec"] = stream.get("codec_name")
            if stream.get("sample_rate"):
                try:
                    meta["sample_rate"] = int(stream["sample_rate"])
                except ValueError:
                    pass
            if stream.get("channels"):
                try:
                    meta["channels"] = int(stream["channels"])
                except ValueError:
                    pass
            if "duration" not in meta and stream.get("duration"):
                try:
                    meta["duration"] = float(stream["duration"])
                except ValueError:
                    pass

    meta["has_video"] = has_video
    meta["has_audio"] = has_audio
    return meta


def format_eta(seconds: float | None) -> str:
    if seconds is None or seconds < 0:
        return ""
    total = int(round(seconds))
    mins, secs = divmod(total, 60)
    hrs, mins = divmod(mins, 60)
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def run_ffmpeg_with_progress(
    args: list[str],
    duration_sec: float | None = None,
    progress_callback: Callable[[int], None] | None = None,
    cancel_event: threading.Event | None = None,
    configured_ffmpeg_path: str = "",
    eta_callback: Callable[[float | None], None] | None = None,
) -> None:
    ffmpeg = find_ffmpeg(configured_ffmpeg_path)
    if not ffmpeg:
        raise ConversionError(
            "FFmpeg not found. Please install FFmpeg or set its path in Settings."
        )

    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-progress",
        "pipe:1",
        "-nostats",
        *args,
    ]

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=CREATE_NO_WINDOW,
    )

    stderr_lines: list[str] = []

    def _read_stderr() -> None:
        if proc.stderr:
            for line in proc.stderr:
                stderr_lines.append(line.rstrip())

    stderr_thread = threading.Thread(target=_read_stderr, daemon=True)
    stderr_thread.start()

    last_pct = 0
    current_sec = 0.0
    try:
        if proc.stdout:
            for raw_line in proc.stdout:
                if cancel_event and cancel_event.is_set():
                    proc.terminate()
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                    raise ConversionCancelledError("Conversion cancelled by user.")

                line = raw_line.strip()
                if not line or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                if k == "out_time_us" and duration_sec and duration_sec > 0:
                    try:
                        us = int(v)
                        if us >= 0:
                            current_sec = us / 1_000_000.0
                            pct = int(min(99, max(0, current_sec / duration_sec * 100.0)))
                            if pct > last_pct:
                                last_pct = pct
                                if progress_callback:
                                    progress_callback(pct)
                    except ValueError:
                        pass
                elif k == "speed" and duration_sec and duration_sec > 0 and eta_callback:
                    s_clean = v.strip().rstrip("x")
                    try:
                        spd = float(s_clean)
                        if spd > 0.01:
                            rem = max(0.0, (duration_sec - current_sec) / spd)
                            eta_callback(rem)
                    except ValueError:
                        pass
                elif k == "progress" and v == "end":
                    if eta_callback:
                        eta_callback(None)
                    if progress_callback:
                        progress_callback(100)

        ret = proc.wait()
        stderr_thread.join(timeout=2)

        if cancel_event and cancel_event.is_set():
            raise ConversionCancelledError("Conversion cancelled by user.")

        if ret != 0:
            err_msg = "\n".join(stderr_lines[-8:]).strip() or f"FFmpeg exited with code {ret}"
            raise ConversionError(err_msg)

        if progress_callback:
            progress_callback(100)
    finally:
        if proc.poll() is None:
            proc.kill()


_GPU_ENCODER_CACHE: dict[str, str | None] = {}


def parse_timestamp_seconds(raw: str) -> float | None:
    """Parse flexible timestamp strings like '5', '12.5', '01:30', or '00:01:30.5'."""
    text = raw.strip()
    if not text:
        return None
    parts = text.split(":")
    try:
        if len(parts) == 1:
            val = float(parts[0])
        elif len(parts) == 2:
            val = float(parts[0]) * 60.0 + float(parts[1])
        elif len(parts) == 3:
            val = float(parts[0]) * 3600.0 + float(parts[1]) * 60.0 + float(parts[2])
        else:
            raise ValueError("too many colons")
    except ValueError as exc:
        raise ConversionError(
            f"Invalid timestamp '{raw}'. Use seconds (e.g. 5) or HH:MM:SS (e.g. 00:00:05)."
        ) from exc
    if val < 0:
        raise ConversionError(f"Timestamp must be non-negative: '{raw}'")
    return val


def detect_gpu_h264_encoder(configured_ffmpeg_path: str = "") -> str | None:
    """Detect a working Windows hardware H.264 encoder (NVENC / QSV / AMF), cached."""
    ffmpeg = find_ffmpeg(configured_ffmpeg_path)
    if not ffmpeg:
        return None
    if ffmpeg in _GPU_ENCODER_CACHE:
        return _GPU_ENCODER_CACHE[ffmpeg]

    try:
        enc_res = subprocess.run(
            [ffmpeg, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=6,
            creationflags=CREATE_NO_WINDOW,
        )
        available_text = enc_res.stdout or ""
    except Exception:
        _GPU_ENCODER_CACHE[ffmpeg] = None
        return None

    for candidate in ("h264_nvenc", "h264_qsv", "h264_amf"):
        if candidate not in available_text:
            continue
        try:
            probe = subprocess.run(
                [
                    ffmpeg,
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=black:s=128x128:d=0.05",
                    "-c:v",
                    candidate,
                    "-f",
                    "null",
                    "-",
                ],
                capture_output=True,
                timeout=6,
                creationflags=CREATE_NO_WINDOW,
            )
            if probe.returncode == 0:
                _GPU_ENCODER_CACHE[ffmpeg] = candidate
                return candidate
        except Exception:
            continue

    _GPU_ENCODER_CACHE[ffmpeg] = None
    return None

