"""Patient-facing symptom checker, tested in a real browser."""
from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from tests.e2e.conftest import api, token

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


# The result speaks the language the symptoms were written in, so its headings do too.
HOW_DECIDED = re.compile("How this was decided|Как принято решение|Ինչպես է որոշվել")


def open_reasoning(page) -> None:
    page.get_by_role("button", name=HOW_DECIDED).click()


# The level badge is named in the result's language too ("Приоритет 1: Неотложно").
PRIORITY_LABEL = re.compile(r"^(Priority|Приоритет|Առաջնահերթություն) (\d)")


def level(page) -> int:
    label = page.get_by_test_id("result").get_by_label(PRIORITY_LABEL).get_attribute("aria-label")
    return int(PRIORITY_LABEL.search(label).group(2))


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


def test_form_alone_until_a_result_and_disabled_buttons(page):
    page.goto("/")
    expect(page.get_by_role("heading", name="Describe the symptoms in your own words")).to_be_visible()
    expect(page.get_by_test_id("result")).to_have_count(0)      # one full-width form, no empty result column
    expect(page.get_by_role("radio", name="Русский")).to_have_count(0)   # no language buttons
    expect(page.get_by_role("button", name="Check urgency")).to_be_disabled()
    expect(page.get_by_role("button", name="Request appointment")).to_have_count(0)   # offered in the result only
    page.get_by_label("Symptoms").fill("x")
    expect(page.get_by_role("button", name="Check urgency")).to_be_disabled()   # needs ≥ 2 characters
    page.get_by_label("Symptoms").fill("xx")
    expect(page.get_by_role("button", name="Check urgency")).to_be_enabled()


@pytest.mark.parametrize("label", ["Chest pain", "Possible stroke", "Armenian in Latin letters", "Common cold",
                                   "Baby with fever", "Past vs. now", "Negations"])
def test_every_example_button(page, label):
    page.goto("/")
    page.get_by_role("button", name=label, exact=True).click()
    expect(page.get_by_label("Symptoms")).not_to_have_value("")
    page.get_by_role("button", name="Check urgency").click()
    expect(page.get_by_test_id("result")).to_be_visible()


@pytest.mark.parametrize("locale,title,button", [
    ("hy-AM", "Նկարագրեք ախտանիշները ձեր բառերով", "Ստուգել շտապությունը"),
    ("ru-RU", "Опишите симптомы своими словами", "Проверить срочность"),
    ("en-GB", "Describe the symptoms in your own words", "Check urgency"),
])
def test_form_follows_the_browser_language(page_factory, locale, title, button):
    page = page_factory(locale=locale)
    page.goto("/")
    expect(page.get_by_role("heading", name=title)).to_be_visible()
    expect(page.get_by_role("button", name=button)).to_be_visible()
    expect(page.locator("html")).to_have_attribute("lang", locale[:2])      # screen readers pick the right voice
    expect(page).to_have_title(re.compile(r" · Shtap$"))


def test_page_chrome_follows_the_browser_language(page_factory):
    """Skip link, menu, footer links, theme toggle and dialog close buttons are not left in English."""
    page = page_factory(390, 844, locale="ru-RU")
    page.goto("/")
    expect(page).to_have_title("Проверка симптомов · Shtap")
    expect(page.locator(".skip-link")).to_have_text("Перейти к основному содержанию")
    expect(page.locator("footer").get_by_role("link", name="База знаний")).to_be_visible()
    expect(page.locator("footer").get_by_role("button", name=re.compile("Тёмная тема|Светлая тема"))).to_be_visible()
    page.get_by_role("button", name="Открыть меню").click()
    expect(page.get_by_role("navigation", name="Меню").get_by_role("link", name="База знаний")).to_be_visible()
    expect(page.get_by_role("dialog").get_by_role("button", name="Закрыть")).to_be_visible()


PIPELINE = {"ru": "Этапы обработки", "hy": "Մշակման փուլերը", "en": "Processing pipeline"}


@pytest.mark.parametrize("text,advice,lang,language", [
    ("Бабушка упала и не дышит", "скорую", "ru", "Русский"),
    ("Տատիկս ընկավ և չի շնչում", "շտապ օգնություն", "hy", "Հայերեն"),
    ("My grandmother fell and is not breathing", "ambulance", "en", "English"),
    ("babushka upala i ne dyshit", "скорую", "ru", "Русский (латиницей)"),
    ("tatiks ynkav u chi shnchum", "շտապ օգնություն", "hy", "Հայերեն (լատինատառ)"),
])
def test_result_follows_the_language_of_the_text(page, text, advice, lang, language):
    """No language buttons: the server detects the language, including Armenian / Russian typed in Latin letters.
    The explanation ("How this was decided") follows it too."""
    check(page, text)
    assert level(page) == 1
    expect(page.get_by_test_id("advice")).to_contain_text(advice)
    open_reasoning(page)
    expect(page.get_by_label(PIPELINE[lang]).get_by_text(language, exact=True)).to_be_visible()


