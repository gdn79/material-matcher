from __future__ import annotations

import csv
import json
import math
import os
import threading
from datetime import datetime
from pathlib import Path

from .classifier import classify_ksr_item
from .corpus import build_corpus, corpus_to_json
from .extractors import enrich_record
from .importers import load_table_rows
from .ksr import DEFAULT_KSR_SHEET, load_ksr_catalog
from .matcher import MaterialMatcher
from .models import KsrItem, MatchCandidate, MatchDecision, MaterialRecord, PurchaseRecord
from .normalization import normalize_text
from .quantities import summarize_coverage
from .ranker import build_examples, evaluate_ranker, extract_pair_features, group_split, load_ranker, save_ranker, split_examples, train_baseline_ranker
from .storage import AppStorage, WorkspaceRegistry


DEFAULT_KSR_PATH_ENV = os.environ.get("KSR_PATH", "")
DEFAULT_KSR_PATH = Path(DEFAULT_KSR_PATH_ENV) if DEFAULT_KSR_PATH_ENV else None

_match_lock = threading.Lock()
_matching_progress: dict[str, dict[str, object]] = {}
_matching_progress_lock = threading.Lock()


def clear_matching_progress(workspace_id: str) -> None:
    with _matching_progress_lock:
        _matching_progress.pop(workspace_id, None)


def _run_matching_background(workspace_id: str, top_n: int) -> None:
    """Run matching in a background thread, updating _matching_progress."""
    try:
        svc = MatchingService.for_workspace(workspace_id)
        with _match_lock:
            svc._run_matching_locked(top_n)
    except Exception as exc:
        _matching_progress.setdefault(workspace_id, {})["done"] = True
        _matching_progress[workspace_id]["error"] = str(exc)
        import traceback
        traceback.print_exc()


class ConfirmationRequiredError(Exception):
    def __init__(self, code: str, message: str, details: dict[str, object]) -> None:
        self.code = code
        self.details = details
        super().__init__(message)


