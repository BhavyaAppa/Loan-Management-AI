"""
credentials.py – File-based credential management.

Credentials are stored in a single human-editable file, ``credentials.env``
(KEY=VALUE, ``#`` comments, ``export`` prefix, quotes, and ``${VAR}`` expansion
are supported). A starter template is written to ``credentials.example.env``.

Precedence (highest wins):
  1. Real process environment variables
  2. ``credentials.env``  (the file this module manages; ``LOAN_AI_CREDENTIALS_FILE``
     or ``LOAN_AI_CREDENTIALS`` may point elsewhere)
  3. ``.env``             (project convenience file; lower priority)

Secrets are never logged. ``list()`` returns masked values only.

A ``credentials`` command-line interface is exposed via
``python run_loan_ai.py credentials ...`` (see loan_management.cli).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional

# ── Known credential keys ────────────────────────────────────────────────────
# (key, category, secret, description, example) – drives the example file,
# masked listing, `credentials check`, and docs.
KEY_REGISTRY: List[Dict[str, object]] = [
    # App
    dict(key="LOAN_AI_ENV", cat="app", secret=False, desc="development | staging | production", example="development"),
    dict(key="LOAN_AI_SECRET_KEY", cat="app", secret=True, desc="Random secret for signing/sessions (>=32 chars)", example="change-me-32-char-random-string"),
    dict(key="LOAN_AI_DATA_DIR", cat="app", secret=False, desc="Where the DB/uploads/outbox live", example="data"),
    dict(key="LOAN_AI_DB_PATH", cat="app", secret=False, desc="SQLite DB path (overrides data dir)", example="data/loan_management.db"),
    dict(key="LOAN_AI_LOG_LEVEL", cat="app", secret=False, desc="DEBUG|INFO|WARNING|ERROR", example="INFO"),
    # LLM provider (optional; omit for the built-in offline AI engine)
    dict(key="LLM_PROVIDER", cat="llm", secret=False, desc="openai|azure|anthropic|google|ollama|openai-compatible|local", example="local"),
    dict(key="LLM_BASE_URL", cat="llm", secret=False, desc="API base URL (OpenAI-compatible or Azure endpoint)", example="https://api.openai.com/v1"),
    dict(key="LLM_API_KEY", cat="llm", secret=True, desc="Provider API key", example="sk-..."),
    dict(key="LLM_MODEL", cat="llm", secret=False, desc="Model / deployment name", example="gpt-4o-mini"),
    dict(key="LLM_API_VERSION", cat="llm", secret=False, desc="Azure API version", example="2024-06-01"),
    dict(key="LLM_ORGANIZATION", cat="llm", secret=False, desc="Provider organization id", example=""),
    dict(key="LLM_MAX_TOKENS", cat="llm", secret=False, desc="Max completion tokens", example="1024"),
    dict(key="LLM_TEMPERATURE", cat="llm", secret=False, desc="Sampling temperature", example="0.2"),
    dict(key="LLM_TIMEOUT_SECONDS", cat="llm", secret=False, desc="HTTP timeout", example="30"),
    # Provider-specific aliases (read as fallbacks for LLM_* )
    dict(key="OPENAI_API_KEY", cat="llm", secret=True, desc="OpenAI key (alias for LLM_API_KEY)", example="sk-..."),
    dict(key="OPENAI_BASE_URL", cat="llm", secret=False, desc="OpenAI base URL alias", example="https://api.openai.com/v1"),
    dict(key="ANTHROPIC_API_KEY", cat="llm", secret=True, desc="Anthropic key", example="sk-ant-..."),
    dict(key="GOOGLE_API_KEY", cat="llm", secret=True, desc="Google AI key", example="..."),
    dict(key="GEMINI_API_KEY", cat="llm", secret=True, desc="Google AI key alias", example="..."),
    # Notifications
    dict(key="SMTP_HOST", cat="notify", secret=False, desc="SMTP server host", example="smtp.example.com"),
    dict(key="SMTP_PORT", cat="notify", secret=False, desc="SMTP port", example="587"),
    dict(key="SMTP_USER", cat="notify", secret=False, desc="SMTP username", example="notifications@example.com"),
    dict(key="SMTP_PASSWORD", cat="notify", secret=True, desc="SMTP password", example="..."),
    dict(key="SMTP_FROM", cat="notify", secret=False, desc="From address", example="Loan AI <notifications@example.com>"),
    dict(key="SMTP_USE_TLS", cat="notify", secret=False, desc="STARTTLS", example="true"),
    dict(key="NOTIFY_WEBHOOK_URL", cat="notify", secret=False, desc="Webhook URL for notifications", example="https://example.com/hook"),
    dict(key="NOTIFY_DEFAULT_CHANNEL", cat="notify", secret=False, desc="email|webhook|print|log", example="print"),
    # External services (optional stubs; system works without them)
    dict(key="CREDIT_BUREAU_API_URL", cat="external", secret=False, desc="Credit bureau API base URL", example=""),
    dict(key="CREDIT_BUREAU_API_KEY", cat="external", secret=True, desc="Credit bureau API key", example=""),
    dict(key="CREDIT_BUREAU_NAME", cat="external", secret=False, desc="equifax|experian|transunion|internal", example="internal"),
    dict(key="CORE_BANKING_API_URL", cat="external", secret=False, desc="Core banking API base URL", example=""),
    dict(key="CORE_BANKING_API_KEY", cat="external", secret=True, desc="Core banking API key", example=""),
    dict(key="DOCUMENT_OCR_API_URL", cat="external", secret=False, desc="OCR service base URL", example=""),
    dict(key="DOCUMENT_OCR_API_KEY", cat="external", secret=True, desc="OCR service API key", example=""),
    # Policy knobs (credentials-file overrides; config/policy.json is the file-based source)
    dict(key="MAX_LOAN_AMOUNT_AUTO_APPROVE", cat="policy", secret=False, desc="Auto-approve ceiling", example="50000"),
    dict(key="ENABLE_HUMAN_IN_THE_LOOP", cat="policy", secret=False, desc="Route high-risk to humans", example="false"),
    dict(key="ENABLE_PII_REDACTION", cat="policy", secret=False, desc="Redact PII in logs/notifications", example="true"),
    # Server
    dict(key="LOAN_AI_HOST", cat="server", secret=False, desc="API bind host", example="0.0.0.0"),
    dict(key="LOAN_AI_PORT", cat="server", secret=False, desc="API bind port", example="8000"),
    dict(key="LOAN_AI_API_TOKEN", cat="server", secret=True, desc="If set, require Bearer token on /api", example="..."),
    # MCP server
    dict(key="LOAN_AI_MCP_TOKEN", cat="mcp", secret=True, desc="Shared Bearer token for MCP HTTP; stdio unaffected", example="..."),
    dict(key="LOAN_AI_MCP_TOKENS", cat="mcp", secret=True, desc="Per-person tokens name1:tok1,name2:tok2 (name=audit actor)", example="alice:tokA,bob:tokB"),
    dict(key="LOAN_AI_MCP_HOST", cat="mcp", secret=False, desc="MCP HTTP bind host", example="0.0.0.0"),
    dict(key="LOAN_AI_MCP_PORT", cat="mcp", secret=False, desc="MCP HTTP port", example="8765"),
]

SECRET_KEYS = {str(k["key"]) for k in KEY_REGISTRY if k.get("secret")}

# Patterns that indicate a value is just a template placeholder, not a real secret.
_PLACEHOLDER_RE = re.compile(
    r"(your[-_ ]?|change[-_ ]?me|change[-_ ]?this|replace[-_ ]?me|placeholder|"
    r"example|sample|dummy|xxx+|\.\.\.|sk-\.\.\.|sk-ant-\.\.\.|none|null|^$)",
    re.IGNORECASE,
)


def _looks_like_placeholder(value: str) -> bool:
    v = value.strip().strip('"').strip("'")
    if not v:
        return True
    if _PLACEHOLDER_RE.search(v):
        return True
    return False


def parse_env_file(path: os.PathLike | str) -> Dict[str, str]:
    """Parse a KEY=VALUE .env-style file. Never raises on malformed lines."""
    data: Dict[str, str] = {}
    p = Path(path)
    if not p.exists():
        return data
    try:
        text = p.read_text(encoding="utf-8-sig")
    except OSError:
        return data
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        if value and value[0] not in ('"', "'"):
            # strip trailing inline comment for unquoted values
            m = re.search(r"\s+#", value)
            if m:
                value = value[: m.start()].rstrip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        data[key] = value
    # ${VAR} expansion against already-known + process env
    def _expand(match: re.Match) -> str:
        name = match.group(1)
        return data.get(name, os.environ.get(name, ""))

    for k, v in list(data.items()):
        data[k] = re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", _expand, v)
    return data


def set_key_in_file(path: os.PathLike | str, key: str, value: str) -> None:
    """Create/update KEY=value in a .env file, preserving comments & other keys."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    lines: List[str] = []
    if p.exists():
        lines = p.read_text(encoding="utf-8-sig").splitlines()
    key_re = re.compile(rf"^\s*(?:export\s+)?{re.escape(key)}\s*=")
    replaced = False
    out: List[str] = []
    safe_value = value.replace("\n", " ").replace("\r", " ")
    for line in lines:
        if key_re.match(line):
            out.append(f"{key}={safe_value}")
            replaced = True
        else:
            out.append(line)
    if not replaced:
        if out and out[-1].strip():
            out.append("")
        out.append(f"{key}={safe_value}")
    p.write_text("\n".join(out) + "\n", encoding="utf-8")


