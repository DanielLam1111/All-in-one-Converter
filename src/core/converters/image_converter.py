from __future__ import annotations

import io
import math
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
from core.registry import BaseConverter, EtaCallback, ProgressCallback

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


def open_image_any(
    path: Path, detected_format: str = "", svg_dpi: int = 150
) -> tuple[Any, bytes | None]:
    """Open raster or SVG image into a Pillow Image (copy) + optional EXIF bytes."""
    from PIL import Image, ImageOps

    if detected_format == "svg" or path.suffix.lower() == ".svg":
        import pymupdf

        scale = max(0.5, svg_dpi / 72.0)
        with pymupdf.open(str(path)) as doc:
            if len(doc) == 0:
                raise ConversionError("Empty SVG file.")
            pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=True)
            img = Image.frombytes("RGBA", [pix.width, pix.height], pix.samples)
            return img, None

    ensure_heif_registered()
    with Image.open(path) as raw_img:
        exif_bytes = raw_img.info.get("exif")
        img = ImageOps.exif_transpose(raw_img).copy()
        return img, exif_bytes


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


def _encode_to_target_size(
    img: Any,
    pil_format: str,
    target_bytes: int,
    exif_bytes: bytes | None = None,
    strip_exif: bool = False,
) -> bytes:
    """Binary-search quality (and gently downscale if needed) to fit within target_bytes."""
    from PIL import Image

    work = img
    for _round in range(4):
        lo, hi = 10, 95
        best_data: bytes | None = None
        while lo <= hi:
            mid = (lo + hi) // 2
            buf = io.BytesIO()
            kwargs: dict[str, Any] = {"format": pil_format, "quality": mid}
            if pil_format == "JPEG":
                kwargs["optimize"] = True
            elif pil_format == "WEBP":
                kwargs["method"] = 4
            if exif_bytes and not strip_exif:
                kwargs["exif"] = exif_bytes
            work.save(buf, **kwargs)
            data = buf.getvalue()
            if len(data) <= target_bytes:
                best_data = data
                lo = mid + 1
            else:
                hi = mid - 1

        if best_data is not None:
            return best_data

        # Even at quality=10 it exceeded target_bytes -> scale down proportionally
        buf_min = io.BytesIO()
        work.save(buf_min, format=pil_format, quality=10)
        cur_len = max(1, len(buf_min.getvalue()))
        scale = min(0.85, math.sqrt(target_bytes / float(cur_len)) * 0.92)
        new_w = max(32, int(round(work.width * scale)))
        new_h = max(32, int(round(work.height * scale)))
        if new_w == work.width and new_h == work.height:
            return buf_min.getvalue()
        work = work.resize((new_w, new_h), Image.Resampling.LANCZOS)

    buf_final = io.BytesIO()
    work.save(buf_final, format=pil_format, quality=10)
    return buf_final.getvalue()


def estimate_image_output_size(
    path: Path,
    detected_format: str,
    target_format: str,
    options: dict[str, Any],
) -> int | None:
    """Estimate output file size in bytes for JPG/WEBP/PNG in-memory (fast preview helper)."""
    tgt = target_format.lower()
    if tgt not in ("jpg", "webp", "png"):
        return None
    try:
        svg_dpi = int(options.get("svg_dpi", "150"))
        img, exif_bytes = open_image_any(path, detected_format, svg_dpi=svg_dpi)
        img = transform_image(img, options)
        img = resize_image(img, options)

        strip_exif = bool(options.get("strip_exif", False))
        bg_color = str(options.get("bg_color", "#FFFFFF"))
        target_kb = int(options.get("target_size_kb", 0) or 0)

        if tgt == "jpg":
            out_img = flatten_alpha(img, bg_color)
            if target_kb > 0:
                return len(
                    _encode_to_target_size(out_img, "JPEG", target_kb * 1024, exif_bytes, strip_exif)
                )
            buf = io.BytesIO()
            out_img.save(buf, format="JPEG", quality=int(options.get("quality", 85)), optimize=True)
            return len(buf.getvalue())
        if tgt == "webp":
            if target_kb > 0 and not bool(options.get("lossless", False)):
                return len(
                    _encode_to_target_size(img, "WEBP", target_kb * 1024, exif_bytes, strip_exif)
                )
            buf = io.BytesIO()
            img.save(
                buf,
                format="WEBP",
                quality=int(options.get("quality", 85)),
                lossless=bool(options.get("lossless", False)),
                method=2,
            )
            return len(buf.getvalue())
        if tgt == "png":
            buf = io.BytesIO()
            img.save(buf, format="PNG", compress_level=int(options.get("png_compress_level", 6)))
            return len(buf.getvalue())
    except Exception:
        return None
    return None


def save_images_as_pdf(
    images: list[Any],
    output_path: Path,
    page_size: str = "original",
    margin_pt: int = 0,
    quality: int = 90,
    bg_hex: str = "#FFFFFF",
) -> None:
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
        "svg",
    }
    _all_targets = ["jpg", "png", "webp", "pdf", "bmp", "tiff", "ico", "gif"]

    def get_target_formats(self, file_info: FileInfo) -> list[str]:
        src = file_info.detected_format
        if src == "svg":
            return ["png", "jpg", "webp", "pdf", "ico", "bmp", "tiff"]
        others = [fmt for fmt in self._all_targets if fmt != src]
        if src in self._all_targets:
            others.append(src)
        return others

    def get_options(self, file_info: FileInfo, target_format: str) -> list[OptionSpec]:
        opts: list[OptionSpec] = []

        if file_info.detected_format == "svg":
            opts.append(
                ChoiceOption(
                    key="svg_dpi",
                    label_key="opt.svg_dpi",
                    choices=[
                        ("72", "72 DPI (1×)"),
                        ("150", "150 DPI (2× Standard)"),
                        ("300", "300 DPI (4× High-Res)"),
                    ],
                    default="150",
                )
            )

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
        if target_format in ("jpg", "webp"):
            opts.append(
                IntOption(
                    key="target_size_kb",
                    label_key="opt.target_size_kb",
                    min_value=0,
                    max_value=50000,
                    default=0,
                    step=50,
                    suffix="KB",
                    help_key="opt.target_size_kb_help",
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
        eta_callback: EtaCallback | None = None,
    ) -> list[Path]:
        if cancel_event and cancel_event.is_set():
            raise ConversionCancelledError("Conversion cancelled.")

        if progress_callback:
            progress_callback(10)

        opts = task.options
        target = task.target_format.lower()

        try:
            svg_dpi = int(opts.get("svg_dpi", "150"))
            img, exif_bytes = open_image_any(
                task.file_info.path, task.file_info.detected_format, svg_dpi=svg_dpi
            )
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
            target_kb = int(opts.get("target_size_kb", 0) or 0)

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
                if target_kb > 0:
                    data = _encode_to_target_size(
                        out_img, "JPEG", target_kb * 1024, exif_bytes, strip_exif
                    )
                    output_path.write_bytes(data)
                else:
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
                if target_kb > 0 and not bool(opts.get("lossless", False)):
                    data = _encode_to_target_size(
                        img, "WEBP", target_kb * 1024, exif_bytes, strip_exif
                    )
                    output_path.write_bytes(data)
                else:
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
