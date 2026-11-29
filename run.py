"""
run.py – Single entry point (CLI, API server, or scheduler)
Loan Management System – Agentic AI
"""

from __future__ import annotations

import argparse
import logging
import sys

logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Loan Management System AI – Entry Point",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Modes:
  api        Start the FastAPI REST server (default)
  scheduler  Run background scheduled tasks only
  cli        Interactive CLI for ad-hoc agent invocations
  eval       Run agent evaluation benchmarks
  migrate    Run database migrations (init tables)
        """,
    )
    parser.add_argument(
        "--mode",
        choices=["api", "scheduler", "cli", "eval", "migrate", "loan"],
        default="api",
        help="Run mode (default: api). 'loan' starts the self-contained Loan Management Fully AI System.",
    )
    parser.add_argument("--host", default="0.0.0.0", help="API server host")
    parser.add_argument("--port", type=int, default=8000, help="API server port")
    parser.add_argument("--reload", action="store_true", help="Enable hot reload (dev only)")
    parser.add_argument("--log-level", default="INFO", help="Logging level")
    args, _unknown = parser.parse_known_args()
    return args


def run_api(host: str, port: int, reload: bool) -> None:
    import uvicorn
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware

    from config.settings import settings
    from core.api import router
    from core.database import init_db
    from core.scheduler import loan_scheduler

    # Initialise DB
    init_db()

    # Build FastAPI app
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="AI-powered Loan Management System with multi-agent orchestration",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.DEBUG else ["http://localhost:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)

    # Register startup/shutdown hooks
    @app.on_event("startup")
    async def startup():
        loan_scheduler.start()
        logger.info("%s v%s started", settings.APP_NAME, settings.APP_VERSION)

    @app.on_event("shutdown")
    async def shutdown():
        loan_scheduler.shutdown()

    uvicorn.run(
        app,
        host=host,
        port=port,
        reload=reload,
        log_level="debug" if settings.DEBUG else "info",
    )


def run_scheduler() -> None:
    import asyncio
    import signal
    from core.scheduler import loan_scheduler

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loan_scheduler.start()

    logger.info("Scheduler running. Press Ctrl+C to stop.")
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, lambda: loan_scheduler.shutdown())

    try:
        loop.run_forever()
    finally:
        loop.close()


def run_cli() -> None:
    import asyncio
    from core.database import init_db
    from intelligence.agents.base_agent import _AGENT_REGISTRY

    init_db()

    print("\n🏦 Loan Management System AI – Interactive CLI")
    print("=" * 50)
    print(f"Available agents: {', '.join(_AGENT_REGISTRY.keys())}\n")

    while True:
        try:
            agent_name = input("Agent name (or 'quit'): ").strip()
            if agent_name.lower() in ("quit", "exit", "q"):
                break
            task = input("Task: ").strip()
            if not task:
                continue

            from core.schemas import UserContext, UserRole
            from uuid import uuid4
            user = UserContext(
                user_id=uuid4(),
                email="cli@loanmgmt.local",
                role=UserRole.ADMIN,
                full_name="CLI User",
            )

            from core.executor import executor
            from core.schemas import AgentInput
            agent_input = AgentInput(agent_name=agent_name, task=task, user_context=user)

            agent = _AGENT_REGISTRY.get(agent_name)
            if not agent:
                print(f"❌ Unknown agent: {agent_name}")
                continue

            print(f"\n⚙️  Running {agent_name}...\n")
            output = asyncio.run(executor.run(agent_input, agent.tool_definitions, agent.system_prompt))

            print(f"✅ Completed in {output.total_steps} steps | ${output.total_cost_usd:.4f}")
            print(f"Result:\n{output.result}\n")

        except KeyboardInterrupt:
            break
        except Exception as exc:
            print(f"❌ Error: {exc}")

    print("Bye! 👋")


def run_eval() -> None:
    import asyncio
    from tests.evals.eval_tool_selection import evaluator

    print("🔬 Running agent evaluation benchmarks...")
    result = asyncio.run(evaluator.run_eval())
    evaluator.save_results()
    print(f"\n✅ Results: {result['passed']}/{result['total_cases']} passed ({result['pass_rate']:.0%})")
    if result["pass_rate"] < 0.70:
        print("⚠️  Pass rate below 70% threshold!")
        sys.exit(1)


def run_migrate() -> None:
    from core.database import init_db
    print("🗄️  Initialising database tables...")
    init_db()
    print("✅ Database initialised successfully.")


def run_loan() -> None:
    """Start the self-contained Loan Management Fully AI System (stdlib-only)."""
    from loan_management.cli import main as loan_main
    raw = list(sys.argv[1:])
    rest: list[str] = []
    i = 0
    while i < len(raw):
        a = raw[i]
        if a == "--mode":
            i += 2
            continue
        if a.startswith("--mode="):
            i += 1
            continue
        if a in ("--log-level",):
            i += 2
            continue
        if a.startswith("--log-level=") or a == "--reload":
            i += 1
            continue
        rest.append(a)
        i += 1
    raise SystemExit(loan_main(rest or ["serve"]))


def main(argv=None) -> None:
    args = parse_args()  # reads sys.argv; unknown extras forwarded for `loan`
    logging.basicConfig(level=args.log_level.upper())

    dispatch = {
        "api": lambda: run_api(args.host, args.port, args.reload),
        "scheduler": run_scheduler,
        "cli": run_cli,
        "eval": run_eval,
        "migrate": run_migrate,
        "loan": run_loan,
    }
    dispatch[args.mode]()


if __name__ == "__main__":
    main()
