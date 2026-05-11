from __future__ import annotations

from dataclasses import dataclass


UNIT_ALIASES = {
    "шт": "шт",
    "штука": "шт",
    "штук": "шт",
    "компл": "компл",
    "комплект": "компл",
    "компл.": "компл",
    "кг": "кг",
    "г": "г",
    "т": "т",
    "л": "л",
    "литр": "л",
    "литров": "л",
    "мл": "мл",
    "м": "м",
    "п.м": "м",
    "пог.м": "м",
    "м2": "м2",
    "м²": "м2",
    "кв.м": "м2",
    "м3": "м3",
    "м³": "м3",
    "куб.м": "м3",
    "см": "см",
    "мм": "мм",
    "%": "%",
    "процент": "%",
    "пач": "пач",
    "пачка": "пач",
    "упак": "упак",
    "упаковка": "упак",
    "рул": "рул",
    "рулон": "рул",
}

UNIT_GROUPS = {
    "шт": ("count", 1.0),
    "компл": ("count", 1.0),
    "пач": ("count", 1.0),
    "упак": ("count", 1.0),
    "рул": ("count", 1.0),
    "г": ("mass", 1.0),
    "кг": ("mass", 1000.0),
    "т": ("mass", 1_000_000.0),
    "мл": ("volume", 1.0),
    "л": ("volume", 1000.0),
    "мм": ("length", 1.0),
    "см": ("length", 10.0),
    "м": ("length", 1000.0),
    "м2": ("area", 1.0),
    "м3": ("volume3", 1.0),
    "%": ("percent", 1.0),
}

CROSS_GROUP_CONVERSION: dict[str, dict[str, float]] = {
    "volume": {"volume3": 0.001},
    "volume3": {"volume": 1000.0},
    "length": {"area": 0.0},
    "area": {"volume3": 0.0},
}


@dataclass(slots=True)
class QuantityValue:
    raw: str
    value: float | None
    unit_raw: str | None
    unit_normalized: str | None
    unit_group: str | None
    base_value: float | None


def parse_quantity(value: object, unit: str | None = None) -> QuantityValue:
    raw = str(value or "").strip()
    unit_raw = (unit or "").strip().lower() or None
    unit_normalized = normalize_unit(unit_raw)
    parsed_value = _parse_float(raw)
    group = None
    base_value = None
    if parsed_value is not None and unit_normalized in UNIT_GROUPS:
        group, factor = UNIT_GROUPS[unit_normalized]
        base_value = parsed_value * factor
    return QuantityValue(
        raw=raw,
        value=parsed_value,
        unit_raw=unit_raw,
        unit_normalized=unit_normalized,
        unit_group=group,
        base_value=base_value,
    )


def normalize_unit(unit: str | None) -> str | None:
    if not unit:
        return None
    normalized = unit.strip().lower().replace(" ", "")
    return UNIT_ALIASES.get(normalized, normalized or None)


