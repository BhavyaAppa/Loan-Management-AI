"""
loan_orchestrator.py – Top-level multi-agent orchestrator for loan processing
Loan Management System – Agentic AI
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from intelligence.agents.base_agent import BaseAgent

logger = logging.getLogger(__name__)


class LoanOrchestratorAgent(BaseAgent):
    """
    Orchestrates the end-to-end loan lifecycle by delegating to
    specialist agents: document → credit → underwriting → compliance → decision.
    """

    name = "loan_orchestrator"

    @property
    def tool_definitions(self) -> List[Dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": "delegate_to_agent",
                    "description": "Hand off a subtask to a specialist agent and return its result.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "agent_name": {
                                "type": "string",
                                "enum": [
                                    "document_agent",
                                    "credit_scoring_agent",
                                    "underwriting_agent",
                                    "fraud_detection_agent",
                                    "compliance_agent",
                                    "customer_service_agent",
                                    "reporting_agent",
                                ],
                                "description": "Name of the target agent.",
                            },
                            "task": {
                                "type": "string",
                                "description": "Detailed task description for the target agent.",
                            },
                            "context": {
                                "type": "object",
                                "description": "Relevant data to pass to the target agent.",
                            },
                        },
                        "required": ["agent_name", "task"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_loan_application",
                    "description": "Retrieve a loan application by application_id.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "application_id": {"type": "string", "description": "UUID of the application."},
                        },
                        "required": ["application_id"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "update_application_status",
                    "description": "Update the status of a loan application.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "application_id": {"type": "string"},
                            "new_status": {
                                "type": "string",
                                "enum": [
                                    "submitted", "document_review", "credit_check",
                                    "underwriting", "approved", "conditionally_approved",
                                    "rejected", "disbursed",
                                ],
                            },
                            "notes": {"type": "string"},
                        },
                        "required": ["application_id", "new_status"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "send_notification",
                    "description": "Send an email or in-app notification to the borrower or officer.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "recipient_id": {"type": "string"},
                            "subject": {"type": "string"},
                            "message": {"type": "string"},
                            "channel": {"type": "string", "enum": ["email", "sms", "in_app"]},
                        },
                        "required": ["recipient_id", "subject", "message"],
                    },
                },
            },
        ]
