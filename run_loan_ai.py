#!/usr/bin/env python3
"""
run_loan_ai.py – Single command to run the Loan Management Fully AI System.

    python run_loan_ai.py                 # start API server (default)
    python run_loan_ai.py init            # create credentials.env, policy, DB
    python run_loan_ai.py demo            # end-to-end demo
    python run_loan_ai.py agent           # run autonomous AI agent cycle
    python run_loan_ai.py credentials set LLM_API_KEY sk-...
    python run_loan_ai.py --help

Standard library only – no pip install required. Credentials: credentials.env.
"""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

def main() -> int:
    from loan_management.cli import main as cli_main
    argv = sys.argv[1:]
    # auto-init on first run (non-destructive) unless explicitly `init`
    try:
        from loan_management.credentials import ensure_credentials_file
        from loan_management.policy import write_default_policy
        ensure_credentials_file(ROOT)
        policy_path = os.path.join(ROOT, "config", "policy.json")
        if not os.path.exists(policy_path):
            write_default_policy(policy_path)
    except Exception:
        pass
    # default project root to this script's directory unless --root given
    if not any(a == "--root" or a.startswith("--root=") for a in argv):
        argv = ["--root", ROOT] + argv
    return cli_main(argv)

if __name__ == "__main__":
    raise SystemExit(main())
