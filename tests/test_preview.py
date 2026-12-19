from __future__ import annotations

import os
from pathlib import Path
import subprocess
import zipfile

from PIL import Image, ImageDraw
import pymupdf

from app.config import AppSettings
from core.detector import detect_file
from core.ffmpeg_utils import CREATE_NO_WINDOW, find_ffmpeg
from core.preview import clear_preview_cache, generate_preview


def test_preview_image_pdf_text_and_zip(tmp_path: Path) -> None:
    clear_preview_cache()

    # 1. Transparent PNG -> image preview
    png = tmp_path / "logo.png"
    im = Image.new("RGBA", (300, 200), (0, 0, 0, 0))
    draw = ImageDraw.Draw(im)
    draw.ellipse([50, 20, 250, 180], fill=(37, 99, 235, 255))
    im.save(png, format="PNG")

    res_img = generate_preview(detect_file(png))
    assert res_img.kind == "image"
    assert res_img.image_bytes is not None and res_img.image_bytes.startswith(b"\x89PNG")

    # 2. PDF -> page 1 image preview
    pdf = tmp_path / "guide.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "All-in-one Converter Preview")
    doc.save(str(pdf))
    doc.close()

    res_pdf = generate_preview(detect_file(pdf))
    assert res_pdf.kind == "image"
    assert res_pdf.image_bytes is not None and res_pdf.image_bytes.startswith(b"\x89PNG")

    # 3. Text / CSV -> text snippet preview
    csv_file = tmp_path / "table.csv"
    csv_file.write_text("name,score\nAlice,98\nBob,87\n", encoding="utf-8")
    res_csv = generate_preview(detect_file(csv_file))
    assert res_csv.kind == "text"
    assert "Alice,98" in res_csv.text

    # 4. ZIP archive -> file list text preview; unknown binary -> no preview
    zpath = tmp_path / "archive.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("readme.txt", "hello")
    res_zip = generate_preview(detect_file(zpath))
    assert res_zip.kind == "text"
    assert "readme.txt" in res_zip.text

    bin_path = tmp_path / "mystery.bin"
    bin_path.write_bytes(b"\x00\x01\x02\x03\x04\x05")
    res_bin = generate_preview(detect_file(bin_path))
    assert res_bin.kind == "none"


def test_preview_video_and_audio_with_ffmpeg(tmp_path: Path) -> None:
    ff = find_ffmpeg()
    if not ff:
        return
    clear_preview_cache()

    vid = tmp_path / "clip.mp4"
    subprocess.run(
        [
            ff, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc=duration=1:size=320x240:rate=24",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(vid),
        ],
        creationflags=CREATE_NO_WINDOW,
        check=True,
    )
    res_vid = generate_preview(detect_file(vid))
    assert res_vid.kind == "image"
    assert res_vid.image_bytes is not None and res_vid.image_bytes.startswith(b"\x89PNG")

    wav = tmp_path / "tone.wav"
    subprocess.run(
        [
            ff, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=1",
            str(wav),
        ],
        creationflags=CREATE_NO_WINDOW,
        check=True,
    )
    res_wav = generate_preview(detect_file(wav))
    assert res_wav.kind == "image"
    assert res_wav.image_bytes is not None and res_wav.image_bytes.startswith(b"\x89PNG")


def test_gui_preview_visibility_png_vs_unknown(tmp_path: Path, monkeypatch, qapp) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))

    from ui.main_window import MainWindow

    app = qapp

    png = tmp_path / "pic.png"
    Image.new("RGB", (120, 80), (40, 140, 240)).save(png, format="PNG")

    zpath = tmp_path / "files.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("a.txt", "abc")

    win = MainWindow(AppSettings(language="zh_TW", theme="dark"))
    win.add_paths([png, zpath])

    # Wait for background preview threads to finish and deliver signals
    win.preview_loader._pool.waitForDone(5000)
    app.processEvents()

    # Row 0 (PNG) should show image preview
    win.queue_list.setCurrentRow(0)
    app.processEvents()
    assert not win.options_panel.preview_box.isHidden()
    assert not win.options_panel.preview_image_label.isHidden()

    # Row 1 (ZIP) should show archive contents text preview
    win.queue_list.setCurrentRow(1)
    app.processEvents()
    assert not win.options_panel.preview_box.isHidden()
    assert not win.options_panel.preview_text_edit.isHidden()
    assert "a.txt" in win.options_panel.preview_text_edit.toPlainText()

    win.close()
    app.processEvents()
