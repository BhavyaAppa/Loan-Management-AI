# ðŸ¦ Loan Management System AI

> **An enterprise-grade, multi-agent AI platform for end-to-end loan lifecycle management.**
> Built with FastAPI, LangChain-compatible tooling, multi-model routing, human-in-the-loop governance, and a full observability stack.

---

## âš¡ Loan Management Fully AI System â€“ run in ONE command, credentials in a file

A complete, **fully-AI loan management system** is included as a **standard-library-only**
core (`loan_management/`). It runs with **no `pip install`, no network, no external
services**, and all **credentials live in `credentials.env`**.

```bash
python run_loan_ai.py        # â­ single command â€“ start API server  (Windows: .\run.bat)
python run_loan_ai.py demo   # end-to-end demo
python run_loan_ai.py agent  # run autonomous AI agent cycle
python run_loan_ai.py init   # create credentials.env + policy + DB
```

- **One command to run:** `python run_loan_ai.py` Â· `.\run.bat` Â· `./run.sh` Â· `python -m loan_management`
- **ðŸ”Œ Plug-and-play MCP server (one command, team access):** `python run_mcp_server.py` (stdio) Â· `python run_mcp_server.py --http` (shared team) Â· `python run_loan_ai.py mcp`; credentials `credentials.env`, simple `LOAN_AI_MCP_TOKEN`/`LOAN_AI_MCP_TOKENS`; plug-and-play `mcp.example.json`; docs `docs/MCP_SERVER.md`.
- **Credentials in a file:** `credentials.env` (template `credentials.example.env`, gitignored, never printed)
  ```bash
  python run_loan_ai.py credentials set LLM_API_KEY sk-...   # write to file
  python run_loan_ai.py credentials list --only-set          # masked
  python run_loan_ai.py credentials check                    # what's configured
  ```
- **Fully AI:** transparent AI credit scoring + PD + factors, fraud/anomaly AI, document AI,
  AI underwriting (approve/conditional/manual-review/decline + adverse action + pricing),
  compliance, notifications, **autonomous agent**, conversational assistant; optional LLM
  (OpenAI/Azure/Anthropic/Google/Ollama/OpenAI-compatible) with offline fallback; PII-safe.
- **Full lifecycle:** intake â†’ docs â†’ credit â†’ score â†’ fraud â†’ underwrite â†’ originate â†’
  amortize â†’ disburse â†’ servicing â†’ payments â†’ collections â†’ audit â†’ reporting. REST API + CLI.
- **File-based policy:** `config/policy.json`. **SQLite** `data/loan_management.db`. **Audit** log.
- Full docs: **[LOAN_MANAGEMENT_AI.md](docs/LOAN_MANAGEMENT_AI.md)** Â· tests `python -m unittest tests.test_loan_management`
- *Not financial/legal/compliance advice; human-in-the-loop & regulated-lending checks required.*

---

## ðŸ—ï¸ Architecture Overview

```mermaid
flowchart TD
    FE[Next.js Frontend] -->|REST / SSE| API[FastAPI core/api.py]
    API --> RBAC[RBAC Engine]
    API --> EXEC[Agent Executor]
    EXEC --> ORCH[Loan Orchestrator]
    ORCH --> DOC[Document Agent]
    ORCH --> FRAUD[Fraud Detection Agent]
    ORCH --> CREDIT[Credit Scoring Agent]
    ORCH --> UW[Underwriting Agent]
    ORCH --> COMP[Compliance Agent]
    ORCH --> CS[Customer Service Agent]
    EXEC --> ROUTER[Multi-Model Router]
    ROUTER --> GPT4O[GPT-4o]
    ROUTER --> CLAUDE[Claude 3.5 Sonnet]
    ROUTER --> GEMINI[Gemini Flash]
    EXEC --> HITL[Approval Gate - HITL]
    HITL --> APPROVER((Human Approver))
    EXEC --> AUDIT[Audit Logger]
    EXEC --> GUARD[Guardrails]
```

---

## ðŸ“ Project Structure

