#!/bin/sh
# One-command run (any system, no hardcoded path).
#   sh deploy/one-command.sh [mcp|mcp-http|demo|api]
set -e
cd "$(dirname "$0")/.."
if command -v python3 >/dev/null 2>&1; then PY=python3; else PY=python; fi
MODE="${1:-api}"
case "$MODE" in
  mcp)      exec "$PY" run_mcp_server.py ;;
  mcp-http) exec "$PY" run_mcp_server.py --http ;;
  demo)     exec "$PY" run_loan_ai.py demo ;;
  api|*)    exec "$PY" run_loan_ai.py ;;
esac
