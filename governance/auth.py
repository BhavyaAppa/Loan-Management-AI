"""
auth.py – Identity verification & UserContext(user_id, role)
Loan Management System – Agentic AI
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Optional
from uuid import UUID

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext

from config.settings import settings
from core.schemas import TokenPayload, UserContext, UserRole

logger = logging.getLogger(__name__)

# ── Password hashing ──────────────────────────────────────────
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer_scheme = HTTPBearer(auto_error=True)

ALGORITHM = "HS256"


# ── Token Utilities ───────────────────────────────────────────

def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(user_id: str, role: UserRole, expires_delta: Optional[timedelta] = None) -> str:
    """Generate a signed JWT for the given user."""
    now = datetime.utcnow()
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    payload = {
        "sub": str(user_id),
        "role": role.value,
        "iat": now,
        "exp": expire,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> TokenPayload:
    """Decode and validate a JWT; raises HTTPException on failure."""
    try:
        raw = jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])
        return TokenPayload(
            sub=raw["sub"],
            role=UserRole(raw["role"]),
            exp=datetime.utcfromtimestamp(raw["exp"]),
            iat=datetime.utcfromtimestamp(raw["iat"]),
        )
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired token: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


# ── FastAPI Dependency ─────────────────────────────────────────

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Security(bearer_scheme),
) -> UserContext:
    """
    FastAPI dependency: validates Bearer token and returns UserContext.
    Usage: `user: UserContext = Depends(get_current_user)`
    """
    token = credentials.credentials
    payload = decode_access_token(token)

    # TODO: load full user profile from DB in production
    user = UserContext(
        user_id=UUID(payload.sub),
        email=f"{payload.sub}@loanmgmt.internal",   # placeholder
        role=payload.role,
        full_name="Unknown",                          # resolved from DB in production
        is_active=True,
        permissions=_role_permissions(payload.role),
    )
    logger.debug("Authenticated user %s with role %s", user.user_id, user.role)
    return user


def require_role(*allowed_roles: UserRole):
    """Factory: creates a dependency that restricts access to specific roles."""
    async def _check(user: UserContext = Depends(get_current_user)) -> UserContext:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role}' is not permitted for this action.",
            )
        return user
    return _check


# ── Helpers ───────────────────────────────────────────────────

def _role_permissions(role: UserRole) -> list[str]:
    """Map a role to a flat list of permission strings (resolved from roles.yaml in production)."""
    base = ["read:own_application"]
    role_map = {
        UserRole.BORROWER: base,
        UserRole.LOAN_OFFICER: base + ["read:applications", "write:application_status", "read:documents"],
        UserRole.UNDERWRITER: base + ["read:applications", "write:risk_assessment", "read:credit_reports"],
        UserRole.COMPLIANCE_OFFICER: base + ["read:all", "write:compliance_flags", "read:audit_logs"],
        UserRole.LOAN_MANAGER: base + ["read:all", "write:all", "approve:loans"],
        UserRole.ADMIN: ["*"],
    }
    return role_map.get(role, base)
