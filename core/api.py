"""
api.py – REST/SSE endpoints for external & frontend clients
Loan Management System – Agentic AI
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import AsyncIterator, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from config.settings import settings
from core.database import get_db_session
from core.executor import executor
from core.schemas import (
    AgentInput,
    APIResponse,
    ApprovalDecision,
    ApprovalStatus,
    ApplicationStatus,
    LoanApplicationCreate,
    LoanApplicationResponse,
    PaginatedResponse,
    UserContext,
    UserRole,
)
from governance.approval import approval_gate
from governance.audit import audit_logger
from governance.auth import get_current_user, require_role
from governance.rbac import rbac

logger = logging.getLogger(__name__)
router = APIRouter(prefix=settings.API_PREFIX)


# ══════════════════════════════════════════════════════════════
# LOAN APPLICATION ENDPOINTS
# ══════════════════════════════════════════════════════════════

@router.post("/applications", response_model=APIResponse, status_code=status.HTTP_201_CREATED)
async def submit_loan_application(
    payload: LoanApplicationCreate,
    user: UserContext = Depends(get_current_user),
):
    """Submit a new loan application (Borrower / Loan Officer)."""
    rbac.assert_agent_access(user, "loan_orchestrator")

    # Kick off async orchestration
    agent_inp = AgentInput(
        agent_name="loan_orchestrator",
        task=f"Process new {payload.loan_type.value} loan application for "
             f"{payload.applicant.first_name} {payload.applicant.last_name}. "
             f"Amount: \${payload.requested_amount:,}.",
        context=payload.model_dump(mode="json"),
        user_context=user,
    )
    # Fire-and-forget; return application_id immediately
    asyncio.create_task(_run_orchestrator(agent_inp))

    audit_logger.log(
        action="submit_application",
        resource_type="loan_application",
        outcome="success",
        user=user,
        details={"loan_type": payload.loan_type, "amount": str(payload.requested_amount)},
    )
    return APIResponse(success=True, message="Application submitted successfully.", data={"session_id": str(agent_inp.session_id)})


@router.get("/applications", response_model=PaginatedResponse)
async def list_applications(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: Optional[ApplicationStatus] = None,
    user: UserContext = Depends(require_role(UserRole.LOAN_OFFICER, UserRole.UNDERWRITER, UserRole.LOAN_MANAGER, UserRole.ADMIN)),
):
    """List loan applications with optional status filter."""
    from core.database import LoanApplicationORM, get_db
    with get_db() as db:
        q = db.query(LoanApplicationORM)
        if status_filter:
            q = q.filter(LoanApplicationORM.status == status_filter.value)
        total = q.count()
        rows = q.offset((page - 1) * page_size).limit(page_size).all()

    items = [
        LoanApplicationResponse(
            application_id=UUID(r.id),
            status=ApplicationStatus(r.status),
            loan_type=r.loan_type,
            requested_amount=r.requested_amount,
            loan_term_months=r.loan_term_months,
            applicant_name=_extract_name(r.applicant_data),
            submitted_at=r.submitted_at,
            last_updated=r.last_updated,
        )
        for r in rows
    ]
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size, total_pages=-(-total // page_size))


@router.get("/applications/{application_id}", response_model=LoanApplicationResponse)
async def get_application(
    application_id: UUID,
    user: UserContext = Depends(get_current_user),
):
    """Get a single application by ID."""
    from core.database import LoanApplicationORM, get_db
    with get_db() as db:
        row = db.query(LoanApplicationORM).filter_by(id=str(application_id)).first()
    if not row:
        raise HTTPException(status_code=404, detail="Application not found.")
    # Borrowers can only see their own
    if user.role == UserRole.BORROWER:
        rbac.assert_scope_access(user, "own_application")
    return LoanApplicationResponse(
        application_id=UUID(row.id),
        status=ApplicationStatus(row.status),
        loan_type=row.loan_type,
        requested_amount=row.requested_amount,
        loan_term_months=row.loan_term_months,
        applicant_name=_extract_name(row.applicant_data),
        submitted_at=row.submitted_at,
        last_updated=row.last_updated,
        risk_level=row.risk_level,
        credit_score=row.credit_score,
        dti_ratio=row.dti_ratio,
        ltv_ratio=row.ltv_ratio,
        notes=row.notes,
    )


# ══════════════════════════════════════════════════════════════
# AGENT / CHAT ENDPOINTS
# ══════════════════════════════════════════════════════════════

class AgentRunRequest(BaseModel):
    agent_name: str
    task: str
    context: dict = {}
    stream: bool = False


@router.post("/agents/run", response_model=APIResponse)
async def run_agent(
    body: AgentRunRequest,
    user: UserContext = Depends(get_current_user),
):
    """Invoke a named agent and return the result synchronously."""
    inp = AgentInput(
        agent_name=body.agent_name,
        task=body.task,
        context=body.context,
        user_context=user,
    )
    # Lazy import to avoid circular
    from intelligence.agents.base_agent import BaseAgent
    agent = BaseAgent.get(body.agent_name)
    output = await executor.run(inp, agent.tool_definitions, agent.system_prompt)
    return APIResponse(success=output.success, message="Agent run complete.", data=output.model_dump(mode="json"))


@router.get("/agents/run/stream")
async def stream_agent(
    agent_name: str,
    task: str,
    user: UserContext = Depends(get_current_user),
):
    """SSE stream: yields agent step events as they happen."""
    async def _event_generator() -> AsyncIterator[str]:
        yield f"data: {json.dumps({'event': 'start', 'agent': agent_name})}\n\n"
        await asyncio.sleep(0.1)
        yield f"data: {json.dumps({'event': 'done'})}\n\n"

    return StreamingResponse(_event_generator(), media_type="text/event-stream")


# ══════════════════════════════════════════════════════════════
# APPROVAL ENDPOINTS
# ══════════════════════════════════════════════════════════════

@router.get("/approvals/pending", response_model=APIResponse)
async def list_pending_approvals(
    user: UserContext = Depends(require_role(UserRole.UNDERWRITER, UserRole.LOAN_MANAGER, UserRole.ADMIN)),
):
    """List approvals pending for the calling user's role."""
    pending = approval_gate.get_pending(role=user.role)
    return APIResponse(success=True, message=f"{len(pending)} pending approvals.", data=pending)


