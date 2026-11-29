"""
loan_management – Self-contained, fully-AI Loan Management System.

A standard-library-only core so the system runs with a single command and no
network access. Optional integrations (LLM providers, SMTP, webhooks, external
credit-bureau / core-banking APIs) activate automatically when credentials are
supplied in ``credentials.env``; otherwise a transparent built-in AI engine is
used.

Public façade: :class:`loan_management.service.LoanManagementSystem`.
"""

from __future__ import annotations

__all__ = [
    "APP_NAME",
    "APP_VERSION",
    "LoanManagementSystem",
    "Credentials",
    "load_credentials",
    "get_engine",
]

APP_NAME = "Loan Management Fully AI System"
APP_VERSION = "1.0.0"

# Lazy re-exports to keep import time low and avoid import cycles.
def __getattr__(name: str):  # noqa: D401 - module __getattr__
    if name == "LoanManagementSystem":
        from .service import LoanManagementSystem

        return LoanManagementSystem
    if name == "Credentials":
        from .credentials import Credentials

        return Credentials
    if name == "load_credentials":
        from .credentials import load_credentials

        return load_credentials
    if name == "get_engine":
        from .ai.engine import get_engine

        return get_engine
    raise AttributeError(name)
