"""Behind nginx, a client cannot dodge the public rate limit by writing its own X-Forwarded-For (deploy/ovh).

The app is wrapped in uvicorn's ProxyHeadersMiddleware with the trusted-proxy value deploy.sh starts the container
with, and requests arrive from the peer nginx's connection comes from (the Docker bridge gateway or 127.0.0.1).
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app.main import create_app
from tests.conftest import make_settings

API = "/api/v1"
DEPLOY = Path(__file__).resolve().parents[1] / "deploy" / "ovh"
LIMIT = 2
PEERS = ["172.17.0.1", "127.0.0.1"]   # Docker's default bridge gateway (published port) and loopback


def trusted_proxies() -> str:
    """Read from deploy.sh, so the test and the deployed container cannot drift apart."""
    found = re.findall(r"^TRUSTED_PROXIES='([^']+)'$", (DEPLOY / "deploy.sh").read_text(), re.MULTILINE)
    assert len(found) == 1 and "*" not in found[0], found
    return found[0]


def behind_nginx(peer: str, trusted: str) -> TestClient:
    app = ProxyHeadersMiddleware(create_app(make_settings(public_rate_limit=LIMIT)), trusted_hosts=trusted)
    return TestClient(app, client=(peer, 40000))


def triage_codes(client: TestClient, forwarded_for: list[str]) -> list[int]:
    return [client.post(f"{API}/triage", json={"text": "cough"}, headers={"X-Forwarded-For": xff}).status_code
            for xff in forwarded_for]


def spoofed(real: str, n: int = LIMIT + 3) -> list[str]:
    """What nginx's $proxy_add_x_forwarded_for sends: a different client-written entry each time, then the real IP."""
    return [f"198.51.100.{i}, {real}" for i in range(n)]


@pytest.mark.parametrize("peer", PEERS)
def test_forged_leftmost_entries_do_not_escape_the_limit(peer):
    """The live nginx site appends to X-Forwarded-For; the client is still the rightmost, nginx-written entry."""
    with behind_nginx(peer, trusted_proxies()) as c:
        assert triage_codes(c, spoofed("203.0.113.7")) == [200] * LIMIT + [429] * 3


@pytest.mark.parametrize("peer", PEERS)
def test_each_real_client_has_its_own_limit(peer):
    """With the template's `X-Forwarded-For $remote_addr`: the proxy hop is trusted, so visitors are not lumped
    together under the gateway's address (one limited visitor does not block another)."""
    with behind_nginx(peer, trusted_proxies()) as c:
        assert triage_codes(c, ["203.0.113.7"] * (LIMIT + 1)) == [200] * LIMIT + [429]
        assert triage_codes(c, ["203.0.113.8"]) == [200]


def test_without_the_fix_a_forged_header_bypasses_the_limit():
    """Why the fix exists: with FORWARDED_ALLOW_IPS='*' uvicorn takes the leftmost, client-written entry."""
    with behind_nginx("172.17.0.1", "*") as c:
        assert triage_codes(c, spoofed("203.0.113.7")) == [200] * (LIMIT + 3)
