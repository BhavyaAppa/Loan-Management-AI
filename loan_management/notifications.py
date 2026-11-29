"""
notifications.py – Notification delivery (always records; sends if configured).

Channels:
  print  – write to stdout + persistent outbox log (default; offline-safe)
  log    – persistent outbox log only
  email  – SMTP if SMTP_HOST/SMTP_USER/SMTP_PASSWORD set, else falls back to print
  webhook– HTTP POST JSON if NOTIFY_WEBHOOK_URL set, else falls back to print

Every notification is stored in the `notifications` table for audit. Sending
failures never raise; they are recorded. PII redaction applied when enabled.
"""

from __future__ import annotations

import json
import smtplib
import ssl
import urllib.request
from email.message import EmailMessage
from pathlib import Path
from typing import Optional

from ._util import new_id, redact_pii, utcnow_iso
from .credentials import Credentials
from .db import Database

def _append_outbox(path: Path, record: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, default=str) + "\n")
    except OSError:
        pass

def notify(
    db: Database,
    *,
    recipient: str,
    subject: str,
    body: str,
    channel: Optional[str] = None,
    credentials: Optional[Credentials] = None,
    outbox_dir: Optional[Path] = None,
    redact: bool = True,
) -> dict:
    creds = credentials
    channel = channel or (creds.get("NOTIFY_DEFAULT_CHANNEL", "print") if creds else "print") or "print"
    safe_body = redact_pii(body) if redact else body
    nid = new_id("ntf_")
    created = utcnow_iso()
    record = {
        "id": nid, "recipient": recipient, "channel": channel,
        "subject": subject, "body": safe_body, "status": "pending",
        "created_at": created, "sent_at": None,
    }
    db.insert("notifications", record)

    status = "recorded"
    sent_at = None

    if channel in ("print", "console"):
        print(f"\n🔔 [notification -> {recipient}] {subject}\n{safe_body}\n")
        status = "delivered"; sent_at = utcnow_iso()
    elif channel == "log":
        status = "delivered"; sent_at = utcnow_iso()
    elif channel == "email":
        if creds and creds.is_set("SMTP_HOST"):
            ok = _send_email(creds, recipient, subject, safe_body)
            status = "delivered" if ok else "failed"; sent_at = utcnow_iso() if ok else None
        else:
            print(f"\n🔔 [email (SMTP not configured) -> {recipient}] {subject}\n{safe_body}\n")
            status = "delivered-local"; sent_at = utcnow_iso()
    elif channel == "webhook":
        url = creds.get("NOTIFY_WEBHOOK_URL") if creds else None
        if url:
            ok = _post_webhook(url, {"recipient": recipient, "subject": subject, "body": safe_body})
            status = "delivered" if ok else "failed"; sent_at = utcnow_iso() if ok else None
        else:
            status = "recorded"; sent_at = utcnow_iso()
    else:
        print(f"\n🔔 [{channel} -> {recipient}] {subject}\n{safe_body}\n")
        status = "delivered"; sent_at = utcnow_iso()

    # outbox file (durable)
    if outbox_dir is not None:
        _append_outbox(outbox_dir / "notifications.jsonl", {**record, "status": status, "sent_at": sent_at})

    db.execute("UPDATE notifications SET status=?, sent_at=? WHERE id=?", (status, sent_at, nid))
    return {**record, "status": status, "sent_at": sent_at}

def _send_email(creds: Credentials, recipient: str, subject: str, body: str) -> bool:
    try:
        host = creds.get("SMTP_HOST")
        port = creds.get_int("SMTP_PORT", 587)
        user = creds.get("SMTP_USER")
        password = creds.secret("SMTP_PASSWORD") or creds.get("SMTP_PASSWORD")
        sender = creds.get("SMTP_FROM") or user or "notifications@localhost"
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = sender
        msg["To"] = recipient
        msg.set_content(body)
        with smtplib.SMTP(host, port, timeout=15) as server:
            if creds.get_bool("SMTP_USE_TLS", True):
                server.starttls(context=ssl.create_default_context())
            if user and password:
                server.login(user, password)
            server.send_message(msg)
        return True
    except Exception:
        return False

def _post_webhook(url: str, payload: dict) -> bool:
    try:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310
            return 200 <= resp.status < 300
    except Exception:
        return False
