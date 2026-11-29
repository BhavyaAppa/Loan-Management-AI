"""
mcp_server.py – Plug-and-play **MCP server** (Model Context Protocol) for the
Loan Management Fully AI System. Standard-library only.

One command:
    python run_mcp_server.py                 # stdio (local per-person; default)
    python run_mcp_server.py --http          # shared HTTP server for a TEAM
    python run_loan_ai.py mcp [--http]       # same, via the main CLI

Transports
----------
- **stdio** (default): newline-delimited JSON-RPC 2.0 on stdin/stdout. NOTHING
  but protocol frames is written to stdout (logs → stderr). Point any MCP client
  at it. `NOTIFY_DEFAULT_CHANNEL` is forced to `log` so notifications never
  corrupt the stdio stream.
- **Streamable HTTP** (`--http`): `POST /mcp` JSON-RPC; optional `GET /mcp`
  SSE; `GET /health`; `DELETE /mcp`. CORS open. `Mcp-Session-Id` echoed.

Simple access for a team
------------------------
- Optional shared bearer token `LOAN_AI_MCP_TOKEN` (or reuse `LOAN_AI_API_TOKEN`).
- Optional per-person tokens `LOAN_AI_MCP_TOKENS` = `name1:token1,name2:token2`
  (name becomes the audit `actor`); everything is still **always-allow** for
  authorized callers — hard loan integrity limits always apply.
- Identity for audit: `X-Team-User` / `X-User` header or client `clientInfo.name`.
- Credentials still live in `credentials.env`. Secrets are never printed.

MCP methods: initialize, ping, notifications/*, shutdown, tools/list, tools/call,
resources/list, resources/read, prompts/list, prompts/get. Protocol 2024-11-05.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple

from . import APP_NAME, APP_VERSION
from .amortization import build_schedule, schedule_summary
from .scoring import score_application
from .service import LoanManagementSystem

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "loan-management-ai"

# ─────────────────────────────────────────────────────────────────────────────
# Tool catalogue
# ─────────────────────────────────────────────────────────────────────────────
def _schema(props: Dict[str, Any], required: Optional[List[str]] = None) -> Dict[str, Any]:
    return {"type": "object", "properties": props, "required": required or []}

_STR = {"type": "string"}
_NUM = {"type": "number"}
_INT = {"type": "integer"}
_BOOL = {"type": "boolean"}

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "submit_application",
        "description": "Submit a loan application. Returns application_id. Fully automated; AI underwriting via process_application.",
        "inputSchema": _schema(
            {
                "applicant": {"type": "object", "description": "first_name,last_name,email,phone,ssn_last4,dob,address_*,employment_status,employer_name,job_title,employment_years", "additionalProperties": True},
                "loan_type": _STR, "requested_amount": _NUM, "loan_term_months": _INT, "purpose": _STR,
                "monthly_gross_income": _NUM, "monthly_net_income": _NUM, "existing_monthly_debt": _NUM,
                "monthly_expenses": _NUM, "assets": _NUM, "liabilities": _NUM, "credit_score": _INT,
                "collateral_value": _NUM, "collateral_description": _STR,
            },
            ["loan_type", "requested_amount", "loan_term_months", "monthly_gross_income"],
        ),
    },
    {"name": "add_document", "description": "Attach a document; AI classifies type + extracts fields + sha256.",
     "inputSchema": _schema({"application_id": _STR, "filename": _STR, "content_text": _STR, "mime_type": _STR, "doc_type": _STR}, ["application_id", "filename"])},
    {"name": "list_documents", "description": "List documents for an application.",
     "inputSchema": _schema({"application_id": _STR}, ["application_id"])},
    {"name": "process_application", "description": "RUN FULL AI UNDERWRITING: documents→credit→scoring→fraud→decision→pricing→compliance→notify→audit. Returns score, PD, fraud, decision, explanation, factors.",
     "inputSchema": _schema({"application_id": _STR}, ["application_id"])},
    {"name": "get_application", "description": "Full application + applicant + documents + decisions + fraud + credit checks.",
     "inputSchema": _schema({"application_id": _STR}, ["application_id"])},
    {"name": "list_applications", "description": "List applications (optional status filter).",
     "inputSchema": _schema({"status": _STR})},
    {"name": "list_pending", "description": "List applications pending AI underwriting.",
     "inputSchema": _schema({})},
    {"name": "get_decision", "description": "Latest AI underwriting decision.",
     "inputSchema": _schema({"application_id": _STR}, ["application_id"])},
    {"name": "approve_application", "description": "Human/authorized override approve.",
     "inputSchema": _schema({"application_id": _STR, "note": _STR}, ["application_id"])},
    {"name": "decline_application", "description": "Human/authorized override decline.",
     "inputSchema": _schema({"application_id": _STR, "note": _STR}, ["application_id"])},
    {"name": "originate_loan", "description": "Originate loan + amortize + disburse. Blocked for DECLINED unless force.",
     "inputSchema": _schema({"application_id": _STR, "force": _BOOL}, ["application_id"])},
    {"name": "list_loans", "description": "List loans with balance + DPD.", "inputSchema": _schema({})},
    {"name": "get_loan", "description": "Full loan + schedule + payments + balance + payoff.",
     "inputSchema": _schema({"loan_id": _STR}, ["loan_id"])},
    {"name": "get_schedule", "description": "Amortization schedule.", "inputSchema": _schema({"loan_id": _STR}, ["loan_id"])},
    {"name": "record_payment", "description": "Apply a payment (interest then principal); recompute status.",
     "inputSchema": _schema({"loan_id": _STR, "amount": _NUM, "paid_at": _STR, "method": _STR, "reference": _STR}, ["loan_id", "amount"])},
    {"name": "payoff", "description": "Payoff estimate.", "inputSchema": _schema({"loan_id": _STR}, ["loan_id"])},
    {"name": "run_collections", "description": "Scan book; emit DPD collections stages.",
     "inputSchema": _schema({"as_of": _STR})},
    {"name": "run_agent_cycle", "description": "RUN AUTONOMOUS AI AGENT for all pending + collections. Always-allow autonomous.",
     "inputSchema": _schema({"limit": _INT})},
    {"name": "chat", "description": "AI assistant; optional application_id/loan_id context.",
     "inputSchema": _schema({"message": _STR, "application_id": _STR, "loan_id": _STR}, ["message"])},
    {"name": "report_summary", "description": "Portfolio analytics.", "inputSchema": _schema({})},
    {"name": "audit_log", "description": "Append-only PII-redacted audit history.", "inputSchema": _schema({"limit": _INT})},
    {"name": "notifications", "description": "Sent/recorded notifications.", "inputSchema": _schema({"limit": _INT})},
    {"name": "credentials_status", "description": "Masked credential status; secrets never printed.", "inputSchema": _schema({})},
    {"name": "amortization_preview", "description": "Preview fixed-rate schedule + summary (no DB write).",
     "inputSchema": _schema({"principal": _NUM, "apr": _NUM, "term_months": _INT, "start_date": _STR}, ["principal", "apr", "term_months"])},
    {"name": "score_preview", "description": "Preview AI credit score + PD + factors for a hypothetical application (no DB write).",
     "inputSchema": _schema({"applicant": {"type": "object", "additionalProperties": True}, "loan_type": _STR, "requested_amount": _NUM,
                             "loan_term_months": _INT, "monthly_gross_income": _NUM, "existing_monthly_debt": _NUM, "credit_score": _INT,
                             "collateral_value": _NUM, "employment_status": _STR, "employment_years": _NUM})},
    {"name": "list_policy", "description": "File-based underwriting + pricing policy.", "inputSchema": _schema({})},
]

# ─────────────────────────────────────────────────────────────────────────────
# Prompts
# ─────────────────────────────────────────────────────────────────────────────
PROMPTS: List[Dict[str, Any]] = [
    {"name": "underwrite_application", "description": "AI-underwrite an application end-to-end.",
     "arguments": [{"name": "application_id", "description": "Application id", "required": True}]},
    {"name": "explain_decision", "description": "Plain-language + adverse-action explanation of a decision.",
     "arguments": [{"name": "application_id", "description": "Application id", "required": True}]},
    {"name": "draft_collection_notice", "description": "Compliant collections notice for a delinquent loan.",
     "arguments": [{"name": "loan_id", "description": "Loan id", "required": True}]},
    {"name": "loan_assistant", "description": "Answer a borrower/officer question.",
     "arguments": [{"name": "message", "description": "Question", "required": True}]},
]

# ─────────────────────────────────────────────────────────────────────────────
# Server
# ─────────────────────────────────────────────────────────────────────────────
class MCPServer:
    def __init__(self, system: LoanManagementSystem, actor: str = "mcp-client"):
        self.system = system
        self.actor = actor
        # CRITICAL for stdio: never print notifications to stdout
        system.credentials.values["NOTIFY_DEFAULT_CHANNEL"] = "log"

    # ── JSON-RPC ──────────────────────────────────────────
    def handle(self, message: Any, actor: Optional[str] = None) -> Any:
        actor = actor or self.actor
        if isinstance(message, list):  # batch
            return [r for r in (self._one(m, actor) for m in message) if r is not None]
        return self._one(message, actor)

    def _one(self, msg: Dict[str, Any], actor: str) -> Optional[Dict[str, Any]]:
        if not isinstance(msg, dict):
            return _err(None, -32600, "Invalid Request")
        mid = msg.get("id")
        method = msg.get("method", "")
        params = msg.get("params") or {}
        is_notification = "id" not in msg

        try:
            if method.startswith("notifications/") or method in ("notifications", "initialized"):
                return None
            if method == "initialize":
                result = {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                        "prompts": {"listChanged": False},
                        "logging": {},
                    },
                    "serverInfo": {"name": SERVER_NAME, "version": APP_VERSION},
                    "instructions": "Fully-automated, always-allow Loan Management AI. Credentials in credentials.env. "
                                    "Hard integrity limits + audit always apply; not legal/financial advice.",
                }
            elif method == "ping":
                result = {}
            elif method == "shutdown":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                result = self.call_tool(params.get("name", ""), params.get("arguments") or {}, actor=actor)
            elif method == "resources/list":
                result = {"resources": self.resources_list()}
            elif method == "resources/read":
                result = self.resources_read(params.get("uri", ""))
            elif method == "prompts/list":
                result = {"prompts": PROMPTS}
            elif method == "prompts/get":
                result = self.prompts_get(params.get("name", ""), params.get("arguments") or {})
            else:
                if is_notification:
                    return None
                return _err(mid, -32601, f"Method not found: {method}")
            if is_notification:
                return None
            return {"jsonrpc": "2.0", "id": mid, "result": result}
        except Exception as exc:  # noqa: BLE001
            if is_notification:
                return None
            return _err(mid, -32603, f"Internal error: {exc}")

    # ── tools ─────────────────────────────────────────────
    def call_tool(self, name: str, args: Dict[str, Any], actor: str = "mcp-client") -> Dict[str, Any]:
        try:
            result = self._dispatch(name, args, actor)
            return {"content": [{"type": "text", "text": _as_text(result)}], "isError": False}
        except Exception as exc:  # noqa: BLE001
            return {"content": [{"type": "text", "text": f"ERROR: {exc}"}], "isError": True}

    def _dispatch(self, name: str, a: Dict[str, Any], actor: str) -> Any:
        s = self.system
        if name == "submit_application":
            return s.apply(a, actor=actor)
        if name == "add_document":
            return s.add_document(a["application_id"], a.get("filename", "document"), content_text=a.get("content_text"),
                                  mime_type=a.get("mime_type"), declared_type=a.get("doc_type"), actor=actor)
        if name == "list_documents":
            return s.list_documents(a["application_id"])
        if name == "process_application":
            return s.process_application(a["application_id"], actor=actor)
        if name == "get_application":
            return s.get_application(a["application_id"]) or {"error": "not found"}
        if name == "list_applications":
            return s.list_applications(status=a.get("status"))
        if name == "list_pending":
            return s.db.query("SELECT id,applicant_id,status,loan_type,requested_amount,created_at FROM applications WHERE status IN ('submitted','document_review') ORDER BY created_at")
        if name == "get_decision":
            app = s.get_application(a["application_id"]) or {}
            decs = app.get("decisions") or []
            return decs[0] if decs else {"error": "no decision"}
        if name == "approve_application":
            return _manual(s, a["application_id"], "approved", actor, a.get("note"))
        if name == "decline_application":
            return _manual(s, a["application_id"], "rejected", actor, a.get("note"))
        if name == "originate_loan":
            return s.originate(a["application_id"], force=bool(a.get("force", False)), actor=actor)
        if name == "list_loans":
            return s.list_loans()
        if name == "get_loan":
            return s.loan(a["loan_id"]) or {"error": "not found"}
        if name == "get_schedule":
            loan = s.loan(a["loan_id"])
            return loan["schedule"] if loan else {"error": "not found"}
        if name == "record_payment":
            return s.record_payment(a["loan_id"], float(a["amount"]), paid_at=a.get("paid_at"),
                                    method=a.get("method", "mcp"), reference=a.get("reference"), actor=actor)
        if name == "payoff":
            return s.payoff(a["loan_id"])
        if name == "run_collections":
            return s.run_collections(as_of=a.get("as_of"))
        if name == "run_agent_cycle":
            s.policy["autonomous_mode"] = True
            return s.run_agent_cycle(actor=actor, limit=a.get("limit"))
        if name == "chat":
            return {"answer": s.chat(a["message"], application_id=a.get("application_id"), loan_id=a.get("loan_id"))}
        if name == "report_summary":
            return s.report_summary()
        if name == "audit_log":
            return s.export("audit")[: int(a.get("limit", 100))]
        if name == "notifications":
            return s.db.query("SELECT * FROM notifications ORDER BY created_at DESC LIMIT ?", (int(a.get("limit", 50)),))
        if name == "credentials_status":
            return {"engine": s.engine_name, "keys": s.credentials.list(masked=True)}
        if name == "amortization_preview":
            sched = build_schedule(float(a["principal"]), float(a["apr"]), int(a["term_months"]), start_date=a.get("start_date"))
            return {"summary": schedule_summary(sched, float(a["principal"])), "schedule": sched}
        if name == "score_preview":
            app = {"requested_amount": a.get("requested_amount", 0), "loan_term_months": a.get("loan_term_months", 36),
                   "loan_type": a.get("loan_type", "personal"), "monthly_gross_income": a.get("monthly_gross_income", 0),
                   "existing_monthly_debt": a.get("existing_monthly_debt", 0), "credit_score": a.get("credit_score"),
                   "collateral_value": a.get("collateral_value"), "employment_status": a.get("employment_status"),
                   "employment_years": a.get("employment_years", 0), "assets": a.get("assets", 0), "liabilities": a.get("liabilities", 0),
                   "purpose": a.get("purpose", ""), "applicant_id": "preview", "id": "preview"}
            app.update(a.get("applicant") or {})
            r = score_application(app, {"bureau_score": a.get("credit_score", app.get("credit_score"))}, s.policy)
            return {**r.__dict__, "factors": [f.__dict__ for f in r.factors]}
        if name == "list_policy":
            return s.policy
        raise ValueError(f"Unknown tool: {name}")

    # ── resources ─────────────────────────────────────────
    def resources_list(self) -> List[Dict[str, Any]]:
        return [
            {"uri": "loan://policy", "name": "Underwriting policy", "mimeType": "application/json"},
            {"uri": "loan://credentials", "name": "Credential status (masked)", "mimeType": "application/json"},
            {"uri": "loan://report", "name": "Portfolio summary", "mimeType": "application/json"},
            {"uri": "loan://audit", "name": "Audit log", "mimeType": "application/json"},
            {"uri": "loan://schema", "name": "MCP tool schema", "mimeType": "application/json"},
        ]

    def resources_read(self, uri: str) -> Dict[str, Any]:
        s = self.system
        if uri == "loan://policy":
            payload = s.policy
        elif uri == "loan://credentials":
            payload = {"engine": s.engine_name, "keys": s.credentials.list(masked=True)}
        elif uri == "loan://report":
            payload = s.report_summary()
        elif uri == "loan://audit":
            payload = s.export("audit")
        elif uri == "loan://schema":
            payload = {"tools": TOOLS, "prompts": PROMPTS, "protocolVersion": PROTOCOL_VERSION}
        else:
            payload = {"error": f"unknown resource {uri}"}
        return {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(payload, default=str)}]}

    def prompts_get(self, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        aid = args.get("application_id", "<id>"); lid = args.get("loan_id", "<id>"); msg = args.get("message", "...")
        templates = {
            "underwrite_application": f"Use the loan tools to fully underwrite application {aid}: get_application, list_documents, process_application; report score, PD, fraud, decision, adverse-action, conditions; originate if allowed.",
            "explain_decision": f"Use get_decision for {aid}; explain plainly + adverse-action; no protected-class info.",
            "draft_collection_notice": f"Use get_loan for {lid}; draft a compliant collections notice (accurate amounts, no threats, offer options, FDCPA-style).",
            "loan_assistant": f"Answer this loan question accurately using tools/context: {msg}",
        }
        text = templates.get(name, "")
        return {"description": name, "messages": [{"role": "user", "content": {"type": "text", "text": text}}]}

# ── helpers ──────────────────────────────────────────────────────────────────
def _err(mid: Any, code: int, message: str) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}

def _as_text(result: Any) -> str:
    if isinstance(result, str):
        return result
    return json.dumps(result, default=str, ensure_ascii=False)

def _manual(s: LoanManagementSystem, app_id: str, status: str, actor: str, note: Optional[str]) -> Dict[str, Any]:
    app = s.get_application(app_id)
    if not app:
        raise ValueError("application not found")
    before = app["status"]
    s.update_status(app_id, status, actor=actor)
    from .audit import record
    record(s.db, "mcp_manual_override", actor=actor, entity="application", entity_id=app_id, before={"status": before}, after={"status": status}, detail=note)
    return {"application_id": app_id, "status": status}

# ─────────────────────────────────────────────────────────────────────────────
# stdio transport (newline-delimited JSON-RPC; stdout = protocol ONLY)
# ─────────────────────────────────────────────────────────────────────────────
def serve_stdio(server: MCPServer) -> None:
    _log(f"{APP_NAME} MCP server (stdio) ready. NOTHING but protocol on stdout.")
    out_lock = threading.Lock()
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            with out_lock:
                _emit(_err(None, -32700, "Parse error"))
            continue
        resp = server.handle(msg)
        if resp is None:
            continue
        with out_lock:
            _emit(resp)
    _log("stdio EOF; shutting down.")

def _emit(obj: Any) -> None:
    sys.stdout.write(json.dumps(obj, default=str) + "\n")
    sys.stdout.flush()

def _log(msg: str) -> None:
    sys.stderr.write(f"[mcp] {msg}\n")
    sys.stderr.flush()

# ─────────────────────────────────────────────────────────────────────────────
# Streamable HTTP transport (shared team server)
# ─────────────────────────────────────────────────────────────────────────────
def _parse_tokens() -> Dict[str, str]:
    """name:token,name2:token2 -> {token: name}; plus shared token name 'team'."""
    mapping: Dict[str, str] = {}
    raw = os.environ.get("LOAN_AI_MCP_TOKENS", "")
    for pair in raw.split(","):
        pair = pair.strip()
        if not pair:
            continue
        if ":" in pair:
            name, tok = pair.split(":", 1)
            mapping[tok.strip()] = name.strip()
        else:
            mapping[pair] = "team"
    return mapping

def serve_http(server: MCPServer, host: str, port: int, token: Optional[str], token_map: Dict[str, str]) -> None:
    sessions = set()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):  # quiet
            pass

        def _cors(self):
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, Mcp-Session-Id, MCP-Protocol-Version, X-Team-User, X-User, X-API-Token")

        def _send(self, status: int, body: bytes, ctype: str = "application/json", extra=None):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self._cors()
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if body:
                self.wfile.write(body)

        def _authorized(self) -> Tuple[bool, Optional[str]]:
            # per-person tokens map
            auth = self.headers.get("Authorization", "")
            bearer = auth[len("Bearer "):].strip() if auth.startswith("Bearer ") else self.headers.get("X-API-Token", "").strip()
            if token_map:
                if bearer in token_map:
                    return True, token_map[bearer]
                return False, None
            if token:
                return (bearer == token), (self.headers.get("X-Team-User") or self.headers.get("X-User") or "team")
            return True, (self.headers.get("X-Team-User") or self.headers.get("X-User") or None)

        def do_OPTIONS(self):  # noqa: N802
            self._send(204, b"")

        def do_GET(self):  # noqa: N802
            path = self.path.split("?")[0].rstrip("/") or "/"
            if path in ("/health", "/"):
                return self._send(200, json.dumps({"status": "ok", "server": SERVER_NAME, "transport": "http", "mcp": PROTOCOL_VERSION}).encode())
            if path == "/mcp":
                # optional SSE stream; we don't push server->client messages
                accept = self.headers.get("Accept", "")
                if "text/event-stream" in accept:
                    return self._send(200, b": keepalive\n\n", ctype="text/event-stream", extra={"Cache-Control": "no-cache", "Connection": "keep-alive"})
                # GET /mcp in a browser/Chrome is NOT MCP. Friendly help instead of raw error.
                info = {
                    "server": SERVER_NAME, "transport": "http", "mcp": PROTOCOL_VERSION,
                    "message": "MCP is JSON-RPC 2.0 over POST /mcp, not a browser page. Chrome GET /mcp cannot call tools.",
                    "use": "POST /mcp  {\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"initialize\",...} then tools/list, tools/call",
                    "health": "/health", "tools": "/mcp (POST tools/list)",
                    "rest_project": "python run_loan_ai.py -> http://127.0.0.1:8000/api/v1/health",
                    "mcp_server": "python run_mcp_server.py --http --port 8765",
                    "own_ai": "python run_own_ai.py  (or python run_loan_ai.py own-ai)",
                    "mcp_config": "mcp.http.example.json",
                }
                if "text/html" in accept:
                    html = ("<!doctype html><meta charset=utf-8><title>Loan Management AI – MCP</title>"
                            "<h1>Loan Management Fully AI System – MCP</h1>"
                            "<p><b>MCP is JSON-RPC 2.0 over <code>POST /mcp</code>, not a browser page.</b> "
                            "Chrome <code>GET /mcp</code> can't call tools. This server is running.</p>"
                            "<ul><li>Health: <a href='/health'>/health</a></li>"
                            "<li><b>POST /mcp</b> <code>{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"initialize\",...}</code> then <code>tools/list</code>, <code>tools/call</code></li>"
                            "<li>Run project REST: <code>python run_loan_ai.py</code> → <code>http://127.0.0.1:8000/api/v1/health</code></li>"
                            "<li>Run MCP: <code>python run_mcp_server.py --http --port 8765</code></li>"
                            "<li>Own AI: <code>python run_own_ai.py</code></li>"
                            "<li>Connect AI client with <code>mcp.http.example.json</code> (URL <code>/mcp</code>, Bearer token)</li></ul>"
                            f"<pre>{json.dumps(info, indent=2)}</pre>")
                    return self._send(200, html.encode(), ctype="text/html; charset=utf-8")
                return self._send(200, json.dumps(info).encode())
            return self._send(404, json.dumps({"error": "not found"}).encode())

        def do_DELETE(self):  # noqa: N802
            sid = self.headers.get("Mcp-Session-Id")
            sessions.discard(sid)
            self._send(204, b"")

        def do_POST(self):  # noqa: N802
            path = self.path.split("?")[0].rstrip("/") or "/"
            if path != "/mcp":
                return self._send(404, json.dumps({"error": "not found"}).encode())
            ok, who = self._authorized()
            if not ok:
                return self._send(401, json.dumps({"error": "unauthorized"}).encode())
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            raw = self.rfile.read(length) if length else b""
            try:
                msg = json.loads(raw.decode("utf-8")) if raw else {}
            except ValueError:
                return self._send(400, json.dumps(_err(None, -32700, "Parse error")).encode())

            sid = self.headers.get("Mcp-Session-Id") or uuid.uuid4().hex
            actor = who or self.headers.get("X-Team-User") or self.headers.get("X-User") or _client_name(msg) or "mcp-client"
            resp = server.handle(msg, actor=actor)
            extra = {"Mcp-Session-Id": sid, "MCP-Protocol-Version": PROTOCOL_VERSION}
            if resp is None:  # notification
                sessions.add(sid)
                return self._send(202, b"", extra=extra)
            sessions.add(sid)
            return self._send(200, json.dumps(resp, default=str).encode(), extra=extra)

    httpd = ThreadingHTTPServer((host, port), Handler)
    h, p = httpd.server_address[0], httpd.server_address[1]
    print(f"\n🏦 {APP_NAME} MCP server (Streamable HTTP)")
    print(f"   POST /mcp  ->  http://{h}:{p}/mcp")
    print(f"   GET  /health -> http://localhost:{p}/health")
    print(f"   protocol {PROTOCOL_VERSION}; {'auth: Bearer token' if (token or token_map) else 'open (always-allow; set LOAN_AI_MCP_TOKEN for team access)'}")
    print("   Ctrl+C to stop.\n")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()

def _client_name(msg: Any) -> Optional[str]:
    try:
        return (msg.get("params", {}) or {}).get("clientInfo", {}).get("name")
    except Exception:
        return None

# ─────────────────────────────────────────────────────────────────────────────
def build_server(system: LoanManagementSystem, actor: str = "mcp-client") -> MCPServer:
    return MCPServer(system, actor=actor)

def serve(system: LoanManagementSystem, *, http: bool = False, host: str = "0.0.0.0", port: int = 8765,
          token: Optional[str] = None, actor: str = "mcp-client") -> None:
    server = build_server(system, actor=actor)
    if http:
        token_map = _parse_tokens()
        token = token or os.environ.get("LOAN_AI_MCP_TOKEN") or system.credentials.secret("LOAN_AI_MCP_TOKEN") or system.credentials.secret("LOAN_AI_API_TOKEN")
        serve_http(server, host, port, token, token_map)
    else:
        serve_stdio(server)
