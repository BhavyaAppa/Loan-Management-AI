"""
policy.py – Underwriting & pricing policy, file-based.

Defaults are embedded; ``config/policy.json`` (created by ``init``) can override
any key; ``MAX_LOAN_AMOUNT_AUTO_APPROVE`` / ``ENABLE_HUMAN_IN_THE_LOOP`` in
credentials.env further override. Keep policy transparent & auditable.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

DEFAULT_POLICY: Dict[str, Any] = {
    # pricing (APR as decimal, e.g. 0.0899 = 8.99%)
    "base_rate_apr": 0.0899,
    "grade_premiums_apr": {"A": 0.0, "B": 0.01, "C": 0.02, "D": 0.04, "E": 0.06, "F": 0.10},
    "fraud_premium_apr": 0.015,
    "max_apr": 0.3599,
    "min_apr": 0.03,
    # credit thresholds
    "min_score_approve": 620,
    "auto_approve_score": 720,
    "min_score_conditional": 580,
    "rating_breaks": {"A": 740, "B": 680, "C": 620, "D": 580, "E": 520},  # F below E
    # affordability
    "max_dti": 0.43,
    "max_dti_auto": 0.36,
    "max_dti_conditional": 0.50,
    "min_income_monthly": 1000.0,
    "min_employment_years": 0.0,
    # collateral
    "max_ltv_secured": 0.80,
    "max_ltv_conditional": 0.90,
    "secured_loan_types": ["home", "auto", "refinance"],
    # limits
    "max_loan_amount": 1000000.0,
    "auto_approve_limit": 50000.0,          # human-in-the-loop above this
    "max_term_months": 360,
    "min_term_months": 6,
    # fraud
    "fraud_manual_review_score": 40.0,
    "fraud_decline_score": 75.0,
    # policy
    "prohibited_purposes": ["gambling", "casino", "lottery", "crypto speculation",
                            "illegal", "weapons", "firearms", "adult", "payday rescue"],
    "autonomous_mode": False,               # agent may originate without human confirm
    "enable_human_in_the_loop": True,
    # required documents per loan type (AI checks presence; missing -> conditional)
    "required_documents": {
        "personal": ["identity", "income", "bank_statement"],
        "home": ["identity", "income", "tax_return", "bank_statement", "property_appraisal"],
        "auto": ["identity", "income", "bank_statement"],
        "business": ["identity", "income", "tax_return", "bank_statement"],
        "student": ["identity", "income"],
        "refinance": ["identity", "income", "tax_return", "bank_statement", "property_appraisal"],
    },
}


def load_policy(project_root: Optional[os.PathLike | str] = None, overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    policy = dict(DEFAULT_POLICY)
    root = Path(project_root or ".")
    for name in ("config/policy.json", "policy.json"):
        p = root / name
        if p.exists():
            try:
                user = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(user, dict):
                    policy.update(user)
            except (ValueError, OSError):
                pass
            break
    if overrides:
        policy.update(overrides)
    return policy


def write_default_policy(path: os.PathLike | str) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(DEFAULT_POLICY, indent=2), encoding="utf-8")
    return p
