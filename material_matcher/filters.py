from __future__ import annotations

from .extractors import enrich_record
from .models import MaterialRecord


def keep_material_like_records(records: tuple[MaterialRecord, ...]) -> tuple[MaterialRecord, ...]:
    kept: list[MaterialRecord] = []
    for record in records:
        enriched = enrich_record(record)
        if enriched.kind != "material":
            continue
        kept.append(record)
    return tuple(kept)
