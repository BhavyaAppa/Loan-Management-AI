# 🏦 Loan Management Fully AI System

A complete, end-to-end **fully-AI loan management system** you can run with a
**single command**, with **credentials managed in a file**. Built on top of the
multi-agent scaffold in this repository, it ships a self-contained,
**standard-library-only** core (`loan_management/`) so it runs with **no `pip
install`, no network, and no external services**. Optional LLM / SMTP / credit-
bureau / core-banking integrations activate automatically when you add
credentials.

> Not financial, legal, or compliance advice. AI decisions are explainable +
> audited; **fully-automated + always-allow mode is enabled by default (§11)**,
> with hard integrity limits; regulated lending still requires legal review,
> fair-lending checks, and appropriate disclosures. See **Governance** below.

---

## 1. Run it with one command

### Windows
```powershell
.\run.bat            # start the API server (default)
.\run.bat demo       # end-to-end demo
.\run.bat agent      # run autonomous AI agent cycle
.\run.bat init       # (re)create credentials.env + policy + DB
```

### macOS / Linux
```bash
chmod +x run.sh
./run.sh             # start the API server
./run.sh demo
./run.sh agent
```

### Universal (any OS with Python 3.12+)
```bash
python run_loan_ai.py            # start API server
python run_loan_ai.py --help
python run_loan_ai.py demo
python -m loan_management serve
```

No arguments ⇒ **`serve`** (starts the REST API on `http://localhost:8000`,
health at `/api/v1/health`). `credentials.env`, `credentials.example.env`,
`config/policy.json`, and the SQLite database are created automatically on first
run. The legacy FastAPI stack is still available via
`python run.py --mode api` (requires `pip install`/`uv sync`) and
`python run.py --mode loan` forwards to this system.

> **One-liner for "just run it":** `python run_loan_ai.py`  ·  Windows: `.\run.bat`

---

## 2. Credentials are managed in a file

All secrets/config live in **`credentials.env`** (KEY=VALUE). A documented
template is generated as **`credentials.example.env`**. `credentials.env` is
**gitignored** — never commit real secrets. Environment variables of the same
name **override** the file; point `LOAN_AI_CREDENTIALS_FILE` (or
`LOAN_AI_CREDENTIALS`) at another file.

```ini
# credentials.env
LOAN_AI_SECRET_KEY=change-me-32-random-chars
LLM_PROVIDER=local            # local | openai | azure | anthropic | google | ollama | openai-compatible
LLM_BASE_URL=                 # e.g. https://api.openai.com/v1
LLM_API_KEY=                  # leave blank to use the built-in offline AI engine
LLM_MODEL=                    # e.g. gpt-4o-mini
# notifications
SMTP_HOST= SMTP_PORT=587 SMTP_USER= SMTP_PASSWORD= SMTP_FROM=
NOTIFY_WEBHOOK_URL= NOTIFY_DEFAULT_CHANNEL=print
# external (optional)
CREDIT_BUREAU_API_URL= CREDIT_BUREAU_API_KEY= CREDIT_BUREAU_NAME=internal
CORE_BANKING_API_URL= CORE_BANKING_API_KEY=
DOCUMENT_OCR_API_URL= DOCUMENT_OCR_API_KEY=
# server
LOAN_AI_HOST=0.0.0.0 LOAN_AI_PORT=8000 LOAN_AI_API_TOKEN=
```

### Manage credentials from the CLI (values are never printed)
```bash
python run_loan_ai.py credentials list            # masked listing
python run_loan_ai.py credentials list --only-set
python run_loan_ai.py credentials check           # what's configured (no secrets)
python run_loan_ai.py credentials path            # print file path
python run_loan_ai.py credentials set LLM_API_KEY sk-...      # write to file
python run_loan_ai.py credentials set LLM_PROVIDER openai
python run_loan_ai.py credentials unset LLM_API_KEY
python run_loan_ai.py credentials example         # path to template
```

### Secrets hygiene
- `credentials.env`, `.env`, `*.key`, `*.secret` are gitignored.
- Secrets are never logged; audit redaction (`ENABLE_PII_REDACTION=true`)
  scrubs SSN/email/card patterns; PII is stripped before any LLM call.
