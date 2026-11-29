"""
underwriting_agent.py – Credit risk evaluation and loan decision agent
Loan Management System – Agentic AI
"""

from __future__ import annotations

from typing import Any, Dict, List

from intelligence.agents.base_agent import BaseAgent


class UnderwritingAgent(BaseAgent):
    """Evaluates loan eligibility based on financial profile and risk models."""

    name = "underwriting_agent"

    @property
    def tool_definitions(self) -> List[Dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": "get_applicant_financials",
                    "description": "Retrieve full financial profile for an applicant.",
                    "parameters": {
                        "type": "object",
                        "properties": {"applicant_id": {"type": "string"}},
                        "required": ["applicant_id"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "run_dti_calculation",
                    "description": "Calculate Debt-to-Income ratio. Returns DTI as decimal (e.g. 0.35 = 35%).",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "monthly_gross_income": {"type": "number"},
                            "total_monthly_debt_payments": {"type": "number"},
                        },
                        "required": ["monthly_gross_income", "total_monthly_debt_payments"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "run_ltv_calculation",
                    "description": "Calculate Loan-to-Value ratio for secured loans.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "loan_amount": {"type": "number"},
                            "property_value": {"type": "number"},
                        },
                        "required": ["loan_amount", "property_value"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "calculate_risk_score",
                    "description": "Compute internal risk score (0–100) from financial and credit data.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "credit_score": {"type": "integer"},
                            "dti_ratio": {"type": "number"},
                            "ltv_ratio": {"type": "number"},
                            "employment_years": {"type": "number"},
                            "loan_type": {"type": "string"},
                        },
                        "required": ["credit_score", "dti_ratio"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "generate_underwriting_report",
                    "description": "Produce a structured underwriting decision report.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "application_id": {"type": "string"},
                            "decision": {"type": "string", "enum": ["approve", "conditionally_approve", "reject"]},
                            "conditions": {"type": "array", "items": {"type": "string"}},
                            "rationale": {"type": "string"},
                        },
                        "required": ["application_id", "decision", "rationale"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_property_valuation",
                    "description": "Retrieve third-party property appraisal value.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "property_address": {"type": "string"},
                            "appraisal_report_id": {"type": "string"},
                        },
                        "required": ["property_address"],
                    },
                },
            },
        ]
