# 🏦 Loan Management System AI

> **An enterprise-grade, multi-agent AI platform for end-to-end loan lifecycle management.**
> Built with FastAPI, LangChain-compatible tooling, multi-model routing, human-in-the-loop governance, and a full observability stack.

---

## ⚡ Loan Management Fully AI System – run in ONE command, credentials in a file

A complete, **fully-AI loan management system** is included as a **standard-library-only**
core (`loan_management/`). It runs with **no `pip install`, no network, no external
services**, and all **credentials live in `credentials.env`**.

```bash
python run_loan_ai.py        # ⭐ single command – start API server  (Windows: .\run.bat)
python run_loan_ai.py demo   # end-to-end demo
python run_loan_ai.py agent  # run autonomous AI agent cycle
python run_loan_ai.py init   # create credentials.env + policy + DB
```

- **One command to run:** `python run_loan_ai.py` · `.\run.bat` · `./run.sh` · `python -m loan_management`
- **Web dashboard:** open `http://localhost:8000/` locally, or <https://loan-management-ai.vercel.app/> on Vercel — create applications, process with AI, originate loans, record payments, chat, and copy MCP config.
- **🔌 Plug-and-play MCP server (one command, team access):** `python run_mcp_server.py` (stdio) · `python run_mcp_server.py --http` (shared team) · `python run_loan_ai.py mcp`; credentials `credentials.env`, simple `LOAN_AI_MCP_TOKEN`/`LOAN_AI_MCP_TOKENS`; plug-and-play `mcp.example.json`; docs `docs/MCP_SERVER.md`.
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
- **Full lifecycle:** intake → docs → credit → score → fraud → underwrite → originate →
  amortize → disburse → servicing → payments → collections → audit → reporting. REST API + CLI.
- **File-based policy:** `config/policy.json`. **SQLite** `data/loan_management.db`. **Audit** log.
- Full docs: **[LOAN_MANAGEMENT_AI.md](docs/LOAN_MANAGEMENT_AI.md)** · tests `python -m unittest tests.test_loan_management`
- *Not financial/legal/compliance advice; human-in-the-loop & regulated-lending checks required.*

---

## 🏗️ Architecture Overview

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

## 📁 Project Structure

```
my-agentic-ai/
├── .github/workflows/ci.yml     # Automated tests, evals & build checks
├── config/
│   ├── settings.py              # Env vars & runtime flags (pydantic-settings)
│   ├── models.yaml              # LLM definitions, fallback chains & token costs
│   ├── agents.yaml              # Agent profiles, step limits & tool bindings
│   └── roles.yaml               # RBAC permission matrix
├── governance/
│   ├── auth.py                  # JWT auth & UserContext
│   ├── rbac.py                  # Role enforcement across agents, tools, data
│   ├── approval.py              # Human-in-the-loop pause/resume gate
│   ├── guardrails.py            # PII redaction, injection detection, budget caps
│   └── audit.py                 # Append-only structured audit trail
├── core/
│   ├── api.py                   # FastAPI REST/SSE endpoints
│   ├── database.py              # SQLAlchemy ORM, sessions & checkpoints
│   ├── router.py                # Multi-model selection, retries & fallbacks
│   ├── executor.py              # Bounded ReAct execution loop
│   ├── scheduler.py             # APScheduler cron & background tasks
│   ├── telemetry.py             # Structured logs & metrics
│   └── schemas.py               # Pydantic data contracts
├── intelligence/
│   ├── agents/                  # Agent implementations
│   │   ├── base_agent.py        # Abstract base & registry
│   │   ├── loan_orchestrator.py
│   │   └── underwriting_agent.py
│   ├── prompts/                 # Versioned system prompts (.md)
│   ├── tools/loan_tools.py      # DTI/LTV/risk calculations & DB tools
│   └── memory/memory_manager.py # Session memory + ChromaDB RAG
├── integrations/
│   └── external_clients.py      # Credit bureaus, identity, AVM, webhooks
├── frontend/
│   ├── src/lib/api.ts            # Typed HTTP/SSE client
│   └── package.json
├── tests/
│   ├── test_core.py             # Auth, RBAC, guardrails, tools
│   ├── test_workflows.py        # E2E execution & approval tests
│   └── evals/eval_tool_selection.py  # Golden-dataset benchmarks
├── deploy/
│   ├── Dockerfile               # Multi-stage build
│   └── docker-compose.yml       # App + PostgreSQL + Redis
├── run.py                       # CLI entry point
├── pyproject.toml               # Python project metadata
└── .env.example                 # Environment variable template
```

---

## 🚀 Quickstart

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

## 🤖 Agent Catalogue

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

## 🛡️ Governance & Security

| Feature | Implementation |
|---|---|
| **Authentication** | JWT Bearer tokens (HS256), bcrypt passwords |
| **RBAC** | 6 roles (borrower → admin), enforced via `roles.yaml` |
| **Human-in-the-Loop** | Async approval gate for loans > \$50k or high-risk flags |
| **PII Redaction** | Regex-based redaction of SSN, CC, email, phone in all I/O |
| **Prompt Injection** | Pattern-based detection blocks injection attempts |
| **Budget Guard** | Per-session and monthly LLM spend caps with alerting |
| **Audit Trail** | Append-only DB + JSONL file for every agent action |
| **Max Steps** | Configurable step limits prevent runaway agents |

---

## 🧪 Testing

```bash
# Unit tests
uv run pytest tests/test_core.py tests/test_workflows.py -v

# With coverage
uv run pytest --cov=. --cov-report=html

# Agent eval benchmarks (requires API keys)
python run.py --mode eval
```

---

## 🔧 Configuration

All settings are driven by environment variables (see `.env.example`) and YAML config files:

| File | Controls |
|---|---|
| `config/settings.py` | Runtime flags, API keys, budget limits |
| `config/models.yaml` | LLM definitions, fallback chains, cost rates |
| `config/agents.yaml` | Agent profiles, tools, step limits, prompts |
| `config/roles.yaml` | Role permissions, approval thresholds |

---

## 📡 API Reference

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

## 📊 Observability

- **Structured JSON logs** – rotating file + console (via `python-json-logger`)
- **Metrics** – in-process counters/gauges (plug in Prometheus/Datadog)
- **LangSmith tracing** – set `LANGSMITH_API_KEY` to enable full trace capture
- **Cost tracking** – per-model token usage and USD spend logged every call

---

## 🗺️ Roadmap

- [ ] Alembic migrations for schema versioning  
- [ ] Pinecone vector store integration for production RAG  
- [ ] Redis pub/sub for distributed HITL approval  
- [ ] Prometheus + Grafana dashboard  
- [ ] OAuth2/OIDC (Auth0 / Okta) integration  
- [ ] Loan officer mobile push notifications  
- [ ] MCP (Model Context Protocol) tool connectors  

---

## 📄 License

MIT © Loan Management System AI Team
