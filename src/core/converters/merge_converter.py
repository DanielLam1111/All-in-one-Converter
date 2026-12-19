from __future__ import annotations

from pathlib import Path
import threading
from typing import Callable

from core.converters.archive_converter import pack_items_to_archive
from core.converters.image_converter import (
    ensure_heif_registered,
    flatten_alpha,
    save_images_as_pdf,
)
from core.models import (
    BoolOption,
    ChoiceOption,
    ConversionCancelledError,
    ConversionError,
    IntOption,
    MergeTask,
    OptionSpec,
    SliderOption,
)

ProgressCallback = Callable[[int], None]


def get_merge_options(merge_type: str) -> list[OptionSpec]:
    if merge_type == "images_to_pdf":
        return [
            ChoiceOption(
                key="pdf_page_size",
                label_key="opt.pdf_page_size",
                choices=[
                    ("a4", "opt.page_a4"),
                    ("a4_landscape", "opt.page_a4_landscape"),
                    ("original", "opt.page_original"),
                ],
                default="a4",
            ),
            ChoiceOption(
                key="pdf_margin",
                label_key="opt.pdf_margin",
                choices=[
                    ("0", "0 pt"),
                    ("20", "20 pt"),
                    ("40", "40 pt"),
                ],
                default="20",
            ),
            SliderOption(
                key="quality",
                label_key="opt.quality",
                min_value=1,
                max_value=100,
                default=90,
                suffix="%",
            ),
            ChoiceOption(
                key="bg_color",
                label_key="opt.bg_color",
                choices=[
                    ("#FFFFFF", "opt.bg_white"),
                    ("#000000", "opt.bg_black"),
                ],
                default="#FFFFFF",
            ),
        ]

    if merge_type == "images_to_gif":
        return [
            IntOption(
                key="frame_duration_ms",
                label_key="opt.gif_frame_duration",
                min_value=50,
                max_value=5000,
                default=500,
                step=50,
                suffix="ms",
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
                default="720",
            ),
            BoolOption(
                key="gif_loop",
                label_key="opt.gif_loop",
                default=True,
            ),
        ]

    if merge_type == "merge_pdfs":
        return []

    if merge_type == "pack_archive":
        return [
            ChoiceOption(
                key="archive_format",
                label_key="opt.archive_format",
                choices=[
                    ("zip", "ZIP (.zip)"),
                    ("7z", "7-Zip (.7z)"),
                    ("tar.gz", "TAR.GZ (.tar.gz)"),
                    ("tar", "TAR (.tar)"),
                ],
                default="zip",
            ),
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
            ),
        ]

    return []


def run_merge_task(
    task: MergeTask,
    progress_callback: ProgressCallback | None = None,
    cancel_event: threading.Event | None = None,
) -> Path:
    if not task.input_files:
        raise ConversionError("No input files provided for merge operation.")

    task.output_path.parent.mkdir(parents=True, exist_ok=True)
    mtype = task.merge_type
    opts = task.options

    if mtype == "images_to_pdf":
        from PIL import Image, ImageOps

        ensure_heif_registered()
        images = []
        total = len(task.input_files)
        try:
            for idx, info in enumerate(task.input_files):
                if cancel_event and cancel_event.is_set():
                    raise ConversionCancelledError("Merge cancelled.")
                with Image.open(info.path) as raw:
                    images.append(ImageOps.exif_transpose(raw).copy())
                if progress_callback:
                    progress_callback(int((idx + 1) / total * 75))

            save_images_as_pdf(
                images=images,
                output_path=task.output_path,
                page_size=str(opts.get("pdf_page_size", "a4")),
                margin_pt=int(opts.get("pdf_margin", "20")),
                quality=int(opts.get("quality", 90)),
                bg_hex=str(opts.get("bg_color", "#FFFFFF")),
            )
        finally:
            for im in images:
                im.close()
        if progress_callback:
            progress_callback(100)
        return task.output_path

    if mtype == "images_to_gif":
        from PIL import Image, ImageOps

        ensure_heif_registered()
        frames = []
        total = len(task.input_files)
        width_opt = str(opts.get("gif_width", "720"))
        duration_ms = int(opts.get("frame_duration_ms", 500))
        loop_val = 0 if bool(opts.get("gif_loop", True)) else 1

        try:
            raw_imgs = []
            for idx, info in enumerate(task.input_files):
                if cancel_event and cancel_event.is_set():
                    raise ConversionCancelledError("Merge cancelled.")
                with Image.open(info.path) as raw:
                    im = flatten_alpha(ImageOps.exif_transpose(raw), "#FFFFFF")
                    if width_opt != "original":
                        max_w = int(width_opt)
                        if im.width > max_w:
                            ratio = max_w / float(im.width)
                            im = im.resize(
                                (max_w, max(1, int(round(im.height * ratio)))),
                                Image.Resampling.LANCZOS,
                            )
                    raw_imgs.append(im)
                if progress_callback:
                    progress_callback(int((idx + 1) / total * 60))

            canvas_w = max(im.width for im in raw_imgs)
            canvas_h = max(im.height for im in raw_imgs)
            for im in raw_imgs:
                canvas = Image.new("RGB", (canvas_w, canvas_h), "#FFFFFF")
                x = (canvas_w - im.width) // 2
                y = (canvas_h - im.height) // 2
                canvas.paste(im, (x, y))
                frames.append(canvas.convert("P", palette=Image.Palette.ADAPTIVE))
                im.close()

            frames[0].save(
                task.output_path,
                format="GIF",
                save_all=True,
                append_images=frames[1:],
                duration=duration_ms,
                loop=loop_val,
                optimize=True,
            )
        finally:
            for fr in frames:
                fr.close()

        if progress_callback:
            progress_callback(100)
        return task.output_path

    if mtype == "merge_pdfs":
        import pymupdf

        out_doc = pymupdf.open()
        total = len(task.input_files)
        try:
            for idx, info in enumerate(task.input_files):
                if cancel_event and cancel_event.is_set():
                    raise ConversionCancelledError("Merge cancelled.")
                with pymupdf.open(str(info.path)) as src_doc:
                    out_doc.insert_pdf(src_doc)
                if progress_callback:
                    progress_callback(int((idx + 1) / total * 90))
            out_doc.save(str(task.output_path), deflate=True)
        finally:
            out_doc.close()
        if progress_callback:
            progress_callback(100)
        return task.output_path

    if mtype == "pack_archive":
        # Avoid duplicate filenames inside the archive
        used_names: dict[str, int] = {}
        items: list[tuple[Path, str]] = []
        for info in task.input_files:
            name = info.path.name
            if name in used_names:
                used_names[name] += 1
                arcname = f"{info.path.stem}_{used_names[name]}{info.path.suffix}"
            else:
                used_names[name] = 0
                arcname = name
            items.append((info.path, arcname))

        arc_fmt = str(opts.get("archive_format", task.target_format or "zip"))
        comp_lvl = str(opts.get("compression_level", "normal"))
        return pack_items_to_archive(
            items=items,
            output_path=task.output_path,
            target_format=arc_fmt,
            compression_level=comp_lvl,
            progress_callback=progress_callback,
            cancel_event=cancel_event,
        )

    raise ConversionError(f"Unknown merge operation: {mtype}")
