"""Log hygiene: secrets never reach a log line.

Telegram puts the bot token in the request URL (``https://api.telegram.org/bot<token>/sendMessage``), and the
``httpx`` client logs every request URL at INFO. Two defences, because one misconfiguration should not leak:

1. ``httpx`` and ``httpcore`` log at WARNING only, so per-request lines are never written;
2. a filter on every handler masks anything shaped like a bot token, whichever library logged it.
"""
from __future__ import annotations

import logging
import re

BOT_TOKEN = re.compile(r"\d{6,12}:[A-Za-z0-9_-]{30,}")
_NOISY = ("httpx", "httpcore")
_HANDLER_LOGGERS = ("", "uvicorn", "uvicorn.error", "uvicorn.access")


class RedactSecrets(logging.Filter):
    """Replaces bot tokens in a record's final message with ``<redacted>``."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # pragma: no cover - a malformed record is left to the handler
            return True
        if BOT_TOKEN.search(message):
            record.msg = BOT_TOKEN.sub("<redacted>", message)
            record.args = None
        return True


def install() -> None:
    """Quiet the HTTP client's request logging and add the redacting filter to every handler (idempotent)."""
    for name in _NOISY:
        logging.getLogger(name).setLevel(logging.WARNING)
    for name in _HANDLER_LOGGERS:
        for handler in logging.getLogger(name).handlers:
            if not any(isinstance(f, RedactSecrets) for f in handler.filters):
                handler.addFilter(RedactSecrets())
