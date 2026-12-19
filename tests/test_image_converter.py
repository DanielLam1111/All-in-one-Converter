from __future__ import annotations

from pathlib import Path
import random

from PIL import Image
import pymupdf

from core.converters import create_default_registry
from core.detector import detect_file
from core.models import ConversionTask


def _create_noisy_png(path: Path, size: tuple[int, int] = (400, 300)) -> None:
    rng = random.Random(42)
    img = Image.new("RGBA", size)
    pixels = [
        (rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255), 220)
        for _ in range(size[0] * size[1])
    ]
    img.putdata(pixels)
    img.save(path, format="PNG")


def test_png_to_jpg_quality_compression(tmp_path: Path) -> None:
    src = tmp_path / "photo.png"
    _create_noisy_png(src)

    registry = create_default_registry()
    info = detect_file(src)
    assert "jpg" in registry.get_target_formats(info)

    conv = registry.resolve_converter(info, "jpg")
    assert conv is not None

    low_q = tmp_path / "low.jpg"
    high_q = tmp_path / "high.jpg"

    conv.convert(ConversionTask(info, "jpg", {"quality": 20, "bg_color": "#FFFFFF"}), low_q)
    conv.convert(ConversionTask(info, "jpg", {"quality": 95, "bg_color": "#FFFFFF"}), high_q)

    assert low_q.is_file() and high_q.is_file()
    assert low_q.stat().st_size < high_q.stat().st_size

    with Image.open(low_q) as im:
        assert im.format == "JPEG"
        assert im.size == (400, 300)


def test_png_resize_and_webp_and_pdf(tmp_path: Path) -> None:
    src = tmp_path / "banner.png"
    Image.new("RGBA", (600, 300), (30, 90, 200, 255)).save(src, format="PNG")

    registry = create_default_registry()
    info = detect_file(src)
    conv = registry.resolve_converter(info, "webp")
    assert conv is not None

    webp_out = tmp_path / "banner.webp"
    conv.convert(
        ConversionTask(
            info,
            "webp",
            {"quality": 80, "resize_mode": "percent", "resize_percent": 50},
        ),
        webp_out,
    )
    with Image.open(webp_out) as im:
        assert im.size == (300, 150)

    pdf_out = tmp_path / "banner.pdf"
    conv_pdf = registry.resolve_converter(info, "pdf")
    assert conv_pdf is not None
    conv_pdf.convert(
        ConversionTask(info, "pdf", {"pdf_page_size": "a4", "quality": 85}),
        pdf_out,
    )
    with pymupdf.open(str(pdf_out)) as doc:
        assert len(doc) == 1
