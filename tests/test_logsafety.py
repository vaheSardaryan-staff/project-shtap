"""The bot token must never reach a log line (app/core/logsafety.py)."""
from __future__ import annotations

import io
import logging
from datetime import timedelta

import httpx
import pytest

from app.core import logsafety
from app.domain.alerts import utcnow
from app.orchestration.telegram import TelegramBot

# A dummy bot ID with the real token shape (digits, colon, 30+ URL-safe characters), so the redaction pattern applies.
TOKEN = "123456789:AAH-test-token-of-the-right-shape-0123456789"


@pytest.fixture()
def captured():
    """A root handler at INFO, as on the server, and the logging state restored afterwards."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    root = logging.getLogger()
    old_root, old_levels = root.level, {n: logging.getLogger(n).level for n in ("httpx", "httpcore")}
    # Start clean: an app created earlier in this process may already have installed the filter.
    removed = [(h, f) for h in root.handlers for f in h.filters if isinstance(f, logsafety.RedactSecrets)]
    for h, f in removed:
        h.removeFilter(f)
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    for name in old_levels:
        logging.getLogger(name).setLevel(logging.NOTSET)
    yield stream
    root.removeHandler(handler)
    for h, f in removed:
        h.addFilter(f)
    root.setLevel(old_root)
    for name, level in old_levels.items():
        logging.getLogger(name).setLevel(level)


def ok(request):
    return httpx.Response(200, json={"ok": True, "result": {"username": "shtap_test_bot"}})


@pytest.mark.asyncio
async def test_without_the_fix_httpx_would_log_the_token(captured):
    """Why the fix exists: httpx writes the request URL, which contains the token, at INFO."""
    await TelegramBot(TOKEN, transport=httpx.MockTransport(ok)).username()
    assert TOKEN in captured.getvalue()


@pytest.mark.asyncio
async def test_with_the_fix_no_log_line_contains_the_token(captured):
    logsafety.install()
    await TelegramBot(TOKEN, transport=httpx.MockTransport(ok)).username()
    logging.getLogger("some.library").warning("calling https://api.telegram.org/bot%s/getMe failed", TOKEN)
    logging.getLogger("httpx").warning("POST https://api.telegram.org/bot%s/sendMessage", TOKEN)
    text = captured.getvalue()
    assert TOKEN not in text and "bot<redacted>/getMe" in text and "bot<redacted>/sendMessage" in text
    assert "HTTP Request" not in text                                # httpx request lines are off
    logsafety.install()                                              # idempotent: one filter per handler
    assert sum(isinstance(f, logsafety.RedactSecrets) for f in logging.getLogger().handlers[-1].filters) == 1


def test_messages_without_tokens_are_untouched():
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "alert %s for %s", ("ALR-1", "D-01"), None)
    assert logsafety.RedactSecrets().filter(record) and record.getMessage() == "alert ALR-1 for D-01"


@pytest.mark.asyncio
async def test_stale_bot_messages_get_no_reply(repos):
    """A /start queued while Shtap was down (older than any link) is ignored, not answered."""
    from app.orchestration.telegram import LINK_TTL, TelegramLinks
    from app.persistence.repositories import SqlTelegramLinkRepository

    sent = []

    def record(request):
        sent.append(request)
        return httpx.Response(200, json={"ok": True, "result": {}})

    links = TelegramLinks(SqlTelegramLinkRepository(repos.db), repos.staff, repos.audit,
                          TelegramBot(TOKEN, transport=httpx.MockTransport(record)), bot_username="b")
    old = int((utcnow() - LINK_TTL - timedelta(minutes=1)).timestamp())
    await links.handle_update({"update_id": 1, "message": {"date": old, "text": "/start",
                                                           "chat": {"id": 1, "type": "private"}}})
    assert sent == []
    await links.handle_update({"update_id": 2, "message": {"date": int(utcnow().timestamp()), "text": "/start",
                                                           "chat": {"id": 1, "type": "private"}}})
    assert len(sent) == 1
