# ════════════════════════════════════════════════════════════
# Loan Management Fully AI System — portable, plug-and-play image
# Standard library only; no pip install; no external services required.
# Run:  docker build -t loan-management-ai .
#       docker run -p 8000:8000 -v "$PWD/data:/app/data" loan-management-ai            # REST API
#       docker run -p 8765:8765 loan-management-ai python run_mcp_server.py --http --host 0.0.0.0 --port 8765   # MCP
#       docker run loan-management-ai python run_loan_ai.py demo
# Or:   docker compose up --build
# ════════════════════════════════════════════════════════════
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    PYTHONPATH=/app \
    LOAN_AI_DATA_DIR=/app/data \
    NOTIFY_DEFAULT_CHANNEL=log \
    ENABLE_PII_REDACTION=true

WORKDIR /app

# Portable: no host path baked in. Everything lives under /app; data volume at /app/data.
COPY loan_management ./loan_management
COPY run_loan_ai.py run_mcp_server.py ./
COPY config ./config
COPY credentials.example.env ./
COPY README.md ./
COPY docs/LOAN_MANAGEMENT_AI.md docs/MCP_SERVER.md docs/OWN_AI.md docs/VERCEL.md ./docs/
COPY tests ./tests

# create data dirs; no secrets baked in
RUN mkdir -p /app/data/uploads /app/data/outbox /app/docs && \
    chmod +x run_loan_ai.py run_mcp_server.py || true

EXPOSE 8000 8765
VOLUME ["/app/data"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health').status==200 else 1)" || exit 1

# Single command: start REST API (no-args => serve). No local path hardcoded.
CMD ["python", "run_loan_ai.py"]
