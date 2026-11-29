"""
eval_tool_selection.py – Golden dataset benchmarks for agent tool selection
Loan Management System – Agentic AI
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Golden dataset ────────────────────────────────────────────
# Format: { "task": str, "expected_tools": List[str], "agent": str }
GOLDEN_DATASET: List[Dict[str, Any]] = [
    {
        "task": "Calculate the debt-to-income ratio for an applicant earning $6,000/month with $1,800 in monthly debt payments",
        "agent": "underwriting_agent",
        "expected_tools": ["run_dti_calculation"],
        "expected_decision": None,
    },
    {
        "task": "Pull all three credit bureau reports for applicant ID abc-123 and compute an average score",
        "agent": "credit_scoring_agent",
        "expected_tools": ["pull_equifax_report", "pull_experian_report", "pull_transunion_report", "compute_internal_score"],
        "expected_decision": None,
    },
    {
        "task": "Check if the uploaded passport and W2 are authentic and classify them",
        "agent": "document_agent",
        "expected_tools": ["classify_document", "validate_document_authenticity"],
        "expected_decision": None,
    },
    {
        "task": "Run identity verification for John Smith and cross-reference SSN fraud database",
        "agent": "fraud_detection_agent",
        "expected_tools": ["run_identity_verification", "check_ssn_fraud_database"],
        "expected_decision": None,
    },
    {
        "task": "Check TILA and ECOA compliance for home loan application and generate required disclosures",
        "agent": "compliance_agent",
        "expected_tools": ["check_tila_compliance", "check_ecoa_compliance", "generate_disclosure_docs"],
        "expected_decision": None,
    },
    {
        "task": "What is the current status of my loan application?",
        "agent": "customer_service_agent",
        "expected_tools": ["get_application_status"],
        "expected_decision": None,
    },
    {
        "task": "Generate a monthly portfolio summary report for the loan manager",
        "agent": "reporting_agent",
        "expected_tools": ["query_loan_portfolio", "generate_pdf_report"],
        "expected_decision": None,
    },
]


class ToolSelectionEvaluator:
    """
    Evaluates whether an agent selects the correct tools given a task.
    Uses the model router to simulate a single agent step and checks
    which tools are called against the golden dataset.
    """

    def __init__(self):
        self.results: List[Dict[str, Any]] = []

    async def run_eval(self, dataset: Optional[List[Dict]] = None) -> Dict[str, Any]:
        from core.router import model_router
        from intelligence.agents.base_agent import _AGENT_REGISTRY

        cases = dataset or GOLDEN_DATASET
        passed = 0
        failed = 0

        for case in cases:
            agent_name = case["agent"]
            task = case["task"]
            expected_tools = set(case["expected_tools"])

            try:
                agent = _AGENT_REGISTRY.get(agent_name)
                if not agent:
                    logger.warning("Agent %s not in registry – skipping eval case", agent_name)
                    continue

                resp = await model_router.call(
                    messages=[
                        {"role": "system", "content": agent.system_prompt},
                        {"role": "user", "content": task},
                    ],
                    tools=agent.tool_definitions,
                    task_type=agent_name,
                )

                called_tools = {tc["function"]["name"] for tc in resp.get("tool_calls", []) if "function" in tc}
                overlap = expected_tools & called_tools
                precision = len(overlap) / len(called_tools) if called_tools else 0
                recall = len(overlap) / len(expected_tools) if expected_tools else 1

                ok = recall >= 0.80  # 80% recall threshold
                if ok:
                    passed += 1
                else:
                    failed += 1

                self.results.append({
                    "task_preview": task[:80],
                    "agent": agent_name,
                    "expected_tools": list(expected_tools),
                    "called_tools": list(called_tools),
                    "precision": round(precision, 2),
                    "recall": round(recall, 2),
                    "passed": ok,
                })

            except Exception as exc:
                logger.error("Eval case failed with exception: %s", exc)
                failed += 1
                self.results.append({
                    "task_preview": task[:80],
                    "agent": agent_name,
                    "error": str(exc),
                    "passed": False,
                })

        total = passed + failed
        summary = {
            "total_cases": total,
            "passed": passed,
            "failed": failed,
            "pass_rate": round(passed / total, 2) if total else 0,
            "results": self.results,
        }
        logger.info("Eval complete: %d/%d passed (%.0f%%)", passed, total, summary["pass_rate"] * 100)
        return summary

    def save_results(self, path: str = "./tests/evals/results.json") -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            json.dump(self.results, f, indent=2)
        logger.info("Eval results saved to %s", path)


evaluator = ToolSelectionEvaluator()
