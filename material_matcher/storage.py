from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import uuid
from pathlib import Path
from typing import Iterable


# shared KSR cache across all AppStorage instances (avoids re-parsing 81K items per request)
_ksr_cache_lock = threading.Lock()
_ksr_cache_data: dict[str, tuple[list[dict[str, object]], dict[str, dict[str, object]], dict[str, list[int]]]] = {}

from .models import KsrItem, MatchDecision, PurchaseRecord
from .normalization import tokenize


APP_DIR = Path(__file__).resolve().parent.parent / "data" / "app_state"
DB_PATH = APP_DIR / "material_matcher.db"
WORKSPACES_REGISTRY = APP_DIR / "workspaces.json"


class WorkspaceRegistry:
    def __init__(self, registry_path: Path = WORKSPACES_REGISTRY) -> None:
        self.registry_path = Path(registry_path).resolve()
        self.registry_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.registry_path.exists():
            self.registry_path.write_text("[]", encoding="utf-8")

    def list_workspaces(self) -> list[dict[str, object]]:
        workspaces = self._read_json()
        return sorted(workspaces, key=lambda item: item.get("updated_at", ""), reverse=True)

    def create_workspace(self, name: str, owner_name: str, pin: str = "") -> dict[str, object]:
        slug = _slugify(name)
        workspace_id = f"{slug}-{uuid.uuid4().hex[:8]}"
        item = {
            "workspace_id": workspace_id,
            "name": name.strip(),
            "owner_name": owner_name.strip() or "Локальный пользователь",
            "pin_hash": _hash_pin(pin) if pin else "",
            "created_at": _now(),
            "updated_at": _now(),
        }
        payload = self._read_json()
        payload.append(item)
        self._write_json(payload)
        return item

    def authenticate(self, workspace_id: str, pin: str = "") -> dict[str, object] | None:
        payload = self._read_json()
        for item in payload:
            if item["workspace_id"] != workspace_id:
                continue
            if item.get("pin_hash") and item["pin_hash"] != _hash_pin(pin):
                return None
            item["updated_at"] = _now()
            self._write_json(payload)
            return item
        return None

    def get(self, workspace_id: str) -> dict[str, object] | None:
        payload = self._read_json()
        return next((item for item in payload if item["workspace_id"] == workspace_id), None)

    def delete_workspace(self, workspace_id: str) -> bool:
        payload = self._read_json()
        filtered = [item for item in payload if item["workspace_id"] != workspace_id]
        if len(filtered) == len(payload):
            return False
        self._write_json(filtered)
        workspace_dir = self.registry_path.parent / "workspaces" / workspace_id
        if workspace_dir.exists():
            try:
                shutil.rmtree(workspace_dir, onerror=_handle_remove_readonly)
            except PermissionError:
                pass
        return True

    def _read_json(self) -> list[dict[str, object]]:
        return json.loads(self.registry_path.read_text(encoding="utf-8"))

    def _write_json(self, payload: list[dict[str, object]]) -> None:
        self.registry_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


