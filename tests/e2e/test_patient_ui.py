"""Patient-facing symptom checker, tested in a real browser."""
from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.e2e


def check(page, text: str, **details) -> None:
    page.goto("/")
    page.get_by_label("Symptoms").fill(text)
    if details:
        page.get_by_text("Patient details (optional)").click()
        if "age" in details:
            page.get_by_label("Age (years)").fill(str(details["age"]))
        for chip in details.get("chips", []):
            page.get_by_text(chip, exact=True).click()
    page.get_by_role("button", name="Check urgency").click()
    expect(page.get_by_test_id("result")).to_be_visible()


def open_reasoning(page) -> None:
    page.get_by_role("button", name="How this was decided").click()


def level(page) -> int:
    label = page.get_by_test_id("result").get_by_label(re.compile(r"^Priority \d")).get_attribute("aria-label")
    return int(re.search(r"Priority (\d)", label).group(1))


@pytest.mark.parametrize("text,expected", [
    ("Бабушка упала и не дышит", 1),
    ("Իմ 2 ամսական երեխան ունի 38.5 ջերմություն", 2),
    ("Temperature 39.8, chills and body aches", 3),
    ("I have had a headache since yesterday", 4),
    ("Runny nose for two days, no fever", 5),
])
def test_every_priority_level_in_the_browser(page, text, expected):
    check(page, text)
    assert level(page) == expected


def test_empty_state_and_disabled_buttons(page):
    page.goto("/")
    expect(page.get_by_text("No assessment yet")).to_be_visible()
    expect(page.get_by_role("button", name="Check urgency")).to_be_disabled()
    expect(page.get_by_role("button", name="Request appointment")).to_be_disabled()
    page.get_by_label("Symptoms").fill("x")
    expect(page.get_by_role("button", name="Check urgency")).to_be_disabled()   # needs ≥ 2 characters
    page.get_by_label("Symptoms").fill("xx")
    expect(page.get_by_role("button", name="Check urgency")).to_be_enabled()


@pytest.mark.parametrize("label", ["Chest pain", "Possible stroke", "Common cold", "Baby with fever", "Past vs. now", "Negations"])
def test_every_example_button(page, label):
    page.goto("/")
    page.get_by_role("button", name=label, exact=True).click()
    expect(page.get_by_label("Symptoms")).not_to_have_value("")
    page.get_by_role("button", name="Check urgency").click()
    expect(page.get_by_test_id("result")).to_be_visible()


@pytest.mark.parametrize("lang,title,button", [
    ("Հայերեն", "Որքա՞ն շտապ է", "Ստուգել շտապությունը"),
    ("Русский", "Насколько это срочно?", "Проверить срочность"),
    ("English", "How urgent is it?", "Check urgency"),
])
def test_interface_language_and_localised_advice(page, lang, title, button):
    page.goto("/")
    page.get_by_text(lang, exact=True).click()
    expect(page.get_by_role("heading", name=title)).to_be_visible()
    page.locator("#symptoms").fill("Бабушка упала и не дышит")
    page.get_by_role("button", name=button).click()
    advice = {"Հայերեն": "շտապ օգնություն", "Русский": "скорую", "English": "ambulance"}[lang]
    expect(page.get_by_test_id("result").get_by_text(advice, exact=False).first).to_be_visible()


def test_negated_and_past_findings_are_shown_separately(page):
    check(page, "I had chest pain last year. No fever, but a bad cough now")
    result = page.get_by_test_id("result")
    expect(result.get_by_text("Mentioned as not present")).to_be_visible()
    expect(result.get_by_text("Past history (not current)")).to_be_visible()
    expect(result.get_by_text("last year")).to_be_visible()


def test_patient_details_change_the_result(page):
    check(page, "chest pain")
    assert level(page) == 3
    check(page, "chest pain", age=60, chips=["Diabetes"])
    assert level(page) == 2
    open_reasoning(page)
    expect(page.get_by_text("age 60", exact=False)).to_be_visible()


def test_postpartum_chip_triggers_obstetric_rule(page):
    check(page, "heavy bleeding", chips=["Gave birth < 6 weeks ago"])
    assert level(page) == 1
    open_reasoning(page)
    page.get_by_text("Rules that fired", exact=False).click()
    expect(page.get_by_text("OBS_POSTPARTUM_HAEMORRHAGE_SEVERE")).to_be_visible()


def test_invalid_age_shows_a_readable_error(page):
    page.goto("/")
    page.get_by_label("Symptoms").fill("cough")
    page.get_by_text("Patient details (optional)").click()
    page.get_by_label("Age (years)").fill("200")
    page.get_by_label("Age (years)").blur()
    page.get_by_role("button", name="Check urgency").click()
    # Mantine clamps the field to max=120 on blur; either way no server error may leak through
    expect(page.get_by_test_id("result").or_(page.get_by_role("alert"))).to_be_visible()


def test_reasoning_panel_shows_codes_rules_and_score(page):
    check(page, "У отца внезапно перекосило лицо и нарушена речь")
    open_reasoning(page)
    page.get_by_text("SNOMED CT codes", exact=False).click()
    expect(page.get_by_text("280816001")).to_be_visible()
    page.get_by_text("Rules that fired", exact=False).click()
    expect(page.get_by_text("NEURO_STROKE_MULTI").first).to_be_visible()
    page.get_by_text("Score breakdown", exact=False).click()
    expect(page.get_by_text("Final score", exact=False)).to_be_visible()


