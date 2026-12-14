"""Connect Telegram: one-time codes, /start and /stop, the poller, paging the linked chat, and the API."""
from __future__ import annotations

import json
from datetime import timedelta

import httpx
import pytest
import pytest_asyncio
from fastapi.testclient import TestClient

from app.domain.alerts import Alert, AlertPriority, utcnow
from app.main import create_app
from app.orchestration.notifications import TelegramChannel
from app.orchestration.staff import DEFAULT_ROSTER
from app.orchestration.telegram import TelegramBot, TelegramError, TelegramLinks, TelegramPoller, _hash
from app.persistence.repositories import SqlTelegramLinkRepository
from tests.conftest import DEMO_PASSWORD, make_settings

TOKEN = "555:SECRET-link-token"
CHAT = {"id": 4242, "type": "private", "first_name": "Vahe", "username": "vahe"}


class FakeTelegram:
    """A stand-in for api.telegram.org: records what the bot sends and serves queued updates."""

    def __init__(self):
        self.sent: list[dict] = []
        self.updates: list[dict] = []
        self.offsets: list = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        method = request.url.path.rsplit("/", 1)[-1]
        body = json.loads(request.content) if request.content else {}
        if method == "getMe":
            result = {"username": "shtap_test_bot"}
        elif method == "sendMessage":
            self.sent.append(body)
            result = {"message_id": len(self.sent)}
        elif method == "getUpdates":
            self.offsets.append(body.get("offset"))
            result, self.updates = self.updates, []
        else:  # pragma: no cover
            return httpx.Response(404, json={"ok": False})
        return httpx.Response(200, json={"ok": True, "result": result})

    def bot(self) -> TelegramBot:
        return TelegramBot(TOKEN, transport=httpx.MockTransport(self.handler))


def start(text: str, chat=CHAT, update_id: int = 1) -> dict:
    return {"update_id": update_id, "message": {"chat": chat, "text": text}}


@pytest.fixture()
def telegram():
    return FakeTelegram()


@pytest_asyncio.fixture()
async def links(repos, telegram):
    return TelegramLinks(SqlTelegramLinkRepository(repos.db), repos.staff, repos.audit, telegram.bot(),
                         fallback={"N-02": "777"})


def code_of(url: str) -> str:
    assert url.startswith("https://t.me/shtap_test_bot?start=")
    return url.split("start=", 1)[1]


