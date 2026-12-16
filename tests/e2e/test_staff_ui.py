"""Staff side in a real browser: auth, live alerts, acknowledgement, escalation, roster, audit."""
from __future__ import annotations

import re
import time

import pytest
from playwright.sync_api import expect

from tests.e2e.conftest import api, login, set_duty, token

pytestmark = pytest.mark.e2e


def book(server: str, text: str) -> dict:
    return api(server, "/api/v1/bookings", {"patient_id": f"E2E-{time.time_ns() % 10**9}", "text": text})


def card_for(page, marker: str):
    return page.locator("article").filter(has_text=marker)


def unique(text: str) -> tuple[str, str]:
    marker = f"#{time.time_ns() % 10**8}"
    return f"{text} {marker}", marker


# --------------------------------------------------------------------------- auth
def test_staff_pages_require_login(page):
    for path in ("/staff", "/audit"):
        page.goto(path)
        expect(page).to_have_url(re.compile(r".*/login$"))


def test_wrong_password(page):
    page.goto("/login")
    page.get_by_label("Username").fill("dr.grigoryan")
    page.locator("input[type=password]").fill("wrong")
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("alert")).to_contain_text("Invalid username or password")
    page.get_by_role("button", name="nurse.hakobyan").click()                 # a fresh attempt: the old error goes
    expect(page.get_by_role("alert")).to_have_count(0)


def test_demo_account_shortcut_fills_form(page):
    page.goto("/login")
    page.get_by_role("button", name="nurse.hakobyan").click()
    expect(page.get_by_label("Username")).to_have_value("nurse.hakobyan")
    page.get_by_role("button", name="Sign in").click()
    expect(page).to_have_url(re.compile(r".*/staff$"))


def test_session_survives_reload_and_logout_works(page):
    login(page, "dr.grigoryan")
    page.reload()
    expect(page.get_by_role("heading", name="Alert queue")).to_be_visible()
    page.get_by_role("button", name="Account menu").click()
    page.get_by_role("menuitem", name="Sign out").click()
    expect(page).to_have_url(re.compile(r"/$"))  # the public page, not /login
    expect(page.get_by_role("banner").get_by_role("link", name="Staff sign in")).to_be_visible()
    page.goto("/staff")
    expect(page).to_have_url(re.compile(r".*/login$"))


def test_session_is_per_tab(page_factory):
    first = page_factory()
    login(first, "dr.grigoryan")
    second = page_factory()          # new browser context = new tab/session
    second.goto("/staff")
    expect(second).to_have_url(re.compile(r".*/login$"))


def test_expired_or_invalid_token_logs_out(page):
    login(page, "dr.grigoryan")
    page.evaluate("""() => { const s = JSON.parse(sessionStorage.getItem('triage.session'));
                              s.token = s.token.slice(0, -4) + 'AAAA';
                              sessionStorage.setItem('triage.session', JSON.stringify(s)); }""")
    page.reload()
    expect(page).to_have_url(re.compile(r".*/login$"), timeout=15_000)


# --------------------------------------------------------------------------- roles
def test_nurse_cannot_open_audit(page):
    login(page, "nurse.hakobyan")
    expect(page.get_by_role("link", name="Audit log")).to_have_count(0)
    page.goto("/audit")
    expect(page.get_by_text("Not available for your role")).to_be_visible()


def test_admin_sees_audit_but_cannot_acknowledge(page, server):
    text, marker = unique("Бабушка упала и не дышит")
    book(server, text)
    login(page, "admin")
    expect(page.get_by_text("only rostered clinicians can acknowledge", exact=False)).to_be_visible()
    card = card_for(page, marker)
    expect(card).to_be_visible()
    expect(card.get_by_role("button", name="I’m handling this")).to_have_count(0)
    page.get_by_role("link", name="Audit log").first.click()
    expect(page.get_by_role("heading", name="Audit log")).to_be_visible()


def test_roster_switches_only_for_self(page):
    login(page, "dr.grigoryan")
    expect(page.get_by_role("switch", name="End shift for Dr. S. Grigoryan (ED physician)")).to_be_enabled()
    # Other people's shifts are shown as a label, not as a switch that looks broken.
    expect(page.get_by_role("switch", name="End shift for Triage Nurse A. Hakobyan")).to_have_count(0)
    roster = page.get_by_role("region", name="Who gets alerts")
    expect(roster.locator("li.person").filter(has_text="A. Hakobyan").get_by_text("On shift")).to_be_visible()
    expect(roster.get_by_role("heading", name=re.compile(r"^Step 1: Triage nurses"))).to_be_visible()


