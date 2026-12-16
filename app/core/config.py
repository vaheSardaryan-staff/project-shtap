"""Runtime configuration (12-factor: everything can be overridden from the environment)."""
from __future__ import annotations

import logging
import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional, Tuple

log = logging.getLogger("config")

ROOT = Path(__file__).resolve().parents[2]


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_list(name: str, default: str) -> Tuple[str, ...]:
    return tuple(x.strip() for x in os.environ.get(name, default).split(",") if x.strip())


class ConfigurationError(RuntimeError):
    """Raised when the configuration is unsafe for the selected environment."""


@dataclass(frozen=True)
class Settings:
    app_name: str = "Shtap: Multilingual Clinical Triage"
    version: str = "2.0.0"
    api_prefix: str = "/api/v1"
    # dev | test | prod ("prod" refuses insecure defaults)
    env: str = field(default_factory=lambda: _env("TRIAGE_ENV", "dev"))
    # charngram | transformer | none
    semantic_backend: str = field(default_factory=lambda: _env("TRIAGE_SEMANTIC_BACKEND", "charngram"))
    # Directory with the HuggingFace model files (set in the Docker image); empty = HF Hub cache.
    transformer_dir: str = field(default_factory=lambda: _env("TRIAGE_TRANSFORMER_DIR", ""))
    semantic_threshold: Optional[float] = field(
        default_factory=lambda: float(os.environ["TRIAGE_SEMANTIC_THRESHOLD"])
        if os.environ.get("TRIAGE_SEMANTIC_THRESHOLD") else None)
    # One-edit typo correction towards lexicon stems (app/nlp/spelling.py); off only for ablations.
    spelling: bool = field(default_factory=lambda: _env_bool("TRIAGE_SPELLING", True))
    review_confidence_threshold: float = field(
        default_factory=lambda: _env_float("TRIAGE_REVIEW_CONFIDENCE", 0.75))
    emergency_number: str = field(default_factory=lambda: _env("TRIAGE_EMERGENCY_NUMBER", "103 / 112"))
    database_url: str = field(
        default_factory=lambda: _env("TRIAGE_DATABASE_URL", f"sqlite+aiosqlite:///{ROOT / 'triage.db'}"))
    # Empty outside prod = random per-process key.
    jwt_secret: str = field(default_factory=lambda: _env("TRIAGE_JWT_SECRET", ""))
    jwt_ttl_minutes: int = field(default_factory=lambda: int(_env_float("TRIAGE_JWT_TTL_MINUTES", 480)))
    seed_demo_users: bool = field(default_factory=lambda: _env_bool("TRIAGE_SEED_DEMO", True))
    demo_password: str = field(default_factory=lambda: _env("TRIAGE_DEMO_PASSWORD", "demo1234"))
    # Requests per IP per minute on public endpoints.
    public_rate_limit: int = field(default_factory=lambda: int(_env_float("TRIAGE_PUBLIC_RATE_LIMIT", 30)))
    cors_origins: Tuple[str, ...] = field(
        default_factory=lambda: _env_list("TRIAGE_CORS_ORIGINS", "http://localhost:5173"))
    # Seconds before an unacknowledged alert escalates.
    ack_timeouts: Dict[str, float] = field(default_factory=lambda: {
        "CRITICAL": _env_float("TRIAGE_ACK_TIMEOUT_CRITICAL", 60),
        "HIGH": _env_float("TRIAGE_ACK_TIMEOUT_HIGH", 300),
        "NORMAL": _env_float("TRIAGE_ACK_TIMEOUT_NORMAL", 1800),
    })
    escalation_check_interval: float = field(
        default_factory=lambda: _env_float("TRIAGE_ESCALATION_INTERVAL", 5))
    # Unanswered calls required before a request may be closed as "could not reach the patient".
    min_contact_attempts: int = field(default_factory=lambda: int(_env_float("TRIAGE_MIN_CONTACT_ATTEMPTS", 3)))
    webhook_url: Optional[str] = field(default_factory=lambda: os.environ.get("TRIAGE_ALERT_WEBHOOK_URL"))
    # Optional Telegram paging: a bot token, and "STAFF_ID=chat_id" pairs for the clinicians who pressed Start.
    telegram_bot_token: Optional[str] = field(default_factory=lambda: os.environ.get("TRIAGE_TELEGRAM_BOT_TOKEN"))
    telegram_chat_ids: Dict[str, str] = field(
        default_factory=lambda: parse_chat_ids(os.environ.get("TRIAGE_TELEGRAM_CHAT_IDS", "")))
    # Connect Telegram: the bot's username (else asked from Telegram once) and whether to poll for /start messages.
    telegram_bot_username: Optional[str] = field(
        default_factory=lambda: os.environ.get("TRIAGE_TELEGRAM_BOT_USERNAME") or None)
    telegram_poll: bool = field(default_factory=lambda: _env_bool("TRIAGE_TELEGRAM_POLL", True))
    # Where staff open the dashboard, for links in pages (e.g. https://shtap.doq.am).
    public_url: str = field(default_factory=lambda: _env("TRIAGE_PUBLIC_URL", "http://localhost:8000"))
    frontend_dist: Path = field(
        default_factory=lambda: Path(_env("TRIAGE_FRONTEND_DIST", str(ROOT / "frontend" / "dist"))))
    log_level: str = field(default_factory=lambda: _env("TRIAGE_LOG_LEVEL", "INFO"))
    def resolved_jwt_secret(self) -> str:
        return self.jwt_secret or _EPHEMERAL_SECRET

    def validate(self) -> None:
        """Fail fast on configurations that are unsafe in production."""
        if self.env != "prod":
            if not self.jwt_secret:
                log.warning("TRIAGE_JWT_SECRET not set: using an ephemeral key (dev only)")
            return
        problems = []
        if len(self.jwt_secret) < 32:
            problems.append("TRIAGE_JWT_SECRET must be set to at least 32 characters")
        if self.seed_demo_users:
            problems.append("TRIAGE_SEED_DEMO must be false in prod (demo accounts have known passwords)")
        if self.database_url.startswith("sqlite") and ":memory:" in self.database_url:
            problems.append("an in-memory database loses all clinical records on restart")
        if problems:
            raise ConfigurationError("; ".join(problems))


_EPHEMERAL_SECRET = secrets.token_urlsafe(48)


def parse_chat_ids(raw: str) -> Dict[str, str]:
    """"N-01=123456, D-01=-100789" → {"N-01": "123456", "D-01": "-100789"}; malformed pairs are skipped."""
    pairs = (item.split("=", 1) for item in raw.split(",") if "=" in item)
    return {staff.strip(): chat.strip() for staff, chat in pairs if staff.strip() and chat.strip()}
