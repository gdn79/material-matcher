from __future__ import annotations

import math
import re
from collections import Counter

from .extractors import enrich_record
from .models import MatchCandidate, MatchResult, MaterialRecord
from .normalization import STOP_WORDS
from .quantities import normalize_unit as _normalize_qunit


FUZZY_MIN_LEN = 5
FUZZY_MAX_EDITS = 1
NUMERIC_CLOSE_RATIO = 0.2
MIN_SCORE = 0.15

# Character n-gram settings for morphological matching
NGRAM_MIN = 2
NGRAM_MAX = 4
NGRAM_WEIGHT = 0.20
NGRAM_FALLBACK_MIN = 3  # when token retrieval finds fewer than this, use n-grams on full text


class MaterialMatcher:
    def __init__(self, purchases: list[MaterialRecord]) -> None:
        self.purchases = [enrich_record(item) for item in purchases]
        self._total = len(self.purchases)
        self._build_index()

    def _build_index(self) -> None:
        token_index: dict[str, list[int]] = {}
        category_index: dict[str, list[int]] = {}
        token_df: Counter = Counter()

        for idx, purchase in enumerate(self.purchases):
            for token in set(purchase.tokens):
                token_index.setdefault(token, []).append(idx)
                token_df[token] += 1
            cat = purchase.category
            if cat:
                category_index.setdefault(cat, []).append(idx)

        self._token_index = token_index
        self._category_index = category_index
        self._idf = {
            token: math.log((self._total + 1) / (df + 1)) + 1.0
            for token, df in token_df.items()
        }
        self._max_idf = max(self._idf.values()) if self._idf else 1.0

    def match(self, query: MaterialRecord, top_n: int = 5) -> MatchResult:
        query_record = enrich_record(query)
        candidate_set = self._candidate_indices(query_record)
        candidates: list[MatchCandidate] = []

        for idx in candidate_set:
            purchase = self.purchases[idx]
            blocked, reasons = _check_blockers(query_record, purchase)
            if blocked:
                continue
            score, score_reasons = _score_pair(
                query_record, purchase, self._idf, self._max_idf
            )
            if score < MIN_SCORE:
                continue
            confidence = _confidence_label(score)
            candidates.append(
                MatchCandidate(
                    purchase=purchase,
                    score=round(score, 3),
                    confidence=confidence,
                    reasons=tuple(reasons + score_reasons),
                )
            )

        candidates.sort(key=lambda item: item.score, reverse=True)
        return MatchResult(
            query=query_record,
            candidates=tuple(candidates[:top_n]),
        )

    MAX_CANDIDATES = 100

    def _candidate_indices(self, query: MaterialRecord) -> set[int]:
        indices: set[int] = set()
        limit = self.MAX_CANDIDATES

        cat = query.category
        if cat and cat in self._category_index:
            cats = self._category_index[cat][:limit]
            indices.update(cats)
            return indices

        seen: set[int] = set()
        for token in query.tokens:
            for idx in self._token_index.get(token, []):
                if idx not in seen:
                    seen.add(idx)
                    indices.add(idx)
                    if len(indices) >= limit:
                        return indices

        if not indices:
            query_ngrams = _char_ngrams([query.normalized_name.replace(" ", "")],
                                         min_n=NGRAM_MIN, max_n=NGRAM_MAX)
            if query_ngrams:
                for idx in range(self._total):
                    purchase = self.purchases[idx]
                    purchase_ngrams = _char_ngrams(
                        [purchase.normalized_name.replace(" ", "")],
                        min_n=NGRAM_MIN, max_n=NGRAM_MAX)
                    if query_ngrams & purchase_ngrams:
                        indices.add(idx)
                        if len(indices) >= limit:
                            break

        if not indices:
            indices.update(range(min(self._total, limit)))

        return indices


_NUMERIC_PREFIX = re.compile(r"^\d+\s+")

def _normalize_match_unit(unit: str | None) -> str | None:
    if not unit:
        return None
    stripped = _NUMERIC_PREFIX.sub("", unit.strip().lower())
    normalized = _normalize_qunit(stripped)
    return normalized or stripped or None


