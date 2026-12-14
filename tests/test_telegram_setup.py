"""scripts/telegram_setup.py: bot check, chat discovery and test page, without ever showing the token."""
from __future__ import annotations

import json

import httpx
import pytest

from scripts.telegram_setup import run

TOKEN = "987654:SECRET-setup-token"


def telegram(updates=(), status=200, ok=True):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        method = request.url.path.rsplit("/", 1)[-1]
        body = json.loads(request.content) if request.content else {}
        calls.append((method, body))
        if not ok:
            return httpx.Response(status, json={"ok": False, "description": "Unauthorized"})
        result = {"getMe": {"username": "shtap_demo_bot", "first_name": "Shtap"},
                  "getUpdates": list(updates), "sendMessage": {"message_id": 1}}[method]
        return httpx.Response(200, json={"ok": True, "result": result})
    return httpx.MockTransport(handler), calls


@pytest.fixture()
def token_file(tmp_path):
    path = tmp_path / "token"
    path.write_text(TOKEN + "\n", encoding="utf-8")
    return str(path)


def go(argv, transport):
    lines = []
    code = run(argv, out=lines.append, transport=transport)
    text = "\n".join(lines)
    assert TOKEN not in text
    return code, text


def test_lists_the_chats_that_pressed_start(token_file):
    updates = [
        {"message": {"chat": {"id": 111, "type": "private", "first_name": "Vahe", "username": "vahe"}}},
        {"message": {"chat": {"id": 111, "type": "private", "first_name": "Vahe", "username": "vahe"}}},
        {"message": {"chat": {"id": 222, "type": "private", "first_name": "Ani", "last_name": "H"}}},
        {"message": {"chat": {"id": -5, "type": "group", "title": "Clinic"}}},
    ]
    transport, _ = telegram(updates)
    code, text = go(["--token-file", token_file], transport)
    assert code == 0 and "@shtap_demo_bot" in text
    assert "111  Vahe @vahe" in text and "222  Ani H" in text and "Clinic" not in text
    assert "TRIAGE_TELEGRAM_CHAT_IDS=D-01=111" in text


def test_explains_what_to_do_when_nobody_pressed_start(token_file):
    transport, _ = telegram([])
    code, text = go(["--token-file", token_file], transport)
    assert code == 1 and "https://t.me/shtap_demo_bot" in text


def test_sends_a_test_page_without_patient_details(token_file):
    transport, calls = telegram()
    code, text = go(["--token-file", token_file, "--test", "111"], transport)
    assert code == 0 and "Test page sent to chat 111" in text
    method, body = calls[-1]
    assert method == "sendMessage" and body["chat_id"] == "111" and "never sent" in body["text"]


def test_a_wrong_token_is_reported_without_showing_it(token_file):
    transport, _ = telegram(ok=False, status=401)
    code, text = go(["--token-file", token_file], transport)
    assert code == 2 and "HTTP 401" in text and "check the token" in text


def test_unreachable_and_missing_token(token_file, monkeypatch, tmp_path):
    def down(request):
        raise httpx.ConnectError("no network", request=request)

    code, text = go(["--token-file", token_file], httpx.MockTransport(down))
    assert code == 2 and "unreachable (ConnectError)" in text
    monkeypatch.delenv("TRIAGE_TELEGRAM_BOT_TOKEN", raising=False)
    code, text = go([], httpx.MockTransport(down))
    assert code == 2 and "no token" in text
    code, text = go(["--token-file", str(tmp_path / "missing")], httpx.MockTransport(down))
    assert code == 2
