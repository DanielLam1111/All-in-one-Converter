from __future__ import annotations

import json
from pathlib import Path
import tarfile
import zipfile

from PIL import Image
import pymupdf
import py7zr
import yaml

from core.converters import create_default_registry
from core.converters.merge_converter import run_merge_task
from core.detector import detect_file
from core.models import ConversionTask, MergeTask


def test_document_conversions_and_pdf_render(tmp_path: Path) -> None:
    registry = create_default_registry()

    md_path = tmp_path / "notes.md"
    md_path.write_text("# 繁體中文標題\n\nHello **All-in-one Converter**!", encoding="utf-8")
    md_info = detect_file(md_path)

    # MD -> HTML
    html_out = tmp_path / "notes.html"
    conv = registry.resolve_converter(md_info, "html")
    assert conv is not None
    conv.convert(ConversionTask(md_info, "html", {}), html_out)
    html_content = html_out.read_text(encoding="utf-8")
    assert "繁體中文標題" in html_content
    assert "<strong>All-in-one Converter</strong>" in html_content

    # MD -> PDF
    pdf_out = tmp_path / "notes.pdf"
    conv.convert(ConversionTask(md_info, "pdf", {"pdf_paper": "a4"}), pdf_out)
    assert pdf_out.is_file() and pdf_out.stat().st_size > 100

    # PDF -> PNG
    pdf_info = detect_file(pdf_out)
    png_out = tmp_path / "notes.png"
    conv_pdf = registry.resolve_converter(pdf_info, "png")
    assert conv_pdf is not None
    outputs = conv_pdf.convert(
        ConversionTask(pdf_info, "png", {"pdf_dpi": "150", "page_range": ""}),
        png_out,
    )
    assert len(outputs) >= 1 and outputs[0].is_file()
    with Image.open(outputs[0]) as im:
        assert im.format == "PNG"

    # MD -> DOCX -> TXT
    docx_out = tmp_path / "notes.docx"
    conv.convert(ConversionTask(md_info, "docx", {}), docx_out)
    docx_info = detect_file(docx_out)
    txt_out = tmp_path / "notes.txt"
    conv_docx = registry.resolve_converter(docx_info, "txt")
    assert conv_docx is not None
    conv_docx.convert(ConversionTask(docx_info, "txt", {}), txt_out)
    assert "繁體中文標題" in txt_out.read_text(encoding="utf-8")


def test_archive_zip_7z_targz_roundtrip(tmp_path: Path) -> None:
    registry = create_default_registry()

    zpath = tmp_path / "sample.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("a.txt", "alpha")
        zf.writestr("sub/b.txt", "beta 測試")

    zip_info = detect_file(zpath)
    sz_out = tmp_path / "sample.7z"
    conv = registry.resolve_converter(zip_info, "7z")
    assert conv is not None
    conv.convert(ConversionTask(zip_info, "7z", {"compression_level": "fast"}), sz_out)
    assert sz_out.is_file()

    sz_info = detect_file(sz_out)
    tgz_out = tmp_path / "sample.tar.gz"
    conv.convert(ConversionTask(sz_info, "tar.gz", {"compression_level": "normal"}), tgz_out)
    assert tgz_out.is_file()

    with tarfile.open(tgz_out, "r:gz") as tf:
        names = set(tf.getnames())
        assert "a.txt" in names
        assert "sub/b.txt" in names


def test_data_csv_xlsx_json_yaml_roundtrip(tmp_path: Path) -> None:
    registry = create_default_registry()

    csv_path = tmp_path / "items.csv"
    csv_path.write_text("name,price\n蘋果,10\n香蕉,20\n", encoding="utf-8")

    csv_info = detect_file(csv_path)
    conv = registry.resolve_converter(csv_info, "xlsx")
    assert conv is not None

    xlsx_out = tmp_path / "items.xlsx"
    conv.convert(ConversionTask(csv_info, "xlsx", {}), xlsx_out)
    assert xlsx_out.is_file()

    xlsx_info = detect_file(xlsx_out)
    json_out = tmp_path / "items.json"
    conv.convert(ConversionTask(xlsx_info, "json", {"json_indent": "2"}), json_out)
    parsed = json.loads(json_out.read_text(encoding="utf-8"))
    assert len(parsed) == 2
    assert parsed[0]["name"] == "蘋果"

    json_info = detect_file(json_out)
    yaml_out = tmp_path / "items.yaml"
    conv.convert(ConversionTask(json_info, "yaml", {}), yaml_out)
    ydata = yaml.safe_load(yaml_out.read_text(encoding="utf-8"))
    assert len(ydata) == 2
    assert ydata[1]["name"] == "香蕉"


def test_multi_file_merge_workflows(tmp_path: Path) -> None:
    # 1. Multiple images -> Single PDF & Animated GIF
    img_infos = []
    colors = [(220, 40, 40), (40, 180, 70), (40, 90, 220)]
    for i, col in enumerate(colors):
        p = tmp_path / f"img_{i}.png"
        Image.new("RGB", (200, 150), col).save(p, format="PNG")
        img_infos.append(detect_file(p))

    merged_pdf = tmp_path / "merged_photos.pdf"
    run_merge_task(
        MergeTask(
            merge_type="images_to_pdf",
            input_files=img_infos,
            target_format="pdf",
            output_path=merged_pdf,
            options={"pdf_page_size": "a4", "pdf_margin": "20", "quality": 85},
        )
    )
    with pymupdf.open(str(merged_pdf)) as doc:
        assert len(doc) == 3

    merged_gif = tmp_path / "slides.gif"
    run_merge_task(
        MergeTask(
            merge_type="images_to_gif",
            input_files=img_infos,
            target_format="gif",
            output_path=merged_gif,
            options={"frame_duration_ms": 300, "gif_width": "200", "gif_loop": True},
        )
    )
    with Image.open(merged_gif) as gif:
        assert gif.format == "GIF"
        assert getattr(gif, "n_frames", 1) == 3

    # 2. Merge 2 PDFs -> Single PDF
    pdf2 = tmp_path / "extra.pdf"
    d = pymupdf.open()
    d.new_page()
    d.save(str(pdf2))
    d.close()

    combined_pdf = tmp_path / "combined.pdf"
    run_merge_task(
        MergeTask(
            merge_type="merge_pdfs",
            input_files=[detect_file(merged_pdf), detect_file(pdf2)],
            target_format="pdf",
            output_path=combined_pdf,
        )
    )
    with pymupdf.open(str(combined_pdf)) as doc:
        assert len(doc) == 4

    # 3. Pack arbitrary files -> 7Z
    packed_7z = tmp_path / "packed.7z"
    run_merge_task(
        MergeTask(
            merge_type="pack_archive",
            input_files=img_infos[:2],
            target_format="7z",
            output_path=packed_7z,
            options={"archive_format": "7z", "compression_level": "fast"},
        )
    )
    with py7zr.SevenZipFile(packed_7z, mode="r") as sz:
        assert set(sz.getnames()) == {"img_0.png", "img_1.png"}
