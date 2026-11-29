"""
local_engine.py – Transparent, fully-offline AI engine.

No network, no external model. Deterministic, explainable outputs. Used by
default and as a fallback when no LLM provider is configured or an LLM call
fails. Implements the same interface as the LLM client.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..documents import classify_document, extract_fields
from ..models import Decision

class LocalAIEngine:
    name = "local-ai"

    # ── text completion ───────────────────────────────────
    def complete(self, prompt: str, system: Optional[str] = None, context: Optional[str] = None) -> str:
        # No generative model offline; return a structured echo + guidance.
        parts = []
        if system:
            parts.append(f"[system] {system}")
        if context:
            parts.append(f"[context] {context}")
        parts.append(f"[prompt] {prompt}")
        return "Offline AI engine: insufficient context for free-form generation; " + " ".join(parts)[:1000]

    # ── decision explanation ──────────────────────────────
    def explain_decision(self, decision: Dict[str, Any], app: Dict[str, Any], score: Optional[Dict[str, Any]] = None) -> str:
        dec = decision.get("decision", "")
        name = (app.get("first_name", "") + " " + app.get("last_name", "")).strip() or "The applicant"
        amount = app.get("requested_amount", 0)
        score_val = decision.get("score") or (score or {}).get("score", "n/a")
        apr = decision.get("apr")
        lines = []
        if dec == Decision.APPROVE.value:
            lines.append(f"{name}'s application for {amount:,.0f} is APPROVED.")
        elif dec == Decision.CONDITIONALLY_APPROVE.value:
            lines.append(f"{name}'s application for {amount:,.0f} is CONDITIONALLY APPROVED, subject to conditions below.")
        elif dec == Decision.MANUAL_REVIEW.value:
            lines.append(f"{name}'s application for {amount:,.0f} has been routed for MANUAL REVIEW by a human.")
        else:
            lines.append(f"{name}'s application for {amount:,.0f} is DECLINED.")
        lines.append(f"AI credit score: {score_val}. Risk level: {decision.get('risk_level', 'n/a')}.")
        if apr is not None and dec in (Decision.APPROVE.value, Decision.CONDITIONALLY_APPROVE.value, Decision.MANUAL_REVIEW.value):
            lines.append(f"Indicative APR: {float(apr)*100:.2f}%.")
        reasons = decision.get("reasons") or []
        if reasons:
            lines.append("Reasons: " + "; ".join(str(r) for r in reasons))
        conditions = decision.get("conditions") or []
        if conditions:
            lines.append("Conditions: " + "; ".join(str(c) for c in conditions))
        adverse = decision.get("adverse_action") or []
        if adverse and dec in (Decision.DECLINE.value, Decision.CONDITIONALLY_APPROVE.value, Decision.MANUAL_REVIEW.value):
            lines.append("Adverse-action codes: " + ", ".join(str(a) for a in adverse))
        if decision.get("requires_human_review"):
            lines.append("This decision was produced by an AI system and is subject to human review and applicable law.")
        else:
            lines.append("This decision was produced by an AI system under file-based policy and is fully audited; "
                         "not legal/financial advice. Applicable law still applies.")
        return "\n".join(lines)

    # ── documents ─────────────────────────────────────────
    def classify_document(self, filename: str, mime_type: str, text_preview: str) -> Dict[str, Any]:
        dtype, conf = classify_document(filename, mime_type, text_preview)
        return {"document_type": dtype, "confidence": conf, "extracted": extract_fields(text_preview), "engine": self.name}

    # ── fraud ─────────────────────────────────────────────
    def fraud_narrative(self, app: Dict[str, Any], signals: List[Dict[str, Any]]) -> str:
        if not signals:
            return "No fraud signals detected on this application."
        bullets = "; ".join(f"[{s.get('severity','?')}] {s.get('detail','')}" for s in signals)
        return f"{len(signals)} fraud signal(s): {bullets}"

    # ── compliance ────────────────────────────────────────
    def compliance_notes(self, app: Dict[str, Any], decision: Dict[str, Any]) -> List[str]:
        notes = [
            "ECOA/fair-lending: no protected-class attributes used in scoring.",
            "Adverse-action reasons provided." if decision.get("adverse_action") else "No adverse-action codes.",
            "Decision + inputs recorded in append-only audit log.",
        ]
        if app.get("loan_type") in ("home", "refinance"):
            notes.append("HMDA/TILA/Reg Z + Reg X disclosures required for secured credit; human review recommended.")
        if decision.get("decision") == Decision.DECLINE.value:
            notes.append("Applicant must receive adverse-action notice with specific reasons within required timeframe.")
        return notes

    # ── conversational ────────────────────────────────────
    def chat(self, message: str, context: str = "", history: Optional[List[Dict[str, str]]] = None) -> str:
        m = message.strip()
        ml = m.lower()
        if any(k in ml for k in ("balance", "owe", "payoff", "pay off")):
            if context:
                return "Here is your account context:\n" + context + "\n(Your exact balance and payoff are above; contact the servicer for a formal payoff quote.)"
            return "I don't have your loan on file. Please provide your loan ID."
        if any(k in ml for k in ("payment", "due date", "due", "schedule", "amortization")):
            return ("Your payment amount and due dates are in your schedule"
                    + (":\n" + context if context else ". Provide your loan ID to see exact figures."))
        if any(k in ml for k in ("rate", "interest", "apr")):
            return "Your APR is shown on your loan terms" + ("; see context.\n" + context if context else ". Provide your loan ID.")
        if any(k in ml for k in ("approve", "approved", "status", "decision", "underwriting")):
            return "Application status/decision is recorded in your file" + ("; see context.\n" + context if context else ". Provide your application ID.")
        if any(k in ml for k in ("document", "paperwork", "proof", "upload")):
            return "Required documents depend on loan type. Common needs: government ID, income proof (paystub/W-2/1099), bank statements, tax returns; secured loans also need appraisal/collateral docs."
        if any(k in ml for k in ("hello", "hi", "hey")):
            return "Hello! I'm your AI loan assistant. Ask about your balance, payment, rate, status, or required documents."
        if context:
            return "Based on your file:\n" + context
        return ("I'm an AI loan assistant. I can help with balance, payments, rate, status, documents, "
                "or collections. Provide your loan/application ID for account-specific answers.")

    # ── agentic planning ──────────────────────────────────
    def plan_agentic_steps(self, task: str, state: Dict[str, Any]) -> List[str]:
        return [
            "load_application",
            "verify_documents",
            "pull_credit",
            "detect_fraud",
            "score_application",
            "evaluate_underwriting",
            "record_decision",
            "originate_or_queue_human_review",
            "notify_applicant",
            "write_audit",
        ]
