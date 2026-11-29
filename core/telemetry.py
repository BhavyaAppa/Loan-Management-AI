"""
telemetry.py – Structured logs, latency & token/cost observability
Loan Management System – Agentic AI
"""

from __future__ import annotations

import logging
import logging.config
import time
from contextlib import contextmanager
from typing import Any, Dict, Generator, Optional

from config.settings import settings

# ── Logging setup ─────────────────────────────────────────────
LOG_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {
            "()": "pythonjsonlogger.jsonlogger.JsonFormatter",
            "format": "%(asctime)s %(name)s %(levelname)s %(message)s",
        },
        "plain": {
            "format": "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "plain",
            "stream": "ext://sys.stdout",
        },
        "file": {
            "class": "logging.handlers.RotatingFileHandler",
            "formatter": "json",
            "filename": "./data/logs/app.log",
            "maxBytes": 10 * 1024 * 1024,  # 10 MB
            "backupCount": 5,
        },
    },
    "root": {
        "level": settings.LOG_LEVEL,
        "handlers": ["console", "file"],
    },
}

import os
os.makedirs("./data/logs", exist_ok=True)

try:
    logging.config.dictConfig(LOG_CONFIG)
except Exception:
    logging.basicConfig(level=settings.LOG_LEVEL)

logger = logging.getLogger(__name__)


class TelemetryClient:
    """
    Lightweight in-process metrics collector.
    In production, replace the _emit* methods with calls to
    Prometheus, Datadog, or OpenTelemetry exporters.
    """

    def __init__(self):
        self._counters: Dict[str, float] = {}
        self._gauges: Dict[str, float] = {}

    # ── Counter ───────────────────────────────────────────────

    def increment(self, metric: str, value: float = 1.0, tags: Optional[Dict[str, str]] = None) -> None:
        key = self._key(metric, tags)
        self._counters[key] = self._counters.get(key, 0) + value
        logger.debug("METRIC counter %s += %s", key, value)
        self._emit_counter(metric, value, tags or {})

    # ── Gauge ─────────────────────────────────────────────────

    def record_gauge(self, metric: str, value: float, tags: Optional[Dict[str, str]] = None) -> None:
        key = self._key(metric, tags)
        self._gauges[key] = value
        logger.debug("METRIC gauge %s = %s", key, value)
        self._emit_gauge(metric, value, tags or {})

    # ── Latency ───────────────────────────────────────────────

    def record_latency(self, metric: str, seconds: float, tags: Optional[Dict[str, str]] = None) -> None:
        self.record_gauge(metric, seconds, tags)
        logger.info("METRIC latency %s = %.3fs tags=%s", metric, seconds, tags or {})

    @contextmanager
    def timer(self, metric: str, tags: Optional[Dict[str, str]] = None) -> Generator[None, None, None]:
        start = time.perf_counter()
        try:
            yield
        finally:
            elapsed = time.perf_counter() - start
            self.record_latency(metric, elapsed, tags)

    # ── Snapshot ──────────────────────────────────────────────

    def snapshot(self) -> Dict[str, Any]:
        return {
            "counters": dict(self._counters),
            "gauges": dict(self._gauges),
        }

    # ── LangSmith trace (optional) ────────────────────────────

    def start_langsmith_trace(self, run_name: str, inputs: Dict) -> Optional[Any]:
        if not settings.LANGSMITH_API_KEY or not settings.ENABLE_TELEMETRY:
            return None
        try:
            from langsmith import Client
            client = Client(api_key=settings.LANGSMITH_API_KEY)
            return client.create_run(
                name=run_name,
                run_type="chain",
                inputs=inputs,
                project_name=settings.LANGSMITH_PROJECT,
            )
        except Exception as exc:
            logger.warning("LangSmith trace failed: %s", exc)
            return None

    # ── Private emission (override in production) ─────────────

    def _emit_counter(self, metric: str, value: float, tags: Dict[str, str]) -> None:
        # TODO: prometheus_client.Counter(metric, tags).inc(value)
        pass

    def _emit_gauge(self, metric: str, value: float, tags: Dict[str, str]) -> None:
        # TODO: prometheus_client.Gauge(metric, tags).set(value)
        pass

    @staticmethod
    def _key(metric: str, tags: Optional[Dict[str, str]]) -> str:
        if not tags:
            return metric
        tag_str = ",".join(f"{k}={v}" for k, v in sorted(tags.items()))
        return f"{metric}[{tag_str}]"


# Singleton
telemetry = TelemetryClient()
