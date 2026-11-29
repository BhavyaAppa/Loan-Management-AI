"""
guardrails.py – Input/output validation, PII redaction & budget limits
Loan Management System – Agentic AI
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, Optional

from core.schemas import UserContext
from config.settings import settings
from core.telemetry import telemetry

logger = logging.getLogger(__name__)

# ── PII Patterns ──────────────────────────────────────────────
_PII_PATTERNS = {
    "SSN":          re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "CREDIT_CARD":  re.compile(r"\b(?:\d{4}[- ]?){3}\d{4}\b"),
    "PHONE":        re.compile(r"\b(?:\+1[\s-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}\b"),
    "EMAIL":        re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
    "DOB":          re.compile(r"\b(?:0[1-9]|1[0-2])[/\-](?:0[1-9]|[12]\d|3[01])[/\-](?:19|20)\d{2}\b"),
    "BANK_ACCOUNT": re.compile(r"\b\d{8,17}\b"),
    "ROUTING":      re.compile(r"\b\d{9}\b"),
}

# ── Blocked prompt injection keywords ─────────────────────────
_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions?", re.I),
    re.compile(r"you\s+are\s+now\s+a", re.I),
    re.compile(r"forget\s+your\s+system\s+prompt", re.I),
    re.compile(r"act\s+as\s+(if\s+you\s+are\s+)?(?:an?\s+)?(unrestricted|evil|jailbreak)", re.I),
    re.compile(r"DAN\b", re.I),
    re.compile(r"<\s*script", re.I),
]

# ── Sensitive output keywords (should not leak) ───────────────
_SENSITIVE_OUTPUT_TERMS = ["SECRET_KEY", "API_KEY", "password", "private_key"]


class GuardrailsEngine:
    """
    Validates and sanitises all inputs to agents and outputs from agents.
    Acts as the last line of defence before data leaves the system boundary.
    """

    # ── Input guardrails ──────────────────────────────────────

    def validate_input(self, text: str, user: Optional[UserContext] = None) -> str:
        """
        1. Detect & block prompt-injection attempts.
        2. Redact PII (if enabled).
        3. Return cleaned text.
        """
        # Prompt injection check
        for pattern in _INJECTION_PATTERNS:
            if pattern.search(text):
                logger.warning("GUARDRAIL: Prompt injection detected from user %s", user and user.user_id)
                telemetry.increment("guardrail_injection_blocked_total")
                raise ValueError("Input blocked: potential prompt injection detected.")

        # PII redaction
        if settings.ENABLE_PII_REDACTION:
            text = self._redact_pii(text)

        return text

    def validate_loan_amount(self, amount: float, user: Optional[UserContext] = None) -> None:
        """Block unreasonably large loan amounts."""
        if amount > 10_000_000:
            raise ValueError(f"Loan amount \${amount:,.2f} exceeds system maximum of \$10,000,000.")

    def validate_budget(self, current_spend_usd: float) -> None:
        """Alert or block when LLM spend approaches/exceeds monthly budget."""
        budget = settings.MONTHLY_BUDGET_USD
        ratio = current_spend_usd / budget if budget > 0 else 0

        if ratio >= 1.0:
            telemetry.increment("guardrail_budget_exceeded_total")
            raise RuntimeError(
                f"Monthly LLM budget of \${budget:.2f} exceeded (spent \${current_spend_usd:.2f}). "
                "Contact your administrator."
            )
        if ratio >= settings.ALERT_BUDGET_THRESHOLD:
            logger.warning(
                "GUARDRAIL: Budget alert – spent \$%.2f / \$%.2f (%.0f%%)",
                current_spend_usd,
                budget,
                ratio * 100,
            )
            telemetry.increment("guardrail_budget_alert_total")

    # ── Output guardrails ─────────────────────────────────────

    def sanitise_output(self, text: str, user: Optional[UserContext] = None) -> str:
        """
        1. Remove any leaked PII.
        2. Strip sensitive system strings.
        3. Return sanitised output.
        """
        if settings.ENABLE_PII_REDACTION:
            text = self._redact_pii(text)
        text = self._strip_sensitive_terms(text)
        return text

    def validate_agent_output(self, output: Dict[str, Any]) -> Dict[str, Any]:
        """Deep-scan agent output dict and redact any embedded PII strings."""
        return self._recurse_redact(output)

    # ── Helpers ───────────────────────────────────────────────

    def _redact_pii(self, text: str) -> str:
        for label, pattern in _PII_PATTERNS.items():
            original = text
            text = pattern.sub(f"[REDACTED_{label}]", text)
            if text != original:
                logger.debug("GUARDRAIL: Redacted PII type=%s", label)
                telemetry.increment("guardrail_pii_redacted_total", tags={"type": label})
        return text

    def _strip_sensitive_terms(self, text: str) -> str:
        for term in _SENSITIVE_OUTPUT_TERMS:
            if term.lower() in text.lower():
                text = re.sub(re.escape(term), "[REDACTED]", text, flags=re.I)
                logger.warning("GUARDRAIL: Sensitive term '%s' found in agent output – redacted.", term)
        return text

    def _recurse_redact(self, obj: Any) -> Any:
        if isinstance(obj, str):
            return self._redact_pii(obj)
        elif isinstance(obj, dict):
            return {k: self._recurse_redact(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [self._recurse_redact(item) for item in obj]
        return obj


# Singleton
guardrails = GuardrailsEngine()
