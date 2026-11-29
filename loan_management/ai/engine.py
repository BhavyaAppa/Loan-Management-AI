"""
engine.py – AIEngine interface + factory.

Numeric scoring is always done by the transparent deterministic
``scoring``/``fraud`` modules (explainable, auditable). The engine adds
natural-language intelligence: explanations, document analysis, fraud narrative,
compliance notes, conversational assistance, and agentic planning. When an LLM
provider is configured it's used; otherwise :class:`LocalAIEngine` is used and
nothing requires network access.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Protocol, runtime_checkable

@runtime_checkable
class AIEngine(Protocol):
    name: str

    def complete(self, prompt: str, system: Optional[str] = None, context: Optional[str] = None) -> str: ...
    def explain_decision(self, decision: Dict[str, Any], app: Dict[str, Any], score: Optional[Dict[str, Any]] = None) -> str: ...
    def classify_document(self, filename: str, mime_type: str, text_preview: str) -> Dict[str, Any]: ...
    def fraud_narrative(self, app: Dict[str, Any], signals: List[Dict[str, Any]]) -> str: ...
    def compliance_notes(self, app: Dict[str, Any], decision: Dict[str, Any]) -> List[str]: ...
    def chat(self, message: str, context: str = "", history: Optional[List[Dict[str, str]]] = None) -> str: ...
    def plan_agentic_steps(self, task: str, state: Dict[str, Any]) -> List[str]: ...

def get_engine(settings: Any = None, credentials: Any = None) -> AIEngine:
    """Return an LLM-backed engine if usable, else the local engine."""
    from ..credentials import Credentials
    creds = credentials if isinstance(credentials, Credentials) else None

    provider = "local"
    if creds is not None:
        provider = creds.llm_provider()
    elif isinstance(settings, Credentials):
        provider = settings.llm_provider()

    if provider != "local":
        try:
            from .llm_client import LLMClient
            client = LLMClient.from_credentials(creds or settings)  # type: ignore[arg-type]
            if client.is_ready():
                return client
        except Exception:
            pass
    from .own_ai import LoanManagementAI
    return LoanManagementAI()
