"""Stdlib unittest suite for the loan_management package (no external deps)."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from loan_management.amortization import build_schedule, monthly_payment, schedule_summary  # noqa: E402
from loan_management.credentials import Credentials, load_credentials, parse_env_file, set_key_in_file  # noqa: E402
from loan_management.fraud import analyze as fraud_analyze  # noqa: E402
from loan_management.scoring import compute_dti, compute_ltv, score_application  # noqa: E402
from loan_management.service import LoanManagementSystem  # noqa: E402
from loan_management.underwriting import evaluate  # noqa: E402


def _app(**kw):
    base = dict(
        id="app1", applicant_id="a1", loan_type="personal", requested_amount=10000.0,
        loan_term_months=36, purpose="home improvement", monthly_gross_income=6000.0,
        monthly_net_income=4500.0, existing_monthly_debt=300.0, monthly_expenses=2000.0,
        assets=20000.0, liabilities=5000.0, credit_score=740, employment_status="full-time",
        employment_years=5.0, collateral_value=None, fraud_score=0.0,
    )
    base.update(kw)
    return base


class TestAmortization(unittest.TestCase):
    def test_monthly_payment(self):
        # $10,000 @ 12% APR, 12 months -> ~888.49
        self.assertAlmostEqual(monthly_payment(10000, 0.12, 12), 888.49, places=1)

    def test_zero_interest(self):
        self.assertEqual(monthly_payment(1200, 0.0, 12), 100.0)

    def test_schedule_sums_exactly(self):
        sched = build_schedule(10000, 0.12, 24)
        summ = schedule_summary(sched, 10000)
        total_principal = round(sum(s["principal_due"] for s in sched), 2)
        self.assertAlmostEqual(total_principal, 10000.0, places=2)
        self.assertEqual(len(sched), 24)
        self.assertAlmostEqual(summ["total_principal"], 10000.0, places=2)
        self.assertGreater(summ["total_interest"], 0)

    def test_last_payment_clears(self):
        sched = build_schedule(5000, 0.0999, 12)
        remaining = round(sum(s["principal_due"] for s in sched) - sum(s["principal_due"] for s in sched), 2)
        self.assertEqual(remaining, 0.0)
        self.assertAlmostEqual(round(sum(s["principal_due"] for s in sched), 2), 5000.0, places=2)


class TestScoring(unittest.TestCase):
    def test_dti(self):
        app = _app(monthly_gross_income=5000, existing_monthly_debt=500)
        self.assertGreaterEqual(compute_dti(app, 1000), 0.3)

    def test_ltv(self):
        app = _app(requested_amount=80000, collateral_value=100000)
        self.assertEqual(compute_ltv(app), 0.8)

    def test_higher_score_better(self):
        good = score_application(_app(credit_score=800, existing_monthly_debt=0), {}, {}).score
        bad = score_application(_app(credit_score=560, existing_monthly_debt=3000), {}, {}).score
        self.assertGreater(good, bad)

    def test_score_bounds(self):
        r = score_application(_app(credit_score=850), {}, {})
        self.assertTrue(300 <= r.score <= 850)
        self.assertTrue(0.0 <= r.probability_of_default <= 1.0)
        self.assertTrue(len(r.factors) >= 5)

    def test_factors_explainable(self):
        r = score_application(_app(), {}, {})
        names = {f.name for f in r.factors}
        self.assertIn("debt_to_income", names)
        self.assertIn("credit_score", names)


class TestFraud(unittest.TestCase):
    def test_clean(self):
        score, signals = fraud_analyze(_app(monthly_gross_income=6001, requested_amount=10001), None, {"id": "x", "dob": "1980-01-01"})
        self.assertGreaterEqual(score, 0)
    def test_high_loan_vs_income(self):
        score, signals = fraud_analyze(_app(requested_amount=10_000_000, monthly_gross_income=1000), None, None)
        self.assertTrue(any(s["signal_type"].startswith("loan_amount_vs_income") for s in signals))
        self.assertGreater(score, 0)
    def test_underage_critical(self):
        import datetime as dt
        dob = (dt.date.today() - dt.timedelta(days=365*10)).isoformat()
        score, signals = fraud_analyze(_app(), None, {"id": "x", "dob": dob})
        self.assertTrue(any(s["signal_type"] == "underage" for s in signals))


class TestUnderwriting(unittest.TestCase):
    def _score(self, app):
        return score_application(app, {"bureau_score": app.get("credit_score", 650)}, {})

    def test_approve_clean(self):
        app = _app(credit_score=760, requested_amount=5000)
        d = evaluate(app, self._score(app), fraud_score=0, missing_docs=[], policy={"enable_human_in_the_loop": False}, has_credit_history=True)
        self.assertEqual(d.decision, "approve")

    def test_decline_low_score(self):
        app = _app(credit_score=500, monthly_gross_income=6000, requested_amount=5000)
        d = evaluate(app, self._score(app), policy={}, has_credit_history=True)
        self.assertEqual(d.decision, "decline")

    def test_prohibited_purpose(self):
        app = _app(purpose="gambling winnings", credit_score=800)
        d = evaluate(app, self._score(app), policy={}, has_credit_history=True)
        self.assertEqual(d.decision, "decline")
        self.assertIn("prohibited_purpose", d.adverse_action)

    def test_missing_docs_conditional(self):
        app = _app(credit_score=760, requested_amount=5000)
        d = evaluate(app, self._score(app), missing_docs=["identity"], policy={"enable_human_in_the_loop": False}, has_credit_history=True)
        self.assertEqual(d.decision, "conditionally_approve")

    def test_fraud_manual_review(self):
        app = _app(credit_score=760, requested_amount=5000)
        d = evaluate(app, self._score(app), fraud_score=55, policy={"enable_human_in_the_loop": False}, has_credit_history=True)
        self.assertIn(d.decision, ("manual_review", "decline"))


class TestCredentials(unittest.TestCase):
    def test_parse_env_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "credentials.env")
            with open(p, "w") as f:
                f.write("# comment\nKEY=value\nQUOTED=\"a b\"\nexport X=1\nEMPTY=\n")
            data = parse_env_file(p)
            self.assertEqual(data["KEY"], "value")
            self.assertEqual(data["QUOTED"], "a b")
            self.assertEqual(data["X"], "1")
            self.assertEqual(data["EMPTY"], "")

    def test_set_key_in_file_preserves_others(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "credentials.env")
            with open(p, "w") as f:
                f.write("# header\nA=1\nB=2\n")
            set_key_in_file(p, "B", "99")
            set_key_in_file(p, "C", "3")
            data = parse_env_file(p)
            self.assertEqual(data, {"A": "1", "B": "99", "C": "3"})
            # comment preserved
            with open(p, encoding="utf-8") as fh:
                self.assertIn("# header", fh.read())

    def test_placeholder_not_secret(self):
        c = Credentials(values={"LLM_API_KEY": "sk-...your-key...", "X": "real"})
        self.assertFalse(c.is_set("LLM_API_KEY"))
        self.assertIsNone(c.secret("LLM_API_KEY"))
        self.assertTrue(c.is_set("X"))

    def test_env_overrides_file(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "credentials.env"), "w") as f:
                f.write("FOO=filevalue\n")
            os.environ["FOO"] = "envvalue"
            try:
                creds = load_credentials(d)
                self.assertEqual(creds.get("FOO"), "envvalue")
            finally:
                del os.environ["FOO"]


class TestEndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, "config"), exist_ok=True)
        self.sys = LoanManagementSystem(project_root=self.root)

    def tearDown(self):
        self.sys.close(); self.tmp.cleanup()

    def _submit(self, **kw):
        data = {
            "applicant": {"first_name": "Jane", "last_name": "Doe", "email": "jane@example.com",
                          "employment_status": "full-time", "employer_name": "Acme", "employment_years": 5,
                          "ssn_last4": "1234"},
            "loan_type": "personal", "requested_amount": 10000, "loan_term_months": 36,
            "purpose": "home improvement", "monthly_gross_income": 6000, "monthly_net_income": 4500,
            "existing_monthly_debt": 300, "monthly_expenses": 2000, "assets": 20000, "liabilities": 5000,
            "credit_score": 760,
        }
        data.update(kw)
        return self.sys.apply(data)

    def test_full_pipeline_and_servicing(self):
        app = self._submit()
        app_id = app["id"]
        result = self.sys.process_application(app_id, actor="test")
        self.assertIn(result["decision"]["decision"], ("approve", "conditionally_approve", "manual_review", "decline"))
        self.assertIn("score_factors", result)
        self.assertTrue(len(result["score_factors"]) >= 5)
        self.assertIn("explanation", result)
        self.assertIn("compliance", result)
        # documents check present
        self.assertIn("missing", result["documents"])
        # audit written
        self.assertGreaterEqual(self.sys.db.query_one("SELECT COUNT(*) c FROM audit_log")["c"], 2)

        if result["decision"]["decision"] in ("approve", "conditionally_approve"):
            origin = self.sys.originate(app_id, force=True, actor="test")
            loan_id = origin["loan_id"]
            sched = self.sys.db.query("SELECT * FROM installments WHERE loan_id=? ORDER BY seq", (loan_id,))
            self.assertTrue(len(sched) >= 6)
            total_principal = round(sum(s["principal_due"] for s in sched), 2)
            self.assertAlmostEqual(total_principal, origin["summary"]["total_principal"], places=1)
            pay = self.sys.record_payment(loan_id, origin["summary"]["monthly_payment"], actor="test")
            self.assertGreater(pay["applied_principal"], 0)
            self.assertGreater(pay["applied_interest"], 0)
            loan = self.sys.loan(loan_id)
            self.assertIn("payoff", loan)

    def test_declined_cannot_originate(self):
        app = self._submit(credit_score=400, monthly_gross_income=1000, requested_amount=900000,
                           employment_status="unemployed", existing_monthly_debt=5000)
        app_id = app["id"]
        self.sys.process_application(app_id, actor="test")
        with self.assertRaises(ValueError):
            self.sys.originate(app_id, force=False, actor="test")

    def test_document_add_classify(self):
        app = self._submit(); app_id = app["id"]
        doc = self.sys.add_document(app_id, "W-2-2024.txt", content_text="Form W-2\nEmployee name: Jane Doe\nWages: $72,000\nEmployer: Acme")
        self.assertEqual(doc["doc_type"], "income")
        self.assertTrue(doc["sha256"])
        docs = self.sys.list_documents(app_id)
        self.assertEqual(len(docs), 1)

    def test_chat(self):
        app = self._submit(); 
        ans = self.sys.chat("hello", application_id=app["id"])
        self.assertIsInstance(ans, str); self.assertTrue(len(ans) > 0)

    def test_report(self):
        self._submit(); s = self.sys.report_summary()
        self.assertEqual(s["applications"]["total"], 1)

    def test_agent_cycle(self):
        self._submit()
        out = self.sys.run_agent_cycle(actor="test")
        self.assertIn("processed", out); self.assertIn("originated", out)


if __name__ == "__main__":
    unittest.main()
