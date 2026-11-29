"""
documents.py – Document intake, AI classification, and field extraction.

Offline: classify by filename + lightweight content keywords; extract obvious
fields (amounts, dates, names) via regex. If an OCR service is configured
(DOCUMENT_OCR_API_URL/KEY) or an LLM is available, those can enrich results;
the offline path always works. Documents are hashed (sha256) for integrity.
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .models import DocumentType

# keyword -> type (checked against lowercased filename + content)
_KEYWORDS: List[Tuple[str, str]] = [
    ("w2", DocumentType.INCOME.value), ("w-2", DocumentType.INCOME.value),
    ("paystub", DocumentType.INCOME.value), ("pay stub", DocumentType.INCOME.value),
    ("payroll", DocumentType.INCOME.value), ("salary", DocumentType.INCOME.value),
    ("1099", DocumentType.INCOME.value), ("offer letter", DocumentType.EMPLOYMENT_LETTER.value),
    ("employment", DocumentType.EMPLOYMENT_LETTER.value), ("employer", DocumentType.EMPLOYMENT_LETTER.value),
    ("1040", DocumentType.TAX_RETURN.value), ("tax return", DocumentType.TAX_RETURN.value),
    ("tax", DocumentType.TAX_RETURN.value), ("k-1", DocumentType.TAX_RETURN.value),
    ("bank statement", DocumentType.BANK_STATEMENT.value), ("bank_statement", DocumentType.BANK_STATEMENT.value),
    ("statement", DocumentType.BANK_STATEMENT.value), ("banking", DocumentType.BANK_STATEMENT.value),
    ("checking", DocumentType.BANK_STATEMENT.value), ("savings", DocumentType.BANK_STATEMENT.value),
    ("passport", DocumentType.IDENTITY.value), ("driver", DocumentType.IDENTITY.value),
    ("license", DocumentType.IDENTITY.value), ("id card", DocumentType.IDENTITY.value),
    ("identity", DocumentType.IDENTITY.value), ("national id", DocumentType.IDENTITY.value),
    ("appraisal", DocumentType.PROPERTY_APPRAISAL.value), ("valuation", DocumentType.PROPERTY_APPRAISAL.value),
    ("title", DocumentType.PROPERTY_APPRAISAL.value), ("deed", DocumentType.PROPERTY_APPRAISAL.value),
    ("credit report", DocumentType.CREDIT_REPORT.value), ("credit_report", DocumentType.CREDIT_REPORT.value),
]

_AMOUNT_RE = re.compile(r"(?<![\w.])\$?\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{2}))?")
_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4}|\d{1,2}/\d{1,2})\b")

def classify_document(filename: str, mime_type: str = "", text_preview: str = "", declared_type: Optional[str] = None) -> Tuple[str, float]:
    """Return (doc_type, confidence)."""
    if declared_type and declared_type in [d.value for d in DocumentType]:
        return declared_type, 0.99
    hay = f"{filename} {text_preview}".lower()
    name = filename.lower()
    # filename match is stronger
    for kw, dtype in _KEYWORDS:
        if kw in name:
            return dtype, 0.9
    for kw, dtype in _KEYWORDS:
        if kw in hay:
            return dtype, 0.75
    return DocumentType.OTHER.value, 0.4

def extract_fields(text: str) -> Dict[str, Any]:
    """Pull obvious fields from raw document text."""
    if not text:
        return {}
    amounts = []
    for m in _AMOUNT_RE.finditer(text):
        whole = m.group(1).replace(",", "")
        frac = m.group(2) or "0"
        try:
            val = float(f"{whole}.{frac}")
        except ValueError:
            continue
        if val >= 1:
            amounts.append(val)
    dates = _DATE_RE.findall(text)
    out: Dict[str, Any] = {}
    if amounts:
        out["amounts"] = sorted(set(round(a, 2) for a in amounts))[-10:]
        out["max_amount"] = max(amounts)
    if dates:
        out["dates"] = sorted(set(dates))[-10:]
    # possible name
    name_m = re.search(r"(?:name|applicant|employee)\s*[:\-]\s*([A-Za-z ,.'-]{3,60})", text, re.IGNORECASE)
    if name_m:
        out["name"] = name_m.group(1).strip()
    return out

def read_text_from_file(path: os.PathLike | str, max_chars: int = 20000) -> str:
    """Best-effort plain-text read of a document (text/* only; binary -> '')."""
    p = Path(path)
    if not p.exists():
        return ""
    try:
        if p.suffix.lower() in (".txt", ".md", ".csv", ".json", ".eml", ".rtf", ".html", ".xml", ".log"):
            return p.read_text(encoding="utf-8", errors="ignore")[:max_chars]
    except OSError:
        return ""
    return ""

def sha256_file(path: os.PathLike | str) -> str:
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
    except OSError:
        return ""
    return h.hexdigest()

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def required_documents(loan_type: str, policy: Dict[str, Any]) -> List[str]:
    req = policy.get("required_documents", {})
    return list(req.get(loan_type, ["identity", "income"]))

def missing_documents(loan_type: str, provided_types: List[str], policy: Dict[str, Any]) -> Dict[str, Any]:
    required = required_documents(loan_type, policy)
    have = {t.lower() for t in provided_types}
    missing = [d for d in required if d.lower() not in have]
    return {"required": required, "provided": sorted(have), "missing": missing, "complete": not missing}
