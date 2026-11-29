#!/bin/sh
# Clone + run, any system. No hardcoded path. No pip install.
set -e
REPO="${LOAN_AI_REPO:-https://github.com/BhavyaAppa/Loan-Management-AI.git}"
DEST="${1:-Loan-Management-AI}"
if [ ! -d "$DEST" ]; then git clone "$REPO" "$DEST"; fi
cd "$DEST"
if command -v python3 >/dev/null 2>&1; then PY=python3; else PY=python; fi
"$PY" run_loan_ai.py init
echo "Run:  cd $DEST && $PY run_loan_ai.py   (or: sh deploy/one-command.sh)"
