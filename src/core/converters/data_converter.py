from __future__ import annotations

import csv
import json
from pathlib import Path
import threading
from typing import Any

from core.models import (
    ChoiceOption,
    ConversionCancelledError,
    ConversionError,
    ConversionTask,
    FileCategory,
    FileInfo,
    OptionSpec,
)
from core.registry import BaseConverter, EtaCallback, ProgressCallback

DATA_TARGET_FORMATS = ["csv", "xlsx", "json", "yaml"]


def _read_text_auto(path: Path) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp950", "gbk", "latin-1"):
        try:
            return path.read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def _load_data(path: Path, fmt: str) -> Any:
    if fmt == "csv":
        text = _read_text_auto(path)
        lines = text.splitlines()
        if not lines:
            return []
        try:
            dialect = csv.Sniffer().sniff("\n".join(lines[:10]), delimiters=",;\t|")
            delim = dialect.delimiter
        except csv.Error:
            delim = ","
        reader = csv.DictReader(lines, delimiter=delim)
        return [dict(row) for row in reader]

    if fmt == "xlsx":
        import openpyxl

        wb = openpyxl.load_workbook(str(path), data_only=True)
        try:
            ws = wb.active
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                return []
            headers = [
                str(h) if h is not None and str(h).strip() else f"col_{i + 1}"
                for i, h in enumerate(rows[0])
            ]
            records: list[dict[str, Any]] = []
            for row in rows[1:]:
                if all(v is None for v in row):
                    continue
                rec = {
                    headers[i]: (row[i] if i < len(row) else None)
                    for i in range(len(headers))
                }
                records.append(rec)
            return records
        finally:
            wb.close()

    if fmt == "json":
        text = _read_text_auto(path)
        return json.loads(text)

    if fmt == "yaml":
        import yaml

        text = _read_text_auto(path)
        return yaml.safe_load(text)

    raise ConversionError(f"Unsupported source data format: {fmt}")


def _to_tabular(data: Any) -> tuple[list[str], list[list[Any]]]:
    if data is None:
        return [], []
    if isinstance(data, dict):
        # Single record dict if all values are scalar, otherwise key/value table
        if all(not isinstance(v, (dict, list)) for v in data.values()):
            headers = list(data.keys())
            return headers, [[data[k] for k in headers]]
        return ["key", "value"], [
            [k, json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v]
            for k, v in data.items()
        ]
    if isinstance(data, list):
        if not data:
            return [], []
        if all(isinstance(item, dict) for item in data):
            headers: list[str] = []
            seen: set[str] = set()
            for item in data:
                for k in item.keys():
                    ks = str(k)
                    if ks not in seen:
                        seen.add(ks)
                        headers.append(ks)
            rows: list[list[Any]] = []
            for item in data:
                row = []
                for h in headers:
                    v = item.get(h, "")
                    if isinstance(v, (dict, list)):
                        v = json.dumps(v, ensure_ascii=False)
                    row.append(v)
                rows.append(row)
            return headers, rows
        return ["value"], [
            [json.dumps(item, ensure_ascii=False) if isinstance(item, (dict, list)) else item]
            for item in data
        ]
    return ["value"], [[data]]


def _save_data(data: Any, output_path: Path, fmt: str, options: dict[str, Any]) -> None:
    if fmt == "json":
        indent_val = int(options.get("json_indent", "2"))
        indent = None if indent_val == 0 else indent_val
        text = json.dumps(data, ensure_ascii=False, indent=indent, default=str)
        output_path.write_text(text + "\n", encoding="utf-8")
        return

    if fmt == "yaml":
        import yaml

        text = yaml.safe_dump(
            data, allow_unicode=True, sort_keys=False, default_flow_style=False
        )
        output_path.write_text(text, encoding="utf-8")
        return

    headers, rows = _to_tabular(data)

    if fmt == "csv":
        delim_opt = str(options.get("csv_delimiter", ","))
        delim = "\t" if delim_opt == "tab" else delim_opt
        encoding = str(options.get("csv_encoding", "utf-8-sig"))
        with output_path.open("w", encoding=encoding, newline="") as f:
            writer = csv.writer(f, delimiter=delim)
            if headers:
                writer.writerow(headers)
            for r in rows:
                writer.writerow(["" if v is None else v for v in r])
        return

    if fmt == "xlsx":
        import openpyxl

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Data"
        if headers:
            ws.append(headers)
        for r in rows:
            ws.append([v if isinstance(v, (int, float, bool, str)) or v is None else str(v) for v in r])
        wb.save(str(output_path))
        return

    raise ConversionError(f"Unsupported target data format: {fmt}")


class DataConverter(BaseConverter):
    name = "data"
    category = FileCategory.DATA
    supported_inputs = {"csv", "xlsx", "json", "yaml"}

    def get_target_formats(self, file_info: FileInfo) -> list[str]:
        src = file_info.detected_format
        return [fmt for fmt in DATA_TARGET_FORMATS if fmt != src]

    def get_options(self, file_info: FileInfo, target_format: str) -> list[OptionSpec]:
        tgt = target_format.lower()
        if tgt == "json":
            return [
                ChoiceOption(
                    key="json_indent",
                    label_key="opt.json_indent",
                    choices=[
                        ("2", "opt.indent_2"),
                        ("4", "opt.indent_4"),
                        ("0", "opt.indent_compact"),
                    ],
                    default="2",
                )
            ]
        if tgt == "csv":
            return [
                ChoiceOption(
                    key="csv_delimiter",
                    label_key="opt.csv_delimiter",
                    choices=[
                        (",", "Comma (,)"),
                        (";", "Semicolon (;)"),
                        ("tab", "Tab (\\t)"),
                    ],
                    default=",",
                ),
                ChoiceOption(
                    key="csv_encoding",
                    label_key="opt.csv_encoding",
                    choices=[
                        ("utf-8-sig", "UTF-8 with BOM (Excel)"),
                        ("utf-8", "UTF-8"),
                    ],
                    default="utf-8-sig",
                ),
            ]
        return []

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
            progress_callback(15)
        try:
            data = _load_data(task.file_info.path, task.file_info.detected_format)
            if cancel_event and cancel_event.is_set():
                raise ConversionCancelledError("Conversion cancelled.")
            if progress_callback:
                progress_callback(60)
            _save_data(data, output_path, task.target_format.lower(), task.options)
        except ConversionCancelledError:
            raise
        except ConversionError:
            raise
        except Exception as exc:
            raise ConversionError(f"Data conversion failed: {exc}") from exc

        if progress_callback:
            progress_callback(100)
        return [output_path]