@pytest.mark.parametrize("text,marks", [
    ("I had chest pain last year. No fever, but a bad cough now",
     [("chest pain", "historical"), ("fever", "negated"), ("cough", "present")]),
    ("jermutyun chunem, bayc hazum em", [("jermutyun", "negated"), ("hazum", "present")]),   # Latin-letter Armenian
])
def test_message_is_shown_with_the_understood_words_highlighted(page, text, marks):
    check(page, text)
    message = page.get_by_test_id("highlighted-message")
    expect(message).to_have_text(text)
    found = [(m.inner_text(), m.get_attribute("data-status")) for m in message.locator("mark").all()]
    assert found == marks


def test_negated_and_past_findings_are_shown_separately(page):
    check(page, "I had chest pain last year. No fever, but a bad cough now")
    result = page.get_by_test_id("result")
    expect(result.get_by_text("Mentioned as not present")).to_be_visible()
    expect(result.get_by_text("Past history (not current)")).to_be_visible()
    expect(result.get_by_text("last year", exact=True)).to_be_visible()   # the past-history tag, not the message


def test_patient_details_change_the_result(page):
    check(page, "chest pain")
    assert level(page) == 3
    check(page, "chest pain", age=60, chips=["Diabetes"])
    assert level(page) == 2
    details = page.get_by_test_id("patient-details")
    expect(details).to_contain_text("Age 60 · Diabetes")
    expect(details).to_contain_text("Affected the result: age, diabetes")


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
    # The field clamps to 0–120 on blur (200 becomes 120); either way no server error may leak through
    expect(page.get_by_label("Age (years)")).to_have_value("120")
    expect(page.get_by_test_id("result").or_(page.get_by_role("alert"))).to_be_visible()


def test_reasoning_panel_shows_codes_rules_and_score(page):
    check(page, "У отца внезапно перекосило лицо и нарушена речь")
    open_reasoning(page)
    page.get_by_text("Коды SNOMED CT", exact=False).click()                     # in the result's language
    expect(page.get_by_text("95666008")).to_be_visible()
    page.get_by_text("Сработавшие правила", exact=False).click()
    expect(page.get_by_text("NEURO_STROKE_MULTI").first).to_be_visible()
    expect(page.get_by_test_id("kb-language-note")).to_contain_text("на английском")
    page.get_by_text("Из чего сложились баллы", exact=False).click()
    expect(page.get_by_text("Итоговый балл", exact=False)).to_be_visible()
    expect(page.get_by_text("Rules that fired", exact=False)).to_have_count(0)


def test_pipeline_strip(page):
    check(page, "Бабушка упала и не дышит")
    open_reasoning(page)
    strip = page.get_by_label("Этапы обработки")
    for label in ("Язык", "SNOMED CT", "Правила", "Приоритет", "Маршрут"):
        expect(strip.get_by_text(label, exact=True)).to_be_visible()
    expect(strip.get_by_text("Русский")).to_be_visible()


def test_keyboard_shortcut(page):
    page.goto("/")
    page.get_by_label("Symptoms").fill("runny nose")
    page.get_by_label("Symptoms").press("Control+Enter")
    expect(page.get_by_test_id("result")).to_be_visible()


BOOK = re.compile("^(Request appointment|Записаться на приём|Հերթագրվել)$")
SEND = re.compile("^(Send request|Отправить заявку|Ուղարկել հայտը)$")


def book_ui(page, text: str, name: str = "Anna Petrosyan", phone: str = "+374 10 123456") -> None:
    """Check first, then "Request appointment" in the result dialog, then contact details."""
    check(page, text)
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("button", name=BOOK).click()
    dialog.locator("#contact-name").fill(name)
    dialog.locator("#contact-phone").fill(phone)
    with page.expect_response("**/api/v1/bookings"):
        dialog.get_by_role("button", name=SEND).click()
    expect(page.get_by_test_id("result")).to_be_visible()
    expect(dialog.get_by_role("button", name=BOOK)).to_have_count(0)          # nothing left to book