def ack_window_texts(server: str) -> tuple[str, str]:
    """The lane sentence and the roster chip for a critical alert, from the server's configured window."""
    seconds = round(api(server, "/api/v1/alerts/policy", token=token(server, "admin"))["ack_timeouts"]["CRITICAL"])
    words = "1 minute" if seconds == 60 else f"{seconds} seconds" if seconds < 120 else f"{round(seconds / 60)} minutes"
    chip = f"{seconds} s" if seconds < 120 and seconds != 60 else f"{round(seconds / 60)} min"
    return f"Acknowledge within {words}.", f"Critical {chip}"


# --------------------------------------------------------------------------- live alerts
def test_romanized_alert_shows_how_the_text_was_read(page, server):
    """Armenian typed in Latin letters: staff see the language and the transliteration the triage was based on."""
    login(page, "dr.grigoryan")
    expect(page.get_by_text("Live", exact=True)).to_be_visible()
    text, marker = unique("tatiks ynkav u chi shnchum")
    book(server, text)
    card = card_for(page, marker)
    expect(card).to_be_visible(timeout=5_000)
    expect(card.get_by_text("HY (Latin letters)", exact=False)).to_be_visible()
    expect(card.get_by_text("Read as:", exact=False)).to_contain_text("տատիկս ընկավ")


def test_live_alert_toast_and_acknowledge(page, server):
    login(page, "dr.grigoryan")
    expect(page.get_by_text("Live", exact=True)).to_be_visible()
    text, marker = unique("У отца внезапно перекосило лицо и нарушена речь")
    book(server, text)

    card = card_for(page, marker)
    expect(card).to_be_visible(timeout=5_000)                                  # pushed over SSE, no reload
    expect(page.get_by_text("CRITICAL alert").first).to_be_visible()           # toast notification
    expect(card.get_by_text("assigned to you")).to_be_visible()
    expect(card.get_by_text("Weakness of face muscles")).to_be_visible()
    expect(card.get_by_text(text)).to_be_visible()                             # patient's own words
    expect(page).to_have_title(re.compile(r"^\(\d+\) Alert queue · Shtap$"))   # waiting count in the tab title

    expect(card.get_by_text("SNOMED CT", exact=True)).to_be_hidden()           # codes and history wait under "Details"
    card.get_by_role("button", name=re.compile("^Details")).click()
    expect(card.get_by_text("SNOMED CT", exact=True)).to_be_visible()
    expect(card.get_by_text("dispatched", exact=True)).to_be_visible()

    expect(card.get_by_label("Note")).to_have_count(0)                         # the note field opens on demand
    card.get_by_role("button", name="Add note").click()
    card.get_by_label("Note").fill("e2e note")
    card.get_by_role("button", name="I’m handling this").click()
    expect(page.get_by_text("It’s now under In progress", exact=False)).to_be_visible()   # said where it went …
    expect(card).to_be_focused()                                               # … and went there with it
    page.get_by_text(re.compile(r"^All \(")).click()
    expect(card.get_by_text("Being handled by Dr. S. Grigoryan", exact=False)).to_be_visible()
    expect(card.get_by_test_id("still-open")).to_contain_text("Outcome not recorded yet")


def test_filters_and_kpis(page, server):
    text, marker = unique("Temperature 39.8, chills and body aches")
    book(server, text)
    login(page, "nurse.hakobyan")
    card = card_for(page, marker)
    expect(card).to_be_visible()
    page.get_by_text(re.compile(r"^Mine \(")).click()
    expect(card).to_be_visible()                       # NORMAL alerts go to the rank-1 nurse
    kpi = page.get_by_label("Open alerts by priority")
    expect(kpi.get_by_text("Normal", exact=True)).to_be_visible()


def test_escalation_happens_live(page, server):
    """Ack deadline is 4 s in this server; the watchdog escalates nurse → physician."""
    text, marker = unique("Temperature 39.8, chills and body aches")
    book(server, text)
    login(page, "dr.sargsyan")
    card = card_for(page, marker)
    expect(card.get_by_text("Sent to Triage Nurse", exact=False)).to_be_visible()
    expect(card.get_by_text(re.compile(r"Moved up to Dr\. S\. Grigoryan"))).to_be_visible(timeout=15_000)
    expect(card.get_by_text(re.compile(r"Moved up to Dr\. L\. Sargsyan"))).to_be_visible(timeout=15_000)
    # Top of the chain: a few reminders, then it stays overdue (it used to "escalate" to the same person forever).
    expect(card.get_by_text(re.compile(r"reminded 3×"))).to_be_visible(timeout=30_000)
    expect(card.get_by_text(re.compile("overdue: nobody has acknowledged"))).to_be_visible(timeout=15_000)
    card.get_by_role("button", name="I’m handling this").click()


