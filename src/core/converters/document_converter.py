from __future__ import annotations

from html.parser import HTMLParser
import html as html_lib
import os
from pathlib import Path
import re
import threading

from core.models import (
    ChoiceOption,
    ConversionCancelledError,
    ConversionError,
    ConversionTask,
    FileCategory,
    FileInfo,
    OptionSpec,
    SliderOption,
    TextOption,
)
from core.registry import BaseConverter, EtaCallback, ProgressCallback


class _HTMLTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._chunks: list[str] = []
        self._skip = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._skip = True
        elif tag in ("p", "br", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr"):
            self._chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self._skip = False

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self._chunks.append(data)

    def get_text(self) -> str:
        raw = "".join(self._chunks)
        lines = [line.strip() for line in raw.splitlines()]
        return "\n".join(line for line in lines if line)


def _parse_page_range(spec: str, total_pages: int) -> list[int]:
    spec = spec.strip()
    if not spec or spec.lower() == "all":
        return list(range(total_pages))

    indices: list[int] = []
    seen: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start_s, end_s = part.split("-", 1)
            try:
                start = max(1, int(start_s.strip()))
                end = min(total_pages, int(end_s.strip()))
            except ValueError as exc:
                raise ConversionError(f"Invalid page range: {spec}") from exc
            for p in range(start, end + 1):
                idx = p - 1
                if idx not in seen:
                    seen.add(idx)
                    indices.append(idx)
        else:
            try:
                p = int(part)
            except ValueError as exc:
                raise ConversionError(f"Invalid page number: {part}") from exc
            if 1 <= p <= total_pages:
                idx = p - 1
                if idx not in seen:
                    seen.add(idx)
                    indices.append(idx)

    if not indices:
        raise ConversionError(f"No valid pages matched range '{spec}' (total pages: {total_pages}).")
    return indices


def _render_html_to_pdf(html_content: str, output_path: Path, page_size: str = "a4") -> None:
    import pymupdf

    if page_size == "letter":
        rect = pymupdf.paper_rect("letter")
    else:
        rect = pymupdf.paper_rect("a4")

    margin = 48
    content_rect = pymupdf.Rect(
        rect.x0 + margin,
        rect.y0 + margin,
        rect.x1 - margin,
        rect.y1 - margin,
    )

    # Provide Windows system fonts archive if available so CJK / Traditional Chinese renders cleanly
    archive = None
    font_css = "font-family: sans-serif;"
    win_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    cjk_candidates = [
        ("msjh.ttc", "MSJhengHei"),
        ("msyh.ttc", "MSYaHei"),
        ("mingliu.ttc", "MingLiU"),
        ("simsun.ttc", "SimSun"),
        ("arial.ttf", "Arial"),
    ]
    if win_fonts.is_dir():
        for fname, family in cjk_candidates:
            if (win_fonts / fname).is_file():
                try:
                    archive = pymupdf.Archive(str(win_fonts))
                    font_css = f'font-family: "{family}", sans-serif;'
                    extra_font_face = (
                        f'@font-face {{ font-family: "{family}"; src: url("{fname}"); }}\n'
                    )
                except Exception:
                    extra_font_face = ""
                break
        else:
            extra_font_face = ""
    else:
        extra_font_face = ""

    css = f"""
    {extra_font_face}
    body {{
        {font_css}
        font-size: 11pt;
        line-height: 1.5;
        color: #1f2937;
    }}
    h1, h2, h3 {{ color: #111827; margin-top: 14pt; margin-bottom: 6pt; }}
    pre, code {{ font-family: monospace; background-color: #f3f4f6; }}
    pre {{ padding: 8pt; white-space: pre-wrap; }}
    table {{ border-collapse: collapse; width: 100%; }}
    th, td {{ border: 1px solid #d1d5db; padding: 4pt 6pt; }}
    """

    full_html = html_content
    if "<html" not in html_content.lower():
        full_html = f"<!DOCTYPE html><html><head><meta charset='utf-8'></head><body>{html_content}</body></html>"

    writer = pymupdf.DocumentWriter(str(output_path))
    try:
        story = pymupdf.Story(html=full_html, user_css=css, archive=archive)
        more = 1
        while more:
            device = writer.begin_page(rect)
            more, _ = story.place(content_rect)
            story.draw(device)
            writer.end_page()
    finally:
        writer.close()


def _read_docx_text_and_html(path: Path) -> tuple[str, str]:
    import docx

    document = docx.Document(str(path))
    text_lines: list[str] = []
    html_parts: list[str] = []

    for para in document.paragraphs:
        txt = para.text
        text_lines.append(txt)
        escaped = html_lib.escape(txt)
        style_name = (para.style.name or "").lower() if para.style else ""
        if style_name.startswith("heading 1"):
            html_parts.append(f"<h1>{escaped}</h1>")
        elif style_name.startswith("heading 2"):
            html_parts.append(f"<h2>{escaped}</h2>")
        elif style_name.startswith("heading 3"):
            html_parts.append(f"<h3>{escaped}</h3>")
        elif txt.strip():
            html_parts.append(f"<p>{escaped}</p>")

    for table in document.tables:
        html_parts.append("<table>")
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            text_lines.append("\t".join(cells))
            tds = "".join(f"<td>{html_lib.escape(c)}</td>" for c in cells)
            html_parts.append(f"<tr>{tds}</tr>")
        html_parts.append("</table>")

    return "\n".join(text_lines), "\n".join(html_parts)


def _write_docx_from_text(text: str, output_path: Path) -> None:
    import docx

    document = docx.Document()
    for line in text.splitlines():
        if line.startswith("# "):
            document.add_heading(line[2:].strip(), level=1)
        elif line.startswith("## "):
            document.add_heading(line[3:].strip(), level=2)
        elif line.startswith("### "):
            document.add_heading(line[4:].strip(), level=3)
        else:
            document.add_paragraph(line)
    document.save(str(output_path))


class DocumentConverter(BaseConverter):
    name = "document"
    category = FileCategory.DOCUMENT
    supported_inputs = {"pdf", "md", "txt", "html", "docx"}

    _target_map: dict[str, list[str]] = {
        "pdf": ["png", "jpg", "txt", "pdf"],
        "md": ["html", "pdf", "txt", "docx"],
        "txt": ["pdf", "html", "md", "docx"],
        "html": ["pdf", "txt", "md"],
        "docx": ["pdf", "txt", "html", "md"],
    }

    def get_target_formats(self, file_info: FileInfo) -> list[str]:
        return list(self._target_map.get(file_info.detected_format, []))

    def get_options(self, file_info: FileInfo, target_format: str) -> list[OptionSpec]:
        src = file_info.detected_format
        tgt = target_format.lower()
        opts: list[OptionSpec] = []

        if src == "pdf" and tgt in ("png", "jpg"):
            opts.append(
                ChoiceOption(
                    key="pdf_dpi",
                    label_key="opt.pdf_dpi",
                    choices=[
                        ("72", "72 DPI (Screen)"),
                        ("150", "150 DPI (Standard)"),
                        ("300", "300 DPI (High / Print)"),
                    ],
                    default="150",
                )
            )
            if tgt == "jpg":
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
            opts.append(
                TextOption(
                    key="page_range",
                    label_key="opt.page_range",
                    default="",
                    placeholder_key="opt.page_range_placeholder",
                )
            )
        elif src == "pdf" and tgt == "pdf":
            opts.extend(
                [
                    ChoiceOption(
                        key="pdf_compress_level",
                        label_key="opt.pdf_compress_level",
                        choices=[
                            ("medium", "opt.pdf_comp_medium"),
                            ("high", "opt.pdf_comp_high"),
                            ("max", "opt.pdf_comp_max"),
                            ("none", "opt.pdf_comp_none"),
                        ],
                        default="medium",
                    ),
                    TextOption(
                        key="page_range",
                        label_key="opt.page_range",
                        default="",
                        placeholder_key="opt.page_range_placeholder",
                    ),
                    TextOption(
                        key="pdf_password_decrypt",
                        label_key="opt.pdf_password_decrypt",
                        default="",
                        placeholder_key="opt.pdf_password_decrypt_ph",
                    ),
                    TextOption(
                        key="pdf_password_encrypt",
                        label_key="opt.pdf_password_encrypt",
                        default="",
                        placeholder_key="opt.pdf_password_encrypt_ph",
                    ),
                ]
            )
        elif tgt == "pdf":
            opts.append(
                ChoiceOption(
                    key="pdf_paper",
                    label_key="opt.pdf_paper",
                    choices=[
                        ("a4", "A4"),
                        ("letter", "US Letter"),
                    ],
                    default="a4",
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
        src = task.file_info.detected_format
        tgt = task.target_format.lower()
        opts = task.options

        if cancel_event and cancel_event.is_set():
            raise ConversionCancelledError("Conversion cancelled.")

        if src == "pdf":
            return self._convert_from_pdf(
                task.file_info.path, output_path, tgt, opts, progress_callback, cancel_event
            )

        if progress_callback:
            progress_callback(20)

        # Read source content into plain text & HTML representations
        raw_text = ""
        html_body = ""
        md_text = ""

        try:
            if src == "docx":
                raw_text, html_body = _read_docx_text_and_html(task.file_info.path)
                md_text = raw_text
            else:
                text = task.file_info.path.read_text(encoding="utf-8", errors="replace")
                if src == "md":
                    import markdown as md_lib

                    md_text = text
                    raw_text = re.sub(r"[#*_`>]+", "", text)
                    html_body = md_lib.markdown(
                        text, extensions=["tables", "fenced_code", "nl2br"]
                    )
                elif src == "txt":
                    raw_text = text
                    md_text = text
                    escaped = html_lib.escape(text)
                    html_body = f"<pre style='white-space: pre-wrap; font-family: inherit;'>{escaped}</pre>"
                elif src == "html":
                    html_body = text
                    extractor = _HTMLTextExtractor()
                    extractor.feed(text)
                    raw_text = extractor.get_text()
                    md_text = raw_text
        except Exception as exc:
            raise ConversionError(f"Failed to read {src} document: {exc}") from exc

        if cancel_event and cancel_event.is_set():
            raise ConversionCancelledError("Conversion cancelled.")

        if progress_callback:
            progress_callback(60)

        try:
            if tgt == "txt":
                output_path.write_text(raw_text, encoding="utf-8")
            elif tgt == "md":
                output_path.write_text(md_text, encoding="utf-8")
            elif tgt == "html":
                if "<html" in html_body.lower():
                    final_html = html_body
                else:
                    final_html = (
                        "<!DOCTYPE html>\n<html lang='zh-Hant'>\n<head>\n"
                        "<meta charset='utf-8'>\n"
                        f"<title>{html_lib.escape(task.file_info.path.stem)}</title>\n"
                        "<style>body{font-family:'Microsoft JhengHei','Segoe UI',sans-serif;"
                        "max-width:860px;margin:2rem auto;padding:0 1rem;line-height:1.6;color:#1f2937;}"
                        "pre,code{background:#f3f4f6;padding:2px 5px;border-radius:4px;}"
                        "table{border-collapse:collapse;width:100%;}"
                        "th,td{border:1px solid #d1d5db;padding:6px 10px;}</style>\n"
                        f"</head>\n<body>\n{html_body}\n</body>\n</html>\n"
                    )
                output_path.write_text(final_html, encoding="utf-8")
            elif tgt == "docx":
                _write_docx_from_text(md_text if src == "md" else raw_text, output_path)
            elif tgt == "pdf":
                _render_html_to_pdf(
                    html_body,
                    output_path,
                    page_size=str(opts.get("pdf_paper", "a4")),
                )
            else:
                raise ConversionError(f"Unsupported document conversion: {src} -> {tgt}")
        except ConversionError:
            raise
        except Exception as exc:
            raise ConversionError(f"Document conversion failed: {exc}") from exc

        if progress_callback:
            progress_callback(100)
        return [output_path]

    def _convert_from_pdf(
        self,
        input_path: Path,
        output_path: Path,
        tgt: str,
        opts: dict,
        progress_callback: ProgressCallback | None,
        cancel_event: threading.Event | None,
    ) -> list[Path]:
        import pymupdf

        outputs: list[Path] = []
        try:
            with pymupdf.open(str(input_path)) as doc:
                if doc.needs_pass:
                    decrypt_pw = str(opts.get("pdf_password_decrypt", ""))
                    if not decrypt_pw or not doc.authenticate(decrypt_pw):
                        raise ConversionError(
                            "PDF is password-protected. Please enter the current password to unlock it."
                        )
                total = len(doc)
                if total == 0:
                    raise ConversionError("PDF document has 0 pages.")

                if tgt == "txt":
                    pages_text: list[str] = []
                    for i, page in enumerate(doc):
                        if cancel_event and cancel_event.is_set():
                            raise ConversionCancelledError("Conversion cancelled.")
                        pages_text.append(page.get_text("text"))
                        if progress_callback:
                            progress_callback(int((i + 1) / total * 100))
                    output_path.write_text("\n\n".join(pages_text), encoding="utf-8")
                    return [output_path]

                if tgt == "pdf":
                    page_indices = _parse_page_range(str(opts.get("page_range", "")), total)
                    comp = str(opts.get("pdf_compress_level", "medium"))
                    encrypt_pw = str(opts.get("pdf_password_encrypt", "")).strip()
                    save_extra: dict = {}
                    if encrypt_pw:
                        save_extra = {
                            "encryption": pymupdf.PDF_ENCRYPT_AES_256,
                            "user_pw": encrypt_pw,
                            "owner_pw": encrypt_pw,
                        }
                    out_doc = pymupdf.open()
                    try:
                        if comp == "none":
                            for step, idx in enumerate(page_indices):
                                if cancel_event and cancel_event.is_set():
                                    raise ConversionCancelledError("Conversion cancelled.")
                                out_doc.insert_pdf(doc, from_page=idx, to_page=idx)
                                if progress_callback:
                                    progress_callback(int((step + 1) / len(page_indices) * 95))
                            out_doc.save(
                                str(output_path), garbage=4, deflate=True, clean=True, **save_extra
                            )
                        else:
                            import io
                            from PIL import Image

                            dpi_map = {"medium": (150, 75), "high": (110, 55), "max": (72, 40)}
                            dpi, quality = dpi_map.get(comp, (150, 75))
                            mat = pymupdf.Matrix(dpi / 72.0, dpi / 72.0)
                            for step, idx in enumerate(page_indices):
                                if cancel_event and cancel_event.is_set():
                                    raise ConversionCancelledError("Conversion cancelled.")
                                src_page = doc[idx]
                                pix = src_page.get_pixmap(matrix=mat, alpha=False)
                                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                                buf = io.BytesIO()
                                img.save(buf, format="JPEG", quality=quality, optimize=True)
                                new_page = out_doc.new_page(
                                    width=src_page.rect.width, height=src_page.rect.height
                                )
                                new_page.insert_image(new_page.rect, stream=buf.getvalue())
                                if progress_callback:
                                    progress_callback(int((step + 1) / len(page_indices) * 95))
                            out_doc.save(str(output_path), garbage=4, deflate=True, **save_extra)
                    finally:
                        out_doc.close()
                    if progress_callback:
                        progress_callback(100)
                    return [output_path]

                if tgt not in ("png", "jpg"):
                    raise ConversionError(f"Unsupported PDF target format: {tgt}")

                dpi = int(opts.get("pdf_dpi", "150"))
                scale = dpi / 72.0
                mat = pymupdf.Matrix(scale, scale)
                page_indices = _parse_page_range(str(opts.get("page_range", "")), total)
                quality = int(opts.get("quality", 90))

                for step, idx in enumerate(page_indices):
                    if cancel_event and cancel_event.is_set():
                        raise ConversionCancelledError("Conversion cancelled.")
                    page = doc[idx]
                    pix = page.get_pixmap(matrix=mat, alpha=False)

                    if len(page_indices) == 1:
                        page_out = output_path
                    else:
                        page_out = output_path.with_name(
                            f"{output_path.stem}_p{idx + 1:03d}.{tgt}"
                        )

                    if tgt == "png":
                        pix.save(str(page_out))
                    else:
                        from PIL import Image

                        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                        img.save(page_out, format="JPEG", quality=quality, optimize=True)

                    outputs.append(page_out)
                    if progress_callback:
                        progress_callback(int((step + 1) / len(page_indices) * 100))
        except ConversionCancelledError:
            raise
        except ConversionError:
            raise
        except Exception as exc:
            raise ConversionError(f"PDF conversion failed: {exc}") from exc

        return outputs
