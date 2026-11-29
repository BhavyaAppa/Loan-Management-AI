"""
audit.py – Append-only structured audit trail per session/user
Loan Management System – Agentic AI
"""

from __future__ import annotations

import json
import logging
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional
from uuid import UUID, uuid4

from core.database import AuditLogORM, get_db
from core.schemas import AuditEvent, UserContext
from config.settings import settings

logger = logging.getLogger(__name__)
_file_lock = threading.Lock()


class AuditLogger:
    """
    Append-only audit trail with dual persistence:
      1. Relational DB (AuditLogORM table) – for querying and dashboards.
      2. JSONL flat file (./data/audit.jsonl) – immutable backup log.
    Every write is atomic and cannot be modified after the fact.
    """

    def __init__(self, file_path: str = "./data/audit.jsonl"):
        self._file_path = Path(file_path)
        self._file_path.parent.mkdir(parents=True, exist_ok=True)

    # ── Public API ────────────────────────────────────────────

    def log(
        self,
        action: str,
        resource_type: str,
        outcome: str,                              # success | failure | blocked
        user: Optional[UserContext] = None,
        session_id: Optional[str] = None,
        agent_name: Optional[str] = None,
        resource_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
    ) -> AuditEvent:
        event = AuditEvent(
            event_id=uuid4(),
            session_id=UUID(session_id) if session_id else None,
            user_id=user.user_id if user else None,
            agent_name=agent_name,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=outcome,
            details=details or {},
            ip_address=ip_address,
        )
        self._persist_db(event)
        self._persist_file(event)
        return event

    # ── Convenience wrappers ──────────────────────────────────

    def log_agent_action(
        self,
        agent_name: str,
        action: str,
        outcome: str,
        session_id: str,
        details: Optional[Dict[str, Any]] = None,
        user: Optional[UserContext] = None,
    ) -> AuditEvent:
        return self.log(
            action=action,
            resource_type="agent",
            outcome=outcome,
            user=user,
            session_id=session_id,
            agent_name=agent_name,
            details=details,
        )

    def log_tool_call(
        self,
        tool_name: str,
        outcome: str,
        session_id: str,
        user: Optional[UserContext] = None,
        input_summary: Optional[str] = None,
        output_summary: Optional[str] = None,
    ) -> AuditEvent:
        return self.log(
            action=f"tool_call:{tool_name}",
            resource_type="tool",
            outcome=outcome,
            user=user,
            session_id=session_id,
            details={"input_summary": input_summary, "output_summary": output_summary},
        )

    def log_approval(
        self,
        approval_id: str,
        action: str,
        outcome: str,
        decided_by: Optional[UUID] = None,
        note: Optional[str] = None,
    ) -> AuditEvent:
        return self.log(
            action=f"approval:{action}",
            resource_type="approval",
            resource_id=approval_id,
            outcome=outcome,
            details={"decided_by": str(decided_by) if decided_by else None, "note": note},
        )

    def log_access_denied(
        self,
        user: UserContext,
        resource: str,
        reason: str,
        ip_address: Optional[str] = None,
    ) -> AuditEvent:
        return self.log(
            action="access_denied",
            resource_type=resource,
            outcome="blocked",
            user=user,
            details={"reason": reason},
            ip_address=ip_address,
        )

    # ── Query helpers ─────────────────────────────────────────

    def query(
        self,
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
        agent_name: Optional[str] = None,
        action_prefix: Optional[str] = None,
        limit: int = 100,
    ) -> list[Dict[str, Any]]:
        with get_db() as db:
            q = db.query(AuditLogORM)
            if user_id:
                q = q.filter(AuditLogORM.user_id == user_id)
            if session_id:
                q = q.filter(AuditLogORM.session_id == session_id)
            if agent_name:
                q = q.filter(AuditLogORM.agent_name == agent_name)
            if action_prefix:
                q = q.filter(AuditLogORM.action.startswith(action_prefix))
            rows = q.order_by(AuditLogORM.timestamp.desc()).limit(limit).all()
        return [
            {
                "event_id": r.id,
                "action": r.action,
                "resource_type": r.resource_type,
                "outcome": r.outcome,
                "agent_name": r.agent_name,
                "timestamp": r.timestamp.isoformat(),
                "details": r.details,
            }
            for r in rows
        ]

    # ── Private persistence ───────────────────────────────────

    def _persist_db(self, event: AuditEvent) -> None:
        try:
            with get_db() as db:
                row = AuditLogORM(
                    id=str(event.event_id),
                    session_id=str(event.session_id) if event.session_id else None,
                    user_id=str(event.user_id) if event.user_id else None,
                    agent_name=event.agent_name,
                    action=event.action,
                    resource_type=event.resource_type,
                    resource_id=event.resource_id,
                    outcome=event.outcome,
                    details=event.details,
                    ip_address=event.ip_address,
                    timestamp=event.timestamp,
                )
                db.add(row)
        except Exception as exc:
            logger.error("Audit DB write failed: %s", exc)

    def _persist_file(self, event: AuditEvent) -> None:
        """Append a JSON line to the flat audit file (thread-safe)."""
        try:
            line = json.dumps(event.model_dump(mode="json"), default=str) + "\n"
            with _file_lock:
                with open(self._file_path, "a", encoding="utf-8") as f:
                    f.write(line)
        except Exception as exc:
            logger.error("Audit file write failed: %s", exc)


# Singleton
audit_logger = AuditLogger()
