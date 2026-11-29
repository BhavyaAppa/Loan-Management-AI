"""audit.py – Append-only audit trail (PII-redacted)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ._util import redact_pii, utcnow_iso
from .db import Database, jdump

def record(
    db: Database,
    action: str,
    *,
    actor: str = "system",
    entity: Optional[str] = None,
    entity_id: Optional[str] = None,
    before: Any = None,
    after: Any = None,
    detail: Optional[str] = None,
    redact: bool = True,
) -> None:
    def _clean(v: Any) -> str:
        s = jdump(v) if v is not None else None
        return redact_pii(s) if (redact and s) else (s or "")

    db.insert(
        "audit_log",
        {
            "ts": utcnow_iso(),
            "actor": actor,
            "action": action,
            "entity": entity,
            "entity_id": entity_id,
            "before_json": _clean(before) if before is not None else None,
            "after_json": _clean(after) if after is not None else None,
            "detail": redact_pii(detail) if (redact and detail) else detail,
        },
    )

def history(db: Database, entity: Optional[str] = None, entity_id: Optional[str] = None, limit: int = 200) -> List[Dict[str, Any]]:
    if entity and entity_id:
        return db.query("SELECT * FROM audit_log WHERE entity=? AND entity_id=? ORDER BY id DESC LIMIT ?", (entity, entity_id, limit))
    if entity:
        return db.query("SELECT * FROM audit_log WHERE entity=? ORDER BY id DESC LIMIT ?", (entity, limit))
    return db.query("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,))