def unset_key_in_file(path: os.PathLike | str, key: str) -> bool:
    """Remove KEY from a .env file. Returns True if it was present."""
    p = Path(path)
    if not p.exists():
        return False
    key_re = re.compile(rf"^\s*(?:export\s+)?{re.escape(key)}\s*=")
    lines = p.read_text(encoding="utf-8-sig").splitlines()
    out = [ln for ln in lines if not key_re.match(ln)]
    changed = len(out) != len(lines)
    p.write_text("\n".join(out) + "\n", encoding="utf-8")
    return changed


def _mask(value: str, secret: bool) -> str:
    if value == "":
        return ""
    if not secret:
        return value
    n = len(value)
    if n <= 4:
        return "****"
    return f"{value[:2]}{'*' * min(8, n - 4)}{value[-2:]}"


@dataclass
class Credentials:
    """Loaded credentials with file-management helpers."""

    values: Dict[str, str] = field(default_factory=dict)
    credentials_file: Path = field(default_factory=lambda: Path("credentials.env"))
    sources: Dict[str, str] = field(default_factory=dict)  # key -> origin

    # ── access ────────────────────────────────────────────
    def get(self, key: str, default: Optional[str] = None) -> Optional[str]:
        v = self.values.get(key)
        if v is None or v == "":
            return default
        return v

    def get_bool(self, key: str, default: bool = False) -> bool:
        v = self.get(key)
        if v is None:
            return default
        return v.strip().lower() in ("1", "true", "yes", "on", "y", "t")

    def get_int(self, key: str, default: int) -> int:
        try:
            return int(str(self.get(key, default)).strip())
        except (ValueError, TypeError):
            return default

    def get_float(self, key: str, default: float) -> float:
        try:
            return float(str(self.get(key, default)).strip())
        except (ValueError, TypeError):
            return default

    def is_set(self, key: str) -> bool:
        v = self.values.get(key)
        return bool(v) and not _looks_like_placeholder(v)

    def secret(self, key: str) -> Optional[str]:
        """Return a real secret only if it's set and not a template placeholder."""
        v = self.get(key)
        if v is None or _looks_like_placeholder(v):
            return None
        return v

    # ── LLM convenience ───────────────────────────────────
    def llm_api_key(self) -> Optional[str]:
        for k in ("LLM_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEY"):
            v = self.secret(k)
            if v:
                return v
        return None

    def llm_provider(self) -> str:
        p = (self.get("LLM_PROVIDER") or "").strip().lower()
        if p:
            return p
        if self.secret("ANTHROPIC_API_KEY"):
            return "anthropic"
        if self.secret("GOOGLE_API_KEY") or self.secret("GEMINI_API_KEY"):
            return "google"
        if self.secret("OPENAI_API_KEY") or self.secret("LLM_API_KEY"):
            return "openai"
        return "local"

    # ── file management ───────────────────────────────────
    def set(self, key: str, value: str, persist: bool = True) -> None:
        self.values[key] = value
        if persist:
            set_key_in_file(self.credentials_file, key, value)
            self.sources[key] = "file"

    def unset(self, key: str, persist: bool = True) -> None:
        self.values.pop(key, None)
        if persist:
            unset_key_in_file(self.credentials_file, key)

    def list(self, masked: bool = True) -> List[Dict[str, object]]:
        rows: List[Dict[str, object]] = []
        registry = {k["key"]: k for k in KEY_REGISTRY}
        # Only show known credential keys + keys defined in our files,
        # never dump the entire process environment.
        file_keys = {k for k, src in self.sources.items() if src != "environment"}
        keys = sorted(set(registry) | file_keys)
        for key in keys:
            raw = self.values.get(key, "")
            secret = key in SECRET_KEYS or key.endswith("PASSWORD") or key.endswith("_KEY") or key.endswith("TOKEN")
            meta = registry.get(key, {})
            rows.append(
                {
                    "key": key,
                    "set": bool(raw) and not _looks_like_placeholder(raw),
                    "value": (_mask(raw, secret) if masked else raw) if raw else "",
                    "source": self.sources.get(key, ""),
                    "secret": secret,
                    "category": meta.get("cat", "other"),
                    "description": meta.get("desc", ""),
                }
            )
        return rows