def test_waiting_queue_is_in_priority_lanes_and_numbered(page, server):
    normal, normal_marker = unique("Temperature 39.8, chills and body aches")
    critical, critical_marker = unique("Бабушка упала и не дышит")
    book(server, normal)                               # arrives first …
    book(server, critical)                             # … but the critical one is handled first
    login(page, "dr.grigoryan")
    lanes = page.locator("section.lane h2")
    expect(lanes).to_have_count(3)
    assert [t.split()[0] for t in lanes.all_inner_texts()] == ["Critical", "High", "Normal"]
    # The windows shown are the server's (4 s here), not the 1-minute default.
    sentence, chip = ack_window_texts(server)
    expect(page.get_by_test_id("lane-CRITICAL-window")).to_contain_text(sentence)
    expect(page.get_by_test_id("ack-windows")).to_contain_text(chip)

    def position(marker: str) -> int:
        label = card_for(page, marker).get_attribute("aria-label") or ""
        return int(re.match(r"#(\d+) ", label).group(1))

    assert position(critical_marker) < position(normal_marker)
    expect(page.locator("#lane-CRITICAL").locator("article").filter(has_text=critical_marker)).to_have_count(1)
    expect(page.locator("#lane-NORMAL").locator("article").filter(has_text=normal_marker)).to_have_count(1)
    for marker in (critical_marker, normal_marker):
        page.get_by_text(re.compile(r"^Waiting \(")).click()      # taking one moves the view to "In progress"
        card_for(page, marker).get_by_role("button", name="I’m handling this").click()


def test_nobody_on_duty_then_shift_starts(page, server):
    for sid in ("N-01", "N-02", "D-01", "D-02", "D-99"):
        set_duty(server, sid, False)
    try:
        text, marker = unique("Бабушка упала и не дышит")
        book(server, text)
        login(page, "dr.sargsyan")
        card = card_for(page, marker)
        expect(card.get_by_text("Nobody on duty", exact=False)).to_be_visible()
        expect(page.get_by_test_id("duty-banner")).to_contain_text("No clinician is on duty")
        kpi = page.get_by_label("Open alerts by priority")
        expect(kpi.get_by_text("Unassigned", exact=True)).to_be_visible()
        page.get_by_role("switch", name="Start shift for Dr. L. Sargsyan (Senior on-call)").click()   # state flips after the API call
        expect(card.get_by_text("Sent to Dr. L. Sargsyan", exact=False)).to_be_visible(timeout=5_000)
    finally:
        for sid in ("N-01", "N-02", "D-01", "D-99"):
            set_duty(server, sid, True)


def test_live_connection_recovers_after_going_offline(page, server):
    login(page, "dr.grigoryan")
    expect(page.get_by_text("Live", exact=True)).to_be_visible()
    # Drop the stream and refuse new connections: the client must notice and retry.
    page.route("**/api/v1/events", lambda route: route.abort())
    page.evaluate("window.dispatchEvent(new Event('offline'))")
    page.reload()
    expect(page.get_by_text("Reconnecting…")).to_be_visible(timeout=10_000)
    expect(page.get_by_test_id("not-live")).to_contain_text("Live updates are not connected")
    page.unroute("**/api/v1/events")
    expect(page.get_by_text("Live", exact=True)).to_be_visible(timeout=20_000)
    text, marker = unique("Бабушка упала и не дышит")
    book(server, text)
    expect(card_for(page, marker)).to_be_visible(timeout=5_000)


def test_queue_loads_without_the_live_stream_and_a_lost_race_is_explained(page, server):
    """/events blocked: the queue still loads over HTTP and says it is not live. Taking an alert that another
    clinician took meanwhile says who has it instead of claiming it."""
    text, marker = unique("Бабушка упала и не дышит")
    alert_id = book(server, text)["alert_id"]
    page.route("**/api/v1/events", lambda route: route.abort())
    login(page, "dr.sargsyan")
    expect(page.get_by_test_id("not-live")).to_be_visible()
    card = card_for(page, marker)
    expect(card).to_be_visible()
    api(server, f"/api/v1/alerts/{alert_id}/acknowledge", {}, token(server, "dr.grigoryan"))
    card.get_by_role("button", name="I’m handling this").click()
    expect(page.get_by_text("Already taken by Dr. S. Grigoryan", exact=False)).to_be_visible()
    expect(page.get_by_text("You’re handling", exact=False)).to_have_count(0)
    expect(page.get_by_text(re.compile(r"^Not yet acknowledged"))).to_be_visible()      # the view did not move


