"""
blobstore.py – Optional durable persistence for serverless deployments.

When Vercel Blob is connected (`BLOB_READ_WRITE_TOKEN` + `BLOB_STORE_ID`), the
SQLite file is treated as a snapshot: pulled before a request and pushed after
it. This makes data survive cold starts and be shared across serverless
instances.

Standard library only. Disabled (no-op) everywhere the env vars are absent, so
local runs keep using the normal on-disk SQLite file.

Honest limits: this is last-write-wins snapshot sync, not a transactional
multi-writer database. For high-concurrency production lending, use a hosted
Postgres or an always-on server.
"""

from __future__ import annotations

import os
import urllib.error
import urllib.request
from pathlib import Path

BLOB_API = "https://blob.vercel-storage.com"
SNAPSHOT_NAME = "loan_management.db"
TIMEOUT = 15


def _token() -> str:
    return os.environ.get("BLOB_READ_WRITE_TOKEN", "")


def _store_host() -> str:
    store_id = os.environ.get("BLOB_STORE_ID", "")
    if not store_id:
        return ""
    # store_f4rQhxfiVxq9DCYg -> https://f4rqhxfivxq9dcyg.private.blob.vercel-storage.com
    slug = store_id[6:] if store_id.startswith("store_") else store_id
    return f"https://{slug.lower()}.private.blob.vercel-storage.com"


def enabled() -> bool:
    return bool(_token() and _store_host())


def _headers(content_type: str | None = None) -> dict:
    headers = {
        "Authorization": "Bearer " + _token(),
        "x-api-version": "7",
    }
    if content_type:
        headers["x-content-type"] = content_type
    return headers


def pull(name: str, dest: Path) -> bool:
    """Download the latest snapshot to `dest`. Returns True if one existed."""
    if not enabled():
        return False
    url = f"{_store_host()}/{name}"
    req = urllib.request.Request(url, headers=_headers(), method="GET")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as res:
            data = res.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return False
        raise
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".pull")
    tmp.write_bytes(data)
    # A stale WAL/SHM from another snapshot must not be replayed onto this file.
    for suffix in ("-wal", "-shm"):
        side = Path(str(dest) + suffix)
        if side.exists():
            try:
                side.unlink()
            except OSError:
                pass
    os.replace(tmp, dest)
    return True


def push(name: str, src: Path) -> bool:
    """Upload the current snapshot. Returns True when stored."""
    if not enabled():
        return False
    src = Path(src)
    if not src.exists():
        return False
    body = src.read_bytes()
    url = f"{BLOB_API}/{name}"
    headers = _headers("application/octet-stream")
    headers.update({
        "x-add-random-suffix": "0",      # keep a stable pathname
        "x-cache-control-max-age": "0",  # always read the newest snapshot
        "x-vercel-blob-access": "private",
    })
    req = urllib.request.Request(url, data=body, headers=headers, method="PUT")
    with urllib.request.urlopen(req, timeout=TIMEOUT) as res:
        res.read()
    return True
