from __future__ import annotations

import argparse
import json
from pathlib import Path

from .ranker import build_examples, evaluate_ranker, save_ranker, split_examples, train_baseline_ranker


def main() -> None:
    parser = argparse.ArgumentParser(description="Train baseline material ranker from pairwise dataset export.")
    parser.add_argument("--dataset", required=True, help="Path to pairwise training dataset JSON")
    parser.add_argument("--out-dir", default="outputs/ranker")
    args = parser.parse_args()

    dataset_path = Path(args.dataset)
    rows = json.loads(dataset_path.read_text(encoding="utf-8"))
    examples = build_examples(rows)
    train_rows, test_rows = split_examples(examples)
    if not test_rows:
        split_index = max(1, int(len(examples) * 0.8))
        train_rows, test_rows = examples[:split_index], examples[split_index:]

    model = train_baseline_ranker(train_rows)
    train_metrics = evaluate_ranker(model, train_rows)
    test_metrics = evaluate_ranker(model, test_rows)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    model_path = save_ranker(model, out_dir / "baseline_ranker.json")
    report = {
        "dataset": str(dataset_path),
        "train_count": len(train_rows),
        "test_count": len(test_rows),
        "mode": model.mode,
        "train_metrics": train_metrics,
        "test_metrics": test_metrics,
        "weights": model.to_dict(),
    }
    report_path = out_dir / "baseline_ranker_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"model_path": str(model_path), "report_path": str(report_path), **report}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
