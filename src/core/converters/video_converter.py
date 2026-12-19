from __future__ import annotations

from pathlib import Path
import threading
from typing import Any

from core.converters.audio_converter import (
    AUDIO_TARGET_FORMATS,
    build_audio_ffmpeg_args,
    compute_trim_args_and_duration,
    get_audio_options,
)
from core.ffmpeg_utils import (
    detect_gpu_h264_encoder,
    parse_timestamp_seconds,
    run_ffmpeg_with_progress,
)
from core.models import (
    ChoiceOption,
    ConversionError,
    ConversionTask,
    FileCategory,
    FileInfo,
    IntOption,
    OptionSpec,
    SliderOption,
    TextOption,
)
from core.registry import BaseConverter, EtaCallback, ProgressCallback

VIDEO_TARGET_FORMATS = ["mp4", "mkv", "webm", "mov", "avi", "gif"]
SNAPSHOT_TARGET_FORMATS = ["png", "jpg"]


class VideoConverter(BaseConverter):
    name = "video"
    category = FileCategory.VIDEO
    supported_inputs = {
        "mp4",
        "mkv",
        "mov",
        "avi",
        "webm",
        "hevc",
        "flv",
        "wmv",
        "m4v",
        "ts",
        "mts",
        "mpeg",
        "mpg",
        "3gp",
    }

    def get_target_formats(self, file_info: FileInfo) -> list[str]:
        src = file_info.detected_format
        video_targets = [fmt for fmt in VIDEO_TARGET_FORMATS if fmt != src]
        if src in VIDEO_TARGET_FORMATS:
            video_targets.append(src)
        # Cross-category: extract audio or capture still frame snapshot (PNG/JPG)
        return video_targets + list(AUDIO_TARGET_FORMATS) + list(SNAPSHOT_TARGET_FORMATS)

    def get_options(self, file_info: FileInfo, target_format: str) -> list[OptionSpec]:
        fmt = target_format.lower()

        # Cross-category video -> audio extraction
        if fmt in AUDIO_TARGET_FORMATS:
            return get_audio_options(fmt)

        # Cross-category video -> still image snapshot
        if fmt in SNAPSHOT_TARGET_FORMATS:
            opts: list[OptionSpec] = [
                TextOption(
                    key="snapshot_time",
                    label_key="opt.snapshot_time",
                    default="",
                    placeholder_key="opt.snapshot_placeholder",
                ),
                ChoiceOption(
                    key="resolution",
                    label_key="opt.resolution",
                    choices=[
                        ("original", "opt.keep_original"),
                        ("1080", "1080p"),
                        ("720", "720p"),
                        ("480", "480p"),
                    ],
                    default="original",
                ),
            ]
            if fmt == "jpg":
                opts.append(
                    SliderOption(
                        key="quality",
                        label_key="opt.quality",
                        min_value=1,
                        max_value=100,
                        default=90,
                        suffix="%",
                    )
                )
            return opts

        # Video -> animated GIF
        if fmt == "gif":
            return [
                ChoiceOption(
                    key="gif_fps",
                    label_key="opt.fps",
                    choices=[
                        ("10", "10 FPS"),
                        ("12", "12 FPS"),
                        ("15", "15 FPS"),
                        ("20", "20 FPS"),
                        ("24", "24 FPS"),
                    ],
                    default="12",
                ),
                ChoiceOption(
                    key="gif_width",
                    label_key="opt.gif_width",
                    choices=[
                        ("original", "opt.keep_original"),
                        ("720", "720 px"),
                        ("480", "480 px"),
                        ("320", "320 px"),
                    ],
                    default="480",
                ),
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

        orig_w = int(file_info.metadata.get("width") or 1920)
        orig_h = int(file_info.metadata.get("height") or 1080)

        if fmt == "webm":
            codec_choices = [("libvpx-vp9", "VP9")]
            default_codec = "libvpx-vp9"
            audio_choices = [
                ("libopus", "Opus (Recommended)"),
                ("mute", "opt.audio_mute"),
            ]
            default_audio = "libopus"
        elif fmt == "avi":
            codec_choices = [
                ("libx264", "H.264 (AVC)"),
                ("mpeg4", "MPEG-4"),
            ]
            default_codec = "libx264"
            audio_choices = [
                ("libmp3lame", "MP3"),
                ("copy", "opt.audio_copy"),
                ("mute", "opt.audio_mute"),
            ]
            default_audio = "libmp3lame"
        else:
            codec_choices = [
                ("libx264", "H.264 (CPU / Universal)"),
                ("auto_gpu", "opt.codec_auto_gpu"),
                ("libx265", "H.265 (HEVC)"),
                ("copy", "opt.stream_copy"),
            ]
            default_codec = "libx264"
            audio_choices = [
                ("aac", "AAC"),
                ("copy", "opt.audio_copy"),
                ("mute", "opt.audio_mute"),
            ]
            default_audio = "aac"

        return [
            ChoiceOption(
                key="resolution",
                label_key="opt.resolution",
                choices=[
                    ("original", "opt.keep_original"),
                    ("2160", "4K (2160p)"),
                    ("1080", "1080p (Full HD)"),
                    ("720", "720p (HD)"),
                    ("480", "480p (SD)"),
                    ("360", "360p"),
                    ("custom", "opt.custom_dimensions"),
                ],
                default="original",
            ),
            IntOption(
                key="custom_width",
                label_key="opt.width",
                min_value=64,
                max_value=7680,
                default=orig_w,
                step=2,
                suffix="px",
                depends_on=("resolution", "custom"),
            ),
            IntOption(
                key="custom_height",
                label_key="opt.height",
                min_value=64,
                max_value=4320,
                default=orig_h,
                step=2,
                suffix="px",
                depends_on=("resolution", "custom"),
            ),
            ChoiceOption(
                key="video_codec",
                label_key="opt.video_codec",
                choices=codec_choices,
                default=default_codec,
            ),
            SliderOption(
                key="crf",
                label_key="opt.video_crf",
                min_value=14,
                max_value=38,
                default=23,
                help_key="opt.video_crf_help",
            ),
            IntOption(
                key="target_size_mb",
                label_key="opt.target_size_mb",
                min_value=0,
                max_value=10000,
                default=0,
                step=1,
                suffix="MB",
                help_key="opt.target_size_mb_help",
            ),
            ChoiceOption(
                key="preset",
                label_key="opt.encoding_preset",
                choices=[
                    ("ultrafast", "opt.preset_ultrafast"),
                    ("fast", "opt.preset_fast"),
                    ("medium", "opt.preset_medium"),
                    ("slow", "opt.preset_slow"),
                ],
                default="medium",
            ),
            ChoiceOption(
                key="fps",
                label_key="opt.fps",
                choices=[
                    ("original", "opt.keep_original"),
                    ("60", "60 FPS"),
                    ("30", "30 FPS"),
                    ("24", "24 FPS"),
                ],
                default="original",
            ),
            ChoiceOption(
                key="audio_mode",
                label_key="opt.audio_track",
                choices=audio_choices,
                default=default_audio,
            ),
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

    def _build_video_args(
        self,
        input_path: Path,
        output_path: Path,
        fmt: str,
        opts: dict[str, Any],
        resolved_codec: str,
        pre_trim: list[str],
        post_trim: list[str],
        eff_dur: float | None = None,
    ) -> list[str]:
        args: list[str] = [*pre_trim, "-i", str(input_path), *post_trim]
        res = str(opts.get("resolution", "original"))
        fps = str(opts.get("fps", "original"))
        vcodec = resolved_codec
        target_mb = int(opts.get("target_size_mb", 0) or 0)

        vf_filters: list[str] = []
        if res == "custom":
            cw = max(64, int(opts.get("custom_width", 1280)))
            ch = max(64, int(opts.get("custom_height", 720)))
            cw -= cw % 2
            ch -= ch % 2
            vf_filters.append(f"scale={cw}:{ch}")
        elif res != "original":
            vf_filters.append(f"scale=-2:{res}")

        if fps != "original":
            vf_filters.append(f"fps={fps}")

        if vcodec == "copy" and (vf_filters or target_mb > 0):
            vcodec = "libx264"

        if vf_filters:
            args.extend(["-vf", ",".join(vf_filters)])

        args.extend(["-c:v", vcodec])

        audio_mode = str(opts.get("audio_mode", "aac"))
        audio_kbps = 0 if audio_mode == "mute" else (128 if audio_mode == "libopus" else 192)
        if target_mb > 0 and eff_dur and eff_dur > 0.2:
            # Reserve 6% container overhead; scale audio down if target budget is very tight
            total_kbps = int((target_mb * 8192.0 * 0.94) / eff_dur)
            if audio_kbps > 0 and total_kbps < 400:
                audio_kbps = 96
            target_v_kbps = max(120, total_kbps - audio_kbps)
        else:
            target_v_kbps = 0

        if vcodec != "copy":
            crf = int(opts.get("crf", 23))
            preset = str(opts.get("preset", "medium"))
            if target_v_kbps > 0:
                args.extend(
                    [
                        "-b:v",
                        f"{target_v_kbps}k",
                        "-maxrate",
                        f"{int(target_v_kbps * 1.25)}k",
                        "-bufsize",
                        f"{int(target_v_kbps * 2)}k",
                        "-pix_fmt",
                        "yuv420p",
                    ]
                )
                if vcodec in ("libx264", "libx265"):
                    args.extend(["-preset", preset])
                    if vcodec == "libx265" and fmt in ("mp4", "mov"):
                        args.extend(["-tag:v", "hvc1"])
            elif vcodec in ("libx264", "libx265"):
                args.extend(["-crf", str(crf), "-preset", preset, "-pix_fmt", "yuv420p"])
                if vcodec == "libx265" and fmt in ("mp4", "mov"):
                    args.extend(["-tag:v", "hvc1"])
            elif vcodec == "h264_nvenc":
                nv_preset = {"ultrafast": "p1", "fast": "p3", "medium": "p4", "slow": "p6"}.get(
                    preset, "p4"
                )
                args.extend(["-cq", str(crf), "-preset", nv_preset, "-pix_fmt", "yuv420p"])
            elif vcodec == "h264_qsv":
                args.extend(["-global_quality", str(crf), "-pix_fmt", "yuv420p"])
            elif vcodec == "h264_amf":
                args.extend(["-rc", "cqp", "-qp_i", str(crf), "-qp_p", str(crf), "-pix_fmt", "yuv420p"])
            elif vcodec == "libvpx-vp9":
                args.extend(["-crf", str(crf), "-b:v", "0", "-pix_fmt", "yuv420p"])
            elif vcodec == "mpeg4":
                qscale = max(2, min(31, int(round(crf / 1.5))))
                args.extend(["-q:v", str(qscale)])

        if audio_mode == "mute":
            args.append("-an")
        elif audio_mode == "copy":
            args.extend(["-c:a", "copy"])
        elif audio_mode == "libopus":
            args.extend(["-c:a", "libopus", "-b:a", f"{audio_kbps or 128}k"])
        elif audio_mode == "libmp3lame":
            args.extend(["-c:a", "libmp3lame", "-b:a", f"{audio_kbps or 192}k"])
        else:
            args.extend(["-c:a", "aac", "-b:a", f"{audio_kbps or 192}k"])

        if fmt in ("mp4", "mov"):
            args.extend(["-movflags", "+faststart"])

        args.append(str(output_path))
        return args

    def convert(
        self,
        task: ConversionTask,
        output_path: Path,
        progress_callback: ProgressCallback | None = None,
        cancel_event: threading.Event | None = None,
        ffmpeg_path: str = "",
        eta_callback: EtaCallback | None = None,
    ) -> list[Path]:
        fmt = task.target_format.lower()
        opts = task.options
        duration = task.file_info.metadata.get("duration")
        dur_float = float(duration) if duration else None

        # Cross-category video -> audio
        if fmt in AUDIO_TARGET_FORMATS:
            _, _, eff_dur = compute_trim_args_and_duration(opts, dur_float)
            args = build_audio_ffmpeg_args(
                input_path=task.file_info.path,
                output_path=output_path,
                target_format=fmt,
                options=opts,
                strip_video=True,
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

        # Cross-category video -> still frame snapshot (PNG/JPG)
        if fmt in SNAPSHOT_TARGET_FORMATS:
            snap_ts = parse_timestamp_seconds(str(opts.get("snapshot_time", "")))
            if snap_ts is None:
                snap_ts = min(1.0, dur_float * 0.15) if dur_float and dur_float > 0.5 else 0.0
            args = ["-ss", f"{snap_ts:.3f}", "-i", str(task.file_info.path), "-frames:v", "1"]
            res = str(opts.get("resolution", "original"))
            if res != "original":
                args.extend(["-vf", f"scale=-2:{res}"])
            if fmt == "jpg":
                q = int(opts.get("quality", 90))
                qv = max(2, min(31, int(round(31 - (q / 100.0) * 29))))
                args.extend(["-q:v", str(qv)])
            args.append(str(output_path))
            run_ffmpeg_with_progress(
                args=args,
                duration_sec=None,
                progress_callback=progress_callback,
                cancel_event=cancel_event,
                configured_ffmpeg_path=ffmpeg_path,
            )
            return [output_path]

        # Video -> GIF
        if fmt == "gif":
            pre_trim, post_trim, eff_dur = compute_trim_args_and_duration(opts, dur_float)
            gif_fps = str(opts.get("gif_fps", "12"))
            gif_w = str(opts.get("gif_width", "480"))
            scale_expr = f"scale={gif_w}:-1:flags=lanczos," if gif_w != "original" else ""
            vf = (
                f"fps={gif_fps},{scale_expr}"
                "split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse"
            )
            args = [
                *pre_trim,
                "-i",
                str(task.file_info.path),
                *post_trim,
                "-vf",
                vf,
                "-loop",
                "0",
                str(output_path),
            ]
            run_ffmpeg_with_progress(
                args=args,
                duration_sec=eff_dur,
                progress_callback=progress_callback,
                cancel_event=cancel_event,
                configured_ffmpeg_path=ffmpeg_path,
                eta_callback=eta_callback,
            )
            return [output_path]

        if fmt not in VIDEO_TARGET_FORMATS:
            raise ConversionError(f"Unsupported target video format: {fmt}")

        pre_trim, post_trim, eff_dur = compute_trim_args_and_duration(opts, dur_float)
        requested_codec = str(opts.get("video_codec", "libx264"))

        if requested_codec == "auto_gpu":
            gpu_enc = detect_gpu_h264_encoder(ffmpeg_path)
            if gpu_enc:
                try:
                    gpu_args = self._build_video_args(
                        task.file_info.path,
                        output_path,
                        fmt,
                        opts,
                        gpu_enc,
                        pre_trim,
                        post_trim,
                        eff_dur=eff_dur,
                    )
                    run_ffmpeg_with_progress(
                        args=gpu_args,
                        duration_sec=eff_dur,
                        progress_callback=progress_callback,
                        cancel_event=cancel_event,
                        configured_ffmpeg_path=ffmpeg_path,
                        eta_callback=eta_callback,
                    )
                    return [output_path]
                except ConversionError:
                    pass
            resolved_codec = "libx264"
        else:
            resolved_codec = requested_codec

        args = self._build_video_args(
            task.file_info.path,
            output_path,
            fmt,
            opts,
            resolved_codec,
            pre_trim,
            post_trim,
            eff_dur=eff_dur,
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
