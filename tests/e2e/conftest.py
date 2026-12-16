"""Browser end-to-end fixtures: a real server (built frontend, temp DB, fast escalation) + Chromium."""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Iterator

import pytest

# Locally a missing Playwright or frontend build skips the browser suite. In CI (GitHub Actions sets CI=true) both
# fail instead, so the e2e job can never pass with nothing run; CI's backend job leaves tests/e2e out (--ignore).
IN_CI = os.environ.get("CI", "").lower() in ("1", "true")

try:
    from playwright import sync_api as playwright_api
except ImportError:
    if IN_CI:
        raise
    pytest.skip("playwright not installed (make install-e2e)", allow_module_level=True)

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "frontend" / "dist" / "index.html"
PASSWORD = "demo1234"

pytestmark = pytest.mark.e2e


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def server() -> Iterator[str]:
    external = os.environ.get("E2E_BASE_URL")
    if external:   # e.g. the Docker/PostgreSQL stack, started with short ack timeouts
        yield external.rstrip("/")
        return
    if not DIST.is_file():
        reason = "frontend not built (npm --prefix frontend run build)"
        if IN_CI:
            pytest.fail(reason, pytrace=False)
        pytest.skip(reason)
    port = _free_port()
    db = Path(tempfile.mkdtemp(prefix="triage-e2e-")) / "e2e.db"
    env = {**os.environ,
           "TRIAGE_DATABASE_URL": f"sqlite+aiosqlite:///{db}",
           "TRIAGE_JWT_SECRET": "e2e-secret-" + "x" * 32,
           "TRIAGE_DEMO_PASSWORD": PASSWORD,
           "TRIAGE_ACK_TIMEOUT_CRITICAL": "4", "TRIAGE_ACK_TIMEOUT_HIGH": "4", "TRIAGE_ACK_TIMEOUT_NORMAL": "4",
           "TRIAGE_ESCALATION_INTERVAL": "1",
           "TRIAGE_PUBLIC_RATE_LIMIT": "100000",
           "TRIAGE_LOG_LEVEL": "WARNING"}
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)],
                            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    base = f"http://127.0.0.1:{port}"
    for _ in range(120):
        try:
            urllib.request.urlopen(base + "/health", timeout=1)
            break
        except OSError as exc:
            if proc.poll() is not None:
                raise RuntimeError(proc.stderr.read().decode() if proc.stderr else "server died") from exc
            time.sleep(0.25)
    else:
        proc.kill()
        raise RuntimeError("server did not start")
    yield base
    proc.terminate()
    proc.wait(timeout=10)


@pytest.fixture(scope="session")
def browser() -> Iterator["playwright_api.Browser"]:
    with playwright_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


class Errors(list):
    """Collects uncaught page errors and console errors (ignoring expected network failures)."""


@pytest.fixture()
def page_factory(browser, server):
    contexts = []
    errors = Errors()

    def make(width: int = 1440, height: int = 900, scheme: str = "light", **kw):
        ctx = browser.new_context(viewport={"width": width, "height": height}, color_scheme=scheme,
                                  base_url=server, **kw)
        contexts.append(ctx)
        page = ctx.new_page()
        page.set_default_timeout(10_000)
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: m.type == "error"
                and "Failed to load resource" not in m.text and "net::ERR" not in m.text
                and errors.append(f"console: {m.text}"))
        return page

    make.errors = errors  # type: ignore[attr-defined]
    yield make
    for ctx in contexts:
        ctx.close()
    assert not errors, f"browser errors: {errors}"


@pytest.fixture()
def page(page_factory):
    return page_factory()


def login(page, username: str) -> None:
    page.goto("/login")
    page.get_by_label("Username").fill(username)
    page.locator("input[type=password]").fill(PASSWORD)
    page.get_by_role("button", name="Sign in").click()
    playwright_api.expect(page).to_have_url(re.compile(r".*/staff$"))


def api(server: str, path: str, body=None, token: str | None = None, method: str | None = None):
    req = urllib.request.Request(server + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req) as r:
        return json.load(r)


def token(server: str, username: str) -> str:
    return api(server, "/api/v1/auth/login", {"username": username, "password": PASSWORD})["access_token"]


def set_duty(server: str, staff_id: str, on: bool) -> None:
    api(server, f"/api/v1/staff/{staff_id}", {"on_duty": on}, token(server, "admin"), method="PATCH")
