from __future__ import annotations

import json
import unittest
import uuid
from pathlib import Path

from material_matcher.ranker import (
    build_examples,
    evaluate_ranker,
    extract_pair_features,
    split_examples,
    train_baseline_ranker,
)
from material_matcher.extractors import enrich_record
from material_matcher.models import MaterialRecord


TEST_OUTPUT_DIR = Path("test_output") / "ranker"


class RankerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.case_dir = TEST_OUTPUT_DIR / f"{self._testMethodName}_{uuid.uuid4().hex[:8]}"
        self.case_dir.mkdir(parents=True, exist_ok=True)

    def test_extract_pair_features_detects_strong_match(self) -> None:
        ksr_item = enrich_record(MaterialRecord(source_id="k1", raw_name="Кабель ВВГнг 3х2,5", unit="м"))
        purchase = enrich_record(MaterialRecord(source_id="p1", raw_name="Кабель ВВГнг 3х2,5 ГОСТ 31996-2012", unit="м"))

        features = extract_pair_features(ksr_item, purchase)

        self.assertGreater(features["token_overlap"], 0.5)
        self.assertEqual(features["same_category"], 1.0)
        self.assertEqual(features["same_unit"], 1.0)

    def test_train_baseline_ranker_scores_positive_above_negative(self) -> None:
        rows = [
            {
                "group_id": "g1",
                "label": 1,
                "ksr_code": "01",
                "ksr_name": "Кабель ВВГнг 3х2,5",
                "ksr_unit": "м",
                "purchase_source_id": "p1",
                "purchase_name": "Кабель ВВГнг 3х2,5 ГОСТ 31996-2012",
                "purchase_unit": "м",
            },
            {
                "group_id": "g1",
                "label": 0,
                "ksr_code": "01",
                "ksr_name": "Кабель ВВГнг 3х2,5",
                "ksr_unit": "м",
                "purchase_source_id": "p2",
                "purchase_name": "Грунтовка ГФ-021",
                "purchase_unit": "кг",
            },
            {
                "group_id": "g2",
                "label": 1,
                "ksr_code": "02",
                "ksr_name": "Грунтовка ГФ-021",
                "ksr_unit": "кг",
                "purchase_source_id": "p3",
                "purchase_name": "Грунтовка ГФ-021 красно-коричневая",
                "purchase_unit": "кг",
            },
            {
                "group_id": "g2",
                "label": 0,
                "ksr_code": "02",
                "ksr_name": "Грунтовка ГФ-021",
                "ksr_unit": "кг",
                "purchase_source_id": "p4",
                "purchase_name": "Кабель ВВГнг 3х2,5",
                "purchase_unit": "м",
            },
        ]

        examples = build_examples(rows)
        model = train_baseline_ranker(examples)
        metrics = evaluate_ranker(model, examples)

        self.assertGreaterEqual(metrics["accuracy"], 0.75)

    def test_split_examples_is_group_stable(self) -> None:
        rows = [
            {"group_id": "g1", "label": 1, "ksr_code": "01", "ksr_name": "Кабель", "ksr_unit": "м", "purchase_source_id": "p1", "purchase_name": "Кабель", "purchase_unit": "м"},
            {"group_id": "g1", "label": 0, "ksr_code": "01", "ksr_name": "Кабель", "ksr_unit": "м", "purchase_source_id": "p2", "purchase_name": "Грунтовка", "purchase_unit": "кг"},
            {"group_id": "g2", "label": 1, "ksr_code": "02", "ksr_name": "Грунтовка", "ksr_unit": "кг", "purchase_source_id": "p3", "purchase_name": "Грунтовка", "purchase_unit": "кг"},
        ]
        examples = build_examples(rows)
        train_rows, test_rows = split_examples(examples)

        train_groups = {item.group_id for item in train_rows}
        test_groups = {item.group_id for item in test_rows}
        self.assertTrue(train_groups.isdisjoint(test_groups))


if __name__ == "__main__":
    unittest.main()