@pytest.mark.parametrize("text,outcome", [
    ("Бабушка упала и не дышит", "Запись остановлена: возможно, это неотложное состояние"),   # answered in Russian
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
    expect(result.get_by_text("Urgency could not be determined")).to_be_visible()
    expect(result.get_by_text(re.compile("self-care", re.I))).to_have_count(0)
    expect(result.get_by_text("Non-urgent", exact=True)).to_have_count(0)     # only in the collapsed provisional score
    expect(result.get_by_test_id("advice")).to_have_count(0)


def test_callback_makes_no_timed_promise(page):
    book_ui(page, "My son had a seizure")
    result = page.get_by_test_id("result")
    expect(result.get_by_text("Clinic staff have been alerted", exact=False)).to_be_visible()
    expect(result.get_by_text(re.compile("call you back|will contact you|within 10 minutes", re.I))).to_have_count(0)


def close_result(page) -> None:
    page.get_by_role("dialog").get_by_role("button", name=re.compile("^(Close|Закрыть|Փակել)$")).last.click()   # footer button; the × is first
    expect(page.get_by_role("dialog")).to_have_count(0)


def test_result_opens_in_a_dialog_and_can_be_reopened(page):
    check(page, "Runny nose for two days, no fever")
    dialog = page.get_by_role("dialog", name="Result")
    expect(dialog.get_by_test_id("result")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)
    expect(page.get_by_test_id("result")).to_have_count(0)
    page.get_by_role("button", name="Show last result").click()
    expect(dialog.get_by_test_id("result")).to_be_visible()
    close_result(page)


def test_previous_result_is_labelled_after_edit_or_failure(page):
    check(page, "My grandmother fell and is not breathing")
    expect(page.get_by_test_id("stale-result")).to_have_count(0)
    close_result(page)
    page.get_by_label("Symptoms").fill("cough")
    page.get_by_role("button", name="Show last result").click()
    expect(page.get_by_test_id("stale-result")).to_contain_text("Previous assessment")
    close_result(page)
    page.route("**/api/v1/triage", lambda route: route.abort())
    page.get_by_role("button", name="Check urgency").click()
    expect(page.get_by_role("alert")).to_contain_text("Can't reach Shtap right now")   # no dialog on failure
    expect(page.get_by_role("dialog")).to_have_count(0)
    page.get_by_role("button", name="Show last result").click()
    expect(page.get_by_test_id("stale-result")).to_contain_text("last request failed")


def test_changed_details_need_a_new_check_before_booking(page):
    """The appointment request books what was checked: a detail changed since the check makes the result a previous one."""
    check(page, "Runny nose for two days, no fever")
    close_result(page)
    page.get_by_text("Patient details (optional)").click()
    page.get_by_role("button", name="Pregnant").click()
    page.get_by_role("button", name="Show last result").click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_test_id("stale-result")).to_contain_text("patient details have changed")
    expect(dialog.get_by_role("button", name=BOOK)).to_have_count(0)
    close_result(page)
    page.get_by_role("button", name="Check urgency").click()
    expect(page.get_by_role("dialog").get_by_role("button", name=BOOK)).to_be_visible()


def test_narrow_phone_shows_the_instruction_first(page_factory):
    page = page_factory(width=320, height=640)
    page.goto("/")
    page.get_by_label("Symptoms").fill("Бабушка упала и не дышит")
    page.get_by_role("button", name="Check urgency").click()
    advice = page.get_by_test_id("advice")
    expect(advice).to_contain_text("скорую")          # in the language of the text
    expect(advice).to_be_in_viewport()
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") == 0


def test_server_unreachable_message(page):
    page.goto("/")
    page.route("**/api/v1/triage", lambda route: route.abort())
    page.get_by_label("Symptoms").fill("cough")
    page.get_by_role("button", name="Check urgency").click()
    expect(page.get_by_role("alert")).to_contain_text("Can't reach Shtap right now")


def test_errors_speak_the_patients_language(page_factory):
    """The API client's own messages are English (for staff); the patient pages word failures themselves."""
    page = page_factory(locale="hy-AM")
    page.goto("/")
    page.route("**/api/v1/triage", lambda route: route.abort())
    page.get_by_label("Ախտանիշներ", exact=True).fill("հազ")   # not the "Ախտանիշների ստուգում" card
    page.get_by_role("button", name="Ստուգել շտապությունը").click()
    expect(page.get_by_role("alert")).to_contain_text("Shtap-ին հնարավոր չէ միանալ")
    expect(page.get_by_text("Cannot reach the server")).to_have_count(0)


def test_server_validation_error_message(page):
    page.goto("/")
    page.route("**/api/v1/triage", lambda route: route.fulfill(
        status=422, content_type="application/json",
        body='{"detail":[{"loc":["body","text"],"msg":"String should have at most 4000 characters"}]}'))
    page.get_by_label("Symptoms").fill("cough")
    page.get_by_role("button", name="Check urgency").click()
    expect(page.get_by_role("alert")).to_contain_text("Some of the details were not accepted")
    expect(page.get_by_text("String should have at most", exact=False)).to_have_count(0)   # no raw server text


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


def test_urgent_check_leads_with_instruction(page):
    check(page, "My grandmother fell and is not breathing")
    first_heading = page.get_by_test_id("result").get_by_role("heading").first
    expect(first_heading).to_have_text("Call an ambulance now")
    expect(page.get_by_test_id("result").get_by_text("Request appointment", exact=False)).to_have_count(0)


def test_held_result_without_symptoms_has_no_urgency_verdict(page):
    book_ui(page, "Hello, I need an appointment")
    result = page.get_by_test_id("result")
    expect(result.get_by_test_id("urgency-undetermined")).to_contain_text("Urgency could not be determined")
    expect(result.get_by_text("Non-urgent", exact=True)).to_have_count(0)
    page.get_by_role("button", name=HOW_DECIDED).click()
    expect(result.get_by_text("Provisional score", exact=False)).to_be_visible()


def test_appointment_request_asks_for_contact_details(page):
    with page.expect_request("**/api/v1/triage") as req:
        check(page, "My son had a seizure")
    assert not {"contact_name", "contact_phone"} & set(req.value.post_data_json)    # a check sends no contact data
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("button", name="Request appointment").click()
    expect(dialog).to_have_accessible_name("Request appointment")
    requests = []
    page.on("request", lambda r: "/api/v1/bookings" in r.url and requests.append(r))
    dialog.get_by_role("button", name="Send request").click()
    expect(dialog.get_by_text("Enter your name.")).to_be_visible()
    expect(dialog.get_by_text("Enter a phone number.")).to_be_visible()
    dialog.locator("#contact-name").fill("Anna Petrosyan")
    dialog.locator("#contact-phone").fill("abc")
    expect(dialog.get_by_text("Use digits, spaces and + - ( ) only", exact=False)).to_be_visible()
    dialog.get_by_role("button", name="Send request").click()
    assert requests == []                                                        # nothing sent while invalid
    dialog.locator("#contact-phone").fill("+374 10 123456")
    with page.expect_request("**/api/v1/bookings") as req:
        dialog.locator("#contact-phone").press("Enter")
    body = req.value.post_data_json
    assert (body["text"], body["contact_name"], body["contact_phone"]) == (
        "My son had a seizure", "Anna Petrosyan", "+374 10 123456")
    expect(page.get_by_test_id("result").get_by_role("heading").first).to_have_text(
        "Booking paused: you need urgent attention")


def test_back_returns_to_the_result_without_booking(page):
    check(page, "Runny nose for two days")
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("button", name="Request appointment").click()
    dialog.get_by_role("button", name="Back").click()
    expect(dialog.get_by_test_id("result")).to_be_visible()
    expect(dialog.get_by_role("button", name="Request appointment")).to_be_visible()


# --- Check my request: following a request by its reference ------------------------------------------

def tracker(page):
    return page.get_by_role("dialog", name="Check your request")


def test_booked_request_shows_its_reference_and_opens_its_status(page):
    book_ui(page, "Runny nose for two days")
    box = page.get_by_test_id("reference")
    expect(box.get_by_text(re.compile(r"^BKG-[0-9A-F]{12}$"))).to_be_visible()
    expect(box.get_by_text("Check my request", exact=False)).to_be_visible()       # tells the patient where to use it
    box.get_by_role("button", name="Check status").click()
    expect(page.get_by_role("dialog")).to_have_count(1)                             # the result made way for it
    status = tracker(page).get_by_test_id("track-result")
    expect(status).to_have_attribute("data-stage", "complete")
    expect(status.get_by_role("heading", name="Your appointment request is recorded")).to_be_visible()
    expect(status.get_by_text(re.compile(r"^Suggested time: "))).to_be_visible()


def test_header_button_follows_a_call_back_until_a_clinician_picks_it_up(page, server):
    book_ui(page, "My son had a seizure")
    reference = page.get_by_test_id("reference").locator("code").inner_text()
    close_result(page)
    page.get_by_role("banner").get_by_role("button", name="Check my request").click()
    status = tracker(page).get_by_test_id("track-result")
    expect(status.get_by_text(reference)).to_be_visible()                          # opens on the last request
    expect(status).to_have_attribute("data-stage", "handling")
    expect(status.locator("[aria-current=step]")).to_contain_text("Picked up by a clinician")

    alert_id = next(b["alert_id"] for b in api(server, "/api/v1/bookings", token=token(server, "admin"))
                    if b["booking_id"] == reference)
    api(server, f"/api/v1/alerts/{alert_id}/acknowledge", {}, token(server, "nurse.hakobyan"))
    tracker(page).get_by_role("button", name="Refresh").click()
    expect(status).to_have_attribute("data-stage", "complete")
    expect(status.get_by_role("heading", name="A clinician has picked up your request")).to_be_visible()
    expect(status.get_by_text(re.compile(r"^A nurse · "))).to_be_visible()          # a role, never a name
    expect(status.get_by_text("Hakobyan")).to_have_count(0)
    expect(status.get_by_text(re.compile("will call you|will contact you", re.I))).to_have_count(0)


def test_tracker_explains_a_wrong_or_unknown_reference(page):
    page.goto("/")
    page.get_by_role("banner").get_by_role("button", name="Check my request").click()
    dialog = tracker(page)
    expect(dialog.locator("#track-reference")).to_have_value("")                   # nothing remembered yet
    dialog.locator("#track-reference").fill("hello")
    dialog.locator("#track-reference").press("Enter")
    expect(dialog.get_by_text("doesn't look like a reference number", exact=False)).to_be_visible()
    dialog.locator("#track-reference").fill("BKG-000000000000")
    dialog.get_by_role("button", name="Check status").click()
    expect(dialog.get_by_role("alert")).to_contain_text("couldn't find a request")


def test_emergency_status_repeats_the_call_now_instruction_in_the_patients_language(page_factory):
    page = page_factory(390, 844, locale="ru-RU")
    page.goto("/")
    page.locator("#symptoms").fill("Бабушка упала и не дышит")
    page.get_by_role("button", name="Проверить срочность").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("button", name="Записаться на приём").click()
    dialog.locator("#contact-name").fill("Анна")
    dialog.locator("#contact-phone").fill("+374 10 123456")
    dialog.get_by_role("button", name="Отправить заявку").click()
    page.get_by_test_id("reference").get_by_role("button", name="Проверить статус").click()
    dialog = page.get_by_role("dialog", name="Статус заявки")
    expect(dialog.get_by_test_id("track-emergency")).to_contain_text("звоните 103 / 112")
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") == 0


# --- Patient details: shown in the result, with whether they changed it ------------------------------

def test_patient_details_say_whether_they_changed_the_result(page):
    check(page, "I have abdominal pain", chips=["Pregnant"])
    details = page.get_by_test_id("patient-details")
    expect(details).to_contain_text("Pregnant")
    expect(details).to_contain_text("Affected the result: pregnancy")
    check(page, "Runny nose for two days", chips=["High blood pressure"])
    expect(page.get_by_test_id("patient-details")).to_contain_text("they don't change the result")


def test_pregnancy_options_exclude_each_other_and_are_hidden_for_men(page):
    page.goto("/")
    page.get_by_text("Patient details (optional)").click()
    page.get_by_role("button", name="Pregnant").click()
    page.get_by_role("button", name="Gave birth < 6 weeks ago").click()
    expect(page.get_by_role("button", name="Pregnant")).to_have_attribute("aria-pressed", "false")
    expect(page.get_by_role("button", name="Gave birth < 6 weeks ago")).to_have_attribute("aria-pressed", "true")
    page.get_by_label("Sex").select_option("male")
    expect(page.get_by_role("button", name="Pregnant")).to_have_count(0)
    expect(page.get_by_role("button", name="Gave birth < 6 weeks ago")).to_have_count(0)


def test_contradictory_details_are_flagged_in_the_form_and_the_result(page):
    page.goto("/")
    page.get_by_text("Patient details (optional)").click()
    page.get_by_label("Age (years)").fill("5")
    page.get_by_role("button", name="Pregnant").click()
    expect(page.get_by_test_id("age-conflict")).to_contain_text("at age 5 is unusual")
    # Male in the form, a recent birth in the text: flagged, but the urgent reading is kept.
    page.goto("/")
    page.get_by_label("Symptoms").fill("I gave birth two weeks ago and I am bleeding heavily")
    page.get_by_text("Patient details (optional)").click()
    page.get_by_label("Sex").select_option("male")
    page.get_by_role("button", name="Check urgency").click()
    expect(page.get_by_test_id("patient-conflicts")).to_contain_text("Sex is male, but a recent birth is given.")
    assert level(page) == 1
