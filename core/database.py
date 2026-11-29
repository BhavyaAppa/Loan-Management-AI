"""
database.py – Relational DB engine, session state & checkpoints
Loan Management System – Agentic AI
"""

from __future__ import annotations

import json
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime
from typing import Any, AsyncGenerator, Dict, Generator, Optional
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    create_engine,
    event,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import Session, sessionmaker

from config.settings import settings

# ── SQLAlchemy Base ───────────────────────────────────────────
Base = declarative_base()


# ── ORM Models ────────────────────────────────────────────────

class LoanApplicationORM(Base):
    __tablename__ = "loan_applications"

    id = Column(String(36), primary_key=True)
    status = Column(String(50), nullable=False, default="draft")
    loan_type = Column(String(50), nullable=False)
    requested_amount = Column(Float, nullable=False)
    loan_term_months = Column(Integer, nullable=False)
    purpose = Column(Text)
    applicant_data = Column(JSON)        # serialized ApplicantProfile
    co_applicant_data = Column(JSON)
    risk_level = Column(String(20))
    credit_score = Column(Integer)
    dti_ratio = Column(Float)
    ltv_ratio = Column(Float)
    assigned_officer_id = Column(String(36))
    notes = Column(Text)
    submitted_at = Column(DateTime, default=datetime.utcnow)
    last_updated = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)


class AgentSessionORM(Base):
    __tablename__ = "agent_sessions"

    id = Column(String(36), primary_key=True)
    agent_name = Column(String(100), nullable=False)
    user_id = Column(String(36), nullable=False)
    task = Column(Text)
    status = Column(String(50), default="running")     # running | completed | failed | paused
    steps = Column(JSON, default=list)
    total_tokens = Column(Integer, default=0)
    total_cost_usd = Column(Float, default=0.0)
    result = Column(JSON)
    error = Column(Text)
    requires_approval = Column(Boolean, default=False)
    approval_id = Column(String(36))
    started_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime)


class CheckpointORM(Base):
    __tablename__ = "agent_checkpoints"

    id = Column(String(36), primary_key=True)
    session_id = Column(String(36), nullable=False, index=True)
    step_number = Column(Integer, nullable=False)
    state_snapshot = Column(JSON)
    created_at = Column(DateTime, default=datetime.utcnow)


class ApprovalRequestORM(Base):
    __tablename__ = "approval_requests"

    id = Column(String(36), primary_key=True)
    session_id = Column(String(36), nullable=False, index=True)
    action = Column(String(200), nullable=False)
    description = Column(Text)
    requested_by = Column(String(100))
    context_data = Column(JSON)
    required_role = Column(String(50))
    status = Column(String(50), default="pending")
    decided_by = Column(String(36))
    decision_note = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime)
    decided_at = Column(DateTime)


class AuditLogORM(Base):
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True)
    session_id = Column(String(36), index=True)
    user_id = Column(String(36), index=True)
    agent_name = Column(String(100))
    action = Column(String(200), nullable=False)
    resource_type = Column(String(100))
    resource_id = Column(String(200))
    outcome = Column(String(50))
    details = Column(JSON)
    ip_address = Column(String(50))
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)


class DocumentORM(Base):
    __tablename__ = "documents"

    id = Column(String(36), primary_key=True)
    application_id = Column(String(36), nullable=False, index=True)
    document_type = Column(String(50))
    file_name = Column(String(500))
    file_size_bytes = Column(Integer)
    mime_type = Column(String(100))
    storage_path = Column(String(1000))
    uploaded_by = Column(String(36))
    is_verified = Column(Boolean, default=False)
    ocr_extracted = Column(Boolean, default=False)
    ocr_data = Column(JSON)
    uploaded_at = Column(DateTime, default=datetime.utcnow)


# ── Engine & Session Factory ──────────────────────────────────

def _build_sync_engine():
    kwargs: Dict[str, Any] = {
        "echo": settings.DEBUG,
        "pool_pre_ping": True,
    }
    if not settings.DATABASE_URL.startswith("sqlite"):
        kwargs.update(
            pool_size=settings.DB_POOL_SIZE,
            max_overflow=settings.DB_MAX_OVERFLOW,
        )
    engine = create_engine(settings.DATABASE_URL, **kwargs)

    # SQLite WAL mode for better concurrency
    if settings.DATABASE_URL.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def set_sqlite_pragma(dbapi_conn, _):
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def _build_async_engine():
    async_url = settings.DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://").replace(
        "sqlite:///", "sqlite+aiosqlite:///"
    )
    return create_async_engine(async_url, echo=settings.DEBUG, pool_pre_ping=True)


sync_engine = _build_sync_engine()
async_engine = _build_async_engine()

SyncSessionLocal = sessionmaker(bind=sync_engine, autocommit=False, autoflush=False)
AsyncSessionLocal = async_sessionmaker(bind=async_engine, expire_on_commit=False)


# ── Init DB ───────────────────────────────────────────────────

def init_db() -> None:
    """Create all tables (use Alembic for production migrations)."""
    Base.metadata.create_all(bind=sync_engine)


# ── Dependency Injection Helpers ──────────────────────────────

@contextmanager
def get_db() -> Generator[Session, None, None]:
    """Sync context manager for use in background tasks."""
    db = SyncSessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@asynccontextmanager
async def get_async_db() -> AsyncGenerator[AsyncSession, None]:
    """Async context manager for FastAPI endpoints."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# FastAPI dependency
async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    async with get_async_db() as session:
        yield session


# ── Checkpoint Helpers ────────────────────────────────────────

class CheckpointManager:
    """Save & restore agent execution state for resumable workflows."""

    def save(self, session_id: str, step_number: int, state: Dict[str, Any]) -> None:
        import uuid
        with get_db() as db:
            cp = CheckpointORM(
                id=str(uuid.uuid4()),
                session_id=session_id,
                step_number=step_number,
                state_snapshot=state,
            )
            db.add(cp)

    def load_latest(self, session_id: str) -> Optional[Dict[str, Any]]:
        with get_db() as db:
            row = (
                db.query(CheckpointORM)
                .filter_by(session_id=session_id)
                .order_by(CheckpointORM.step_number.desc())
                .first()
            )
            return row.state_snapshot if row else None

    def clear(self, session_id: str) -> None:
        with get_db() as db:
            db.query(CheckpointORM).filter_by(session_id=session_id).delete()


checkpoint_manager = CheckpointManager()