- Placeholder values (`sk-...`, `your-...`, `change-me`, empty) are treated as
  **not set** — the system silently uses the offline AI engine.
- Set `LOAN_AI_API_TOKEN` to require `Authorization: Bearer …` on `/api/v1`.
- See `credentials.example.env` for every supported key.

---

## 3. What it does (fully AI)

**Applicant + application intake** → **document AI** (classify + field extract +
sha256) → **credit pull** (external bureau or offline) → **AI credit scoring**
(transparent 300–850 score, probability-of-default, factor breakdown) → **fraud
& anomaly detection** (rules + cross-checks + optional LLM narrative) → **AI
underwriting** (approve / conditionally_approve / manual_review / decline with
reasons, conditions, adverse-action codes, pricing) → **compliance checks** →
**notification** → **origination + amortization + disbursement** → **servicing**
(payment application, delinquency, payoff) → **collections** (DPD stages +
AI-generated notices) → **audit** → **reporting**. Conversational **AI
assistant** for borrowers/officers. **Autonomous agent** runs the whole loop.

### AI engine
`loan_management.ai` exposes a pluggable `AIEngine`. Default `LocalAIEngine` is
deterministic, offline, explainable. If `LLM_PROVIDER` + credentials are set,
`LLMClient` calls the provider (OpenAI-compatible / Azure / Anthropic / Google /
Ollama) for **natural-language** tasks (explanations, doc classification, fraud
narrative, compliance, chat, agentic planning) — **numbers are always produced
by the transparent scoring engine**, never invented by the LLM. Any LLM error
falls back to the local engine.

---

## 4. CLI reference

```
python run_loan_ai.py init
python run_loan_ai.py serve --host 0.0.0.0 --port 8000
python run_loan_ai.py apply --json app.json
python run_loan_ai.py apply --first-name Jane --last-name Doe --email j@x.com \
    --employment-status full-time --employer Acme --employment-years 5 \
    --loan-type personal --amount 15000 --term 36 --income 6000 --debt 400 \
    --credit-score 742 --purpose "Debt consolidation"
python run_loan_ai.py applications [--status submitted]
python run_loan_ai.py show <application_id>
python run_loan_ai.py add-document <application_id> path/to/W-2.txt [--type income]
python run_loan_ai.py documents <application_id>
python run_loan_ai.py process <application_id>          # full AI underwriting
python run_loan_ai.py decision <application_id>
python run_loan_ai.py approve <application_id> [--note ...]   # human override
python run_loan_ai.py decline <application_id> [--note ...]
python run_loan_ai.py originate <application_id> [--force]    # create loan + disburse
python run_loan_ai.py loans
python run_loan_ai.py loan <loan_id>
python run_loan_ai.py schedule <loan_id>
python run_loan_ai.py payment <loan_id> <amount> [--paid-at ...] [--method ...]
python run_loan_ai.py payoff <loan_id>
python run_loan_ai.py collections [--as-of YYYY-MM-DD]
python run_loan_ai.py agent [--autonomous] [--limit N]        # autonomous AI
python run_loan_ai.py chat "..." [--application-id ...] [--loan-id ...]
python run_loan_ai.py report summary
python run_loan_ai.py report export --what applications|loans|audit --format json|csv [--out file]
python run_loan_ai.py credentials ...
python run_loan_ai.py demo
python run_loan_ai.py version
```

Sample application JSON (`app.json`):
```json
{
  "applicant": {"first_name":"Jane","last_name":"Doe","email":"jane@example.com",
    "employment_status":"full-time","employer_name":"Acme","employment_years":5,
    "ssn_last4":"1234","address_state":"IL"},
  "loan_type":"personal","requested_amount":15000,"loan_term_months":36,
  "purpose":"Debt consolidation","monthly_gross_income":6000,"monthly_net_income":4500,
  "existing_monthly_debt":400,"monthly_expenses":2200,"assets":25000,"liabilities":8000,
  "credit_score":742
}
```

---

## 5. REST API (`serve`)

Base `http://localhost:8000/api/v1`. JSON. Optional `Authorization: Bearer
$LOAN_AI_API_TOKEN`. `GET /health`, `GET /version`.

