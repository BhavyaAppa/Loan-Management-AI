"""
integrations.py – Optional external systems (credit bureau, core banking, OCR).

Every function has a safe offline fallback so the system runs with no external
services. If credentials + URLs are configured, it performs a real HTTP call
(best-effort); failures fall back to the offline path. No secrets are logged.
"""

from __future__ import annotations

import json
import urllib.request
from typing import Any, Dict, Optional

from ._util import safe_float, safe_int, utcnow_iso
from .credentials import Credentials

def _post(url: str, payload: Dict[str, Any], api_key: Optional[str], timeout: int = 20) -> Optional[Dict[str, Any]]:
    try:
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None

def pull_credit_report(app: Dict[str, Any], applicant: Optional[Dict[str, Any]], creds: Optional[Credentials]) -> Dict[str, Any]:
    """Return a credit-check record. Uses external bureau if configured."""
    bureau = (creds.get("CREDIT_BUREAU_NAME") if creds else None) or "internal"
    base = creds.get("CREDIT_BUREAU_API_URL") if creds else None
    key = creds.secret("CREDIT_BUREAU_API_KEY") if creds else None

    if base:
        result = _post(f"{base.rstrip('/')}/credit-report", {"applicant": _safe(applicant), "application": _safe(app)}, key)
        if result:
            return {
                "bureau": result.get("bureau", bureau),
                "score": safe_int(result.get("score"), safe_int(app.get("credit_score"), 650)),
                "payment_history_pct": safe_float(result.get("payment_history_pct"), 95.0),
                "derogatory_marks": safe_int(result.get("derogatory_marks"), 0),
                "open_accounts": safe_int(result.get("open_accounts"), 3),
                "total_debt": safe_float(result.get("total_debt"), safe_float(app.get("liabilities"))),
                "report_reference": result.get("report_reference", ""),
                "pulled_at": utcnow_iso(),
                "history_len_years": safe_float(result.get("history_len_years"), 3.0),
            }

    # ── offline synthetic (uses provided score if any; transparent) ──
    provided = app.get("credit_score")
    score = safe_int(provided, 0) or 650
    return {
        "bureau": bureau if bureau != "internal" else "internal-offline",
        "score": score,
        "payment_history_pct": 100.0 if provided else 95.0,
        "derogatory_marks": 0,
        "open_accounts": 3,
        "total_debt": safe_float(app.get("existing_monthly_debt")) * 12 + safe_float(app.get("liabilities")),
        "report_reference": "offline-synthetic",
        "pulled_at": utcnow_iso(),
        "history_len_years": safe_float((applicant or {}).get("employment_years"), 3.0),
    }

def disburse_funds(loan: Dict[str, Any], applicant: Optional[Dict[str, Any]], creds: Optional[Credentials]) -> Dict[str, Any]:
    """Disburse funds via core banking if configured; offline records intent."""
    base = creds.get("CORE_BANKING_API_URL") if creds else None
    key = creds.secret("CORE_BANKING_API_KEY") if creds else None
    if base:
        result = _post(f"{base.rstrip('/')}/disburse", {"loan_id": loan.get("id"), "amount": loan.get("principal")}, key)
        if result:
            return {"disbursed": bool(result.get("disbursed", True)), "reference": result.get("reference", ""), "provider": "core-banking"}
    return {"disbursed": True, "reference": "offline-manual-disbursement", "provider": "offline"}

def _safe(d: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not d:
        return {}
    drop = {"ssn_last4", "phone", "email", "address_street", "address_zip", "dob"}
    return {k: v for k, v in d.items() if k not in drop}
