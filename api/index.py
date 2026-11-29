"""
Vercel serverless function — REST API (`/api/v1/*`) + health. Reuses
loan_management.api.make_handler. Portable. 

Honest: Vercel serverless is stateless + ephemeral `/tmp`; SQLite-on-/tmp is not
durable/shared. For a durable shared REST/MCP use always-on
`python run_loan_ai.py`/`python run_mcp_server.py --http` or pair Vercel with a
hosted Postgres + set LOAN_AI_DB_PATH. Hard policy + audit still apply.
"""

from __future__ import annotations

import os
import sys

def _system():
    from loan_management.credentials import load_credentials
    from loan_management.service import LoanManagementSystem
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if root not in sys.path:
        sys.path.insert(0, root)
    data_dir = os.environ.get("LOAN_AI_DATA_DIR", "/tmp/loan-ai-data")
    os.makedirs(data_dir, exist_ok=True)
    creds = load_credentials(root)
    creds.values["LOAN_AI_DATA_DIR"] = data_dir
    creds.values["LOAN_AI_DB_PATH"] = os.environ.get("LOAN_AI_DB_PATH", os.path.join(data_dir, "loan_management.db"))
    creds.values["NOTIFY_DEFAULT_CHANNEL"] = "log"
    return LoanManagementSystem(project_root=root, credentials=creds, data_dir=data_dir)

_sys = _system()
_token = os.environ.get("LOAN_AI_API_TOKEN")

from loan_management.api import make_handler  # noqa: E402

_Base = make_handler(_sys, _token)

class handler(_Base):  # noqa: N801 - Vercel requires `handler`
    pass