def summarize_coverage(estimate_quantity: object, estimate_unit: str | None, purchase_rows: list[dict[str, object]]) -> dict[str, object]:
    estimate = parse_quantity(estimate_quantity, estimate_unit)
    purchases = [parse_quantity(row.get("quantity"), row.get("unit")) for row in purchase_rows]

    if estimate.value is None:
        return {
            "status": "unknown",
            "estimate_quantity": estimate.raw,
            "estimate_unit": estimate.unit_normalized or estimate.unit_raw,
            "selected_quantity": None,
            "selected_unit": None,
            "coverage_ratio": None,
            "selected_count": len(purchase_rows),
            "remaining_quantity": None,
            "overflow_quantity": None,
            "allocations": [],
        }

    compatible = _compatible_purchases(purchases, estimate)
    selected_total_base = sum(item.base_value or 0.0 for item in compatible)

    if estimate.base_value is None:
        return {
            "status": "unknown",
            "estimate_quantity": estimate.value,
            "estimate_unit": estimate.unit_normalized or estimate.unit_raw,
            "selected_quantity": None,
            "selected_unit": None,
            "coverage_ratio": None,
            "selected_count": len(purchase_rows),
            "remaining_quantity": None,
            "overflow_quantity": None,
            "allocations": [],
        }

    if purchase_rows and not compatible:
        return {
            "status": "incompatible_unit",
            "estimate_quantity": estimate.value,
            "estimate_unit": estimate.unit_normalized or estimate.unit_raw,
            "selected_quantity": None,
            "selected_unit": None,
            "coverage_ratio": None,
            "selected_count": len(purchase_rows),
            "remaining_quantity": None,
            "overflow_quantity": None,
            "allocations": [
                {
                    "purchase_id": row.get("id"),
                    "purchase_name": row.get("raw_name"),
                    "purchase_quantity": raw.value,
                    "purchase_unit": raw.unit_normalized or raw.unit_raw,
                    "allocated_quantity": 0.0,
                    "allocated_unit": estimate.unit_normalized or estimate.unit_raw,
                    "status": "incompatible_unit",
                }
                for row, raw in zip(purchase_rows, purchases, strict=False)
            ],
        }

    selected_quantity = _from_base(selected_total_base, estimate.unit_normalized)
    ratio = round(selected_total_base / estimate.base_value, 4) if estimate.base_value else None
    status = "empty"
    if compatible:
        if ratio is not None and ratio < 0.95:
            status = "partial"
        elif ratio is not None and ratio <= 1.05:
            status = "full"
        else:
            status = "overflow"

    remaining_base = estimate.base_value or 0.0
    allocations = []
    for row, raw in zip(purchase_rows, purchases, strict=False):
        if raw.base_value is None or raw.unit_group != estimate.unit_group:
            allocations.append(
                {
                    "purchase_id": row.get("id"),
                    "purchase_name": row.get("raw_name"),
                    "purchase_quantity": raw.value,
                    "purchase_unit": raw.unit_normalized or raw.unit_raw,
                    "allocated_quantity": 0.0,
                    "allocated_unit": estimate.unit_normalized or estimate.unit_raw,
                    "status": "incompatible_unit",
                }
            )
            continue
        allocated_base = min(max(remaining_base, 0.0), raw.base_value)
        if remaining_base <= 0:
            allocation_status = "overflow_only"
        elif allocated_base == raw.base_value:
            allocation_status = "used_full"
        elif allocated_base > 0:
            allocation_status = "used_partial"
        else:
            allocation_status = "unused"
        remaining_base = max(0.0, remaining_base - allocated_base)
        allocations.append(
            {
                "purchase_id": row.get("id"),
                "purchase_name": row.get("raw_name"),
                "purchase_quantity": raw.value,
                "purchase_unit": raw.unit_normalized or raw.unit_raw,
                "allocated_quantity": _from_base(allocated_base, estimate.unit_normalized),
                "allocated_unit": estimate.unit_normalized or estimate.unit_raw,
                "status": allocation_status,
            }
        )

    remaining_quantity = _from_base(max((estimate.base_value or 0.0) - selected_total_base, 0.0), estimate.unit_normalized)
    overflow_quantity = _from_base(max(selected_total_base - (estimate.base_value or 0.0), 0.0), estimate.unit_normalized)

    return {
        "status": status,
        "is_closed": status in {"full", "overflow"},
        "estimate_quantity": estimate.value,
        "estimate_unit": estimate.unit_normalized or estimate.unit_raw,
        "selected_quantity": selected_quantity,
        "selected_unit": estimate.unit_normalized or estimate.unit_raw,
        "coverage_ratio": ratio,
        "selected_count": len(purchase_rows),
        "remaining_quantity": remaining_quantity,
        "overflow_quantity": overflow_quantity,
        "allocations": allocations,
    }


def _compatible_purchases(
    purchases: list[QuantityValue],
    estimate: QuantityValue,
) -> list[QuantityValue]:
    compatible: list[QuantityValue] = []
    for item in purchases:
        if item.base_value is None:
            continue
        if item.unit_group == estimate.unit_group:
            compatible.append(item)
            continue
        conversion = CROSS_GROUP_CONVERSION.get(item.unit_group, {}).get(estimate.unit_group)
        if conversion is not None and conversion > 0.0:
            converted = QuantityValue(
                raw=item.raw,
                value=item.value,
                unit_raw=item.unit_raw,
                unit_normalized=estimate.unit_normalized,
                unit_group=estimate.unit_group,
                base_value=item.base_value * conversion,
            )
            compatible.append(converted)
    return compatible


def _parse_float(raw: str) -> float | None:
    if not raw:
        return None
    text = raw.replace(" ", "").replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def _from_base(value: float, unit: str | None) -> float | None:
    if unit is None or unit not in UNIT_GROUPS:
        return None
    _group, factor = UNIT_GROUPS[unit]
    if factor == 0:
        return None
    return round(value / factor, 4)
