"""
schemas.py – Shared Pydantic data contracts & validation models
Loan Management System – Agentic AI
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


# ── Enumerations ──────────────────────────────────────────────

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


class UserRole(str, Enum):
    BORROWER = "borrower"
    LOAN_OFFICER = "loan_officer"
    UNDERWRITER = "underwriter"
    COMPLIANCE_OFFICER = "compliance_officer"
    LOAN_MANAGER = "loan_manager"
    ADMIN = "admin"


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


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    TIMED_OUT = "timed_out"
    ESCALATED = "escalated"


# ── User / Auth Schemas ───────────────────────────────────────

class UserContext(BaseModel):
    user_id: UUID
    email: EmailStr
    role: UserRole
    full_name: str
    is_active: bool = True
    permissions: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class TokenPayload(BaseModel):
    sub: str                # user_id
    role: UserRole
    exp: datetime
    iat: datetime


# ── Applicant / Financial Schemas ─────────────────────────────

class Address(BaseModel):
    street: str
    city: str
    state: str
    zip_code: str
    country: str = "US"


class EmploymentInfo(BaseModel):
    employer_name: str
    job_title: str
    employment_type: str         # full-time | part-time | self-employed | unemployed
    years_employed: float
    monthly_gross_income: Decimal = Field(..., ge=0)
    monthly_net_income: Decimal = Field(..., ge=0)


class ApplicantProfile(BaseModel):
    applicant_id: UUID = Field(default_factory=uuid4)
    first_name: str
    last_name: str
    email: EmailStr
    phone: str
    ssn_last4: str = Field(..., min_length=4, max_length=4)
    date_of_birth: date
    address: Address
    employment: EmploymentInfo
    monthly_expenses: Decimal = Field(..., ge=0)
    existing_debt_payments: Decimal = Field(..., ge=0)


# ── Loan Application Schema ───────────────────────────────────

class LoanApplicationCreate(BaseModel):
    loan_type: LoanType
    requested_amount: Decimal = Field(..., gt=0, le=10_000_000)
    loan_term_months: int = Field(..., ge=6, le=360)
    purpose: str = Field(..., min_length=10, max_length=500)
    applicant: ApplicantProfile
    co_applicant: Optional[ApplicantProfile] = None
    collateral_description: Optional[str] = None
    collateral_value: Optional[Decimal] = Field(None, ge=0)

    @field_validator("requested_amount")
    @classmethod
    def validate_amount(cls, v: Decimal) -> Decimal:
        if v <= 0:
            raise ValueError("Loan amount must be positive")
        return v.quantize(Decimal("0.01"))


class LoanApplicationResponse(BaseModel):
    application_id: UUID
    status: ApplicationStatus
    loan_type: LoanType
    requested_amount: Decimal
    loan_term_months: int
    applicant_name: str
    submitted_at: datetime
    last_updated: datetime
    assigned_officer_id: Optional[UUID] = None
    risk_level: Optional[RiskLevel] = None
    credit_score: Optional[int] = None
    dti_ratio: Optional[float] = None
    ltv_ratio: Optional[float] = None
    notes: Optional[str] = None


# ── Document Schemas ──────────────────────────────────────────

class DocumentUpload(BaseModel):
    application_id: UUID
    document_type: DocumentType
    file_name: str
    file_size_bytes: int = Field(..., gt=0)
    mime_type: str


class DocumentRecord(DocumentUpload):
    document_id: UUID = Field(default_factory=uuid4)
    uploaded_by: UUID
    uploaded_at: datetime
    is_verified: bool = False
    ocr_extracted: bool = False
    storage_path: str


# ── Credit & Risk Schemas ─────────────────────────────────────

class CreditReport(BaseModel):
    application_id: UUID
    bureau: str                   # equifax | experian | transunion
    score: int = Field(..., ge=300, le=850)
    pulled_at: datetime
    derogatory_marks: int = 0
    open_accounts: int = 0
    total_debt: Decimal = Field(default=Decimal("0"))
    payment_history_pct: float = Field(..., ge=0, le=100)
    report_reference: str


class RiskAssessment(BaseModel):
    application_id: UUID
    risk_level: RiskLevel
    risk_score: float = Field(..., ge=0, le=100)
    dti_ratio: float
    ltv_ratio: Optional[float] = None
    credit_score_avg: int
    fraud_flags: List[str] = Field(default_factory=list)
    compliance_flags: List[str] = Field(default_factory=list)
    recommendation: str
    assessed_at: datetime
    assessed_by_agent: str


# ── Agent Execution Schemas ───────────────────────────────────

class AgentInput(BaseModel):
    session_id: UUID = Field(default_factory=uuid4)
    agent_name: str
    task: str
    context: Dict[str, Any] = Field(default_factory=dict)
    user_context: UserContext
    max_steps: Optional[int] = None
    stream: bool = False


class AgentStep(BaseModel):
    step_number: int
    tool_name: Optional[str] = None
    tool_input: Optional[Dict[str, Any]] = None
    tool_output: Optional[Any] = None
    reasoning: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    tokens_used: int = 0
    cost_usd: float = 0.0


class AgentOutput(BaseModel):
    session_id: UUID
    agent_name: str
    success: bool
    result: Any
    steps: List[AgentStep] = Field(default_factory=list)
    total_steps: int = 0
    total_tokens: int = 0
    total_cost_usd: float = 0.0
    requires_approval: bool = False
    approval_id: Optional[UUID] = None
    error: Optional[str] = None
    completed_at: datetime = Field(default_factory=datetime.utcnow)


# ── Approval / HITL Schemas ───────────────────────────────────

class ApprovalRequest(BaseModel):
    approval_id: UUID = Field(default_factory=uuid4)
    session_id: UUID
    action: str
    description: str
    requested_by: str             # agent name
    context: Dict[str, Any]
    required_role: UserRole
    created_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None


class ApprovalDecision(BaseModel):
    approval_id: UUID
    status: ApprovalStatus
    decided_by: UUID              # user_id of approver
    decision_note: Optional[str] = None
    decided_at: datetime = Field(default_factory=datetime.utcnow)


# ── Audit / Telemetry Schemas ─────────────────────────────────

class AuditEvent(BaseModel):
    event_id: UUID = Field(default_factory=uuid4)
    session_id: Optional[UUID] = None
    user_id: Optional[UUID] = None
    agent_name: Optional[str] = None
    action: str
    resource_type: str
    resource_id: Optional[str] = None
    outcome: str                  # success | failure | blocked
    details: Dict[str, Any] = Field(default_factory=dict)
    ip_address: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class TelemetryMetric(BaseModel):
    metric_name: str
    value: float
    unit: str
    tags: Dict[str, str] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# ── API Response Wrappers ─────────────────────────────────────

class APIResponse(BaseModel):
    success: bool
    message: str
    data: Optional[Any] = None
    errors: Optional[List[str]] = None
    request_id: UUID = Field(default_factory=uuid4)


class PaginatedResponse(BaseModel):
    items: List[Any]
    total: int
    page: int
    page_size: int
    total_pages: int
