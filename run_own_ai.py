#!/usr/bin/env python3
"""
run_own_ai.py – ONE COMMAND: this project's own AI (no external LLM required).

    python run_own_ai.py            # status + what's available
    python run_own_ai.py train      # train self-contained credit model on your book -> data/own_ai_model.json
    python run_own_ai.py score ...   # score a hypothetical application
    python run_own_ai.py ...         # forwards to `python run_loan_ai.py ...`

Standard library only. Credentials in credentials.env. `LLM_PROVIDER=local`.
Not legal/financial advice. Numeric scoring is transparent; hard policy + audit always apply.
"""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass
    argv = sys.argv[1:]
    if not argv:
        from loan_management.ai.own_ai import LoanManagementAI
        ai = LoanManagementAI(model_path=os.path.join(ROOT, "data", "own_ai_model.json"))
        print("🧠 Loan Management Fully AI System — this project's OWN AI (no external LLM required)")
        print("   engine:", ai.name)
        print("   self-trained OwnCreditModel:", (ai.model.trained_on if ai.model else 0), "samples",
              ("loaded" if ai.model else "not trained -> transparent scorer"), )
        print("   credentials: credentials.env ; LLM_PROVIDER=local ; hard policy + audit always apply")
        print("   commands: own-ai | own-ai-train | train | score | agent | mcp | demo ...")
        print("   `python run_own_ai.py train` to self-train; `python run_own_ai.py ...` forwards to run_loan_ai.py")
        return 0
    from loan_management.cli import main as cli_main
    if not any(a == "--root" or a.startswith("--root=") for a in argv):
        argv = ["--root", ROOT] + argv
    return cli_main(argv)

if __name__ == "__main__":
    raise SystemExit(main())
