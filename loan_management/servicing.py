"""
servicing.py – Loan origination, payment application, delinquency, collections.

Amortization schedule persisted in `installments`. Payments applied to accrued
interest then principal (simplest transparent policy); loan status recomputed
(current/delinquent/paid_off). Collections stages derived from days-past-due.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List, Optional

from ._util import money, new_id, parse_date, today_iso, utcnow_iso
from .amortization import build_schedule, payoff_amount, schedule_summary
from .audit import record as audit_record
from .db import Database
from .models import LoanStatus

COLLECTIONS_STAGES = [
    (0, "current"),
    (1, "reminder"),        # 1-29 DPD
    (30, "first_notice"),   # 30-59
    (60, "second_notice"),  # 60-89
    (90, "final_notice"),   # 90-119
    (120, "charge_off_risk"),  # 120+
]

def originate_loan(
    db: Database,
    *,
    application_id: Optional[str],
    applicant_id: Optional[str],
    principal: float,
    apr: float,
    term_months: int,
    start_date: Optional[str] = None,
    actor: str = "system",
) -> Dict[str, Any]:
    principal = money(principal)
    start = start_date or today_iso()
    loan_id = new_id("loan_")
    created = utcnow_iso()
    schedule = build_schedule(principal, apr, term_months, start_date=start)

    db.insert("loans", {
        "id": loan_id, "application_id": application_id, "applicant_id": applicant_id,
        "principal": principal, "apr": round(apr, 4), "term_months": int(term_months),
        "start_date": start, "origination_date": created, "status": LoanStatus.CURRENT.value,
        "paid_off_date": None, "created_at": created,
    })
    for s in schedule:
        db.insert("installments", {
            "id": new_id("inst_"), "loan_id": loan_id, "seq": s["seq"], "due_date": s["due_date"],
            "principal_due": s["principal_due"], "interest_due": s["interest_due"], "payment_due": s["payment_due"],
            "principal_paid": 0.0, "interest_paid": 0.0, "paid": 0, "paid_at": None,
        })
    audit_record(db, "originate_loan", actor=actor, entity="loan", entity_id=loan_id,
                 after={"principal": principal, "apr": apr, "term_months": term_months})
    return {"loan_id": loan_id, "summary": schedule_summary(schedule, principal), "schedule": schedule}

def get_schedule(db: Database, loan_id: str) -> List[Dict[str, Any]]:
    return db.query("SELECT * FROM installments WHERE loan_id=? ORDER BY seq", (loan_id,))

def _days_past_due(inst: Dict[str, Any], as_of: dt.date) -> int:
    if inst["paid"]:
        return 0
    due = parse_date(inst["due_date"])
    if not due:
        return 0
    return max(0, (as_of - due).days)

def days_past_due(db: Database, loan_id: str, as_of: Optional[str] = None) -> int:
    as_of_d = parse_date(as_of) or dt.date.today()
    worst = 0
    for inst in get_schedule(db, loan_id):
        worst = max(worst, _days_past_due(inst, as_of_d))
    return worst

def loan_balance(db: Database, loan_id: str) -> float:
    rows = get_schedule(db, loan_id)
    return money(sum(i["principal_due"] - i["principal_paid"] for i in rows))

def record_payment(
    db: Database,
    loan_id: str,
    amount: float,
    *,
    paid_at: Optional[str] = None,
    method: str = "manual",
    reference: Optional[str] = None,
    actor: str = "system",
) -> Dict[str, Any]:
    amount = money(amount)
    paid_at = paid_at or utcnow_iso()
    loan = db.query_one("SELECT * FROM loans WHERE id=?", (loan_id,))
    if not loan:
        raise ValueError(f"Loan {loan_id} not found")

    remaining = amount
    applied_interest = 0.0
    applied_principal = 0.0
    schedule = get_schedule(db, loan_id)
    as_of_d = parse_date(paid_at) or dt.date.today()

    # apply to oldest unpaid installments; interest first within each
    for inst in schedule:
        if remaining <= 0.001:
            break
        if inst["paid"]:
            continue
        interest_owed = money(inst["interest_due"] - inst["interest_paid"])
        principal_owed = money(inst["principal_due"] - inst["principal_paid"])
        total_owed = money(interest_owed + principal_owed)
        if total_owed <= 0.001:
            # mark zero-due as paid
            db.execute("UPDATE installments SET paid=1, paid_at=? WHERE id=?", (paid_at, inst["id"]))
            continue
        pay = min(remaining, total_owed)
        # interest first
        pay_interest = min(pay, interest_owed)
        pay_principal = money(pay - pay_interest)
        new_interest_paid = money(inst["interest_paid"] + pay_interest)
        new_principal_paid = money(inst["principal_paid"] + pay_principal)
        applied_interest = money(applied_interest + pay_interest)
        applied_principal = money(applied_principal + pay_principal)
        remaining = money(remaining - pay)
        fully_paid = 1 if (money(inst["interest_due"] - new_interest_paid) <= 0.001 and money(inst["principal_due"] - new_principal_paid) <= 0.001) else 0
        db.execute(
            "UPDATE installments SET interest_paid=?, principal_paid=?, paid=?, paid_at=? WHERE id=?",
            (new_interest_paid, new_principal_paid, fully_paid, paid_at if fully_paid else inst["paid_at"], inst["id"]),
        )

    payment_id = new_id("pay_")
    db.insert("payments", {
        "id": payment_id, "loan_id": loan_id, "amount": amount, "paid_at": paid_at,
        "method": method, "reference": reference, "applied_principal": applied_principal,
        "applied_interest": applied_interest, "applied_fees": 0.0, "created_at": utcnow_iso(),
    })

    new_status = recompute_status(db, loan_id, as_of=as_of_d)
    audit_record(db, "record_payment", actor=actor, entity="loan", entity_id=loan_id,
                 after={"amount": amount, "applied_principal": applied_principal, "applied_interest": applied_interest, "status": new_status})

    return {
        "payment_id": payment_id, "amount": amount,
        "applied_principal": applied_principal, "applied_interest": applied_interest,
        "unapplied": money(remaining), "status": new_status, "balance": loan_balance(db, loan_id),
    }

def recompute_status(db: Database, loan_id: str, as_of: Optional[dt.date] = None) -> str:
    as_of_d = as_of or dt.date.today()
    schedule = get_schedule(db, loan_id)
    balance = loan_balance(db, loan_id)
    if balance <= 0.001:
        status = LoanStatus.PAID_OFF.value
        db.execute("UPDATE loans SET status=?, paid_off_date=? WHERE id=?", (status, utcnow_iso(), loan_id))
        return status
    dpd = days_past_due(db, loan_id, as_of_d.isoformat())
    status = LoanStatus.DELINQUENT.value if dpd > 0 else LoanStatus.CURRENT.value
    db.execute("UPDATE loans SET status=? WHERE id=?", (status, loan_id))
    return status

def payoff(db: Database, loan_id: str, as_of: Optional[str] = None) -> Dict[str, Any]:
    return payoff_amount(get_schedule(db, loan_id), as_of=as_of)

def collections_stage(dpd: int) -> str:
    stage = "current"
    for threshold, name in COLLECTIONS_STAGES:
        if dpd >= threshold:
            stage = name
    return stage

def run_collections(
    db: Database,
    *,
    as_of: Optional[str] = None,
    actor: str = "system",
) -> List[Dict[str, Any]]:
    """Scan all active loans, emit collections records for delinquent ones."""
    as_of_d = parse_date(as_of) or dt.date.today()
    results: List[Dict[str, Any]] = []
    loans = db.query("SELECT * FROM loans WHERE status NOT IN ('paid_off','closed')")
    for loan in loans:
        loan_id = loan["id"]
        recompute_status(db, loan_id, as_of=as_of_d)
        dpd = days_past_due(db, loan_id, as_of_d.isoformat())
        if dpd <= 0:
            continue
        stage = collections_stage(dpd)
        bal = loan_balance(db, loan_id)
        action = {
            "reminder": "Send friendly reminder; no fee yet.",
            "first_notice": "Formal late notice; start 30-day clock.",
            "second_notice": "Second notice; request immediate payment.",
            "final_notice": "Final notice before acceleration; offer payment plan.",
            "charge_off_risk": "Escalate; consider acceleration/charge-off; human review.",
        }.get(stage, "Monitor.")
        cid = new_id("col_")
        db.insert("collections", {"id": cid, "loan_id": loan_id, "stage": stage, "days_past_due": dpd,
                                  "action": action, "notes": f"balance={bal:.2f}", "created_at": utcnow_iso()})
        audit_record(db, "collections", actor=actor, entity="loan", entity_id=loan_id, after={"stage": stage, "dpd": dpd})
        results.append({"loan_id": loan_id, "stage": stage, "days_past_due": dpd, "balance": bal, "action": action})
    return results
