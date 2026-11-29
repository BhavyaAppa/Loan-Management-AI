"""
db.py – Lightweight SQLite persistence (standard library only).

Schema is created idempotently by :func:`init_db`. All money is stored as
REAL cents-safe rounding is applied at the service layer; timestamps are ISO-8601
UTC strings. No ORM dependency is required.
"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_meta (key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE IF NOT EXISTS applicants (
    id TEXT PRIMARY KEY,
    first_name TEXT NOT NULL DEFAULT '',
    last_name TEXT NOT NULL DEFAULT '',
    email TEXT,
    phone TEXT,
    ssn_last4 TEXT,
    dob TEXT,
    address_street TEXT,
    address_city TEXT,
    address_state TEXT,
    address_zip TEXT,
    address_country TEXT DEFAULT 'US',
    employment_status TEXT,
    employer_name TEXT,
    job_title TEXT,
    employment_years REAL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS applications (
    id TEXT PRIMARY KEY,
    applicant_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'submitted',
    loan_type TEXT NOT NULL DEFAULT 'personal',
    requested_amount REAL NOT NULL DEFAULT 0,
    loan_term_months INTEGER NOT NULL DEFAULT 36,
    purpose TEXT,
    monthly_gross_income REAL DEFAULT 0,
    monthly_net_income REAL DEFAULT 0,
    existing_monthly_debt REAL DEFAULT 0,
    monthly_expenses REAL DEFAULT 0,
    assets REAL DEFAULT 0,
    liabilities REAL DEFAULT 0,
    credit_score INTEGER,
    collateral_description TEXT,
    collateral_value REAL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    ai_score INTEGER,
    ai_pd REAL,
    ai_risk_level TEXT,
    ai_recommendation TEXT,
    ai_explanation TEXT,
    dti_ratio REAL,
    ltv_ratio REAL,
    fraud_score REAL,
    FOREIGN KEY (applicant_id) REFERENCES applicants(id)
);

CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    application_id TEXT NOT NULL,
    doc_type TEXT NOT NULL DEFAULT 'other',
    filename TEXT NOT NULL,
    stored_path TEXT,
    sha256 TEXT,
    mime_type TEXT,
    size_bytes INTEGER DEFAULT 0,
    ai_classification TEXT,
    ai_confidence REAL,
    ai_extracted TEXT,
    verified INTEGER DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (application_id) REFERENCES applications(id)
);

CREATE TABLE IF NOT EXISTS credit_checks (
    id TEXT PRIMARY KEY,
    application_id TEXT NOT NULL,
    bureau TEXT,
    score INTEGER,
    payment_history_pct REAL,
    derogatory_marks INTEGER DEFAULT 0,
    open_accounts INTEGER DEFAULT 0,
    total_debt REAL DEFAULT 0,
    report_reference TEXT,
    pulled_at TEXT NOT NULL,
    FOREIGN KEY (application_id) REFERENCES applications(id)
);

CREATE TABLE IF NOT EXISTS fraud_signals (
    id TEXT PRIMARY KEY,
    application_id TEXT NOT NULL,
    signal_type TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'low',
    detail TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (application_id) REFERENCES applications(id)
);

CREATE TABLE IF NOT EXISTS decisions (
    id TEXT PRIMARY KEY,
    application_id TEXT NOT NULL,
    decision TEXT NOT NULL,
    score INTEGER,
    probability_of_default REAL,
    risk_level TEXT,
    apr REAL,
    approved_amount REAL,
    term_months INTEGER,
    reasons TEXT,
    conditions TEXT,
    adverse_action TEXT,
    engine TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (application_id) REFERENCES applications(id)
);

CREATE TABLE IF NOT EXISTS loans (
    id TEXT PRIMARY KEY,
    application_id TEXT,
    applicant_id TEXT,
    principal REAL NOT NULL,
    apr REAL NOT NULL,
    term_months INTEGER NOT NULL,
    start_date TEXT,
    origination_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'current',
    paid_off_date TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS installments (
    id TEXT PRIMARY KEY,
    loan_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    due_date TEXT NOT NULL,
    principal_due REAL NOT NULL,
    interest_due REAL NOT NULL,
    payment_due REAL NOT NULL,
    principal_paid REAL DEFAULT 0,
    interest_paid REAL DEFAULT 0,
    paid INTEGER DEFAULT 0,
    paid_at TEXT,
    FOREIGN KEY (loan_id) REFERENCES loans(id)
);

CREATE TABLE IF NOT EXISTS payments (
    id TEXT PRIMARY KEY,
    loan_id TEXT NOT NULL,
    amount REAL NOT NULL,
    paid_at TEXT NOT NULL,
    method TEXT,
    reference TEXT,
    applied_principal REAL DEFAULT 0,
    applied_interest REAL DEFAULT 0,
    applied_fees REAL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (loan_id) REFERENCES loans(id)
);

CREATE TABLE IF NOT EXISTS notifications (
    id TEXT PRIMARY KEY,
    recipient TEXT,
    channel TEXT,
    subject TEXT,
    body TEXT,
    status TEXT DEFAULT 'pending',
    created_at TEXT NOT NULL,
    sent_at TEXT
);

CREATE TABLE IF NOT EXISTS collections (
    id TEXT PRIMARY KEY,
    loan_id TEXT NOT NULL,
    stage TEXT,
    days_past_due INTEGER DEFAULT 0,
    action TEXT,
    notes TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (loan_id) REFERENCES loans(id)
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    actor TEXT,
    action TEXT NOT NULL,
    entity TEXT,
    entity_id TEXT,
    before_json TEXT,
    after_json TEXT,
    detail TEXT
);

CREATE INDEX IF NOT EXISTS idx_app_applicant ON applications(applicant_id);
CREATE INDEX IF NOT EXISTS idx_app_status ON applications(status);
CREATE INDEX IF NOT EXISTS idx_docs_app ON documents(application_id);
CREATE INDEX IF NOT EXISTS idx_dec_app ON decisions(application_id);
CREATE INDEX IF NOT EXISTS idx_inst_loan ON installments(loan_id);
CREATE INDEX IF NOT EXISTS idx_pay_loan ON payments(loan_id);
CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit_log(entity, entity_id);
"""


