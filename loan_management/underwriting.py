"""
underwriting.py – AI underwriting decision engine.

Combines credit score, affordability (DTI/LTV), fraud, document completeness,
policy limits, and prohibited-purpose checks into a structured, explainable
Decision (approve / conditionally_approve / manual_review / decline) with
reasons, conditions, adverse-action codes, pricing, and a human-in-the-loop
flag. Every rule is transparent for audit & fair-lending.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ._util import clamp, safe_float, safe_int
from .models import Decision, UnderwritingDecision
from .policy import DEFAULT_POLICY
from .scoring import ScoreResult

# Adverse action / reason codes (ECOA-style, simplified)
ADVERSE_CODES = {
    "score_too_low": "Credit score below minimum",
    "dti_too_high": "Debt-to-income ratio too high",
    "insufficient_income": "Insufficient or unverified income",
    "ltv_too_high": "Loan-to-value too high",
    "fraud_signal": "Fraud / identity risk detected",
    "prohibited_purpose": "Prohibited loan purpose",
    "amount_too_large": "Requested amount exceeds policy maximum",
    "term_invalid": "Requested term outside policy",
    "missing_documents": "Required documents missing",
    "unemployed": "Insufficient employment / income stability",
    "existing_delinquency": "Existing delinquent obligations",
    "thin_file": "Insufficient credit history",
}

def _grade_premium(rating: str, policy: Dict[str, Any]) -> float:
    return safe_float(policy.get("grade_premiums_apr", {}).get(rating, 0.04), 0.04)

def price(score: ScoreResult, policy: Dict[str, Any], fraud_score: float = 0.0) -> float:
    base = safe_float(policy.get("base_rate_apr"), 0.0899)
    apr = base + _grade_premium(score.rating, policy)
    if fraud_score >= safe_float(policy.get("fraud_manual_review_score"), 40.0):
        apr += safe_float(policy.get("fraud_premium_apr"), 0.015)
    apr = clamp(apr, safe_float(policy.get("min_apr"), 0.03), safe_float(policy.get("max_apr"), 0.3599))
    return round(apr, 4)

def evaluate(
    app: Dict[str, Any],
    score: ScoreResult,
    *,
    fraud_score: float = 0.0,
    missing_docs: Optional[List[str]] = None,
    policy: Optional[Dict[str, Any]] = None,
    engine: str = "local",
    has_credit_history: bool = False,
) -> UnderwritingDecision:
    policy = policy or {}
    missing_docs = missing_docs or []
    requested = safe_float(app.get("requested_amount"))
    term = safe_int(app.get("loan_term_months"), 36)
    income = safe_float(app.get("monthly_gross_income"))
    emp_status = (app.get("employment_status") or "").strip().lower()
    purpose = (app.get("purpose") or "").lower()

    min_score = safe_int(policy.get("min_score_approve"), 620)
    auto_score = safe_int(policy.get("auto_approve_score"), 720)
    min_conditional = safe_int(policy.get("min_score_conditional"), 580)
    max_dti = safe_float(policy.get("max_dti"), 0.43)
    max_dti_auto = safe_float(policy.get("max_dti_auto"), 0.36)
    max_dti_conditional = safe_float(policy.get("max_dti_conditional"), 0.50)
    min_income = safe_float(policy.get("min_income_monthly"), 1000.0)
    max_ltv = safe_float(policy.get("max_ltv_secured"), 0.80)
    max_ltv_cond = safe_float(policy.get("max_ltv_conditional"), 0.90)
    max_amount = safe_float(policy.get("max_loan_amount"), 1000000.0)
    auto_limit = safe_float(policy.get("auto_approve_limit"), 50000.0)
    hitl = bool(policy.get("enable_human_in_the_loop", True))
    max_term = safe_int(policy.get("max_term_months"), 360)
    min_term = safe_int(policy.get("min_term_months"), 6)
    fraud_manual = safe_float(policy.get("fraud_manual_review_score"), 40.0)
    fraud_decline = safe_float(policy.get("fraud_decline_score"), 75.0)

    reasons: List[str] = []
    conditions: List[str] = []
    adverse: List[str] = []

    def adverse_add(code: str, reason: str) -> None:
        adverse.append(code)
        reasons.append(reason)

    hard_decline = False
    manual_review = False
    conditional = False

    # ── hard policy checks ───────────────────────────────
    prohibited = policy.get("prohibited_purposes", DEFAULT_POLICY.get("prohibited_purposes", []))
    if any(kw in purpose for kw in prohibited):
        adverse_add("prohibited_purpose", ADVERSE_CODES["prohibited_purpose"]); hard_decline = True
    if requested <= 0 or requested > max_amount:
        adverse_add("amount_too_large", f"{ADVERSE_CODES['amount_too_large']} (max {max_amount:.0f})"); hard_decline = True
    if term < min_term or term > max_term:
        adverse_add("term_invalid", f"{ADVERSE_CODES['term_invalid']} ({min_term}-{max_term} mo)"); hard_decline = True
    if income < min_income:
        adverse_add("insufficient_income", ADVERSE_CODES["insufficient_income"]); hard_decline = True
    if emp_status in ("unemployed", "not employed", "none") and not policy.get("allow_unemployed", False):
        adverse_add("unemployed", ADVERSE_CODES["unemployed"]); hard_decline = True

    # ── fraud ────────────────────────────────────────────
    if fraud_score >= fraud_decline:
        adverse_add("fraud_signal", f"{ADVERSE_CODES['fraud_signal']} (score {fraud_score:.0f})"); hard_decline = True
    elif fraud_score >= fraud_manual:
        adverse_add("fraud_signal", f"{ADVERSE_CODES['fraud_signal']} (score {fraud_score:.0f})"); manual_review = True

    # ── credit ───────────────────────────────────────────
    if score.score < min_conditional:
        adverse_add("score_too_low", f"{ADVERSE_CODES['score_too_low']} ({score.score} < {min_conditional})"); hard_decline = True
    elif score.score < min_score:
        adverse_add("score_too_low", f"{ADVERSE_CODES['score_too_low']} ({score.score} < {min_score})"); conditional = True
    if not has_credit_history:
        conditions.append("Thin-file: provide additional income verification."); conditional = True

    # ── affordability ────────────────────────────────────
    dti = score.dti_ratio
    if dti >= max_dti_conditional:
        adverse_add("dti_too_high", f"{ADVERSE_CODES['dti_too_high']} ({dti:.0%} >= {max_dti_conditional:.0%})"); hard_decline = True
    elif dti >= max_dti:
        adverse_add("dti_too_high", f"{ADVERSE_CODES['dti_too_high']} ({dti:.0%} >= {max_dti:.0%})"); conditional = True
    elif dti >= max_dti_auto:
        conditions.append(f"DTI {dti:.0%} above auto-approve band; manual review recommended.")

    # ── collateral / LTV ─────────────────────────────────
    ltv = score.ltv_ratio
    secured = app.get("loan_type") in policy.get("secured_loan_types", ["home", "auto", "refinance"])
    if secured and ltv is not None:
        if ltv > max_ltv_cond:
            adverse_add("ltv_too_high", f"{ADVERSE_CODES['ltv_too_high']} ({ltv:.0%} > {max_ltv_cond:.0%})"); hard_decline = True
        elif ltv > max_ltv:
            adverse_add("ltv_too_high", f"{ADVERSE_CODES['ltv_too_high']} ({ltv:.0%} > {max_ltv:.0%})"); conditional = True
            conditions.append(f"LTV {ltv:.0%}: require additional down-payment / appraisal.")

    # ── documents ────────────────────────────────────────
    if missing_docs:
        conditional = True
        conditions.append("Provide missing documents: " + ", ".join(missing_docs))
        adverse_add("missing_documents", ADVERSE_CODES["missing_documents"])

    apr = price(score, policy, fraud_score)
    approved_amount = requested

    # ── final decision ───────────────────────────────────
    if hard_decline:
        decision = Decision.DECLINE.value
        approved_amount = 0.0
    elif manual_review or (hitl and requested > auto_limit):
        decision = Decision.MANUAL_REVIEW.value
        if hitl and requested > auto_limit:
            conditions.append(f"Amount {requested:.0f} exceeds auto-approve limit {auto_limit:.0f}; human approval required.")
    elif conditional:
        decision = Decision.CONDITIONALLY_APPROVE.value
    else:
        decision = Decision.APPROVE.value
        reasons.append(f"Score {score.score} ≥ {min_score}; DTI {dti:.0%} ≤ {max_dti:.0%}; affordability verified.")

    # auto-approve vs human-in-the-loop
    requires_human = (
        hitl and (decision != Decision.APPROVE.value or requested > auto_limit or score.score < auto_score or manual_review)
    )

    return UnderwritingDecision(
        decision=decision,
        score=score.score,
        probability_of_default=score.probability_of_default,
        risk_level=score.risk_level,
        apr=apr,
        approved_amount=approved_amount,
        term_months=term,
        reasons=reasons or ["Meets policy."],
        conditions=conditions,
        adverse_action=sorted(set(adverse)),
        engine=engine,
        requires_human_review=requires_human,
    )
