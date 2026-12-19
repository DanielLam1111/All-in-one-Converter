from __future__ import annotations

from pathlib import Path
import threading
from typing import Any

from core.ffmpeg_utils import parse_timestamp_seconds, run_ffmpeg_with_progress
from core.models import (
    ChoiceOption,
    ConversionError,
    ConversionTask,
    FileCategory,
    FileInfo,
    OptionSpec,
    SliderOption,
    TextOption,
)
from core.registry import BaseConverter, EtaCallback, ProgressCallback

AUDIO_TARGET_FORMATS = ["mp3", "wav", "flac", "aac", "m4a", "ogg", "opus"]
LOSSY_AUDIO_FORMATS = {"mp3", "aac", "m4a", "ogg", "opus"}


def get_audio_options(target_format: str) -> list[OptionSpec]:
    fmt = target_format.lower()
    opts: list[OptionSpec] = []

    if fmt == "opus":
        sr_choices = [
            ("original", "opt.keep_original"),
            ("48000", "48000 Hz"),
            ("24000", "24000 Hz"),
            ("16000", "16000 Hz"),
            ("12000", "12000 Hz"),
            ("8000", "8000 Hz"),
        ]
    else:
        sr_choices = [
            ("original", "opt.keep_original"),
            ("48000", "48000 Hz"),
            ("44100", "44100 Hz"),
            ("32000", "32000 Hz"),
            ("22050", "22050 Hz"),
            ("16000", "16000 Hz"),
        ]

    opts.append(
        ChoiceOption(
            key="sample_rate",
            label_key="opt.sample_rate",
            choices=sr_choices,
            default="original",
        )
    )

    if fmt in LOSSY_AUDIO_FORMATS:
        opts.append(
            ChoiceOption(
                key="bitrate",
                label_key="opt.audio_bitrate",
                choices=[
                    ("320k", "320 kbps"),
                    ("256k", "256 kbps"),
                    ("192k", "192 kbps"),
                    ("128k", "128 kbps"),
                    ("96k", "96 kbps"),
                    ("64k", "64 kbps"),
                ],
                default="192k",
            )
        )

    if fmt == "wav":
        opts.append(
            ChoiceOption(
                key="wav_codec",
                label_key="opt.wav_bit_depth",
                choices=[
                    ("pcm_s16le", "16-bit PCM"),
                    ("pcm_s24le", "24-bit PCM"),
                    ("pcm_f32le", "32-bit Float"),
                ],
                default="pcm_s16le",
            )
        )

    if fmt == "flac":
        opts.append(
            SliderOption(
                key="flac_compression",
                label_key="opt.flac_compression",
                min_value=0,
                max_value=8,
                default=5,
            )
        )

    opts.append(
        ChoiceOption(
            key="channels",
            label_key="opt.audio_channels",
            choices=[
                ("original", "opt.keep_original"),
                ("2", "opt.channels_stereo"),
                ("1", "opt.channels_mono"),
            ],
            default="original",
        )
    )
    opts.append(
        ChoiceOption(
            key="audio_volume",
            label_key="opt.audio_volume",
            choices=[
                ("original", "opt.keep_original"),
                ("loudnorm", "opt.vol_loudnorm"),
                ("+6dB", "+6 dB"),
                ("+3dB", "+3 dB"),
                ("-3dB", "-3 dB"),
                ("-6dB", "-6 dB"),
            ],
            default="original",
        )
    )
    opts.extend(
        [
            TextOption(
                key="trim_start",
                label_key="opt.trim_start",
                default="",
                placeholder_key="opt.trim_placeholder",
            ),
            TextOption(
                key="trim_end",
                label_key="opt.trim_end",
                default="",
                placeholder_key="opt.trim_placeholder",
            ),
        ]
    )
    return opts


