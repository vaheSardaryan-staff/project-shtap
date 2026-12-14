"""Connect Telegram: each clinician links their own Telegram from the dashboard, with a one-time code.

The flow (Telegram "deep linking"):

1. A signed-in clinician presses *Connect Telegram*. ``create_link`` makes a random code, stores only its
   SHA-256 hash with a 10-minute expiry, and returns ``https://t.me/<bot>?start=<code>`` (also as a QR code
   in the dashboard, so a computer screen can hand it to a phone).
2. Telegram opens the clinic's bot and the clinician presses *Start*, which sends ``/start <code>`` to the bot.
3. ``TelegramPoller`` fetches that message (long polling: outbound requests only, so it works behind nginx and
   on a laptop, with no public webhook) and ``handle_update`` redeems the code: single use, unexpired, bound
   to the clinician who asked for it. The bot replies in the chat; the dashboard shows the Telegram name it
   was linked to, so the clinician can check it is theirs. ``/stop`` in the chat, or *Disconnect* on the
   dashboard, removes the link.

Privacy and security: codes are random (192 bits), single use, short-lived and stored hashed; pages carry no
patient details (``TelegramChannel``); acknowledging still needs the signed-in dashboard; every link and
unlink is audited; the bot token is never written to a log or an error message.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import secrets
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from app.domain.alerts import utcnow
from app.domain.ports import AuditLog, StaffRepository, TelegramLinkRepository
from app.domain.staff import AuditEvent, StaffMember, TelegramLink

log = logging.getLogger("telegram")

LINK_TTL = timedelta(minutes=10)


class TelegramError(RuntimeError):
    """A failed Bot API call, described without the token."""


class TelegramBot:
    """The few Bot API calls Shtap needs. The token lives in the URL, so errors are re-raised without it."""
    API = "https://api.telegram.org"

    def __init__(self, token: str, transport: Optional[Any] = None):
        self._token = token
        self._transport = transport

    async def call(self, method: str, http_timeout: float = 10.0, **params: Any) -> Any:
        import httpx

        try:
            async with httpx.AsyncClient(timeout=http_timeout, transport=self._transport) as client:
                r = await client.post(f"{self.API}/bot{self._token}/{method}", json=params)
        except httpx.HTTPError as exc:
            raise TelegramError(f"Telegram unreachable ({type(exc).__name__})") from None
        try:
            body = r.json()
        except ValueError:
            body = {}
        if r.status_code != 200 or not body.get("ok"):
            raise TelegramError(f"Telegram refused {method} (HTTP {r.status_code})")
        return body.get("result")

    async def username(self) -> str:
        return str((await self.call("getMe"))["username"])

    async def updates(self, offset: Optional[int], wait_seconds: int) -> List[Dict[str, Any]]:
        """Long poll: Telegram holds the request up to ``wait_seconds`` until a message arrives."""
        params: Dict[str, Any] = {"timeout": wait_seconds, "allowed_updates": ["message"]}
        if offset is not None:
            params["offset"] = offset
        return list(await self.call("getUpdates", http_timeout=wait_seconds + 10, **params) or [])

    async def send(self, chat_id: str, text: str) -> None:
        await self.call("sendMessage", chat_id=chat_id, text=text, disable_web_page_preview=True)


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def _display(chat: Dict[str, Any]) -> str:
    name = " ".join(filter(None, [chat.get("first_name"), chat.get("last_name")])) or "Telegram user"
    return f"{name} @{chat['username']}" if chat.get("username") else name


class TelegramLinks:
    """Linking clinicians to their Telegram chats, and finding the chat to page."""

    def __init__(self, repo: TelegramLinkRepository, staff: StaffRepository, audit: AuditLog, bot: TelegramBot,
                 bot_username: Optional[str] = None, fallback: Optional[Dict[str, str]] = None):
        self.repo = repo
        self.staff = staff
        self.audit = audit
        self.bot = bot
        self._username = bot_username
        # Chats configured by an administrator (TRIAGE_TELEGRAM_CHAT_IDS), used when a clinician has not linked.
        self.fallback = dict(fallback or {})

    async def bot_username(self) -> str:
        if self._username is None:
            self._username = await self.bot.username()
        return self._username

    async def create_link(self, staff_id: str, actor: str) -> Tuple[str, datetime]:
        """A fresh one-time deep link for this clinician; any earlier one stops working."""
        if await self.staff.get(staff_id) is None:
            raise PermissionError(f"Unknown staff member {staff_id}")
        code = secrets.token_urlsafe(24)            # 32 URL-safe characters; Telegram allows up to 64
        expires = utcnow() + LINK_TTL
        await self.repo.replace_code(staff_id, _hash(code), expires)
        await self.audit.record(AuditEvent(actor, "telegram.link_requested", "staff", staff_id,
                                           f"expires {expires:%H:%M} UTC"))
        return f"https://t.me/{await self.bot_username()}?start={code}", expires

    async def link_for(self, staff_id: str) -> Optional[TelegramLink]:
        return await self.repo.get(staff_id)

    async def chat_for(self, staff_id: str) -> Optional[str]:
        """Where to page this clinician: their own link first, then an administrator's mapping."""
        link = await self.repo.get(staff_id)
        return link.chat_id if link else self.fallback.get(staff_id)

    async def redeem(self, code: str, chat_id: str, display: str) -> Optional[StaffMember]:
        """Link the chat to whoever asked for this code. None if the code is unknown, used or expired."""
        found = await self.repo.pop_code(_hash(code))
        if found is None:
            return None
        staff_id, expires = found
        member = await self.staff.get(staff_id)
        if member is None or expires < utcnow():
            return None
        await self.repo.link(TelegramLink(staff_id, chat_id, display, utcnow()))
        await self.audit.record(AuditEvent("telegram", "telegram.linked", "staff", staff_id, display))
        return member

    async def unlink(self, staff_id: str, actor: str) -> bool:
        link = await self.repo.unlink(staff_id)
        if link is None:
            return False
        await self.audit.record(AuditEvent(actor, "telegram.unlinked", "staff", staff_id, link.display))
        await self._tell(link.chat_id, "Disconnected from Shtap on the dashboard: no more alerts will come here.")
        return True

    async def handle_update(self, update: Dict[str, Any]) -> None:
        """React to one message sent to the bot: /start <code>, /stop, or anything else."""
        message = update.get("message") or {}
        chat = message.get("chat") or {}
        text = (message.get("text") or "").strip()
        if chat.get("type") != "private" or not text:
            return
        sent = message.get("date")
        if isinstance(sent, (int, float)) and utcnow().timestamp() - sent > LINK_TTL.total_seconds():
            return       # older than any valid link (e.g. queued while Shtap was down): no stale reply
        chat_id = str(chat["id"])
        if text.split()[0] == "/start":
            parts = text.split(maxsplit=1)
            member = await self.redeem(parts[1].strip(), chat_id, _display(chat)) if len(parts) == 2 else None
            reply = (f"Connected. Shtap alerts for {member.name} will come here: the priority, the time left and a "
                     "link only, never patient details. Send /stop to disconnect." if member else
                     "This link is not valid or has expired. In Shtap, open the dashboard and press "
                     "Connect Telegram to get a new one.")
        elif text.split()[0] == "/stop":
            unlinked = await self.repo.unlink_chat(chat_id)
            for staff_id in unlinked:
                await self.audit.record(AuditEvent("telegram", "telegram.unlinked", "staff", staff_id, "/stop"))
            reply = ("Disconnected: no more Shtap alerts will come here." if unlinked
                     else "This chat is not connected to Shtap.")
        else:
            reply = ("This bot only sends Shtap alerts. To connect, press Connect Telegram on your Shtap "
                     "dashboard. Send /stop to disconnect.")
        await self._tell(chat_id, reply)

    async def _tell(self, chat_id: str, text: str) -> None:
        try:
            await self.bot.send(chat_id, text)
        except TelegramError as exc:
            log.warning("could not reply in Telegram: %s", exc)


class TelegramPoller:
    """Fetches messages for the bot with long polling and hands them to ``TelegramLinks``."""

    def __init__(self, bot: TelegramBot, links: TelegramLinks, wait_seconds: int = 25):
        self.bot = bot
        self.links = links
        self.wait_seconds = wait_seconds
        self._offset: Optional[int] = None
        self._task: Optional[asyncio.Task] = None

    async def poll_once(self) -> int:
        """One getUpdates round; returns how many updates were handled."""
        updates = await self.bot.updates(self._offset, self.wait_seconds)
        for update in updates:
            self._offset = int(update["update_id"]) + 1      # confirmed: Telegram will not send it again
            try:
                await self.links.handle_update(update)
            except Exception:  # pragma: no cover - one bad update must not stop the bot
                log.exception("could not handle a Telegram update")
        return len(updates)

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="telegram-poller")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None

    async def _run(self) -> None:  # pragma: no cover - the loop around poll_once, which is tested
        delay = 1.0
        while True:
            try:
                await self.poll_once()
                delay = 1.0
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.warning("Telegram polling paused for %.0f s: %s", delay, exc)
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60.0)
