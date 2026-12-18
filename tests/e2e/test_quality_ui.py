"""Cross-cutting UI quality: knowledge base, navigation, responsive layout, dark mode, accessibility."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from playwright.sync_api import expect

from tests.e2e.conftest import api, login, set_duty, token

pytestmark = pytest.mark.e2e

AXE = Path(__file__).resolve().parents[2] / "frontend" / "node_modules" / "axe-core" / "axe.min.js"


def test_knowledge_base_search_tabs_and_languages(page):
    page.goto("/knowledge")
    expect(page.locator("tbody tr")).to_have_count(83)
    page.get_by_label("Search").fill("95666008")
    expect(page.locator("tbody tr")).to_have_count(1)
    expect(page.get_by_text("Weakness of face muscles (finding)")).to_be_visible()
    page.get_by_label("Search").fill("Pain of truncal structure")             # SNOMED IS-A parent
    expect(page.locator("tbody tr").filter(has_text="29857009")).to_have_count(1)
    page.get_by_label("Search").fill("")
    page.get_by_label("Term language").click()
    page.get_by_role("option", name="Русские термины").click()
    expect(page.get_by_text("Лихорадка")).to_be_visible()
    page.get_by_role("tab", name=re.compile("Rules")).click()
    expect(page.get_by_text("Suspected stroke (≥2 FAST signs)")).to_be_visible()
    # Rules written as SNOMED subsumption (r7: the shock rule and the bleeding-with-dizziness rule).
    expect(page.get_by_text("<< 131148009 |Bleeding|")).to_have_count(2)
    expect(page.get_by_text("<< 131148009 |Bleeding|").first).to_be_visible()
    page.get_by_label("Search").fill("postpartum")
    expect(page.get_by_text("Heavy bleeding after childbirth (primary PPH)")).to_be_visible()


CHECKER_TITLE = "Describe the symptoms in your own words"


def test_visitor_header_links_to_the_landing_sections(page):
    """Visitors see the logo, links to the page's own sections and Staff sign in; no staff navigation or status."""
    page.goto("/")
    header = page.locator(".app-header")
    expect(header.get_by_role("link", name="Shtap home")).to_be_visible()
    expect(header.get_by_role("link", name="Staff sign in")).to_be_visible()
    sections = header.get_by_role("navigation", name="Sections")
    expect(sections.get_by_role("link")).to_have_text(["Symptom check", "How it works", "Urgency levels", "For clinics"])
    expect(header.get_by_role("navigation", name="Main")).to_have_count(0)  # staff pages are not advertised
    expect(header.get_by_role("status")).to_have_count(0)                  # no server-status pill
    sections.get_by_role("link", name="Urgency levels").click()
    expect(page).to_have_url(re.compile(r"#levels$"))
    expect(page.get_by_role("heading", name="Five levels of urgency")).to_be_in_viewport()
    page.locator("footer").get_by_role("link", name="Knowledge base").click()
    expect(page).to_have_url(re.compile(r".*/knowledge$"))
    header.get_by_role("link", name="Shtap home").click()
    expect(page.get_by_role("heading", name=CHECKER_TITLE)).to_be_visible()


def test_section_links_from_another_page_navigate_without_a_reload(page):
    page.goto("/knowledge")
    page.evaluate("window.__sameDocument = true")                       # lost on a full page load
    page.locator(".app-header").get_by_role("navigation", name="Sections").get_by_role("link", name="Urgency levels").click()
    expect(page).to_have_url(re.compile(r"/#levels$"))
    expect(page.get_by_role("heading", name="Five levels of urgency")).to_be_in_viewport()
    assert page.evaluate("window.__sameDocument === true")