def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    return {k: row[k] for k in row.keys()}


class Database:
    """Thin synchronous SQLite wrapper."""

    def __init__(self, path: os.PathLike | str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON;")
        self._conn.execute("PRAGMA journal_mode = WAL;")

    # ── lifecycle ─────────────────────────────────────────
    def init_db(self) -> None:
        with self.transaction():
            self._conn.executescript(SCHEMA)
            self._conn.execute(
                "INSERT INTO schema_meta(key, value) VALUES('schema_version', ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (str(SCHEMA_VERSION),),
            )

    def close(self) -> None:
        self._conn.close()

    # ── transactions ──────────────────────────────────────
    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        try:
            yield self._conn
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise

    # ── queries ───────────────────────────────────────────
    def execute(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        cur = self._conn.execute(sql, tuple(params))
        self._conn.commit()
        return cur

    def query(self, sql: str, params: Iterable[Any] = ()) -> List[Dict[str, Any]]:
        cur = self._conn.execute(sql, tuple(params))
        return [_row_to_dict(r) for r in cur.fetchall()]

    def query_one(self, sql: str, params: Iterable[Any] = ()) -> Optional[Dict[str, Any]]:
        cur = self._conn.execute(sql, tuple(params))
        row = cur.fetchone()
        return _row_to_dict(row) if row else None

    def insert(self, table: str, data: Dict[str, Any]) -> str:
        cols = list(data.keys())
        placeholders = ",".join("?" for _ in cols)
        sql = f"INSERT INTO {table} ({','.join(cols)}) VALUES ({placeholders})"
        self._conn.execute(sql, tuple(data.values()))
        self._conn.commit()
        return str(data.get("id", ""))

    def update(self, table: str, id_value: str, data: Dict[str, Any], id_col: str = "id") -> None:
        cols = list(data.keys())
        sets = ",".join(f"{c}=?" for c in cols)
        sql = f"UPDATE {table} SET {sets} WHERE {id_col}=?"
        self._conn.execute(sql, tuple(data.values()) + (id_value,))
        self._conn.commit()


# ── module helpers ───────────────────────────────────────────────────────────
def jdump(value: Any) -> str:
    return json.dumps(value, default=str, ensure_ascii=False)


def jload(value: Optional[str], default: Any = None) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except (ValueError, TypeError):
        return default
