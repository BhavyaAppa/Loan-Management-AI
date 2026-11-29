"""
approval.py – Human-in-the-loop pause/resume gate for sensitive actions
Loan Management System – Agentic AI
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, Optional
from uuid import UUID, uuid4

from core.database import ApprovalRequestORM, get_db
from core.schemas import ApprovalDecision, ApprovalRequest, ApprovalStatus, UserContext, UserRole
from config.settings import settings
from governance.rbac import rbac

logger = logging.getLogger(__name__)

# ── In-memory event store for real-time resume ───────────────
# Production: replace with Redis pub/sub or DB polling
_pending_events: Dict[str, asyncio.Event] = {}
_decisions: Dict[str, ApprovalDecision] = {}


class ApprovalGate:
    """
    Pauses agent execution and waits for a human approver to decide.

    Usage inside an agent tool:
        decision = await approval_gate.request_and_wait(
            session_id=session_id,
            action="approve_loan",
            description="Approve \$500,000 home loan for John Doe",
            context={"application_id": "...", "risk_score": 72},
            requested_by="underwriting_agent",
            required_role=UserRole.LOAN_MANAGER,
        )
        if decision.status != ApprovalStatus.APPROVED:
            raise PermissionError("Loan approval was rejected or timed out.")
    """

    async def request_and_wait(
        self,
        session_id: str,
        action: str,
        description: str,
        context: Dict[str, Any],
        requested_by: str,
        required_role: UserRole = UserRole.LOAN_MANAGER,
        timeout_seconds: Optional[int] = None,
    ) -> ApprovalDecision:
        """Create approval request and block until a human decides or timeout."""
        if not settings.ENABLE_HUMAN_IN_THE_LOOP:
            logger.warning("HITL disabled – auto-approving action: %s", action)
            return ApprovalDecision(
                approval_id=uuid4(),
                status=ApprovalStatus.APPROVED,
                decided_by=UUID(int=0),
                decision_note="Auto-approved (HITL disabled)",
            )

        approval_id = str(uuid4())
        expires_at = datetime.utcnow() + timedelta(
            seconds=timeout_seconds or settings.APPROVAL_TIMEOUT_SECONDS
        )

        # Persist to DB
        req = ApprovalRequest(
            approval_id=UUID(approval_id),
            session_id=UUID(session_id),
            action=action,
            description=description,
            requested_by=requested_by,
            context=context,
            required_role=required_role,
            expires_at=expires_at,
        )
        self._persist_request(req)

        # Create asyncio event to wait on
        event = asyncio.Event()
        _pending_events[approval_id] = event

        logger.info(
            "HITL: waiting for approval [%s] action=%s required_role=%s timeout=%ss",
            approval_id,
            action,
            required_role.value,
            timeout_seconds or settings.APPROVAL_TIMEOUT_SECONDS,
        )

        # Wait with timeout
        try:
            await asyncio.wait_for(
                event.wait(),
                timeout=timeout_seconds or settings.APPROVAL_TIMEOUT_SECONDS,
            )
            decision = _decisions.get(approval_id)
            if decision:
                self._persist_decision(approval_id, decision)
                logger.info("HITL: approval [%s] decided: %s", approval_id, decision.status)
                return decision
        except asyncio.TimeoutError:
            logger.warning("HITL: approval [%s] timed out", approval_id)
            timed_out = ApprovalDecision(
                approval_id=UUID(approval_id),
                status=ApprovalStatus.TIMED_OUT,
                decided_by=UUID(int=0),
                decision_note="Approval request timed out",
            )
            self._persist_decision(approval_id, timed_out)
            return timed_out
        finally:
            _pending_events.pop(approval_id, None)

        return ApprovalDecision(
            approval_id=UUID(approval_id),
            status=ApprovalStatus.TIMED_OUT,
            decided_by=UUID(int=0),
        )

    def submit_decision(
        self,
        approval_id: str,
        status: ApprovalStatus,
        decided_by: UUID,
        note: Optional[str] = None,
    ) -> None:
        """Called by the approver (via API) to unblock the waiting agent."""
        decision = ApprovalDecision(
            approval_id=UUID(approval_id),
            status=status,
            decided_by=decided_by,
            decision_note=note,
        )
        _decisions[approval_id] = decision

        event = _pending_events.get(approval_id)
        if event:
            event.set()
        else:
            logger.warning("No waiting event found for approval %s – might have timed out", approval_id)

    def get_pending(self, role: Optional[UserRole] = None) -> list[Dict[str, Any]]:
        """Return all pending approvals (optionally filtered by required role)."""
        with get_db() as db:
            query = db.query(ApprovalRequestORM).filter_by(status="pending")
            rows = query.all()
        result = []
        for row in rows:
            if role and row.required_role != role.value:
                continue
            result.append({
                "approval_id": row.id,
                "action": row.action,
                "description": row.description,
                "requested_by": row.requested_by,
                "required_role": row.required_role,
                "created_at": row.created_at.isoformat(),
                "expires_at": row.expires_at.isoformat() if row.expires_at else None,
                "context": row.context_data,
            })
        return result

    # ── Private helpers ───────────────────────────────────────

    def _persist_request(self, req: ApprovalRequest) -> None:
        with get_db() as db:
            orm = ApprovalRequestORM(
                id=str(req.approval_id),
                session_id=str(req.session_id),
                action=req.action,
                description=req.description,
                requested_by=req.requested_by,
                context_data=req.context,
                required_role=req.required_role.value,
                status="pending",
                expires_at=req.expires_at,
            )
            db.add(orm)

    def _persist_decision(self, approval_id: str, decision: ApprovalDecision) -> None:
        with get_db() as db:
            row = db.query(ApprovalRequestORM).filter_by(id=approval_id).first()
            if row:
                row.status = decision.status.value
                row.decided_by = str(decision.decided_by)
                row.decision_note = decision.decision_note
                row.decided_at = decision.decided_at


# Singleton
approval_gate = ApprovalGate()
