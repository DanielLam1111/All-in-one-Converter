from __future__ import annotations

import io
import os
from pathlib import Path
import random
import subprocess
import zipfile

from PIL import Image
import pymupdf
import pytest

from app.config import AppSettings
from core.converters import create_default_registry
from core.detector import detect_file
from core.ffmpeg_downloader import extract_ffmpeg_from_zip
from core.ffmpeg_utils import (
    CREATE_NO_WINDOW,
    find_ffmpeg,
    parse_timestamp_seconds,
    probe_media,
)
from core.models import ConversionError, ConversionTask
from i18n.translator import DEFAULT_LANGUAGE, Translator
from ui.widgets.history_drawer import copy_file_to_clipboard, format_size_delta


def test_multilingual_default_english_and_all_locales() -> None:
    assert DEFAULT_LANGUAGE == "en"
    assert AppSettings().language == "en"

    t = Translator()
    assert t.language == "en"
    langs = {code for code, _name, _short in t.available_languages()}
    assert {"en", "zh_TW", "zh_CN", "ja", "ko", "es"}.issubset(langs)

    # Every locale must cover all non-meta keys defined in English
    en_keys = set(t._strings["en"].keys())
    for code in ("zh_TW", "zh_CN", "ja", "ko", "es"):
        missing = en_keys - set(t._strings[code].keys())
        assert not missing, f"Locale {code} missing keys: {missing}"


def test_image_rotate_and_flip(tmp_path: Path) -> None:
    src = tmp_path / "rect.png"
    img = Image.new("RGB", (400, 200), (10, 20, 30))
    img.putpixel((0, 0), (255, 0, 0))
    img.save(src, format="PNG")

    registry = create_default_registry()
    info = detect_file(src)
    conv = registry.resolve_converter(info, "png")
    assert conv is not None

    rot_out = tmp_path / "rot90.png"
    conv.convert(ConversionTask(info, "png", {"rotate": "cw_90"}), rot_out)
    with Image.open(rot_out) as im:
        assert im.size == (200, 400)

    flip_out = tmp_path / "fliph.png"
    conv.convert(ConversionTask(info, "png", {"rotate": "flip_h"}), flip_out)
    with Image.open(flip_out) as im:
        assert im.size == (400, 200)
        assert im.getpixel((399, 0)) == (255, 0, 0)


def test_timestamp_parser() -> None:
    assert parse_timestamp_seconds("") is None
    assert parse_timestamp_seconds("5") == 5.0
    assert parse_timestamp_seconds("01:30") == 90.0
    assert parse_timestamp_seconds("00:01:02.5") == 62.5
    with pytest.raises(ConversionError):
        parse_timestamp_seconds("bad:time:value:here")
    with pytest.raises(ConversionError):
        parse_timestamp_seconds("-3")


def test_video_trim_snapshot_and_auto_gpu_and_audio_trim(tmp_path: Path) -> None:
    ff = find_ffmpeg()
    if not ff:
        pytest.skip("FFmpeg not available")

    # Generate 3-second video + audio clip
    vid = tmp_path / "three_sec.mp4"
    subprocess.run(
        [
            ff, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc=duration=3:size=320x240:rate=24",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=3",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
            str(vid),
        ],
        creationflags=CREATE_NO_WINDOW,
        check=True,
    )

    registry = create_default_registry()
    info = detect_file(vid)

    # 1. Trim 0.5s -> 1.5s + auto_gpu codec (hardware or automatic CPU fallback)
    trimmed_mp4 = tmp_path / "trimmed.mp4"
    conv_mp4 = registry.resolve_converter(info, "mp4")
    assert conv_mp4 is not None
    conv_mp4.convert(
        ConversionTask(
            info,
            "mp4",
            {
                "video_codec": "auto_gpu",
                "preset": "ultrafast",
                "trim_start": "0.5",
                "trim_end": "1.5",
            },
        ),
        trimmed_mp4,
    )
    assert trimmed_mp4.is_file()
    meta_trim = probe_media(trimmed_mp4)
    assert 0.7 <= float(meta_trim.get("duration", 0)) <= 1.4

    # 2. Video -> PNG frame snapshot
    snap_png = tmp_path / "frame.png"
    conv_png = registry.resolve_converter(info, "png")
    assert conv_png is not None
    conv_png.convert(
        ConversionTask(info, "png", {"snapshot_time": "00:00:01"}),
        snap_png,
    )
    with Image.open(snap_png) as im:
        assert im.format == "PNG"
        assert im.size == (320, 240)

    # 3. Video -> trimmed MP3 audio
    trimmed_mp3 = tmp_path / "trimmed.mp3"
    conv_mp3 = registry.resolve_converter(info, "mp3")
    assert conv_mp3 is not None
    conv_mp3.convert(
        ConversionTask(
            info,
            "mp3",
            {"sample_rate": "44100", "bitrate": "128k", "trim_start": "1", "trim_end": "2"},
        ),
        trimmed_mp3,
    )
    mp3_meta = probe_media(trimmed_mp3)
    assert 0.7 <= float(mp3_meta.get("duration", 0)) <= 1.4


