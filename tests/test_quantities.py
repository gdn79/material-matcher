import unittest

from material_matcher.quantities import normalize_unit, parse_quantity, summarize_coverage


class QuantitiesTests(unittest.TestCase):
    def test_normalize_unit_kg(self) -> None:
        self.assertEqual(normalize_unit("кг"), "кг")
        self.assertEqual(normalize_unit("КГ"), "кг")

    def test_normalize_unit_aliases(self) -> None:
        self.assertEqual(normalize_unit("штук"), "шт")
        self.assertEqual(normalize_unit("п.м"), "м")
        self.assertEqual(normalize_unit("пог.м"), "м")
        self.assertEqual(normalize_unit("кв.м"), "м2")
        self.assertEqual(normalize_unit("куб.м"), "м3")
        self.assertEqual(normalize_unit("литров"), "л")

    def test_normalize_unit_none(self) -> None:
        self.assertIsNone(normalize_unit(None))
        self.assertIsNone(normalize_unit(""))

    def test_parse_quantity_numeric(self) -> None:
        parsed = parse_quantity("100", "кг")
        self.assertEqual(parsed.value, 100.0)
        self.assertEqual(parsed.unit_normalized, "кг")
        self.assertEqual(parsed.unit_group, "mass")
        self.assertEqual(parsed.base_value, 100_000.0)

    def test_parse_quantity_with_comma(self) -> None:
        parsed = parse_quantity("10,5", "м")
        self.assertEqual(parsed.value, 10.5)
        self.assertEqual(parsed.base_value, 10_500.0)

    def test_parse_quantity_empty(self) -> None:
        parsed = parse_quantity("", "шт")
        self.assertIsNone(parsed.value)

    def test_parse_quantity_unknown_unit(self) -> None:
        parsed = parse_quantity("5", "unknown_unit")
        self.assertEqual(parsed.value, 5.0)
        self.assertIsNone(parsed.unit_group)
        self.assertIsNone(parsed.base_value)

    def test_summarize_coverage_full(self) -> None:
        result = summarize_coverage("10", "шт", [{"id": 1, "quantity": "10", "unit": "шт"}])
        self.assertEqual(result["status"], "full")
        self.assertEqual(result["coverage_ratio"], 1.0)
        self.assertTrue(result["is_closed"])

    def test_summarize_coverage_partial(self) -> None:
        result = summarize_coverage("100", "кг", [{"id": 1, "quantity": "30", "unit": "кг"}])
        self.assertEqual(result["status"], "partial")
        self.assertLess(result["coverage_ratio"], 0.95)

    def test_summarize_coverage_overflow(self) -> None:
        result = summarize_coverage("10", "кг", [{"id": 1, "quantity": "20", "unit": "кг"}])
        self.assertEqual(result["status"], "overflow")
        self.assertGreater(result["coverage_ratio"], 1.05)

    def test_summarize_coverage_empty(self) -> None:
        result = summarize_coverage("10", "шт", [])
        self.assertEqual(result["status"], "empty")

    def test_summarize_coverage_incompatible_unit(self) -> None:
        result = summarize_coverage("10", "м", [{"id": 1, "quantity": "5", "unit": "кг"}])
        self.assertEqual(result["status"], "incompatible_unit")

    def test_summarize_coverage_unknown_estimate(self) -> None:
        result = summarize_coverage("unknown", "шт", [{"id": 1, "quantity": "5", "unit": "шт"}])
        self.assertEqual(result["status"], "unknown")

    def test_summarize_coverage_unit_conversion_within_group(self) -> None:
        result = summarize_coverage("1", "т", [{"id": 1, "quantity": "500", "unit": "кг"}])
        self.assertEqual(result["status"], "partial")
        self.assertAlmostEqual(result["coverage_ratio"], 0.5, places=3)

    def test_summarize_coverage_allocations_statuses(self) -> None:
        result = summarize_coverage("10", "м", [{"id": 1, "quantity": "12", "unit": "м"}])
        allocations = result["allocations"]
        self.assertEqual(len(allocations), 1)
        self.assertIn(allocations[0]["status"], {"used_full", "used_partial", "overflow_only"})

    def test_summarize_coverage_multiple_purchases(self) -> None:
        result = summarize_coverage(
            "100",
            "шт",
            [
                {"id": 1, "quantity": "60", "unit": "шт"},
                {"id": 2, "quantity": "60", "unit": "шт"},
            ],
        )
        self.assertEqual(result["status"], "overflow")
        self.assertEqual(len(result["allocations"]), 2)

    def test_parse_quantity_zero(self) -> None:
        parsed = parse_quantity("0", "шт")
        self.assertEqual(parsed.value, 0.0)
        self.assertIsNotNone(parsed.base_value)


if __name__ == "__main__":
    unittest.main()