def test_staff_navigation(page):
    login(page, "dr.grigoryan")
    nav = page.get_by_role("navigation", name="Main")
    nav.get_by_role("link", name="Knowledge base").click()
    expect(page).to_have_url(re.compile(r".*/knowledge$"))
    nav.get_by_role("link", name="Symptom checker").click()
    expect(page.get_by_role("heading", name=CHECKER_TITLE)).to_be_visible()
    expect(nav.get_by_role("link")).to_have_text(["Alert queue", "Knowledge base", "Symptom checker"])   # work first
    nav.get_by_role("link", name="Alert queue").click()
    expect(page).to_have_url(re.compile(r".*/staff$"))


def test_not_found_page(page):
    page.goto("/this/does/not/exist")
    expect(page.get_by_role("heading", name="Page not found")).to_be_visible()
    expect(page).to_have_title("Page not found · Shtap")
    page.get_by_role("link", name="Back to the symptom checker").click()
    expect(page.get_by_role("heading", name=CHECKER_TITLE)).to_be_visible()


def test_not_found_page_in_the_visitors_language(page_factory):
    page = page_factory(locale="hy-AM")
    page.goto("/this/does/not/exist")
    expect(page.get_by_role("heading", name="Էջը չի գտնվել")).to_be_visible()
    expect(page.locator("html")).to_have_attribute("lang", "hy")
    page.get_by_role("link", name="Վերադառնալ ախտանիշների ստուգմանը").click()
    expect(page.get_by_role("heading", name="Նկարագրեք ախտանիշները ձեր բառերով")).to_be_visible()


def test_every_page_has_its_own_title_and_restores_it(page):
    page.goto("/knowledge")
    expect(page).to_have_title("Knowledge base · Shtap")
    page.goto("/login")
    expect(page).to_have_title("Staff sign in · Shtap")
    login(page, "dr.grigoryan")
    expect(page).to_have_title(re.compile(r"Alert queue · Shtap$"))
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Knowledge base").click()
    expect(page).to_have_title("Knowledge base · Shtap")              # not left on the queue's count


def test_mobile_menu(page_factory):
    page = page_factory(width=390, height=844)
    page.goto("/")
    expect(page.get_by_role("navigation", name="Sections")).to_be_hidden()  # no room for the links on a phone …
    page.get_by_label("Open menu").click()                                  # … so the same menu button holds them
    expect(page.get_by_role("navigation", name="Menu").get_by_role("link")).to_have_text(
        ["Symptom check", "How it works", "Urgency levels", "For clinics", "Knowledge base", "Staff sign in"])
    page.get_by_role("navigation", name="Menu").get_by_role("link", name="Urgency levels").click()
    expect(page.get_by_role("navigation", name="Menu")).to_have_count(0)  # the menu closes on the way
    expect(page.get_by_role("heading", name="Five levels of urgency")).to_be_in_viewport()
    login(page, "dr.grigoryan")
    expect(page.get_by_role("navigation", name="Main")).to_be_hidden()      # desktop nav hidden, drawer closed
    expect(page.get_by_role("navigation", name="Menu")).to_have_count(0)
    page.get_by_label("Open menu").click()
    page.get_by_role("navigation", name="Menu").get_by_role("link", name="Knowledge base").click()
    expect(page).to_have_url(re.compile(r".*/knowledge$"))


@pytest.mark.parametrize("width", [360, 390, 768, 1024, 1440, 1920])
def test_no_horizontal_overflow(page_factory, width):
    page = page_factory(width=width, height=900)
    for path in ("/", "/login", "/knowledge"):
        page.goto(path)
        page.wait_for_load_state("networkidle")
        overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert overflow <= 1, f"{path} overflows by {overflow}px at {width}px"


def test_dark_mode_toggle(page):
    page.goto("/")
    html = page.locator("html")
    toggle = page.locator("footer").get_by_role("button", name=re.compile("Dark mode|Light mode"))
    toggle.click()
    first = html.get_attribute("data-mp-scheme")
    assert first in ("light", "dark")
    toggle.click()
    expect(html).to_have_attribute("data-mp-scheme", "dark" if first == "light" else "light")


