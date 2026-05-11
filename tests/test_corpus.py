import json
import unittest
from pathlib import Path

from material_matcher.corpus import build_corpus, corpus_to_json
from material_matcher.models import MaterialRecord


class CorpusTests(unittest.TestCase):
    def test_build_corpus_empty(self) -> None:
        corpus = build_corpus()
        self.assertEqual(corpus.entries, ())
        self.assertEqual(len(corpus.index), 0)

    def test_build_corpus_with_purchases(self) -> None:
        purchases = [
            MaterialRecord(source_id="p1", raw_name="Кабель ВВГнг 3х2,5", unit="м"),
            MaterialRecord(source_id="p2", raw_name="Цемент М500", unit="т"),
        ]
        corpus = build_corpus(purchase_records=purchases)
        self.assertEqual(len(corpus.entries), 2)
        self.assertEqual(corpus.entries[0].source_type, "purchase")
        self.assertEqual(corpus.entries[1].source_type, "purchase")

    def test_build_corpus_with_ksr(self) -> None:
        ksr_rows = [
            {"ksr_code": "101-0001", "name_raw": "Кабель силовой ВВГнг", "name_normalized": "кабель силовой ввгнг", "unit": "м", "book": "1", "part": "1", "section": "1", "group": ""},
        ]
        corpus = build_corpus(ksr_records=ksr_rows)
        self.assertEqual(len(corpus.entries), 1)
        self.assertEqual(corpus.entries[0].source_type, "ksr")
        self.assertEqual(corpus.entries[0].source_id, "101-0001")

    def test_build_corpus_category_index(self) -> None:
        purchases = [
            MaterialRecord(source_id="p1", raw_name="Кабель ВВГнг", unit="м"),
            MaterialRecord(source_id="p2", raw_name="Цемент М500", unit="т"),
        ]
        corpus = build_corpus(purchase_records=purchases)
        cable_entries = corpus.filter_by_category("cable")
        self.assertEqual(len(cable_entries), 1)
        self.assertEqual(cable_entries[0].source_id, "p1")

    def test_build_corpus_source_index(self) -> None:
        ksr_rows = [
            {"ksr_code": "101-0001", "name_raw": "Кабель", "name_normalized": "кабель", "unit": "м", "book": "", "part": "", "section": "", "group": ""},
        ]
        purchases = [
            MaterialRecord(source_id="p1", raw_name="Кабель ВВГнг", unit="м"),
        ]
        corpus = build_corpus(ksr_records=ksr_rows, purchase_records=purchases)
        ksr_entries = corpus.filter_by_source("ksr")
        purchase_entries = corpus.filter_by_source("purchase")
        self.assertEqual(len(ksr_entries), 1)
        self.assertEqual(len(purchase_entries), 1)

    def test_search_by_text(self) -> None:
        purchases = [
            MaterialRecord(source_id="p1", raw_name="Кабель ВВГнг 3х2,5", unit="м"),
            MaterialRecord(source_id="p2", raw_name="Цемент М500 Д20", unit="т"),
        ]
        corpus = build_corpus(purchase_records=purchases)
        results = corpus.search("кабель")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].source_id, "p1")

    def test_search_by_code(self) -> None:
        ksr_rows = [
            {"ksr_code": "101-0001", "name_raw": "Кабель", "name_normalized": "кабель", "unit": "м", "book": "", "part": "", "section": "", "group": ""},
        ]
        corpus = build_corpus(ksr_records=ksr_rows)
        results = corpus.search_by_code("101")
        self.assertEqual(len(results), 1)

    def test_search_no_results(self) -> None:
        purchases = [
            MaterialRecord(source_id="p1", raw_name="Кабель ВВГнг", unit="м"),
        ]
        corpus = build_corpus(purchase_records=purchases)
        results = corpus.search("xyz_nonexistent")
        self.assertEqual(len(results), 0)

    def test_corpus_to_json(self) -> None:
        import tempfile
        purchases = [
            MaterialRecord(source_id="p1", raw_name="Кабель ВВГнг", unit="м"),
        ]
        corpus = build_corpus(purchase_records=purchases)
        target = Path(tempfile.mktemp(suffix=".json"))
        result = corpus_to_json(corpus, target)
        self.assertTrue(result.exists())
        payload = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(payload["entry_count"], 1)
        self.assertIn("source_counts", payload)
        target.unlink(missing_ok=True)

    def test_build_corpus_with_estimates(self) -> None:
        estimates = [
            MaterialRecord(source_id="e1", raw_name="Грунтовка CT17 10л", unit="шт"),
        ]
        corpus = build_corpus(estimate_records=estimates)
        self.assertEqual(len(corpus.entries), 1)
        self.assertEqual(corpus.entries[0].source_type, "estimate")

    def test_build_corpus_category_null(self) -> None:
        purchases = [
            MaterialRecord(source_id="p1", raw_name="Что-то непонятное", unit="шт"),
        ]
        corpus = build_corpus(purchase_records=purchases)
        self.assertEqual(len(corpus.entries), 1)
        self.assertIsNone(corpus.entries[0].category)


if __name__ == "__main__":
    unittest.main()
