"""AI engine layer: pluggable LLM backend + transparent offline engine."""

from .engine import AIEngine, get_engine
from .local_engine import LocalAIEngine
from .llm_client import LLMClient
from .own_ai import LoanManagementAI, OwnCreditModel

__all__ = ["AIEngine", "get_engine", "LocalAIEngine", "LLMClient", "LoanManagementAI", "OwnCreditModel"]
