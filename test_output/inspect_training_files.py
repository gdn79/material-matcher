from __future__ import annotations

import json
from pathlib import Path

from openpyxl import load_workbook


FILES = [
    Path(r"C:\Users\Дмитрий\Downloads\Фактическая номенклатура.xlsx"),
    Path(r"C:\Users\Дмитрий\Downloads\Файл2С.xlsx"),
    Path(r"C:\Users\Дмитрий\Downloads\Файл1Ф.xlsx"),
]


def first_non_empty_rows(ws, limit: int = 8) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
        values = list(row)
        if any(value not in (None, "") for value in values):
            rows.append({"row": idx, "values": values[:15]})
        if len(rows) >= limit:
            break
    return rows


def main() -> None:
    report: list[dict[str, object]] = []
    for path in FILES:
        workbook = load_workbook(path, read_only=True, data_only=True)
        book_entry = {"file": str(path), "sheets": []}
        for sheet_name in workbook.sheetnames:
            ws = workbook[sheet_name]
            book_entry["sheets"].append(
                {
                    "name": sheet_name,
                    "max_row": ws.max_row,
                    "max_col": ws.max_column,
                    "sample_rows": first_non_empty_rows(ws),
                }
            )
        report.append(book_entry)

    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