```
my-agentic-ai/
â”œâ”€â”€ .github/workflows/ci.yml     # Automated tests, evals & build checks
â”œâ”€â”€ config/
â”‚   â”œâ”€â”€ settings.py              # Env vars & runtime flags (pydantic-settings)
â”‚   â”œâ”€â”€ models.yaml              # LLM definitions, fallback chains & token costs
â”‚   â”œâ”€â”€ agents.yaml              # Agent profiles, step limits & tool bindings
â”‚   â””â”€â”€ roles.yaml               # RBAC permission matrix
â”œâ”€â”€ governance/
â”‚   â”œâ”€â”€ auth.py                  # JWT auth & UserContext
â”‚   â”œâ”€â”€ rbac.py                  # Role enforcement across agents, tools, data
â”‚   â”œâ”€â”€ approval.py              # Human-in-the-loop pause/resume gate
â”‚   â”œâ”€â”€ guardrails.py            # PII redaction, injection detection, budget caps
â”‚   â””â”€â”€ audit.py                 # Append-only structured audit trail
â”œâ”€â”€ core/
â”‚   â”œâ”€â”€ api.py                   # FastAPI REST/SSE endpoints
â”‚   â”œâ”€â”€ database.py              # SQLAlchemy ORM, sessions & checkpoints
â”‚   â”œâ”€â”€ router.py                # Multi-model selection, retries & fallbacks
â”‚   â”œâ”€â”€ executor.py              # Bounded ReAct execution loop
â”‚   â”œâ”€â”€ scheduler.py             # APScheduler cron & background tasks
â”‚   â”œâ”€â”€ telemetry.py             # Structured logs & metrics
â”‚   â””â”€â”€ schemas.py               # Pydantic data contracts
â”œâ”€â”€ intelligence/
â”‚   â”œâ”€â”€ agents/                  # Agent implementations
â”‚   â”‚   â”œâ”€â”€ base_agent.py        # Abstract base & registry
â”‚   â”‚   â”œâ”€â”€ loan_orchestrator.py
â”‚   â”‚   â””â”€â”€ underwriting_agent.py
â”‚   â”œâ”€â”€ prompts/                 # Versioned system prompts (.md)
â”‚   â”œâ”€â”€ tools/loan_tools.py      # DTI/LTV/risk calculations & DB tools
â”‚   â””â”€â”€ memory/memory_manager.py # Session memory + ChromaDB RAG
â”œâ”€â”€ integrations/
â”‚   â””â”€â”€ external_clients.py      # Credit bureaus, identity, AVM, webhooks
â”œâ”€â”€ frontend/
â”‚   â”œâ”€â”€ src/lib/api.ts            # Typed HTTP/SSE client
â”‚   â””â”€â”€ package.json
â”œâ”€â”€ tests/
â”‚   â”œâ”€â”€ test_core.py             # Auth, RBAC, guardrails, tools
â”‚   â”œâ”€â”€ test_workflows.py        # E2E execution & approval tests
â”‚   â””â”€â”€ evals/eval_tool_selection.py  # Golden-dataset benchmarks
â”œâ”€â”€ deploy/
â”‚   â”œâ”€â”€ Dockerfile               # Multi-stage build
â”‚   â””â”€â”€ docker-compose.yml       # App + PostgreSQL + Redis
â”œâ”€â”€ run.py                       # CLI entry point
â”œâ”€â”€ pyproject.toml               # Python project metadata
â””â”€â”€ .env.example                 # Environment variable template
```

---

## ðŸš€ Quickstart

### 1. Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) (fast Python package manager)
- Node.js 20+ (for frontend)
- Docker & Docker Compose (for containerised deployment)

### 2. Clone & install

```bash
git clone <your-repo-url>
cd my-agentic-ai

# Copy and configure environment variables
cp .env.example .env
# Edit .env and add your API keys

# Install Python dependencies
pip install uv
uv sync

# Install frontend dependencies
cd frontend && npm install && cd ..
```

### 3. Run locally

```bash
# Start the API server (also starts the scheduler)
python run.py --mode api --reload

# In a second terminal, start the frontend dev server
cd frontend && npm run dev

# (Optional) Interactive CLI
python run.py --mode cli
```

