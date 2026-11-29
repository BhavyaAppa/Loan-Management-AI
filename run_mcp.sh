#!/bin/sh
# One command: plug-and-play MCP server (Loan Management Fully AI System)
#   ./run_mcp.sh            -> stdio
#   ./run_mcp.sh --http     -> shared team HTTP server (port 8765)
set -e
cd "$(dirname "$0")"
if command -v python3 >/dev/null 2>&1; then PY=python3; else PY=python; fi
exec "$PY" run_mcp_server.py "$@"
