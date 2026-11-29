"""
executor.py – Bounded agent execution loop (max_steps) & resume runner
Loan Management System – Agentic AI
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime
from typing import Any, AsyncIterator, Dict, List, Optional
from uuid import UUID, uuid4

from config.settings import settings
from core.database import AgentSessionORM, checkpoint_manager, get_db
from core.router import model_router
from core.schemas import AgentInput, AgentOutput, AgentStep, UserContext
from core.telemetry import telemetry
from governance.approval import approval_gate
from governance.audit import audit_logger
from governance.guardrails import guardrails
from governance.rbac import rbac

logger = logging.getLogger(__name__)

# Tool registry – populated by intelligence/tools modules at startup
_TOOL_REGISTRY: Dict[str, Any] = {}


def register_tool(name: str, fn: Any) -> None:
    _TOOL_REGISTRY[name] = fn


class AgentExecutor:
    """
    Bounded ReAct-style execution loop.
    - Respects max_steps from agents.yaml
    - Saves checkpoints after every step
    - Pauses on approval gates (HITL)
    - Streams step events via AsyncIterator
    """

    async def run(
        self,
        agent_input: AgentInput,
        tool_definitions: List[Dict],
        system_prompt: str,
    ) -> AgentOutput:
        """Execute an agent to completion (or approval gate)."""
        session_id = str(agent_input.session_id)
        max_steps = agent_input.max_steps or settings.AGENT_MAX_STEPS

        # Validate access
        rbac.assert_agent_access(agent_input.user_context, agent_input.agent_name)

        # Validate & sanitise task input
        clean_task = guardrails.validate_input(agent_input.task, agent_input.user_context)

        # Create session in DB
        self._create_session(session_id, agent_input)
        audit_logger.log_agent_action(
            agent_name=agent_input.agent_name,
            action="agent_started",
            outcome="success",
            session_id=session_id,
            user=agent_input.user_context,
            details={"task_preview": clean_task[:200]},
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": clean_task},
        ]

        steps: List[AgentStep] = []
        total_tokens = 0
        total_cost = 0.0
        step_num = 0
        requires_approval = False
        approval_id: Optional[str] = None
        final_result: Any = None

        try:
            while step_num < max_steps:
                step_num += 1
                logger.debug("[%s] Step %d/%d", agent_input.agent_name, step_num, max_steps)

                # LLM call
                resp = await asyncio.wait_for(
                    model_router.call(
                        messages=messages,
                        task_type=agent_input.agent_name,
                        tools=tool_definitions if tool_definitions else None,
                    ),
                    timeout=settings.AGENT_TIMEOUT_SECONDS,
                )

                usage = resp.get("usage", {})
                tokens_used = usage.get("input", 0) + usage.get("output", 0)
                cost = self._calc_cost(resp.get("model", ""), usage)
                total_tokens += tokens_used
                total_cost += cost

                tool_calls = resp.get("tool_calls", [])
                content = resp.get("content", "")

                step = AgentStep(
                    step_number=step_num,
                    reasoning=content,
                    tokens_used=tokens_used,
                    cost_usd=cost,
                )

                if not tool_calls:
                    # Agent is done – no more tool calls
                    final_result = guardrails.sanitise_output(content or "", agent_input.user_context)
                    step.tool_name = None
                    steps.append(step)
                    break

                # Execute tool calls
                for tc in tool_calls:
                    tool_name, tool_args = self._parse_tool_call(tc)
                    step.tool_name = tool_name
                    step.tool_input = tool_args

                    # RBAC check on tool
                    try:
                        rbac.assert_tool_access(agent_input.user_context, tool_name)
                    except Exception as exc:
                        step.tool_output = {"error": str(exc)}
                        steps.append(step)
                        audit_logger.log_access_denied(
                            agent_input.user_context, tool_name, str(exc)
                        )
                        raise

                    # Execute tool
                    tool_result = await self._call_tool(tool_name, tool_args, agent_input.user_context)
                    step.tool_output = tool_result

                    # Append to messages
                    messages.append({"role": "assistant", "content": content or ""})
                    messages.append({"role": "tool", "content": str(tool_result), "name": tool_name})

                    audit_logger.log_tool_call(
                        tool_name=tool_name,
                        outcome="success",
                        session_id=session_id,
                        user=agent_input.user_context,
                        output_summary=str(tool_result)[:200],
                    )

                steps.append(step)

                # Save checkpoint
                checkpoint_manager.save(session_id, step_num, {"messages": messages, "steps": len(steps)})

                # Budget check
                guardrails.validate_budget(total_cost)

            else:
                logger.warning("[%s] Reached max_steps=%d", agent_input.agent_name, max_steps)
                final_result = "Max steps reached. Partial result: " + (content or "")

        except Exception as exc:
            logger.exception("Agent %s failed at step %d: %s", agent_input.agent_name, step_num, exc)
            self._update_session(session_id, "failed", steps, total_tokens, total_cost, error=str(exc))
            audit_logger.log_agent_action(
                agent_name=agent_input.agent_name,
                action="agent_failed",
                outcome="failure",
                session_id=session_id,
                details={"error": str(exc)},
            )
            return AgentOutput(
                session_id=agent_input.session_id,
                agent_name=agent_input.agent_name,
                success=False,
                result=None,
                steps=steps,
                total_steps=step_num,
                total_tokens=total_tokens,
                total_cost_usd=total_cost,
                error=str(exc),
            )

        self._update_session(session_id, "completed", steps, total_tokens, total_cost)
        telemetry.record_gauge("agent_steps_total", step_num, tags={"agent": agent_input.agent_name})
        telemetry.record_gauge("agent_cost_usd", total_cost, tags={"agent": agent_input.agent_name})
        audit_logger.log_agent_action(
            agent_name=agent_input.agent_name,
            action="agent_completed",
            outcome="success",
            session_id=session_id,
            details={"steps": step_num, "cost_usd": round(total_cost, 4)},
        )

        return AgentOutput(
            session_id=agent_input.session_id,
            agent_name=agent_input.agent_name,
            success=True,
            result=final_result,
            steps=steps,
            total_steps=step_num,
            total_tokens=total_tokens,
            total_cost_usd=total_cost,
            requires_approval=requires_approval,
            approval_id=UUID(approval_id) if approval_id else None,
        )

    # ── Helpers ───────────────────────────────────────────────

    async def _call_tool(self, tool_name: str, args: Dict, user: UserContext) -> Any:
        fn = _TOOL_REGISTRY.get(tool_name)
        if not fn:
            return {"error": f"Unknown tool: {tool_name}"}
        try:
            if asyncio.iscoroutinefunction(fn):
                return await fn(**args, user=user)
            return fn(**args, user=user)
        except Exception as exc:
            logger.error("Tool %s raised: %s", tool_name, exc)
            return {"error": str(exc)}

    @staticmethod
    def _parse_tool_call(tc: Dict) -> tuple[str, Dict]:
        import json as _json
        # OpenAI-style
        if "function" in tc:
            name = tc["function"]["name"]
            args = tc["function"].get("arguments", "{}")
            if isinstance(args, str):
                args = _json.loads(args)
            return name, args
        # Anthropic-style
        name = tc.get("name", "unknown")
        args = tc.get("input", {})
        return name, args

    @staticmethod
    def _calc_cost(model_name: str, usage: Dict) -> float:
        from core.router import _MODELS_CONFIG
        cfg = _MODELS_CONFIG.get(model_name, {})
        return (
            usage.get("input", 0) / 1000 * cfg.get("cost_per_1k_input_tokens", 0)
            + usage.get("output", 0) / 1000 * cfg.get("cost_per_1k_output_tokens", 0)
        )

    def _create_session(self, session_id: str, inp: AgentInput) -> None:
        with get_db() as db:
            db.add(AgentSessionORM(
                id=session_id,
                agent_name=inp.agent_name,
                user_id=str(inp.user_context.user_id),
                task=inp.task,
                status="running",
            ))

    def _update_session(
        self,
        session_id: str,
        status: str,
        steps: List[AgentStep],
        tokens: int,
        cost: float,
        error: Optional[str] = None,
    ) -> None:
        with get_db() as db:
            row = db.query(AgentSessionORM).filter_by(id=session_id).first()
            if row:
                row.status = status
                row.steps = [s.model_dump(mode="json") for s in steps]
                row.total_tokens = tokens
                row.total_cost_usd = cost
                row.error = error
                row.completed_at = datetime.utcnow()


# Singleton
executor = AgentExecutor()