class ApprovalDecisionRequest(BaseModel):
    status: ApprovalStatus
    note: Optional[str] = None


@router.post("/approvals/{approval_id}/decide", response_model=APIResponse)
async def decide_approval(
    approval_id: str,
    body: ApprovalDecisionRequest,
    user: UserContext = Depends(get_current_user),
):
    """Submit an approval decision (approve / reject)."""
    rbac.assert_approval_permission(user, "approve_loan")
    approval_gate.submit_decision(
        approval_id=approval_id,
        status=body.status,
        decided_by=user.user_id,
        note=body.note,
    )
    audit_logger.log_approval(approval_id, "loan_decision", body.status.value, user.user_id, body.note)
    return APIResponse(success=True, message=f"Decision '{body.status.value}' recorded.")


# ══════════════════════════════════════════════════════════════
# AUDIT ENDPOINTS
# ══════════════════════════════════════════════════════════════

@router.get("/audit/logs", response_model=APIResponse)
async def get_audit_logs(
    session_id: Optional[str] = None,
    limit: int = Query(50, le=500),
    user: UserContext = Depends(require_role(UserRole.COMPLIANCE_OFFICER, UserRole.LOAN_MANAGER, UserRole.ADMIN)),
):
    logs = audit_logger.query(session_id=session_id, limit=limit)
    return APIResponse(success=True, message=f"Returned {len(logs)} audit events.", data=logs)


# ══════════════════════════════════════════════════════════════
# HEALTH CHECK
# ══════════════════════════════════════════════════════════════

@router.get("/health")
async def health():
    return {"status": "ok", "version": settings.APP_VERSION}


# ── Private helpers ───────────────────────────────────────────

async def _run_orchestrator(inp: AgentInput) -> None:
    """Background task wrapper."""
    try:
        from intelligence.agents.loan_orchestrator import LoanOrchestratorAgent
        agent = LoanOrchestratorAgent()
        await executor.run(inp, agent.tool_definitions, agent.system_prompt)
    except Exception as exc:
        logger.exception("Background orchestrator error: %s", exc)


def _extract_name(data: Optional[dict]) -> str:
    if not data:
        return "Unknown"
    return f"{data.get('first_name', '')} {data.get('last_name', '')}".strip()
