"""
agent.py – Fully-autonomous AI loan agent.

A bounded agent loop: find pending applications, run the full AI underwriting
pipeline, auto-originate when policy allows (autonomous_mode + not requiring
human review), otherwise queue for human review; run collections; write an
append-only audit trail. In autonomous mode it still honors hard policy limits,
fraud thresholds, prohibited purposes, and never bypasses compliance guardrails.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ._util import safe_float
from .models import ApplicationStatus, Decision

class AutonomousLoanAgent:
    """Autonomous agent operating on a LoanManagementSystem."""

    def __init__(self, system):
        self.system = system
        self.engine = system.engine

    # ── planning ──────────────────────────────────────────
    def plan(self, task: str, state: Optional[Dict[str, Any]] = None) -> List[str]:
        return self.engine.plan_agentic_steps(task, state or {})

    # ── main loop ─────────────────────────────────────────
    def run_cycle(self, actor: str = "ai-agent", limit: Optional[int] = None) -> Dict[str, Any]:
        db = self.system.db
        autonomous = bool(self.system.policy.get("autonomous_mode", False))

        pending_statuses = [ApplicationStatus.SUBMITTED.value, ApplicationStatus.DOCUMENT_REVIEW.value]
        placeholders = ",".join("?" for _ in pending_statuses)
        pending = db.query(
            f"SELECT id FROM applications WHERE status IN ({placeholders}) ORDER BY created_at", pending_statuses
        )
        if limit:
            pending = pending[:limit]

        processed: List[Dict[str, Any]] = []
        originated: List[Dict[str, Any]] = []
        manual_review: List[str] = []
        declined: List[str] = []
        errors: List[Dict[str, Any]] = []

        for row in pending:
            app_id = row["id"]
            try:
                result = self.system.process_application(app_id, actor=actor)
                decision = result["decision"]["decision"]
                requires_human = result["requires_human_review"]
                entry = {
                    "application_id": app_id, "decision": decision, "score": result["decision"]["score"],
                    "fraud_score": result["fraud"]["score"], "human_review": requires_human,
                    "explanation": result["explanation"], "engine": result["engine"],
                }
                processed.append(entry)

                if decision == Decision.DECLINE.value:
                    declined.append(app_id)
                elif requires_human or not autonomous:
                    manual_review.append(app_id)
                elif decision in (Decision.APPROVE.value, Decision.CONDITIONALLY_APPROVE.value):
                    # autonomous origination (only when no human review required + policy allows)
                    if decision == Decision.CONDITIONALLY_APPROVE.value and result["documents"]["missing"]:
                        manual_review.append(app_id)
                    else:
                        try:
                            o = self.system.originate(app_id, actor=actor)
                            originated.append({"application_id": app_id, "loan_id": o["loan_id"]})
                        except Exception as exc:
                            errors.append({"application_id": app_id, "stage": "originate", "error": str(exc)})
                            manual_review.append(app_id)
                else:
                    manual_review.append(app_id)
            except Exception as exc:  # never let one app break the batch
                errors.append({"application_id": app_id, "stage": "process", "error": str(exc)})

        # servicing: run collections across the book
        try:
            collections = self.system.run_collections()
        except Exception as exc:
            collections = []
            errors.append({"stage": "collections", "error": str(exc)})

        return {
            "mode": "autonomous" if autonomous else "supervised",
            "engine": self.system.engine_name,
            "pending_found": len(pending),
            "processed": processed,
            "originated": originated,
            "manual_review": manual_review,
            "declined": declined,
            "collections": collections,
            "errors": errors,
        }