def test_pdf_split_and_compress(tmp_path: Path) -> None:
    # Build a 3-page PDF containing high-res uncompressed PNG images
    pdf_path = tmp_path / "heavy.pdf"
    rng = random.Random(7)
    doc = pymupdf.open()
    for _ in range(3):
        im = Image.new("RGB", (600, 600))
        im.putdata([(rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255)) for _ in range(600 * 600)])
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        page = doc.new_page(width=595, height=595)
        page.insert_image(page.rect, stream=buf.getvalue())
    doc.save(str(pdf_path))
    doc.close()

    registry = create_default_registry()
    info = detect_file(pdf_path)
    conv = registry.resolve_converter(info, "pdf")
    assert conv is not None

    # 1. Split pages 1 and 3 without recompression
    split_pdf = tmp_path / "split.pdf"
    conv.convert(
        ConversionTask(info, "pdf", {"pdf_compress_level": "none", "page_range": "1,3"}),
        split_pdf,
    )
    with pymupdf.open(str(split_pdf)) as d:
        assert len(d) == 2

    # 2. Maximum compression on all 3 pages -> significantly smaller file size
    comp_pdf = tmp_path / "compressed.pdf"
    conv.convert(
        ConversionTask(info, "pdf", {"pdf_compress_level": "max", "page_range": ""}),
        comp_pdf,
    )
    with pymupdf.open(str(comp_pdf)) as d:
        assert len(d) == 3
    assert comp_pdf.stat().st_size < pdf_path.stat().st_size * 0.5


def test_ffmpeg_zip_extractor_and_history_helpers(tmp_path: Path, qapp) -> None:
    zpath = tmp_path / "ffmpeg-release.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("ffmpeg-7.0/bin/ffmpeg.exe", b"FAKE_FFMPEG")
        zf.writestr("ffmpeg-7.0/bin/ffprobe.exe", b"FAKE_FFPROBE")
        zf.writestr("ffmpeg-7.0/README.txt", b"readme")

    dest = tmp_path / "bin"
    exe = extract_ffmpeg_from_zip(zpath, dest)
    assert exe == dest / "ffmpeg.exe"
    assert (dest / "ffmpeg.exe").read_bytes() == b"FAKE_FFMPEG"
    assert (dest / "ffprobe.exe").read_bytes() == b"FAKE_FFPROBE"

    delta_str, smaller = format_size_delta(1_000_000, 200_000)
    assert smaller is True
    assert "-80%" in delta_str

    from PySide6.QtWidgets import QApplication

    img_path = tmp_path / "out.png"
    Image.new("RGB", (32, 32), (0, 128, 255)).save(img_path, format="PNG")
    assert copy_file_to_clipboard(img_path) is True
    cb = QApplication.clipboard()
    mime = cb.mimeData()
    assert mime.hasUrls()
    assert mime.hasImage()
    cb.clear()
    qapp.processEvents()


def test_no_wheel_controls_ignore_scroll_events(qapp) -> None:
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from ui.widgets.no_wheel import NoWheelComboBox, NoWheelSlider, NoWheelSpinBox

    def _make_wheel() -> QWheelEvent:
        return QWheelEvent(
            QPointF(5, 5),
            QPointF(5, 5),
            QPoint(0, 0),
            QPoint(0, 120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )

    combo = NoWheelComboBox()
    combo.addItems(["A", "B", "C"])
    combo.setCurrentIndex(0)
    ev1 = _make_wheel()
    combo.wheelEvent(ev1)
    assert combo.currentIndex() == 0
    assert not ev1.isAccepted()

    slider = NoWheelSlider(Qt.Orientation.Horizontal)
    slider.setRange(0, 100)
    slider.setValue(50)
    ev2 = _make_wheel()
    slider.wheelEvent(ev2)
    assert slider.value() == 50
    assert not ev2.isAccepted()

    spin = NoWheelSpinBox()
    spin.setRange(0, 100)
    spin.setValue(10)
    ev3 = _make_wheel()
    spin.wheelEvent(ev3)
    assert spin.value() == 10
    assert not ev3.isAccepted()
