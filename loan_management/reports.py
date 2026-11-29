"""reports.py – Portfolio & operations analytics + CSV/JSON export."""

from __future__ import annotations

import csv
import io
from typing import Any, Dict, List

from ._util import money
from .db import Database
from .servicing import loan_balance

def summary(db: Database) -> Dict[str, Any]:
    apps = db.query("SELECT * FROM applications")
    loans = db.query("SELECT * FROM loans")

    status_counts: Dict[str, int] = {}
    for a in apps:
        status_counts[a["status"]] = status_counts.get(a["status"], 0) + 1

    decision_counts: Dict[str, int] = {}
    for a in apps:
        if a.get("ai_recommendation"):
            decision_counts[a["ai_recommendation"]] = decision_counts.get(a["ai_recommendation"], 0) + 1

    total_principal = money(sum(l["principal"] for l in loans))
    outstanding = money(sum(loan_balance(db, l["id"]) for l in loans))
    active = [l for l in loans if l["status"] not in ("paid_off", "closed")]
    delinquent = [l for l in loans if l["status"] == "delinquent"]
    paid_off = [l for l in loans if l["status"] == "paid_off"]

    total_payments = db.query_one("SELECT COALESCE(SUM(amount),0) AS s FROM payments") or {"s": 0}
    total_interest_earned = db.query_one("SELECT COALESCE(SUM(applied_interest),0) AS s FROM payments") or {"s": 0}

    scores = [a["ai_score"] for a in apps if a.get("ai_score")]
    avg_score = round(sum(scores) / len(scores), 1) if scores else None
    fraud = [a["fraud_score"] for a in apps if a.get("fraud_score") is not None]
    avg_fraud = round(sum(fraud) / len(fraud), 1) if fraud else None

    return {
        "applications": {
            "total": len(apps), "by_status": status_counts, "by_decision": decision_counts,
            "requested_total": money(sum(a["requested_amount"] for a in apps)),
        },
        "loans": {
            "total": len(loans), "active": len(active), "delinquent": len(delinquent), "paid_off": len(paid_off),
            "total_principal_originated": total_principal, "outstanding_balance": outstanding,
            "delinquency_rate": round(len(delinquent) / len(active), 4) if active else 0.0,
        },
        "payments": {
            "total_collected": money(total_payments.get("s", 0)),
            "total_interest_collected": money(total_interest_earned.get("s", 0)),
        },
        "risk": {"avg_ai_score": avg_score, "avg_fraud_score": avg_fraud},
        "audit_events": (db.query_one("SELECT COUNT(*) AS c FROM audit_log") or {"c": 0})["c"],
        "notifications": (db.query_one("SELECT COUNT(*) AS c FROM notifications") or {"c": 0})["c"],
    }

def to_csv(rows: List[Dict[str, Any]]) -> str:
    if not rows:
        return ""
    fields: List[str] = []
    for r in rows:
        for k in r.keys():
            if k not in fields:
                fields.append(k)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for r in rows:
        writer.writerow({k: (_csv_val(v)) for k, v in r.items()})
    return buf.getvalue()

def _csv_val(v: Any) -> Any:
    if isinstance(v, (dict, list)):
        import json
        return json.dumps(v, default=str)
    return v