| Method | Path | Purpose |
|---|---|---|
| GET/POST | `/applications` | list / submit |
| GET | `/applications/{id}` | full record |
| POST | `/applications/{id}/documents` | attach + classify (`{filename,content_text,mime_type,doc_type}`) |
| GET | `/applications/{id}/documents` | list docs |
| POST | `/applications/{id}/process` | **run AI underwriting** |
| GET | `/applications/{id}/decision` | latest decision |
| POST | `/applications/{id}/originate` | originate (`{force}`) |
| GET | `/loans` · `/loans/{id}` · `/loans/{id}/schedule` | loans |
| POST | `/loans/{id}/payments` | record payment (`{amount,paid_at,method,reference}`) |
| GET | `/loans/{id}/payoff` | payoff estimate |
| POST | `/loans/{id}/collections/run` · `/collections/run` | collections |
| POST | `/agent/run` | **autonomous AI cycle** (`{limit}`) |
| POST | `/chat` | `{message, application_id?, loan_id?, history?}` |
| GET | `/reports/summary` | portfolio analytics |
| GET | `/audit` · `/notifications` | audit / notifications |
| GET | `/credentials/status` | masked credential status |

```bash
curl -X POST localhost:8000/api/v1/applications -H 'Content-Type: application/json' -d @app.json
curl -X POST localhost:8000/api/v1/applications/<id>/process
curl -X POST localhost:8000/api/v1/applications/<id>/originate
curl -X POST localhost:8000/api/v1/loans/<id>/payments -d '{"amount":500}'
curl -X POST localhost:8000/api/v1/agent/run
curl -X POST localhost:8000/api/v1/chat -d '{"message":"what is my balance?","loan_id":"<id>"}'
```

---

## 6. Policy (file-based)

`config/policy.json` (created by `init`) controls pricing & risk. Env
`MAX_LOAN_AMOUNT_AUTO_APPROVE` / `ENABLE_HUMAN_IN_THE_LOOP` override. Keys:

```json
{
  "base_rate_apr": 0.0899, "grade_premiums_apr": {"A":0,"B":0.01,"C":0.02,"D":0.04,"E":0.06,"F":0.10},
  "min_score_approve": 620, "auto_approve_score": 720, "min_score_conditional": 580,
  "max_dti": 0.43, "max_dti_auto": 0.36, "max_dti_conditional": 0.50,
  "min_income_monthly": 1000, "min_employment_years": 0,
  "max_ltv_secured": 0.80, "max_ltv_conditional": 0.90, "secured_loan_types": ["home","auto","refinance"],
  "max_loan_amount": 1000000, "auto_approve_limit": 50000, "max_term_months": 360, "min_term_months": 6,
  "fraud_manual_review_score": 40, "fraud_decline_score": 75,
  "prohibited_purposes": ["gambling","crypto speculation","illegal","weapons"],
  "autonomous_mode": true, "enable_human_in_the_loop": false,
  "required_documents": {"personal":["identity","income","bank_statement"], "...":"..."}
}
```

---

## 7. Data & persistence

SQLite at `data/loan_management.db` (override `LOAN_AI_DB_PATH` /
`LOAN_AI_DATA_DIR`). Tables: `applicants`, `applications`, `documents`,
`credit_checks`, `fraud_signals`, `decisions`, `loans`, `installments`,
`payments`, `notifications`, `collections`, `audit_log`, `schema_meta`.
Uploads → `data/uploads/`; notifications outbox → `data/outbox/`. Append-only,
PII-redacted `audit_log` records every action. Amortization sums exactly to
principal; final payment absorbs rounding.

---

## 8. Governance, fairness, compliance

- **Explainability:** every score exposes per-factor contributions; every
  decision stores reasons + conditions + adverse-action codes + engine.
- **Fair lending:** no protected-class attributes used; PII stripped before LLM.
- **Human-in-the-loop:** `enable_human_in_the_loop`, `auto_approve_limit`,
  `manual_review` routing; autonomous mode still honors hard limits, fraud
  thresholds, prohibited purposes; nothing hides its actions.
- **Audit:** append-only log + `export --what audit`.
- **Adverse action:** decline produces reasons + codes; notifications sent.
- **Privacy/security:** file-based secrets, gitignored, redaction, no secret
  printing; optional API token; no logging of credentials.
