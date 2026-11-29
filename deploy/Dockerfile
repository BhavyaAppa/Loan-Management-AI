# ============================================================
# Dockerfile – Multi-stage container build (frontend + Python runtime)
# Loan Management System – Agentic AI
# ============================================================

# ────────────────────────────────────────────────────────────
# Stage 1: Frontend builder
# ────────────────────────────────────────────────────────────
FROM node:20-alpine AS frontend-builder

WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci --frozen-lockfile

COPY frontend/ .
RUN npm run build

# ────────────────────────────────────────────────────────────
# Stage 2: Python dependency installer (using uv)
# ────────────────────────────────────────────────────────────
FROM python:3.12-slim AS python-deps

WORKDIR /app

# Install uv for fast dependency resolution
RUN pip install --no-cache-dir uv==0.4.0

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# ────────────────────────────────────────────────────────────
# Stage 3: Final runtime image
# ────────────────────────────────────────────────────────────
FROM python:3.12-slim AS runtime

# Security: non-root user
RUN groupadd --gid 1001 appgroup && \
    useradd --uid 1001 --gid appgroup --no-create-home appuser

WORKDIR /app

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy Python virtualenv from deps stage
COPY --from=python-deps /app/.venv /app/.venv

# Copy application source
COPY --chown=appuser:appgroup . .

# Copy built frontend static files
COPY --from=frontend-builder --chown=appuser:appgroup /app/frontend/.next ./frontend/.next
COPY --from=frontend-builder --chown=appuser:appgroup /app/frontend/public ./frontend/public

# Create data directories
RUN mkdir -p /app/data/logs /app/data/chroma && \
    chown -R appuser:appgroup /app/data

USER appuser

# Activate venv
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH="/app"
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:8000/api/v1/health || exit 1

EXPOSE 8000

CMD ["python", "run.py", "--mode", "api"]
