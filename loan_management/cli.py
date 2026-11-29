"""
cli.py – Single-command CLI for the Loan Management Fully AI System.

Run `python run_loan_ai.py --help`. No-args defaults to starting the API server.
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import APP_NAME, APP_VERSION
from ._util import utcnow_iso
from .credentials import Credentials, ensure_credentials_file, load_credentials
from .policy import write_default_policy
from .service import LoanManagementSystem

# ── project root ─────────────────────────────────────────────────────────────
def _project_root(args) -> Path:
    return Path(getattr(args, "root", None) or ".").resolve()

def _system(args) -> LoanManagementSystem:
    root = _project_root(args)
    creds = load_credentials(root, getattr(args, "credentials_file", None))
    return LoanManagementSystem(project_root=root, credentials=creds)

def _print_json(data: Any) -> None:
    print(json.dumps(data, indent=2, default=str))

# ── commands ─────────────────────────────────────────────────────────────────
def cmd_init(args) -> int:
    root = _project_root(args)
    root.mkdir(parents=True, exist_ok=True)
    (root / "data").mkdir(exist_ok=True)
    creds_path = ensure_credentials_file(root)
    # policy
    policy_path = root / "config" / "policy.json"
    if not policy_path.exists():
        write_default_policy(policy_path)
    # init db
    with _system(args) as sysm:
        pass
    print(f"✅ Initialised {APP_NAME}")
    print(f"   project root : {root}")
    print(f"   credentials  : {creds_path}  (edit me; template: {root/'credentials.example.env'})")
    print(f"   policy       : {policy_path}")
    print(f"   database     : {root/'data'/'loan_management.db'}")
    print(f"   Run the system: python run_loan_ai.py   (or .\\run.bat)")
    return 0

def cmd_serve(args) -> int:
    from .api import serve
    with _system(args) as sysm:
        host = args.host or sysm.credentials.get("LOAN_AI_HOST", "0.0.0.0")
        port = args.port or sysm.credentials.get_int("LOAN_AI_PORT", 8000)
        token = sysm.credentials.secret("LOAN_AI_API_TOKEN")
        serve(sysm, host=host, port=port, api_token=token)
    return 0

def cmd_apply(args) -> int:
    if args.json:
        data = json.loads(Path(args.json).read_text(encoding="utf-8"))
    elif args.demo:
        data = _demo_application()
    else:
        data = {
            "applicant": {
                "first_name": args.first_name or "", "last_name": args.last_name or "",
                "email": args.email, "phone": args.phone, "ssn_last4": args.ssn_last4,
                "employment_status": args.employment_status, "employer_name": args.employer,
                "job_title": args.job_title, "employment_years": args.employment_years,
            },
            "loan_type": args.loan_type, "requested_amount": args.amount, "loan_term_months": args.term,
            "purpose": args.purpose or "", "monthly_gross_income": args.income,
            "existing_monthly_debt": args.debt, "monthly_expenses": args.expenses,
            "assets": args.assets, "liabilities": args.liabilities, "credit_score": args.credit_score,
            "collateral_value": args.collateral_value, "collateral_description": args.collateral_description,
        }
    with _system(args) as sysm:
        app = sysm.apply(data, actor="cli")
        _print_json({"id": app["id"], "applicant_id": app["applicant_id"], "status": app["status"],
                     "requested_amount": app["requested_amount"], "loan_type": app["loan_type"]})
    return 0

def cmd_applications(args) -> int:
    with _system(args) as sysm:
        apps = sysm.list_applications(status=args.status)
        _print_json([_app_brief(a) for a in apps])
    return 0

def cmd_show(args) -> int:
    with _system(args) as sysm:
        app = sysm.get_application(args.application_id)
        _print_json(app or {"error": "not found"})
    return 0

def cmd_add_document(args) -> int:
    with _system(args) as sysm:
        doc = sysm.add_document(args.application_id, Path(args.path).name, source_path=args.path,
                                mime_type=args.mime_type, declared_type=args.type, actor="cli")
        _print_json(doc)
    return 0

def cmd_documents(args) -> int:
    with _system(args) as sysm:
        _print_json(sysm.list_documents(args.application_id))
    return 0

def cmd_process(args) -> int:
    with _system(args) as sysm:
        result = sysm.process_application(args.application_id, actor="cli-agent")
        _print_json(result)
    return 0

def cmd_decision(args) -> int:
    with _system(args) as sysm:
        app = sysm.get_application(args.application_id)
        decs = (app or {}).get("decisions") or []
        _print_json(decs[0] if decs else {"error": "no decision"})
    return 0

def _manual(args, status: str, action: str) -> int:
    with _system(args) as sysm:
        app = sysm.get_application(args.application_id)
        if not app:
            print("application not found", file=sys.stderr); return 1
        sysm.update_status(args.application_id, status, actor=args.actor or "human")
        from .audit import record
        record(sysm.db, action, actor=args.actor or "human", entity="application", entity_id=args.application_id,
               before={"status": app["status"]}, after={"status": status}, detail=args.note)
        print(f"✅ {args.application_id} -> {status}")
    return 0

def cmd_approve(args) -> int:
    return _manual(args, "approved", "manual_approve")

def cmd_decline(args) -> int:
    return _manual(args, "rejected", "manual_decline")

def cmd_originate(args) -> int:
    with _system(args) as sysm:
        result = sysm.originate(args.application_id, force=args.force, actor=args.actor or "cli-agent")
        _print_json(result)
    return 0

def cmd_loans(args) -> int:
    with _system(args) as sysm:
        _print_json(sysm.list_loans())
    return 0

def cmd_loan(args) -> int:
    with _system(args) as sysm:
        _print_json(sysm.loan(args.loan_id) or {"error": "not found"})
    return 0

def cmd_schedule(args) -> int:
    with _system(args) as sysm:
        loan = sysm.loan(args.loan_id)
        _print_json(loan["schedule"] if loan else {"error": "not found"})
    return 0

def cmd_payment(args) -> int:
    with _system(args) as sysm:
        _print_json(sysm.record_payment(args.loan_id, args.amount, paid_at=args.paid_at,
                    method=args.method, reference=args.reference, actor=args.actor or "cli"))
    return 0

def cmd_payoff(args) -> int:
    with _system(args) as sysm:
        _print_json(sysm.payoff(args.loan_id))
    return 0

def cmd_collections(args) -> int:
    with _system(args) as sysm:
        _print_json(sysm.run_collections(as_of=args.as_of))
    return 0

def cmd_agent(args) -> int:
    with _system(args) as sysm:
        if args.autonomous:
            sysm.policy["autonomous_mode"] = True
        _print_json(sysm.run_agent_cycle(actor="cli-agent", limit=args.limit))
    return 0

def cmd_chat(args) -> int:
    with _system(args) as sysm:
        if args.message:
            print(sysm.chat(args.message, application_id=args.application_id, loan_id=args.loan_id))
            return 0
        # interactive REPL
        print("🏦 AI Loan Assistant. Type 'quit' to exit.")
        history: List[Dict[str, str]] = []
        while True:
            try:
                msg = input("\nYou: ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if msg.lower() in ("quit", "exit", "q"):
                break
            if not msg:
                continue
            ans = sysm.chat(msg, application_id=args.application_id, loan_id=args.loan_id, history=history)
            print("\nAI:", ans)
            history.append({"role": "user", "content": msg}); history.append({"role": "assistant", "content": ans})
    return 0

def cmd_report(args) -> int:
    with _system(args) as sysm:
        if args.report_cmd == "summary":
            _print_json(sysm.report_summary())
        else:  # export
            rows = sysm.export(args.what)
            if args.format == "csv":
                from .reports import to_csv
                out = to_csv(rows)
                if args.out:
                    Path(args.out).write_text(out, encoding="utf-8"); print(f"wrote {args.out}")
                else:
                    print(out)
            else:
                out = json.dumps(rows, indent=2, default=str)
                if args.out:
                    Path(args.out).write_text(out, encoding="utf-8"); print(f"wrote {args.out}")
                else:
                    print(out)
    return 0

def cmd_credentials(args) -> int:
    root = _project_root(args)
    creds_path = ensure_credentials_file(root)
    creds = load_credentials(root, args.credentials_file)
    sub = args.cred_cmd
    if sub == "path":
        print(str(creds.credentials_file)); return 0
    if sub == "example":
        print(str(root / "credentials.example.env")); return 0
    if sub == "set":
        if not args.key or args.value is None:
            print("usage: credentials set KEY VALUE", file=sys.stderr); return 1
        creds.set(args.key, args.value, persist=True)
        print(f"✅ set {args.key} in {creds.credentials_file} (value hidden)"); return 0
    if sub == "unset":
        creds.unset(args.key, persist=True); print(f"✅ removed {args.key}"); return 0
    if sub == "check":
        _print_json({
            "credentials_file": str(creds.credentials_file),
            "example_file": str(root / "credentials.example.env"),
            "llm_provider": creds.llm_provider(),
            "llm_api_key_set": bool(creds.llm_api_key()),
            "llm_model": creds.get("LLM_MODEL"),
            "llm_base_url": creds.get("LLM_BASE_URL"),
            "smtp_configured": creds.is_set("SMTP_HOST"),
            "credit_bureau_configured": creds.is_set("CREDIT_BUREAU_API_URL"),
            "core_banking_configured": creds.is_set("CORE_BANKING_API_URL"),
            "note": "secrets are never printed; only presence is shown",
        })
        return 0
    # list (default)
    rows = creds.list(masked=not args.show_secrets)
    if args.only_set:
        rows = [r for r in rows if r["set"]]
    _print_json({"credentials_file": str(creds.credentials_file), "keys": rows})
    return 0

def cmd_demo(args) -> int:
    with _system(args) as sysm:
        print(f"🏦 {APP_NAME} – end-to-end demo\n")
        app = sysm.apply(_demo_application(), actor="demo")
        app_id = app["id"]
        print(f"1) Submitted application {app_id}")
        # add a document
        doc_path = sysm.data_dir / "outbox" / "_demo_w2.txt"
        doc_path.write_text("Form W-2 Wage and Tax Statement\nEmployee name: Jane Demo\n"
                            "Employer: Acme Corp\nWages, tips, other compensation: $72,000.00\n"
                            "Federal income tax withheld: $9,000.00\n", encoding="utf-8")
        sysm.add_document(app_id, "W-2-Jane-Demo.txt", source_path=str(doc_path), actor="demo")
        print("2) Added W-2 income document")
        result = sysm.process_application(app_id, actor="demo")
        d = result["decision"]
        print(f"3) AI underwriting -> {d['decision']}  score={d['score']}  PD={d['probability_of_default']:.3f}  "
              f"APR={d['apr']*100:.2f}%  fraud={result['fraud']['score']}")
        print(f"   explanation:\n   " + result["explanation"].replace("\n", "\n   "))
        originated = None
        if d["decision"] in ("approve", "conditionally_approve"):
            originated = sysm.originate(app_id, force=True, actor="demo")
            print(f"4) Originated loan {originated['loan_id']}  payment={originated['summary']['monthly_payment']:,.2f}  "
                  f"total_interest={originated['summary']['total_interest']:,.2f}")
            loan_id = originated["loan_id"]
            pay = sysm.record_payment(loan_id, originated["summary"]["monthly_payment"], actor="demo")
            print(f"5) Applied first payment {pay['amount']:,.2f} -> balance {pay['balance']:,.2f} ({pay['status']})")
            print(f"6) Collections scan: {len(sysm.run_collections())} delinquent")
        print("\n7) Portfolio summary:")
        _print_json(sysm.report_summary())
        print(f"\nEngine: {sysm.engine_name}   DB: {sysm.db.path}   Credentials: {sysm.credentials.credentials_file}")
    return 0

def cmd_mcp(args) -> int:
    """Run the plug-and-play MCP server (stdio default; --http shared team)."""
    from .mcp_server import serve
    with _system(args) as sysm:
        serve(sysm, http=args.http, host=args.host or "0.0.0.0", port=args.port or 8765,
              token=(sysm.credentials.secret("LOAN_AI_MCP_TOKEN") or sysm.credentials.secret("LOAN_AI_API_TOKEN")),
              actor=args.actor or "mcp-client")
    return 0

def cmd_own_ai(args) -> int:
    """This project's own AI status (no external LLM required)."""
    with _system(args) as sysm:
        model = getattr(sysm.engine, "model", None)
        _print_json({
            "project_ai": sysm.engine_name,
            "external_llm": sysm.credentials.llm_provider(),
            "no_external_llm_required": True,
            "own_credit_model_trained_on": (model.trained_on if model else 0),
            "own_credit_model_loaded": bool(model),
            "hard_policy_and_audit_always_apply": True,
        })
    return 0

