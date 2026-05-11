from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .extractors import enrich_record
from .models import MaterialRecord
from .normalization import normalize_text, tokenize


@dataclass(slots=True)
class CorpusEntry:
    source_id: str
    source_type: str
    raw_name: str
    unit: str | None = None
    category: str | None = None
    brand: str | None = None
    tokens: tuple[str, ...] = ()
    normalized_name: str = ""
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass(slots=True)
class UnifiedCorpus:
    entries: tuple[CorpusEntry, ...] = ()
    index: dict[str, list[int]] = field(default_factory=dict)
    category_index: dict[str, list[int]] = field(default_factory=dict)
    source_index: dict[str, list[int]] = field(default_factory=dict)

    def search(self, query: str, limit: int = 30) -> list[CorpusEntry]:
        tokens = [t for t in tokenize(query) if len(t) >= 2]
        if not tokens:
            return []
        scores: dict[int, int] = {}
        for token in tokens[:8]:
            for idx in self.index.get(token, []):
                scores[idx] = scores.get(idx, 0) + 1
        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)[:limit]
        return [self.entries[idx] for idx, _ in ranked]

    def search_by_code(self, code: str) -> list[CorpusEntry]:
        needle = code.strip().lower()
        result: list[CorpusEntry] = []
        for entry in self.entries:
            if needle in entry.source_id.lower():
                result.append(entry)
        return result[:20]

    def filter_by_category(self, category: str) -> list[CorpusEntry]:
        indices = self.category_index.get(category, [])
        return [self.entries[idx] for idx in indices]

    def filter_by_source(self, source_type: str) -> list[CorpusEntry]:
        indices = self.source_index.get(source_type, [])
        return [self.entries[idx] for idx in indices]


def build_corpus(
    ksr_records: list[dict[str, object]] | None = None,
    purchase_records: list[MaterialRecord] | None = None,
    estimate_records: list[MaterialRecord] | None = None,
) -> UnifiedCorpus:
    entries: list[CorpusEntry] = []
    index: dict[str, list[int]] = {}
    category_index: dict[str, list[int]] = {}
    source_index: dict[str, list[int]] = {}

    def add(entry: CorpusEntry) -> None:
        idx = len(entries)
        entries.append(entry)
        source_index.setdefault(entry.source_type, []).append(idx)
        if entry.category:
            category_index.setdefault(entry.category, []).append(idx)
        for token in set(entry.tokens):
            index.setdefault(token, []).append(idx)

    if ksr_records:
        for row in ksr_records:
            name = row.get("name_normalized") or normalize_text(row.get("name_raw", ""))
            record = enrich_record(
                MaterialRecord(
                    source_id=str(row.get("ksr_code", "")),
                    raw_name=str(row.get("name_raw", "")),
                    unit=str(row.get("unit")) or None,
                )
            )
            add(
                CorpusEntry(
                    source_id=record.source_id,
                    source_type="ksr",
                    raw_name=record.raw_name,
                    unit=record.unit,
                    category=record.category,
                    brand=record.brand,
                    tokens=record.tokens,
                    normalized_name=name,
                    metadata={
                        "ksr_code": row.get("ksr_code"),
                        "book": row.get("book"),
                        "part": row.get("part"),
                        "section": row.get("section"),
                        "group": row.get("group"),
                    },
                )
            )

    for source_type_label, source_records in (
        ("purchase", purchase_records),
        ("estimate", estimate_records),
    ):
        if not source_records:
            continue
        for record in source_records:
            enriched = enrich_record(record)
            add(
                CorpusEntry(
                    source_id=enriched.source_id,
                    source_type=source_type_label,
                    raw_name=enriched.raw_name,
                    unit=enriched.unit,
                    category=enriched.category,
                    brand=enriched.brand,
                    tokens=enriched.tokens,
                    normalized_name=enriched.normalized_name,
                    metadata=dict(enriched.metadata),
                )
            )

    return UnifiedCorpus(
        entries=tuple(entries),
        index=index,
        category_index=category_index,
        source_index=source_index,
    )


def corpus_to_json(corpus: UnifiedCorpus, target: str | Path) -> Path:
    path = Path(target)
    payload = {
        "entry_count": len(corpus.entries),
        "source_counts": {
            source: len(indices) for source, indices in corpus.source_index.items()
        },
        "category_counts": {
            cat: len(indices) for cat, indices in corpus.category_index.items()
        },
        "entries": [
            {
                "source_id": entry.source_id,
                "source_type": entry.source_type,
                "raw_name": entry.raw_name,
                "unit": entry.unit,
                "category": entry.category,
                "brand": entry.brand,
                "metadata": entry.metadata,
            }
            for entry in corpus.entries
        ],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
