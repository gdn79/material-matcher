from __future__ import annotations

import csv
import uuid
import unittest
from pathlib import Path

try:
    from openpyxl import Workbook
except ImportError:  # pragma: no cover - depends on runtime
    Workbook = None

from material_matcher.importers import load_material_records


TEST_OUTPUT_DIR = Path("test_output") / "importers"


class ImporterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.case_dir = TEST_OUTPUT_DIR / f"{self._testMethodName}_{uuid.uuid4().hex[:8]}"
        self.case_dir.mkdir(parents=True, exist_ok=True)

    def test_loads_csv_with_russian_headers(self) -> None:
        path = self.case_dir / "estimate.csv"
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, delimiter=";")
            writer.writerow(["Код материала", "Наименование", "Единица измерения", "Объект"])
            writer.writerow(["m-1", "Грунтовка глубокого проникновения CT17 10 л", "шт", "Школа"])
            writer.writerow(["m-2", "ГКЛВ 12,5мм 1200x2500", "шт", "Школа"])

        dataset = load_material_records(path)

        self.assertEqual(len(dataset.records), 2)
        self.assertEqual(dataset.records[0].source_id, "m-1")
        self.assertEqual(dataset.records[0].unit, "шт")
        self.assertEqual(dataset.records[0].metadata["Объект"], "Школа")

    @unittest.skipIf(Workbook is None, "openpyxl is not available in this runtime")
    def test_loads_xlsx_first_sheet(self) -> None:
        path = self.case_dir / "purchase.xlsx"
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Закупка"
        sheet.append(["Артикул", "Номенклатура", "Ед. изм.", "Раздел"])
        sheet.append(["lm-1", "Шпаклёвка полимерная финишная 20 кг", "шт", "Сухие смеси"])
        sheet.append(["lm-2", "Кабель ВВГнг 3х2,5 ГОСТ 31996-2012", "м", "Электрика"])
        workbook.save(path)

        dataset = load_material_records(path)

        self.assertEqual(len(dataset.records), 2)
        self.assertEqual(dataset.records[1].source_id, "lm-2")
        self.assertEqual(dataset.records[1].raw_name, "Кабель ВВГнг 3х2,5 ГОСТ 31996-2012")
        self.assertEqual(dataset.records[1].metadata["Раздел"], "Электрика")

    def test_skips_blank_name_rows(self) -> None:
        path = self.case_dir / "estimate.tsv"
        path.write_text("ID\tМатериал\tЕд.\n1\t\tшт\n2\tЦемент М500\tт\n", encoding="utf-8")

        dataset = load_material_records(path)

        self.assertEqual(len(dataset.records), 1)
        self.assertEqual(dataset.skipped_rows, 1)

    def test_skips_numeric_service_rows(self) -> None:
        path = self.case_dir / "service.tsv"
        path.write_text("Код ресурса\tНаименование\tЕдиница измерения\n2\t3\t4\n01.1.01.01-1\tПраймер битумный\tкг\n", encoding="utf-8")

        dataset = load_material_records(path)

        self.assertEqual(len(dataset.records), 1)
        self.assertEqual(dataset.records[0].raw_name, "Праймер битумный")

    @unittest.skipIf(Workbook is None, "openpyxl is not available in this runtime")
    def test_loads_xlsx_with_typo_name_header(self) -> None:
        path = self.case_dir / "catalog.xlsx"
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["Наименовнаие материала", "Единица измерения", "Код"])
        sheet.append(["Грунтовка глубокого проникновения", "шт", "БП-1"])
        workbook.save(path)

        dataset = load_material_records(path)

        self.assertEqual(len(dataset.records), 1)
        self.assertEqual(dataset.records[0].raw_name, "Грунтовка глубокого проникновения")
        self.assertEqual(dataset.records[0].source_id, "БП-1")

    @unittest.skipIf(Workbook is None, "openpyxl is not available in this runtime")
    def test_detects_header_row_inside_smeta_sheet(self) -> None:
        path = self.case_dir / "smeta.xlsx"
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "ЛСР"
        sheet.append([None, None, "АКТ"])
        sheet.append(["№ пп", "Шифр и номер позиции норматива", "Наименование работ и затрат, единица измерения", "Количество"])
        sheet.append(["1", "Прайс", "Провод ПВС 2х0,75\n(м)\nИНДЕКС К ПОЗИЦИИ", 60])
        sheet.append(["Итого", None, "Всего по акту", None])
        workbook.save(path)

        dataset = load_material_records(path)

        self.assertEqual(len(dataset.records), 1)
        self.assertEqual(dataset.records[0].source_id, "Прайс")
        self.assertEqual(dataset.records[0].raw_name, "Провод ПВС 2х0,75")
        self.assertEqual(dataset.records[0].unit, "м")
        self.assertEqual(dataset.records[0].metadata["quantity"], "60")


if __name__ == "__main__":
    unittest.main()