def test_pipeline_strip(page):
    check(page, "Бабушка упала и не дышит")
    open_reasoning(page)
    strip = page.get_by_label("Processing pipeline")
    for label in ("Language", "SNOMED CT", "Rules fired", "Priority", "Routing"):
        expect(strip.get_by_text(label, exact=True)).to_be_visible()
    expect(strip.get_by_text("Russian")).to_be_visible()


def test_keyboard_shortcut(page):
    page.goto("/")
    page.get_by_label("Symptoms").fill("runny nose")
    page.get_by_label("Symptoms").press("Control+Enter")
    expect(page.get_by_test_id("result")).to_be_visible()


def book_ui(page, text: str) -> None:
    page.goto("/")
    page.get_by_label("Symptoms").fill(text)
    page.get_by_role("button", name="Request appointment").click()
    expect(page.get_by_test_id("result")).to_be_visible()


@pytest.mark.parametrize("text,outcome", [
    ("Бабушка упала и не дышит", "Booking stopped: this may be an emergency"),
    ("My son had a seizure", "Booking paused: you need urgent attention"),
    ("Temperature 39.8, chills and body aches", "Same-day appointment request recorded"),
    ("Runny nose for two days", "Appointment request recorded"),
    ("Hello, I need an appointment", "Your request is on hold for nurse review"),
])
def test_every_booking_outcome_leads_the_result(page, text, outcome):
    book_ui(page, text)
    first_heading = page.get_by_test_id("result").get_by_role("heading").first
    expect(first_heading).to_have_text(outcome)


def test_recorded_request_shows_suggested_time_and_reference(page):
    book_ui(page, "Runny nose for two days")
    result = page.get_by_test_id("result")
    expect(result.get_by_text("Suggested time", exact=False)).to_be_visible()
    expect(result.get_by_text(re.compile(r"^BKG-"))).to_be_visible()
    expect(result.get_by_text("not a confirmed calendar booking", exact=False)).to_be_visible()


def test_nurse_review_has_no_reassuring_advice(page):
    book_ui(page, "Hello, I need an appointment")
    result = page.get_by_test_id("result")
    expect(result.get_by_text("No appointment has been scheduled.")).to_be_visible()
    expect(result.get_by_text("Provisional: not yet assessed by a nurse")).to_be_visible()
    expect(result.get_by_text(re.compile("self-care|Non-urgent. ", re.I))).to_have_count(0)


def test_callback_makes_no_timed_promise(page):
    book_ui(page, "My son had a seizure")
    result = page.get_by_test_id("result")
    expect(result.get_by_text("Clinic staff have been alerted", exact=False)).to_be_visible()
    expect(result.get_by_text(re.compile("call you back|will contact you|within 10 minutes", re.I))).to_have_count(0)


def test_previous_result_is_labelled_after_edit_or_failure(page):
    check(page, "Бабушка упала и не дышит")
    expect(page.get_by_test_id("stale-result")).to_have_count(0)
    page.get_by_label("Symptoms").fill("cough")
    expect(page.get_by_test_id("stale-result")).to_contain_text("Previous assessment")
    page.route("**/api/v1/triage", lambda route: route.abort())
    page.get_by_role("button", name="Check urgency").click()
    expect(page.get_by_test_id("stale-result")).to_contain_text("last request failed")


def test_narrow_phone_shows_the_instruction_first(page_factory):
    page = page_factory(width=320, height=640)
    page.goto("/")
    page.get_by_label("Symptoms").fill("Бабушка упала и не дышит")
    page.get_by_role("button", name="Request appointment").click()
    advice = page.get_by_test_id("advice")
    expect(advice).to_contain_text("ambulance")
    expect(advice).to_be_in_viewport()
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") == 0


def test_server_unreachable_message(page):
    page.goto("/")
    page.route("**/api/v1/triage", lambda route: route.abort())
    page.get_by_label("Symptoms").fill("cough")
    page.get_by_role("button", name="Check urgency").click()
    expect(page.get_by_role("alert")).to_contain_text("Cannot reach the server")


def test_server_validation_error_message(page):
    page.goto("/")
    page.route("**/api/v1/triage", lambda route: route.fulfill(
        status=422, content_type="application/json",
        body='{"detail":[{"loc":["body","text"],"msg":"String should have at most 4000 characters"}]}'))
    page.get_by_label("Symptoms").fill("cough")
    page.get_by_role("button", name="Check urgency").click()
    expect(page.get_by_role("alert")).to_contain_text("Symptom description: String should have at most 4000 characters")


def test_rate_limit_message(page):
    page.goto("/")
    page.route("**/api/v1/triage", lambda route: route.fulfill(
        status=429, content_type="application/json", headers={"Retry-After": "30"}, body='{"detail":"too many requests"}'))
    page.get_by_label("Symptoms").fill("cough")
    page.get_by_role("button", name="Check urgency").click()
    expect(page.get_by_role("alert")).to_contain_text("Too many requests")


def test_xss_input_is_rendered_as_text(page):
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    payload = '<img src=x onerror="alert(1)"> chest pain'
    check(page, payload)
    open_reasoning(page)
    page.get_by_text("SNOMED CT codes", exact=False).click()
    assert not dialogs
    assert page.locator("img[src=x]").count() == 0