class TestLinking:
    @pytest.mark.asyncio
    async def test_start_with_a_fresh_code_links_the_chat(self, links, telegram, repos):
        url, expires = await links.create_link("D-01", actor="dr.grigoryan")
        code = code_of(url)
        assert len(code) >= 32 and expires > utcnow() + timedelta(minutes=9)
        await links.handle_update(start(f"/start {code}"))
        link = await links.link_for("D-01")
        assert link.chat_id == "4242" and link.display == "Vahe @vahe"
        assert await links.chat_for("D-01") == "4242"
        assert "Connected. Shtap alerts for Dr. S. Grigoryan (ED physician) will come here" in telegram.sent[-1]["text"]
        assert "never patient details" in telegram.sent[-1]["text"]
        actions = [e.action for e in await repos.audit.list(entity_id="D-01")]
        assert "telegram.link_requested" in actions and "telegram.linked" in actions

    @pytest.mark.asyncio
    async def test_only_a_hash_of_the_code_is_stored(self, links, repos):
        code = code_of((await links.create_link("D-01", actor="x"))[0])
        store = SqlTelegramLinkRepository(repos.db)
        assert await store.pop_code(code) is None                    # the raw code is not a key
        assert (await store.pop_code(_hash(code)))[0] == "D-01"

    @pytest.mark.asyncio
    async def test_a_code_works_once(self, links, telegram):
        code = code_of((await links.create_link("D-01", actor="x"))[0])
        await links.handle_update(start(f"/start {code}"))
        other = {**CHAT, "id": 9999, "username": "someone_else"}
        await links.handle_update(start(f"/start {code}", chat=other))
        assert (await links.link_for("D-01")).chat_id == "4242"
        assert "not valid or has expired" in telegram.sent[-1]["text"]

    @pytest.mark.asyncio
    async def test_a_new_code_cancels_the_previous_one(self, links, telegram):
        old = code_of((await links.create_link("D-01", actor="x"))[0])
        new = code_of((await links.create_link("D-01", actor="x"))[0])
        await links.handle_update(start(f"/start {old}"))
        assert await links.link_for("D-01") is None
        await links.handle_update(start(f"/start {new}"))
        assert await links.link_for("D-01") is not None

    @pytest.mark.asyncio
    async def test_an_expired_code_is_refused(self, links, repos, telegram):
        await SqlTelegramLinkRepository(repos.db).replace_code("D-01", _hash("old-code"), utcnow() - timedelta(seconds=1))
        await links.handle_update(start("/start old-code"))
        assert await links.link_for("D-01") is None and "expired" in telegram.sent[-1]["text"]

    @pytest.mark.asyncio
    async def test_start_without_a_code_and_other_messages_explain(self, links, telegram):
        await links.handle_update(start("/start"))
        assert "not valid" in telegram.sent[-1]["text"]
        await links.handle_update(start("hello"))
        assert "only sends Shtap alerts" in telegram.sent[-1]["text"]

    @pytest.mark.asyncio
    async def test_groups_and_empty_messages_are_ignored(self, links, telegram):
        await links.handle_update(start("/start x", chat={"id": -1, "type": "group", "title": "Clinic"}))
        await links.handle_update({"update_id": 2, "message": {"chat": CHAT}})
        await links.handle_update({"update_id": 3, "edited_message": {}})
        assert telegram.sent == []

    @pytest.mark.asyncio
    async def test_stop_unlinks_every_clinician_on_that_chat(self, links, telegram, repos):
        for staff_id in ("D-01", "N-01"):
            await links.handle_update(start(f"/start {code_of((await links.create_link(staff_id, actor='x'))[0])}"))
        await links.handle_update(start("/stop"))
        assert await links.link_for("D-01") is None and await links.link_for("N-01") is None
        assert telegram.sent[-1]["text"].startswith("Disconnected")
        await links.handle_update(start("/stop"))
        assert "not connected" in telegram.sent[-1]["text"]
        assert "telegram.unlinked" in [e.action for e in await repos.audit.list(entity_id="N-01")]

    @pytest.mark.asyncio
    async def test_disconnect_from_the_dashboard_says_goodbye(self, links, telegram):
        await links.handle_update(start(f"/start {code_of((await links.create_link('D-01', actor='x'))[0])}"))
        assert await links.unlink("D-01", actor="dr.grigoryan") is True
        assert telegram.sent[-1]["chat_id"] == "4242" and "Disconnected from Shtap" in telegram.sent[-1]["text"]
        assert await links.unlink("D-01", actor="dr.grigoryan") is False

    @pytest.mark.asyncio
    async def test_own_link_wins_over_the_administrators_mapping(self, links):
        assert await links.chat_for("N-02") == "777"                 # fallback from TRIAGE_TELEGRAM_CHAT_IDS
        await links.handle_update(start(f"/start {code_of((await links.create_link('N-02', actor='x'))[0])}"))
        assert await links.chat_for("N-02") == "4242"
        assert await links.chat_for("D-99") is None

    @pytest.mark.asyncio
    async def test_unknown_staff_cannot_ask_for_a_link(self, links):
        with pytest.raises(PermissionError):
            await links.create_link("X-00", actor="x")

    @pytest.mark.asyncio
    async def test_a_failing_reply_does_not_break_linking(self, repos):
        def down(request):
            raise httpx.ConnectError("offline", request=request)

        offline = TelegramLinks(SqlTelegramLinkRepository(repos.db), repos.staff, repos.audit,
                                TelegramBot(TOKEN, transport=httpx.MockTransport(down)), bot_username="b")
        code = code_of((await offline.create_link("D-01", actor="x"))[0].replace("t.me/b?", "t.me/shtap_test_bot?"))
        await offline.handle_update(start(f"/start {code}"))
        assert await offline.link_for("D-01") is not None


