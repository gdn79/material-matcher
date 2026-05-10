from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class MaterialRecord:
    source_id: str
    raw_name: str
    unit: str | None = None
    normalized_name: str = ""
    kind: str | None = None
    category: str | None = None
    brand: str | None = None
    gost: str | None = None
    size_tokens: tuple[str, ...] = ()
    diameter_mm: float | None = None
    thickness_mm: float | None = None
    cable_section: str | None = None
    voltage: str | None = None
    tokens: tuple[str, ...] = ()
    numeric_tokens: tuple[str, ...] = ()
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class MatchCandidate:
    purchase: MaterialRecord
    score: float
    confidence: str
    reasons: tuple[str, ...]


@dataclass(slots=True)
class MatchResult:
    query: MaterialRecord
    candidates: tuple[MatchCandidate, ...]


@dataclass(slots=True)
class KsrItem:
    ksr_code: str
    name_raw: str
    unit: str | None = None
    name_normalized: str = ""
    book: str | None = None
    part: str | None = None
    section: str | None = None
    group: str | None = None
    source_version: str = "2026-02-13"


@dataclass(slots=True)
class PurchaseRecord:
    source_id: str
    raw_name: str
    unit: str | None = None
    quantity: str | None = None
    price: str | None = None
    normalized_name: str = ""
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class MatchDecision:
    ksr_code: str
    purchase_signature: str
    decision: str
    comment: str = ""
    created_at: str = ""


@dataclass(slots=True)
class MatchView:
    match_id: int
    ksr_item: KsrItem | None
    purchase_candidates: tuple[MatchCandidate, ...]
    selected_candidates: tuple[MatchCandidate, ...]
    selected_candidate: MatchCandidate | None
    score: float | None
    confidence: str | None
    status: str
    review_comment: str = ""


JsonDict = dict[str, Any]
