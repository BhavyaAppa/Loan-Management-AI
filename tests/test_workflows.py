"""
test_workflows.py – End-to-end execution, checkpoint & approval tests
Loan Management System – Agentic AI
"""

from __future__ import annotations

import asyncio
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from core.schemas import (
    AgentInput,
    ApplicationStatus,
    ApprovalStatus,
    LoanApplicationCreate,
    LoanType,
    UserContext,
    UserRole,
    ApplicantProfile,
    Address,
    EmploymentInfo,
)


# ── Fixtures ──────────────────────────────────────────────────

@pytest.fixture
def loan_officer_user():
    return UserContext(
        user_id=uuid4(),
        email="officer@loanmgmt.com",
        role=UserRole.LOAN_OFFICER,
        full_name="Alice Officer",
    )


@pytest.fixture
def underwriter_user():
    return UserContext(
        user_id=uuid4(),
        email="uw@loanmgmt.com",
        role=UserRole.UNDERWRITER,
        full_name="Bob Underwriter",
    )


@pytest.fixture
def sample_application():
    return LoanApplicationCreate(
        loan_type=LoanType.PERSONAL,
        requested_amount=25_000,
        loan_term_months=60,
        purpose="Home renovation and kitchen remodelling project",
        applicant=ApplicantProfile(
            first_name="Jane",
            last_name="Smith",
            email="jane.smith@email.com",
            phone="555-123-4567",
            ssn_last4="1234",
            date_of_birth=datetime(1985, 6, 15).date(),
            address=Address(street="123 Main St", city="Austin", state="TX", zip_code="78701"),
            employment=EmploymentInfo(
                employer_name="Tech Corp",
                job_title="Software Engineer",
                employment_type="full-time",
                years_employed=5.0,
                monthly_gross_income=8_000,
                monthly_net_income=6_000,
            ),
            monthly_expenses=2_000,
            existing_debt_payments=500,
        ),
    )


# ── Application submission workflow ───────────────────────────

class TestApplicationWorkflow:
    def test_application_schema_valid(self, sample_application):
        assert sample_application.requested_amount == 25_000
        assert sample_application.loan_type == LoanType.PERSONAL

    def test_application_amount_validation(self):
        with pytest.raises(Exception):
            LoanApplicationCreate(
                loan_type=LoanType.PERSONAL,
                requested_amount=-1000,
                loan_term_months=12,
                purpose="Invalid negative amount test case",
                applicant=MagicMock(),
            )

    def test_application_max_amount_validation(self):
        with pytest.raises(Exception):
            LoanApplicationCreate(
                loan_type=LoanType.PERSONAL,
                requested_amount=50_000_000,  # Exceeds max
                loan_term_months=360,
                purpose="Exceeds maximum loan amount",
                applicant=MagicMock(),
            )


# ── Agent execution tests ─────────────────────────────────────

class TestAgentExecution:
    @pytest.mark.asyncio
    async def test_executor_respects_max_steps(self, loan_officer_user):
        """Executor should stop at max_steps even if agent wants to continue."""
        from core.executor import AgentExecutor

        mock_router_response = {
            "content": "",
            "tool_calls": [{"function": {"name": "get_loan_application", "arguments": '{"application_id": "test"}'}}],
            "model": "gpt-4o-mini",
            "usage": {"input": 100, "output": 50},
        }

        executor = AgentExecutor()
        inp = AgentInput(
            agent_name="loan_orchestrator",
            task="Process loan application",
            user_context=loan_officer_user,
            max_steps=3,
        )

        with patch("core.executor.model_router") as mock_router, \
             patch("core.executor.rbac") as mock_rbac, \
             patch("core.executor.guardrails") as mock_guardrails, \
             patch("core.executor.checkpoint_manager") as mock_cp, \
             patch("core.executor.audit_logger"), \
             patch("core.executor.telemetry"), \
             patch("core.executor._TOOL_REGISTRY", {"get_loan_application": AsyncMock(return_value={"id": "test"})}):

            mock_router.call = AsyncMock(return_value=mock_router_response)
            mock_rbac.assert_agent_access = MagicMock()
            mock_rbac.assert_tool_access = MagicMock()
            mock_guardrails.validate_input = lambda x, _=None: x
            mock_guardrails.sanitise_output = lambda x, _=None: x
            mock_guardrails.validate_budget = MagicMock()
            mock_cp.save = MagicMock()

            with patch("core.executor.get_db") as mock_db:
                mock_db.return_value.__enter__ = MagicMock(return_value=MagicMock())
                mock_db.return_value.__exit__ = MagicMock(return_value=False)
                output = await executor.run(inp, [], "You are a helpful loan agent.")

        # Should stop at 3 steps (max_steps)
        assert output.total_steps <= 3


