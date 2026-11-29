#!/usr/bin/env python3
"""
run_mcp_server.py – One command: plug-and-play MCP server for the Loan
Management Fully AI System. Standard library only.

    python run_mcp_server.py                 # stdio (default; per-person local)
    python run_mcp_server.py --http          # shared Streamable-HTTP team server
    python run_mcp_server.py --http --port 8765
    python run_mcp_server.py --root /path/to/my-agentic-ai

Credentials: credentials.env. Simple team access: set LOAN_AI_MCP_TOKEN
(shared) or LOAN_AI_MCP_TOKENS=name1:tok1,name2:tok2 (per-person; name=audit).
Point any MCP client at it. See docs/MCP_SERVER.md.
"""

from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

def main() -> int:
    p = argparse.ArgumentParser(prog="loan-ai-mcp", description="Loan Management AI – MCP server (one command)")
    p.add_argument("--root", default=ROOT, help="project root (where credentials.env + data/ live)")
    p.add_argument("--http", action="store_true", help="shared Streamable-HTTP server instead of stdio")
    p.add_argument("--host", default=os.environ.get("LOAN_AI_MCP_HOST", "0.0.0.0"))
    p.add_argument("--port", type=int, default=int(os.environ.get("LOAN_AI_MCP_PORT", "8765")))
    p.add_argument("--token", default=os.environ.get("LOAN_AI_MCP_TOKEN"), help="shared Bearer token for HTTP mode")
    p.add_argument("--actor", default="mcp-client", help="default audit actor name")
    p.add_argument("--credentials-file", default=os.environ.get("LOAN_AI_CREDENTIALS_FILE"))
    args = p.parse_args()

    # CRITICAL: nothing but protocol frames on stdout (stdio mode). Logs -> stderr.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

    from loan_management.credentials import ensure_credentials_file, load_credentials
    from loan_management.mcp_server import serve
    from loan_management.service import LoanManagementSystem

    root = os.path.abspath(args.root)
    try:
        ensure_credentials_file(root)
    except Exception:
        pass

    creds = load_credentials(root, args.credentials_file)
    system = LoanManagementSystem(project_root=root, credentials=creds)
    try:
        serve(system, http=args.http, host=args.host, port=args.port, token=args.token, actor=args.actor)
    finally:
        system.close()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