class AppStorage:
    def __init__(self, db_path: Path = DB_PATH, workspace_id: str = "default") -> None:
        base_path = Path(db_path).resolve().parent
        self.workspace_id = workspace_id
        self.state_dir = base_path / "workspaces" / workspace_id
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.uploads_dir = self.state_dir / "uploads"
        self.uploads_dir.mkdir(parents=True, exist_ok=True)

        self.meta_path = self.state_dir / "meta.json"
        self.ksr_path = self.state_dir / "ksr_items.json"
        self.purchase_path = self.state_dir / "purchase_rows.json"
        self.match_path = self.state_dir / "matches.json"
        self.decision_path = self.state_dir / "decisions.json"
        self.library_path = self.state_dir / "library.json"
        self.exports_path = self.state_dir / "exports.json"

        self._ksr_cache: list[dict[str, object]] | None = None
        self._ksr_by_code: dict[str, dict[str, object]] = {}
        self._ksr_token_index: dict[str, list[int]] = {}

        self._ensure_files()

    def _ensure_files(self) -> None:
        for path, default in (
            (self.meta_path, {}),
            (self.ksr_path, []),
            (self.purchase_path, []),
            (self.match_path, []),
            (self.decision_path, []),
            (self.library_path, []),
            (self.exports_path, []),
        ):
            if not path.exists():
                path.write_text(json.dumps(default, ensure_ascii=False, indent=2), encoding="utf-8")

    def set_meta(self, key: str, value: str) -> None:
        payload = self._read_json(self.meta_path, {})
        payload[key] = value
        self._write_json(self.meta_path, payload)

    def get_meta(self, key: str, default: str | None = None) -> str | None:
        payload = self._read_json(self.meta_path, {})
        return payload.get(key, default)

    def track_file(self, file_kind: str, source_path: str, imported_count: int, original_name: str | None = None) -> None:
        library = self._read_json(self.library_path, [])
        library.append(
            {
                "id": uuid.uuid4().hex[:10],
                "file_kind": file_kind,
                "source_path": source_path,
                "original_name": original_name or Path(source_path).name,
                "imported_count": imported_count,
                "created_at": _now(),
            }
        )
        self._write_json(self.library_path, library)

    def list_library(self) -> list[dict[str, object]]:
        library = self._read_json(self.library_path, [])
        return sorted(library, key=lambda item: item["created_at"], reverse=True)

    def track_export(self, export_kind: str, row_count: int, csv_path: str, json_path: str, manifest_path: str) -> dict[str, object]:
        exports = self._read_json(self.exports_path, [])
        version = (max((item.get("version", 0) for item in exports), default=0) + 1) if exports else 1
        item = {
            "id": uuid.uuid4().hex[:10],
            "version": version,
            "export_kind": export_kind,
            "row_count": row_count,
            "csv_path": csv_path,
            "json_path": json_path,
            "manifest_path": manifest_path,
            "created_at": _now(),
        }
        exports.append(item)
        self._write_json(self.exports_path, exports)
        return item

    def list_exports(self) -> list[dict[str, object]]:
        exports = self._read_json(self.exports_path, [])
        return sorted(exports, key=lambda item: item.get("version", 0), reverse=True)

    def replace_ksr_items(self, items: Iterable[KsrItem], source_path: str) -> int:
        payload = [self._ksr_to_dict(item) for item in items]
        if not payload and self._read_json(self.ksr_path, []):
            return 0
        self._write_json(self.ksr_path, payload)
        self._invalidate_ksr_cache()
        self.clear_matches()
        self.set_meta("ksr_path", source_path)
        self.set_meta("ksr_count", str(len(payload)))
        self.track_file("ksr", source_path, len(payload))
        return len(payload)

    def replace_purchase_rows(self, rows: Iterable[PurchaseRecord], source_path: str) -> int:
        payload = []
        for index, row in enumerate(rows, start=1):
            payload.append(
                {
                    "id": index,
                    "source_id": row.source_id,
                    "raw_name": row.raw_name,
                    "normalized_name": row.normalized_name,
                    "unit": row.unit,
                    "quantity": row.quantity,
                    "price": row.price,
                    "signature": row.metadata.get("signature", ""),
                    "metadata_json": json.dumps(row.metadata, ensure_ascii=False),
                }
            )
        self._write_json(self.purchase_path, payload)
        self.clear_matches()
        self.set_meta("purchase_path", source_path)
        self.set_meta("purchase_count", str(len(payload)))
        self.track_file("purchase", source_path, len(payload))
        return len(payload)

    def fetch_purchase_rows(self) -> list[dict[str, object]]:
        return self._read_json(self.purchase_path, [])

    def get_purchase_row(self, purchase_id: int) -> dict[str, object] | None:
        return next((row for row in self.fetch_purchase_rows() if int(row["id"]) == int(purchase_id)), None)

    def get_ksr_item_by_code(self, ksr_code: str) -> dict[str, object] | None:
        self._load_ksr_cache()
        return self._ksr_by_code.get(ksr_code)

    def search_ksr_items(self, query: str, limit: int = 30) -> list[dict[str, object]]:
        self._load_ksr_cache()
        tokens = [token for token in tokenize(query) if len(token) >= 2]
        if not tokens:
            return []

        candidate_scores: dict[int, int] = {}
        for token in tokens[:8]:
            for index in self._ksr_token_index.get(token, []):
                candidate_scores[index] = candidate_scores.get(index, 0) + 1

        ranked = sorted(candidate_scores.items(), key=lambda item: item[1], reverse=True)[:limit]
        return [self._ksr_cache[index] for index, _score in ranked]

    def upsert_decision(self, decision: MatchDecision) -> None:
        decisions = self._read_json(self.decision_path, [])
        replaced = False
        for row in decisions:
            if row["ksr_code"] == decision.ksr_code and row["purchase_signature"] == decision.purchase_signature:
                row["decision"] = decision.decision
                row["comment"] = decision.comment
                row["created_at"] = decision.created_at or _now()
                replaced = True
                break
        if not replaced:
            decisions.append(
                {
                    "ksr_code": decision.ksr_code,
                    "purchase_signature": decision.purchase_signature,
                    "decision": decision.decision,
                    "comment": decision.comment,
                    "created_at": decision.created_at or _now(),
                }
            )
        self._write_json(self.decision_path, decisions)

    def fetch_decisions(self, ksr_code: str) -> list[dict[str, object]]:
        decisions = self._read_json(self.decision_path, [])
        return [row for row in decisions if row["ksr_code"] == ksr_code]

    def delete_decision(self, ksr_code: str, purchase_signature: str) -> bool:
        decisions = self._read_json(self.decision_path, [])
        filtered = [
            row
            for row in decisions
            if not (row["ksr_code"] == ksr_code and row["purchase_signature"] == purchase_signature)
        ]
        if len(filtered) == len(decisions):
            return False
        self._write_json(self.decision_path, filtered)
        return True

    def replace_decision(
        self,
        ksr_code: str,
        old_purchase_signature: str,
        new_purchase_signature: str,
        decision: str,
        comment: str,
    ) -> bool:
        decisions = self._read_json(self.decision_path, [])
        for row in decisions:
            if row["ksr_code"] == ksr_code and row["purchase_signature"] == old_purchase_signature:
                row["purchase_signature"] = new_purchase_signature
                row["decision"] = decision
                row["comment"] = comment
                row["created_at"] = _now()
                self._write_json(self.decision_path, decisions)
                return True
        return False

    def fetch_decision_views(self) -> list[dict[str, object]]:
        decisions = self._read_json(self.decision_path, [])
        purchases = {row["signature"]: row for row in self.fetch_purchase_rows()}
        self._load_ksr_cache()

        items: list[dict[str, object]] = []
        for row in sorted(decisions, key=lambda item: item.get("created_at", ""), reverse=True):
            purchase = purchases.get(row["purchase_signature"])
            ksr = self._ksr_by_code.get(row["ksr_code"])
            items.append(
                {
                    "ksr_code": row["ksr_code"],
                    "ksr_name": ksr["name_raw"] if ksr else "",
                    "purchase_signature": row["purchase_signature"],
                    "purchase_id": purchase["id"] if purchase else None,
                    "purchase_name": purchase["raw_name"] if purchase else "",
                    "purchase_unit": purchase["unit"] if purchase else "",
                    "decision": row["decision"],
                    "comment": row["comment"],
                    "created_at": row["created_at"],
                }
            )
        return items

    def clear_matches(self) -> None:
        self._write_json(self.match_path, [])

    def create_match_result(
        self,
        ksr_code: str | None,
        selected_purchase_ids: list[int],
        score: float | None,
        confidence: str | None,
        status: str,
        review_comment: str,
        reasons: list[str],
    ) -> int:
        matches = self._read_json(self.match_path, [])
        next_id = (max((row["id"] for row in matches), default=0) + 1) if matches else 1
        matches.append(
            {
                "id": next_id,
                "ksr_code": ksr_code,
                "selected_purchase_ids": selected_purchase_ids,
                "score": score,
                "confidence": confidence,
                "status": status,
                "review_comment": review_comment,
                "reasons_json": json.dumps(reasons, ensure_ascii=False),
                "created_at": _now(),
                "candidates": [],
            }
        )
        self._write_json(self.match_path, matches)
        return next_id

    def insert_match_candidates(self, match_result_id: int, candidates: list[tuple[int, float, str, list[str], int]]) -> None:
        matches = self._read_json(self.match_path, [])
        for row in matches:
            if row["id"] == match_result_id:
                row["candidates"] = [
                    {
                        "purchase_row_id": purchase_row_id,
                        "score": score,
                        "confidence": confidence,
                        "reasons_json": json.dumps(reasons, ensure_ascii=False),
                        "rank_index": rank_index,
                    }
                    for purchase_row_id, score, confidence, reasons, rank_index in candidates
                ]
                break
        self._write_json(self.match_path, matches)

    def bulk_save_matches(self, matches: list[dict[str, object]]) -> None:
        self._write_json(self.match_path, matches)

    def update_match_status(self, match_id: int, status: str, comment: str) -> None:
        matches = self._read_json(self.match_path, [])
        for row in matches:
            if row["id"] == match_id:
                row["status"] = status
                row["review_comment"] = comment
                break
        self._write_json(self.match_path, matches)

    def select_match_candidate(self, match_id: int, purchase_id: int, selected: bool = True) -> dict[str, object] | None:
        matches = self._read_json(self.match_path, [])
        selected_candidate: dict[str, object] | None = None
        for row in matches:
            if row["id"] != match_id:
                continue
            selected_ids = list(row.get("selected_purchase_ids", []))
            if not selected_ids and row.get("selected_purchase_id"):
                selected_ids = [row["selected_purchase_id"]]
            for candidate in row.get("candidates", []):
                if candidate["purchase_row_id"] != purchase_id:
                    continue
                if selected:
                    if purchase_id not in selected_ids:
                        selected_ids.append(purchase_id)
                else:
                    selected_ids = [item for item in selected_ids if item != purchase_id]
                row["selected_purchase_ids"] = selected_ids
                primary_id = selected_ids[0] if selected_ids else purchase_id
                primary_candidate = next(
                    (entry for entry in row.get("candidates", []) if entry["purchase_row_id"] == primary_id),
                    candidate,
                )
                row["score"] = primary_candidate["score"] if selected_ids else None
                row["confidence"] = primary_candidate["confidence"] if selected_ids else None
                row["reasons_json"] = primary_candidate["reasons_json"] if selected_ids else json.dumps([], ensure_ascii=False)
                row["status"] = "review"
                selected_candidate = candidate
                break
            break
        self._write_json(self.match_path, matches)
        return selected_candidate

    def fetch_match_views(self, status: str | None = None, confidence: str | None = None) -> list[dict[str, object]]:
        matches = self._read_json(self.match_path, [])
        purchases = {row["id"]: row for row in self.fetch_purchase_rows()}
        try:
            self._load_ksr_cache()
        except Exception as exc:
            self._ksr_cache = self._ksr_cache or []
            self._ksr_by_code = {}
            print(f"[WARN] KSR cache failed: {exc}")

        results: list[dict[str, object]] = []
        for row in matches:
            try:
                if status and row.get("status") != status:
                    continue
                if confidence and row.get("confidence") != confidence:
                    continue
                ksr = self._ksr_by_code.get(row.get("ksr_code", "")) if row.get("ksr_code") else None
                selected_purchase_ids = list(row.get("selected_purchase_ids", []))
                if not selected_purchase_ids and row.get("selected_purchase_id"):
                    selected_purchase_ids = [row["selected_purchase_id"]]
                selected_purchases = [purchases[item_id] for item_id in selected_purchase_ids if item_id in purchases]
                selected_purchase = selected_purchases[0] if selected_purchases else None
                results.append(
                    {
                        "match_id": row.get("id"),
                        "ksr_class": row.get("ksr_class", "общестрой"),
                        "score": row.get("score"),
                        "confidence": row.get("confidence"),
                        "status": row.get("status", "review"),
                        "review_comment": row.get("review_comment", ""),
                        "reasons": json.loads(row.get("reasons_json", "[]")),
                        "ksr_item": ksr,
                        "selected_candidates": tuple(
                            {
                                "purchase_id": item["id"],
                                "source_id": item["source_id"],
                                "raw_name": item["raw_name"],
                                "unit": item["unit"],
                                "quantity": item.get("quantity"),
                                "price": item.get("price"),
                            }
                            for item in selected_purchases
                        ),
                        "selected_candidate": None
                        if not selected_purchase
                        else {
                            "purchase_id": selected_purchase["id"],
                            "source_id": selected_purchase["source_id"],
                            "raw_name": selected_purchase["raw_name"],
                            "unit": selected_purchase["unit"],
                            "quantity": selected_purchase.get("quantity"),
                            "price": selected_purchase.get("price"),
                        },
                        "purchase_candidates": [
                            {
                                "purchase_id": purchases[item["purchase_row_id"]]["id"],
                                "source_id": purchases[item["purchase_row_id"]]["source_id"],
                                "raw_name": purchases[item["purchase_row_id"]]["raw_name"],
                                "unit": purchases[item["purchase_row_id"]]["unit"],
                                "quantity": purchases[item["purchase_row_id"]].get("quantity"),
                                "price": purchases[item["purchase_row_id"]].get("price"),
                                "signature": purchases[item["purchase_row_id"]].get("signature", ""),
                                "score": item["score"],
                                "confidence": item["confidence"],
                                "reasons": json.loads(item.get("reasons_json", "[]")),
                            }
                            for item in sorted(row.get("candidates", []), key=lambda entry: entry.get("rank_index", 0))
                            if item.get("purchase_row_id") in purchases
                        ],
                    }
                )
            except Exception as exc:
                print(f"[WARN] Skipping match row {row.get('id', '?')}: {exc}")
        print(f"[DEBUG] fetch_match_views: {len(matches)} rows read, {len(results)} returned")
        return results

    def counts(self) -> dict[str, object]:
        meta = self._read_json(self.meta_path, {})
        ksr_count = int(meta.get("ksr_count", 0))
        if ksr_count == 0 and self._ksr_cache is not None:
            ksr_count = len(self._ksr_cache)
        purchase_count = int(meta.get("purchase_count", 0))
        return {
            "workspace_id": self.workspace_id,
            "ksr_count": ksr_count,
            "purchase_count": purchase_count,
            "match_count": len(self._read_json(self.match_path, [])),
            "ksr_path": meta.get("ksr_path"),
            "purchase_path": meta.get("purchase_path"),
            "library_count": len(self._read_json(self.library_path, [])),
        }

    def _read_json(self, path: Path, default):
        if not path.exists():
            return default
        content = path.read_text(encoding="utf-8")
        if not content.strip():
            return default
        try:
            return json.loads(content)
        except json.JSONDecodeError as exc:
            size = path.stat().st_size
            raise json.JSONDecodeError(
                f"{exc.msg} in {path.name} (size={size}): {exc.doc[:200]}",
                exc.doc,
                exc.pos,
            ) from exc

    def _write_json(self, path: Path, payload) -> None:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            tmp.replace(path)
        except PermissionError:
            # Windows: target may be momentarily open by another thread
            try:
                if path.exists():
                    path.unlink()
                tmp.rename(path)
            except PermissionError:
                # fallback: write directly (non-atomic)
                path.write_text(
                    json.dumps(payload, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                if tmp.exists():
                    tmp.unlink()

    def _invalidate_ksr_cache(self) -> None:
        self._ksr_cache = None
        self._ksr_by_code = {}
        self._ksr_token_index = {}
        with _ksr_cache_lock:
            _ksr_cache_data.pop(str(self.ksr_path), None)

    def _load_ksr_cache(self) -> None:
        if self._ksr_cache is not None:
            return
        cache_key = str(self.ksr_path)
        with _ksr_cache_lock:
            cached = _ksr_cache_data.get(cache_key)
            if cached is not None:
                self._ksr_cache, self._ksr_by_code, self._ksr_token_index = cached  # type: ignore[assignment]
                return
        self._ksr_cache = self._read_json(self.ksr_path, [])
        self._ksr_by_code = {row["ksr_code"]: row for row in self._ksr_cache}
        token_index: dict[str, list[int]] = {}
        for index, row in enumerate(self._ksr_cache):
            name = row.get("name_normalized") or ""
            for token in set(tokenize(name)):
                token_index.setdefault(token, []).append(index)
        self._ksr_token_index = token_index
        with _ksr_cache_lock:
            _ksr_cache_data[cache_key] = (self._ksr_cache, self._ksr_by_code, self._ksr_token_index)

    def _ksr_to_dict(self, item: KsrItem) -> dict[str, object]:
        return {
            "ksr_code": item.ksr_code,
            "name_raw": item.name_raw,
            "name_normalized": item.name_normalized,
            "unit": item.unit,
            "book": item.book,
            "part": item.part,
            "section": item.section,
            "group": item.group,
            "source_version": item.source_version,
        }


def _slugify(value: str) -> str:
    value = value.strip().lower().encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^a-z0-9]+", "-", value, flags=re.IGNORECASE)
    value = value.strip("-")
    return value or "workspace"


def _hash_pin(pin: str) -> str:
    return hashlib.sha256(pin.encode("utf-8")).hexdigest()


def _now() -> str:
    from datetime import UTC, datetime

    return datetime.now(UTC).isoformat(timespec="seconds")


def _handle_remove_readonly(func, path, exc_info) -> None:
    os.chmod(path, 0o700)
    func(path)
