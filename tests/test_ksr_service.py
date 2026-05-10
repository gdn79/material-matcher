from __future__ import annotations

import csv
import json
import uuid
import unittest
from pathlib import Path

try:
    from openpyxl import Workbook
except ImportError:  # pragma: no cover
    Workbook = None

from material_matcher.ksr import load_ksr_catalog
from material_matcher.models import PurchaseRecord
from material_matcher.service import ConfirmationRequiredError, MatchingService
from material_matcher.storage import AppStorage


TEST_ROOT = Path("test_output") / "service"


@unittest.skipIf(Workbook is None, "openpyxl is not available in this runtime")
class KsrServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.case_dir = TEST_ROOT / f"{self._testMethodName}_{uuid.uuid4().hex[:8]}"
        self.case_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.case_dir / "app.db"
        self.storage = AppStorage(self.db_path)
        self.service = MatchingService(self.storage)
        self.ksr_path = self.case_dir / "ksr.xlsx"
        self.purchase_path = self.case_dir / "purchase.csv"

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Материалы, изд, констр и оборуд"
        sheet.append(["Классификатор строительных ресурсов", None, None])
        sheet.append(["Код ресурса", "Наименование", "Ед.изм."])
        sheet.append(["Книга 01: Материалы", "Книга 01: Материалы", "Книга 01: Материалы"])
        sheet.append(["Часть 01.1: Смеси", "Часть 01.1: Смеси", "Часть 01.1: Смеси"])
        sheet.append(["Раздел 01.1.01: Грунтовки", "Раздел 01.1.01: Грунтовки", "Раздел 01.1.01: Грунтовки"])
        sheet.append(["Группа 01.1.01.01: Грунтовки глубокого проникновения", "Группа 01.1.01.01: Грунтовки глубокого проникновения", "Группа 01.1.01.01: Грунтовки глубокого проникновения"])
        sheet.append(["01.1.01.01-0001", "Грунтовка глубокого проникновения Церезит CT17 10 л", "шт"])
        sheet.append(["01.1.01.01-0002", "Шпаклевка полимерная финишная 20 кг", "шт"])
        workbook.save(self.ksr_path)

        with self.purchase_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, delimiter=";")
            writer.writerow(["Артикул", "Номенклатура", "Ед. изм.", "Количество", "Цена"])
            writer.writerow(["p-1", "Грунтовка глубокого проникновения Церезит CT17 10 л", "шт", "3", "1100"])
            writer.writerow(["p-2", "Шпаклевка полимерная финишная Vetonit LR+ 20 кг", "шт", "5", "1400"])
            writer.writerow(["p-3", "Грунтовка CT17 концентрат 5 л", "шт", "1", "700"])

    def test_load_ksr_catalog_parses_hierarchy(self) -> None:
        catalog = load_ksr_catalog(self.ksr_path)
        self.assertEqual(len(catalog.items), 2)
        self.assertEqual(catalog.items[0].ksr_code, "01.1.01.01-0001")
        self.assertEqual(catalog.items[0].group, "Грунтовки глубокого проникновения")

    def test_service_runs_matching_and_saves_results(self) -> None:
        self.service.import_ksr_from_path(self.ksr_path)
        self.service.import_purchase_from_path(self.purchase_path)

        result = self.service.run_matching_sync(top_n=3)
        self.assertEqual(result["processed"], 2)

        rows = self.service.list_results()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["ksr_item"]["ksr_code"], "01.1.01.01-0001")
        self.assertEqual(rows[0]["selected_candidate"]["source_id"], "p-1")
        self.assertEqual(len(rows[0]["selected_candidates"]), 1)
        self.assertTrue(rows[0]["purchase_candidates"])

    def test_confirmed_decision_boosts_future_match(self) -> None:
        self.service.import_ksr_from_path(self.ksr_path)
        self.service.import_purchase_from_path(self.purchase_path)
        self.service.run_matching_sync(top_n=3)

        rows = self.service.list_results()
        second = rows[1]
        self.service.update_match_status(second["match_id"], "confirmed", "Проверено")

        self.service.run_matching_sync(top_n=3)
        rerun_rows = self.service.list_results()
        self.assertEqual(rerun_rows[1]["purchase_candidates"][0]["source_id"], "p-2")
        self.assertEqual(rerun_rows[1]["purchase_candidates"][0]["score"], 1.0)

    def test_list_decisions_returns_reference_rows(self) -> None:
        self.service.import_ksr_from_path(self.ksr_path)
        self.service.import_purchase_from_path(self.purchase_path)
        self.service.run_matching_sync(top_n=3)

        row = self.service.list_results()[0]
        self.service.update_match_status(row["match_id"], "confirmed", "Проверено")

        decisions = self.service.list_decisions()
        self.assertEqual(len(decisions), 1)
        self.assertEqual(decisions[0]["decision"], "confirmed")
        self.assertIn("Грунтовка", decisions[0]["ksr_name"])

    def test_training_queue_returns_review_rows(self) -> None:
        self.service.import_ksr_from_path(self.ksr_path)
        self.service.import_purchase_from_path(self.purchase_path)
        self.service.run_matching_sync(top_n=3)

        queue = self.service.list_training_queue()

        self.assertEqual(len(queue), 2)
        self.assertEqual(queue[0]["status"], "review")
        self.assertTrue(queue[0]["purchase_candidates"])

    def test_export_training_dataset_writes_files(self) -> None:
        self.service.import_ksr_from_path(self.ksr_path)
        self.service.import_purchase_from_path(self.purchase_path)
        self.service.run_matching_sync(top_n=3)

        row = self.service.list_results()[0]
        self.service.update_match_status(row["match_id"], "confirmed", "Проверено")

        exported = self.service.export_training_dataset()
        payload = json.loads(Path(exported["json_path"]).read_text(encoding="utf-8"))

        self.assertEqual(exported["version"], 1)
        self.assertGreaterEqual(exported["exported"], 1)
        self.assertEqual(exported["pair_groups"], 1)
        self.assertTrue(Path(exported["csv_path"]).exists())
        self.assertTrue(Path(exported["json_path"]).exists())
        self.assertTrue(Path(exported["manifest_path"]).exists())
        self.assertEqual(payload[0]["label"], 1)
        self.assertEqual(payload[0]["relation"], "positive")

    def test_can_select_specific_candidate_for_match(self) -> None:
        self.service.import_ksr_from_path(self.ksr_path)
        self.service.import_purchase_from_path(self.purchase_path)
        self.service.run_matching_sync(top_n=3)

        second_row = self.service.list_results()[1]
        candidate = second_row["purchase_candidates"][0]
        selected = self.service.select_match_candidate(second_row["match_id"], candidate["purchase_id"])
        refreshed = self.service.list_results()[1]

        self.assertEqual(selected["purchase_id"], candidate["purchase_id"])
        self.assertEqual(refreshed["selected_candidate"]["purchase_id"], candidate["purchase_id"])
        self.assertEqual(refreshed["score"], candidate["score"])

    def test_export_training_dataset_increments_version(self) -> None:
        self.service.import_ksr_from_path(self.ksr_path)
        self.service.import_purchase_from_path(self.purchase_path)
        self.service.run_matching_sync(top_n=3)

        row = self.service.list_results()[0]
        self.service.update_match_status(row["match_id"], "confirmed", "Проверено")

        first = self.service.export_training_dataset()
        second = self.service.export_training_dataset()

        self.assertEqual(first["version"], 1)
        self.assertEqual(second["version"], 2)

    def test_training_queue_supports_search_and_confidence_filter(self) -> None:
        self.service.import_ksr_from_path(self.ksr_path)
        self.service.import_purchase_from_path(self.purchase_path)
        self.service.run_matching_sync(top_n=3)

        by_search = self.service.list_training_queue(search="Шпаклевка")
        by_confidence = self.service.list_training_queue(confidence="high")

        self.assertEqual(len(by_search), 1)
        self.assertIn("Шпак", by_search[0]["ksr_item"]["name_raw"])
        self.assertTrue(all(item["confidence"] == "high" for item in by_confidence))

    def test_training_queue_search_matches_secondary_selected_purchase(self) -> None:
        self.service.import_ksr_from_path(self.ksr_path)
        self.service.import_purchase_from_path(self.purchase_path)
        self.service.run_matching_sync(top_n=3)

        row = self.service.list_results()[0]
        extra_candidate = next(item for item in row["purchase_candidates"] if item["source_id"] == "p-3")
        self.service.select_match_candidate(row["match_id"], extra_candidate["purchase_id"], selected=True)

        queue = self.service.list_training_queue(search="концентрат")

        self.assertEqual(len(queue), 1)
        self.assertEqual(queue[0]["match_id"], row["match_id"])

    def test_training_metrics_counts_statuses(self) -> None:
        self.service.import_ksr_from_path(self.ksr_path)
        self.service.import_purchase_from_path(self.purchase_path)
        self.service.run_matching_sync(top_n=3)

        rows = self.service.list_results()
        self.service.update_match_status(rows[0]["match_id"], "confirmed", "ok")
        self.service.update_match_status(rows[1]["match_id"], "rejected", "no")

        metrics = self.service.training_metrics()

        self.assertEqual(metrics["total_reviewable"], 2)
        self.assertEqual(metrics["confirmed_count"], 1)
        self.assertEqual(metrics["rejected_count"], 1)
        self.assertEqual(metrics["review_count"], 0)
        self.assertEqual(metrics["labeled_count"], 2)
        self.assertEqual(metrics["labeled_rate"], 1.0)
        self.assertEqual(metrics["confirmed_top1_hits"], 1)
        self.assertEqual(metrics["confirmed_top1_total"], 1)
        self.assertEqual(metrics["confirmed_top1_precision"], 1.0)

    def test_can_store_multiple_selected_purchase_rows_for_one_match(self) -> None:
        self.service.import_ksr_from_path(self.ksr_path)
        self.service.import_purchase_from_path(self.purchase_path)
        self.service.run_matching_sync(top_n=3)

        row = self.service.list_results()[0]
        candidate_ids = [item["purchase_id"] for item in row["purchase_candidates"][:2]]
        self.service.select_match_candidate(row["match_id"], candidate_ids[0], selected=True)
        selected = self.service.select_match_candidate(row["match_id"], candidate_ids[1], selected=True)
        refreshed = self.service.list_results()[0]

        self.assertEqual(len(refreshed["selected_candidates"]), 2)
        self.assertEqual(selected["selected_purchase_ids"], candidate_ids)

    def test_confirmed_many_to_one_export_marks_multiple_positive_rows(self) -> None:
        self.service.import_ksr_from_path(self.ksr_path)
        self.service.import_purchase_from_path(self.purchase_path)
        self.service.run_matching_sync(top_n=3)

        row = self.service.list_results()[0]
        candidate_ids = [item["purchase_id"] for item in row["purchase_candidates"][:2]]
        self.service.select_match_candidate(row["match_id"], candidate_ids[1], selected=True)
        self.service.update_match_status(row["match_id"], "confirmed", "many-to-one", force=True)

        exported = self.service.export_training_dataset()
        payload = json.loads(Path(exported["json_path"]).read_text(encoding="utf-8"))
        positive_rows = [item for item in payload if item["relation"] == "positive"]

        self.assertEqual(len(positive_rows), 2)
        self.assertIn(" | ", positive_rows[0]["selected_purchase_ids"])

    def test_can_delete_and_replace_decision(self) -> None:
        self.service.import_ksr_from_path(self.ksr_path)
        self.service.import_purchase_from_path(self.purchase_path)
        self.service.run_matching_sync(top_n=3)

        row = self.service.list_results()[0]
        self.service.update_match_status(row["match_id"], "confirmed", "ok")
        decision = self.service.list_decisions()[0]

        replaced = self.service.replace_decision(
            ksr_code=decision["ksr_code"],
            old_purchase_signature=decision["purchase_signature"],
            new_purchase_id=3,
            decision="confirmed",
            comment="replace",
        )
        self.assertTrue(replaced["replaced"])
        self.assertIn("концентрат", self.service.list_decisions()[0]["purchase_name"].lower())

        deleted = self.service.delete_decision(
            ksr_code=decision["ksr_code"],
            purchase_signature=self.service.list_decisions()[0]["purchase_signature"],
        )
        self.assertTrue(deleted["deleted"])
        self.assertEqual(self.service.list_decisions(), [])

    def test_can_suggest_replacement_purchases_for_ksr(self) -> None:
        self.service.import_ksr_from_path(self.ksr_path)
        self.service.import_purchase_from_path(self.purchase_path)

        suggestions = self.service.suggest_replacement_purchases("01.1.01.01-0001", limit=5)

        self.assertTrue(suggestions)
        self.assertEqual(suggestions[0]["source_id"], "p-1")
        self.assertIn("score", suggestions[0])

    def test_workspace_can_be_deleted(self) -> None:
        workspace = self.service.registry_api().create_workspace("Удалить", "User")
        workspace_storage = AppStorage(workspace_id=workspace["workspace_id"])
        workspace_storage.set_meta("touch", "1")

        deleted = MatchingService.delete_workspace(workspace["workspace_id"])

        self.assertTrue(deleted)
        self.assertIsNone(self.service.registry_api().get(workspace["workspace_id"]))

    def test_can_train_ranker_and_use_it_in_rerank(self) -> None:
        self.service.import_ksr_from_path(self.ksr_path)
        self.service.import_purchase_from_path(self.purchase_path)
        self.service.run_matching_sync(top_n=3)

        first = self.service.list_results()[0]
        second = self.service.list_results()[1]
        self.service.update_match_status(first["match_id"], "confirmed", "ok")
        self.service.update_match_status(second["match_id"], "rejected", "no")
        self.service.export_training_dataset()

        trained = self.service.train_ranker()
        self.service.run_matching_sync(top_n=3)
        rerun = self.service.list_results()[0]
        state = self.service.state()

        self.assertTrue(Path(trained["model_path"]).exists())
        self.assertTrue(Path(trained["report_path"]).exists())
        self.assertIn("ranker rerank", " | ".join(rerun["purchase_candidates"][0]["reasons"]))
        self.assertIsNotNone(state["latest_ranker_report"])
        self.assertIn("test_metrics", state["latest_ranker_report"])

    def test_export_training_dataset_marks_train_test_split(self) -> None:
        self.service.import_ksr_from_path(self.ksr_path)
        self.service.import_purchase_from_path(self.purchase_path)
        self.service.run_matching_sync(top_n=3)

        rows = self.service.list_results()
        self.service.update_match_status(rows[0]["match_id"], "confirmed", "ok")
        self.service.update_match_status(rows[1]["match_id"], "rejected", "no")

        exported = self.service.export_training_dataset()
        payload = json.loads(Path(exported["json_path"]).read_text(encoding="utf-8"))
        manifest = json.loads(Path(exported["manifest_path"]).read_text(encoding="utf-8"))

        self.assertTrue(all(item["dataset_split"] in {"train", "test"} for item in payload))
        self.assertEqual(
            manifest["summary"]["train_rows"] + manifest["summary"]["test_rows"],
            manifest["summary"]["row_count"],
        )
        self.assertIn("evaluation", manifest)
        self.assertIn("health_checks", manifest["evaluation"])
        self.assertTrue(manifest["evaluation"]["health_checks"]["has_train_split"])

        state = self.service.state()
        self.assertIsNotNone(state["latest_export"])
        self.assertIsNotNone(state["latest_export_evaluation"])
        self.assertIn("splits", state["latest_export_evaluation"])


if __name__ == "__main__":
    unittest.main()
