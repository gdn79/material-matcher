from __future__ import annotations

import csv
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .models import MaterialRecord

try:
    from openpyxl import load_workbook
except ImportError:  # pragma: no cover - runtime fallback
    load_workbook = None


HEADER_ALIASES = {
    "id": {
        "id",
        "код",
        "код материала",
        "артикул",
        "sku",
        "номенклатурный номер",
        "номер",
        "шифр и номер позиции норматива",
    },
    "name": {
        "наименование",
        "наименование материала",
        "наименовнаие материала",
        "материал",
        "номенклатура",
        "товар",
        "название",
        "name",
        "product",
        "наименование работ и затрат",
        "наименование работ и затрат единица измерения",
    },
    "unit": {
        "ед",
        "ед.",
        "ед.изм.",
        "ед. изм.",
        "единица",
        "единица измерения",
        "ед.изм",
        "unit",
        "uom",
    },
    "ksr_code": {
        "код ресурса",
        "код кср",
        "кср",
    },
    "quantity": {
        "количество",
        "кол-во",
        "объем",
        "объём",
        "qty",
    },
    "price": {
        "цена",
        "стоимость",
        "price",
        "стоимость единицы руб",
        "общая стоимость руб",
    },
}

DELIMITERS = (",", ";", "\t")


@dataclass(slots=True)
class ImportedDataset:
    source_path: Path
    records: tuple[MaterialRecord, ...]
    columns: tuple[str, ...]
    skipped_rows: int = 0


def load_material_records(path: str | Path, sheet_name: str | None = None) -> ImportedDataset:
    return load_table_rows(path, sheet_name=sheet_name)


def load_table_rows(path: str | Path, sheet_name: str | None = None) -> ImportedDataset:
    source_path = Path(path)
    suffix = source_path.suffix.lower()

    if suffix in {".csv", ".tsv"}:
        return _load_delimited(source_path)
    if suffix == ".xls":
        return _load_legacy_xls(source_path, sheet_name=sheet_name)
    if suffix == ".xlsx":
        return _load_xlsx(source_path, sheet_name=sheet_name)

    raise ValueError(f"Unsupported file type: {source_path.suffix}")


def _load_delimited(path: Path) -> ImportedDataset:
    sample = path.read_text(encoding="utf-8-sig", errors="replace")[:4096]
    delimiter = _detect_delimiter(sample, default="\t" if path.suffix.lower() == ".tsv" else ";")

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter=delimiter)
        rows = list(reader)

    columns = tuple(reader.fieldnames or ())
    records, skipped_rows = _rows_to_records(rows, columns)
    return ImportedDataset(source_path=path, records=records, columns=columns, skipped_rows=skipped_rows)


def _load_xlsx(path: Path, sheet_name: str | None = None) -> ImportedDataset:
    if load_workbook is None:
        raise RuntimeError("XLSX import requires openpyxl to be available in the runtime.")

    workbook = load_workbook(path, read_only=True, data_only=True)
    worksheet = workbook[sheet_name] if sheet_name else workbook.worksheets[0]
    rows = list(worksheet.iter_rows(values_only=True))
    workbook.close()

    if not rows:
        return ImportedDataset(source_path=path, records=(), columns=(), skipped_rows=0)

    header_index, columns = _detect_header_row(rows)
    body = [_row_dict(columns, row) for row in rows[header_index + 1 :]]
    records, skipped_rows = _rows_to_records(body, columns)
    return ImportedDataset(source_path=path, records=records, columns=columns, skipped_rows=skipped_rows)


def _load_legacy_xls(path: Path, sheet_name: str | None = None) -> ImportedDataset:
    converted_path = _convert_xls_to_xlsx(path)
    try:
        dataset = _load_xlsx(converted_path, sheet_name=sheet_name)
        return ImportedDataset(
            source_path=path,
            records=dataset.records,
            columns=dataset.columns,
            skipped_rows=dataset.skipped_rows,
        )
    finally:
        converted_path.unlink(missing_ok=True)


def _detect_header_row(rows: list[tuple[object, ...]]) -> tuple[int, tuple[str, ...]]:
    best_index = 0
    best_score = -1
    best_columns: tuple[str, ...] = tuple("" if value is None else str(value).strip() for value in rows[0])

    alias_index = {
        field: {_normalize_header(alias) for alias in aliases}
        for field, aliases in HEADER_ALIASES.items()
    }

    scan_limit = min(len(rows), 120)
    for row_index in range(scan_limit):
        columns = tuple("" if value is None else str(value).strip() for value in rows[row_index])
        normalized = [_normalize_header(value) for value in columns if value]
        if not normalized:
            continue

        score = 0
        for field, aliases in alias_index.items():
            if any(value in aliases for value in normalized):
                score += 1
        if score > best_score:
            best_score = score
            best_index = row_index
            best_columns = columns

    return best_index, best_columns


