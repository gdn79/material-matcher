from __future__ import annotations

import sys

from .lemanapro import load_lemanapro_catalog
from .matcher import MaterialMatcher
from .models import MaterialRecord


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    catalog = load_lemanapro_catalog()
    purchases = list(catalog.products) + [
        MaterialRecord(source_id="p-cable-1", raw_name="Кабель ВВГнг 3х2,5 ГОСТ 31996-2012", unit="м"),
        MaterialRecord(source_id="p-pipe-1", raw_name="Труба стальная водогазопроводная d25 мм", unit="м"),
        MaterialRecord(source_id="p-cement-1", raw_name="Цемент М500 Д20 ГОСТ 31108-2020", unit="т"),
    ]

    ksr_items = [
        MaterialRecord(source_id="k0", raw_name="Шпаклевка полимерная финишная 20 кг", unit="шт"),
        MaterialRecord(source_id="k1", raw_name="Кабель силовой ВВГнг 3х2,5", unit="м"),
        MaterialRecord(source_id="k2", raw_name="ГКЛВ 12,5мм 1200x2500", unit="шт"),
        MaterialRecord(source_id="k2b", raw_name="Грунтовка глубокого проникновения Церезит CT17 10 л", unit="шт"),
        MaterialRecord(source_id="k3", raw_name="Цемент портландцемент М500", unit="т"),
    ]

    matcher = MaterialMatcher(purchases)
    print(f"Loaded Lemana Pro seed: {len(catalog.products)} products from category '{catalog.category}'")
    for ksr_item in ksr_items:
        result = matcher.match(ksr_item)
        print(f"\nKSR: {result.query.raw_name}")
        for candidate in result.candidates[:3]:
            print(
                f"  -> {candidate.purchase.raw_name} | "
                f"score={candidate.score} | confidence={candidate.confidence}"
            )
            for reason in candidate.reasons[:4]:
                print(f"     - {reason}")


if __name__ == "__main__":
    main()
