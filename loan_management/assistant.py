"""assistant.py – Conversational AI loan assistant (borrower & officer)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

class LoanAssistant:
    """Stateful conversational wrapper over LoanManagementSystem.chat."""

    def __init__(self, system, application_id: Optional[str] = None, loan_id: Optional[str] = None):
        self.system = system
        self.application_id = application_id
        self.loan_id = loan_id
        self.history: List[Dict[str, str]] = []

    def ask(self, message: str) -> str:
        answer = self.system.chat(message, application_id=self.application_id, loan_id=self.loan_id, history=self.history)
        self.history.append({"role": "user", "content": message})
        self.history.append({"role": "assistant", "content": answer})
        return answer

    def reset(self) -> None:
        self.history.clear()
