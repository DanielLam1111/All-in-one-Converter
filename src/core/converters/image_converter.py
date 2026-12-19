from __future__ import annotations

from pathlib import Path
import threading
from typing import Any

from core.models import (
    BoolOption,
    ChoiceOption,
    ConversionCancelledError,
    ConversionError,
    ConversionTask,
    FileCategory,
    FileInfo,
    IntOption,
    OptionSpec,
    SliderOption,
)
from core.registry import BaseConverter, ProgressCallback

_HEIF_REGISTERED = False


def ensure_heif_registered() -> None:
    global _HEIF_REGISTERED
    if _HEIF_REGISTERED:
        return
    try:
        import pillow_heif

        pillow_heif.register_heif_opener()
        _HEIF_REGISTERED = True
    except Exception:
        pass


def flatten_alpha(img: Any, bg_hex: str = "#FFFFFF") -> Any:
    from PIL import Image

    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, bg_hex)
        bg.paste(rgba, mask=rgba.split()[3])
        return bg
    if img.mode != "RGB":
        return img.convert("RGB")
    return img


def transform_image(img: Any, options: dict[str, Any]) -> Any:
    from PIL import Image

    rot = str(options.get("rotate", "none"))
    if rot == "cw_90":
        return img.transpose(Image.Transpose.ROTATE_270)
    if rot == "180":
        return img.transpose(Image.Transpose.ROTATE_180)
    if rot == "ccw_90":
        return img.transpose(Image.Transpose.ROTATE_90)
    if rot == "flip_h":
        return img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if rot == "flip_v":
        return img.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    return img


def resize_image(img: Any, options: dict[str, Any]) -> Any:
    from PIL import Image

    mode = options.get("resize_mode", "original")
    if mode == "original":
        return img

    w, h = img.size
    if mode in ("max_1920", "max_1280", "max_800"):
        max_dim = int(mode.split("_")[1])
        if max(w, h) <= max_dim:
            return img
        ratio = max_dim / float(max(w, h))
        new_w = max(1, int(round(w * ratio)))
        new_h = max(1, int(round(h * ratio)))
        return img.resize((new_w, new_h), Image.Resampling.LANCZOS)

    if mode == "percent":
        pct = int(options.get("resize_percent", 50))
        new_w = max(1, int(round(w * pct / 100.0)))
        new_h = max(1, int(round(h * pct / 100.0)))
        return img.resize((new_w, new_h), Image.Resampling.LANCZOS)

    if mode == "custom":
        target_w = max(1, int(options.get("custom_width", w)))
        target_h = max(1, int(options.get("custom_height", h)))
        keep_aspect = bool(options.get("keep_aspect", True))
        if keep_aspect:
            copy_img = img.copy()
            copy_img.thumbnail((target_w, target_h), Image.Resampling.LANCZOS)
            return copy_img
        return img.resize((target_w, target_h), Image.Resampling.LANCZOS)

    return img


def save_images_as_pdf(
    images: list[Any],
    output_path: Path,
    page_size: str = "original",
    margin_pt: int = 0,
    quality: int = 90,
    bg_hex: str = "#FFFFFF",
) -> None:
    import io
    import pymupdf

    doc = pymupdf.open()
    try:
        for img in images:
            rgb = flatten_alpha(img, bg_hex)
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=quality)
            img_bytes = buf.getvalue()
            iw, ih = rgb.size

            if page_size == "a4":
                pw, ph = 595.0, 842.0
            elif page_size == "a4_landscape":
                pw, ph = 842.0, 595.0
            else:
                # 1 px = 0.75 pt at 96 DPI, or keep aspect in points
                pw = float(iw) + margin_pt * 2
                ph = float(ih) + margin_pt * 2

            page = doc.new_page(width=pw, height=ph)
            usable_w = max(10.0, pw - margin_pt * 2)
            usable_h = max(10.0, ph - margin_pt * 2)

            scale = min(usable_w / iw, usable_h / ih)
            draw_w = iw * scale
            draw_h = ih * scale
            x0 = (pw - draw_w) / 2.0
            y0 = (ph - draw_h) / 2.0
            rect = pymupdf.Rect(x0, y0, x0 + draw_w, y0 + draw_h)
            page.insert_image(rect, stream=img_bytes)

        doc.save(str(output_path), deflate=True)
    finally:
        doc.close()


