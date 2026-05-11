import unittest

from material_matcher.extractors import enrich_record
from material_matcher.models import MaterialRecord


class ExtractorTests(unittest.TestCase):
    def test_enrich_record_category_cable(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e1", raw_name="Кабель ВВГнг 3х2,5", unit="м"))
        self.assertEqual(record.category, "cable")
        self.assertEqual(record.kind, "material")

    def test_enrich_record_category_cement(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e2", raw_name="Цемент М500 Д20", unit="т"))
        self.assertEqual(record.category, "cement")

    def test_enrich_record_category_drywall(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e3", raw_name="ГКЛ 12,5мм 1200x2500", unit="шт"))
        self.assertEqual(record.category, "drywall")

    def test_enrich_record_category_rebar(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e4", raw_name="Арматура 12 мм А500С", unit="т"))
        self.assertEqual(record.category, "rebar")

    def test_enrich_record_category_pipe(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e5", raw_name="Труба ПНД 32 мм", unit="м"))
        self.assertEqual(record.category, "pipe")

    def test_enrich_record_category_primer(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e6", raw_name="Грунтовка глубокого проникновения", unit="л"))
        self.assertEqual(record.category, "primer")

    def test_enrich_record_brand_detected(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e7", raw_name="Цемент М500", unit="т"))
        self.assertIsNotNone(record.brand)

    def test_enrich_record_brand_vvg(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e8", raw_name="Кабель ВВГнг 3х2,5", unit="м"))
        self.assertIsNotNone(record.brand)
        self.assertIn("ввгнг", record.brand.lower())

    def test_enrich_record_gost_detected(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e9", raw_name="Кабель ВВГнг ГОСТ 31996-2012", unit="м"))
        self.assertEqual(record.gost, "гост31996-2012")

    def test_enrich_record_size_tokens(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e10", raw_name="ГКЛ 1200x2500", unit="шт"))
        self.assertTrue(record.size_tokens)

    def test_enrich_record_diameter_pipe(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e11", raw_name="Труба ПНД 32 мм", unit="м"))
        self.assertAlmostEqual(record.diameter_mm, 32.0, places=1)

    def test_enrich_record_thickness_drywall(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e12", raw_name="ГКЛ 12,5мм 1200x2500", unit="шт"))
        self.assertAlmostEqual(record.thickness_mm, 12.5, places=1)

    def test_enrich_record_cable_section(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e13", raw_name="Кабель ВВГнг 3х2,5", unit="м"))
        self.assertEqual(record.category, "cable")
        self.assertIsNotNone(record.cable_section)

    def test_enrich_record_numeric_tokens(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e14", raw_name="Кирпич М150 250x120x65", unit="шт"))
        self.assertTrue(record.numeric_tokens)

    def test_enrich_record_voltage(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e15", raw_name="Кабель ВВГнг 220 В", unit="м"))
        self.assertIsNotNone(record.voltage)

    def test_enrich_record_kind_labor(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e16", raw_name="Затраты труда рабочих-строителей", unit="чел.час"))
        self.assertEqual(record.kind, "labor")

    def test_enrich_record_kind_machine(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e17", raw_name="Эксплуатация машин", unit="маш.-ч"))
        self.assertEqual(record.kind, "machine")

    def test_enrich_record_kind_material_by_hint(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e18", raw_name="Пленка полиэтиленовая 200мкм", unit="м2"))
        self.assertEqual(record.kind, "material")

    def test_enrich_record_category_sheet(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e19", raw_name="Фанера ФК 18 мм 1525x1525", unit="шт"))
        self.assertEqual(record.category, "sheet")

    def test_enrich_record_category_paint(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e20", raw_name="Краска акриловая фасадная", unit="кг"))
        self.assertEqual(record.category, "paint")

    def test_enrich_record_category_brick(self) -> None:
        record = enrich_record(MaterialRecord(source_id="e21", raw_name="Кирпич керамический пустотелый М150", unit="шт"))
        self.assertEqual(record.category, "brick")


if __name__ == "__main__":
    unittest.main()
