"""
loan_tools.py – Core loan management tool implementations
Loan Management System – Agentic AI
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID

from core.schemas import UserContext
from governance.audit import audit_logger

logger = logging.getLogger(__name__)


# ── Underwriting Tools ────────────────────────────────────────

def run_dti_calculation(
    monthly_gross_income: float,
    total_monthly_debt_payments: float,
    user: Optional[UserContext] = None,
) -> Dict[str, Any]:
    """Calculate Debt-to-Income ratio."""
    if monthly_gross_income <= 0:
        return {"error": "Monthly gross income must be positive"}
    dti = total_monthly_debt_payments / monthly_gross_income
    assessment = (
        "excellent" if dti <= 0.28
        else "good" if dti <= 0.36
        else "acceptable" if dti <= 0.43
        else "high_risk"
    )
    return {
        "dti_ratio": round(dti, 4),
        "dti_pct": f"{dti:.1%}",
        "assessment": assessment,
        "max_additional_debt_monthly": max(0, monthly_gross_income * 0.36 - total_monthly_debt_payments),
    }


def run_ltv_calculation(
    loan_amount: float,
    property_value: float,
    user: Optional[UserContext] = None,
) -> Dict[str, Any]:
    """Calculate Loan-to-Value ratio."""
    if property_value <= 0:
        return {"error": "Property value must be positive"}
    ltv = loan_amount / property_value
    assessment = (
        "low_risk" if ltv <= 0.70
        else "standard" if ltv <= 0.80
        else "pmi_required" if ltv <= 0.90
        else "very_high_risk"
    )
    return {
        "ltv_ratio": round(ltv, 4),
        "ltv_pct": f"{ltv:.1%}",
        "assessment": assessment,
        "pmi_required": ltv > 0.80,
        "equity_pct": f"{(1 - ltv):.1%}",
    }


def calculate_risk_score(
    credit_score: int,
    dti_ratio: float,
    ltv_ratio: float = 0.0,
    employment_years: float = 0.0,
    loan_type: str = "personal",
    user: Optional[UserContext] = None,
) -> Dict[str, Any]:
    """Compute internal risk score 0–100 (higher = safer)."""
    # Credit score component (0-40 points)
    credit_pts = max(0, min(40, (credit_score - 580) / (850 - 580) * 40))

    # DTI component (0-30 points)
    dti_pts = max(0, min(30, (1 - dti_ratio / 0.50) * 30))

    # LTV component (0-20 points)
    ltv_pts = max(0, min(20, (1 - ltv_ratio) * 20)) if ltv_ratio > 0 else 15

    # Employment stability (0-10 points)
    emp_pts = min(10, employment_years * 2)

    score = credit_pts + dti_pts + ltv_pts + emp_pts
    risk_level = (
        "low" if score >= 75
        else "medium" if score >= 55
        else "high" if score >= 35
        else "very_high"
    )
    return {
        "risk_score": round(score, 1),
        "risk_level": risk_level,
        "breakdown": {
            "credit_component": round(credit_pts, 1),
            "dti_component": round(dti_pts, 1),
            "ltv_component": round(ltv_pts, 1),
            "employment_component": round(emp_pts, 1),
        },
    }


def calculate_payment_schedule(
    principal: float,
    annual_rate_pct: float,
    term_months: int,
    user: Optional[UserContext] = None,
) -> Dict[str, Any]:
    """Generate amortisation schedule summary."""
    if annual_rate_pct == 0:
        monthly_payment = principal / term_months
    else:
        r = annual_rate_pct / 100 / 12
        monthly_payment = principal * r * (1 + r) ** term_months / ((1 + r) ** term_months - 1)

    total_payment = monthly_payment * term_months
    total_interest = total_payment - principal

    return {
        "monthly_payment": round(monthly_payment, 2),
        "total_payment": round(total_payment, 2),
        "total_interest": round(total_interest, 2),
        "effective_annual_rate": annual_rate_pct,
        "term_months": term_months,
        "first_payment_principal": round(monthly_payment - principal * annual_rate_pct / 100 / 12, 2),
    }


# ── Document Tools ────────────────────────────────────────────

def classify_document(
    file_name: str,
    mime_type: str,
    text_preview: str = "",
    user: Optional[UserContext] = None,
) -> Dict[str, Any]:
    """Heuristically classify a loan document by name and content."""
    name_lower = file_name.lower()
    classifications = {
        "w2": "income",
        "1040": "tax_return",
        "paystub": "income",
        "bank_statement": "bank_statement",
        "passport": "identity",
        "driver": "identity",
        "appraisal": "property_appraisal",
        "offer_letter": "employment_letter",
    }
    for keyword, doc_type in classifications.items():
        if keyword in name_lower:
            return {"document_type": doc_type, "confidence": 0.85}
    return {"document_type": "other", "confidence": 0.5, "needs_manual_review": True}


def flag_missing_documents(
    loan_type: str,
    provided_types: List[str],
    user: Optional[UserContext] = None,
) -> Dict[str, Any]:
    """Check which required documents are missing for the loan type."""
    required_map = {
        "personal": ["identity", "income", "bank_statement"],
        "home": ["identity", "income", "tax_return", "bank_statement", "property_appraisal"],
        "auto": ["identity", "income", "bank_statement"],
        "business": ["identity", "income", "tax_return", "bank_statement"],
        "student": ["identity", "income"],
        "refinance": ["identity", "income", "tax_return", "bank_statement", "property_appraisal"],
    }
    required = required_map.get(loan_type, ["identity", "income"])
    missing = [doc for doc in required if doc not in provided_types]
    return {
        "required": required,
        "provided": provided_types,
        "missing": missing,
        "complete": len(missing) == 0,
    }


# ── Notification Tools ────────────────────────────────────────

def send_notification(
    recipient_id: str,
    subject: str,
    message: str,
    channel: str = "email",
    user: Optional[UserContext] = None,
) -> Dict[str, Any]:
    """Send a notification to a user (stub – wire to real email/SMS in production)."""
    logger.info("NOTIFY [%s] → %s: %s", channel, recipient_id, subject)
    if user:
        audit_logger.log(
            action=f"notification_sent:{channel}",
            resource_type="notification",
            resource_id=recipient_id,
            outcome="success",
            user=user,
            details={"subject": subject},
        )
    return {"sent": True, "channel": channel, "recipient_id": recipient_id}


# ── Application Tools ─────────────────────────────────────────

def get_loan_application(
    application_id: str,
    user: Optional[UserContext] = None,
) -> Dict[str, Any]:
    """Retrieve a loan application record from the database."""
    from core.database import LoanApplicationORM, get_db
    with get_db() as db:
        row = db.query(LoanApplicationORM).filter_by(id=application_id).first()
    if not row:
        return {"error": f"Application {application_id} not found"}
    return {
        "application_id": row.id,
        "status": row.status,
        "loan_type": row.loan_type,
        "requested_amount": row.requested_amount,
        "loan_term_months": row.loan_term_months,
        "risk_level": row.risk_level,
        "credit_score": row.credit_score,
        "dti_ratio": row.dti_ratio,
        "ltv_ratio": row.ltv_ratio,
    }


def update_application_status(
    application_id: str,
    new_status: str,
    notes: str = "",
    user: Optional[UserContext] = None,
) -> Dict[str, Any]:
    """Update the status field of a loan application."""
    from core.database import LoanApplicationORM, get_db
    with get_db() as db:
        row = db.query(LoanApplicationORM).filter_by(id=application_id).first()
        if not row:
            return {"error": f"Application {application_id} not found"}
        old_status = row.status
        row.status = new_status
        if notes:
            row.notes = notes
    if user:
        audit_logger.log(
            action="update_application_status",
            resource_type="loan_application",
            resource_id=application_id,
            outcome="success",
            user=user,
            details={"old_status": old_status, "new_status": new_status},
        )
    return {"application_id": application_id, "old_status": old_status, "new_status": new_status}