def _check_blockers(query: MaterialRecord, purchase: MaterialRecord) -> tuple[bool, list[str]]:
    reasons: list[str] = []

    if query.category and purchase.category and query.category != purchase.category:
        return True, [f"category mismatch: {query.category} != {purchase.category}"]

    if query.category == "cable":
        if query.cable_section and purchase.cable_section and query.cable_section != purchase.cable_section:
            return True, [f"cable section mismatch: {query.cable_section} != {purchase.cable_section}"]

    if query.category in {"pipe", "rebar"}:
        if query.diameter_mm and purchase.diameter_mm:
            if abs(query.diameter_mm - purchase.diameter_mm) > 1.0:
                return True, [f"diameter mismatch: {query.diameter_mm} != {purchase.diameter_mm}"]

    if query.category in {"drywall", "sheet"}:
        if query.thickness_mm and purchase.thickness_mm:
            if abs(query.thickness_mm - purchase.thickness_mm) > 1.0:
                return True, [f"thickness mismatch: {query.thickness_mm} != {purchase.thickness_mm}"]

    return False, reasons


def _score_pair(
    query: MaterialRecord,
    purchase: MaterialRecord,
    idf: dict[str, float],
    max_idf: float,
) -> tuple[float, list[str]]:
    score = 0.0
    reasons: list[str] = []

    all_query_tokens = query.tokens
    purchase_tokens = set(purchase.tokens)

    # TF-IDF token overlap (exclude purely numeric tokens — handled by numeric_proximity)
    query_tokens = [t for t in all_query_tokens if not t.isdigit()]
    if query_tokens:
        numerator = 0.0
        denominator = 0.0
        common: list[str] = []
        for token in query_tokens:
            w = idf.get(token, 1.0)
            denominator += w
            if token in purchase_tokens:
                numerator += w
                common.append(token)
        tfidf_score = numerator / denominator if denominator else 0.0
        score += tfidf_score * 0.3
        if common:
            reasons.append(f"token overlap: {sorted(common)}")

    # Character n-gram similarity (handles Russian morphology)
    ngram_source = query_tokens if len(query_tokens) >= NGRAM_FALLBACK_MIN else all_query_tokens
    query_ngrams = _char_ngrams(ngram_source)
    purchase_ngrams = _char_ngrams(list(purchase_tokens))
    if query_ngrams and purchase_ngrams:
        intersection = query_ngrams & purchase_ngrams
        union = query_ngrams | purchase_ngrams
        ngram_jaccard = len(intersection) / max(len(union), 1)
        if ngram_jaccard > 0.01:
            score += ngram_jaccard * NGRAM_WEIGHT
            reasons.append(f"char ngram: {ngram_jaccard:.3f}")

    # Fuzzy token match (optimized: group purchase tokens by length)
    purchase_by_len: dict[int, list[str]] = {}
    for pt in purchase_tokens:
        if len(pt) >= FUZZY_MIN_LEN:
            purchase_by_len.setdefault(len(pt), []).append(pt)
    fuzzy_common: list[tuple[str, str]] = []
    for qt in query_tokens:
        if qt in purchase_tokens or len(qt) < FUZZY_MIN_LEN or qt in STOP_WORDS:
            continue
        for delta in range(-FUZZY_MAX_EDITS, FUZZY_MAX_EDITS + 1):
            candidates = purchase_by_len.get(len(qt) + delta)
            if not candidates:
                continue
            for pt in candidates:
                if _edit_distance(qt, pt) <= FUZZY_MAX_EDITS:
                    fuzzy_common.append((qt, pt))
                    break
            if fuzzy_common and fuzzy_common[-1][0] == qt:
                break
    if fuzzy_common:
        fuzzy_bonus = min(len(fuzzy_common) / max(len(query_tokens), 1), 0.3) * 0.08
        score += fuzzy_bonus
        reasons.append(f"fuzzy match: {['~'.join(pair) for pair in fuzzy_common]}")

    # Category
    if query.category and query.category == purchase.category:
        score += 0.25
        reasons.append(f"same category: {query.category}")

    # Brand
    if query.brand and purchase.brand:
        if query.brand == purchase.brand:
            score += 0.15
            reasons.append(f"same brand: {query.brand}")
        else:
            score -= 0.05
            reasons.append(f"brand differs: {query.brand} != {purchase.brand}")

    # GOST
    if query.gost and purchase.gost:
        if query.gost == purchase.gost:
            score += 0.1
            reasons.append(f"same standard: {query.gost}")
        else:
            score -= 0.03
            reasons.append(f"standard differs: {query.gost} != {purchase.gost}")

    # Size tokens
    size_overlap = set(query.size_tokens) & set(purchase.size_tokens)
    if query.size_tokens and size_overlap:
        score += 0.07
        reasons.append(f"same size token: {sorted(size_overlap)}")

    # Cable section
    if query.cable_section and purchase.cable_section and query.cable_section == purchase.cable_section:
        score += 0.1
        reasons.append(f"same cable section: {query.cable_section}")

    # Diameter
    if query.category in {"pipe", "rebar"} and query.diameter_mm and purchase.diameter_mm:
        delta = abs(query.diameter_mm - purchase.diameter_mm)
        score += max(0.0, 0.08 - delta * 0.02)
        reasons.append(f"diameter delta: {delta}")

    # Thickness
    if query.thickness_mm and purchase.thickness_mm:
        delta = abs(query.thickness_mm - purchase.thickness_mm)
        score += max(0.0, 0.08 - delta * 0.02)
        reasons.append(f"thickness delta: {delta}")

    # Numeric proximity (general numbers in tokens)
    if query.numeric_tokens and purchase.numeric_tokens:
        qnums = [_parse_num(t) for t in query.numeric_tokens]
        pnums = [_parse_num(t) for t in purchase.numeric_tokens]
        qnums = [v for v in qnums if v is not None]
        pnums = [v for v in pnums if v is not None]
        if qnums and pnums:
            close_pairs = 0
            for qv in qnums:
                for pv in pnums:
                    if qv > 0 and pv > 0:
                        ratio = min(qv, pv) / max(qv, pv)
                        if ratio >= 1.0 - NUMERIC_CLOSE_RATIO:
                            close_pairs += 1
            if close_pairs:
                numeric_bonus = min(close_pairs / max(len(qnums), 1), 1.0) * 0.05
                score += numeric_bonus
                reasons.append(f"numeric proximity: {close_pairs} close values")

    # Unit (normalized)
    qunit = _normalize_match_unit(query.unit)
    punit = _normalize_match_unit(purchase.unit)
    if qunit and punit and qunit == punit:
        score += 0.03
        reasons.append(f"same unit: {query.unit}")
    elif qunit and punit:
        score -= 0.03
        reasons.append(f"unit differs: {query.unit} != {purchase.unit}")

    return max(score, 0.0), reasons


def _confidence_label(score: float) -> str:
    if score >= 0.8:
        return "high"
    if score >= 0.55:
        return "medium"
    return "low"


def _edit_distance(a: str, b: str) -> int:
    if abs(len(a) - len(b)) > FUZZY_MAX_EDITS:
        return abs(len(a) - len(b))
    dp = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        prev = dp[0]
        dp[0] = i
        for j in range(1, len(b) + 1):
            temp = dp[j]
            dp[j] = min(
                prev + (0 if a[i - 1] == b[j - 1] else 1),
                dp[j] + 1,
                dp[j - 1] + 1,
            )
            prev = temp
    return dp[-1]


_NUM_PATTERN = re.compile(r"\d+(?:[.,]\d+)?")


def _parse_num(text: str) -> float | None:
    text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def _char_ngrams(tokens: list[str], min_n: int = NGRAM_MIN, max_n: int = NGRAM_MAX) -> set[str]:
    ngrams: set[str] = set()
    for token in tokens:
        token = token.replace("-", "").replace("/", "")
        for n in range(min_n, max_n + 1):
            for i in range(len(token) - n + 1):
                ngrams.add(token[i : i + n])
    return ngrams