class TestBotClient:
    @pytest.mark.asyncio
    async def test_errors_never_show_the_token(self):
        def refuse(request):
            return httpx.Response(401, json={"ok": False, "description": "Unauthorized"})

        def garbage(request):
            return httpx.Response(502, text="<html>bad gateway</html>")

        for handler, message in ((refuse, "HTTP 401"), (garbage, "HTTP 502")):
            with pytest.raises(TelegramError) as err:
                await TelegramBot(TOKEN, transport=httpx.MockTransport(handler)).username()
            assert message in str(err.value) and TOKEN not in str(err.value) and err.value.__cause__ is None


class TestPoller:
    @pytest.mark.asyncio
    async def test_poll_once_handles_updates_and_confirms_them(self, links, telegram):
        code = code_of((await links.create_link("D-01", actor="x"))[0])
        telegram.updates = [start(f"/start {code}", update_id=10), start("hello", update_id=11)]
        poller = TelegramPoller(telegram.bot(), links, wait_seconds=0)
        assert await poller.poll_once() == 2
        assert await links.link_for("D-01") is not None
        assert await poller.poll_once() == 0
        assert telegram.offsets == [None, 12]                        # handled updates are not fetched again


class TestPagingTheLinkedChat:
    @pytest.mark.asyncio
    async def test_the_channel_pages_the_clinicians_own_chat(self, links, telegram):
        await links.handle_update(start(f"/start {code_of((await links.create_link('D-01', actor='x'))[0])}"))
        pages = FakeTelegram()
        channel = TelegramChannel(TOKEN, {}, "https://shtap.example", transport=httpx.MockTransport(pages.handler),
                                  links=links)
        alert = Alert(priority=AlertPriority.CRITICAL, title="t", summary="s", triage_level=1, assessment_id="A")
        await channel.send(alert, DEFAULT_ROSTER[2])                  # D-01
        await channel.send(alert, DEFAULT_ROSTER[4])                  # D-99: not linked, no mapping
        assert [m["chat_id"] for m in pages.sent] == ["4242"] and "CRITICAL alert" in pages.sent[0]["text"]


class TestApi:
    def test_status_without_telegram(self, client, login):
        assert client.get("/api/v1/telegram", headers=login()).json() == {
            "enabled": False, "can_link": False, "linked": False, "display": None, "linked_at": None}
        assert client.post("/api/v1/telegram/link", headers=login()).status_code == 404
        assert client.get("/api/v1/telegram").status_code == 401

    def test_connect_and_disconnect(self, telegram):
        settings = make_settings(telegram_bot_token=TOKEN, telegram_bot_username="shtap_test_bot", telegram_poll=False)
        with TestClient(create_app(settings)) as client:
            svc = client.app.state.services
            svc.telegram.bot = telegram.bot()                         # no real network in tests

            def login(user):
                r = client.post("/api/v1/auth/login", json={"username": user, "password": DEMO_PASSWORD})
                return {"Authorization": f"Bearer {r.json()['access_token']}"}

            doctor, admin = login("dr.grigoryan"), login("admin")
            assert client.get("/api/v1/telegram", headers=doctor).json()["can_link"] is True
            assert client.get("/api/v1/telegram", headers=admin).json()["can_link"] is False
            assert client.post("/api/v1/telegram/link", headers=admin).status_code == 403
            assert client.delete("/api/v1/telegram/link", headers=doctor).status_code == 404

            body = client.post("/api/v1/telegram/link", headers=doctor).json()
            code = code_of(body["url"])
            client.portal.call(svc.telegram.handle_update, start(f"/start {code}"))
            status = client.get("/api/v1/telegram", headers=doctor).json()
            assert status["linked"] is True and status["display"] == "Vahe @vahe" and "4242" not in json.dumps(status)

            assert client.delete("/api/v1/telegram/link", headers=doctor).status_code == 204
            assert client.get("/api/v1/telegram", headers=doctor).json()["linked"] is False
            assert telegram.sent[-1]["text"].startswith("Disconnected from Shtap")

    def test_poller_is_started_only_when_wanted(self):
        from app.container import build_services
        assert build_services(make_settings(telegram_bot_token=TOKEN)).telegram_poller is not None
        assert build_services(make_settings(telegram_bot_token=TOKEN, telegram_poll=False)).telegram_poller is None
        assert build_services(make_settings()).telegram is None
