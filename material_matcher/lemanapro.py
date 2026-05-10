from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .models import MaterialRecord


DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "lemanapro_stroymaterialy.json"


@dataclass(slots=True)
class LemanaProCatalog:
    category: str
    subcategories: tuple[str, ...]
    subcategory_groups: dict[str, tuple[str, ...]]
    products: tuple[MaterialRecord, ...]
    source_name: str
    catalog_url: str
    captured_note: str


def load_lemanapro_catalog() -> LemanaProCatalog:
    payload = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    products = tuple(
        MaterialRecord(
            source_id=item["source_id"],
            raw_name=item["name"],
            unit=item.get("unit"),
            metadata={"subcategory": item.get("subcategory", "")},
        )
        for item in payload["products"]
    )
    return LemanaProCatalog(
        category=payload["category"],
        subcategories=tuple(payload["subcategories"]),
        subcategory_groups={key: tuple(value) for key, value in payload["subcategory_groups"].items()},
        products=products,
        source_name=payload["source"]["name"],
        catalog_url=payload["source"]["catalog_url"],
        captured_note=payload["source"]["captured_note"],
    )


def main() -> None:
    catalog = load_lemanapro_catalog()
    print(f"{catalog.source_name}: {catalog.category}")
    print(f"Sections: {len(catalog.subcategories)}")
    print(f"Products in seed: {len(catalog.products)}")
    print()
    for section in catalog.subcategories:
        print(f"- {section}")
        children = catalog.subcategory_groups.get(section)
        if children:
            print(f"  {', '.join(children)}")


if __name__ == "__main__":
    main()
