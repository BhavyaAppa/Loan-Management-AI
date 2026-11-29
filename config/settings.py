"""
settings.py – Environment variables & global runtime flags
Loan Management System – Agentic AI
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings

# Load .env from project root
load_dotenv(Path(__file__).resolve().parents[1] / ".env")


class Settings(BaseSettings):
    # ── App Meta ────────────────────────────────────────────────
    APP_NAME: str = "Loan Management System AI"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    ENVIRONMENT: str = Field("development", env="ENVIRONMENT")  # development | staging | production

    # ── API Server ───────────────────────────────────────────────
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    API_PREFIX: str = "/api/v1"
    SECRET_KEY: str = Field(..., env="SECRET_KEY")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # ── Database ─────────────────────────────────────────────────
    DATABASE_URL: str = Field("sqlite:///./loan_mgmt.db", env="DATABASE_URL")
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20

    # ── LLM / Model ──────────────────────────────────────────────
    OPENAI_API_KEY: str = Field("", env="OPENAI_API_KEY")
    ANTHROPIC_API_KEY: str = Field("", env="ANTHROPIC_API_KEY")
    GOOGLE_API_KEY: str = Field("", env="GOOGLE_API_KEY")
    DEFAULT_MODEL: str = Field("gpt-4o", env="DEFAULT_MODEL")
    MAX_TOKENS: int = 4096
    TEMPERATURE: float = 0.2

    # ── Agent Runtime ─────────────────────────────────────────────
    AGENT_MAX_STEPS: int = 25
    AGENT_TIMEOUT_SECONDS: int = 120
    ENABLE_HUMAN_IN_THE_LOOP: bool = True
    APPROVAL_TIMEOUT_SECONDS: int = 300

    # ── Memory / Vector Store ─────────────────────────────────────
    VECTOR_STORE: str = Field("chroma", env="VECTOR_STORE")          # chroma | pinecone | weaviate
    CHROMA_PERSIST_DIR: str = "./data/chroma"
    PINECONE_API_KEY: str = Field("", env="PINECONE_API_KEY")
    PINECONE_INDEX: str = Field("loan-rag", env="PINECONE_INDEX")

    # ── Observability ─────────────────────────────────────────────
    LANGSMITH_API_KEY: str = Field("", env="LANGSMITH_API_KEY")
    LANGSMITH_PROJECT: str = "loan-mgmt-ai"
    ENABLE_TELEMETRY: bool = True
    LOG_LEVEL: str = "INFO"

    # ── Security / Guardrails ─────────────────────────────────────
    ENABLE_PII_REDACTION: bool = True
    MAX_LOAN_AMOUNT_AUTO_APPROVE: float = 50_000.0   # USD – above triggers HITL
    MONTHLY_BUDGET_USD: float = 500.0                 # LLM spend cap
    ALERT_BUDGET_THRESHOLD: float = 0.80              # 80 % → alert

    # ── Scheduler ─────────────────────────────────────────────────
    SCHEDULER_TIMEZONE: str = "UTC"
    ENABLE_SCHEDULER: bool = True

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


@lru_cache
def get_settings() -> Settings:
    """Return cached singleton Settings object."""
    return Settings()


settings = get_settings()