- **Responsible AI:** clearly labeled; calibrated honesty; no fabricated
  numbers; LLM cannot override policy; fully-automated mode (§11) is explicit,
  reversible, audited, and bounded by hard integrity limits.
- Hooks for **credit-bureau**, **core-banking disbursement**, **OCR**, **SMTP**,
  **webhooks** activate via credentials; offline fallbacks always work.

**This software does not provide legal, financial, or regulatory advice.**
Real deployments require legal review, ECOA/fair-lending, TILA/Reg Z,
HMDA, UDAAP, privacy (e.g. GLBA/CCPA), AML, and consumer-notification
compliance, plus human oversight. Nothing here removes those obligations.

---

## 9. Tests

```bash
python -m unittest tests.test_loan_management -v   # 27 stdlib tests
# or, with the dev extras: uv run pytest tests/test_loan_management.py
```

## 10. Project layout (added)

```
my-agentic-ai/
├── run_loan_ai.py            # ⭐ single-command entry (python run_loan_ai.py)
├── run.bat                   # ⭐ Windows single command (.\run.bat)
├── run.sh                    # POSIX single command (./run.sh)
├── run_mcp_server.py         # 🔌 one-command MCP server (stdio + shared HTTP)
├── run_mcp.bat / run_mcp.sh  # MCP one-command (Windows/POSIX)
├── mcp.example.json          # plug-and-play MCP client config (stdio)
├── mcp.http.example.json     # shared-team MCP client config (HTTP)
├── MCP_SERVER.md             # MCP server guide (see also: `python run_loan_ai.py mcp`)
├── credentials.env           # ← your credentials (gitignored; auto-created)
├── credentials.example.env   # documented template (auto-created)
├── LOAN_MANAGEMENT_AI.md     # this document
├── config/policy.json        # underwriting & pricing policy (auto-created)
├── loan_management/
│   ├── cli.py                # full CLI
│   ├── api.py                # stdlib REST server
│   ├── service.py            # LoanManagementSystem façade
│   ├── agent.py              # AutonomousLoanAgent
│   ├── assistant.py          # conversational AI
│   ├── scoring.py            # AI credit scoring + PD + factors
│   ├── underwriting.py       # decision engine + adverse action + pricing
│   ├── fraud.py              # fraud & anomaly detection
│   ├── documents.py          # document AI: classify + extract + hash
│   ├── amortization.py       # fixed-rate schedules
│   ├── servicing.py          # origination, payments, DPD, collections
│   ├── notifications.py      # print/log/email(SMTP)/webhook
│   ├── integrations.py       # credit bureau / core banking / OCR (optional)
│   ├── credentials.py        # file-based credential store + masking
│   ├── policy.py             # policy defaults + loader
│   ├── reports.py            # analytics + CSV export
│   ├── audit.py              # append-only audit
│   ├── db.py                 # SQLite schema + access
│   ├── models.py             # data contracts
│   └── ai/                   # AIEngine + LocalAIEngine + LLMClient + prompts
├── tests/test_loan_management.py
└── data/                     # SQLite DB, uploads, outbox (gitignored)
```

---

## 11. Fully automated + "always allow" (authorized)

The shipped `config/policy.json` + `credentials.env` are configured for **full
automation with no human-in-the-loop blocking**, because the operator has
authorized it:

```json
{ "autonomous_mode": true, "enable_human_in_the_loop": false }
```
```ini
ENABLE_HUMAN_IN_THE_LOOP=false
ENABLE_PII_REDACTION=true
```

With this, `python run_loan_ai.py agent` (or `/api/v1/agent/run`) automatically
runs intake → documents → credit → scoring → fraud → underwriting → originate →
disburse → collections for every pending application, and **also runs one cycle
for you** — no prompts. `agent --autonomous` forces it per-run regardless of file.

**What "always allow" does NOT disable (these are integrity, not permissions):**
hard **decline** on prohibited purpose / insufficient income / excessive DTI /
excessive LTV / amount over `max_loan_amount` / invalid term; **fraud**
thresholds (`fraud_manual_review_score`→review, `fraud_decline_score`→decline);
**missing-document** → conditional/review; policy `max_loan_amount` /
`auto_approve_limit` / `max_dti` / `max_ltv_secured`; and **honest reporting**.
Everything is still **fully audited**, **PII-redacted**, **explainable**, and
**visible**; nothing hides actions; you can stop it anytime (Ctrl+C / kill),
revert `autonomous_mode=false` + `enable_human_in_the_loop=true`, or set
`LOAN_AI_API_TOKEN`. *Fully automated ≠ removing compliance or integrity, and
not legal/financial advice.*

