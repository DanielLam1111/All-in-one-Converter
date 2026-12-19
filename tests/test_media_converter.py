from __future__ import annotations

from pathlib import Path
import subprocess

from PIL import Image
import pytest

from core.converters import create_default_registry
from core.detector import detect_file
from core.ffmpeg_utils import CREATE_NO_WINDOW, find_ffmpeg, probe_media
from core.models import ConversionTask

FFMPEG = find_ffmpeg()
pytestmark = pytest.mark.skipif(FFMPEG is None, reason="FFmpeg not available")


def _run_ffmpeg(args: list[str]) -> None:
    assert FFMPEG is not None
    res = subprocess.run(
        [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", *args],
        capture_output=True,
        text=True,
        creationflags=CREATE_NO_WINDOW,
    )
    assert res.returncode == 0, f"FFmpeg failed: {res.stderr}"


def test_hevc_to_mp4_resolution_and_extract_mp3(tmp_path: Path) -> None:
    # Generate a 1-second 720p HEVC video with 48kHz stereo audio
    hevc_mp4 = tmp_path / "clip_hevc.mp4"
    _run_ffmpeg(
        [
            "-f", "lavfi", "-i", "testsrc=duration=1:size=1280x720:rate=24",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1",
            "-c:v", "libx265", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest",
            str(hevc_mp4),
        ]
    )

    info = detect_file(hevc_mp4)
    assert info.metadata.get("video_codec") == "hevc"
    assert info.metadata.get("height") == 720

    registry = create_default_registry()
    targets = registry.get_target_formats(info)
    assert "mp4" in targets
    assert "mp3" in targets
    assert "gif" in targets

    # 1. Convert HEVC -> MP4 at 480p H.264
    conv = registry.resolve_converter(info, "mp4")
    assert conv is not None
    mp4_480 = tmp_path / "clip_480p.mp4"
    progress_ticks: list[int] = []
    conv.convert(
        ConversionTask(
            info,
            "mp4",
            {
                "resolution": "480",
                "video_codec": "libx264",
                "crf": 26,
                "preset": "ultrafast",
                "audio_mode": "aac",
            },
        ),
        mp4_480,
        progress_callback=progress_ticks.append,
    )
    assert mp4_480.is_file()
    meta_out = probe_media(mp4_480)
    assert meta_out.get("height") == 480
    assert meta_out.get("video_codec") == "h264"
    assert progress_ticks[-1] == 100

    # 2. Cross-category: MP4 video -> MP3 audio with custom sample rate & mono
    mp3_opts = registry.get_options(info, "mp3")
    opt_keys = {o.key for o in mp3_opts}
    assert {"sample_rate", "bitrate", "channels"}.issubset(opt_keys)

    mp3_out = tmp_path / "extracted.mp3"
    conv_mp3 = registry.resolve_converter(info, "mp3")
    assert conv_mp3 is not None
    conv_mp3.convert(
        ConversionTask(
            info,
            "mp3",
            {"sample_rate": "22050", "bitrate": "128k", "channels": "1"},
        ),
        mp3_out,
    )
    assert mp3_out.is_file()
    mp3_meta = probe_media(mp3_out)
    assert mp3_meta.get("sample_rate") == 22050
    assert mp3_meta.get("channels") == 1
    assert not mp3_meta.get("has_video")

    # 3. Video -> GIF
    gif_out = tmp_path / "clip.gif"
    conv_gif = registry.resolve_converter(info, "gif")
    assert conv_gif is not None
    conv_gif.convert(
        ConversionTask(info, "gif", {"gif_fps": "10", "gif_width": "320"}),
        gif_out,
    )
    with Image.open(gif_out) as im:
        assert im.format == "GIF"
        assert im.width == 320


def test_wav_to_mp3_sample_rate_and_flac(tmp_path: Path) -> None:
    wav_path = tmp_path / "tone.wav"
    _run_ffmpeg(
        [
            "-f", "lavfi", "-i", "sine=frequency=523:sample_rate=48000:duration=1",
            "-ac", "2",
            str(wav_path),
        ]
    )

    info = detect_file(wav_path)
    assert info.detected_format == "wav"
    assert info.metadata.get("sample_rate") == 48000

    registry = create_default_registry()
    conv = registry.resolve_converter(info, "mp3")
    assert conv is not None

    mp3_out = tmp_path / "tone_22k.mp3"
    conv.convert(
        ConversionTask(
            info,
            "mp3",
            {"sample_rate": "22050", "bitrate": "192k", "channels": "2"},
        ),
        mp3_out,
    )
    meta = probe_media(mp3_out)
    assert meta.get("sample_rate") == 22050
    assert meta.get("channels") == 2

    flac_out = tmp_path / "tone.flac"
    conv.convert(
        ConversionTask(info, "flac", {"sample_rate": "44100", "flac_compression": 5}),
        flac_out,
    )
    flac_meta = probe_media(flac_out)
    assert flac_meta.get("sample_rate") == 44100
    assert flac_meta.get("audio_codec") == "flac"
