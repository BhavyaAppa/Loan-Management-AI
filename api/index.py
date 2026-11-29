"""
Vercel serverless function — web app (`/`), REST API (`/api/v1/*`) and health.

Reuses `loan_management.api.make_handler`. Portable: no hardcoded local paths.

Durability: when Vercel Blob is connected (`BLOB_READ_WRITE_TOKEN`,
`BLOB_STORE_ID`), the SQLite file is pulled before each request and pushed
after it, so data survives cold starts and is shared across serverless
instances. Without Blob it falls back to `/tmp` (ephemeral, demo only).
"""

from __future__ import annotations

import os
import sys


def _system():
    from loan_management.credentials import load_credentials
    from loan_management.service import LoanManagementSystem
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if root not in sys.path:
        sys.path.insert(0, root)
    data_dir = os.environ.get("LOAN_AI_DATA_DIR", "/tmp/loan-ai-data")
    os.makedirs(data_dir, exist_ok=True)
    creds = load_credentials(root)
    creds.values["LOAN_AI_DATA_DIR"] = data_dir
    creds.values["LOAN_AI_DB_PATH"] = os.environ.get("LOAN_AI_DB_PATH", os.path.join(data_dir, "loan_management.db"))
    creds.values["NOTIFY_DEFAULT_CHANNEL"] = "log"
    return LoanManagementSystem(project_root=root, credentials=creds, data_dir=data_dir)


_sys = _system()
_db_path = str(_sys.db.path)
_token = os.environ.get("LOAN_AI_API_TOKEN")

from loan_management import blobstore  # noqa: E402
from loan_management.db import Database  # noqa: E402

from loan_management.api import make_handler  # noqa: E402

_Base = make_handler(_sys, _token)


def _sync_in() -> None:
    """Load the shared snapshot before handling a request."""
    if not blobstore.enabled():
        return
    try:
        _sys.db.close()
    except Exception:
        pass
    try:
        blobstore.pull(blobstore.SNAPSHOT_NAME, _db_path)
    except Exception:
        pass
    _sys.db = Database(_db_path)
    _sys.db.init_db()


def _sync_out() -> None:
    """Flush the shared snapshot after handling a request."""
    if not blobstore.enabled():
        return
    try:
        _sys.db._conn.execute("PRAGMA wal_checkpoint(FULL);")
    except Exception:
        pass
    try:
        _sys.db.close()
    except Exception:
        pass
    try:
        blobstore.push(blobstore.SNAPSHOT_NAME, _db_path)
    except Exception:
        pass


class handler(_Base):  # noqa: N801 - Vercel requires `handler`
    def _route(self, method: str) -> None:
        # Only data routes touch the shared snapshot; the HTML page stays fast.
        needs_db = self.path.split("?")[0].startswith("/api/v1")
        if needs_db:
            try:
                _sync_in()
            except Exception:
                pass
        try:
            super()._route(method)
        finally:
            if needs_db:
                try:
                    _sync_out()
                except Exception:
                    pass
