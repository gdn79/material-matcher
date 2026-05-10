from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from .models import KsrItem
from .normalization import normalize_text

try:
    from openpyxl import load_workbook
except ImportError:  # pragma: no cover
    load_workbook = None


DEFAULT_KSR_SHEET = "Материалы, изд, констр и оборуд"
DEFAULT_KSR_VERSION = "2026-02-13"
RESOURCE_CODE_PATTERN = re.compile(r"^\d{2}(?:\.\d{1,2}){3}-\d{4}$")
HIERARCHY_PATTERN = re.compile(r"^(Книга|Часть|Раздел|Группа)\s+([^:]+):\s*(.+)$")


@dataclass(slots=True)
class KsrCatalog:
    source_path: Path
    sheet_name: str
    source_version: str
    items: tuple[KsrItem, ...]


def load_ksr_catalog(
    path: str | Path,
    sheet: str = DEFAULT_KSR_SHEET,
    source_version: str = DEFAULT_KSR_VERSION,
) -> KsrCatalog:
    return KsrCatalog(
        source_path=Path(path),
        sheet_name=sheet,
        source_version=source_version,
        items=tuple(iter_ksr_items(path, sheet=sheet, source_version=source_version)),
    )


def iter_ksr_items(
    path: str | Path,
    sheet: str = DEFAULT_KSR_SHEET,
    source_version: str = DEFAULT_KSR_VERSION,
) -> Iterator[KsrItem]:
    if load_workbook is None:
        raise RuntimeError("KSR import requires openpyxl to be available in the runtime.")

    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        worksheet = workbook[sheet] if sheet in workbook.sheetnames else workbook.worksheets[0]
        hierarchy = {"Книга": None, "Часть": None, "Раздел": None, "Группа": None}
        for row in worksheet.iter_rows(min_row=3, values_only=True):
            code = _stringify(row[0] if len(row) > 0 else None)
            name = _stringify(row[1] if len(row) > 1 else None)
            unit = _stringify(row[2] if len(row) > 2 else None)
            if not code:
                continue

            hierarchy_match = HIERARCHY_PATTERN.match(code)
            if hierarchy_match:
                kind = hierarchy_match.group(1)
                hierarchy[kind] = hierarchy_match.group(3) or name
                if kind == "Книга":
                    hierarchy["Часть"] = None
                    hierarchy["Раздел"] = None
                    hierarchy["Группа"] = None
                elif kind == "Часть":
                    hierarchy["Раздел"] = None
                    hierarchy["Группа"] = None
                elif kind == "Раздел":
                    hierarchy["Группа"] = None
                continue

            if not RESOURCE_CODE_PATTERN.match(code):
                continue

            yield KsrItem(
                ksr_code=code,
                name_raw=name,
                name_normalized=normalize_text(name),
                unit=unit or None,
                book=hierarchy["Книга"],
                part=hierarchy["Часть"],
                section=hierarchy["Раздел"],
                group=hierarchy["Группа"],
                source_version=source_version,
            )
    finally:
        workbook.close()


def _stringify(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()