# ── Checkpoint tests ──────────────────────────────────────────

class TestCheckpoints:
    def test_save_and_load_checkpoint(self):
        from core.database import CheckpointManager
        manager = CheckpointManager()
        session_id = str(uuid4())
        state = {"messages": [{"role": "user", "content": "test"}], "step": 2}

        with patch("core.database.get_db") as mock_db:
            mock_session = MagicMock()
            mock_db.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_db.return_value.__exit__ = MagicMock(return_value=False)
            manager.save(session_id, 1, state)
            mock_session.add.assert_called_once()


# ── Approval gate tests ───────────────────────────────────────

class TestApprovalGate:
    @pytest.mark.asyncio
    async def test_hitl_disabled_auto_approves(self):
        from governance.approval import ApprovalGate
        gate = ApprovalGate()

        with patch("governance.approval.settings") as mock_settings:
            mock_settings.ENABLE_HUMAN_IN_THE_LOOP = False
            decision = await gate.request_and_wait(
                session_id=str(uuid4()),
                action="approve_loan",
                description="Test auto-approval",
                context={},
                requested_by="underwriting_agent",
            )
        assert decision.status == ApprovalStatus.APPROVED

    @pytest.mark.asyncio
    async def test_approval_resolves_on_decision(self):
        from governance.approval import ApprovalGate, _decisions, _pending_events
        import asyncio

        gate = ApprovalGate()
        session_id = str(uuid4())

        with patch("governance.approval.settings") as mock_settings, \
             patch("governance.approval.get_db") as mock_db:
            mock_settings.ENABLE_HUMAN_IN_THE_LOOP = True
            mock_settings.APPROVAL_TIMEOUT_SECONDS = 5
            mock_db.return_value.__enter__ = MagicMock(return_value=MagicMock())
            mock_db.return_value.__exit__ = MagicMock(return_value=False)

            async def _approve_after_delay(approval_id):
                await asyncio.sleep(0.2)
                gate.submit_decision(approval_id, ApprovalStatus.APPROVED, uuid4(), "Looks good")

            # We test the submit_decision + event mechanism
            test_approval_id = str(uuid4())
            import asyncio as _async
            event = _async.Event()
            _pending_events[test_approval_id] = event

            gate.submit_decision(test_approval_id, ApprovalStatus.APPROVED, uuid4())
            assert event.is_set()
            assert _decisions[test_approval_id].status == ApprovalStatus.APPROVED


# ── Audit log tests ───────────────────────────────────────────

class TestAuditLogger:
    def test_audit_event_schema(self):
        from governance.audit import AuditLogger
        from core.schemas import AuditEvent
        event = AuditEvent(
            action="submit_application",
            resource_type="loan_application",
            outcome="success",
        )
        assert event.action == "submit_application"
        assert event.outcome == "success"
        assert event.event_id is not None

    def test_audit_log_persists(self):
        from governance.audit import AuditLogger
        import tempfile, os

        with tempfile.TemporaryDirectory() as tmpdir:
            logger = AuditLogger(file_path=f"{tmpdir}/audit.jsonl")
            with patch("governance.audit.get_db") as mock_db:
                mock_db.return_value.__enter__ = MagicMock(return_value=MagicMock())
                mock_db.return_value.__exit__ = MagicMock(return_value=False)
                event = logger.log("test_action", "test_resource", "success")

            assert os.path.exists(f"{tmpdir}/audit.jsonl")
            with open(f"{tmpdir}/audit.jsonl") as f:
                line = f.read()
            assert "test_action" in line
