# Deploy — one command, any system

**No hardcoded local paths. No `pip install`. No external services.**

## A) Run anywhere (no Docker)
```bash
git clone https://github.com/BhavyaAppa/Loan-Management-AI.git && cd Loan-Management-AI
python run_loan_ai.py                       # one command -> REST API :8000
python run_mcp_server.py                    # one command -> MCP stdio
python run_mcp_server.py --http             # one command -> shared MCP :8765
python run_loan_ai.py scaffold <dest>       # create identical project anywhere
```
Windows `.\run.bat` / `.\run_mcp.bat`; POSIX `./run.sh` / `./run_mcp.sh`; `py -3` / `python` / `python3`.
Credentials `credentials.env`; `LOAN_AI_CREDENTIALS_FILE`; env overrides. SQLite `data/`. 27 tests.

## B) One-command Docker deploy
```bash
git clone https://github.com/BhavyaAppa/Loan-Management-AI.git && cd Loan-Management-AI
docker compose up --build                   # REST :8000 + MCP :8765
```
- `docker compose up loan-ai` (REST only) · `docker compose up loan-ai-mcp` (MCP only)
- `docker build -t loan-management-ai .`
- `docker run -p 8000:8000 -v "$PWD/data:/app/data" loan-management-ai`
- `docker run -p 8765:8765 loan-management-ai python run_mcp_server.py --http --host 0.0.0.0 --port 8765`
- `docker run --rm loan-management-ai python run_loan_ai.py demo`
- `docker run --rm loan-management-ai python -m unittest tests.test_loan_management`

**Portable:** image workdir `/app`; data volume `/app/data`; no host path baked in; credentials via `credentials.env` (gitignored, not in image), `env_file`, `volumes`, or env; `LOAN_AI_CREDENTIALS_FILE`. Secrets never printed/logged/committed.

## C) GitHub repo
`https://github.com/BhavyaAppa/Loan-Management-AI` (pushed `main`).
REST `/api/v1`, MCP `2024-11-05`, `mcp.example.json`, `mcp.http.example.json`.
Fully-automated + always-allow; hard integrity + audit; **not legal/financial advice**.
