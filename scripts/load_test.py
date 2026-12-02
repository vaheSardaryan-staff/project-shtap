"""Concurrency / load test against a running server.

    TRIAGE_PUBLIC_RATE_LIMIT=0 python -m uvicorn app.main:app --port 8010 &
    python -m scripts.load_test http://127.0.0.1:8010

Fires many simultaneous triage and booking requests while live dashboards are
connected, then verifies: no server errors, every urgent booking produced
exactly one alert, every alert was delivered, every dashboard received every
alert, and the audit trail is complete.
"""
from __future__ import annotations

import asyncio
import json
import statistics
import subprocess
import sys
import time

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8010"
TRIAGE_REQUESTS = 400
BOOKINGS = 150
DASHBOARDS = 10
CONCURRENCY = 50
TEXTS = [
    ("Бабушка упала и не дышит", True), ("Իմ 2 ամսական երեխան ունի 38.5 ջերմություն", True),
    ("Temperature 39.8, chills and body aches", True), ("Runny nose for two days", False),
    ("У отца внезапно перекосило лицо и нарушена речь", True), ("I have had a headache since yesterday", False),
]


async def login(client: httpx.AsyncClient, user: str) -> str:
    r = await client.post("/api/v1/auth/login", json={"username": user, "password": "demo1234"})
    r.raise_for_status()
    return r.json()["access_token"]


async def dashboard(token: str, seen: dict, ready: asyncio.Event, stop: asyncio.Event) -> None:
    async with httpx.AsyncClient(base_url=BASE, timeout=None) as c, \
            c.stream("GET", "/api/v1/events", headers={"Authorization": f"Bearer {token}"}) as r:
        event = None
        async for line in r.aiter_lines():
            if line.startswith("event: "):
                event = line[7:]
                if event == "ready":
                    ready.set()
            elif line.startswith("data: ") and event == "alert":
                seen.setdefault(json.loads(line[6:])["alert_id"], time.perf_counter())
            if stop.is_set():
                return


