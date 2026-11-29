"""
rbac.py – Enforces roles.yaml across agents, tools & data scopes
Loan Management System – Agentic AI
"""

from __future__ import annotations

import logging
from functools import wraps
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set

import yaml
from fastapi import HTTPException, status

from core.schemas import UserContext, UserRole

logger = logging.getLogger(__name__)

# ── Load roles.yaml once ──────────────────────────────────────
_ROLES_CONFIG: Dict[str, Any] = {}
_APPROVAL_THRESHOLDS: Dict[str, Any] = {}


def _load_roles() -> None:
    global _ROLES_CONFIG, _APPROVAL_THRESHOLDS
    cfg_path = Path("config/roles.yaml")
    with open(cfg_path, "r") as f:
        cfg = yaml.safe_load(f)
    _ROLES_CONFIG = cfg.get("roles", {})
    _APPROVAL_THRESHOLDS = cfg.get("approval_thresholds", {})
    logger.info("RBAC: loaded %d roles from %s", len(_ROLES_CONFIG), cfg_path)


_load_roles()


# ── RBAC Engine ───────────────────────────────────────────────

class RBACEngine:
    """
    Central enforcement point for all role-based access decisions.
    Resolves wildcard ('*') expansions from roles.yaml.
    """

    # ── Agent access ──────────────────────────────────────────

    def can_use_agent(self, user: UserContext, agent_name: str) -> bool:
        allowed = self._get_role_field(user.role, "agents")
        return "*" in allowed or agent_name in allowed

    def assert_agent_access(self, user: UserContext, agent_name: str) -> None:
        if not self.can_use_agent(user, agent_name):
            self._deny(user, f"agent:{agent_name}")

    # ── Tool access ───────────────────────────────────────────

    def can_use_tool(self, user: UserContext, tool_name: str) -> bool:
        allowed = self._get_role_field(user.role, "tools")
        return "*" in allowed or tool_name in allowed

    def assert_tool_access(self, user: UserContext, tool_name: str) -> None:
        if not self.can_use_tool(user, tool_name):
            self._deny(user, f"tool:{tool_name}")

    # ── Data scope access ─────────────────────────────────────

    def can_access_scope(self, user: UserContext, scope: str) -> bool:
        allowed = self._get_role_field(user.role, "data_scopes")
        return "*" in allowed or scope in allowed

    def assert_scope_access(self, user: UserContext, scope: str) -> None:
        if not self.can_access_scope(user, scope):
            self._deny(user, f"scope:{scope}")

    # ── Approval action access ────────────────────────────────

    def can_approve(self, user: UserContext, action: str) -> bool:
        allowed = self._get_role_field(user.role, "approval_actions")
        return "*" in allowed or action in allowed

    def assert_approval_permission(self, user: UserContext, action: str) -> None:
        if not self.can_approve(user, action):
            self._deny(user, f"approval_action:{action}")

    # ── UI page access ────────────────────────────────────────

    def can_view_page(self, user: UserContext, page: str) -> bool:
        allowed = self._get_role_field(user.role, "ui_pages")
        return "*" in allowed or page in allowed

    # ── Helpers ───────────────────────────────────────────────

    def _get_role_field(self, role: UserRole, field: str) -> List[str]:
        role_cfg = _ROLES_CONFIG.get(role.value, {})
        return role_cfg.get(field, [])

    @staticmethod
    def _deny(user: UserContext, resource: str) -> None:
        logger.warning(
            "RBAC DENY: user=%s role=%s resource=%s",
            user.user_id,
            user.role,
            resource,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{user.role.value}' is not authorised to access '{resource}'.",
        )

    # ── Approval threshold helpers ────────────────────────────

    def required_approvers_for(self, action: str) -> List[str]:
        return _APPROVAL_THRESHOLDS.get("required_approvers", {}).get(action, [])

    def auto_approve_max_amount(self) -> float:
        return float(_APPROVAL_THRESHOLDS.get("loan_amount_auto_approve_max", 0))


# ── Decorator helpers ─────────────────────────────────────────

rbac = RBACEngine()


def require_tool_permission(tool_name: str):
    """Decorator: inject user context from first arg and enforce tool access."""
    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        async def wrapper(*args, user: UserContext, **kwargs):
            rbac.assert_tool_access(user, tool_name)
            return await fn(*args, user=user, **kwargs)
        return wrapper
    return decorator


def require_agent_permission(agent_name: str):
    """Decorator: enforce agent access on the calling user."""
    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        async def wrapper(*args, user: UserContext, **kwargs):
            rbac.assert_agent_access(user, agent_name)
            return await fn(*args, user=user, **kwargs)
        return wrapper
    return decorator
