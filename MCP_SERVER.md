# 🔌 Loan Management AI — Plug-and-Play MCP Server

One command. Multiple team members connect directly. **Simple access.** No `pip
install`, no external packages. Same fully-automated, always-allow loan system;
**credentials in `credentials.env`.**

## One command

```bash
python run_mcp_server.py                 # stdio (default; per-person local)
python run_mcp_server.py --http          # shared HTTP server for a TEAM  (port 8765)
python run_mcp_server.py --http --port 8765

# Windows:  .\run_mcp.bat   [--http]      POSIX: ./run_mcp.sh [--http]
# or main CLI: python run_loan_ai.py mcp [--http] [--port 8765]
```

- **stdio** = newline-delimited JSON-RPC on stdin/stdout; **nothing but protocol
  on stdout** (logs→stderr); notifications forced to `log`; per-person local.
- **HTTP** = **Streamable HTTP** `POST /mcp`; `GET /health`; `GET /mcp` (SSE
  keepalive); `DELETE /mcp`; CORS; `Mcp-Session-Id`. Shared server for a team.

MCP protocol `2024-11-05`, JSON-RPC 2.0. Methods: `initialize`, `ping`,
`notifications/*`, `shutdown`, `tools/list`, `tools/call`, `resources/list`,
`resources/read`, `prompts/list`, `prompts/get`.

## Plug-and-play client config

### Local (stdio) — Claude Desktop / Cursor / Claude Code / VS Code
Copy `mcp.example.json` → your client's `mcp.json` / `.mcp.json`. `command`
python, `args:["run_mcp_server.py"]`, `cwd`=repo, `env.LOAN_AI_CREDENTIALS_FILE`
= repo `credentials.env`. (See `mcp.example.json`.)

```json
{ "mcpServers": { "loan-management-ai": {
    "command": "python", "args": ["run_mcp_server.py"],
    "cwd": ".",
    "env": { "NOTIFY_DEFAULT_CHANNEL": "log" }
} } }
```
No local path is hardcoded. `run_mcp_server.py` auto-detects its own directory
and `credentials.env`; `cwd` = your project root. `LOAN_AI_CREDENTIALS_FILE`
points elsewhere if needed. Works on Windows/macOS/Linux; `python` or `py -3` or
`python3`. On Windows use `.\run_mcp.bat`, POSIX `./run_mcp.sh`.

### Shared team (HTTP)
Run once: `python run_mcp_server.py --http --port 8765`. Teammates point their
client at it (`mcp.http.example.json`):
```json
{ "mcpServers": { "loan-management-ai": {
    "url": "http://<host>:8765/mcp",
    "headers": { "Authorization": "Bearer <LOAN_AI_MCP_TOKEN>", "X-Team-User": "name" }
} } }
```

## Simple access for a team
- **Open (always-allow)** by default — matches your "always allow for all from my side".
- **Shared token:** `LOAN_AI_MCP_TOKEN=...` in `credentials.env` → require `Authorization: Bearer …` (HTTP).
- **Per-person tokens:** `LOAN_AI_MCP_TOKENS=name1:tok1,name2:tok2` → `name` becomes audit `actor`.
- **Audit identity:** `X-Team-User` / `X-User` header, or MCP `clientInfo.name`.
- **Reuse:** `LOAN_AI_API_TOKEN` is accepted as a fallback token.
- Put tokens in `credentials.env` (gitignored); **never printed**; `credentials_status`/`loan://credentials` masked.
- `LOAN_AI_MCP_HOST`, `LOAN_AI_MCP_PORT`, `LOAN_AI_MCP_TOKEN`, `LOAN_AI_MCP_TOKENS`; `--token`,`--host`,`--port`.
- `python run_loan_ai.py credentials set LOAN_AI_MCP_TOKEN ...`

## Tools (`tools/list`)
`submit_application`, `add_document`, `list_documents`, `process_application`
(full AI underwriting), `get_application`, `list_applications`, `list_pending`,
`get_decision`, `approve_application`, `decline_application`, `originate_loan`,
`list_loans`, `get_loan`, `get_schedule`, `record_payment`, `payoff`,
`run_collections`, `run_agent_cycle` (autonomous; always-allow), `chat`,
`report_summary`, `audit_log`, `notifications`, `credentials_status`,
`amortization_preview`, `score_preview`, `list_policy`.

## Resources (`resources/read`)
`loan://policy`, `loan://credentials` (masked), `loan://report`, `loan://audit`,
`loan://schema`.

## Prompts (`prompts/get`)
`underwrite_application`, `explain_decision`, `draft_collection_notice`, `loan_assistant`.

## Fully automated + always allow (but honest)
Authorized callers need no further prompts. **Hard integrity still applies:**
prohibited purpose, insufficient income, excessive DTI/LTV, `max_loan_amount`,
invalid term, **fraud**, **missing documents** → decline/review; **everything
audited + PII-redacted + explainable + visible**; `originate_loan` blocked for
DECLINED unless `force`; `autonomous_mode` reversible. **Not legal/financial/
compliance advice.** No model/maker identity claimed. Credentials file +
gitignored; secrets never logged.

## Recreate
`python run_loan_ai.py scaffold <dest>` also copies `run_mcp_server.py`,
`run_mcp.bat`, `run_mcp.sh`, `mcp.example.json`, `mcp.http.example.json`,
`MCP_SERVER.md`. Stdlib-only.
