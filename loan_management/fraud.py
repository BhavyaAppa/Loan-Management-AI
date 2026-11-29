"""
fraud.py – AI fraud & anomaly detection.

Deterministic rule engine producing severity-tagged signals; optional LLM
narrative is added by the AI engine. Cross-checks against the internal book
(duplicate identity, velocity, inconsistent figures).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from ._util import safe_float, safe_int
from .db import Database

SEVERITY_WEIGHT = {"low": 5.0, "medium": 15.0, "high": 30.0, "critical": 50.0}

def analyze(app: Dict[str, Any], db: Optional[Database] = None, applicant: Optional[Dict[str, Any]] = None) -> Tuple[float, List[Dict[str, Any]]]:
    """Return (fraud_score 0-100, signals list)."""
    signals: List[Dict[str, Any]] = []
    income = safe_float(app.get("monthly_gross_income"))
    amount = safe_float(app.get("requested_amount"))
    assets = safe_float(app.get("assets"))

    def sig(kind: str, severity: str, detail: str) -> None:
        signals.append({"signal_type": kind, "severity": severity, "detail": detail})

    # ── profile inconsistencies ──────────────────────────
    if income <= 0 and amount > 0:
        sig("income_missing", "high", "No income reported but loan requested.")
    if income > 0 and amount > income * 60:
        sig("loan_amount_vs_income", "high", f"Loan {amount:.0f} >> 5x annual income {income*12:.0f}.")
    if income > 0 and amount > income * 24:
        sig("loan_amount_vs_income", "medium", f"Loan is {amount/(income*12):.1f}x annual income.")
    if income > 0 and income % 1000 == 0 and amount % 1000 == 0:
        sig("round_numbers", "low", "Perfectly round income & loan amount.")
    # implausible income for age
    if applicant and applicant.get("dob"):
        from ._util import parse_date
        dob = parse_date(applicant.get("dob"))
        if dob:
            import datetime as dt
            age = (dt.date.today() - dob).days / 365.25
            if age < 18:
                sig("underage", "critical", f"Applicant age {age:.0f} < 18.")
            elif age < 21 and amount > income * 12:
                sig("young_borrower_high_loan", "medium", f"Age {age:.0f}, loan > annual income.")
            if age > 100:
                sig("implausible_age", "medium", f"Applicant age {age:.0f}.")
    # savings vs loan
    if amount > 0 and assets >= amount * 1.0 and amount > income * 6:
        sig("cash_rich_loan", "low", "Large loan despite assets covering it; verify purpose.")
    # collateral
    cv = safe_float(app.get("collateral_value"))
    if app.get("loan_type") in ("home", "auto", "refinance") and cv <= 0:
        sig("missing_collateral_value", "medium", "Secured loan without collateral value.")
    if cv > 0 and amount > cv * 1.2:
        sig("underwater_collateral", "high", f"Loan {amount:.0f} > 120% collateral {cv:.0f}.")
    # purpose
    purpose = (app.get("purpose") or "").lower()
    for kw in ("gambling", "casino", "lottery", "crypto", "illegal", "weapons", "firearms", "payday", "scam"):
        if kw in purpose:
            sig("risky_purpose", "high", f"Purpose mentions '{kw}'.")

    # ── internal book checks ─────────────────────────────
    if db is not None and applicant is not None:
        aid = applicant.get("id")
        # duplicate identity across applicants (same ssn_last4 + name or email)
        ssn = applicant.get("ssn_last4")
        email = applicant.get("email")
        if ssn:
            dup = db.query(
                "SELECT id FROM applicants WHERE ssn_last4=? AND id<>?", (ssn, aid or "")
            )
            if dup:
                sig("duplicate_identity_ssn", "high", f"ssn_last4 shared with {len(dup)} other applicant(s).")
        if email:
            dup = db.query("SELECT id FROM applicants WHERE lower(email)=lower(?) AND id<>?", (email, aid or ""))
            if dup:
                sig("duplicate_identity_email", "high", f"Email shared with {len(dup)} other applicant(s).")
        # velocity: multiple applications recently
        if aid:
            recent = db.query(
                "SELECT id FROM applications WHERE applicant_id=? AND id<>?", (aid, app.get("id") or "")
            )
            if len(recent) >= 3:
                sig("application_velocity", "medium", f"{len(recent)} prior applications.")
            # existing delinquent loans
            delinq = db.query(
                "SELECT id FROM loans WHERE applicant_id=? AND status='delinquent'", (aid,)
            )
            if delinq:
                sig("existing_delinquency", "high", f"{len(delinq)} delinquent loan(s).")

    score = 0.0
    for s in signals:
        score += SEVERITY_WEIGHT.get(s["severity"], 5.0)
    score = round(min(100.0, score), 1)
    return score, signals

def risk_band(score: float) -> str:
    if score >= 75:
        return "critical"
    if score >= 40:
        return "elevated"
    if score >= 15:
        return "watch"
    return "clear"
