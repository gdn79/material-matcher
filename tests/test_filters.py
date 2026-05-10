from __future__ import annotations

import unittest

from material_matcher.extractors import enrich_record
from material_matcher.filters import keep_material_like_records
from material_matcher.models import MaterialRecord


class FilterTests(unittest.TestCase):
    def test_filters_out_non_material_rows(self) -> None:
        records = (
            MaterialRecord(source_id="1", raw_name="Затраты труда рабочих", unit="чел.час"),
            MaterialRecord(source_id="2", raw_name="Эксплуатация машин", unit=None),
            MaterialRecord(source_id="3", raw_name="Итого по разделу", unit=None),
            MaterialRecord(source_id="4", raw_name="Прокладка труб гофрированных ПВХ", unit="100 м"),
            MaterialRecord(source_id="5", raw_name="Материальные ресурсы", unit=None),
            MaterialRecord(source_id="6", raw_name="Грунтовка ГФ-021", unit="кг"),
            MaterialRecord(source_id="7", raw_name="Кабель ВВГнг 3х2,5", unit="м"),
        )

        filtered = keep_material_like_records(records)

        self.assertEqual([item.source_id for item in filtered], ["6", "7"])

    def test_detects_work_rows_separately_from_materials(self) -> None:
        work_row = enrich_record(MaterialRecord(source_id="1", raw_name="Затягивание провода в проложенные трубы", unit="100 м"))
        material_row = enrich_record(MaterialRecord(source_id="2", raw_name="Труба гибкая гофрированная ПВХ d20 мм", unit="м"))

        self.assertEqual(work_row.kind, "work")
        self.assertEqual(material_row.kind, "material")

    def test_detects_material_without_explicit_category_by_hint(self) -> None:
        record = enrich_record(MaterialRecord(source_id="1", raw_name="Саморез 3,5х25 оцинкованный", unit="шт"))

        self.assertEqual(record.kind, "material")


if __name__ == "__main__":
    unittest.main()