API docs available at: **http://localhost:8000/docs**  
Frontend at: **http://localhost:3000**

### 4. Docker Compose (production-like)

```bash
cd deploy
docker compose up --build
```

---

## ðŸ¤– Agent Catalogue

| Agent | Model | Role |
|---|---|---|
| `loan_orchestrator` | GPT-4o | End-to-end lifecycle coordinator |
| `underwriting_agent` | Claude 3.5 Sonnet | DTI/LTV/risk evaluation |
| `credit_scoring_agent` | GPT-4o | Bureau reports & score aggregation |
| `document_agent` | GPT-4o | OCR, classification & validation |
| `fraud_detection_agent` | Claude 3.5 Sonnet | Identity & income fraud signals |
| `compliance_agent` | GPT-4o | TILA, ECOA, AML, HMDA checks |
| `customer_service_agent` | GPT-4o-mini + RAG | Borrower Q&A & status checks |
| `reporting_agent` | GPT-4o-mini | Portfolio analytics & reports |

---

## ðŸ›¡ï¸ Governance & Security

| Feature | Implementation |
|---|---|
| **Authentication** | JWT Bearer tokens (HS256), bcrypt passwords |
| **RBAC** | 6 roles (borrower â†’ admin), enforced via `roles.yaml` |
| **Human-in-the-Loop** | Async approval gate for loans > \$50k or high-risk flags |
| **PII Redaction** | Regex-based redaction of SSN, CC, email, phone in all I/O |
| **Prompt Injection** | Pattern-based detection blocks injection attempts |
| **Budget Guard** | Per-session and monthly LLM spend caps with alerting |
| **Audit Trail** | Append-only DB + JSONL file for every agent action |
| **Max Steps** | Configurable step limits prevent runaway agents |

---

## ðŸ§ª Testing

```bash
# Unit tests
uv run pytest tests/test_core.py tests/test_workflows.py -v

# With coverage
uv run pytest --cov=. --cov-report=html

# Agent eval benchmarks (requires API keys)
python run.py --mode eval
```

---

## ðŸ”§ Configuration

All settings are driven by environment variables (see `.env.example`) and YAML config files:

| File | Controls |
|---|---|
| `config/settings.py` | Runtime flags, API keys, budget limits |
| `config/models.yaml` | LLM definitions, fallback chains, cost rates |
| `config/agents.yaml` | Agent profiles, tools, step limits, prompts |
| `config/roles.yaml` | Role permissions, approval thresholds |

---

## ðŸ“¡ API Reference

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/applications` | Submit a new loan application |
| `GET` | `/api/v1/applications` | List applications (paginated) |
| `GET` | `/api/v1/applications/{id}` | Get application details |
| `POST` | `/api/v1/agents/run` | Invoke a named agent |
| `GET` | `/api/v1/agents/run/stream` | SSE streaming agent run |
| `GET` | `/api/v1/approvals/pending` | List pending HITL approvals |
| `POST` | `/api/v1/approvals/{id}/decide` | Submit approval decision |
| `GET` | `/api/v1/audit/logs` | Query audit trail |
| `GET` | `/api/v1/health` | Health check |

Full interactive docs: `http://localhost:8000/docs`

---

## ðŸ“Š Observability

- **Structured JSON logs** â€“ rotating file + console (via `python-json-logger`)
- **Metrics** â€“ in-process counters/gauges (plug in Prometheus/Datadog)
- **LangSmith tracing** â€“ set `LANGSMITH_API_KEY` to enable full trace capture
- **Cost tracking** â€“ per-model token usage and USD spend logged every call

---

## ðŸ—ºï¸ Roadmap

- [ ] Alembic migrations for schema versioning  
- [ ] Pinecone vector store integration for production RAG  
- [ ] Redis pub/sub for distributed HITL approval  
- [ ] Prometheus + Grafana dashboard  
- [ ] OAuth2/OIDC (Auth0 / Okta) integration  
- [ ] Loan officer mobile push notifications  
- [ ] MCP (Model Context Protocol) tool connectors  

---

## ðŸ“„ License

MIT Â© Loan Management System AI Team
