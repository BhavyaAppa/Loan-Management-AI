"""
service.py – LoanManagementSystem façade tying together persistence, AI, policy,
fraud, documents, underwriting, servicing, notifications, audit, integrations.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import audit as audit_mod
from ._util import is_email, money, new_id, safe_float, safe_int, utcnow_iso
from .credentials import Credentials, ensure_credentials_file, load_credentials
from .db import Database, jdump
from .documents import (
    classify_document, extract_fields, missing_documents, read_text_from_file,
    required_documents, sha256_bytes, sha256_file,
)
from .fraud import analyze as fraud_analyze, risk_band
from .integrations import disburse_funds, pull_credit_report
from .models import (
    ApplicationInput, ApplicantInput, ApplicationStatus, Decision,
    application_to_row, applicant_to_row,
)
from .notifications import notify
from .policy import load_policy
from .scoring import ScoreResult, score_application
from .servicing import (
    days_past_due, loan_balance, originate_loan, payoff, record_payment,
    recompute_status, run_collections,
)
from .underwriting import evaluate as underwriting_evaluate
from .ai.engine import AIEngine, get_engine

class LoanManagementSystem:
    """High-level façade. Construct once; reuse."""

    def __init__(
        self,
        project_root: Optional[os.PathLike | str] = None,
        credentials: Optional[Credentials] = None,
        db_path: Optional[str] = None,
        data_dir: Optional[str] = None,
    ):
        self.project_root = Path(project_root or ".").resolve()
        self.credentials = credentials or load_credentials(self.project_root)
        self.data_dir = Path(data_dir or self.credentials.get("LOAN_AI_DATA_DIR", "data"))
        if not self.data_dir.is_absolute():
            self.data_dir = self.project_root / self.data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "uploads").mkdir(parents=True, exist_ok=True)
        (self.data_dir / "outbox").mkdir(parents=True, exist_ok=True)

        db_location = db_path or self.credentials.get("LOAN_AI_DB_PATH") or str(self.data_dir / "loan_management.db")
        if not Path(db_location).is_absolute():
            db_location = str(self.project_root / db_location)
        self.db = Database(db_location)
        self.db.init_db()

        self.policy = load_policy(
            self.project_root,
            overrides=_policy_overrides(self.credentials),
        )
        self.engine: AIEngine = get_engine(credentials=self.credentials)
        self.redact = self.credentials.get_bool("ENABLE_PII_REDACTION", True)

    # ── lifecycle ─────────────────────────────────────────
    def close(self) -> None:
        self.db.close()

    def __enter__(self) -> "LoanManagementSystem":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    @property
    def engine_name(self) -> str:
        return getattr(self.engine, "name", "local-ai")

    # ── applications ──────────────────────────────────────
    def apply(self, data: Any, actor: str = "applicant") -> Dict[str, Any]:
        """Create an applicant + application. `data` is ApplicationInput or dict."""
        app_input = _coerce_application_input(data)
        ts = utcnow_iso()
        applicant_id = new_id("appl_")
        app_id = new_id("app_")

        applicant_row = applicant_to_row(app_input.applicant, applicant_id, ts)
        self.db.insert("applicants", applicant_row)
        app_row = application_to_row(app_input, applicant_id, app_id, ts)
        self.db.insert("applications", app_row)

        audit_mod.record(self.db, "submit_application", actor=actor, entity="application", entity_id=app_id,
                         after={k: v for k, v in app_row.items() if k != "id"}, redact=self.redact)
        self._notify(
            applicant_row.get("email") or applicant_row.get("phone") or app_id,
            "Application received",
            f"We received your {app_row['loan_type']} application for {app_row['requested_amount']:,.0f}. "
            f"Reference: {app_id}. We'll process it with our AI system and notify you of the decision.",
        )
        return self.get_application(app_id) or app_row

    def get_application(self, application_id: str) -> Optional[Dict[str, Any]]:
        app = self.db.query_one("SELECT * FROM applications WHERE id=?", (application_id,))
        if not app:
            return None
        applicant = self.db.query_one("SELECT * FROM applicants WHERE id=?", (app["applicant_id"],))
        app["applicant"] = applicant
        app["documents"] = self.list_documents(application_id)
        app["decisions"] = self.db.query("SELECT * FROM decisions WHERE application_id=? ORDER BY created_at DESC", (application_id,))
        app["fraud_signals"] = self.db.query("SELECT * FROM fraud_signals WHERE application_id=?", (application_id,))
        app["credit_checks"] = self.db.query("SELECT * FROM credit_checks WHERE application_id=? ORDER BY pulled_at DESC", (application_id,))
        return app

    def list_applications(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        if status:
            return self.db.query("SELECT * FROM applications WHERE status=? ORDER BY created_at DESC", (status,))
        return self.db.query("SELECT * FROM applications ORDER BY created_at DESC")

    def update_status(self, application_id: str, status: str, actor: str = "system") -> None:
        app = self.db.query_one("SELECT status FROM applications WHERE id=?", (application_id,))
        before = app["status"] if app else None
        self.db.execute("UPDATE applications SET status=?, updated_at=? WHERE id=?", (status, utcnow_iso(), application_id))
        audit_mod.record(self.db, "status_change", actor=actor, entity="application", entity_id=application_id,
                         before={"status": before}, after={"status": status})

    # ── documents ─────────────────────────────────────────
    def list_documents(self, application_id: str) -> List[Dict[str, Any]]:
        return self.db.query("SELECT * FROM documents WHERE application_id=? ORDER BY created_at", (application_id,))

    def add_document(
        self,
        application_id: str,
        filename: str,
        *,
        content_bytes: Optional[bytes] = None,
        source_path: Optional[str] = None,
        content_text: Optional[str] = None,
        mime_type: Optional[str] = None,
        declared_type: Optional[str] = None,
        actor: str = "applicant",
    ) -> Dict[str, Any]:
        if not self.db.query_one("SELECT id FROM applications WHERE id=?", (application_id,)):
            raise ValueError(f"Application {application_id} not found")

        safe_name = Path(filename).name or "document"
        stored_path = self.data_dir / "uploads" / f"{new_id('doc_')}_{safe_name}"
        text_preview = content_text or ""

        if content_bytes is not None:
            stored_path.write_bytes(content_bytes)
            sha = sha256_bytes(content_bytes)
            size = len(content_bytes)
            if not text_preview and mime_type and mime_type.startswith("text"):
                text_preview = content_bytes.decode("utf-8", errors="ignore")[:20000]
        elif source_path:
            src = Path(source_path)
            sha = sha256_file(src)
            size = src.stat().st_size if src.exists() else 0
            # copy into our store
            if src.exists():
                stored_path.write_bytes(src.read_bytes())
            text_preview = text_preview or read_text_from_file(src)
        else:
            sha = sha256_bytes((content_text or "").encode("utf-8"))
            size = len((content_text or "").encode("utf-8"))
            stored_path.write_text(content_text or "", encoding="utf-8")
            text_preview = content_text or ""

        mime = mime_type or _guess_mime(safe_name)
        doc_type, conf = classify_document(safe_name, mime, text_preview, declared_type)
        ai = self.engine.classify_document(safe_name, mime, text_preview)
        # prefer engine result if confident
        ai_type = ai.get("document_type", doc_type)
        ai_conf = safe_float(ai.get("confidence"), conf)
        extracted = ai.get("extracted") or extract_fields(text_preview)

        doc_id = new_id("doc_")
        row = {
            "id": doc_id, "application_id": application_id, "doc_type": ai_type, "filename": safe_name,
            "stored_path": str(stored_path), "sha256": sha, "mime_type": mime, "size_bytes": size,
            "ai_classification": ai_type, "ai_confidence": round(ai_conf, 3), "ai_extracted": jdump(extracted),
            "verified": 0, "created_at": utcnow_iso(),
        }
        self.db.insert("documents", row)
        audit_mod.record(self.db, "add_document", actor=actor, entity="application", entity_id=application_id,
                         after={"doc_type": ai_type, "filename": safe_name, "sha256": sha})
        return row

    # ── full AI underwriting pipeline ─────────────────────
    def process_application(self, application_id: str, actor: str = "ai-agent") -> Dict[str, Any]:
        app_full = self.get_application(application_id)
        if not app_full:
            raise ValueError(f"Application {application_id} not found")
        app = {k: v for k, v in app_full.items() if k not in ("applicant", "documents", "decisions", "fraud_signals", "credit_checks")}
        applicant = app_full.get("applicant") or {}

        self.update_status(application_id, ApplicationStatus.DOCUMENT_REVIEW.value, actor=actor)

        # 1) credit pull
        self.update_status(application_id, ApplicationStatus.CREDIT_CHECK.value, actor=actor)
        credit = pull_credit_report(app, applicant, self.credentials)
        self.db.insert("credit_checks", {
            "id": new_id("cc_"), "application_id": application_id, "bureau": credit["bureau"],
            "score": credit["score"], "payment_history_pct": credit["payment_history_pct"],
            "derogatory_marks": credit["derogatory_marks"], "open_accounts": credit["open_accounts"],
            "total_debt": credit["total_debt"], "report_reference": credit["report_reference"], "pulled_at": credit["pulled_at"],
        })
        # update app credit score if we got a bureau value and none provided
        if credit["score"] and not app.get("credit_score"):
            app["credit_score"] = credit["score"]
            self.db.execute("UPDATE applications SET credit_score=? WHERE id=?", (credit["score"], application_id))

        # 2) fraud
        fraud_score, signals = fraud_analyze(app, self.db, applicant)
        for s in signals:
            self.db.insert("fraud_signals", {"id": new_id("fr_"), "application_id": application_id,
                                             "signal_type": s["signal_type"], "severity": s["severity"],
                                             "detail": s["detail"], "created_at": utcnow_iso()})
        self.db.execute("UPDATE applications SET fraud_score=? WHERE id=?", (fraud_score, application_id))
        fraud_narrative = self.engine.fraud_narrative(app, signals)

        # 3) documents
        docs = self.list_documents(application_id)
        provided_types = [d["doc_type"] or d["ai_classification"] or "other" for d in docs]
        doc_check = missing_documents(app["loan_type"], provided_types, self.policy)

        # 4) scoring
        context = {
            "bureau_score": credit["score"],
            "payment_history_pct": credit["payment_history_pct"],
            "derogatory_marks": credit["derogatory_marks"],
            "open_accounts": credit["open_accounts"],
            "history_len_years": credit.get("history_len_years", 3.0),
            "fraud_score": fraud_score,
            "existing_delinquent": _has_delinquency(self.db, app["applicant_id"]),
        }
        self.update_status(application_id, ApplicationStatus.UNDERWRITING.value, actor=actor)
        score: ScoreResult = score_application(app, context, self.policy)

        # 5) underwriting decision
        decision = underwriting_evaluate(
            app, score, fraud_score=fraud_score, missing_docs=doc_check["missing"],
            policy=self.policy, engine=self.engine_name, has_credit_history=bool(credit["score"]),
        )

        score_dict = {**score.__dict__, "factors": [f.__dict__ for f in score.factors]}
        explanation = self.engine.explain_decision(decision.__dict__, app, score_dict)
        compliance = self.engine.compliance_notes(app, decision.__dict__)

        # 6) persist decision
        decision_id = new_id("dec_")
        dec_row = {
            "id": decision_id, "application_id": application_id, "decision": decision.decision,
            "score": decision.score, "probability_of_default": decision.probability_of_default,
            "risk_level": decision.risk_level, "apr": decision.apr, "approved_amount": decision.approved_amount,
            "term_months": decision.term_months, "reasons": jdump(decision.reasons), "conditions": jdump(decision.conditions),
            "adverse_action": jdump(decision.adverse_action), "engine": decision.engine, "created_at": utcnow_iso(),
        }
        self.db.insert("decisions", dec_row)

        # update application rollup
        status_map = {
            Decision.APPROVE.value: ApplicationStatus.APPROVED.value,
            Decision.CONDITIONALLY_APPROVE.value: ApplicationStatus.CONDITIONALLY_APPROVED.value,
            Decision.MANUAL_REVIEW.value: ApplicationStatus.UNDERWRITING.value,
            Decision.DECLINE.value: ApplicationStatus.REJECTED.value,
        }
        self.db.execute(
            "UPDATE applications SET ai_score=?, ai_pd=?, ai_risk_level=?, ai_recommendation=?, ai_explanation=?, "
            "dti_ratio=?, ltv_ratio=?, status=?, updated_at=? WHERE id=?",
            (decision.score, decision.probability_of_default, decision.risk_level, decision.decision, explanation,
             score.dti_ratio, score.ltv_ratio, status_map.get(decision.decision, ApplicationStatus.UNDERWRITING.value),
             utcnow_iso(), application_id),
        )
        audit_mod.record(self.db, "underwriting_decision", actor=actor, entity="application", entity_id=application_id,
                         after={"decision": decision.decision, "score": decision.score, "fraud_score": fraud_score,
                                "human_review": decision.requires_human_review, "conditions": decision.conditions}, redact=self.redact)

        # 7) notify applicant
        recipient = applicant.get("email") or applicant.get("phone") or application_id
        self._notify(recipient, f"Decision on application {application_id}", explanation)

        return {
            "application_id": application_id,
            "status": status_map.get(decision.decision),
            "credit": credit,
            "fraud": {"score": fraud_score, "band": risk_band(fraud_score), "signals": signals, "narrative": fraud_narrative},
            "documents": doc_check,
            "score": score_dict,
            "score_factors": [f.__dict__ for f in score.factors],
            "decision": decision.__dict__,
            "decision_id": decision_id,
            "explanation": explanation,
            "compliance": compliance,
            "engine": self.engine_name,
            "requires_human_review": decision.requires_human_review,
        }

    # ── origination ───────────────────────────────────────
    def originate(self, application_id: str, *, force: bool = False, actor: str = "ai-agent") -> Dict[str, Any]:
        app = self.get_application(application_id)
        if not app:
            raise ValueError(f"Application {application_id} not found")
        decisions = app.get("decisions") or []
        latest = decisions[0] if decisions else None
        if not force and latest and latest["decision"] == Decision.DECLINE.value:
            raise ValueError("Application is DECLINED; cannot originate. Use force=True with human override.")
        principal = safe_float((latest or {}).get("approved_amount")) or safe_float(app["requested_amount"])
        apr = safe_float((latest or {}).get("apr")) or safe_float(self.policy.get("base_rate_apr"), 0.0899)
        term = safe_int((latest or {}).get("term_months")) or safe_int(app["loan_term_months"], 36)

        result = originate_loan(db=self.db, application_id=application_id, applicant_id=app["applicant_id"],
                                principal=principal, apr=apr, term_months=term, actor=actor)
        self.update_status(application_id, ApplicationStatus.DISBURSED.value, actor=actor)
        loan = self.db.query_one("SELECT * FROM loans WHERE id=?", (result["loan_id"],))
        disb = disburse_funds(loan or {}, app.get("applicant"), self.credentials)
        audit_mod.record(self.db, "disburse", actor=actor, entity="loan", entity_id=result["loan_id"], after=disb)

        recipient = (app.get("applicant") or {}).get("email") or application_id
        self._notify(recipient, "Loan funded",
                     f"Your loan of {principal:,.0f} at APR {apr*100:.2f}% over {term} months has been originated. "
                     f"First payment {result['summary']['monthly_payment']:,.2f} due {result['summary']['first_due_date']}.")
        return {**result, "disbursement": disb}

    # ── servicing ─────────────────────────────────────────
    def record_payment(self, loan_id: str, amount: float, **kw) -> Dict[str, Any]:
        return record_payment(self.db, loan_id, amount, **kw)

    def loan(self, loan_id: str) -> Optional[Dict[str, Any]]:
        loan = self.db.query_one("SELECT * FROM loans WHERE id=?", (loan_id,))
        if not loan:
            return None
        recompute_status(self.db, loan_id)
        loan = self.db.query_one("SELECT * FROM loans WHERE id=?", (loan_id,))
        loan["schedule"] = self.db.query("SELECT * FROM installments WHERE loan_id=? ORDER BY seq", (loan_id,))
        loan["payments"] = self.db.query("SELECT * FROM payments WHERE loan_id=? ORDER BY paid_at", (loan_id,))
        loan["balance"] = loan_balance(self.db, loan_id)
        loan["days_past_due"] = days_past_due(self.db, loan_id)
        loan["payoff"] = payoff(self.db, loan_id)
        return loan

    def list_loans(self) -> List[Dict[str, Any]]:
        loans = self.db.query("SELECT * FROM loans ORDER BY created_at DESC")
        for loan in loans:
            recompute_status(self.db, loan["id"])
            loan["balance"] = loan_balance(self.db, loan["id"])
            loan["days_past_due"] = days_past_due(self.db, loan["id"])
        return loans

    def run_collections(self, as_of: Optional[str] = None) -> List[Dict[str, Any]]:
        return run_collections(self.db, as_of=as_of)

    def payoff(self, loan_id: str) -> Dict[str, Any]:
        return payoff(self.db, loan_id)

    # ── autonomous agent ──────────────────────────────────
    def run_agent_cycle(self, actor: str = "ai-agent", limit: Optional[int] = None) -> Dict[str, Any]:
        from .agent import AutonomousLoanAgent
        return AutonomousLoanAgent(self).run_cycle(actor=actor, limit=limit)

    # ── assistant ─────────────────────────────────────────
    def chat(self, message: str, *, application_id: Optional[str] = None, loan_id: Optional[str] = None,
             history: Optional[List[Dict[str, str]]] = None) -> str:
        context = self._build_chat_context(application_id, loan_id)
        return self.engine.chat(message, context=context, history=history)

    def _build_chat_context(self, application_id: Optional[str], loan_id: Optional[str]) -> str:
        parts: List[str] = []
        if application_id:
            app = self.get_application(application_id)
            if app:
                parts.append("APPLICATION:\n" + json.dumps(_public_app(app), default=str, indent=2)[:4000])
        if loan_id:
            loan = self.loan(loan_id)
            if loan:
                slim = {k: v for k, v in loan.items() if k not in ("schedule", "payments")}
                slim["recent_schedule"] = loan["schedule"][:6]
                slim["recent_payments"] = loan["payments"][-6:]
                parts.append("LOAN:\n" + json.dumps(slim, default=str, indent=2)[:4000])
        return "\n\n".join(parts)

    # ── reporting ─────────────────────────────────────────
    def report_summary(self) -> Dict[str, Any]:
        from .reports import summary
        return summary(self.db)

    def export(self, what: str = "applications") -> List[Dict[str, Any]]:
        if what == "loans":
            return self.list_loans()
        if what == "audit":
            return audit_mod.history(self.db, limit=10000)
        return self.list_applications()

    # ── helpers ───────────────────────────────────────────
    def _notify(self, recipient: Optional[str], subject: str, body: str, channel: Optional[str] = None) -> None:
        try:
            notify(self.db, recipient=recipient or "unknown", subject=subject, body=body, channel=channel,
                   credentials=self.credentials, outbox_dir=self.data_dir / "outbox", redact=self.redact)
        except Exception:
            pass

# ── module helpers ───────────────────────────────────────────────────────────
def _coerce_application_input(data: Any) -> ApplicationInput:
    if isinstance(data, ApplicationInput):
        return data
    if not isinstance(data, dict):
        raise TypeError("data must be ApplicationInput or dict")
    applicant_data = data.get("applicant") or {}
    applicant = ApplicantInput(**{k: v for k, v in applicant_data.items() if k in ApplicantInput.__dataclass_fields__})
    app_kwargs = {k: v for k, v in data.items() if k in ApplicationInput.__dataclass_fields__ and k != "applicant"}
    return ApplicationInput(applicant=applicant, **app_kwargs)

def _policy_overrides(creds: Credentials) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    if creds.get("MAX_LOAN_AMOUNT_AUTO_APPROVE"):
        out["auto_approve_limit"] = safe_float(creds.get("MAX_LOAN_AMOUNT_AUTO_APPROVE"), 50000.0)
    if creds.get("ENABLE_HUMAN_IN_THE_LOOP") is not None:
        out["enable_human_in_the_loop"] = creds.get_bool("ENABLE_HUMAN_IN_THE_LOOP", True)
    return out

def _has_delinquency(db: Database, applicant_id: Optional[str]) -> bool:
    if not applicant_id:
        return False
    row = db.query_one("SELECT id FROM loans WHERE applicant_id=? AND status='delinquent' LIMIT 1", (applicant_id,))
    return bool(row)

def _public_app(app: Dict[str, Any]) -> Dict[str, Any]:
    drop = {"ssn_last4", "phone", "address_street", "address_zip", "dob"}
    out = {k: v for k, v in app.items() if k not in drop}
    if isinstance(out.get("applicant"), dict):
        out["applicant"] = {k: v for k, v in out["applicant"].items() if k not in drop and k != "email"}
    return out

def _guess_mime(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    return {
        ".txt": "text/plain", ".md": "text/markdown", ".csv": "text/csv", ".json": "application/json",
        ".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".tif": "image/tiff", ".tiff": "image/tiff", ".html": "text/html",
    }.get(ext, "application/octet-stream")