async def main() -> int:
    failures: list[str] = []
    async with httpx.AsyncClient(base_url=BASE, timeout=30) as client:
        token = await login(client, "dr.grigoryan")
        admin = await login(client, "admin")
        auth = {"Authorization": f"Bearer {token}"}

        stop = asyncio.Event()
        seen_sets: list[dict] = [{} for _ in range(DASHBOARDS)]
        readies = [asyncio.Event() for _ in range(DASHBOARDS)]
        streams = [asyncio.create_task(dashboard(token, s, e, stop))
                   for s, e in zip(seen_sets, readies, strict=True)]
        await asyncio.wait_for(asyncio.gather(*(e.wait() for e in readies)), 10)

        sem = asyncio.Semaphore(CONCURRENCY)
        latencies: list[float] = []
        statuses: list[int] = []
        sent_at: dict[str, float] = {}

        async def call(method: str, url: str, body: dict) -> httpx.Response:
            async with sem:
                t0 = time.perf_counter()
                r = await client.request(method, url, json=body)
                latencies.append((time.perf_counter() - t0) * 1000)
                statuses.append(r.status_code)
                if r.status_code == 201 and r.json().get("alert_id"):
                    sent_at[r.json()["alert_id"]] = t0
                return r

        t_start = time.perf_counter()
        triage_jobs = [call("POST", "/api/v1/triage", {"text": TEXTS[i % len(TEXTS)][0]})
                       for i in range(TRIAGE_REQUESTS)]
        booking_jobs = [call("POST", "/api/v1/bookings", {"patient_id": f"LOAD-{i}", "text": TEXTS[i % len(TEXTS)][0]})
                        for i in range(BOOKINGS)]
        results = await asyncio.gather(*triage_jobs, *booking_jobs)
        elapsed = time.perf_counter() - t_start
        bookings = [r.json() for r in results[TRIAGE_REQUESTS:] if r.status_code == 201]
        expected_alerts = {b["alert_id"] for b in bookings if b["alert_id"]}
        expected_urgent = sum(1 for i in range(BOOKINGS) if TEXTS[i % len(TEXTS)][1])

        bad = [s for s in statuses if s >= 400]
        if bad:
            failures.append(f"{len(bad)} error responses: {sorted(set(bad))}")
        if len(expected_alerts) != expected_urgent:
            failures.append(f"expected {expected_urgent} alerts, got {len(expected_alerts)}")

        # every alert delivered (dispatched, escalated or acknowledged – never stuck QUEUED)
        for _ in range(60):
            alerts = (await client.get("/api/v1/alerts", headers=auth)).json()
            stuck = [a for a in alerts if a["alert_id"] in expected_alerts and a["status"] == "QUEUED"]
            if not stuck:
                break
            await asyncio.sleep(0.5)
        else:
            failures.append(f"{len(stuck)} alerts never dispatched")

        await asyncio.sleep(1.0)
        stop.set()
        delivery = sorted((min(s[a] for s in seen_sets if a in s) - sent_at[a]) * 1000
                          for a in expected_alerts if a in sent_at and any(a in s for s in seen_sets))
        for i, seen in enumerate(seen_sets):
            missing = expected_alerts - set(seen)
            if missing:
                failures.append(f"dashboard {i} missed {len(missing)} live alerts")
        for task in streams:
            task.cancel()

        # concurrent acknowledgements of the same alert: exactly one wins, no errors
        target = next(iter(expected_alerts))
        doctors = [await login(client, u) for u in ("dr.grigoryan", "dr.sargsyan", "nurse.hakobyan", "nurse.ivanova")]
        acks = await asyncio.gather(*(client.post(f"/api/v1/alerts/{target}/acknowledge", json={},
                                                  headers={"Authorization": f"Bearer {t}"}) for t in doctors))
        if any(r.status_code != 200 for r in acks):
            failures.append(f"concurrent acks failed: {[r.status_code for r in acks]}")
        winners = {r.json()["acknowledged_by"] for r in acks}
        if len(winners) != 1:
            failures.append(f"concurrent acks disagree on who acknowledged: {winners}")
        trail = (await client.get("/api/v1/audit", params={"entity_id": target, "limit": 100},
                                  headers={"Authorization": f"Bearer {admin}"})).json()
        if sum(e["action"] == "alert.acknowledged" for e in trail) != 1:
            failures.append("audit log does not show exactly one acknowledgement")

        audit = (await client.get("/api/v1/audit", params={"limit": 1000},
                                  headers={"Authorization": f"Bearer {admin}"})).json()
        created = sum(e["action"] == "booking.created" for e in audit)
        if created < BOOKINGS:
            failures.append(f"audit has {created} booking.created entries, expected ≥ {BOOKINGS}")

    lat = sorted(latencies)
    rate = len(statuses) / elapsed
    print(f"requests: {len(statuses)} in {elapsed:.2f}s ({rate:.0f} req/s, concurrency {CONCURRENCY})")
    p50, p95 = statistics.median(lat), lat[int(0.95 * len(lat))]
    print(f"latency: p50 {p50:.0f} ms · p95 {p95:.0f} ms · max {lat[-1]:.0f} ms")
    print(f"alerts: {len(expected_alerts)} created, delivered to {DASHBOARDS} live dashboards")
    if delivery:
        print(f"booking request sent → alert on first dashboard: p50 {statistics.median(delivery):.0f} ms · "
              f"p95 {delivery[int(0.95 * len(delivery))]:.0f} ms (under the same concurrent load)")
    print("scope: HTTP endpoints on one uvicorn process, SQLite, client and server on the same machine")
    print(f"concurrent acknowledgement winner: {winners}")
    print("RESULT:", "PASS" if not failures else "FAIL")
    for f in failures:
        print("  -", f)
    return 1 if failures else 0


def spawn_server() -> tuple[subprocess.Popen[bytes], str]:
    """Start a throw-away server (temp DB, no rate limit) and wait until it is healthy."""
    import os
    import socket
    import tempfile
    import urllib.request
    from pathlib import Path

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    db = Path(tempfile.mkdtemp(prefix="triage-load-")) / "load.db"
    env = {**os.environ, "TRIAGE_DATABASE_URL": f"sqlite+aiosqlite:///{db}", "TRIAGE_PUBLIC_RATE_LIMIT": "0",
           "TRIAGE_LOG_LEVEL": "ERROR"}
    cmd = [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port), "--log-level", "error"]
    proc = subprocess.Popen(cmd, env=env, cwd=Path(__file__).resolve().parents[1])
    base = f"http://127.0.0.1:{port}"
    for _ in range(120):
        try:
            urllib.request.urlopen(base + "/health", timeout=1)
            return proc, base
        except OSError:
            time.sleep(0.25)
    proc.kill()
    raise RuntimeError("server did not start")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit(asyncio.run(main()))
    server, BASE = spawn_server()
    try:
        code = asyncio.run(main())
    finally:
        server.terminate()
    sys.exit(code)