def _rows_to_records(rows: Iterable[dict[str, object]], columns: tuple[str, ...]) -> tuple[tuple[MaterialRecord, ...], int]:
    header_map = _build_header_map(columns)
    records: list[MaterialRecord] = []
    skipped_rows = 0

    for index, row in enumerate(rows, start=2):
        raw_name = _value_as_text(row.get(header_map["name"])) if header_map["name"] else ""
        quantity = _value_as_text(row.get(header_map["quantity"])) if header_map["quantity"] else ""
        source_id = _value_as_text(row.get(header_map["id"])) if header_map["id"] else ""
        source_id = _cleanup_identifier(source_id)

        clean_name, inline_unit = _cleanup_name(raw_name)
        if not clean_name or not _looks_like_material_name(clean_name):
            skipped_rows += 1
            continue
        if header_map["quantity"] and not quantity:
            skipped_rows += 1
            continue

        unit = _value_as_text(row.get(header_map["unit"])) if header_map["unit"] else ""
        unit = unit or inline_unit or None
        metadata = {
            str(key): _value_as_text(value)
            for key, value in row.items()
            if key and value is not None and str(key) not in filter(None, header_map.values())
        }
        for extra_key in ("ksr_code", "quantity", "price"):
            column = header_map.get(extra_key)
            if column and column in row:
                value = _value_as_text(row.get(column))
                metadata[column] = value
                metadata[extra_key] = value

        records.append(
            MaterialRecord(
                source_id=source_id or f"row-{index}",
                raw_name=clean_name,
                unit=unit,
                metadata=metadata,
            )
        )

    return tuple(records), skipped_rows


def _build_header_map(columns: tuple[str, ...]) -> dict[str, str | None]:
    normalized = {column: _normalize_header(column) for column in columns}
    mapping: dict[str, str | None] = {
        "id": None,
        "name": None,
        "unit": None,
        "ksr_code": None,
        "quantity": None,
        "price": None,
    }

    for field, aliases in HEADER_ALIASES.items():
        normalized_aliases = {_normalize_header(alias) for alias in aliases}
        for column, header in normalized.items():
            if header in normalized_aliases:
                mapping[field] = column
                break

    if not mapping["name"] and columns:
        mapping["name"] = columns[0]

    return mapping


def _cleanup_name(value: str) -> tuple[str, str | None]:
    if not value:
        return "", None

    lines = [line.strip() for line in str(value).splitlines() if line and line.strip()]
    useful: list[str] = []
    extracted_unit: str | None = None

    for line in lines:
        upper = line.upper()
        if "ИНДЕКС К ПОЗИЦИИ" in upper:
            break
        unit_match = re.fullmatch(r"\(([^()]{1,20})\)", line)
        if unit_match:
            extracted_unit = unit_match.group(1).strip()
            continue
        useful.append(line)

    if not useful:
        useful = lines[:1]

    cleaned = " ".join(useful)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if extracted_unit:
        extracted_unit = re.sub(r"^\d+(?:[.,]\d+)?\s*", "", extracted_unit).strip().rstrip(".")

    return cleaned, extracted_unit


def _normalize_header(value: str) -> str:
    text = str(value).strip().lower().replace("ё", "е")
    text = text.replace("_", " ").replace(".", " ").replace(",", " ").replace("-", " ")
    return " ".join(text.split())


def _value_as_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _detect_delimiter(sample: str, default: str) -> str:
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters="".join(DELIMITERS))
        return dialect.delimiter
    except csv.Error:
        return default


def _row_dict(columns: tuple[str, ...], row: tuple[object, ...]) -> dict[str, object]:
    result: dict[str, object] = {}
    for index, column in enumerate(columns):
        result[column] = row[index] if index < len(row) else None
    return result


def _looks_like_material_name(value: str) -> bool:
    return bool(re.search(r"[A-Za-zА-Яа-яЁё]", value))


def _cleanup_identifier(value: str) -> str:
    if not value:
        return ""
    first_line = str(value).splitlines()[0].strip()
    return re.sub(r"\s+", " ", first_line)


def _convert_xls_to_xlsx(source_path: Path) -> Path:
    temp_dir = Path(tempfile.mkdtemp(prefix="material_matcher_xls_"))
    target_path = temp_dir / f"{source_path.stem}.xlsx"
    ps_script = rf"""
$ErrorActionPreference = 'Stop'
$source = '{str(source_path)}'
$target = '{str(target_path)}'
$excel = New-Object -ComObject Excel.Application
$excel.DisplayAlerts = $false
$excel.Visible = $false
try {{
    $workbook = $excel.Workbooks.Open($source)
    $workbook.SaveAs($target, 51)
    $workbook.Close($false)
}} finally {{
    if ($workbook) {{ [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($workbook) }}
    $excel.Quit()
    [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($excel)
}}
"""
    try:
        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                ps_script,
            ],
            check=True,
            capture_output=True,
            text=False,
        )
    except subprocess.CalledProcessError as exc:  # pragma: no cover - environment-dependent
        stderr = (exc.stderr or b"").decode("utf-8", errors="ignore").strip()
        stdout = (exc.stdout or b"").decode("utf-8", errors="ignore").strip()
        raise RuntimeError(
            f"Legacy .xls import failed for {source_path.name}. Excel COM conversion error: {stderr or stdout or 'unknown error'}"
        ) from exc

    if not target_path.exists():  # pragma: no cover - defensive
        raise RuntimeError(f"Legacy .xls import failed for {source_path.name}. Converted .xlsx was not created.")
    return target_path