def _find_credentials_file(explicit: Optional[str], project_root: Path) -> Path:
    if explicit:
        return Path(explicit).expanduser()
    for env_name in ("LOAN_AI_CREDENTIALS_FILE", "LOAN_AI_CREDENTIALS"):
        env_val = os.environ.get(env_name)
        if env_val:
            return Path(env_val).expanduser()
    return project_root / "credentials.env"


def load_credentials(
    project_root: Optional[os.PathLike | str] = None,
    credentials_file: Optional[str] = None,
) -> Credentials:
    """Load credentials from .env + credentials.env + process environment."""
    root = Path(project_root or os.getcwd()).resolve()
    creds_path = _find_credentials_file(credentials_file, root)

    merged: Dict[str, str] = {}
    sources: Dict[str, str] = {}

    dotenv = root / ".env"
    for k, v in parse_env_file(dotenv).items():
        merged[k] = v
        sources[k] = ".env"

    # allow credentials.env next to project root, or next to CWD
    for k, v in parse_env_file(creds_path).items():
        merged[k] = v
        sources[k] = str(creds_path.name)

    for k, v in os.environ.items():
        merged[k] = v
        sources[k] = "environment"

    return Credentials(values=merged, credentials_file=creds_path, sources=sources)


def write_example_file(path: os.PathLike | str) -> Path:
    """Write credentials.example.env template."""
    p = Path(path)
    lines: List[str] = [
        "# ──────────────────────────────────────────────────────────────────────",
        "# credentials.example.env – template for credentials.env",
        "# Copy to credentials.env and fill in real values. NEVER commit credentials.env.",
        "# Environment variables of the same name always override this file.",
        "# ──────────────────────────────────────────────────────────────────────",
        "",
    ]
    last_cat = None
    for meta in KEY_REGISTRY:
        cat = meta["cat"]
        if cat != last_cat:
            lines.append(f"# ── {str(cat).upper()} ──")
            last_cat = cat
        example = meta.get("example") or ""
        lines.append(f"# {meta['desc']}")
        lines.append(f"{meta['key']}={example}")
        lines.append("")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def ensure_credentials_file(project_root: os.PathLike | str) -> Path:
    """Create credentials.env (empty starter) + credentials.example.env if missing."""
    root = Path(project_root)
    creds = root / "credentials.env"
    example = root / "credentials.example.env"
    write_example_file(example)
    if not creds.exists():
        creds.write_text(
            "# credentials.env - your real credentials. NEVER commit this file.\n"
            "# See credentials.example.env for all available keys.\n"
            "# Environment variables of the same name override values here.\n\n"
            "LOAN_AI_SECRET_KEY=\n"
            "LLM_PROVIDER=local\n"
            "LLM_API_KEY=\n"
            "LLM_BASE_URL=\n"
            "LLM_MODEL=\n"
            "ENABLE_HUMAN_IN_THE_LOOP=false\n"
            "ENABLE_PII_REDACTION=true\n",
            encoding="utf-8",
        )
    return creds
