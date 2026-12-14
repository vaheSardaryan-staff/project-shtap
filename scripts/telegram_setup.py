"""Set up Telegram paging: check the bot, list who pressed Start, and send a test page.

    python -m scripts.telegram_setup --token-file ~/.shtap_telegram_token              # bot + chats
    python -m scripts.telegram_setup --token-file ~/.shtap_telegram_token --test 12345  # test message

1. In Telegram, open @BotFather, send /newbot, choose a name and a username ending in "bot", and keep
   the token it gives you (it is a password: save it to a file, never in the repository).
2. Each clinician opens the bot and presses Start (a bot cannot message anyone who has not).
3. Run this script: it lists their chat IDs, ready for TRIAGE_TELEGRAM_CHAT_IDS.

The token is read from --token-file or TRIAGE_TELEGRAM_BOT_TOKEN and is never printed, logged or shown in
an error message.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import httpx

API = "https://api.telegram.org"
TEST_TEXT = ("Shtap test page: Telegram paging works for this chat.\n"
             "Real pages say only the priority, the time left, a link and an alert reference. "
             "Patient details are never sent here.")


class TelegramSetupError(RuntimeError):
    """A failed Telegram call, described without the token."""


class Bot:
    def __init__(self, token: str, transport: Optional[httpx.BaseTransport] = None):
        self._token = token
        self._client = httpx.Client(timeout=10.0, transport=transport)

    def call(self, method: str, **params: Any) -> Any:
        try:
            r = self._client.post(f"{API}/bot{self._token}/{method}", json=params or None)
        except httpx.HTTPError as exc:
            raise TelegramSetupError(f"Telegram unreachable ({type(exc).__name__})") from None
        body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code != 200 or not body.get("ok"):
            hint = " (check the token)" if r.status_code in (401, 404) else ""
            raise TelegramSetupError(f"Telegram refused {method}: HTTP {r.status_code} "
                                     f"{body.get('description', '')}{hint}".rstrip())
        return body["result"]

    def chats(self) -> List[Dict[str, Any]]:
        """Private chats that have messaged the bot (pressed Start), newest last, one entry each."""
        seen: Dict[int, Dict[str, Any]] = {}
        for update in self.call("getUpdates"):
            message = update.get("message") or update.get("my_chat_member") or {}
            chat = message.get("chat")
            if chat and chat.get("type") == "private":
                seen[chat["id"]] = chat
        return list(seen.values())


def read_token(token_file: Optional[str]) -> str:
    if token_file:
        token = Path(token_file).expanduser().read_text(encoding="utf-8").strip()
    else:
        token = os.environ.get("TRIAGE_TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise TelegramSetupError("no token: pass --token-file or set TRIAGE_TELEGRAM_BOT_TOKEN")
    return token


def run(argv: List[str], out: Callable[[str], None] = print,
        transport: Optional[httpx.BaseTransport] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m scripts.telegram_setup", description=__doc__.split("\n")[0])
    ap.add_argument("--token-file", help="file holding the bot token (kept out of the repository)")
    ap.add_argument("--test", metavar="CHAT_ID", help="send a test page to this chat")
    args = ap.parse_args(argv)
    try:
        bot = Bot(read_token(args.token_file), transport)
        me = bot.call("getMe")
        out(f"Bot: @{me['username']} ({me['first_name']})")
        if args.test:
            bot.call("sendMessage", chat_id=args.test, text=TEST_TEXT)
            out(f"Test page sent to chat {args.test}.")
            return 0
        chats = bot.chats()
        if not chats:
            out(f"Nobody has pressed Start yet. Open https://t.me/{me['username']} in Telegram, press Start, "
                "and run this again.")
            return 1
        out("Chats that pressed Start:")
        for chat in chats:
            name = " ".join(filter(None, [chat.get("first_name"), chat.get("last_name")]))
            handle = f" @{chat['username']}" if chat.get("username") else ""
            out(f"  {chat['id']:>14}  {name}{handle}")
        out("Map each clinician's staff ID to their chat, e.g. "
            f"TRIAGE_TELEGRAM_CHAT_IDS=D-01={chats[0]['id']},N-01=<chat id>")
        return 0
    except (TelegramSetupError, OSError) as exc:
        out(f"Error: {exc}")
        return 2


def main() -> None:
    sys.exit(run(sys.argv[1:]))


if __name__ == "__main__":
    main()
