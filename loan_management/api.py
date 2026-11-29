"""
api.py – Standard-library REST API server (no FastAPI required).

Endpoints under /api/v1. Optional Bearer auth via LOAN_AI_API_TOKEN.
Run standalone; for production FastAPI wiring see run.py --mode api.
"""

from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse, parse_qs

from . import APP_NAME, APP_VERSION
from .dashboard import DASHBOARD_HTML
from .service import LoanManagementSystem

def make_handler(system: LoanManagementSystem, api_token: Optional[str]):
    class Handler(BaseHTTPRequestHandler):
        server_version = f"{APP_NAME}/{APP_VERSION}"

        # silence default logging; route through our own
        def log_message(self, fmt, *args):  # noqa: A002
            pass

        # ── helpers ───────────────────────────────────────
        def _send(self, status: int, payload: Any) -> None:
            body = json.dumps(payload, default=str).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
            self.end_headers()
            self.wfile.write(body)

        def _ok(self, data: Any, status: int = 200) -> None:
            self._send(status, {"success": True, "data": data})

        def _send_html(self, html: str, status: int = 200) -> None:
            body = html.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _err(self, status: int, message: str) -> None:
            self._send(status, {"success": False, "error": message})

        def _body(self) -> Dict[str, Any]:
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            try:
                return json.loads(raw.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                return {}

        def _authorized(self) -> bool:
            if not api_token:
                return True
            auth = self.headers.get("Authorization", "")
            return auth == f"Bearer {api_token}" or self.headers.get("X-API-Token") == api_token

        def do_OPTIONS(self):  # noqa: N802
            self._send(204, {})

        def do_GET(self):  # noqa: N802
            self._route("GET")

        def do_POST(self):  # noqa: N802
            self._route("POST")

        def do_PUT(self):  # noqa: N802
            self._route("PUT")

        def do_PATCH(self):  # noqa: N802
            self._route("PATCH")

        def _route(self, method: str) -> None:
            try:
                parsed = urlparse(self.path)
                path = parsed.path.rstrip("/") or "/"
                query = {k: v[0] for k, v in parse_qs(parsed.query).items()}

                if path in ("/", "/ui", "/dashboard") and method == "GET":
                    return self._send_html(DASHBOARD_HTML)
                if path in ("/health", "/api/v1/health"):
                    return self._ok({"status": "ok", "app": APP_NAME, "version": APP_VERSION, "engine": system.engine_name})
                if path == "/api/v1/version":
                    return self._ok({"name": APP_NAME, "version": APP_VERSION, "engine": system.engine_name})

                if not self._authorized():
                    return self._err(401, "unauthorized")

                # ── applications ──
                if path == "/api/v1/applications" and method == "GET":
                    return self._ok(system.list_applications(query.get("status")))
                if path == "/api/v1/applications" and method == "POST":
                    return self._ok(system.apply(self._body(), actor="api"), status=201)
                m = re.fullmatch(r"/api/v1/applications/([^/]+)", path)
                if m and method == "GET":
                    app = system.get_application(m.group(1))
                    return self._ok(app) if app else self._err(404, "application not found")

                m = re.fullmatch(r"/api/v1/applications/([^/]+)/documents", path)
                if m and method == "POST":
                    body = self._body()
                    doc = system.add_document(
                        m.group(1), body.get("filename", "document"),
                        content_text=body.get("content_text"), content_bytes=body.get("content_text", "").encode("utf-8") if body.get("content_text") else None,
                        mime_type=body.get("mime_type"), declared_type=body.get("doc_type"), actor="api",
                    )
                    return self._ok(doc, status=201)
                if m and method == "GET":
                    return self._ok(system.list_documents(m.group(1)))

                m = re.fullmatch(r"/api/v1/applications/([^/]+)/process", path)
                if m and method == "POST":
                    return self._ok(system.process_application(m.group(1), actor="api"))
                m = re.fullmatch(r"/api/v1/applications/([^/]+)/decision", path)
                if m and method == "GET":
                    app = system.get_application(m.group(1))
                    decs = (app or {}).get("decisions") or []
                    return self._ok(decs[0]) if decs else self._err(404, "no decision")
                m = re.fullmatch(r"/api/v1/applications/([^/]+)/originate", path)
                if m and method == "POST":
                    return self._ok(system.originate(m.group(1), force=self._body().get("force", False), actor="api"), status=201)

                # ── loans ──
                if path == "/api/v1/loans" and method == "GET":
                    return self._ok(system.list_loans())
                m = re.fullmatch(r"/api/v1/loans/([^/]+)", path)
                if m and method == "GET":
                    loan = system.loan(m.group(1))
                    return self._ok(loan) if loan else self._err(404, "loan not found")
                m = re.fullmatch(r"/api/v1/loans/([^/]+)/schedule", path)
                if m and method == "GET":
                    loan = system.loan(m.group(1))
                    return self._ok(loan["schedule"]) if loan else self._err(404, "loan not found")
                m = re.fullmatch(r"/api/v1/loans/([^/]+)/payments", path)
                if m and method == "POST":
                    body = self._body()
                    return self._ok(system.record_payment(m.group(1), float(body.get("amount", 0)),
                                    paid_at=body.get("paid_at"), method=body.get("method", "api"),
                                    reference=body.get("reference"), actor="api"), status=201)
                if m and method == "GET":
                    loan = system.loan(m.group(1))
                    return self._ok(loan["payments"]) if loan else self._err(404, "loan not found")
                m = re.fullmatch(r"/api/v1/loans/([^/]+)/payoff", path)
                if m and method == "GET":
                    return self._ok(system.payoff(m.group(1)))
                m = re.fullmatch(r"/api/v1/loans/([^/]+)/collections/run", path)
                if m and method == "POST":
                    return self._ok(system.run_collections())

                # ── collections (all) ──
                if path == "/api/v1/collections/run" and method == "POST":
                    return self._ok(system.run_collections(as_of=self._body().get("as_of")))

                # ── agent ──
                if path == "/api/v1/agent/run" and method == "POST":
                    return self._ok(system.run_agent_cycle(actor="api", limit=self._body().get("limit")))

                # ── chat ──
                if path == "/api/v1/chat" and method == "POST":
                    body = self._body()
                    msg = body.get("message", "")
                    ans = system.chat(msg, application_id=body.get("application_id"), loan_id=body.get("loan_id"),
                                      history=body.get("history"))
                    return self._ok({"answer": ans})

                # ── reporting / audit / notifications ──
                if path == "/api/v1/reports/summary" and method == "GET":
                    return self._ok(system.report_summary())
                if path == "/api/v1/audit" and method == "GET":
                    return self._ok(system.export("audit"))
                if path == "/api/v1/notifications" and method == "GET":
                    return self._ok(system.db.query("SELECT * FROM notifications ORDER BY created_at DESC LIMIT 200"))
                if path == "/api/v1/credentials/status" and method == "GET":
                    return self._ok({"engine": system.engine_name, "keys": system.credentials.list(masked=True)})

                return self._err(404, f"not found: {method} {path}")
            except ValueError as exc:
                self._err(400, str(exc))
            except Exception as exc:  # noqa: BLE001
                self._err(500, f"internal error: {exc}")

    return Handler

def serve(system: LoanManagementSystem, host: str = "0.0.0.0", port: int = 8000, api_token: Optional[str] = None) -> None:
    handler = make_handler(system, api_token)
    httpd = ThreadingHTTPServer((host, port), handler)
    bound_host, bound_port = httpd.server_address[0], httpd.server_address[1]
    print(f"\n🏦 {APP_NAME} v{APP_VERSION}")
    print(f"   REST API listening on http://{bound_host}:{bound_port}/api/v1")
    print(f"   health: http://localhost:{bound_port}/api/v1/health")
    print(f"   engine: {system.engine_name}")
    print(f"   database: {system.db.path}")
    print(f"   credentials file: {system.credentials.credentials_file}")
    print("   (Ctrl+C to stop)\n")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
