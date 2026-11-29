# Deploy on Vercel

**Live:** <https://loan-management-ai.vercel.app> (team `bhavys-projects-42fce7bb`, project `loan-management-ai`).
Open `/` for the **HTML dashboard** (create applications, process, originate, payments, chat, MCP config).
**No hardcoded local paths.** Portable.

```bash
# 1) install CLI (not on every machine): npm i -g vercel   OR   npx vercel@latest
npx vercel login                       # your Vercel account/token
# 2) from repo root:
npx vercel --prod                      # one command → public URL
```
`npx vercel deploy --prod`. `npx vercel env add LOAN_AI_MCP_TOKEN production`.

## Auto-deploy on push (GitHub Actions)

`.github/workflows/deploy-vercel.yml` deploys to production on every push to `main`
(and on manual `workflow_dispatch`), then smoke-tests `/health`, `/api/v1/health`
and `POST /mcp`.

It needs three repo secrets:

```bash
gh secret set VERCEL_TOKEN      --repo BhavyaAppa/Loan-Management-AI
gh secret set VERCEL_ORG_ID     --repo BhavyaAppa/Loan-Management-AI --body team_xxx
gh secret set VERCEL_PROJECT_ID --repo BhavyaAppa/Loan-Management-AI --body prj_xxx
```

This is used because Vercel's **native Git integration** requires installing the
Vercel GitHub App on the repository (browser flow, repo admin). `vercel git connect`
fails with `You need admin or write access to the repository` until that app is
installed. The Actions workflow needs no GitHub App and deploys with the token
alone. If you prefer native integration, install the app here:
<https://github.com/apps/vercel/installations/new> then run
`vercel git connect --yes --scope=bhavys-projects-42fce7bb`.

## What `vercel.json` does
- `@vercel/python` `api/mcp.py` + `api/index.py` serverless.
- Routes `/health`,`/mcp`,`/api/v1/health`,`/api/v1/*`.
- `NOTIFY_DEFAULT_CHANNEL=log`, PII redaction, `LOAN_AI_DATA_DIR=/tmp/loan-ai-data`, portable `/app`-style root detection. `api/requirements.txt` empty (**stdlib-only**).
- **Your team then adds `mcp.http.example.json`** → `https://<your-app>.vercel.app/mcp` + `Authorization: Bearer <LOAN_AI_MCP_TOKEN>` + `X-Team-User`. **No clone/run for end users.**
- **Durable storage:** connect a Blob store (`vercel storage create loan-ai-db --type blob --access private`, then `vercel storage update loan-ai-db --auth token --add-rw-token --yes`). This injects `BLOB_READ_WRITE_TOKEN` + `BLOB_STORE_ID`; the SQLite file is then synced per request.

## Own AI / always-allow / hard limits
`loan-management-ai` own AI; `LLM_PROVIDER=local`. `autonomous_mode=true`,`enable_human_in_the_loop=false`. **Hard policy + audit still apply; not legal/financial advice.** Credentials in `credentials.env`/Vercel env (secrets not printed/committed). 

## Honest Vercel limits (not a capability gap; can't magically remove)
1. **Not a full always-on shared MCP by itself.** Vercel = **stateless serverless**, request→response; my `python run_mcp_server.py --http` `serve_forever` + `ThreadingHTTPServer` is an always-on server. MCP-over-HTTP `POST /mcp` per request works; streaming SSE and heavy concurrency are better on a shared host.
2. **Durability uses a Vercel Blob snapshot (last-write-wins), not a transactional DB.** A Blob store (`loan-ai-db`) is connected, so the SQLite file is pulled before each API/MCP request and pushed after it. Data now survives cold starts and is shared across instances. It is still **snapshot sync**: two simultaneous writers can overwrite each other. For high-concurrency production lending use **hosted Postgres** (my `db.py` is SQLite) **or an always-on shared server**.
3. **CLI/auth not bundled.** Need `npx vercel`, `vercel login`, `VERCEL_TOKEN`/`VERCEL_ORG_ID`/`VERCEL_PROJECT_ID`. Production deploy is automated via `.github/workflows/deploy-vercel.yml`; rotate the token after use. 
4. **Vercel timeout/memory.** `maxDuration` 30s; large agent cycles better always-on. 
5. Hard integrity still can't be turned off; no legal advice; no real LLM/bureau/banking/OCR/SMTP without keys; no production bureau ML. 

**Most robust:** one person `python run_mcp_server.py --http` (or `docker compose up loan-ai-mcp`) on a shared host + token; **or Vercel for the stateless MCP/REST edge + durable DB.**