def test_two_doctors_see_the_same_acknowledgement(page_factory, server):
    a, b = page_factory(), page_factory()
    login(a, "dr.grigoryan")
    login(b, "dr.sargsyan")
    text, marker = unique("Бабушка упала и не дышит")
    book(server, text)
    expect(card_for(b, marker)).to_be_visible()
    card_for(a, marker).get_by_role("button", name="I’m handling this").click()
    expect(card_for(b, marker)).to_have_count(0, timeout=5_000)   # removed from B's "Waiting" live


# --------------------------------------------------------------------------- admin
def test_audit_log_records_and_filters(page, server):
    t = token(server, "dr.grigoryan")
    alert_id = book(server, "Бабушка упала и не дышит")["alert_id"]
    for _ in range(100):                     # acknowledge only after dispatch, or the trail has no "dispatched" entry
        if api(server, f"/api/v1/alerts/{alert_id}", token=t)["status"] != "QUEUED":
            break
        time.sleep(0.05)
    api(server, f"/api/v1/alerts/{alert_id}/acknowledge", {"note": "audit-e2e-note"}, t)
    login(page, "admin")
    page.goto("/audit")
    page.get_by_label("Filter").fill("audit-e2e-note")
    rows = page.locator("tbody tr")
    expect(rows).to_have_count(1)
    expect(rows.first).to_contain_text("alert.acknowledged")
    expect(rows.first).to_contain_text("dr.grigoryan")
    page.get_by_label("Filter").fill(alert_id)
    expect(page.get_by_text("alert.created").first).to_be_visible()
    expect(page.get_by_text("alert.dispatched").first).to_be_visible()


def test_callback_card_states_the_action_and_waits_for_an_outcome(page, server):
    text, marker = unique("My son had a seizure")
    api(server, "/api/v1/bookings", {"patient_id": f"E2E-{time.time_ns() % 10**9}", "text": text,
                                     "contact_phone": "+374 10 000000"})
    login(page, "dr.grigoryan")
    card = card_for(page, marker)
    expect(card.get_by_test_id("alert-action")).to_have_text("Call the patient back")
    expect(card.get_by_role("link", name="+374 10 000000")).to_have_attribute("href", "tel:+37410000000")
    card.get_by_role("button", name="I’m handling this").click()
    page.get_by_text(re.compile(r"^All \(")).click()
    expect(card.get_by_text("Being handled by Dr. S. Grigoryan", exact=False)).to_be_visible()
    expect(card.get_by_test_id("still-open")).to_contain_text("Booking paused until you record what happened")


def test_nurse_review_card_waits_for_its_outcome(page, server):
    text, marker = unique("Hello, I need an appointment")
    book(server, text)
    login(page, "nurse.hakobyan")
    card = card_for(page, marker)
    expect(card.get_by_test_id("alert-action")).to_have_text("Review the request")
    card.get_by_role("button", name="I’m handling this").click()
    page.get_by_text(re.compile(r"^All \(")).click()
    expect(card.get_by_test_id("still-open")).to_contain_text("Booking on hold until you record the review's outcome")


def test_in_progress_view_keeps_acknowledged_open_requests_with_their_owner(page, server):
    text, marker = unique("My son had a seizure")
    book(server, text)
    login(page, "dr.grigoryan")
    card = card_for(page, marker)
    card.get_by_role("button", name="I’m handling this").click()
    # The view follows the card to "In progress" instead of letting it vanish from "Waiting".
    expect(page.get_by_text("You’re handling", exact=False)).to_be_visible()
    expect(page.get_by_text(re.compile(r"^Requests you are handling"))).to_be_visible()
    expect(card).to_be_focused()
    expect(card).to_be_in_viewport()
    expect(card.get_by_test_id("still-open")).to_be_visible()


