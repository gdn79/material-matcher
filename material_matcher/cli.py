from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .importers import load_material_records
from .matcher import MaterialMatcher
from .models import MaterialRecord


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Match estimate materials to purchased materials.")
    parser.add_argument("--estimate", required=True, help="Path to estimate CSV/TSV/XLSX file.")
    parser.add_argument("--purchase", required=True, help="Path to purchase CSV/TSV/XLSX file.")
    parser.add_argument("--estimate-sheet", help="Worksheet name for estimate XLSX.")
    parser.add_argument("--purchase-sheet", help="Worksheet name for purchase XLSX.")
    parser.add_argument("--top", type=int, default=3, help="How many candidates to show per estimate row.")
    parser.add_argument("--min-score", type=float, default=0.25, help="Hide candidates below this score.")
    parser.add_argument("--json-out", help="Optional path to save full results as JSON.")
    args = parser.parse_args()

    estimate_dataset = load_material_records(args.estimate, sheet_name=args.estimate_sheet)
    purchase_dataset = load_material_records(args.purchase, sheet_name=args.purchase_sheet)

    matcher = MaterialMatcher(list(purchase_dataset.records))
    payload: list[dict[str, object]] = []

    print(f"Estimate rows: {len(estimate_dataset.records)} from {estimate_dataset.source_path}")
    print(f"Purchase rows: {len(purchase_dataset.records)} from {purchase_dataset.source_path}")
    print()

    for estimate in estimate_dataset.records:
        result = matcher.match(estimate, top_n=args.top)
        filtered = [candidate for candidate in result.candidates if candidate.score >= args.min_score]
        print(f"Estimate [{estimate.source_id}]: {estimate.raw_name}")
        if not filtered:
            print("  -> no candidates above threshold")
            payload.append(_result_to_json(result.estimate, ()))
            continue

        for candidate in filtered:
            print(
                f"  -> [{candidate.purchase.source_id}] {candidate.purchase.raw_name} | "
                f"score={candidate.score} | confidence={candidate.confidence}"
            )
            for reason in candidate.reasons[:4]:
                print(f"     - {reason}")
        payload.append(_result_to_json(result.estimate, filtered))
        print()

    if args.json_out:
        output_path = Path(args.json_out)
        output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Saved JSON results to {output_path}")


def _result_to_json(estimate: MaterialRecord, candidates: tuple | list) -> dict[str, object]:
    return {
        "estimate": {
            "source_id": estimate.source_id,
            "raw_name": estimate.raw_name,
            "normalized_name": estimate.normalized_name,
            "unit": estimate.unit,
            "category": estimate.category,
        },
        "candidates": [
            {
                "source_id": candidate.purchase.source_id,
                "raw_name": candidate.purchase.raw_name,
                "unit": candidate.purchase.unit,
                "score": candidate.score,
                "confidence": candidate.confidence,
                "reasons": list(candidate.reasons),
            }
            for candidate in candidates
        ],
    }


if __name__ == "__main__":
    main()
