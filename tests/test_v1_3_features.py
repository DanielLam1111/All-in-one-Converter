from __future__ import annotations

import json
from pathlib import Path
import random
import subprocess
import zipfile

from PIL import Image
import pymupdf
import pytest

from app.config import AppSettings, load_settings, save_settings
from core.converters import create_default_registry
from core.converters.image_converter import estimate_image_output_size
from core.detector import detect_file
from core.ffmpeg_utils import CREATE_NO_WINDOW, find_ffmpeg, format_eta
from core.models import ConversionError, ConversionTask, FileCategory
from core.preview import clear_preview_cache, generate_preview
from core.registry import resolve_output_path
from core.updater import is_newer_version


def test_image_target_file_size_and_live_estimator(tmp_path: Path) -> None:
    rng = random.Random(99)
    src = tmp_path / "big_noisy.png"
    im = Image.new("RGB", (700, 500))
    im.putdata(
        [(rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255)) for _ in range(700 * 500)]
    )
    im.save(src, format="PNG")
    assert src.stat().st_size > 200 * 1024

    registry = create_default_registry()
    info = detect_file(src)
    conv = registry.resolve_converter(info, "jpg")
    assert conv is not None

    out_jpg = tmp_path / "capped.jpg"
    conv.convert(ConversionTask(info, "jpg", {"target_size_kb": 60}), out_jpg)
    assert out_jpg.is_file()
    assert out_jpg.stat().st_size <= 60 * 1024

    est = estimate_image_output_size(src, "png", "jpg", {"quality": 80})
    assert est is not None and est > 1000


def test_svg_detect_preview_and_convert(tmp_path: Path) -> None:
    clear_preview_cache()
    svg = tmp_path / "logo.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100">'
        '<rect width="200" height="100" rx="16" fill="#0067C0"/>'
        '<circle cx="100" cy="50" r="30" fill="#FFFFFF"/>'
        "</svg>",
        encoding="utf-8",
    )

    info = detect_file(svg)
    assert info.detected_format == "svg"
    assert info.category == FileCategory.IMAGE
    assert info.metadata.get("width") == 200
    assert info.metadata.get("height") == 100

    prev = generate_preview(info)
    assert prev.kind == "image"
    assert prev.image_bytes is not None and prev.image_bytes.startswith(b"\x89PNG")

    registry = create_default_registry()
    conv = registry.resolve_converter(info, "png")
    assert conv is not None
    out_png = tmp_path / "logo.png"
    conv.convert(ConversionTask(info, "png", {"svg_dpi": "150"}), out_png)
    with Image.open(out_png) as im:
        assert im.format == "PNG"
        assert im.width >= 350  # 150/72 * 200 ≈ 417px


def test_pdf_encrypt_and_decrypt(tmp_path: Path) -> None:
    src = tmp_path / "contract.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Confidential v1.3")
    doc.save(str(src))
    doc.close()

    registry = create_default_registry()
    info = detect_file(src)
    conv = registry.resolve_converter(info, "pdf")
    assert conv is not None

    # Encrypt with password
    enc_pdf = tmp_path / "locked.pdf"
    conv.convert(
        ConversionTask(
            info,
            "pdf",
            {"pdf_compress_level": "none", "pdf_password_encrypt": "pass123"},
        ),
        enc_pdf,
    )
    with pymupdf.open(str(enc_pdf)) as d:
        assert d.needs_pass

    # Attempting to unlock with wrong password raises ConversionError
    enc_info = detect_file(enc_pdf)
    with pytest.raises(ConversionError):
        conv.convert(
            ConversionTask(
                enc_info,
                "pdf",
                {"pdf_compress_level": "none", "pdf_password_decrypt": "wrong"},
            ),
            tmp_path / "fail.pdf",
        )

    # Unlock with correct password -> unlocked PDF
    dec_pdf = tmp_path / "unlocked.pdf"
    conv.convert(
        ConversionTask(
            enc_info,
            "pdf",
            {"pdf_compress_level": "none", "pdf_password_decrypt": "pass123"},
        ),
        dec_pdf,
    )
    with pymupdf.open(str(dec_pdf)) as d:
        assert not d.needs_pass
        assert "Confidential v1.3" in d[0].get_text()


