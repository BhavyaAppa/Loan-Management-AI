#!/bin/sh
# ──────────────────────────────────────────────────────────────────────
# Single-command runner for the Loan Management Fully AI System (POSIX)
# Usage: ./run.sh            (start API server)
#        ./run.sh demo       (end-to-end demo)
#        ./run.sh init
#        ./run.sh agent
#        ./run.sh credentials set KEY VALUE
# ──────────────────────────────────────────────────────────────────────
set -e
cd "$(dirname "$0")"

if command -v python3 >/dev/null 2>&1; then PY=python3; else PY=python; fi
exec "$PY" run_loan_ai.py "$@"