def compute_trim_args_and_duration(
    options: dict[str, Any], source_duration: float | None
) -> tuple[list[str], list[str], float | None]:
    """Return (pre_input_args, post_input_args, effective_duration_sec)."""
    start_sec = parse_timestamp_seconds(str(options.get("trim_start", "")))
    end_sec = parse_timestamp_seconds(str(options.get("trim_end", "")))

    if start_sec is not None and end_sec is not None and end_sec <= start_sec:
        raise ConversionError("Trim end time must be greater than start time.")

    pre_args: list[str] = []
    post_args: list[str] = []
    eff_dur = source_duration

    if start_sec is not None:
        pre_args.extend(["-ss", f"{start_sec:.3f}"])
        if end_sec is not None:
            seg = end_sec - start_sec
            post_args.extend(["-t", f"{seg:.3f}"])
            eff_dur = seg
        elif source_duration is not None:
            eff_dur = max(0.1, source_duration - start_sec)
    elif end_sec is not None:
        post_args.extend(["-t", f"{end_sec:.3f}"])
        eff_dur = end_sec

    return pre_args, post_args, eff_dur


def build_audio_ffmpeg_args(
    input_path: Path,
    output_path: Path,
    target_format: str,
    options: dict[str, Any],
    strip_video: bool = True,
) -> list[str]:
    fmt = target_format.lower()
    pre_trim, post_trim, _ = compute_trim_args_and_duration(options, None)
    args: list[str] = [*pre_trim, "-i", str(input_path), *post_trim]
    if strip_video:
        args.append("-vn")

    if fmt == "mp3":
        args.extend(["-c:a", "libmp3lame", "-b:a", str(options.get("bitrate", "192k"))])
    elif fmt == "wav":
        args.extend(["-c:a", str(options.get("wav_codec", "pcm_s16le"))])
    elif fmt == "flac":
        args.extend(
            [
                "-c:a",
                "flac",
                "-compression_level",
                str(int(options.get("flac_compression", 5))),
            ]
        )
    elif fmt in ("aac", "m4a"):
        args.extend(["-c:a", "aac", "-b:a", str(options.get("bitrate", "192k"))])
    elif fmt == "ogg":
        args.extend(["-c:a", "libvorbis", "-b:a", str(options.get("bitrate", "192k"))])
    elif fmt == "opus":
        args.extend(["-c:a", "libopus", "-b:a", str(options.get("bitrate", "192k"))])
    else:
        raise ConversionError(f"Unsupported target audio format: {fmt}")

    sr = str(options.get("sample_rate", "original"))
    if sr != "original":
        args.extend(["-ar", sr])

    channels = str(options.get("channels", "original"))
    if channels != "original":
        args.extend(["-ac", channels])

    vol = str(options.get("audio_volume", "original"))
    if vol == "loudnorm":
        args.extend(["-af", "loudnorm=I=-16:TP=-1.5:LRA=11"])
    elif vol in ("+6dB", "+3dB", "-3dB", "-6dB"):
        args.extend(["-af", f"volume={vol}"])

    args.append(str(output_path))
    return args


class AudioConverter(BaseConverter):
    name = "audio"
    category = FileCategory.AUDIO
    supported_inputs = {
        "wav",
        "mp3",
        "flac",
        "aac",
        "m4a",
        "ogg",
        "opus",
        "wma",
        "aiff",
    }

    def get_target_formats(self, file_info: FileInfo) -> list[str]:
        src = file_info.detected_format
        others = [fmt for fmt in AUDIO_TARGET_FORMATS if fmt != src]
        if src in AUDIO_TARGET_FORMATS:
            others.append(src)
        return others

    def get_options(self, file_info: FileInfo, target_format: str) -> list[OptionSpec]:
        return get_audio_options(target_format)

    def convert(
        self,
        task: ConversionTask,
        output_path: Path,
        progress_callback: ProgressCallback | None = None,
        cancel_event: threading.Event | None = None,
        ffmpeg_path: str = "",
        eta_callback: EtaCallback | None = None,
    ) -> list[Path]:
        args = build_audio_ffmpeg_args(
            input_path=task.file_info.path,
            output_path=output_path,
            target_format=task.target_format,
            options=task.options,
            strip_video=True,
        )
        duration = task.file_info.metadata.get("duration")
        _, _, eff_dur = compute_trim_args_and_duration(
            task.options, float(duration) if duration else None
        )
        run_ffmpeg_with_progress(
            args=args,
            duration_sec=eff_dur,
            progress_callback=progress_callback,
            cancel_event=cancel_event,
            configured_ffmpeg_path=ffmpeg_path,
            eta_callback=eta_callback,
        )
        return [output_path]
