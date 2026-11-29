"""
base_agent.py – Base class for all loan management agents
Loan Management System – Agentic AI
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, ClassVar, Dict, List, Optional, Type

import yaml

logger = logging.getLogger(__name__)

_AGENT_REGISTRY: Dict[str, "BaseAgent"] = {}


class BaseAgent(ABC):
    """
    Abstract base for all single agents and sub-orchestrators.
    Subclasses declare:
      - name         : matches key in agents.yaml
      - tool_definitions : list of OpenAI-style tool schemas
      - system_prompt    : loaded from prompts/<name>_system.md
    """

    name: ClassVar[str] = ""
    _config_cache: ClassVar[Optional[Dict[str, Any]]] = None

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if cls.name:
            _AGENT_REGISTRY[cls.name] = cls()

    # ── Abstract interface ────────────────────────────────────

    @property
    @abstractmethod
    def tool_definitions(self) -> List[Dict[str, Any]]:
        """Return OpenAI-style tool schema list for this agent."""
        ...

    @property
    def system_prompt(self) -> str:
        """Load system prompt from prompts/<name>_system.md."""
        prompt_path = Path("intelligence/prompts") / f"{self.name}_system.md"
        if prompt_path.exists():
            return prompt_path.read_text(encoding="utf-8")
        logger.warning("No system prompt found at %s, using default.", prompt_path)
        return self._default_system_prompt()

    # ── Class-level registry ──────────────────────────────────

    @classmethod
    def get(cls, name: str) -> "BaseAgent":
        agent = _AGENT_REGISTRY.get(name)
        if not agent:
            raise ValueError(f"Agent '{name}' not registered. Available: {list(_AGENT_REGISTRY)}")
        return agent

    @classmethod
    def all_agents(cls) -> Dict[str, "BaseAgent"]:
        return dict(_AGENT_REGISTRY)

    # ── Config helpers ────────────────────────────────────────

    @classmethod
    def _load_agents_config(cls) -> Dict[str, Any]:
        if cls._config_cache is None:
            with open("config/agents.yaml", "r") as f:
                cls._config_cache = yaml.safe_load(f).get("agents", {})
        return cls._config_cache

    @property
    def config(self) -> Dict[str, Any]:
        return self._load_agents_config().get(self.name, {})

    @property
    def max_steps(self) -> int:
        return self.config.get("max_steps", 25)

    @property
    def model(self) -> str:
        return self.config.get("model", "gpt-4o")

    # ── Default prompt ────────────────────────────────────────

    def _default_system_prompt(self) -> str:
        return (
            f"You are the {self.name.replace('_', ' ').title()} for the Loan Management System. "
            "Your goal is to assist with loan processing tasks accurately and within compliance boundaries. "
            "Always follow governance rules, do not share PII unnecessarily, and escalate uncertain decisions."
        )
