"""
scoring.py – Transparent AI credit scoring (no external model file).

Produces a 300–850 score, probability-of-default, risk grade, and a factor
breakdown. The model is a logistic-style additive scorer: every factor's
contribution is visible, satisfying fair-lending explainability. A real
deployment can swap in a trained model behind the same interface.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from ._util import clamp, safe_float, safe_int
from .amortization import monthly_payment
from .models import ScoreFactor, ScoreResult

def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)

def compute_dti(app: Dict[str, Any], proposed_monthly_payment: float = 0.0, policy: Optional[Dict[str, Any]] = None) -> float:
    income = safe_float(app.get("monthly_gross_income"))
    if income <= 0:
        return 999.0
    existing = safe_float(app.get("existing_monthly_debt"))
    return round((existing + proposed_monthly_payment) / income, 4)

def compute_ltv(app: Dict[str, Any]) -> Optional[float]:
    collateral = safe_float(app.get("collateral_value"))
    if collateral <= 0:
        return None
    amount = safe_float(app.get("requested_amount"))
    return round(amount / collateral, 4)

def _proposed_payment(app: Dict[str, Any], policy: Dict[str, Any]) -> float:
    amount = safe_float(app.get("requested_amount"))
    term = safe_int(app.get("loan_term_months"), 36) or 36
    rate = safe_float(policy.get("base_rate_apr"), 0.0899)
    return monthly_payment(amount, rate, term)

def _rating(score: int, policy: Dict[str, Any]) -> str:
    breaks = policy.get("rating_breaks", {"A": 740, "B": 680, "C": 620, "D": 580, "E": 520})
    for grade in ("A", "B", "C", "D", "E"):
        if score >= safe_int(breaks.get(grade), 0):
            return grade
    return "F"

def _risk_level(score: int, pd: float) -> str:
    if score >= 720 and pd < 0.05:
        return "low"
    if score >= 660 and pd < 0.10:
        return "medium"
    if score >= 600 and pd < 0.20:
        return "high"
    return "very_high"

def score_application(app: Dict[str, Any], context: Optional[Dict[str, Any]] = None, policy: Optional[Dict[str, Any]] = None) -> ScoreResult:
    context = context or {}
    policy = policy or {}

    income = safe_float(app.get("monthly_gross_income"))
    amount = safe_float(app.get("requested_amount"))
    term = safe_int(app.get("loan_term_months"), 36) or 36

    # credit score source: explicit app value -> bureau context -> default
    provided = app.get("credit_score")
    bureau = context.get("bureau_score")
    if provided:
        credit = safe_int(provided, 650)
    elif bureau:
        credit = safe_int(bureau, 650)
    else:
        credit = 650  # neutral prior when no credit history available

    payment_history = safe_float(context.get("payment_history_pct"), 100.0 if not context else 95.0)
    derogatory = safe_int(context.get("derogatory_marks"), 0)
    open_accounts = safe_int(context.get("open_accounts"), 0)
    history_years = safe_float(context.get("history_len_years"), safe_float(app.get("employment_years")) or 2.0)
    fraud_score = safe_float(context.get("fraud_score", app.get("fraud_score")), 0.0)
    existing_delinquent = bool(context.get("existing_delinquent", False))

    proposed_payment = _proposed_payment(app, policy)
    dti = compute_dti(app, proposed_payment, policy)
    ltv = compute_ltv(app)

    emp_status = (app.get("employment_status") or "").strip().lower()
    employment_years = safe_float(app.get("employment_years"), safe_float(context.get("employment_years")))
    assets = safe_float(app.get("assets"))
    liabilities = safe_float(app.get("liabilities"))

    factors: List[ScoreFactor] = []

    def add(name: str, weight: float, value: float, contribution: float, note: str = "") -> None:
        factors.append(ScoreFactor(name=name, weight=weight, value=round(value, 4), contribution=round(contribution, 4), note=note))

    # 1) Underlying credit score (weight 2.0 – strongest single signal)
    c_credit = clamp((credit - 650) / 100.0 * 2.0, -4.0, 2.0)
    add("credit_score", 2.0, credit, c_credit, f"score={credit}")

    # 2) Payment history (weight 2.0)
    c_hist = clamp((payment_history / 100.0 - 0.95) * 2.0, -1.5, 0.5)
    add("payment_history", 2.0, payment_history, c_hist, f"{payment_history:.0f}% on-time")

    # 3) Derogatory marks
    c_derog = clamp(-0.25 * derogatory, -2.0, 0.0)
    add("derogatory_marks", 0.25, derogatory, c_derog, f"{derogatory} marks")

    # 4) Debt-to-income (weight 4.0) – the single strongest affordability signal
    effective_dti = dti if dti < 100 else 1.5
    c_dti = clamp((0.36 - effective_dti) * 4.0, -3.0, 1.5)
    add("debt_to_income", 4.0, effective_dti, c_dti, f"DTI={effective_dti:.0%} incl. proposed payment")

    # 5) Loan-to-value for secured
    if ltv is not None:
        c_ltv = clamp((0.80 - ltv) * 1.5, -2.0, 1.0)
        add("loan_to_value", 1.5, ltv, c_ltv, f"LTV={ltv:.0%}")
    else:
        add("loan_to_value", 1.5, 0.0, 0.2, "unsecured")

    # 6) Employment stability
    c_emp_years = clamp(min(employment_years, 10.0) / 10.0 * 0.4, 0.0, 0.4)
    add("employment_stability", 0.4, employment_years, c_emp_years, f"{employment_years:.1f} yrs")
    if emp_status in ("unemployed", "not employed", "none"):
        add("employment_status", 1.2, 0.0, -1.2, "unemployed")
    elif emp_status in ("self-employed", "self employed", "contractor"):
        add("employment_status", 0.2, 0.5, -0.2, "self-employed")
    elif emp_status in ("full-time", "full time", "employed", "permanent"):
        add("employment_status", 0.2, 1.0, 0.2, "stable employment")

    # 7) Loan size vs income
    annual_income = max(income * 12.0, 1.0)
    loan_to_income = amount / annual_income
    c_lti = clamp((1.0 - loan_to_income) * 0.5, -1.5, 0.5)
    add("loan_to_income", 0.5, round(loan_to_income, 3), c_lti, f"loan={loan_to_income:.0%} of annual income")

    # 8) Net-worth cushion
    net = assets - liabilities
    c_net = clamp((net / annual_income) * 0.3, -0.5, 0.5) if annual_income > 1 else 0.0
    add("net_worth_cushion", 0.3, round(net, 2), c_net, f"net={net:.0f}")

    # 9) Credit history length
    c_len = clamp(min(history_years, 10.0) / 10.0 * 0.4, 0.0, 0.4)
    add("credit_history_length", 0.4, history_years, c_len, f"{history_years:.1f} yrs")

    # 10) Fraud signal penalty
    c_fraud = clamp(-(fraud_score / 100.0) * 2.0, -2.0, 0.0)
    add("fraud_signals", 2.0, fraud_score, c_fraud, f"fraud={fraud_score:.0f}/100")

    # 11) Existing delinquency in our book
    if existing_delinquent:
        add("existing_delinquency", 1.0, 1.0, -1.0, "existing loan delinquent")

    # 12) Open accounts – modest credit-mix signal, capped
    c_open = clamp(min(open_accounts, 10) / 10.0 * 0.1, 0.0, 0.1)
    add("open_accounts", 0.1, open_accounts, c_open, f"{open_accounts} open")

    logit = sum(f.contribution for f in factors)
    prob = _sigmoid(logit)
    score = int(round(clamp(300.0 + 550.0 * prob, 300, 850)))
    rating = _rating(score, policy)
    pd = round(clamp(_sigmoid(-(score - 580.0) / 45.0), 0.001, 0.60), 4)
    risk = _risk_level(score, pd)

    notes: List[str] = []
    if not provided and not bureau:
        notes.append("No bureau/provided credit score; neutral prior 650 applied (thin-file).")
    if not context:
        notes.append("No external credit-bureau data; scored on application + internal history.")
    if income <= 0:
        notes.append("No verified income; affordability cannot be confirmed.")
    if dti >= 0.43:
        notes.append(f"DTI {dti:.0%} at/above policy ceiling.")
    if ltv is not None and ltv > 0.80:
        notes.append(f"LTV {ltv:.0%} above 80%.")

    return ScoreResult(
        score=score,
        probability_of_default=pd,
        risk_level=risk,
        rating=rating,
        dti_ratio=dti if dti < 100 else round(effective_dti, 4),
        ltv_ratio=ltv,
        factors=factors,
        notes=notes,
    )
