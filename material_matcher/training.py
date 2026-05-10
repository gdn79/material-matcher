from __future__ import annotations

import argparse
import csv
import json
from dataclasses import dataclass
from pathlib import Path

from .importers import load_material_records
from .matcher import MaterialMatcher
from .filters import keep_material_like_records
from .models import MatchCandidate, MaterialRecord


@dataclass(slots=True)
class AlignmentReport:
    report_name: str
    source_count: int
    candidate_pool_count: int
    rows: list[dict[str, object]]


def build_alignment_report(
    report_name: str,
    source_records: tuple[MaterialRecord, ...],
    candidate_records: tuple[MaterialRecord, ...],
    top_n: int = 3,
) -> AlignmentReport:
    matcher = MaterialMatcher(list(candidate_records))
    rows: list[dict[str, object]] = []

    for source in source_records:
        result = matcher.match(source, top_n=top_n)
        top = result.candidates[0] if result.candidates else None
        rows.append(_report_row(source, top, result.candidates))

    return AlignmentReport(
        report_name=report_name,
        source_count=len(source_records),
        candidate_pool_count=len(candidate_records),
        rows=rows,
    )


def export_report_csv(report: AlignmentReport, target: str | Path) -> Path:
    path = Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "source_id",
                "source_name",
                "source_unit",
                "selected_id",
                "selected_name",
                "selected_unit",
                "score",
                "confidence",
                "reasons",
                "candidate_count",
            ],
            delimiter=";",
        )
        writer.writeheader()
        writer.writerows(report.rows)
    return path


def export_report_json(report: AlignmentReport, target: str | Path) -> Path:
    path = Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "report_name": report.report_name,
        "source_count": report.source_count,
        "candidate_pool_count": report.candidate_pool_count,
        "rows": report.rows,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Build pre-annotation reports for matcher training.")
    parser.add_argument("--estimate", required=True, help="Estimate/KSR resource file")
    parser.add_argument("--actual", required=True, help="Actual materials file")
    parser.add_argument("--catalog", required=True, help="Reference actual nomenclature catalog")
    parser.add_argument("--out-dir", default="outputs/training")
    parser.add_argument("--top", type=int, default=3)
    args = parser.parse_args()

    estimate_dataset = load_material_records(args.estimate)
    actual_dataset = load_material_records(args.actual)
    catalog_dataset = load_material_records(args.catalog)
    estimate_records = keep_material_like_records(estimate_dataset.records)
    actual_records = keep_material_like_records(actual_dataset.records)
    catalog_records = keep_material_like_records(catalog_dataset.records)

    out_dir = Path(args.out_dir)
    catalog_alignment = build_alignment_report(
        report_name="actual_to_catalog",
        source_records=actual_records,
        candidate_records=catalog_records,
        top_n=args.top,
    )
    estimate_alignment = build_alignment_report(
        report_name="estimate_to_actual",
        source_records=estimate_records,
        candidate_records=actual_records,
        top_n=args.top,
    )

    export_report_csv(catalog_alignment, out_dir / "actual_to_catalog.csv")
    export_report_json(catalog_alignment, out_dir / "actual_to_catalog.json")
    export_report_csv(estimate_alignment, out_dir / "estimate_to_actual.csv")
    export_report_json(estimate_alignment, out_dir / "estimate_to_actual.json")

    summary = {
        "estimate_rows": len(estimate_dataset.records),
        "estimate_material_rows": len(estimate_records),
        "actual_rows": len(actual_dataset.records),
        "actual_material_rows": len(actual_records),
        "catalog_rows": len(catalog_dataset.records),
        "catalog_material_rows": len(catalog_records),
        "output_dir": str(out_dir.resolve()),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def _report_row(
    source: MaterialRecord,
    selected: MatchCandidate | None,
    candidates: tuple[MatchCandidate, ...],
) -> dict[str, object]:
    return {
        "source_id": source.source_id,
        "source_name": source.raw_name,
        "source_unit": source.unit or "",
        "selected_id": selected.purchase.source_id if selected else "",
        "selected_name": selected.purchase.raw_name if selected else "",
        "selected_unit": selected.purchase.unit if selected else "",
        "score": selected.score if selected else "",
        "confidence": selected.confidence if selected else "",
        "reasons": " | ".join(selected.reasons) if selected else "",
        "candidate_count": len(candidates),
    }


if __name__ == "__main__":
    main()
