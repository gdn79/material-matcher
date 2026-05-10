from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from .extractors import enrich_record
from .models import MaterialRecord


FEATURE_ORDER = (
    "token_overlap",
    "same_category",
    "same_brand",
    "same_gost",
    "size_overlap",
    "same_cable_section",
    "same_unit",
    "diameter_score",
    "thickness_score",
)


@dataclass(slots=True)
class RankerExample:
    group_id: str
    label: int
    features: dict[str, float]
    raw: dict[str, object]


@dataclass(slots=True)
class BaselineRanker:
    weights: dict[str, float]
    bias: float
    mode: str = "trained"

    def score_features(self, features: dict[str, float]) -> float:
        return self.bias + sum(self.weights.get(name, 0.0) * features.get(name, 0.0) for name in FEATURE_ORDER)

    def predict_features(self, features: dict[str, float]) -> int:
        return 1 if self.score_features(features) >= 0 else 0

    def to_dict(self) -> dict[str, object]:
        return {"weights": self.weights, "bias": self.bias, "mode": self.mode}

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "BaselineRanker":
        return cls(
            weights={k: float(v) for k, v in payload["weights"].items()},
            bias=float(payload["bias"]),
            mode=str(payload.get("mode", "trained")),
        )


def build_examples(rows: list[dict[str, object]]) -> list[RankerExample]:
    examples: list[RankerExample] = []
    for row in rows:
        estimate = enrich_record(
            MaterialRecord(
                source_id=str(row.get("ksr_code", "")),
                raw_name=str(row.get("ksr_name", "")),
                unit=_as_optional_text(row.get("ksr_unit")),
            )
        )
        purchase = enrich_record(
            MaterialRecord(
                source_id=str(row.get("purchase_source_id", "")),
                raw_name=str(row.get("purchase_name", "")),
                unit=_as_optional_text(row.get("purchase_unit")),
            )
        )
        examples.append(
            RankerExample(
                group_id=str(row.get("group_id", "")),
                label=int(row.get("label", 0)),
                features=extract_pair_features(estimate, purchase),
                raw=row,
            )
        )
    return examples


def extract_pair_features(estimate: MaterialRecord, purchase: MaterialRecord) -> dict[str, float]:
    estimate_tokens = set(estimate.tokens)
    purchase_tokens = set(purchase.tokens)
    common_tokens = estimate_tokens & purchase_tokens
    token_overlap = (len(common_tokens) / len(estimate_tokens)) if estimate_tokens else 0.0

    same_category = 1.0 if estimate.category and estimate.category == purchase.category else 0.0
    same_brand = 1.0 if estimate.brand and purchase.brand and estimate.brand == purchase.brand else 0.0
    same_gost = 1.0 if estimate.gost and purchase.gost and estimate.gost == purchase.gost else 0.0
    size_overlap = 1.0 if set(estimate.size_tokens) & set(purchase.size_tokens) else 0.0
    same_cable_section = 1.0 if estimate.cable_section and purchase.cable_section and estimate.cable_section == purchase.cable_section else 0.0
    same_unit = 1.0 if estimate.unit and purchase.unit and estimate.unit == purchase.unit else 0.0
    diameter_score = _distance_score(estimate.diameter_mm, purchase.diameter_mm)
    thickness_score = _distance_score(estimate.thickness_mm, purchase.thickness_mm)

    return {
        "token_overlap": token_overlap,
        "same_category": same_category,
        "same_brand": same_brand,
        "same_gost": same_gost,
        "size_overlap": size_overlap,
        "same_cable_section": same_cable_section,
        "same_unit": same_unit,
        "diameter_score": diameter_score,
        "thickness_score": thickness_score,
    }


def train_baseline_ranker(examples: list[RankerExample]) -> BaselineRanker:
    positives = [example for example in examples if example.label == 1]
    negatives = [example for example in examples if example.label == 0]
    if not positives and not negatives:
        raise ValueError("Need at least one labeled example to train the baseline ranker.")
    if not positives:
        neg_mean = _mean_features([example.features for example in negatives])
        weights = {name: -neg_mean[name] for name in FEATURE_ORDER}
        bias = 0.5 * sum(neg_mean.values())
        return BaselineRanker(weights=weights, bias=bias, mode="negative_only_fallback")
    if not negatives:
        pos_mean = _mean_features([example.features for example in positives])
        weights = {name: pos_mean[name] for name in FEATURE_ORDER}
        bias = -0.5 * sum(pos_mean.values())
        return BaselineRanker(weights=weights, bias=bias, mode="positive_only_fallback")

    pos_mean = _mean_features([example.features for example in positives])
    neg_mean = _mean_features([example.features for example in negatives])
    weights = {name: pos_mean[name] - neg_mean[name] for name in FEATURE_ORDER}
    midpoint = {name: (pos_mean[name] + neg_mean[name]) / 2.0 for name in FEATURE_ORDER}
    bias = -sum(weights[name] * midpoint[name] for name in FEATURE_ORDER)
    return BaselineRanker(weights=weights, bias=bias, mode="trained")


def evaluate_ranker(model: BaselineRanker, examples: list[RankerExample]) -> dict[str, float]:
    tp = fp = tn = fn = 0
    for example in examples:
        predicted = model.predict_features(example.features)
        if predicted == 1 and example.label == 1:
            tp += 1
        elif predicted == 1 and example.label == 0:
            fp += 1
        elif predicted == 0 and example.label == 0:
            tn += 1
        else:
            fn += 1

    total = tp + fp + tn + fn
    return {
        "accuracy": round((tp + tn) / total, 4) if total else 0.0,
        "precision": round(tp / (tp + fp), 4) if (tp + fp) else 0.0,
        "recall": round(tp / (tp + fn), 4) if (tp + fn) else 0.0,
        "true_positive": tp,
        "false_positive": fp,
        "true_negative": tn,
        "false_negative": fn,
        "count": total,
    }


def split_examples(examples: list[RankerExample], holdout_mod: int = 5, holdout_value: int = 0) -> tuple[list[RankerExample], list[RankerExample]]:
    train: list[RankerExample] = []
    test: list[RankerExample] = []
    for example in examples:
        if group_split(example.group_id, holdout_mod=holdout_mod, holdout_value=holdout_value) == "test":
            test.append(example)
        else:
            train.append(example)
    return train, test


def group_split(group_id: str, holdout_mod: int = 5, holdout_value: int = 0) -> str:
    bucket = int(hashlib.sha256(group_id.encode("utf-8")).hexdigest(), 16) % holdout_mod
    return "test" if bucket == holdout_value else "train"


def save_ranker(model: BaselineRanker, target: str | Path) -> Path:
    path = Path(target)
    path.write_text(json.dumps(model.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_ranker(path: str | Path) -> BaselineRanker:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return BaselineRanker.from_dict(payload)


def _mean_features(feature_rows: list[dict[str, float]]) -> dict[str, float]:
    totals = {name: 0.0 for name in FEATURE_ORDER}
    for row in feature_rows:
        for name in FEATURE_ORDER:
            totals[name] += row.get(name, 0.0)
    count = float(len(feature_rows))
    return {name: totals[name] / count for name in FEATURE_ORDER}


def _distance_score(left: float | None, right: float | None) -> float:
    if left is None or right is None:
        return 0.0
    return max(0.0, 1.0 - abs(left - right) / 10.0)


def _as_optional_text(value: object) -> str | None:
    text = str(value or "").strip()
    return text or None
