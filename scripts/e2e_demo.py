"""End-to-end check of the demo flow in a real browser (Playwright).

    python -m uvicorn app.main:app --port 8000 &   # with a built frontend
    python -m scripts.e2e_demo
"""
from __future__ import annotations

import sys
import time

from playwright.sync_api import expect, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"


def step(msg: str) -> None:
    print(f"  ✓ {msg}")


def main() -> None:
    errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        doctor = browser.new_context(viewport={"width": 1440, "height": 900}).new_page()
        patient = browser.new_context(viewport={"width": 390, "height": 844}).new_page()
        for page in (doctor, patient):
            page.on("pageerror", lambda e: errors.append(str(e)))

        doctor.goto(f"{BASE}/staff")
        expect(doctor).to_have_url(f"{BASE}/login")
        step("staff dashboard redirects to sign-in when logged out")
        doctor.get_by_label("Username").fill("dr.grigoryan")
        doctor.locator("input[type=password]").fill("demo1234")
        doctor.get_by_role("button", name="Sign in").click()
        expect(doctor.get_by_text("Live", exact=True)).to_be_visible(timeout=10_000)
        step("doctor signed in, live connection open")
        before = doctor.locator("article").count()

        patient.goto(BASE)
        patient.get_by_text("Հայերեն", exact=True).click()
        marker = f"#{int(time.time()) % 100000}"
        patient.get_by_label("Ախտանիշներ").fill(f"Հայրիկիս դեմքը հանկարծակի ծռվել է և խոսքը անհասկանալի է {marker}")
        patient.get_by_role("button", name="Հերթագրվել").click()
        expect(patient.get_by_test_id("result").get_by_role("heading").first).to_be_visible()
        expect(patient.get_by_label("Priority 1: Emergency")).to_be_visible()
        step("patient (Armenian UI, mobile) booking intercepted as P1")

        card = doctor.locator("article").filter(has_text=marker)
        expect(card).to_be_visible(timeout=5_000)
        expect(doctor.locator("article")).to_have_count(before + 1)
        expect(card.get_by_text("CRITICAL", exact=True)).to_be_visible()
        expect(card.get_by_text("Weakness of face muscles")).to_be_visible()
        step("alert appeared on the doctor's dashboard live (no reload), with coded findings")

        card.get_by_label("Note").fill("Calling the family now")
        card.get_by_role("button", name="I’m handling this").click()
        expect(card).to_have_count(0)
        step("doctor acknowledged the alert; it left the waiting list")
        doctor.get_by_text("All (", exact=False).click()
        expect(card.get_by_text("Acknowledged by Dr. S. Grigoryan", exact=False)).to_be_visible()
        step("'All' view shows who acknowledged it")

        doctor.get_by_role("button", name="Account menu").click()
        doctor.get_by_role("menuitem", name="Sign out").click()
        doctor.goto(f"{BASE}/login")
        doctor.get_by_label("Username").fill("admin")
        doctor.locator("input[type=password]").fill("demo1234")
        doctor.get_by_role("button", name="Sign in").click()
        expect(doctor).to_have_url(f"{BASE}/staff")
        doctor.get_by_role("link", name="Audit log").first.click()
        expect(doctor.get_by_text("alert.acknowledged").first).to_be_visible()
        expect(doctor.get_by_text("Calling the family now").first).to_be_visible()
        step("admin sees the acknowledgement in the audit log")

        doctor.goto(f"{BASE}/knowledge")
        expect(doctor.get_by_text("Weakness of face muscles (finding)")).to_be_visible()
        step("knowledge base browsable")
        browser.close()

    if errors:
        print("browser errors:", errors)
        sys.exit(1)
    print("E2E demo flow: all steps passed")


if __name__ == "__main__":
    main()