class ImageConverter(BaseConverter):
    name = "image"
    category = FileCategory.IMAGE
    supported_inputs = {
        "png",
        "jpg",
        "webp",
        "bmp",
        "tiff",
        "gif",
        "ico",
        "heic",
        "heif",
        "avif",
    }
    _all_targets = ["jpg", "png", "webp", "pdf", "bmp", "tiff", "ico", "gif"]

    def get_target_formats(self, file_info: FileInfo) -> list[str]:
        # Put different formats first, keep same format available at end for compression/resizing
        src = file_info.detected_format
        others = [fmt for fmt in self._all_targets if fmt != src]
        if src in self._all_targets:
            others.append(src)
        return others

    def get_options(self, file_info: FileInfo, target_format: str) -> list[OptionSpec]:
        opts: list[OptionSpec] = []

        if target_format in ("jpg", "webp", "pdf"):
            opts.append(
                SliderOption(
                    key="quality",
                    label_key="opt.quality",
                    min_value=1,
                    max_value=100,
                    default=85,
                    suffix="%",
                    help_key="opt.quality_help",
                )
            )
        if target_format == "webp":
            opts.append(
                BoolOption(
                    key="lossless",
                    label_key="opt.webp_lossless",
                    default=False,
                )
            )
        if target_format == "png":
            opts.append(
                SliderOption(
                    key="png_compress_level",
                    label_key="opt.png_compression",
                    min_value=0,
                    max_value=9,
                    default=6,
                )
            )
        if target_format in ("jpg", "bmp", "pdf"):
            opts.append(
                ChoiceOption(
                    key="bg_color",
                    label_key="opt.bg_color",
                    choices=[
                        ("#FFFFFF", "opt.bg_white"),
                        ("#000000", "opt.bg_black"),
                    ],
                    default="#FFFFFF",
                )
            )
        if target_format == "ico":
            opts.append(
                ChoiceOption(
                    key="ico_size",
                    label_key="opt.ico_size",
                    choices=[
                        ("multi", "opt.ico_multi"),
                        ("256", "256×256"),
                        ("128", "128×128"),
                        ("64", "64×64"),
                        ("48", "48×48"),
                        ("32", "32×32"),
                    ],
                    default="multi",
                )
            )
        if target_format == "pdf":
            opts.append(
                ChoiceOption(
                    key="pdf_page_size",
                    label_key="opt.pdf_page_size",
                    choices=[
                        ("original", "opt.page_original"),
                        ("a4", "opt.page_a4"),
                        ("a4_landscape", "opt.page_a4_landscape"),
                    ],
                    default="original",
                )
            )

        # Rotate / Flip & Resize options
        opts.append(
            ChoiceOption(
                key="rotate",
                label_key="opt.rotate",
                choices=[
                    ("none", "opt.rotate_none"),
                    ("cw_90", "opt.rotate_90"),
                    ("180", "opt.rotate_180"),
                    ("ccw_90", "opt.rotate_270"),
                    ("flip_h", "opt.flip_h"),
                    ("flip_v", "opt.flip_v"),
                ],
                default="none",
            )
        )

        # Resize options (available for all image outputs except ICO which has its own sizes)
        if target_format != "ico":
            orig_w = int(file_info.metadata.get("width") or 1280)
            orig_h = int(file_info.metadata.get("height") or 720)
            opts.extend(
                [
                    ChoiceOption(
                        key="resize_mode",
                        label_key="opt.resize_mode",
                        choices=[
                            ("original", "opt.keep_original"),
                            ("max_1920", "opt.max_1920"),
                            ("max_1280", "opt.max_1280"),
                            ("max_800", "opt.max_800"),
                            ("percent", "opt.scale_percent"),
                            ("custom", "opt.custom_dimensions"),
                        ],
                        default="original",
                    ),
                    SliderOption(
                        key="resize_percent",
                        label_key="opt.resize_percent",
                        min_value=10,
                        max_value=200,
                        default=50,
                        suffix="%",
                        depends_on=("resize_mode", "percent"),
                    ),
                    IntOption(
                        key="custom_width",
                        label_key="opt.width",
                        min_value=16,
                        max_value=16384,
                        default=orig_w,
                        suffix="px",
                        depends_on=("resize_mode", "custom"),
                    ),
                    IntOption(
                        key="custom_height",
                        label_key="opt.height",
                        min_value=16,
                        max_value=16384,
                        default=orig_h,
                        suffix="px",
                        depends_on=("resize_mode", "custom"),
                    ),
                    BoolOption(
                        key="keep_aspect",
                        label_key="opt.keep_aspect",
                        default=True,
                        depends_on=("resize_mode", "custom"),
                    ),
                ]
            )

        if target_format in ("jpg", "webp", "png", "tiff"):
            opts.append(
                BoolOption(
                    key="strip_exif",
                    label_key="opt.strip_exif",
                    default=False,
                )
            )

        return opts

    def convert(
        self,
        task: ConversionTask,
        output_path: Path,
        progress_callback: ProgressCallback | None = None,
        cancel_event: threading.Event | None = None,
        ffmpeg_path: str = "",
    ) -> list[Path]:
        from PIL import Image, ImageOps

        ensure_heif_registered()

        if cancel_event and cancel_event.is_set():
            raise ConversionCancelledError("Conversion cancelled.")

        if progress_callback:
            progress_callback(10)

        opts = task.options
        target = task.target_format.lower()

        try:
            with Image.open(task.file_info.path) as raw_img:
                exif_bytes = raw_img.info.get("exif")
                img = ImageOps.exif_transpose(raw_img)
                if progress_callback:
                    progress_callback(35)

                if cancel_event and cancel_event.is_set():
                    raise ConversionCancelledError("Conversion cancelled.")

                img = transform_image(img, opts)

                if target != "ico":
                    img = resize_image(img, opts)

                if progress_callback:
                    progress_callback(65)

                strip_exif = bool(opts.get("strip_exif", False))
                bg_color = str(opts.get("bg_color", "#FFFFFF"))

                if target == "pdf":
                    save_images_as_pdf(
                        [img],
                        output_path,
                        page_size=str(opts.get("pdf_page_size", "original")),
                        quality=int(opts.get("quality", 85)),
                        bg_hex=bg_color,
                    )
                elif target == "jpg":
                    out_img = flatten_alpha(img, bg_color)
                    save_kwargs: dict[str, Any] = {
                        "format": "JPEG",
                        "quality": int(opts.get("quality", 85)),
                        "optimize": True,
                    }
                    if exif_bytes and not strip_exif:
                        save_kwargs["exif"] = exif_bytes
                    out_img.save(output_path, **save_kwargs)
                elif target == "png":
                    save_kwargs = {
                        "format": "PNG",
                        "compress_level": int(opts.get("png_compress_level", 6)),
                        "optimize": True,
                    }
                    if exif_bytes and not strip_exif:
                        save_kwargs["exif"] = exif_bytes
                    img.save(output_path, **save_kwargs)
                elif target == "webp":
                    save_kwargs = {
                        "format": "WEBP",
                        "quality": int(opts.get("quality", 85)),
                        "lossless": bool(opts.get("lossless", False)),
                        "method": 4,
                    }
                    if exif_bytes and not strip_exif:
                        save_kwargs["exif"] = exif_bytes
                    img.save(output_path, **save_kwargs)
                elif target == "bmp":
                    flatten_alpha(img, bg_color).save(output_path, format="BMP")
                elif target == "tiff":
                    save_kwargs = {"format": "TIFF", "compression": "tiff_deflate"}
                    if exif_bytes and not strip_exif:
                        save_kwargs["exif"] = exif_bytes
                    img.save(output_path, **save_kwargs)
                elif target == "gif":
                    img.convert("RGBA").save(output_path, format="GIF")
                elif target == "ico":
                    ico_mode = str(opts.get("ico_size", "multi"))
                    if ico_mode == "multi":
                        sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]
                    else:
                        sz = int(ico_mode)
                        sizes = [(sz, sz)]
                    img.convert("RGBA").save(output_path, format="ICO", sizes=sizes)
                else:
                    raise ConversionError(f"Unsupported target image format: {target}")
        except ConversionCancelledError:
            raise
        except ConversionError:
            raise
        except Exception as exc:
            raise ConversionError(f"Image conversion failed: {exc}") from exc

        if progress_callback:
            progress_callback(100)
        return [output_path]
