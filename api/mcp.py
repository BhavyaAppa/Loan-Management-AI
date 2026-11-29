"""
Vercel serverless function — shared MCP endpoint (GET /health, GET /mcp help,
POST /mcp JSON-RPC). Reuses loan_management.mcp_server.MCPServer. Portable.

MCP is JSON-RPC POST; Chrome GET /mcp shows help. When Vercel Blob is connected
(`BLOB_READ_WRITE_TOKEN`, `BLOB_STORE_ID`), the SQLite snapshot is pulled before
each call and pushed after it, so MCP writes survive cold starts and are shared
across instances.
"""

from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)


def _data_dir() -> str:
    return os.environ.get("LOAN_AI_DATA_DIR", "/tmp/loan-ai-data")


def _db_path() -> str:
    return os.environ.get("LOAN_AI_DB_PATH", os.path.join(_data_dir(), "loan_management.db"))


def _system():
    from loan_management.credentials import load_credentials
    from loan_management.service import LoanManagementSystem
    data_dir = _data_dir()
    os.makedirs(data_dir, exist_ok=True)
    creds = load_credentials(_ROOT)
    creds.values["LOAN_AI_DATA_DIR"] = data_dir
    creds.values["LOAN_AI_DB_PATH"] = _db_path()
    creds.values["NOTIFY_DEFAULT_CHANNEL"] = "log"
    return LoanManagementSystem(project_root=_ROOT, credentials=creds, data_dir=data_dir)


def _mcp():
    from loan_management.mcp_server import build_server
    return build_server(_system(), actor="vercel-mcp")


def _storage() -> str:
    from loan_management import blobstore
    return "vercel-blob" if blobstore.enabled() else "tmp"


class handler(BaseHTTPRequestHandler):  # noqa: N801 - Vercel requires `handler`
    def _send(self, status, body, ctype="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Team-User, Mcp-Session-Id")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def log_message(self, *a):
        pass

    def do_OPTIONS(self):  # noqa: N802
        self._send(204, b"")

    def do_GET(self):  # noqa: N802
        path = self.path.split("?")[0].rstrip("/") or "/"
        if path.endswith("/health"):
            body = {"status": "ok", "server": "loan-management-ai", "transport": "vercel-serverless",
                    "mcp": "2024-11-05", "storage": _storage()}
            return self._send(200, json.dumps(body).encode())
        if path.endswith("/mcp"):
            info = {"server": "loan-management-ai", "mcp": "2024-11-05",
                    "message": "MCP is JSON-RPC 2.0 over POST /mcp; a browser GET cannot call tools.",
                    "use": "POST /mcp {jsonrpc,id,method,params}", "health": "/health", "app": "/"}
            return self._send(200, json.dumps(info).encode())
        return self._send(200, json.dumps({"server": "loan-management-ai", "use": "POST /mcp"}).encode())

    def do_POST(self):  # noqa: N802
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        raw = self.rfile.read(length) if length else b""
        try:
            msg = json.loads(raw.decode("utf-8")) if raw else {}
        except ValueError:
            return self._send(400, json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}).encode())
        token = os.environ.get("LOAN_AI_MCP_TOKEN") or os.environ.get("LOAN_AI_API_TOKEN")
        if token:
            auth = self.headers.get("Authorization", "")
            if auth != f"Bearer {token}":
                return self._send(401, json.dumps({"error": "unauthorized"}).encode())
        actor = self.headers.get("X-Team-User") or self.headers.get("X-User") or "vercel"
        try:
            from loan_management import blobstore
            try:
                blobstore.pull(blobstore.SNAPSHOT_NAME, _db_path())
            except Exception:
                pass
            server = _mcp()
            resp = server.handle(msg, actor=actor)
            server.system.close()
            try:
                blobstore.push(blobstore.SNAPSHOT_NAME, _db_path())
            except Exception:
                pass
        except Exception as exc:  # noqa: BLE001
            return self._send(500, json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32603, "message": str(exc)}}).encode())
        if resp is None:
            return self._send(202, b"")
        return self._send(200, json.dumps(resp, default=str).encode())
