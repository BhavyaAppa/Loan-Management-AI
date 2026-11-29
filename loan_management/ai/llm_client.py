"""
llm_client.py – Generic OpenAI-compatible / Anthropic / Google LLM client.

Standard-library HTTP only. Reads credentials from a Credentials object.
Always safe: `complete` catches errors and (optionally) falls back to the local
engine. Numeric scoring is NOT delegated to the LLM (kept deterministic); the
LLM enhances natural-language outputs.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from ..credentials import Credentials
from .prompts import (
    COMPLIANCE_SYSTEM, CREDIT_SCORING_SYSTEM, CUSTOMER_SERVICE_SYSTEM,
    DOCUMENT_SYSTEM, EXPLANATION_SYSTEM, FRAUD_SYSTEM, UNDERWRITING_SYSTEM,
)

class LLMClient:
    name = "llm"

    def __init__(self, creds: Credentials):
        self.creds = creds
        self.provider = creds.llm_provider()
        self.api_key = creds.llm_api_key() or creds.secret("ANTHROPIC_API_KEY") or creds.secret("GOOGLE_API_KEY")
        self.model = creds.get("LLM_MODEL") or self._default_model()
        self.max_tokens = creds.get_int("LLM_MAX_TOKENS", 1024)
        self.temperature = creds.get_float("LLM_TEMPERATURE", 0.2)
        self.timeout = creds.get_int("LLM_TIMEOUT_SECONDS", 30)
        self.base_url = (creds.get("LLM_BASE_URL") or creds.get("OPENAI_BASE_URL") or self._default_base()).rstrip("/")
        self.api_version = creds.get("LLM_API_VERSION")
        self.organization = creds.get("LLM_ORGANIZATION")
        self.name = f"llm:{self.provider}:{self.model}"
        self._local = None  # lazy fallback

    # ── construction ──────────────────────────────────────
    @classmethod
    def from_credentials(cls, creds: Credentials) -> "LLMClient":
        return cls(creds)

    def _default_model(self) -> str:
        return {
            "openai": "gpt-4o-mini", "azure": "gpt-4o-mini", "anthropic": "claude-3-5-sonnet-latest",
            "google": "gemini-1.5-flash", "ollama": "llama3.1", "openai-compatible": "gpt-4o-mini",
        }.get(self.provider, "gpt-4o-mini")

    def _default_base(self) -> str:
        return {
            "openai": "https://api.openai.com/v1", "anthropic": "https://api.anthropic.com",
            "google": "https://generativelanguage.googleapis.com", "ollama": "http://localhost:11434/v1",
        }.get(self.provider, self.creds.get("LLM_BASE_URL") or "https://api.openai.com/v1")

    def is_ready(self) -> bool:
        if self.provider == "ollama":
            return True
        if self.provider in ("openai-compatible", "local"):
            return bool(self.base_url)
        return bool(self.api_key)

    # ── core completion ───────────────────────────────────
    def complete(self, prompt: str, system: Optional[str] = None, context: Optional[str] = None) -> str:
        try:
            messages: List[Dict[str, str]] = []
            if system:
                messages.append({"role": "system", "content": system})
            user = prompt if not context else f"{prompt}\n\n---CONTEXT---\n{context}"
            messages.append({"role": "user", "content": user})
            return self._chat(messages)
        except Exception as exc:
            return self._fallback_text(prompt, system, context, exc)

    def _fallback_text(self, prompt: str, system: Optional[str], context: Optional[str], exc: Exception) -> str:
        try:
            local = self._get_local()
            base = local.complete(prompt, system=system, context=context)
            return base + f"\n\n[offline fallback: LLM unavailable ({type(exc).__name__})]"
        except Exception:
            return f"LLM unavailable: {exc}"

    def _get_local(self):
        if self._local is None:
            from .local_engine import LocalAIEngine
            self._local = LocalAIEngine()
        return self._local

    def _chat(self, messages: List[Dict[str, str]]) -> str:
        if self.provider == "anthropic":
            return self._anthropic(messages)
        if self.provider == "google":
            return self._google(messages)
        return self._openai_compatible(messages)

    def _http_post(self, url: str, payload: Dict[str, Any], headers: Dict[str, str]) -> Dict[str, Any]:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers}, method="POST")
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:  # noqa: S310
            return json.loads(resp.read().decode("utf-8"))

    def _openai_compatible(self, messages: List[Dict[str, str]]) -> str:
        headers: Dict[str, str] = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if self.organization:
            headers["OpenAI-Organization"] = self.organization
        if self.provider == "azure":
            headers["api-key"] = self.api_key or ""
            version = self.api_version or "2024-06-01"
            url = f"{self.base_url}/openai/deployments/{self.model}/chat/completions?api-version={version}"
            headers.pop("Authorization", None)
        else:
            url = f"{self.base_url}/chat/completions"
        payload = {"model": self.model, "messages": messages, "max_tokens": self.max_tokens, "temperature": self.temperature}
        body = self._http_post(url, payload, headers)
        return body["choices"][0]["message"]["content"].strip()

    def _anthropic(self, messages: List[Dict[str, str]]) -> str:
        system = "\n".join(m["content"] for m in messages if m["role"] == "system")
        convo = [{"role": m["role"], "content": m["content"]} for m in messages if m["role"] != "system"]
        payload: Dict[str, Any] = {"model": self.model, "max_tokens": self.max_tokens, "messages": convo}
        if system:
            payload["system"] = system
        headers = {"x-api-key": self.api_key or "", "anthropic-version": "2023-06-01"}
        body = self._http_post(f"{self.base_url}/v1/messages", payload, headers)
        return "".join(part.get("text", "") for part in body.get("content", [])).strip()

    def _google(self, messages: List[Dict[str, str]]) -> str:
        system = "\n".join(m["content"] for m in messages if m["role"] == "system")
        convo = [{"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["content"]}]} for m in messages if m["role"] != "system"]
        payload: Dict[str, Any] = {"contents": convo}
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}
        payload["generationConfig"] = {"maxOutputTokens": self.max_tokens, "temperature": self.temperature}
        key = self.api_key or ""
        url = f"{self.base_url}/v1beta/models/{self.model}:generateContent?key={key}"
        body = self._http_post(url, payload, {})
        cands = body.get("candidates", [])
        if not cands:
            return ""
        return "".join(p.get("text", "") for p in cands[0].get("content", {}).get("parts", [])).strip()

    # ── higher-level AI tasks (numeric scoring stays deterministic) ───────────
    def explain_decision(self, decision: Dict[str, Any], app: Dict[str, Any], score: Optional[Dict[str, Any]] = None) -> str:
        ctx = json.dumps({"decision": decision, "applicant": _safe_app(app), "score": score}, default=str)[:6000]
        prompt = ("Write a clear, compliant explanation of this loan decision for the applicant. "
                  "Include specific reasons and, if declined, adverse-action reasons. No protected-class info.")
        out = self.complete(prompt, system=EXPLANATION_SYSTEM, context=ctx)
        if "offline fallback" in out or out.startswith("LLM unavailable"):
            return self._get_local().explain_decision(decision, app, score)
        return out

    def classify_document(self, filename: str, mime_type: str, text_preview: str) -> Dict[str, Any]:
        try:
            ctx = json.dumps({"filename": filename, "mime_type": mime_type, "text_preview": text_preview[:3000]})
            out = self.complete(
                'Classify this loan document. Reply JSON: {"document_type": one of '
                'identity|income|bank_statement|tax_return|property_appraisal|employment_letter|credit_report|other, '
                '"confidence": 0-1, "extracted": {...}}', system=DOCUMENT_SYSTEM, context=ctx)
            data = _extract_json(out)
            if data:
                data.setdefault("engine", self.name)
                return data
        except Exception:
            pass
        return self._get_local().classify_document(filename, mime_type, text_preview)

    def fraud_narrative(self, app: Dict[str, Any], signals: List[Dict[str, Any]]) -> str:
        try:
            ctx = json.dumps({"applicant": _safe_app(app), "signals": signals}, default=str)[:6000]
            out = self.complete("Summarize fraud risk for an underwriter in 3-4 sentences.", system=FRAUD_SYSTEM, context=ctx)
            if "offline fallback" in out or out.startswith("LLM unavailable"):
                return self._get_local().fraud_narrative(app, signals)
            return out
        except Exception:
            return self._get_local().fraud_narrative(app, signals)

    def compliance_notes(self, app: Dict[str, Any], decision: Dict[str, Any]) -> List[str]:
        try:
            ctx = json.dumps({"applicant": _safe_app(app), "decision": decision}, default=str)[:6000]
            out = self.complete("List compliance considerations (JSON array of strings).", system=COMPLIANCE_SYSTEM, context=ctx)
            data = _extract_json(out)
            if isinstance(data, list):
                return [str(x) for x in data]
        except Exception:
            pass
        return self._get_local().compliance_notes(app, decision)

    def chat(self, message: str, context: str = "", history: Optional[List[Dict[str, str]]] = None) -> str:
        try:
            messages: List[Dict[str, str]] = [{"role": "system", "content": CUSTOMER_SERVICE_SYSTEM}]
            if context:
                messages.append({"role": "system", "content": "Account context:\n" + context})
            for h in (history or []):
                messages.append({"role": h.get("role", "user"), "content": h.get("content", "")})
            messages.append({"role": "user", "content": message})
            out = self._chat(messages)
            return out
        except Exception:
            return self._get_local().chat(message, context=context, history=history)

    def plan_agentic_steps(self, task: str, state: Dict[str, Any]) -> List[str]:
        return self._get_local().plan_agentic_steps(task, state)

    # ── credit/underwriting natural-language helpers (numbers from local scorer) ─
    def credit_summary(self, app: Dict[str, Any], score: Dict[str, Any]) -> str:
        ctx = json.dumps({"applicant": _safe_app(app), "score": score}, default=str)[:6000]
        out = self.complete("Summarize creditworthiness in 3 sentences.", system=CREDIT_SCORING_SYSTEM, context=ctx)
        return out

    def underwriting_report(self, app: Dict[str, Any], decision: Dict[str, Any]) -> str:
        ctx = json.dumps({"applicant": _safe_app(app), "decision": decision}, default=str)[:6000]
        return self.complete("Produce a concise underwriting report.", system=UNDERWRITING_SYSTEM, context=ctx)


def _safe_app(app: Dict[str, Any]) -> Dict[str, Any]:
    """Strip direct identifiers before sending context to an external LLM."""
    drop = {"ssn_last4", "phone", "email", "address_street", "address_zip", "dob", "id", "applicant_id"}
    return {k: v for k, v in app.items() if k not in drop}

def _extract_json(text: str) -> Any:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    # find first {...} or [...]
    for open_c, close_c in (("{", "}"), ("[", "]")):
        i = text.find(open_c)
        j = text.rfind(close_c)
        if 0 <= i < j:
            try:
                return json.loads(text[i:j + 1])
            except ValueError:
                continue
    try:
        return json.loads(text)
    except ValueError:
        return None
