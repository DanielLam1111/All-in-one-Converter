from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core.models import FileCategory, FileInfo


@dataclass(frozen=True)
class QuickPreset:
    preset_id: str
    label_key: str
    target_format: str
    options: dict[str, Any]


IMAGE_PRESETS = [
    QuickPreset(
        preset_id="img_form_500kb",
        label_key="preset.img_form_500kb",
        target_format="jpg",
        options={"quality": 85, "target_size_kb": 500, "strip_exif": True, "resize_mode": "max_1920"},
    ),
    QuickPreset(
        preset_id="img_web_webp",
        label_key="preset.img_web_webp",
        target_format="webp",
        options={"quality": 80, "lossless": False, "resize_mode": "max_1920", "strip_exif": True},
    ),
    QuickPreset(
        preset_id="img_hq_png",
        label_key="preset.img_hq_png",
        target_format="png",
        options={"png_compress_level": 6, "resize_mode": "original"},
    ),
]

VIDEO_PRESETS = [
    QuickPreset(
        preset_id="vid_discord_8mb",
        label_key="preset.vid_discord_8mb",
        target_format="mp4",
        options={
            "resolution": "720",
            "video_codec": "libx264",
            "target_size_mb": 8,
            "preset": "fast",
            "audio_mode": "aac",
        },
    ),
    QuickPreset(
        preset_id="vid_1080_gpu",
        label_key="preset.vid_1080_gpu",
        target_format="mp4",
        options={
            "resolution": "1080",
            "video_codec": "auto_gpu",
            "crf": 22,
            "preset": "medium",
            "audio_mode": "aac",
        },
    ),
    QuickPreset(
        preset_id="vid_extract_mp3",
        label_key="preset.vid_extract_mp3",
        target_format="mp3",
        options={"sample_rate": "44100", "bitrate": "192k", "channels": "2"},
    ),
]

AUDIO_PRESETS = [
    QuickPreset(
        preset_id="aud_music_mp3",
        label_key="preset.aud_music_mp3",
        target_format="mp3",
        options={"sample_rate": "44100", "bitrate": "192k", "channels": "2", "audio_volume": "original"},
    ),
    QuickPreset(
        preset_id="aud_podcast",
        label_key="preset.aud_podcast",
        target_format="mp3",
        options={"sample_rate": "22050", "bitrate": "96k", "channels": "1", "audio_volume": "loudnorm"},
    ),
    QuickPreset(
        preset_id="aud_flac",
        label_key="preset.aud_flac",
        target_format="flac",
        options={"sample_rate": "original", "flac_compression": 5, "audio_volume": "original"},
    ),
]

PDF_PRESETS = [
    QuickPreset(
        preset_id="pdf_email_compress",
        label_key="preset.pdf_email_compress",
        target_format="pdf",
        options={"pdf_compress_level": "high"},
    ),
    QuickPreset(
        preset_id="pdf_pages_png",
        label_key="preset.pdf_pages_png",
        target_format="png",
        options={"pdf_dpi": "150"},
    ),
]


def get_presets_for_file(file_info: FileInfo) -> list[QuickPreset]:
    if file_info.category == FileCategory.IMAGE:
        return list(IMAGE_PRESETS)
    if file_info.category == FileCategory.VIDEO:
        return list(VIDEO_PRESETS)
    if file_info.category == FileCategory.AUDIO:
        return list(AUDIO_PRESETS)
    if file_info.detected_format == "pdf":
        return list(PDF_PRESETS)
    return []
