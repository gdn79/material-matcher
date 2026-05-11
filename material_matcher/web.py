from __future__ import annotations

import argparse
import email
import json
import mimetypes
import os
from email import policy
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .service import ConfirmationRequiredError, MatchingService, clear_matching_progress


STATIC_DIR = Path(__file__).resolve().parent / "web_static"
MAX_UPLOAD_SIZE = 500 * 1024 * 1024  # 500 MB


class AppHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        try:
            parsed = urlparse(self.path)
            if parsed.path == "/" or parsed.path == "/index.html":
                return self._serve_static("index.html")
            if parsed.path.startswith("/static/"):
                return self._serve_static(parsed.path.removeprefix("/static/"))
            if parsed.path == "/api/workspaces":
                return self._json_response(MatchingService.registry_api().list_workspaces())
            if parsed.path == "/api/state":
                return self._json_response(self._service().state())
            if parsed.path == "/api/decisions":
                q = parse_qs(parsed.query)
                return self._json_response(
                    self._service().list_decisions(
                        offset=int(_first(q.get("offset")) or "0"),
                        limit=int(_first(q.get("limit")) or "0"),
                    )
                )
            if parsed.path == "/api/purchases":
                return self._json_response(self._service().list_purchase_rows())
            if parsed.path == "/api/corpus/stats":
                return self._json_response(self._service().build_unified_corpus())
            if parsed.path == "/api/decisions/suggestions":
                query = parse_qs(parsed.query)
                ksr_code = _first(query.get("ksr_code")) or ""
                search = _first(query.get("search"))
                limit = int(_first(query.get("limit")) or "20")
                return self._json_response(self._service().suggest_replacement_purchases(ksr_code, search=search, limit=limit))
            if parsed.path == "/api/training/metrics":
                return self._json_response(self._service().training_metrics())
            if parsed.path == "/api/training/queue":
                query = parse_qs(parsed.query)
                limit = int(_first(query.get("limit")) or "200")
                offset = int(_first(query.get("offset")) or "0")
                status = _first(query.get("status")) or "review"
                confidence = _first(query.get("confidence"))
                search = _first(query.get("search"))
                return self._json_response(
                    self._service().list_training_queue(
                        status=status,
                        confidence=confidence,
                        search=search,
                        limit=limit,
                        offset=offset,
                    )
                )
            if parsed.path == "/api/match/results":
                query = parse_qs(parsed.query)
                return self._json_response(
                    self._service().list_results(
                        status=_first(query.get("status")),
                        confidence=_first(query.get("confidence")),
                        offset=int(_first(query.get("offset")) or "0"),
                        limit=int(_first(query.get("limit")) or "0"),
                    )
                )
            if parsed.path.startswith("/api/match/") and len(parsed.path.split("/")) == 4:
                parts = parsed.path.split("/")
                try:
                    match_id = int(parts[3])
                except ValueError:
                    self.send_error(HTTPStatus.NOT_FOUND, "Not found")
                    return
                detail = self._service().get_match_detail(match_id)
                if detail is None:
                    self.send_error(HTTPStatus.NOT_FOUND, "Match not found")
                    return
                return self._json_response(detail)
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
        except ConfirmationRequiredError as exc:
            self._json_response({"error": str(exc), "code": exc.code, "details": exc.details}, HTTPStatus.CONFLICT)
        except ApiError as exc:
            self._json_response({"error": exc.message}, exc.status)
        except Exception as exc:  # noqa: BLE001
            import traceback
            tb = traceback.format_exc()
            print(f"[ERROR] {self.command} {self.path}:\n{tb}")
            self._json_response({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_POST(self) -> None:  # noqa: N802
        try:
            parsed = urlparse(self.path)
            if parsed.path == "/api/workspaces":
                payload = self._read_request_payload()
                workspace = MatchingService.registry_api().create_workspace(
                    payload.get("name", "").strip(),
                    payload.get("owner_name", "").strip(),
                    payload.get("pin", ""),
                )
                return self._json_response(workspace, HTTPStatus.CREATED)
            if parsed.path == "/api/session/login":
                payload = self._read_request_payload()
                workspace = MatchingService.registry_api().authenticate(
                    payload.get("workspace_id", ""),
                    payload.get("pin", ""),
                )
                if workspace is None:
                    return self._json_response({"error": "Неверный workspace или PIN"}, HTTPStatus.UNAUTHORIZED)
                return self._json_response(workspace)
            service = self._service()
            if parsed.path == "/api/import/ksr":
                payload = self._read_request_payload()
                if payload.get("path"):
                    return self._json_response(service.import_ksr_from_path(payload["path"], payload.get("sheet_name") or None))
                return self._handle_upload(payload, service.import_ksr_from_upload)
            if parsed.path == "/api/import/purchase":
                payload = self._read_request_payload()
                if payload.get("path"):
                    return self._json_response(service.import_purchase_from_path(payload["path"], payload.get("sheet_name") or None))
                return self._handle_upload(payload, service.import_purchase_from_upload)
            if parsed.path == "/api/match/run":
                payload = self._read_request_payload()
                top_n = int(payload.get("top_n", 5))
                return self._json_response(service.run_matching(top_n=top_n))
            if parsed.path == "/api/training/export":
                return self._json_response(service.export_training_dataset())
            if parsed.path == "/api/training/preview-clean-guidance":
                payload = self._read_request_payload()
                preview = service.preview_clean_quantity_guidance_batch(
                    mode=payload.get("mode", "add"),
                    status=payload.get("status", "review"),
                    confidence=payload.get("confidence"),
                    search=payload.get("search"),
                    limit=int(payload.get("limit", 200)),
                )
                preview.pop("queue", None)
                return self._json_response(preview)
            if parsed.path == "/api/training/apply-clean-guidance":
                payload = self._read_request_payload()
                return self._json_response(
                    service.apply_clean_quantity_guidance_batch(
                        mode=payload.get("mode", "add"),
                        status=payload.get("status", "review"),
                        confidence=payload.get("confidence"),
                        search=payload.get("search"),
                        limit=int(payload.get("limit", 200)),
                    )
                )
            if parsed.path == "/api/ranker/train":
                return self._json_response(service.train_ranker())
            if parsed.path == "/api/decisions/delete":
                payload = self._read_request_payload()
                return self._json_response(service.delete_decision(payload["ksr_code"], payload["purchase_signature"]))
            if parsed.path == "/api/decisions/replace":
                payload = self._read_request_payload()
                return self._json_response(
                    service.replace_decision(
                        ksr_code=payload["ksr_code"],
                        old_purchase_signature=payload["old_purchase_signature"],
                        new_purchase_id=int(payload["new_purchase_id"]),
                        decision=payload.get("decision"),
                        comment=payload.get("comment", ""),
                    )
                )
            if parsed.path.startswith("/api/match/") and parsed.path.endswith("/select"):
                match_id = int(parsed.path.split("/")[3])
                payload = self._read_request_payload()
                return self._json_response(
                    service.select_match_candidate(
                        match_id,
                        int(payload["purchase_id"]),
                        selected=bool(payload.get("selected", True)),
                    )
                )
            if parsed.path.startswith("/api/match/") and parsed.path.endswith("/status"):
                match_id = int(parsed.path.split("/")[3])
                payload = self._read_request_payload()
                return self._json_response(
                    service.update_match_status(
                        match_id,
                        payload.get("status", "review"),
                        payload.get("comment", ""),
                        force=bool(payload.get("force", False)),
                    )
                )
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
        except ConfirmationRequiredError as exc:
            self._json_response({"error": str(exc), "code": exc.code, "details": exc.details}, HTTPStatus.CONFLICT)
        except ApiError as exc:
            self._json_response({"error": exc.message}, exc.status)
        except Exception as exc:  # noqa: BLE001
            import traceback
            tb = traceback.format_exc()
            print(f"[ERROR] {self.command} {self.path}:\n{tb}")
            self._json_response({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_DELETE(self) -> None:  # noqa: N802
        try:
            parsed = urlparse(self.path)
            if parsed.path.startswith("/api/workspaces/"):
                workspace_id = parsed.path.split("/")[3]
                deleted = MatchingService.delete_workspace(workspace_id)
                if not deleted:
                    return self._json_response({"error": "Workspace not found"}, HTTPStatus.NOT_FOUND)
                clear_matching_progress(workspace_id)
                return self._json_response({"deleted": True, "workspace_id": workspace_id})
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
        except Exception as exc:  # noqa: BLE001
            import traceback
            tb = traceback.format_exc()
            print(f"[ERROR] {self.command} {self.path}:\n{tb}")
            self._json_response({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        first = str(args[0]) if args else ""
        if any(kw in first for kw in ("/api/import", "/api/match/run", "/api/state", "/api/workspaces", "POST /api/session")):
            super().log_message(format, *args)

    def _service(self) -> MatchingService:
        workspace_id = self.headers.get("X-Workspace-Id", "").strip()
        if not workspace_id:
            raise ApiError(HTTPStatus.UNAUTHORIZED, "Выберите рабочее пространство")
        service = MatchingService.for_workspace(workspace_id)
        service.bootstrap()
        return service

    def _handle_upload(self, payload: dict[str, object], callback):
        file_info = payload.get("file")
        if not isinstance(file_info, dict):
            raise ApiError(HTTPStatus.BAD_REQUEST, "Upload file is required")
        return self._json_response(callback(file_info["filename"], file_info["content"], payload.get("sheet_name")))

    def _read_request_payload(self) -> dict[str, object]:
        try:
            content_type = self.headers.get("Content-Type", "")
            if content_type.startswith("multipart/form-data"):
                return self._parse_multipart(content_type)

            length = int(self.headers.get("Content-Length", "0") or "0")
            if length > MAX_UPLOAD_SIZE:
                raise ApiError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"Payload too large: {length} bytes (max {MAX_UPLOAD_SIZE})")
            raw = self.rfile.read(length) if length else b""
            if not raw:
                return {}
            return json.loads(raw.decode("utf-8"))
        except ApiError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ApiError(HTTPStatus.BAD_REQUEST, str(exc)) from exc

    def _parse_multipart(self, content_type: str) -> dict[str, object]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length > MAX_UPLOAD_SIZE:
            raise ApiError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"Upload too large: {length} bytes (max {MAX_UPLOAD_SIZE})")
        raw = self.rfile.read(length) if length else b""

        msg = email.message_from_bytes(
            b"Content-Type: " + content_type.encode() + b"\r\n\r\n" + raw,
            policy=policy.HTTP,
        )
        payload: dict[str, object] = {}
        for part in msg.walk():
            if part.get_content_maintype() == "multipart":
                continue
            filename = part.get_filename()
            if filename:
                payload["file"] = {
                    "filename": os.path.basename(filename),
                    "content": part.get_payload(decode=True),
                }
            else:
                name = part.get_param("name")
                if name:
                    value = part.get_payload(decode=True)
                    payload[name] = value.decode("utf-8") if value else ""
        return payload

    def _serve_static(self, relative_path: str) -> None:
        target = STATIC_DIR / relative_path
        if not target.exists() or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Static file not found")
            return
        content = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mimetypes.guess_type(target.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        self.end_headers()
        self.wfile.write(content)

    def _json_response(self, payload: object, status: HTTPStatus = HTTPStatus.OK) -> None:
        content = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)


class ApiError(Exception):
    def __init__(self, status: HTTPStatus, message: str) -> None:
        self.status = status
        self.message = message
        super().__init__(message)


def _first(values):
    return values[0] if values else None


def main() -> None:
    parser = argparse.ArgumentParser(description="Local web app for KSR material matching.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), AppHandler)
    print(f"Serving on http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
