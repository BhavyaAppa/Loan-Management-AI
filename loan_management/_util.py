"""Small shared helpers."""

from __future__ import annotations

import datetime as _dt
import re
import uuid
from typing import Any, Optional

def new_id(prefix: str = "") -> str:
    h = uuid.uuid4().hex
    return f"{prefix}{h}" if prefix else h

def utcnow_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()

def today_iso() -> str:
    return _dt.date.today().isoformat()

def add_months(d: _dt.date, months: int) -> _dt.date:
    """Add months to a date, clamping the day (no external deps)."""
    m = d.month - 1 + months
    year = d.year + m // 12
    month = m % 12 + 1
    # clamp day
    if month == 12:
        last = 31
    else:
        last = (_dt.date(year + (month == 12), month % 12 + 1, 1) - _dt.timedelta(days=1)).day
    day = min(d.day, last)
    return _dt.date(year, month, day)

def parse_date(s: Optional[str]) -> Optional[_dt.date]:
    if not s:
        return None
    try:
        return _dt.date.fromisoformat(s[:10])
    except (ValueError, TypeError):
        return None

def money(x: Any) -> float:
    """Round to 2 decimals (banker-safe for typical currency display)."""
    try:
        v = float(x)
    except (ValueError, TypeError):
        return 0.0
    return round(v + 1e-9, 2)

def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))

def safe_float(x: Any, default: float = 0.0) -> float:
    try:
        if x is None or x == "":
            return default
        return float(x)
    except (ValueError, TypeError):
        return default

def safe_int(x: Any, default: int = 0) -> int:
    try:
        if x is None or x == "":
            return default
        return int(float(x))
    except (ValueError, TypeError):
        return default

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

def is_email(s: Optional[str]) -> bool:
    return bool(s and _EMAIL_RE.match(s.strip()))

# ── PII redaction (for logs / notifications when enabled) ─────────────────────
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_CC_RE = re.compile(r"\b(?:\d[ -]*?){13,16}\b")
_EMAIL_PII_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")

def redact_pii(text: str) -> str:
    if not text:
        return text
    text = _SSN_RE.sub("***-**-****", text)
    text = _CC_RE.sub("****-****-****-****", text)
    text = _EMAIL_PII_RE.sub("[email]", text)
    return text
