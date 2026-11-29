"""
amortization.py – Fixed-rate loan amortization (pure Python, no deps).

Money rounding: standard "round half to even"-free approach using Decimal-free
floats rounded to 2dp; the final installment absorbs accumulated rounding so the
schedule sums exactly to principal.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List, Optional

from ._util import add_months, money

def monthly_payment(principal: float, annual_rate_apr: float, term_months: int) -> float:
    """Standard amortizing monthly payment."""
    principal = float(principal)
    n = int(term_months)
    if n <= 0:
        return money(principal)
    r = float(annual_rate_apr) / 12.0
    if r <= 0:
        return money(principal / n)
    pmt = principal * r * (1.0 + r) ** n / ((1.0 + r) ** n - 1.0)
    return money(pmt)

def build_schedule(
    principal: float,
    annual_rate_apr: float,
    term_months: int,
    start_date: Optional[str] = None,
    first_payment_date: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Return a list of installment dicts (no DB ids)."""
    principal = money(principal)
    n = int(term_months)
    r = float(annual_rate_apr) / 12.0
    pmt = monthly_payment(principal, annual_rate_apr, n)

    if first_payment_date:
        due0 = dt.date.fromisoformat(first_payment_date[:10])
    elif start_date:
        due0 = add_months(dt.date.fromisoformat(start_date[:10]), 1)
    else:
        due0 = add_months(dt.date.today(), 1)

    schedule: List[Dict[str, Any]] = []
    balance = principal
    principal_paid_total = 0.0

    for seq in range(1, n + 1):
        interest = money(balance * r)
        if seq < n:
            principal_due = money(pmt - interest)
            payment_due = pmt
        else:
            # final installment clears remaining balance exactly
            principal_due = money(principal - principal_paid_total)
            payment_due = money(principal_due + interest)
        if principal_due < 0:
            principal_due = 0.0
            payment_due = interest
        balance = money(balance - principal_due)
        principal_paid_total = money(principal_paid_total + principal_due)
        schedule.append(
            {
                "seq": seq,
                "due_date": add_months(due0, seq - 1).isoformat(),
                "principal_due": principal_due,
                "interest_due": interest,
                "payment_due": payment_due,
                "principal_paid": 0.0,
                "interest_paid": 0.0,
                "paid": 0,
                "paid_at": None,
            }
        )
    return schedule

def schedule_summary(schedule: List[Dict[str, Any]], principal: float) -> Dict[str, Any]:
    total_payment = money(sum(s["payment_due"] for s in schedule))
    total_interest = money(sum(s["interest_due"] for s in schedule))
    return {
        "periods": len(schedule),
        "monthly_payment": schedule[0]["payment_due"] if schedule else 0.0,
        "total_payment": total_payment,
        "total_interest": total_interest,
        "total_principal": money(principal),
        "first_due_date": schedule[0]["due_date"] if schedule else None,
        "last_due_date": schedule[-1]["due_date"] if schedule else None,
    }

def payoff_amount(schedule: List[Dict[str, Any]], as_of: Optional[str] = None) -> Dict[str, Any]:
    """Remaining principal + accrued interest estimate for unpaid installments."""
    remaining_principal = money(
        sum(s["principal_due"] - s["principal_paid"] for s in schedule if not s["paid"])
    )
    accrued_interest = money(
        sum(s["interest_due"] - s["interest_paid"] for s in schedule if not s["paid"])
    )
    return {
        "remaining_principal": remaining_principal,
        "remaining_scheduled_interest": accrued_interest,
        "payoff_total_estimate": money(remaining_principal + accrued_interest),
    }
