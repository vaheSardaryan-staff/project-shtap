"""Re-capture the README screenshots (docs/screenshots/*.png) in a real browser.

    make screenshots          # needs a built frontend (make frontend) and Playwright (make install-e2e)

Starts a throwaway server on an empty temporary database with the demo accounts, so the images never show
real data, then recreates the eight views: the landing page (desktop, and a phone in Armenian), the result for the
Armenian chest-pain example, "Check my request" for a call-back a nurse has picked up, the knowledge base, the staff
alert queue, the moment a clinician takes a request (the view follows the card; a message says where it went),
and closing the loop on an alert.
"""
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
from typing import Any

from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screenshots"
PASSWORD = "demo1234"
ARMENIAN_CHEST = "Կուրծքս ուժեղ ցավում է, տալիս է ձախ ձեռքիս, սառը քրտինք։ Ջերմություն չունեմ։"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def api(base: str, path: str, body: object = None, tok: str | None = None, method: str | None = None) -> Any:
    req = urllib.request.Request(base + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": f"Bearer {tok}"} if tok else {})})
    with urllib.request.urlopen(req) as r:
        return json.load(r)


def token(base: str, user: str) -> str:
    return api(base, "/api/v1/auth/login", {"username": user, "password": PASSWORD})["access_token"]


def main() -> None:
    port = free_port()
    db = Path(tempfile.mkdtemp(prefix="shtap-shots-")) / "shots.db"
    env = {**os.environ, "TRIAGE_DATABASE_URL": f"sqlite+aiosqlite:///{db}",
           "TRIAGE_JWT_SECRET": "screenshots-" + "x" * 32, "TRIAGE_DEMO_PASSWORD": PASSWORD,
           "TRIAGE_PUBLIC_RATE_LIMIT": "100000", "TRIAGE_LOG_LEVEL": "WARNING"}
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)],
                            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(base + "/health", timeout=1)
                break
            except OSError:
                time.sleep(0.25)
        with sync_playwright() as p:
            browser = p.chromium.launch()

            def page(w: int = 1440, h: int = 900, locale: str = "en-US") -> Page:
                ctx = browser.new_context(viewport={"width": w, "height": h}, color_scheme="light",
                                          base_url=base, locale=locale)
                # Headless Chromium always reports notifications as "denied"; a real browser starts at "default"
                # (it asks on the first click), so show that state instead of a "blocked" hint.
                ctx.add_init_script("Object.defineProperty(Notification, 'permission', { get: () => 'default' });")
                pg = ctx.new_page()
                pg.set_default_timeout(15_000)
                return pg

            # 1. Landing
            pg = page()
            pg.goto("/")
            pg.wait_for_load_state("networkidle")
            expect(pg.get_by_role("complementary", name="Emergency")).to_be_visible()
            pg.wait_for_timeout(500)
            pg.screenshot(path=str(OUT / "landing.png"))
            print("✓ landing.png")

            # 1b. The same page on a phone, in Armenian (the page follows the browser language)
            phone = page(390, 844, locale="hy-AM")
            phone.goto("/")
            phone.wait_for_load_state("networkidle")
            expect(phone.get_by_role("heading", level=1)).to_contain_text("Նկարագրեք")
            phone.wait_for_timeout(500)
            phone.screenshot(path=str(OUT / "landing-phone.png"))
            print("✓ landing-phone.png")

            # 1c. Knowledge base (public): the SNOMED CT concepts behind every score
            kb = page(1440, 900)
            kb.goto("/knowledge")
            expect(kb.get_by_role("tab", name=re.compile("Concepts"))).to_be_visible()
            kb.wait_for_load_state("networkidle")
            kb.wait_for_timeout(500)
            kb.screenshot(path=str(OUT / "knowledge.png"))
            print("✓ knowledge.png")

            # 2. Result dialog for the Armenian chest-pain message
            pg.locator("#symptoms").fill(ARMENIAN_CHEST)
            pg.get_by_role("button", name="Check urgency").click()
            dialog = pg.get_by_role("dialog")
            expect(dialog).to_be_visible()
            pg.wait_for_timeout(800)
            pg.screenshot(path=str(OUT / "symptom-checker.png"))
            print("✓ symptom-checker.png")

            # 3. Check my request: a P2 call-back picked up by a nurse
            pg = page()
            pg.goto("/")
            pg.locator("#symptoms").fill("My son had a seizure")
            pg.get_by_role("button", name="Check urgency").click()
            dialog = pg.get_by_role("dialog")
            dialog.get_by_role("button", name="Request appointment").click()
            dialog.locator("#contact-name").fill("Anna Petrosyan")
            dialog.locator("#contact-phone").fill("+374 10 123456")
            with pg.expect_response("**/api/v1/bookings"):
                dialog.get_by_role("button", name="Send request").click()
            reference = pg.get_by_test_id("reference").locator("code").inner_text()
            admin = token(base, "admin")
            alert_id = next(b["alert_id"] for b in api(base, "/api/v1/bookings", tok=admin)
                            if b["booking_id"] == reference)
            api(base, f"/api/v1/alerts/{alert_id}/acknowledge", {}, token(base, "nurse.hakobyan"))
            pg.get_by_test_id("reference").get_by_role("button", name="Check status").click()
            status = pg.get_by_test_id("track-result")
            pg.get_by_role("dialog").get_by_role("button", name="Refresh").click()
            expect(status).to_have_attribute("data-stage", "complete")
            pg.wait_for_timeout(600)
            pg.screenshot(path=str(OUT / "request-status.png"))
            print("✓ request-status.png")

            # 4. Staff alert queue: the roster as in the README, then four waiting alerts and one handled
            roster = api(base, "/api/v1/staff", tok=admin)
            wanted = {"Hakobyan": True, "Ivanova": True, "Grigoryan": True, "Petrosyan": False, "Sargsyan": True}
            for m in roster:
                surname = next((k for k in wanted if k in m["name"]), None)
                if surname is not None and m["on_duty"] != wanted[surname]:
                    api(base, f"/api/v1/staff/{m['staff_id']}", {"on_duty": wanted[surname]}, admin, method="PATCH")
            bookings = [
                ("P-101", ARMENIAN_CHEST, {"age_years": 58}, "Aram Petrosyan", "+374 10 000101"),
                ("P-104", "babushka upala i ne dyshit", {"age_years": 75}, "Gayane Avetisyan", "+374 10 000104"),
                ("P-102", "Temperature 39.8, chills and body aches", {"age_years": 34},
                 "Ani Sargsyan", "+374 10 000102"),
                ("P-103", "Сильная боль в боку, отдаёт в пах, тошнота", {"age_years": 41},
                 "Sergey Ivanov", "+374 10 000103"),
            ]
            for pid, text, patient, name, phone in bookings:
                api(base, "/api/v1/bookings", {"patient_id": pid, "text": text, "patient": patient,
                                               "contact_name": name, "contact_phone": phone})
            pg = page(1440, 1000)
            pg.goto("/login")
            pg.get_by_label("Username").fill("dr.grigoryan")
            pg.locator("input[type=password]").fill(PASSWORD)
            pg.get_by_role("button", name="Sign in").click()
            expect(pg).to_have_url(re.compile(r".*/staff$"))
            expect(pg.get_by_text("Aram Petrosyan")).to_be_visible()
            expect(pg.get_by_text("Gayane Avetisyan")).to_be_visible()   # live (SSE) page: never network-idle
            pg.wait_for_timeout(1500)
            pg.screenshot(path=str(OUT / "staff-dashboard.png"))
            print("✓ staff-dashboard.png")

            # 5. Taking a request: the view follows the card to "In progress" and a message says so
            card = pg.locator("article").filter(has_text="Aram Petrosyan")
            card.get_by_role("button", name="I’m handling this").click()
            expect(pg.get_by_text("It’s now under In progress", exact=False)).to_be_visible()
            expect(card).to_be_focused()
            pg.wait_for_timeout(900)                                  # mid-highlight, after the scroll
            pg.screenshot(path=str(OUT / "staff-handling.png"))
            print("✓ staff-handling.png")

            # 6. Closing the loop: one unanswered call, then the outcome form for the same patient
            card.get_by_role("button", name="No answer").click()
            expect(card.get_by_test_id("attempts")).to_be_visible()
            card.get_by_role("button", name="Record outcome").click()
            form = card.get_by_test_id("outcome-form")
            form.get_by_role("radio", name=re.compile("Sent to emergency care")).click()
            form.get_by_label("Note (optional)").fill("Ambulance called; patient on the way to the ED")
            form.get_by_role("checkbox", name=re.compile("Safety-net advice given")).click()
            pg.set_viewport_size({"width": 1440, "height": 1400})    # the whole card below the sticky header
            card.evaluate("el => window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 96)")
            pg.wait_for_timeout(500)
            card.screenshot(path=str(OUT / "staff-outcome.png"))
            print("✓ staff-outcome.png")
            browser.close()
    finally:
        proc.terminate()
        proc.wait(timeout=10)


if __name__ == "__main__":
    main()
