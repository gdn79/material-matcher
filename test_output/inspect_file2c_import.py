from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from material_matcher.importers import load_material_records


def main() -> None:
    dataset = load_material_records(r"C:\Users\Дмитрий\Downloads\Файл2С.xlsx")
    for item in dataset.records[:10]:
        print(item.source_id, "|", item.raw_name, "|", item.unit)
    print("count", len(dataset.records), "skipped", dataset.skipped_rows)


if __name__ == "__main__":
    main()
