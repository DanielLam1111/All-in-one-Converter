from __future__ import annotations

import json
from pathlib import Path
import zipfile

from PIL import Image
import pymupdf

from core.detector import detect_file
from core.models import FileCategory


def test_detect_png_and_metadata(tmp_path: Path) -> None:
    img_path = tmp_path / "sample.png"
    Image.new("RGBA", (320, 240), (10, 120, 220, 180)).save(img_path, format="PNG")

    info = detect_file(img_path)
    assert info.detected_format == "png"
    assert info.category == FileCategory.IMAGE
    assert info.metadata["width"] == 320
    assert info.metadata["height"] == 240


def test_detect_magic_bytes_when_no_extension(tmp_path: Path) -> None:
    no_ext = tmp_path / "mystery_file"
    Image.new("RGB", (64, 48), (255, 0, 0)).save(no_ext, format="JPEG")

    info = detect_file(no_ext)
    assert info.detected_format == "jpg"
    assert info.category == FileCategory.IMAGE
    assert info.metadata["width"] == 64


def test_detect_pdf_pages(tmp_path: Path) -> None:
    pdf_path = tmp_path / "doc.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.new_page()
    doc.save(str(pdf_path))
    doc.close()

    info = detect_file(pdf_path)
    assert info.detected_format == "pdf"
    assert info.category == FileCategory.DOCUMENT
    assert info.metadata["pages"] == 2


def test_detect_archive_and_data(tmp_path: Path) -> None:
    zpath = tmp_path / "bundle.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("hello.txt", "world")
    assert detect_file(zpath).category == FileCategory.ARCHIVE

    jpath = tmp_path / "records.json"
    jpath.write_text(json.dumps([{"a": 1}]), encoding="utf-8")
    assert detect_file(jpath).category == FileCategory.DATA
    assert detect_file(jpath).detected_format == "json"