def test_call_back_loop_is_closed_with_an_outcome(page_factory, server):
    """No answer, then the outcome: the card closes, the patient's tracker says so, the figures update."""
    text, marker = unique("My son had a seizure")
    booking = api(server, "/api/v1/bookings", {"patient_id": f"E2E-{time.time_ns() % 10**9}", "text": text,
                                               "contact_phone": "+374 10 000000"})
    page = page_factory()
    login(page, "nurse.hakobyan")
    card = card_for(page, marker)
    card.get_by_role("button", name="I’m handling this").click()
    page.get_by_text(re.compile(r"^In progress \(")).click()
    card.get_by_role("button", name="No answer").click()
    expect(card.get_by_test_id("attempts")).to_have_text(" · 1 unanswered call")
    expect(page.get_by_text("Unanswered call 1 of 3 logged", exact=False)).to_be_visible()
    card.get_by_role("button", name="Record outcome").click()
    form = card.get_by_test_id("outcome-form")
    expect(form.get_by_role("radio", name=re.compile("Could not reach"))).to_have_attribute("aria-disabled", "true")
    expect(form.get_by_text("After 3 unanswered calls (1 so far)")).to_be_visible()
    form.get_by_role("radio", name=re.compile("Seen or booked today")).click()
    form.get_by_label("Note (optional)").fill("Seen at 14:30")
    form.get_by_role("checkbox", name=re.compile("Safety-net advice given")).click()
    form.get_by_role("button", name="Save and close").click()
    expect(card).to_have_count(0)                                         # no longer in progress
    expect(page.get_by_text("Closed: the request · Seen or booked today", exact=False)).to_be_visible()
    page.get_by_role("button", name="View", exact=True).click()           # the message finds the closed card
    expect(card).to_be_focused()
    expect(card.get_by_test_id("outcome")).to_contain_text("Seen or booked today")
    expect(card.get_by_test_id("outcome")).to_contain_text("safety-net advice given")
    expect(card.get_by_text("Resolved by Triage Nurse A. Hakobyan", exact=False)).to_be_visible()
    expect(page.get_by_test_id("metrics-HIGH")).not_to_contain_text("—")    # a median now exists

    patient = page_factory(390, 844)
    patient.goto("/")
    patient.get_by_role("banner").get_by_role("button", name="Check my request").click()
    dialog = patient.get_by_role("dialog")
    dialog.locator("#track-reference").fill(booking["booking_id"])
    dialog.get_by_role("button", name="Check status").click()
    status = dialog.get_by_test_id("track-result")
    expect(status.get_by_role("heading", name="Your request has been dealt with")).to_be_visible()
    expect(status.get_by_text("Dealt with by the clinic")).to_be_visible()
    expect(status.get_by_text("14:30")).to_have_count(0)                  # the outcome itself stays with staff


def test_desktop_notification_has_no_patient_details(page_factory, server):
    """A background tab gets a system notification for a critical alert: the priority only, no patient data."""
    page = page_factory()
    page.add_init_script("""
      window.__shown = [];
      window.Notification = class { constructor(t, o) { window.__shown.push(t + " | " + (o && o.body)); } close() {} };
      window.Notification.permission = "granted";
      window.Notification.requestPermission = async () => "granted";
      Object.defineProperty(document, "visibilityState", { get: () => "hidden" });
    """)
    login(page, "dr.grigoryan")
    page.get_by_test_id("notify-row").get_by_role("switch", name="Desktop notifications").click()
    text, marker = unique("Moja babushka ne dyshit")
    book(server, text)
    expect(card_for(page, marker)).to_be_visible(timeout=5_000)
    page.wait_for_function("window.__shown.length > 0")
    shown = page.evaluate("window.__shown")
    assert shown == ["Critical alert in Shtap | A patient may need emergency care. Open Shtap to act now."]
    assert marker not in shown[0] and "babushka" not in shown[0]


def test_no_telegram_button_without_a_bot(page, server):
    """The e2e server has no bot token: Connect Telegram is hidden, the device switches stay."""
    login(page, "dr.grigoryan")
    row = page.get_by_test_id("notify-row")
    expect(row.get_by_role("switch", name="Sound")).to_be_visible()
    expect(row.get_by_test_id("telegram-connect")).to_have_count(0)


def test_in_progress_is_per_owner(page, server):
    text, marker = unique("Hello, I need an appointment")
    alert_id = book(server, text)["alert_id"]
    api(server, f"/api/v1/alerts/{alert_id}/acknowledge", {}, token(server, "nurse.ivanova"))
    login(page, "dr.grigoryan")
    page.get_by_text(re.compile(r"^In progress \(")).click()
    expect(card_for(page, marker)).to_have_count(0)


def test_contradictory_details_reach_the_nurse_with_the_request(page, server):
    text, marker = unique("I gave birth three weeks ago, now a runny nose")
    api(server, "/api/v1/bookings", {"patient_id": f"E2E-{time.time_ns() % 10**9}", "text": text, "patient": {"sex": "male"}})
    login(page, "nurse.hakobyan")
    card = card_for(page, marker)
    expect(card.get_by_test_id("alert-action")).to_have_text("Review the request")        # held, not booked
    expect(card.get_by_test_id("alert-conflicts")).to_contain_text("Sex is male, but a recent birth is given.")
    card.get_by_role("button", name="I’m handling this").click()