def cmd_own_ai_train(args) -> int:
    """Self-train a pure-Python credit model on this project's own book."""
    from .ai.own_ai import OwnCreditModel, extract_features
    with _system(args) as sysm:
        rows = sysm.db.query("SELECT * FROM applications")
        loans = {l["application_id"]: l for l in sysm.db.query("SELECT * FROM loans")}
        samples = []
        for app in rows:
            loan = loans.get(app["id"])
            label = 1
            if loan and loan.get("status") == "delinquent":
                label = 0
            ctx = {"bureau_score": app.get("credit_score"), "fraud_score": app.get("fraud_score") or 0}
            samples.append((extract_features(app, ctx), label))
        model = OwnCreditModel.fit(samples)
        out = sysm.data_dir / "own_ai_model.json"
        model.save(out)
        print(f"✅ trained OwnCreditModel on {model.trained_on} samples -> {out} (transparent; policy/fraud still override)")
    return 0

def cmd_version(args) -> int:
    print(f"{APP_NAME} {APP_VERSION}")
    return 0

def cmd_scaffold(args) -> int:
    """Create an identical standalone project at <dest> for future use."""
    src_root = Path(__file__).resolve().parent.parent  # repo root
    dest = Path(args.dest).expanduser().resolve()
    if dest.exists() and any(dest.iterdir()) and not args.force:
        print(f"❌ destination not empty: {dest} (use --force)", file=sys.stderr); return 1
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "config").mkdir(exist_ok=True)
    (dest / "tests").mkdir(exist_ok=True)
    (dest / "data").mkdir(exist_ok=True)
    (dest / "deploy").mkdir(exist_ok=True)
    (dest / "api").mkdir(exist_ok=True)

    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "*.db*", "data")
    shutil.copytree(src_root / "loan_management", dest / "loan_management", ignore=ignore, dirs_exist_ok=True)
    for fname in ("run_loan_ai.py", "run.bat", "run.sh", "run_mcp_server.py", "run_mcp.bat", "run_mcp.sh", "run_own_ai.py",
                  "mcp.example.json", "mcp.http.example.json", "Dockerfile", "docker-compose.yml", ".dockerignore", "vercel.json"):
        src = src_root / fname
        if src.exists():
            shutil.copy2(src, dest / fname)
    # docs
    # README at root; project docs under docs/
    readme = src_root / "README.md"
    if readme.exists():
        shutil.copy2(readme, dest / "README.md")
    (dest / "docs").mkdir(exist_ok=True)
    for doc in ("LOAN_MANAGEMENT_AI.md", "MCP_SERVER.md", "OWN_AI.md", "VERCEL.md"):
        src = src_root / "docs" / doc
        if src.exists():
            shutil.copy2(src, dest / "docs" / doc)
    # deploy artifacts
    for d in ("ONE_COMMAND.md", "one-command.sh", "one-command.bat", "install.sh"):
        src = src_root / "deploy" / d
        if src.exists():
            shutil.copy2(src, dest / "deploy" / d)
    # Vercel serverless API
    src_api = src_root / "api"
    if src_api.exists():
        shutil.copytree(src_api, dest / "api", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"), dirs_exist_ok=True)
    # policy template
    src_policy = src_root / "config" / "policy.json"
    if src_policy.exists():
        shutil.copy2(src_policy, dest / "config" / "policy.json")
    # credentials template + empty credentials file
    from .credentials import write_example_file
    write_example_file(dest / "credentials.example.env")
    (dest / "credentials.env").write_text(
        "# credentials.env - your real credentials. NEVER commit this file.\n"
        "# See credentials.example.env for all available keys.\n\n"
        "LOAN_AI_SECRET_KEY=\nLLM_PROVIDER=local\nLLM_API_KEY=\nLLM_BASE_URL=\nLLM_MODEL=\n"
        "ENABLE_HUMAN_IN_THE_LOOP=false\nENABLE_PII_REDACTION=true\n", encoding="utf-8")
    # tests
    src_test = src_root / "tests" / "test_loan_management.py"
    if src_test.exists():
        shutil.copy2(src_test, dest / "tests" / "test_loan_management.py")
    (dest / "tests" / "__init__.py").write_text("", encoding="utf-8")
    # .gitignore
    (dest / ".gitignore").write_text(
        "__pycache__/\n*.pyc\n.env\ncredentials.env\n*.key\n*.secret\n*.db\n*.sqlite3\ndata/\n.venv/\n", encoding="utf-8")

    print(f"✅ Scaffolded identical project at {dest}")
    print(f"   cd {dest}")
    print("   python run_loan_ai.py        # one command to run")
    print("   python run_loan_ai.py init   # (re)create credentials + policy + DB")
    print("   edit credentials.env to add LLM_API_KEY etc.")
    return 0

# ── helpers ──────────────────────────────────────────────────────────────────
def _app_brief(a: Dict[str, Any]) -> Dict[str, Any]:
    return {k: a.get(k) for k in ("id", "applicant_id", "status", "loan_type", "requested_amount",
                                  "loan_term_months", "ai_score", "ai_recommendation", "ai_risk_level",
                                  "fraud_score", "dti_ratio", "created_at")}

def _demo_application() -> Dict[str, Any]:
    return {
        "applicant": {
            "first_name": "Jane", "last_name": "Demo", "email": "jane.demo@example.com",
            "phone": "+1-555-0100", "ssn_last4": "1234", "dob": "1988-04-12",
            "address_street": "100 Main St", "address_city": "Springfield", "address_state": "IL",
            "address_zip": "62704", "address_country": "US", "employment_status": "full-time",
            "employer_name": "Acme Corp", "job_title": "Engineer", "employment_years": 6.0,
        },
        "loan_type": "personal", "requested_amount": 15000, "loan_term_months": 36,
        "purpose": "Debt consolidation and home improvement", "monthly_gross_income": 6000,
        "monthly_net_income": 4500, "existing_monthly_debt": 400, "monthly_expenses": 2200,
        "assets": 25000, "liabilities": 8000, "credit_score": 742,
    }

# ── parser ───────────────────────────────────────────────────────────────────
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="loan-ai", description=f"{APP_NAME} – single-command CLI",
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog="Credentials are read from credentials.env (see `credentials` command). "
                                       "No-args starts the API server.")
    p.add_argument("--root", default=".", help="project root (default: .)")
    p.add_argument("--credentials-file", default=None, help="path to credentials file (default: <root>/credentials.env)")
    sub = p.add_subparsers(dest="cmd")

    sub.add_parser("init", help="create credentials template, policy, and database").set_defaults(func=cmd_init)

    sp = sub.add_parser("serve", aliases=["api"], help="start REST API server (default)")
    sp.add_argument("--host", default=None); sp.add_argument("--port", type=int, default=None)
    sp.set_defaults(func=cmd_serve)

    ap = sub.add_parser("apply", help="submit a loan application")
    ap.add_argument("--json", help="path to JSON application file"); ap.add_argument("--demo", action="store_true")
    for name in ("first-name","last-name","email","phone","ssn-last4","employment-status","employer","job-title","purpose"):
        ap.add_argument(f"--{name}", default=None)
    ap.add_argument("--employment-years", type=float, default=0.0); ap.add_argument("--loan-type", default="personal")
    ap.add_argument("--amount", type=float, default=0.0); ap.add_argument("--term", type=int, default=36)
    ap.add_argument("--income", type=float, default=0.0); ap.add_argument("--debt", type=float, default=0.0)
    ap.add_argument("--expenses", type=float, default=0.0); ap.add_argument("--assets", type=float, default=0.0)
    ap.add_argument("--liabilities", type=float, default=0.0); ap.add_argument("--credit-score", type=int, default=None)
    ap.add_argument("--collateral-value", type=float, default=None); ap.add_argument("--collateral-description", default=None)
    ap.set_defaults(func=cmd_apply)

    lp = sub.add_parser("applications", help="list applications"); lp.add_argument("--status", default=None); lp.set_defaults(func=cmd_applications)
    sh = sub.add_parser("show", help="show an application"); sh.add_argument("application_id"); sh.set_defaults(func=cmd_show)

    d = sub.add_parser("add-document", help="attach + AI-classify a document"); d.add_argument("application_id"); d.add_argument("path")
    d.add_argument("--type", default=None); d.add_argument("--mime-type", default=None); d.set_defaults(func=cmd_add_document)
    dl = sub.add_parser("documents", help="list documents"); dl.add_argument("application_id"); dl.set_defaults(func=cmd_documents)

    pr = sub.add_parser("process", help="run full AI underwriting pipeline"); pr.add_argument("application_id"); pr.set_defaults(func=cmd_process)
    dc = sub.add_parser("decision", help="show latest AI decision"); dc.add_argument("application_id"); dc.set_defaults(func=cmd_decision)

    apv = sub.add_parser("approve", help="manual approve"); apv.add_argument("application_id"); apv.add_argument("--note", default=None); apv.add_argument("--actor", default="human"); apv.set_defaults(func=cmd_approve)
    dn = sub.add_parser("decline", help="manual decline"); dn.add_argument("application_id"); dn.add_argument("--note", default=None); dn.add_argument("--actor", default="human"); dn.set_defaults(func=cmd_decline)

    og = sub.add_parser("originate", help="originate loan + disburse"); og.add_argument("application_id"); og.add_argument("--force", action="store_true"); og.add_argument("--actor", default="cli-agent"); og.set_defaults(func=cmd_originate)

    sub.add_parser("loans", help="list loans").set_defaults(func=cmd_loans)
    ln = sub.add_parser("loan", help="show a loan"); ln.add_argument("loan_id"); ln.set_defaults(func=cmd_loan)
    sc = sub.add_parser("schedule", help="show amortization schedule"); sc.add_argument("loan_id"); sc.set_defaults(func=cmd_schedule)

    py = sub.add_parser("payment", help="record a payment"); py.add_argument("loan_id"); py.add_argument("amount", type=float)
    py.add_argument("--paid-at", default=None); py.add_argument("--method", default="manual"); py.add_argument("--reference", default=None); py.add_argument("--actor", default="cli"); py.set_defaults(func=cmd_payment)
    po = sub.add_parser("payoff", help="payoff estimate"); po.add_argument("loan_id"); po.set_defaults(func=cmd_payoff)

    col = sub.add_parser("collections", help="run collections scan"); col.add_argument("--as-of", default=None); col.set_defaults(func=cmd_collections)

    ag = sub.add_parser("agent", help="run autonomous AI agent cycle"); ag.add_argument("--limit", type=int, default=None); ag.add_argument("--autonomous", action="store_true"); ag.set_defaults(func=cmd_agent)

    ch = sub.add_parser("chat", help="AI assistant"); ch.add_argument("message", nargs="?", default=None)
    ch.add_argument("--application-id", default=None); ch.add_argument("--loan-id", default=None); ch.set_defaults(func=cmd_chat)

    rp = sub.add_parser("report", help="reporting"); rp_sub = rp.add_subparsers(dest="report_cmd")
    rp_sub.add_parser("summary")
    ex = rp_sub.add_parser("export"); ex.add_argument("--what", default="applications", choices=["applications", "loans", "audit"])
    ex.add_argument("--format", default="json", choices=["json", "csv"]); ex.add_argument("--out", default=None)
    rp.set_defaults(func=cmd_report, report_cmd="summary")

    cr = sub.add_parser("credentials", help="manage credentials file")
    cr.add_argument("cred_cmd", nargs="?", default="list", choices=["list", "path", "example", "check", "set", "unset"])
    cr.add_argument("key", nargs="?", default=None); cr.add_argument("value", nargs="?", default=None)
    cr.add_argument("--show-secrets", action="store_true"); cr.add_argument("--only-set", action="store_true")
    cr.set_defaults(func=cmd_credentials)

    sub.add_parser("demo", help="end-to-end demo").set_defaults(func=cmd_demo)
    sub.add_parser("own-ai", help="this project's own AI status (no external LLM required)").set_defaults(func=cmd_own_ai)
    sub.add_parser("own-ai-train", aliases=["train"], help="self-train own credit model on your book").set_defaults(func=cmd_own_ai_train)

    sc = sub.add_parser("scaffold", help="create an identical standalone project at <dest> for future")
    sc.add_argument("dest"); sc.add_argument("--force", action="store_true"); sc.set_defaults(func=cmd_scaffold)

    mc = sub.add_parser("mcp", help="run plug-and-play MCP server (stdio default; --http shared team)")
    mc.add_argument("--http", action="store_true"); mc.add_argument("--host", default=None); mc.add_argument("--port", type=int, default=None)
    mc.add_argument("--actor", default="mcp-client"); mc.set_defaults(func=cmd_mcp)
    sub.add_parser("version", help="print version").set_defaults(func=cmd_version)
    return p

def main(argv: Optional[List[str]] = None) -> int:
    # make output robust on Windows consoles (cp1252) – never crash on emoji/unicode
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    # no subcommand -> default to `serve`
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        args = parser.parse_args(argv + ["serve"])
    try:
        return int(args.func(args) or 0)
    except (ValueError, KeyError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"❌ {exc}", file=sys.stderr); return 1

if __name__ == "__main__":
    raise SystemExit(main())
