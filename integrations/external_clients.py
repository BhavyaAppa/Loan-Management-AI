"""
external_clients.py – External HTTP, OAuth & webhook connectors
Loan Management System – Agentic AI
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import httpx

from config.settings import settings

logger = logging.getLogger(__name__)

# ── Base HTTP Client ──────────────────────────────────────────

class BaseHTTPClient:
    """Thin async HTTP wrapper with retry and timeout defaults."""

    def __init__(self, base_url: str, timeout: float = 30.0, headers: Optional[Dict] = None):
        self.base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._headers = headers or {}

    async def get(self, path: str, params: Optional[Dict] = None) -> Dict[str, Any]:
        async with httpx.AsyncClient(timeout=self._timeout, headers=self._headers) as client:
            resp = await client.get(f"{self.base_url}{path}", params=params)
            resp.raise_for_status()
            return resp.json()

    async def post(self, path: str, payload: Dict) -> Dict[str, Any]:
        async with httpx.AsyncClient(timeout=self._timeout, headers=self._headers) as client:
            resp = await client.post(f"{self.base_url}{path}", json=payload)
            resp.raise_for_status()
            return resp.json()


# ── Credit Bureau Clients ─────────────────────────────────────

class EquifaxClient(BaseHTTPClient):
    """Equifax Credit Bureau API connector (sandbox stub)."""

    def __init__(self):
        super().__init__(
            base_url="https://api.sandbox.equifax.com/v1",
            headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},  # Placeholder
        )

    async def pull_credit_report(self, ssn_last4: str, applicant_name: str) -> Dict[str, Any]:
        logger.info("Pulling Equifax report for applicant %s", applicant_name)
        # In production: call real Equifax API
        # Returning a mock response for development
        return {
            "bureau": "equifax",
            "score": 720,
            "derogatory_marks": 0,
            "open_accounts": 5,
            "total_debt": 15000.00,
            "payment_history_pct": 98.5,
            "report_reference": f"EQ-MOCK-{ssn_last4}",
        }


class ExperianClient(BaseHTTPClient):
    """Experian Credit Bureau API connector (sandbox stub)."""

    def __init__(self):
        super().__init__(base_url="https://sandbox.experian.com/consumerservices/credit-profile/v2")

    async def pull_credit_report(self, ssn_last4: str, applicant_name: str) -> Dict[str, Any]:
        logger.info("Pulling Experian report for applicant %s", applicant_name)
        return {
            "bureau": "experian",
            "score": 715,
            "derogatory_marks": 1,
            "open_accounts": 4,
            "total_debt": 18000.00,
            "payment_history_pct": 96.0,
            "report_reference": f"EX-MOCK-{ssn_last4}",
        }


class TransUnionClient(BaseHTTPClient):
    """TransUnion Credit Bureau API connector (sandbox stub)."""

    def __init__(self):
        super().__init__(base_url="https://api.transunion.com/v1")

    async def pull_credit_report(self, ssn_last4: str, applicant_name: str) -> Dict[str, Any]:
        logger.info("Pulling TransUnion report for applicant %s", applicant_name)
        return {
            "bureau": "transunion",
            "score": 710,
            "derogatory_marks": 0,
            "open_accounts": 6,
            "total_debt": 16500.00,
            "payment_history_pct": 97.5,
            "report_reference": f"TU-MOCK-{ssn_last4}",
        }


# ── Identity Verification Client ──────────────────────────────

class IdentityVerificationClient(BaseHTTPClient):
    """Identity verification via a KYC provider (Persona / Jumio stub)."""

    def __init__(self):
        super().__init__(base_url="https://api.withpersona.com/api/v1")

    async def verify_identity(
        self,
        first_name: str,
        last_name: str,
        date_of_birth: str,
        document_type: str = "passport",
    ) -> Dict[str, Any]:
        logger.info("Running identity verification for %s %s", first_name, last_name)
        return {
            "verified": True,
            "confidence": 0.97,
            "flags": [],
            "reference_id": f"KYC-MOCK-{first_name[:2].upper()}{last_name[:2].upper()}",
        }


# ── Property Valuation Client ─────────────────────────────────

class PropertyValuationClient(BaseHTTPClient):
    """AVM (Automated Valuation Model) for property appraisal (stub)."""

    def __init__(self):
        super().__init__(base_url="https://api.corelogic.com/property/v2")

    async def get_valuation(self, address: str) -> Dict[str, Any]:
        logger.info("Fetching AVM valuation for: %s", address)
        return {
            "address": address,
            "estimated_value": 350_000.00,
            "confidence_score": 0.88,
            "value_range_low": 335_000.00,
            "value_range_high": 365_000.00,
            "last_sale_price": 320_000.00,
            "last_sale_date": "2022-03-15",
        }


# ── Market Data Client ────────────────────────────────────────

class MarketDataClient(BaseHTTPClient):
    """Current mortgage/lending rate feed."""

    def __init__(self):
        super().__init__(base_url="https://api.freddiemac.com/pmms/v1")

    async def get_current_rates(self) -> Dict[str, Any]:
        return {
            "30yr_fixed": 6.85,
            "15yr_fixed": 6.25,
            "5yr_arm": 6.10,
            "personal_loan_avg": 11.48,
            "auto_loan_60mo": 7.03,
            "as_of": "2026-11-29",
        }


# ── Webhook Client ────────────────────────────────────────────

class WebhookClient:
    """Send outbound webhook events to subscribed external systems."""

    async def dispatch(self, url: str, event_type: str, payload: Dict[str, Any]) -> bool:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    url,
                    json={"event": event_type, "data": payload},
                    headers={"Content-Type": "application/json"},
                )
                resp.raise_for_status()
                logger.info("Webhook dispatched: %s → %s (status %d)", event_type, url, resp.status_code)
                return True
        except Exception as exc:
            logger.error("Webhook dispatch failed for %s: %s", url, exc)
            return False


# ── Singleton instances ───────────────────────────────────────
equifax_client = EquifaxClient()
experian_client = ExperianClient()
transunion_client = TransUnionClient()
identity_client = IdentityVerificationClient()
property_client = PropertyValuationClient()
market_data_client = MarketDataClient()
webhook_client = WebhookClient()
