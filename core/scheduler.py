"""
scheduler.py – Cron & background event/task triggers
Loan Management System – Agentic AI
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from config.settings import settings
from core.telemetry import telemetry

logger = logging.getLogger(__name__)


class LoanScheduler:
    """
    Wraps APScheduler for cron & interval job management.
    All scheduled tasks are logged via telemetry and can be
    paused/resumed without restarting the application.
    """

    def __init__(self):
        self._scheduler = AsyncIOScheduler(timezone=settings.SCHEDULER_TIMEZONE)
        self._jobs: Dict[str, Any] = {}

    def start(self) -> None:
        if not settings.ENABLE_SCHEDULER:
            logger.info("Scheduler disabled via ENABLE_SCHEDULER=False")
            return
        self._register_default_jobs()
        self._scheduler.start()
        logger.info("Scheduler started with %d jobs", len(self._jobs))

    def shutdown(self) -> None:
        self._scheduler.shutdown(wait=False)
        logger.info("Scheduler shut down")

    # ── Job registration ──────────────────────────────────────

    def add_cron_job(
        self,
        job_id: str,
        fn: Callable,
        cron_expr: str,                 # e.g. "0 9 * * 1-5"
        kwargs: Optional[Dict] = None,
        description: str = "",
    ) -> None:
        trigger = CronTrigger.from_crontab(cron_expr, timezone=settings.SCHEDULER_TIMEZONE)
        job = self._scheduler.add_job(
            self._wrap(job_id, fn),
            trigger=trigger,
            id=job_id,
            kwargs=kwargs or {},
            replace_existing=True,
        )
        self._jobs[job_id] = {"job": job, "description": description, "type": "cron", "expr": cron_expr}
        logger.info("Registered cron job '%s' (%s): %s", job_id, cron_expr, description)

    def add_interval_job(
        self,
        job_id: str,
        fn: Callable,
        seconds: int,
        kwargs: Optional[Dict] = None,
        description: str = "",
    ) -> None:
        trigger = IntervalTrigger(seconds=seconds)
        job = self._scheduler.add_job(
            self._wrap(job_id, fn),
            trigger=trigger,
            id=job_id,
            kwargs=kwargs or {},
            replace_existing=True,
        )
        self._jobs[job_id] = {"job": job, "description": description, "type": "interval", "seconds": seconds}
        logger.info("Registered interval job '%s' every %ds: %s", job_id, seconds, description)

    def remove_job(self, job_id: str) -> None:
        if job_id in self._jobs:
            self._scheduler.remove_job(job_id)
            del self._jobs[job_id]
            logger.info("Removed job: %s", job_id)

    def list_jobs(self) -> List[Dict[str, Any]]:
        result = []
        for jid, meta in self._jobs.items():
            job = meta["job"]
            result.append({
                "job_id": jid,
                "description": meta["description"],
                "type": meta["type"],
                "next_run": job.next_run_time.isoformat() if job.next_run_time else None,
            })
        return result

    # ── Default scheduled tasks ───────────────────────────────

    def _register_default_jobs(self) -> None:
        self.add_cron_job(
            job_id="daily_portfolio_report",
            fn=self._run_portfolio_report,
            cron_expr="0 7 * * 1-5",          # 7 AM Mon-Fri UTC
            description="Generate daily loan portfolio summary report",
        )
        self.add_cron_job(
            job_id="stale_application_alert",
            fn=self._check_stale_applications,
            cron_expr="0 9 * * *",             # 9 AM daily
            description="Alert loan officers about applications stale > 3 days",
        )
        self.add_cron_job(
            job_id="rate_refresh",
            fn=self._refresh_interest_rates,
            cron_expr="0 6 * * *",             # 6 AM daily
            description="Fetch latest market interest rates from external feed",
        )
        self.add_interval_job(
            job_id="budget_monitor",
            fn=self._monitor_llm_budget,
            seconds=3600,                       # every hour
            description="Check LLM spend against monthly budget cap",
        )
        self.add_interval_job(
            job_id="approval_expiry_sweep",
            fn=self._expire_timed_out_approvals,
            seconds=300,                        # every 5 minutes
            description="Expire approval requests past their deadline",
        )

    # ── Task implementations ──────────────────────────────────

    async def _run_portfolio_report(self) -> None:
        logger.info("[SCHEDULER] Generating daily portfolio report")
        telemetry.increment("scheduled_jobs_run_total", tags={"job": "daily_portfolio_report"})
        # TODO: invoke reporting_agent to generate and email the report

    async def _check_stale_applications(self) -> None:
        from datetime import timedelta
        from core.database import LoanApplicationORM, get_db
        cutoff = datetime.utcnow() - timedelta(days=3)
        with get_db() as db:
            stale = (
                db.query(LoanApplicationORM)
                .filter(LoanApplicationORM.last_updated < cutoff)
                .filter(LoanApplicationORM.status.in_(["submitted", "document_review"]))
                .count()
            )
        if stale:
            logger.warning("[SCHEDULER] %d stale applications found (>3 days)", stale)
            telemetry.record_gauge("stale_applications_total", stale)
        # TODO: send notification to loan officers

    async def _refresh_interest_rates(self) -> None:
        logger.info("[SCHEDULER] Refreshing interest rate feed")
        telemetry.increment("scheduled_jobs_run_total", tags={"job": "rate_refresh"})
        # TODO: call integrations/external_clients.py → MarketDataClient

    async def _monitor_llm_budget(self) -> None:
        from governance.guardrails import guardrails
        snapshot = telemetry.snapshot()
        spend_key = next((k for k in snapshot["gauges"] if "llm_spend_usd" in k), None)
        if spend_key:
            spend = snapshot["gauges"][spend_key]
            guardrails.validate_budget(spend)

    async def _expire_timed_out_approvals(self) -> None:
        from core.database import ApprovalRequestORM, get_db
        now = datetime.utcnow()
        with get_db() as db:
            expired = (
                db.query(ApprovalRequestORM)
                .filter_by(status="pending")
                .filter(ApprovalRequestORM.expires_at < now)
                .all()
            )
            for row in expired:
                row.status = "timed_out"
        if expired:
            logger.info("[SCHEDULER] Expired %d timed-out approvals", len(expired))

    # ── Wrapper for telemetry ─────────────────────────────────

    def _wrap(self, job_id: str, fn: Callable) -> Callable:
        import asyncio as _asyncio

        async def _inner(**kwargs):
            start = __import__("time").perf_counter()
            try:
                result = fn(**kwargs)
                if _asyncio.iscoroutine(result):
                    await result
                telemetry.increment("scheduled_jobs_success_total", tags={"job": job_id})
            except Exception as exc:
                logger.error("[SCHEDULER] Job '%s' failed: %s", job_id, exc)
                telemetry.increment("scheduled_jobs_failure_total", tags={"job": job_id})
            finally:
                elapsed = __import__("time").perf_counter() - start
                telemetry.record_latency("scheduled_job_duration_seconds", elapsed, tags={"job": job_id})

        return _inner


# Singleton
loan_scheduler = LoanScheduler()