def test_server_status_badge_is_for_staff(page):
    page.goto("/")
    expect(page.get_by_text("Online", exact=True)).to_have_count(0)
    login(page, "dr.grigoryan")
    expect(page.get_by_text("Online", exact=True)).to_be_visible()


def _axe(page) -> list:
    page.wait_for_timeout(400)   # let transitions settle
    page.add_script_tag(content=AXE.read_text())
    result = page.evaluate("""async () => (await axe.run(document, {
        runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa'] } })).violations
        .filter(v => v.impact === 'serious' || v.impact === 'critical')
        .map(v => `${v.id}: ${v.help} (${v.nodes.length}) ${v.nodes.slice(0,2).map(n => n.target.join(' ')).join(' | ')}`)""")
    return result


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_accessibility_wcag_aa(page_factory, server, scheme):
    if not AXE.is_file():
        pytest.skip("axe-core not installed")
    page = page_factory(scheme=scheme, bypass_csp=True, reduced_motion="reduce")
    problems = {}
    page.goto("/")
    problems["/ (empty)"] = _axe(page)
    page.get_by_role("button", name="Possible stroke").click()
    page.get_by_role("button", name="Check urgency").click()
    expect(page.get_by_test_id("result")).to_be_visible()
    problems["/ (result)"] = _axe(page)
    # The example is Russian, so the dialog answers in Russian.
    page.get_by_role("dialog").get_by_role("button", name=re.compile("Request appointment|Записаться на приём")).click()
    page.get_by_role("dialog").get_by_role("button", name=re.compile("Send request|Отправить заявку")).click()   # + errors
    problems["/ (appointment details)"] = _axe(page)
    page.locator("#contact-name").fill("A11y Test")
    page.locator("#contact-phone").fill("+374 10 000000")
    page.get_by_role("dialog").get_by_role("button", name=re.compile("Send request|Отправить заявку")).click()
    expect(page.get_by_test_id("reference")).to_be_visible()
    problems["/ (booked)"] = _axe(page)
    page.get_by_test_id("reference").get_by_role("button", name=re.compile("Check status|Проверить статус")).click()
    expect(page.get_by_test_id("track-result")).to_be_visible()
    problems["/ (request status)"] = _axe(page)
    page.goto("/login")
    problems["/login"] = _axe(page)
    page.goto("/knowledge")
    page.wait_for_load_state("networkidle")
    problems["/knowledge"] = _axe(page)
    login(page, "dr.grigoryan")
    page.wait_for_timeout(800)
    problems["/staff"] = _axe(page)
    problems = {k: v for k, v in problems.items() if v}
    assert not problems, "\n".join(f"{k}: {v}" for k, v in problems.items())



@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_accessibility_of_every_alert_state(page_factory, server, scheme):
    """Overdue, escalated, unassigned and handled alerts use status colours that must pass in both schemes."""
    if not AXE.is_file():
        pytest.skip("axe-core not installed")
    handled = api(server, "/api/v1/bookings", {"patient_id": "A11Y-1", "text": "Бабушка упала и не дышит"})
    api(server, f"/api/v1/alerts/{handled['alert_id']}/acknowledge", {}, token(server, "dr.grigoryan"))
    api(server, "/api/v1/bookings", {"patient_id": "A11Y-2", "text": "Temperature 39.8, chills"})
    staff_ids = ("N-01", "N-02", "D-01", "D-99")
    for sid in staff_ids:
        set_duty(server, sid, False)
    try:
        api(server, "/api/v1/bookings", {"patient_id": "A11Y-3", "text": "Бабушка упала и не дышит"})
        page = page_factory(scheme=scheme, bypass_csp=True, reduced_motion="reduce")
        login(page, "admin")
        page.get_by_text(re.compile(r"^All \(")).click()
        page.wait_for_timeout(5500)          # past the 4 s deadline: overdue/escalated states render
        expect(page.get_by_text("Nobody on duty", exact=False).first).to_be_visible()
        problems = _axe(page)
        assert not problems, problems
    finally:
        for sid in staff_ids:
            set_duty(server, sid, True)
