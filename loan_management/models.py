"""
models.py – Domain data contracts (stdlib dataclasses).

Persistence uses SQLite rows (dicts); these dataclasses describe the shapes used
by the service layer and AI engine.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

# ── Enumerations ─────────────────────────────────────────────────────────────
class LoanType(str, Enum):
    PERSONAL = "personal"
    HOME = "home"
    AUTO = "auto"
    BUSINESS = "business"
    STUDENT = "student"
    REFINANCE = "refinance"

class ApplicationStatus(str, Enum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    DOCUMENT_REVIEW = "document_review"
    CREDIT_CHECK = "credit_check"
    UNDERWRITING = "underwriting"
    APPROVED = "approved"
    CONDITIONALLY_APPROVED = "conditionally_approved"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    DISBURSED = "disbursed"
    CLOSED = "closed"

class DocumentType(str, Enum):
    IDENTITY = "identity"
    INCOME = "income"
    BANK_STATEMENT = "bank_statement"
    TAX_RETURN = "tax_return"
    PROPERTY_APPRAISAL = "property_appraisal"
    EMPLOYMENT_LETTER = "employment_letter"
    CREDIT_REPORT = "credit_report"
    OTHER = "other"

class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    VERY_HIGH = "very_high"

class Decision(str, Enum):
    APPROVE = "approve"
    CONDITIONALLY_APPROVE = "conditionally_approve"
    MANUAL_REVIEW = "manual_review"
    DECLINE = "decline"

class LoanStatus(str, Enum):
    CURRENT = "current"
    DELINQUENT = "delinquent"
    PAID_OFF = "paid_off"
    CLOSED = "closed"

# ── Inputs ───────────────────────────────────────────────────────────────────
@dataclass
class ApplicantInput:
    first_name: str = ""
    last_name: str = ""
    email: Optional[str] = None
    phone: Optional[str] = None
    ssn_last4: Optional[str] = None
    dob: Optional[str] = None
    address_street: Optional[str] = None
    address_city: Optional[str] = None
    address_state: Optional[str] = None
    address_zip: Optional[str] = None
    address_country: str = "US"
    employment_status: Optional[str] = None
    employer_name: Optional[str] = None
    job_title: Optional[str] = None
    employment_years: float = 0.0

@dataclass
class ApplicationInput:
    applicant: ApplicantInput = field(default_factory=ApplicantInput)
    loan_type: str = "personal"
    requested_amount: float = 0.0
    loan_term_months: int = 36
    purpose: str = ""
    monthly_gross_income: float = 0.0
    monthly_net_income: float = 0.0
    existing_monthly_debt: float = 0.0
    monthly_expenses: float = 0.0
    assets: float = 0.0
    liabilities: float = 0.0
    credit_score: Optional[int] = None
    collateral_description: Optional[str] = None
    collateral_value: Optional[float] = None

# ── Scoring ──────────────────────────────────────────────────────────────────
@dataclass
class ScoreFactor:
    name: str
    weight: float
    value: float
    contribution: float
    note: str = ""

@dataclass
class ScoreResult:
    score: int
    probability_of_default: float
    risk_level: str
    rating: str
    dti_ratio: float
    ltv_ratio: Optional[float]
    factors: List[ScoreFactor] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

# ── Underwriting decision ────────────────────────────────────────────────────
@dataclass
class UnderwritingDecision:
    decision: str
    score: int
    probability_of_default: float
    risk_level: str
    apr: float
    approved_amount: float
    term_months: int
    reasons: List[str] = field(default_factory=list)
    conditions: List[str] = field(default_factory=list)
    adverse_action: List[str] = field(default_factory=list)
    engine: str = "local"
    requires_human_review: bool = False

def application_to_row(a: ApplicationInput, applicant_id: str, app_id: str, ts: str) -> Dict[str, Any]:
    p = a.applicant
    return {
        "id": app_id,
        "applicant_id": applicant_id,
        "status": ApplicationStatus.SUBMITTED.value,
        "loan_type": a.loan_type,
        "requested_amount": float(a.requested_amount),
        "loan_term_months": int(a.loan_term_months),
        "purpose": a.purpose,
        "monthly_gross_income": float(a.monthly_gross_income),
        "monthly_net_income": float(a.monthly_net_income or a.monthly_gross_income),
        "existing_monthly_debt": float(a.existing_monthly_debt),
        "monthly_expenses": float(a.monthly_expenses),
        "assets": float(a.assets),
        "liabilities": float(a.liabilities),
        "credit_score": a.credit_score,
        "collateral_description": a.collateral_description,
        "collateral_value": a.collateral_value,
        "created_at": ts,
        "updated_at": ts,
    }

def applicant_to_row(p: ApplicantInput, applicant_id: str, ts: str) -> Dict[str, Any]:
    return {
        "id": applicant_id,
        "first_name": p.first_name,
        "last_name": p.last_name,
        "email": p.email,
        "phone": p.phone,
        "ssn_last4": p.ssn_last4,
        "dob": p.dob,
        "address_street": p.address_street,
        "address_city": p.address_city,
        "address_state": p.address_state,
        "address_zip": p.address_zip,
        "address_country": p.address_country or "US",
        "employment_status": p.employment_status,
        "employer_name": p.employer_name,
        "job_title": p.job_title,
        "employment_years": float(p.employment_years or 0),
        "created_at": ts,
    }