```bash
python run_loan_ai.py agent                 # uses autonomous_mode=true
python run_loan_ai.py agent --autonomous    # force
python run_loan_ai.py demo                  # full automated demo + payment + collections + report
```

## 11b. Plug-and-play MCP server (one command, team access)

```bash
python run_mcp_server.py                 # stdio (default; per-person local)
python run_mcp_server.py --http          # shared Streamable-HTTP team server (8765)
.\run_mcp.bat [--http]  ·  ./run_mcp.sh [--http]  ·  python run_loan_ai.py mcp [--http]
```

- MCP `2024-11-05` JSON-RPC 2.0; `initialize`,`ping`,`notifications/*`,`shutdown`,`tools/list`,`tools/call`,`resources/*`,`prompts/*`.
- **Nothing but protocol on stdout** (stdio; logs→stderr); notifications forced `log`.
- **Simple access:** open always-allow; or shared `LOAN_AI_MCP_TOKEN`; or per-person `LOAN_AI_MCP_TOKENS=name:tok,...` (name=audit actor); `X-Team-User`; reuse `LOAN_AI_API_TOKEN`. Secrets in `credentials.env`, never printed. `LOAN_AI_MCP_HOST/PORT`.
- **Plug-and-play config:** `mcp.example.json` (stdio) / `mcp.http.example.json` (HTTP). Full guide `MCP_SERVER.md`.
- **Tools:** `submit_application`,`add_document`,`list_documents`,`process_application`,`get_application`,`list_applications`,`list_pending`,`get_decision`,`approve_application`,`decline_application`,`originate_loan`,`list_loans`,`get_loan`,`get_schedule`,`record_payment`,`payoff`,`run_collections`,`run_agent_cycle`,`chat`,`report_summary`,`audit_log`,`notifications`,`credentials_status`,`amortization_preview`,`score_preview`,`list_policy`.
- **Resources:** `loan://policy`,`loan://credentials`(masked),`loan://report`,`loan://audit`,`loan://schema`. **Prompts:** `underwrite_application`,`explain_decision`,`draft_collection_notice`,`loan_assistant`.
- Fully automated + always-allow for authorized callers; **hard integrity limits + audit still apply** (§11). Not legal/financial advice.

## 12. Recreate the identical project for the future

**One command** (after this project exists once):

```bash
python run_loan_ai.py scaffold /path/to/NewLoanManagementAI        # add --force if non-empty
cd /path/to/NewLoanManagementAI
python run_loan_ai.py init                                         # create credentials + policy + DB
python run_loan_ai.py                                              # one command to run
```

`scaffold` copies the complete `loan_management/` package, `run_loan_ai.py`,
`run.bat`, `run.sh`, `run_mcp_server.py`, `run_mcp.bat`, `run_mcp.sh`,
`mcp.example.json`, `mcp.http.example.json`, `config/policy.json`,
`credentials.example.env`, an empty **always-allow** `credentials.env`,
`LOAN_MANAGEMENT_AI.md`, `MCP_SERVER.md`, `README.md`, `.gitignore`, and
`tests/test_loan_management.py`. It excludes `__pycache__`, `data/`, and any
secrets. The original `credentials.env` is never copied.

Equivalently, since the system is a plain Python package, **copying
`my-agentic-ai/loan_management/` + `run_loan_ai.py` + `run.bat` + `run.sh` +
`config/policy.json` + `credentials.example.env`** to a new folder and running
`python run_loan_ai.py init` recreates it. No external packages are required;
`pip install -e .` / `uv sync` only needed for the legacy FastAPI mode.

### Rebuild checklist
1. Python 3.12+ available.
2. Copy source (or `scaffold`).
3. `python run_loan_ai.py init`.
4. Edit `credentials.env` (optional `LLM_*`, `SMTP_*`, bureau/banking keys; defaults work offline).
5. `python run_loan_ai.py` (or `.\run.bat`).
6. `python -m unittest tests.test_loan_management`.