def test_archive_extract_to_folder(tmp_path: Path) -> None:
    zpath = tmp_path / "docs.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("hello.txt", "world")
        zf.writestr("nested/note.txt", "inside")

    registry = create_default_registry()
    info = detect_file(zpath)
    assert "extract" in registry.get_target_formats(info)

    out_dir = resolve_output_path(zpath, "extract", tmp_path)
    conv = registry.resolve_converter(info, "extract")
    assert conv is not None
    outputs = conv.convert(ConversionTask(info, "extract", {}), out_dir)
    assert outputs == [out_dir]
    assert (out_dir / "hello.txt").read_text(encoding="utf-8") == "world"
    assert (out_dir / "nested" / "note.txt").read_text(encoding="utf-8") == "inside"


def test_video_target_mb_audio_loudnorm_and_eta_format(tmp_path: Path) -> None:
    assert format_eta(None) == ""
    assert format_eta(42) == "00:42"
    assert format_eta(3665) == "01:01:05"

    ff = find_ffmpeg()
    if not ff:
        pytest.skip("FFmpeg not available")

    vid = tmp_path / "clip.mp4"
    subprocess.run(
        [
            ff, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc=duration=2:size=320x240:rate=24",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
            str(vid),
        ],
        creationflags=CREATE_NO_WINDOW,
        check=True,
    )

    registry = create_default_registry()
    info = detect_file(vid)

    # Video target_size_mb=1
    out_vid = tmp_path / "capped.mp4"
    conv_v = registry.resolve_converter(info, "mp4")
    assert conv_v is not None
    conv_v.convert(
        ConversionTask(info, "mp4", {"target_size_mb": 1, "preset": "ultrafast"}),
        out_vid,
    )
    assert out_vid.is_file() and out_vid.stat().st_size <= 1024 * 1024

    # Audio loudnorm
    out_mp3 = tmp_path / "norm.mp3"
    conv_a = registry.resolve_converter(info, "mp3")
    assert conv_a is not None
    conv_a.convert(
        ConversionTask(info, "mp3", {"audio_volume": "loudnorm", "bitrate": "128k"}),
        out_mp3,
    )
    assert out_mp3.is_file() and out_mp3.stat().st_size > 1000


def test_naming_template_updater_and_gui_memory_presets(
    tmp_path: Path, monkeypatch, qapp
) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))

    # Naming template expansion
    src = tmp_path / "report.png"
    Image.new("RGB", (64, 64), (20, 80, 160)).save(src, format="PNG")
    out_p = resolve_output_path(src, "webp", tmp_path, naming_template="{name}_{target}")
    assert out_p.name == "report_webp.webp"

    # Version comparison
    assert is_newer_version("1.3.0", "v1.4.0") is True
    assert is_newer_version("1.3.0", "v1.3.1") is True
    assert is_newer_version("1.3.0", "v1.3.0") is False
    assert is_newer_version("1.3.0", "v1.2.9") is False

    # Settings persistence of new v1.3 fields
    cfg_path = tmp_path / "settings.json"
    s = AppSettings(
        naming_template="{name}_{date}",
        preferred_targets={"png": "webp"},
        window_width=1280,
        window_height=800,
        splitter_sizes=[760, 460],
        check_updates=False,
    )
    save_settings(s, cfg_path)
    loaded = load_settings(cfg_path)
    assert loaded.naming_template == "{name}_{date}"
    assert loaded.preferred_targets == {"png": "webp"}
    assert loaded.window_width == 1280
    assert loaded.check_updates is False

    # GUI preferred format memory + Quick Preset + Update Banner
    from ui.main_window import MainWindow

    win = MainWindow(AppSettings(language="en", theme="dark", check_updates=False))
    win.add_paths([src])
    tid = win._tasks[0].task_id
    win._on_item_target_changed(tid, "webp")
    assert win.settings.preferred_targets.get("png") == "webp"

    # Adding a second PNG should automatically default to remembered 'webp'
    src2 = tmp_path / "second.png"
    Image.new("RGB", (64, 64), (100, 50, 20)).save(src2, format="PNG")
    win.add_paths([src2])
    assert win._tasks[1].target_format == "webp"

    # Apply Quick Preset (Form / ID Photo < 500 KB JPG)
    win._on_preset_selected(
        tid, "jpg", {"quality": 85, "target_size_kb": 500, "strip_exif": True}
    )
    assert win._tasks[0].target_format == "jpg"
    assert win._tasks[0].options["target_size_kb"] == 500
    assert win._tasks[0].options["strip_exif"] is True

    # Update banner appears when newer version signal arrives
    win._on_update_available("1.4.0", "https://github.com/DanielLam1111/All-in-one-Converter/releases")
    assert not win.update_banner.isHidden()
    assert "1.4.0" in win.update_banner_lbl.text()

    win.close()
    qapp.processEvents()
