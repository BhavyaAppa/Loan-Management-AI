"""
router.py – Multi-model selection, retries & fallback runtime
Loan Management System – Agentic AI
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, AsyncIterator, Dict, List, Optional

import yaml
from tenacity import (
    AsyncRetrying,
    RetryError,
    stop_after_attempt,
    wait_exponential,
)

from config.settings import settings
from core.telemetry import telemetry

logger = logging.getLogger(__name__)

# Load model/fallback config
_MODELS_CONFIG: Dict[str, Any] = {}
_FALLBACK_CHAINS: Dict[str, List[str]] = {}
_TASK_ROUTING: Dict[str, str] = {}


def _load_model_config() -> None:
    global _MODELS_CONFIG, _FALLBACK_CHAINS, _TASK_ROUTING
    with open("config/models.yaml", "r") as f:
        cfg = yaml.safe_load(f)
    _MODELS_CONFIG = cfg.get("models", {})
    _FALLBACK_CHAINS = cfg.get("fallback_chains", {})
    _TASK_ROUTING = cfg.get("task_routing", {})


_load_model_config()


# ── LLM Client Factory ────────────────────────────────────────

def _get_llm_client(model_name: str) -> Any:
    """Return the appropriate LLM client for the given model name."""
    cfg = _MODELS_CONFIG.get(model_name)
    if not cfg:
        raise ValueError(f"Unknown model: {model_name}")

    provider = cfg["provider"]

    if provider == "openai":
        from openai import AsyncOpenAI
        return AsyncOpenAI(api_key=settings.OPENAI_API_KEY), cfg["model_id"]

    elif provider == "anthropic":
        from anthropic import AsyncAnthropic
        return AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY), cfg["model_id"]

    elif provider == "google":
        import google.generativeai as genai
        genai.configure(api_key=settings.GOOGLE_API_KEY)
        return genai, cfg["model_id"]

    raise ValueError(f"Unsupported provider: {provider}")


# ── Core Router ───────────────────────────────────────────────

class ModelRouter:
    """
    Selects the best model for a task, retries on transient errors,
    and falls back through the configured chain on hard failures.
    """

    def __init__(self):
        self._spend_tracker: Dict[str, float] = {}   # model → USD spent this session

    def get_chain(self, task_type: Optional[str] = None, chain_name: Optional[str] = None) -> List[str]:
        """Return ordered list of model names to try."""
        if chain_name and chain_name in _FALLBACK_CHAINS:
            return list(_FALLBACK_CHAINS[chain_name])
        if task_type and task_type in _TASK_ROUTING:
            chain_key = _TASK_ROUTING[task_type]
            return list(_FALLBACK_CHAINS.get(chain_key, []))
        return list(_FALLBACK_CHAINS.get("default", ["gpt-4o"]))

    async def call(
        self,
        messages: List[Dict[str, str]],
        task_type: Optional[str] = None,
        chain_name: Optional[str] = None,
        tools: Optional[List[Dict]] = None,
        temperature: float = settings.TEMPERATURE,
        max_tokens: int = settings.MAX_TOKENS,
        stream: bool = False,
    ) -> Dict[str, Any]:
        """
        Try each model in the fallback chain until one succeeds.
        Returns a normalised response dict.
        """
        chain = self.get_chain(task_type=task_type, chain_name=chain_name)
        last_error: Optional[Exception] = None

        for model_name in chain:
            try:
                result = await self._call_with_retry(
                    model_name=model_name,
                    messages=messages,
                    tools=tools,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                self._track_spend(model_name, result.get("usage", {}))
                return result

            except Exception as exc:
                logger.warning("Model %s failed: %s – trying next in chain", model_name, exc)
                last_error = exc
                telemetry.increment("model_fallback_total", tags={"model": model_name})

        raise RuntimeError(
            f"All models in chain {chain} failed. Last error: {last_error}"
        ) from last_error

    async def _call_with_retry(
        self,
        model_name: str,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict]],
        temperature: float,
        max_tokens: int,
    ) -> Dict[str, Any]:
        cfg = _MODELS_CONFIG[model_name]
        provider = cfg["provider"]

        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=2, max=10),
            reraise=True,
        ):
            with attempt:
                start = time.perf_counter()

                if provider == "openai":
                    response = await self._call_openai(model_name, cfg, messages, tools, temperature, max_tokens)
                elif provider == "anthropic":
                    response = await self._call_anthropic(model_name, cfg, messages, tools, temperature, max_tokens)
                elif provider == "google":
                    response = await self._call_google(model_name, cfg, messages, temperature, max_tokens)
                else:
                    raise ValueError(f"Unsupported provider: {provider}")

                latency = time.perf_counter() - start
                telemetry.record_latency("llm_latency_seconds", latency, tags={"model": model_name})
                return response

    async def _call_openai(self, model_name, cfg, messages, tools, temperature, max_tokens) -> Dict:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        kwargs = dict(
            model=cfg["model_id"],
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        resp = await client.chat.completions.create(**kwargs)
        msg = resp.choices[0].message
        return {
            "content": msg.content,
            "tool_calls": [tc.model_dump() for tc in (msg.tool_calls or [])],
            "model": model_name,
            "usage": {"input": resp.usage.prompt_tokens, "output": resp.usage.completion_tokens},
        }

    async def _call_anthropic(self, model_name, cfg, messages, tools, temperature, max_tokens) -> Dict:
        from anthropic import AsyncAnthropic
        client = AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
        # Convert OpenAI-style messages to Anthropic format
        system_msg = next((m["content"] for m in messages if m["role"] == "system"), "")
        user_messages = [m for m in messages if m["role"] != "system"]

        kwargs = dict(
            model=cfg["model_id"],
            max_tokens=max_tokens,
            temperature=temperature,
            messages=user_messages,
        )
        if system_msg:
            kwargs["system"] = system_msg
        if tools:
            kwargs["tools"] = tools

        resp = await client.messages.create(**kwargs)
        content = next((b.text for b in resp.content if hasattr(b, "text")), "")
        tool_calls = [b.model_dump() for b in resp.content if b.type == "tool_use"]
        return {
            "content": content,
            "tool_calls": tool_calls,
            "model": model_name,
            "usage": {"input": resp.usage.input_tokens, "output": resp.usage.output_tokens},
        }

    async def _call_google(self, model_name, cfg, messages, temperature, max_tokens) -> Dict:
        import google.generativeai as genai
        genai.configure(api_key=settings.GOOGLE_API_KEY)
        model = genai.GenerativeModel(cfg["model_id"])
        prompt = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in messages)
        resp = await asyncio.to_thread(model.generate_content, prompt)
        return {
            "content": resp.text,
            "tool_calls": [],
            "model": model_name,
            "usage": {"input": 0, "output": 0},
        }

    def _track_spend(self, model_name: str, usage: Dict) -> None:
        cfg = _MODELS_CONFIG.get(model_name, {})
        cost = (
            usage.get("input", 0) / 1000 * cfg.get("cost_per_1k_input_tokens", 0)
            + usage.get("output", 0) / 1000 * cfg.get("cost_per_1k_output_tokens", 0)
        )
        self._spend_tracker[model_name] = self._spend_tracker.get(model_name, 0) + cost
        telemetry.record_gauge("llm_spend_usd", cost, tags={"model": model_name})


# Singleton
model_router = ModelRouter()
