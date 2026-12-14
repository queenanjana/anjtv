"""[REQ-038][SPEC-003] The cue-point scan budget, set in the console (revision 2)."""
import os

import pytest

pytestmark = [pytest.mark.spec("SPEC-003"), pytest.mark.pending]

SETTINGS = "/v1/admin/cue-scan-settings"
SOURCES = {"chapters", "black_silence", "manual", "none", "not_scanned"}


@pytest.fixture
def restore_budget(admin):
    before = admin("GET", SETTINGS).json()["max_minutes"]
    yield
    admin("PUT", SETTINGS, json={"max_minutes": before})


@pytest.mark.req("REQ-038")
def test_req038_budget_set_in_console(admin, restore_budget):
    """[REQ-038][SPEC-003] The admin's budget is stored and reported with counts by cue source."""
    body = admin("GET", SETTINGS).json()
    assert set(body["cue_sources"]) == SOURCES
    assert body["max_minutes_source"] in {"console", "env", "default"}
    response = admin("PUT", SETTINGS, json={"max_minutes": 45})
    assert response.status_code == 200, response.text
    body = admin("GET", SETTINGS).json()
    assert body["max_minutes"] == 45 and body["max_minutes_source"] == "console"


@pytest.mark.req("REQ-038")
@pytest.mark.parametrize("value", [-1, 1441, 2.5, "four hours"])
def test_req038_invalid_budget_rejected(admin, restore_budget, value):
    """[REQ-038][SPEC-003] A budget outside 0-1440 whole minutes gets 422 and changes nothing."""
    before = admin("GET", SETTINGS).json()
    response = admin("PUT", SETTINGS, json={"max_minutes": value})
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert admin("GET", SETTINGS).json() == before


@pytest.fixture
def page(base_url):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1366, "height": 900}, base_url=base_url)
        yield context.new_page()
        browser.close()


@pytest.mark.req("REQ-038")
def test_req038_console_shows_budget_and_counts(page, admin, restore_budget):
    """[REQ-038][SPEC-003] The Sync page shows the scan budget and the backlog, and saves a new budget."""
    from playwright.sync_api import expect
    page.goto("/admin")
    page.get_by_label("Admin key").fill(os.environ["ACCEPTANCE_ADMIN_KEY"])
    page.get_by_role("button", name="Sign in").click()
    page.get_by_role("link", name="Sync").click()
    page.get_by_role("heading", name="Cue-point scan").wait_for()
    expect(page.get_by_text("Not scanned")).to_be_visible()
    page.get_by_label("Nightly budget (minutes)").fill("30")
    page.get_by_role("button", name="Save budget").click()
    expect(page.get_by_text("Saved")).to_be_visible()
    assert admin("GET", SETTINGS).json()["max_minutes"] == 30