class MatchingService:
    def __init__(self, storage: AppStorage | None = None, workspace_id: str = "default") -> None:
        self.registry = WorkspaceRegistry()
        self.storage = storage or AppStorage(workspace_id=workspace_id)
        self.workspace_id = self.storage.workspace_id

    @classmethod
    def for_workspace(cls, workspace_id: str) -> "MatchingService":
        return cls(workspace_id=workspace_id)

    @classmethod
    def registry_api(cls) -> WorkspaceRegistry:
        return WorkspaceRegistry()

    @classmethod
    def delete_workspace(cls, workspace_id: str) -> bool:
        return WorkspaceRegistry().delete_workspace(workspace_id)

    def bootstrap(self) -> None:
        if self.storage.counts()["ksr_count"] == 0 and DEFAULT_KSR_PATH and DEFAULT_KSR_PATH.exists():
            self.import_ksr_from_path(DEFAULT_KSR_PATH)

    def import_ksr_from_path(self, path: str | Path, sheet_name: str = DEFAULT_KSR_SHEET) -> dict[str, object]:
        catalog = load_ksr_catalog(path, sheet=sheet_name)
        count = self.storage.replace_ksr_items(catalog.items, str(path))
        return {"imported": count, "sheet": catalog.sheet_name, "path": str(path)}

    def import_ksr_from_upload(self, filename: str, content: bytes, sheet_name: str = DEFAULT_KSR_SHEET) -> dict[str, object]:
        path = self._save_upload("ksr", filename, content)
        return self.import_ksr_from_path(path, sheet_name=sheet_name)

    def import_purchase_from_path(self, path: str | Path, sheet_name: str | None = None) -> dict[str, object]:
        rows = load_table_rows(path, sheet_name=sheet_name)
        purchases = [self._table_row_to_purchase(row) for row in rows.records]
        count = self.storage.replace_purchase_rows(purchases, str(path))
        return {"imported": count, "path": str(path), "skipped_rows": rows.skipped_rows}

    def import_purchase_from_upload(self, filename: str, content: bytes, sheet_name: str | None = None) -> dict[str, object]:
        path = self._save_upload("purchase", filename, content)
        return self.import_purchase_from_path(path, sheet_name=sheet_name)

    def run_matching(self, top_n: int = 5) -> dict[str, object]:
        ws_id = self.workspace_id
        if _matching_progress.get(ws_id, {}).get("done") is False:
            return {"started": False, "error": "Сопоставление уже выполняется"}
        _matching_progress[ws_id] = {"done": False, "error": None, "processed": 0, "total": 0}
        t = threading.Thread(target=_run_matching_background, args=(ws_id, top_n), daemon=True)
        t.start()
        return {"started": True}

    def run_matching_sync(self, top_n: int = 5) -> dict[str, object]:
        """Synchronous matching — used by tests and CLI."""
        with _match_lock:
            return self._run_matching_locked(top_n)

    def _run_matching_locked(self, top_n: int = 5) -> dict[str, object]:
        self.storage.clear_matches()

        ksr_path = self.storage.ksr_path
        purchase_path = self.storage.purchase_path
        ksr_rows = self.storage._read_json(ksr_path, [])
        purchase_rows = self.storage.fetch_purchase_rows()

        if not ksr_rows:
            exists = ksr_path.exists()
            size = ksr_path.stat().st_size if exists else 0
            return {
                "processed": 0,
                "error": f"Нет данных КСР (файл: {ksr_path}, exists={exists}, size={size}). Загрузите файл через вкладку «Загрузка материалов».",
                **self.storage.counts(),
            }
        if not purchase_rows:
            exists = purchase_path.exists()
            size = purchase_path.stat().st_size if exists else 0
            return {
                "processed": 0,
                "error": f"Нет данных закупок (файл: {purchase_path}, exists={exists}, size={size}). Загрузите файл через вкладку «Загрузка материалов».",
                **self.storage.counts(),
            }

        purchase_index = {row["id"]: row for row in purchase_rows}
        purchase_material_records = [self._purchase_row_to_material(row) for row in purchase_rows]
        purchase_matcher = MaterialMatcher(purchase_material_records)
        ranker = self._load_workspace_ranker()

        all_matches: list[dict[str, object]] = []
        next_id = 1
        processed = 0
        SAVE_INTERVAL = 1000
        last_save = 0
        for ksr_row in ksr_rows:
            processed += 1
            ksr_item = self._db_ksr_to_model(ksr_row)
            ksr_class = classify_ksr_item(ksr_item)

            candidate_entries: list[dict[str, object]] = []
            selected_purchase_ids: list[int] = []
            score = None
            confidence = None
            reasons: list[str] = []
            status = "специфика" if ksr_class == "специфика" else "review"

            ksr_material = self._ksr_to_material(ksr_item)
            result = purchase_matcher.match(ksr_material, top_n=top_n)
            adjusted = self._apply_decisions(ksr_item.ksr_code, result.candidates, purchase_index)
            adjusted = self._rerank_candidates(ksr_item, adjusted, ranker)

            for rank, candidate in enumerate(adjusted, start=1):
                purchase_row = self._find_purchase_row_by_source_id(candidate.purchase.source_id, purchase_rows)
                if purchase_row is None:
                    continue
                candidate_entries.append(
                    {
                        "purchase_row_id": int(purchase_row["id"]),
                        "score": candidate.score,
                        "confidence": candidate.confidence,
                        "reasons_json": json.dumps(list(candidate.reasons), ensure_ascii=False),
                        "rank_index": rank,
                    }
                )

            selected_purchase_ids = self._resolve_selected_purchase_ids(ksr_item.ksr_code, adjusted, purchase_rows)
            if selected_purchase_ids:
                primary_id = selected_purchase_ids[0]
                primary = next(
                    (candidate for candidate in adjusted if self._candidate_purchase_id(candidate, purchase_rows) == primary_id),
                    None,
                )
                if primary:
                    score = primary.score
                    confidence = primary.confidence
                    reasons = list(primary.reasons)
                    status = "review"

            all_matches.append(
                {
                    "id": next_id,
                    "ksr_code": ksr_item.ksr_code,
                    "ksr_class": ksr_class,
                    "selected_purchase_ids": selected_purchase_ids,
                    "score": score,
                    "confidence": confidence,
                    "status": status,
                    "review_comment": "",
                    "reasons_json": json.dumps(reasons, ensure_ascii=False),
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                    "candidates": candidate_entries,
                }
            )
            next_id += 1

            if processed - last_save >= SAVE_INTERVAL:
                self.storage.bulk_save_matches(list(all_matches))
                last_save = processed
                _matching_progress[self.workspace_id] = {"done": False, "error": None, "processed": processed, "total": len(ksr_rows), "purchases": len(purchase_rows)}

        self.storage.bulk_save_matches(all_matches)
        _matching_progress[self.workspace_id] = {"done": True, "error": None, "processed": processed, "total": len(ksr_rows)}
        return {"processed": processed, **self.storage.counts()}

    def list_results(self, status: str | None = None, confidence: str | None = None, offset: int = 0, limit: int = 0) -> list[dict[str, object]]:
        rows = self.storage.fetch_match_views(status=status, confidence=confidence)
        if not rows:
            return []
        if offset > 0 or limit > 0:
            end = offset + limit if limit > 0 else None
            rows = rows[offset:end]
        result: list[dict[str, object]] = []
        for row in rows:
            try:
                result.append({k: row[k] for k in row if k not in ("quantity_guidance", "quantity_summary")})
            except Exception as exc:
                print(f"[WARN] Skipping result row {row.get('match_id', '?')}: {exc}")
        return result

    def get_match_detail(self, match_id: int) -> dict[str, object] | None:
        rows = self.storage.fetch_match_views()
        for row in rows:
            if row.get("match_id") == match_id:
                return self._attach_quantity_summary(row)
        return None

    def list_decisions(self, offset: int = 0, limit: int = 0) -> list[dict[str, object]]:
        rows = self.storage.fetch_decision_views()
        if offset > 0 or limit > 0:
            end = offset + limit if limit > 0 else None
            rows = rows[offset:end]
        return rows

    def build_unified_corpus(self) -> dict[str, object]:
        ksr_rows = self.storage._read_json(self.storage.ksr_path, [])[:2000]
        purchase_rows = [self._purchase_row_to_material(row) for row in self.storage.fetch_purchase_rows()]
        corpus = build_corpus(ksr_records=ksr_rows, purchase_records=purchase_rows)
        return {
            "entry_count": len(corpus.entries),
            "source_counts": {s: len(indices) for s, indices in corpus.source_index.items()},
            "category_counts": {c: len(indices) for c, indices in corpus.category_index.items()},
        }

    def export_corpus(self, target: str | None = None) -> Path:
        ksr_rows = self.storage._read_json(self.storage.ksr_path, [])
        purchase_rows = [self._purchase_row_to_material(row) for row in self.storage.fetch_purchase_rows()]
        corpus = build_corpus(ksr_records=ksr_rows, purchase_records=purchase_rows)
        export_path = Path(target or self.storage.state_dir / "corpus_export.json")
        return corpus_to_json(corpus, export_path)

    def list_purchase_rows(self) -> list[dict[str, object]]:
        return [
            {
                "id": row["id"],
                "source_id": row["source_id"],
                "raw_name": row["raw_name"],
                "unit": row["unit"],
                "quantity": row.get("quantity"),
                "price": row.get("price"),
                "signature": row.get("signature"),
            }
            for row in self.storage.fetch_purchase_rows()
        ]

    def suggest_replacement_purchases(
        self,
        ksr_code: str,
        search: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, object]]:
        ksr_row = self.storage.get_ksr_item_by_code(ksr_code)
        if ksr_row is None:
            return []
        ksr_item = self._db_ksr_to_model(ksr_row)
        purchase_rows = self.storage.fetch_purchase_rows()
        purchase_material_records = [self._purchase_row_to_material(row) for row in purchase_rows]
        matcher = MaterialMatcher(purchase_material_records)
        ranker = self._load_workspace_ranker()
        candidates = matcher.match(self._ksr_to_material(ksr_item), top_n=max(limit * 3, limit)).candidates
        candidates = self._rerank_candidates(ksr_item, candidates, ranker)

        needle = normalize_text(search or "") if search else ""
        suggested: list[dict[str, object]] = []
        for candidate in candidates:
            purchase_row = self._find_purchase_row_by_source_id(candidate.purchase.source_id, purchase_rows)
            if purchase_row is None:
                continue
            haystack = normalize_text(f"{purchase_row['raw_name']} {purchase_row['source_id']} {purchase_row['unit'] or ''}")
            if needle and needle not in haystack:
                continue
            suggested.append(
                {
                    "id": purchase_row["id"],
                    "source_id": purchase_row["source_id"],
                    "raw_name": purchase_row["raw_name"],
                    "unit": purchase_row["unit"],
                    "quantity": purchase_row.get("quantity"),
                    "price": purchase_row.get("price"),
                    "signature": purchase_row.get("signature"),
                    "score": candidate.score,
                    "confidence": candidate.confidence,
                    "reasons": list(candidate.reasons),
                }
            )
            if len(suggested) >= limit:
                break
        return suggested

    def delete_decision(self, ksr_code: str, purchase_signature: str) -> dict[str, object]:
        removed = self.storage.delete_decision(ksr_code, purchase_signature)
        if not removed:
            raise KeyError(f"Decision {ksr_code}::{purchase_signature} not found")
        return {"deleted": True, "ksr_code": ksr_code, "purchase_signature": purchase_signature}

    def replace_decision(
        self,
        ksr_code: str,
        old_purchase_signature: str,
        new_purchase_id: int,
        decision: str | None = None,
        comment: str = "",
    ) -> dict[str, object]:
        purchase = self.storage.get_purchase_row(new_purchase_id)
        if purchase is None:
            raise KeyError(f"Purchase {new_purchase_id} not found")
        current = next(
            (
                row
                for row in self.storage.fetch_decisions(ksr_code)
                if row["purchase_signature"] == old_purchase_signature
            ),
            None,
        )
        if current is None:
            raise KeyError(f"Decision {ksr_code}::{old_purchase_signature} not found")
        new_signature = purchase["signature"] or self._purchase_signature(purchase["raw_name"], purchase["unit"])
        updated = self.storage.replace_decision(
            ksr_code=ksr_code,
            old_purchase_signature=old_purchase_signature,
            new_purchase_signature=new_signature,
            decision=decision or current["decision"],
            comment=comment or current.get("comment", ""),
        )
        if not updated:
            raise KeyError(f"Decision {ksr_code}::{old_purchase_signature} not found")
        return {
            "replaced": True,
            "ksr_code": ksr_code,
            "old_purchase_signature": old_purchase_signature,
            "new_purchase_signature": new_signature,
            "purchase_id": purchase["id"],
        }

    def list_training_queue(
        self,
        status: str = "review",
        confidence: str | None = None,
        search: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[dict[str, object]]:
        rows = self.list_results(status=status if status else None, confidence=confidence if confidence else None)
        queue = [row for row in rows if row["ksr_item"] and row["purchase_candidates"]]
        if search:
            needle = normalize_text(search)
            queue = [
                row
                for row in queue
                if needle in normalize_text(row["ksr_item"]["name_raw"])
                or needle in normalize_text(row["ksr_item"]["ksr_code"])
                or any(
                    needle in normalize_text(candidate["raw_name"])
                    for candidate in (row.get("selected_candidates") or [])
                )
                or (row["selected_candidate"] and needle in normalize_text(row["selected_candidate"]["raw_name"]))
            ]
        queue.sort(key=lambda item: ((item["confidence"] or "zzz"), item["score"] or 0))
        sliced = queue[:limit] if limit else queue
        return sliced[offset:]

    def training_metrics(self) -> dict[str, object]:
        rows = [row for row in self.list_results() if row["ksr_item"] and row["purchase_candidates"]]
        total = len(rows)
        confirmed = len([row for row in rows if row["status"] == "confirmed"])
        rejected = len([row for row in rows if row["status"] == "rejected"])
        review = len([row for row in rows if row["status"] == "review"])
        labeled = confirmed + rejected
        confirmed_top1_hits = 0
        confirmed_with_candidate = 0
        for row in rows:
            if row["status"] != "confirmed":
                continue
            selected_candidate = row.get("selected_candidate")
            top_candidate = row["purchase_candidates"][0] if row["purchase_candidates"] else None
            if not selected_candidate or not top_candidate:
                continue
            confirmed_with_candidate += 1
            if int(selected_candidate["purchase_id"]) == int(top_candidate["purchase_id"]):
                confirmed_top1_hits += 1
        return {
            "total_reviewable": total,
            "review_count": review,
            "confirmed_count": confirmed,
            "rejected_count": rejected,
            "labeled_count": labeled,
            "labeled_rate": round((labeled / total), 4) if total else 0.0,
            "review_rate": round((review / total), 4) if total else 0.0,
            "confirmation_rate": round((confirmed / labeled), 4) if labeled else 0.0,
            "rejection_rate": round((rejected / labeled), 4) if labeled else 0.0,
            "confirmed_top1_hits": confirmed_top1_hits,
            "confirmed_top1_total": confirmed_with_candidate,
            "confirmed_top1_precision": round((confirmed_top1_hits / confirmed_with_candidate), 4) if confirmed_with_candidate else 0.0,
        }

    def export_training_dataset(self) -> dict[str, object]:
        labeled_matches = [row for row in self.list_results() if row["status"] in {"confirmed", "rejected"} and row["ksr_item"]]
        rows: list[dict[str, object]] = []
        pair_groups = 0
        for item in labeled_matches:
            selected_candidates = list(item.get("selected_candidates") or [])
            if not selected_candidates and item.get("selected_candidate"):
                selected_candidates = [item["selected_candidate"]]
            if not selected_candidates:
                continue
            pair_groups += 1
            selected_signatures = {
                self._purchase_signature(selected["raw_name"], selected["unit"])
                for selected in selected_candidates
            }
            ksr_item = item["ksr_item"]
            base = {
                "match_id": item["match_id"],
                "group_id": f"{ksr_item['ksr_code']}::{item['match_id']}",
                "ksr_code": ksr_item["ksr_code"],
                "ksr_name": ksr_item["name_raw"],
                "ksr_unit": ksr_item["unit"] or "",
                "selected_purchase_ids": " | ".join(str(selected["purchase_id"]) for selected in selected_candidates),
                "selected_purchase_names": " | ".join(selected["raw_name"] for selected in selected_candidates),
                "selected_purchase_units": " | ".join(selected["unit"] or "" for selected in selected_candidates),
                "decision": item["status"],
                "comment": item["review_comment"] or "",
            }

            if item["status"] == "confirmed":
                for candidate in item["purchase_candidates"]:
                    candidate_signature = self._purchase_signature(candidate["raw_name"], candidate["unit"])
                    dataset_split = group_split(base["group_id"])
                    rows.append(
                        {
                            **base,
                            "dataset_split": dataset_split,
                            "label": 1 if candidate_signature in selected_signatures else 0,
                            "relation": "positive" if candidate_signature in selected_signatures else "negative",
                            "purchase_id": candidate["purchase_id"],
                            "purchase_source_id": candidate["source_id"],
                            "purchase_name": candidate["raw_name"],
                            "purchase_unit": candidate["unit"] or "",
                            "purchase_signature": candidate["signature"],
                            "score": candidate["score"],
                            "confidence": candidate["confidence"],
                            "reasons": " | ".join(candidate["reasons"]),
                            "created_at": datetime.now().isoformat(timespec="seconds"),
                        }
                    )
            else:
                dataset_split = group_split(base["group_id"])
                rows.append(
                    {
                        **base,
                        "dataset_split": dataset_split,
                        "label": 0,
                        "relation": "negative",
                        "purchase_id": selected_candidates[0]["purchase_id"],
                        "purchase_source_id": selected_candidates[0]["source_id"],
                        "purchase_name": selected_candidates[0]["raw_name"],
                        "purchase_unit": selected_candidates[0]["unit"] or "",
                        "purchase_signature": next(iter(selected_signatures)),
                        "score": item["score"] or "",
                        "confidence": item["confidence"] or "",
                        "reasons": " | ".join(item["reasons"]),
                        "created_at": datetime.now().isoformat(timespec="seconds"),
                    }
                )

        export_dir = self.storage.state_dir / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        csv_path = export_dir / f"training_dataset_{timestamp}.csv"
        json_path = export_dir / f"training_dataset_{timestamp}.json"
        manifest_path = export_dir / f"training_dataset_{timestamp}.manifest.json"

        with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=[
                    "group_id",
                    "match_id",
                    "dataset_split",
                    "label",
                    "relation",
                    "decision",
                    "ksr_code",
                    "ksr_name",
                    "ksr_unit",
                    "selected_purchase_ids",
                    "selected_purchase_names",
                    "selected_purchase_units",
                    "purchase_id",
                    "purchase_source_id",
                    "purchase_name",
                    "purchase_unit",
                    "purchase_signature",
                    "score",
                    "confidence",
                    "reasons",
                    "comment",
                    "created_at",
                ],
                delimiter=";",
            )
            writer.writeheader()
            writer.writerows(rows)

        json_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        export_record = self.storage.track_export(
            export_kind="pairwise_training_dataset",
            row_count=len(rows),
            csv_path=str(csv_path),
            json_path=str(json_path),
            manifest_path=str(manifest_path),
        )
        manifest = {
            "export": export_record,
            "summary": {
                "row_count": len(rows),
                "pair_groups": pair_groups,
                "confirmed_matches": len([item for item in labeled_matches if item["status"] == "confirmed"]),
                "rejected_matches": len([item for item in labeled_matches if item["status"] == "rejected"]),
                "positive_rows": len([row for row in rows if row["label"] == 1]),
                "negative_rows": len([row for row in rows if row["label"] == 0]),
                "train_rows": len([row for row in rows if row["dataset_split"] == "train"]),
                "test_rows": len([row for row in rows if row["dataset_split"] == "test"]),
                "train_groups": len({row["group_id"] for row in rows if row["dataset_split"] == "train"}),
                "test_groups": len({row["group_id"] for row in rows if row["dataset_split"] == "test"}),
            },
            "evaluation": self._summarize_export_dataset(rows),
        }
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        return {
            "exported": len(rows),
            "version": export_record["version"],
            "csv_path": str(csv_path),
            "json_path": str(json_path),
            "manifest_path": str(manifest_path),
            "pair_groups": pair_groups,
            "evaluation": manifest["evaluation"],
        }

    def train_ranker(self) -> dict[str, object]:
        latest_export = next((item for item in self.storage.list_exports() if item.get("export_kind") == "pairwise_training_dataset"), None)
        if latest_export is None:
            exported = self.export_training_dataset()
            dataset_path = Path(exported["json_path"])
        else:
            dataset_path = Path(latest_export["json_path"])
        if not dataset_path.exists():
            raise FileNotFoundError(f"Training dataset not found: {dataset_path}")

        rows = json.loads(dataset_path.read_text(encoding="utf-8"))
        examples = build_examples(rows)
        if not examples:
            raise ValueError("No labeled examples available for ranker training.")

        train_examples, test_examples = split_examples(examples)
        fit_examples = train_examples or examples
        model = train_baseline_ranker(fit_examples)
        train_metrics = evaluate_ranker(model, fit_examples)
        test_metrics = evaluate_ranker(model, test_examples or fit_examples)

        ranker_dir = self.storage.state_dir / "ranker"
        ranker_dir.mkdir(parents=True, exist_ok=True)
        model_path = ranker_dir / "baseline_ranker.json"
        report_path = ranker_dir / "baseline_ranker_report.json"
        save_ranker(model, model_path)
        report_path.write_text(
            json.dumps(
                {
                    "model": model.to_dict(),
                    "dataset_path": str(dataset_path),
                    "train_count": len(fit_examples),
                    "test_count": len(test_examples),
                    "train_metrics": train_metrics,
                    "test_metrics": test_metrics,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        self.storage.set_meta("ranker_path", str(model_path))
        self.storage.set_meta("ranker_trained_at", datetime.now().isoformat(timespec="seconds"))
        return {
            "trained": True,
            "model_path": str(model_path),
            "report_path": str(report_path),
            "mode": model.mode,
            "train_count": len(fit_examples),
            "test_count": len(test_examples),
            "train_metrics": train_metrics,
            "test_metrics": test_metrics,
        }

    def update_match_status(self, match_id: int, status: str, comment: str = "", force: bool = False) -> dict[str, object]:
        results = self.list_results()
        target = next((item for item in results if item["match_id"] == match_id), None)
        if target is None:
            raise KeyError(f"Match {match_id} not found")

        if status == "confirmed" and not force:
            quantity_summary = target.get("quantity_summary") or {}
            quantity_status = quantity_summary.get("status")
            if quantity_status in {"overflow", "incompatible_unit"}:
                raise ConfirmationRequiredError(
                    code="confirmation_required",
                    message="Подтверждение требует явного согласия из-за проблемного количественного статуса.",
                    details={
                        "match_id": match_id,
                        "quantity_status": quantity_status,
                        "quantity_summary": quantity_summary,
                    },
                )

        self.storage.update_match_status(match_id, status, comment)
        if target["ksr_item"]:
            selected_candidates = list(target.get("selected_candidates") or [])
            if not selected_candidates and target.get("selected_candidate"):
                selected_candidates = [target["selected_candidate"]]
            for selected_candidate in selected_candidates:
                purchase_signature = self._purchase_signature(
                    selected_candidate["raw_name"],
                    selected_candidate["unit"],
                )
                self.storage.upsert_decision(
                    MatchDecision(
                        ksr_code=target["ksr_item"]["ksr_code"],
                        purchase_signature=purchase_signature,
                        decision=status,
                        comment=comment,
                    )
                )
        return {"match_id": match_id, "status": status, "comment": comment, "forced": force}

    def select_match_candidate(self, match_id: int, purchase_id: int, selected: bool = True) -> dict[str, object]:
        selected_candidate = self.storage.select_match_candidate(match_id, purchase_id, selected=selected)
        if selected_candidate is None:
            raise KeyError(f"Candidate {purchase_id} for match {match_id} not found")
        refreshed = next((item for item in self.list_results() if item["match_id"] == match_id), None)
        return {
            "match_id": match_id,
            "purchase_id": purchase_id,
            "selected": selected,
            "score": selected_candidate["score"],
            "confidence": selected_candidate["confidence"],
            "selected_purchase_ids": [item["purchase_id"] for item in (refreshed or {}).get("selected_candidates", [])],
        }

    def apply_quantity_guidance(self, match_id: int, mode: str = "add") -> dict[str, object]:
        if mode not in {"add", "replace"}:
            raise ValueError("Guidance mode must be 'add' or 'replace'")
        target = next((item for item in self.list_results() if item["match_id"] == match_id), None)
        if target is None:
            raise KeyError(f"Match {match_id} not found")
        guidance = target.get("quantity_guidance")
        if not guidance:
            raise ValueError("Quantity guidance is not available for this match")

        guidance_ids = [int(item) for item in guidance.get("candidate_ids") or []]
        selected_ids = [int(item["purchase_id"]) for item in target.get("selected_candidates") or []]
        selected_id_set = set(selected_ids)
        guidance_id_set = set(guidance_ids)
        missing_ids = [item for item in guidance_ids if item not in selected_id_set]
        removable_ids = [item for item in selected_ids if item not in guidance_id_set]

        if mode == "replace":
            for purchase_id in removable_ids:
                self.select_match_candidate(match_id, purchase_id, selected=False)
        for purchase_id in missing_ids:
            self.select_match_candidate(match_id, purchase_id, selected=True)

        refreshed = next((item for item in self.list_results() if item["match_id"] == match_id), None)
        return {
            "match_id": match_id,
            "mode": mode,
            "added_purchase_ids": missing_ids,
            "removed_purchase_ids": removable_ids if mode == "replace" else [],
            "selected_purchase_ids": [item["purchase_id"] for item in (refreshed or {}).get("selected_candidates", [])],
            "quantity_summary": (refreshed or {}).get("quantity_summary"),
        }

    def apply_clean_quantity_guidance_batch(
        self,
        mode: str = "add",
        status: str = "review",
        confidence: str | None = None,
        search: str | None = None,
        limit: int = 200,
    ) -> dict[str, object]:
        preview = self.preview_clean_quantity_guidance_batch(
            mode=mode,
            status=status,
            confidence=confidence,
            search=search,
            limit=limit,
        )
        queue = preview["queue"]
        eligible = preview["eligible"]
        confirmable_key = "confirmable_replace" if mode == "replace" else "confirmable_add"

        applied: list[dict[str, object]] = []
        skipped: list[dict[str, object]] = []
        for item in queue:
            guidance = item.get("quantity_guidance") or {}
            if not guidance:
                skipped.append({"match_id": item["match_id"], "reason": "guidance_unavailable"})
                continue
            if not guidance.get(confirmable_key):
                skipped.append({"match_id": item["match_id"], "reason": "guidance_not_confirmable"})
                continue

            applied_result = self.apply_quantity_guidance(int(item["match_id"]), mode=mode)
            confirmed = self.update_match_status(
                int(item["match_id"]),
                "confirmed",
                f"Подтверждено по clean quantity guidance ({mode} batch)",
            )
            applied.append(
                {
                    "match_id": item["match_id"],
                    "mode": mode,
                    "selected_purchase_ids": applied_result["selected_purchase_ids"],
                    "quantity_summary": applied_result["quantity_summary"],
                    "status": confirmed["status"],
                }
            )

        return {
            "mode": mode,
            "queue_size": len(queue),
            "eligible_count": len(eligible),
            "applied_count": len(applied),
            "skipped_count": len(skipped),
            "applied": applied,
            "skipped": skipped,
        }

    def preview_clean_quantity_guidance_batch(
        self,
        mode: str = "add",
        status: str = "review",
        confidence: str | None = None,
        search: str | None = None,
        limit: int = 200,
    ) -> dict[str, object]:
        if mode not in {"add", "replace"}:
            raise ValueError("Guidance mode must be 'add' or 'replace'")

        queue = self.list_training_queue(status=status, confidence=confidence, search=search, limit=limit)
        confirmable_key = "confirmable_replace" if mode == "replace" else "confirmable_add"
        eligible: list[dict[str, object]] = []
        skipped: list[dict[str, object]] = []
        for item in queue:
            guidance = item.get("quantity_guidance") or {}
            if not guidance:
                skipped.append({"match_id": item["match_id"], "reason": "guidance_unavailable"})
                continue
            if not guidance.get(confirmable_key):
                skipped.append({"match_id": item["match_id"], "reason": "guidance_not_confirmable"})
                continue
            projection = guidance.get("replace_projection") if mode == "replace" else guidance.get("add_projection")
            eligible.append(
                {
                    "match_id": item["match_id"],
                    "ksr_code": item["ksr_item"]["ksr_code"] if item.get("ksr_item") else None,
                    "ksr_name": item["ksr_item"]["name_raw"] if item.get("ksr_item") else None,
                    "candidate_names": guidance.get("candidate_names") or [],
                    "candidate_ids": guidance.get("candidate_ids") or [],
                    "projection": projection,
                }
            )

        return {
            "mode": mode,
            "queue_size": len(queue),
            "eligible_count": len(eligible),
            "skipped_count": len(skipped),
            "eligible": eligible,
            "skipped": skipped,
            "queue": queue,
        }

    def state(self) -> dict[str, object]:
        counts = self.storage.counts()
        counts["default_ksr_path"] = str(DEFAULT_KSR_PATH) if DEFAULT_KSR_PATH else ""
        counts["workspace"] = self.registry.get(self.workspace_id)
        counts["library"] = self.storage.list_library()
        counts["decision_count"] = len(self.storage.fetch_decision_views())
        exports = self.storage.list_exports()
        counts["export_count"] = len(exports)
        counts["exports"] = exports[:5]
        counts["latest_export"] = exports[0] if exports else None
        counts["latest_export_evaluation"] = self._load_latest_export_evaluation(exports[0]) if exports else None
        counts["ranker_path"] = self.storage.get_meta("ranker_path")
        counts["ranker_trained_at"] = self.storage.get_meta("ranker_trained_at")
        counts["latest_ranker_report"] = self._load_latest_ranker_report()
        counts["matching_progress"] = _matching_progress.get(self.workspace_id)
        return counts

    def _save_upload(self, prefix: str, filename: str, content: bytes) -> Path:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_name = Path(filename).name or f"{prefix}.bin"
        target = self.storage.uploads_dir / f"{prefix}_{timestamp}_{safe_name}"
        target.write_bytes(content)
        return target

    def _table_row_to_purchase(self, row: MaterialRecord) -> PurchaseRecord:
        quantity = row.metadata.get("quantity")
        price = row.metadata.get("price")
        normalized_name = normalize_text(row.raw_name)
        return PurchaseRecord(
            source_id=row.source_id,
            raw_name=row.raw_name,
            unit=row.unit,
            quantity=quantity,
            price=price,
            normalized_name=normalized_name,
            metadata={**row.metadata, "signature": self._purchase_signature(row.raw_name, row.unit)},
        )

    def _apply_decisions(self, ksr_code: str, candidates: tuple[MatchCandidate, ...], purchase_index: dict[int, object]) -> tuple[MatchCandidate, ...]:
        decisions = {row["purchase_signature"]: row["decision"] for row in self.storage.fetch_decisions(ksr_code)}
        if not decisions:
            return candidates

        boosted: list[MatchCandidate] = []
        filtered: list[MatchCandidate] = []
        for candidate in candidates:
            signature = self._purchase_signature(candidate.purchase.raw_name, candidate.purchase.unit)
            decision = decisions.get(signature)
            if decision == "rejected":
                continue
            if decision == "confirmed":
                boosted.append(
                    MatchCandidate(
                        purchase=candidate.purchase,
                        score=1.0,
                        confidence="high",
                        reasons=("confirmed by previous review",) + candidate.reasons,
                    )
                )
            else:
                filtered.append(candidate)
        if boosted:
            boosted.extend(filtered)
            return tuple(boosted)
        return tuple(filtered)

    def _purchase_signature(self, raw_name: str, unit: str | None) -> str:
        return f"{normalize_text(raw_name)}::{(unit or '').strip().lower()}"

    def _load_workspace_ranker(self):
        ranker_path = self.storage.get_meta("ranker_path")
        if not ranker_path:
            return None
        path = Path(ranker_path)
        if not path.exists():
            return None
        return load_ranker(path)

    def _rerank_candidates(self, ksr_item: KsrItem, candidates: tuple[MatchCandidate, ...], ranker) -> tuple[MatchCandidate, ...]:
        if ranker is None or not candidates:
            return candidates

        estimate = enrich_record(self._ksr_to_material(ksr_item))
        reranked: list[tuple[float, MatchCandidate]] = []
        for candidate in candidates:
            features = extract_pair_features(estimate, candidate.purchase)
            ranker_raw = ranker.score_features(features)
            ranker_signal = 1.0 / (1.0 + math.exp(-ranker_raw))
            blended_score = round(min(1.0, candidate.score * 0.65 + ranker_signal * 0.35), 3)
            reranked_candidate = MatchCandidate(
                purchase=candidate.purchase,
                score=blended_score,
                confidence=candidate.confidence if candidate.score >= 1.0 else self._confidence_label(blended_score),
                reasons=candidate.reasons + (f"ranker rerank: {round(ranker_signal, 3)}",),
            )
            confirmed_priority = 1 if any("confirmed by previous review" in reason for reason in candidate.reasons) else 0
            reranked.append((confirmed_priority * 10 + blended_score, reranked_candidate))

        reranked.sort(key=lambda item: item[0], reverse=True)
        return tuple(candidate for _score, candidate in reranked)

    def _resolve_selected_purchase_ids(
        self,
        ksr_code: str,
        candidates: tuple[MatchCandidate, ...],
        purchase_rows,
    ) -> list[int]:
        decisions = {row["purchase_signature"]: row["decision"] for row in self.storage.fetch_decisions(ksr_code)}
        confirmed_ids: list[int] = []
        for candidate in candidates:
            signature = self._purchase_signature(candidate.purchase.raw_name, candidate.purchase.unit)
            if decisions.get(signature) != "confirmed":
                continue
            purchase_id = self._candidate_purchase_id(candidate, purchase_rows)
            if purchase_id is not None:
                confirmed_ids.append(purchase_id)
        if confirmed_ids:
            return confirmed_ids
        primary_id = self._candidate_purchase_id(candidates[0], purchase_rows) if candidates else None
        return [primary_id] if primary_id is not None else []

    def _attach_quantity_summary(self, row: dict[str, object]) -> dict[str, object]:
        purchase_rows = self._selected_purchase_rows(row)
        ksr_unit = row["ksr_item"]["unit"] if row.get("ksr_item") else None
        row["quantity_summary"] = summarize_coverage(None, ksr_unit, purchase_rows)
        selected_ids = {int(item["id"]) for item in purchase_rows}
        projected_candidates: list[dict[str, object]] = []
        for candidate in row.get("purchase_candidates", []):
            candidate_row = self.storage.get_purchase_row(int(candidate["purchase_id"]))
            if candidate_row is None:
                projected_candidates.append(candidate)
                continue
            projection_rows = list(purchase_rows)
            if int(candidate_row["id"]) not in selected_ids:
                projection_rows.append(candidate_row)
            projected_candidates.append(
                {
                    **candidate,
                    "quantity_projection": summarize_coverage(None, ksr_unit, projection_rows),
                }
            )
        row["purchase_candidates"] = projected_candidates
        row["quantity_guidance"] = self._build_quantity_guidance(row, purchase_rows, projected_candidates)
        return row

    def _selected_purchase_rows(self, row: dict[str, object]) -> list[dict[str, object]]:
        purchase_rows = []
        for candidate in row.get("selected_candidates", []):
            purchase_row = self.storage.get_purchase_row(int(candidate["purchase_id"]))
            if purchase_row is not None:
                purchase_rows.append(purchase_row)
        return purchase_rows

    def _build_quantity_guidance(
        self,
        row: dict[str, object],
        selected_rows: list[dict[str, object]],
        projected_candidates: list[dict[str, object]],
    ) -> dict[str, object] | None:
        selected_ids = {int(item["id"]) for item in selected_rows}
        candidate_rows: list[tuple[dict[str, object], dict[str, object]]] = []
        for candidate in projected_candidates:
            purchase_id = int(candidate["purchase_id"])
            if purchase_id in selected_ids:
                continue
            purchase_row = self.storage.get_purchase_row(purchase_id)
            if purchase_row is not None:
                candidate_rows.append((candidate, purchase_row))
        if not candidate_rows:
            return None

        limited_candidates = candidate_rows[: min(8, len(candidate_rows))]
        beam: list[tuple[tuple[int, ...], tuple[dict[str, object], ...], dict[str, object]]] = []
        best_key = None
        best_guidance = None

        ksr_unit = row["ksr_item"]["unit"] if row.get("ksr_item") else None
        for index, (candidate, purchase_row) in enumerate(limited_candidates):
            next_beam = list(beam)
            seed_indices = (index,)
            seed_rows = tuple([purchase_row])
            seed_projection = summarize_coverage(
                None,
                ksr_unit,
                list(selected_rows) + list(seed_rows),
            )
            if self._is_guidance_projection_usable(seed_projection):
                next_beam.append((seed_indices, seed_rows, seed_projection))

            for indices, rows_tuple, _projection in beam:
                combined_indices = indices + (index,)
                combined_rows = rows_tuple + (purchase_row,)
                combined_projection = summarize_coverage(
                    None,
                    ksr_unit,
                    list(selected_rows) + list(combined_rows),
                )
                if self._is_guidance_projection_usable(combined_projection):
                    next_beam.append((combined_indices, combined_rows, combined_projection))

            deduped: dict[tuple[int, ...], tuple[tuple[int, ...], tuple[dict[str, object], ...], dict[str, object]]] = {}
            for item in next_beam:
                deduped[item[0]] = item
            ranked = sorted(
                deduped.values(),
                key=lambda item: self._quantity_guidance_key(item[2], len(item[0])),
                reverse=True,
            )
            beam = ranked[:32]

            for indices, _rows_tuple, projection in beam:
                key = self._quantity_guidance_key(projection, len(indices))
                if best_key is None or key > best_key:
                    best_key = key
                    add_projection = projection
                    replace_projection = summarize_coverage(
                        None,
                        ksr_unit,
                        list(_rows_tuple),
                    )
                    best_guidance = {
                        "candidate_ids": [limited_candidates[item][0]["purchase_id"] for item in indices],
                        "candidate_names": [limited_candidates[item][0]["raw_name"] for item in indices],
                        "projection": add_projection,
                        "add_projection": add_projection,
                        "replace_projection": replace_projection,
                        "confirmable_add": self._is_clean_confirmation_projection(add_projection),
                        "confirmable_replace": self._is_clean_confirmation_projection(replace_projection),
                    }
        return best_guidance

    def _is_guidance_projection_usable(self, projection: dict[str, object]) -> bool:
        return str(projection.get("status")) not in {"unknown", "incompatible_unit"}

    def _quantity_guidance_key(self, projection: dict[str, object], candidate_count: int) -> tuple[int, float, int]:
        ratio = projection.get("coverage_ratio")
        return (
            self._quantity_status_rank(str(projection.get("status"))),
            -abs((ratio or 0.0) - 1.0),
            -candidate_count,
        )

    def _is_clean_confirmation_projection(self, projection: dict[str, object]) -> bool:
        return str(projection.get("status")) == "full"

    def _quantity_status_rank(self, status: str) -> int:
        ranks = {
            "full": 4,
            "overflow": 3,
            "partial": 2,
            "empty": 1,
            "unknown": 0,
            "incompatible_unit": -1,
        }
        return ranks.get(status, -1)

    def _candidate_purchase_id(self, candidate: MatchCandidate, purchase_rows) -> int | None:
        purchase_row = self._find_purchase_row_by_source_id(candidate.purchase.source_id, purchase_rows)
        return int(purchase_row["id"]) if purchase_row is not None else None

    def _confidence_label(self, score: float) -> str:
        if score >= 0.8:
            return "high"
        if score >= 0.55:
            return "medium"
        return "low"

    def _ksr_to_material(self, item: KsrItem) -> MaterialRecord:
        return MaterialRecord(source_id=item.ksr_code, raw_name=item.name_raw, unit=item.unit)

    def _purchase_row_to_material(self, row) -> MaterialRecord:
        metadata = json.loads(row["metadata_json"] or "{}")
        return MaterialRecord(source_id=row["source_id"], raw_name=row["raw_name"], unit=row["unit"], metadata=metadata)

    def _db_ksr_to_model(self, row) -> KsrItem:
        return KsrItem(
            ksr_code=row["ksr_code"],
            name_raw=row["name_raw"],
            name_normalized=row["name_normalized"],
            unit=row["unit"],
            book=row["book"],
            part=row["part"],
            section=row["section"],
            group=row.get("group"),
            source_version=row["source_version"],
        )

    def _find_purchase_row_by_source_id(self, source_id: str, rows) -> object | None:
        return next((row for row in rows if row["source_id"] == source_id), None)

    def _summarize_export_dataset(self, rows: list[dict[str, object]]) -> dict[str, object]:
        by_split: dict[str, dict[str, int]] = {}
        by_group: dict[str, set[str]] = {}
        for row in rows:
            split = str(row.get("dataset_split") or "train")
            label = int(row.get("label", 0))
            bucket = by_split.setdefault(
                split,
                {
                    "rows": 0,
                    "positive_rows": 0,
                    "negative_rows": 0,
                    "groups": 0,
                },
            )
            bucket["rows"] += 1
            bucket["positive_rows"] += 1 if label == 1 else 0
            bucket["negative_rows"] += 1 if label == 0 else 0
            by_group.setdefault(split, set()).add(str(row.get("group_id", "")))

        for split, groups in by_group.items():
            by_split.setdefault(split, {"rows": 0, "positive_rows": 0, "negative_rows": 0, "groups": 0})
            by_split[split]["groups"] = len(groups)

        train = by_split.get("train", {"rows": 0, "positive_rows": 0, "negative_rows": 0, "groups": 0})
        test = by_split.get("test", {"rows": 0, "positive_rows": 0, "negative_rows": 0, "groups": 0})
        return {
            "splits": by_split,
            "health_checks": {
                "has_train_split": train["rows"] > 0,
                "has_test_split": test["rows"] > 0,
                "train_has_positive": train["positive_rows"] > 0,
                "train_has_negative": train["negative_rows"] > 0,
                "test_has_positive": test["positive_rows"] > 0,
                "test_has_negative": test["negative_rows"] > 0,
                "group_split_non_empty": train["groups"] > 0 and test["groups"] > 0,
            },
        }

    def _load_latest_export_evaluation(self, export_record: dict[str, object] | None) -> dict[str, object] | None:
        if not export_record:
            return None
        manifest_path = export_record.get("manifest_path")
        if not manifest_path:
            return None
        path = Path(str(manifest_path))
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None
        evaluation = payload.get("evaluation")
        if not isinstance(evaluation, dict):
            return None
        return evaluation

    def _load_latest_ranker_report(self) -> dict[str, object] | None:
        ranker_path = self.storage.get_meta("ranker_path")
        if not ranker_path:
            return None
        model_path = Path(str(ranker_path))
        report_path = model_path.with_name("baseline_ranker_report.json")
        if not report_path.exists():
            return None
        try:
            payload = json.loads(report_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None
        return payload if isinstance(payload, dict) else None
