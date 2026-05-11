import unittest

from material_matcher.lemanapro import load_lemanapro_catalog
from material_matcher.matcher import MaterialMatcher
from material_matcher.models import MaterialRecord


def _matcher() -> MaterialMatcher:
    return MaterialMatcher(
        [
            MaterialRecord(source_id="p1", raw_name="Кабель ВВГнг 3х2,5 ГОСТ 31996-2012", unit="м"),
            MaterialRecord(source_id="p2", raw_name="Провод ПВС 2х1,5", unit="м"),
            MaterialRecord(source_id="p3", raw_name="ГКЛВ 12,5мм 1200x2500", unit="шт"),
            MaterialRecord(source_id="p4", raw_name="Цемент М500 Д20", unit="т"),
        ]
    )


class MatcherTests(unittest.TestCase):
    def test_loads_lemanapro_seed(self) -> None:
        catalog = load_lemanapro_catalog()
        self.assertEqual(catalog.category, "Стройматериалы")
        self.assertGreaterEqual(len(catalog.subcategories), 10)
        self.assertGreaterEqual(len(catalog.products), 10)

    def test_finds_exact_cable_section_match(self) -> None:
        result = _matcher().match(MaterialRecord(source_id="e1", raw_name="Кабель силовой ВВГнг 3х2,5", unit="м"))
        self.assertTrue(result.candidates)
        self.assertEqual(result.candidates[0].purchase.source_id, "p1")
        self.assertIn(result.candidates[0].confidence, {"high", "medium"})

    def test_blocks_wrong_cable_section(self) -> None:
        result = _matcher().match(MaterialRecord(source_id="e1", raw_name="Кабель ПВС 2х2,5", unit="м"))
        self.assertTrue(all(candidate.purchase.source_id != "p2" for candidate in result.candidates))

    def test_matches_drywall_by_size_and_thickness(self) -> None:
        result = _matcher().match(
            MaterialRecord(source_id="e2", raw_name="Лист гипсокартонный влагостойкий 12,5мм 1200x2500", unit="шт")
        )
        self.assertEqual(result.candidates[0].purchase.source_id, "p3")

    def test_matches_cement_by_brand(self) -> None:
        result = _matcher().match(MaterialRecord(source_id="e3", raw_name="Портландцемент М500", unit="т"))
        self.assertEqual(result.candidates[0].purchase.source_id, "p4")

    def test_matches_lemanapro_primer(self) -> None:
        catalog = load_lemanapro_catalog()
        matcher = MaterialMatcher(list(catalog.products))
        result = matcher.match(
            MaterialRecord(source_id="e4", raw_name="Грунтовка глубокого проникновения Церезит CT17 10 л", unit="шт")
        )
        self.assertTrue(result.candidates)
        self.assertEqual(result.candidates[0].purchase.source_id, "lm-12757510")

    def test_unit_normalization_numeric_prefix_stripped(self) -> None:
        matcher = MaterialMatcher([
            MaterialRecord(source_id="m1", raw_name="Кабель ВВГнг 3х2,5", unit="м"),
            MaterialRecord(source_id="m2", raw_name="Кирпич рядовой", unit="шт"),
        ])
        q = MaterialRecord(source_id="q1", raw_name="Кабель ВВГнг 3х2,5", unit="1 м")
        result = matcher.match(q)
        self.assertTrue(result.candidates)
        self.assertEqual(result.candidates[0].purchase.source_id, "m1")

    def test_unit_normalization_alias_pog_m(self) -> None:
        matcher = MaterialMatcher([
            MaterialRecord(source_id="m1", raw_name="Кабель ВВГнг 3х2,5", unit="м"),
        ])
        for alias in ("пог. м", "пог.м", "п.м"):
            with self.subTest(alias=alias):
                q = MaterialRecord(source_id="q1", raw_name="Кабель ВВГнг 3х2,5", unit=alias)
                result = matcher.match(q)
                self.assertTrue(result.candidates)
                self.assertEqual(result.candidates[0].purchase.source_id, "m1", f"failed for alias {alias}")

    def test_unit_normalization_different_units_still_blocked(self) -> None:
        matcher = MaterialMatcher([
            MaterialRecord(source_id="m1", raw_name="Кабель ВВГнг 3х2,5", unit="м"),
        ])
        q = MaterialRecord(source_id="q1", raw_name="Кабель ВВГнг 3х2,5", unit="т")
        result = matcher.match(q)
        reasons = result.candidates[0].reasons if result.candidates else ()
        self.assertFalse(
            any("same unit" in r for r in reasons),
            "should not award same-unit bonus for different units",
        )


if __name__ == "__main__":
    unittest.main()
