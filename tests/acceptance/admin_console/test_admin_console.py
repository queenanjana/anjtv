"""[REQ-029][SPEC-001] Web admin console (Playwright, desktop and phone viewports)."""
import os

import pytest

pytestmark = [pytest.mark.spec("SPEC-001")]


VIEWPORTS = {"desktop": {"width": 1366, "height": 900}, "phone": {"width": 375, "height": 812}}


@pytest.fixture(params=list(VIEWPORTS))
def page(request, base_url):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport=VIEWPORTS[request.param], base_url=base_url)
        yield context.new_page()
        browser.close()


def _login(page):
    page.goto("/admin")
    page.get_by_label("Admin key").fill(os.environ["ACCEPTANCE_ADMIN_KEY"])
    page.get_by_role("button", name="Sign in").click()
    page.get_by_role("heading", name="Channels").wait_for()


@pytest.mark.req("REQ-029")
def test_req029_login_required_and_no_horizontal_scroll(page):
    """[REQ-029][SPEC-001] Console needs the admin key and fits phone and desktop widths."""
    page.goto("/admin/channels")
    assert page.get_by_label("Admin key").is_visible()
    _login(page)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


@pytest.mark.req("REQ-029")
def test_req029_device_token_cannot_open_console(base_url):
    """[REQ-029][SPEC-001] A device token doesn't open the console."""
    import requests
    token = os.environ["ACCEPTANCE_DEVICE_TOKEN"]
    response = requests.get(f"{base_url}/admin/channels", headers={"Authorization": f"Bearer {token}"},
                            allow_redirects=False, timeout=(5, 30))
    assert response.status_code in (302, 401)


@pytest.mark.req("REQ-029")
def test_req029_add_edit_delete_channel(page, admin):
    """[REQ-029][SPEC-001] Add, rename and delete a channel from the console."""
    from playwright.sync_api import expect
    _login(page)
    page.get_by_role("button", name="Add channel").click()
    page.get_by_label("Number").fill("98")
    page.get_by_label("Name").fill("Acceptance Console")
    page.get_by_label("Plex collection").fill("anjtv: Acceptance")
    page.get_by_role("button", name="Save").click()
    page.get_by_role("link", name="98 Acceptance Console").wait_for()  # saved, back on the list
    assert any(c["channel_number"] == 98 for c in admin("GET", "/v1/admin/channels").json()["channels"])
    page.get_by_role("link", name="98 Acceptance Console").click()
    page.get_by_label("Name").fill("Acceptance Console Renamed")
    page.get_by_role("button", name="Save").click()
    page.get_by_role("link", name="98 Acceptance Console Renamed").wait_for()
    names = {c["channel_number"]: c["name"] for c in admin("GET", "/v1/admin/channels").json()["channels"]}
    assert names[98] == "Acceptance Console Renamed"
    page.get_by_role("link", name="98 Acceptance Console Renamed").click()
    page.get_by_role("button", name="Delete channel").click()
    page.get_by_role("button", name="Confirm").click()
    expect(page.get_by_role("link", name="98 Acceptance Console Renamed")).to_have_count(0)
    assert 98 not in {c["channel_number"] for c in admin("GET", "/v1/admin/channels").json()["channels"]}


@pytest.mark.req("REQ-029")
def test_req029_invalid_channel_shows_error(page, admin):
    """[REQ-029][SPEC-001] Duplicate channel number is refused with a field message; nothing changes."""
    from playwright.sync_api import expect
    before = admin("GET", "/v1/admin/channels").json()["channels"]
    _login(page)
    page.get_by_role("button", name="Add channel").click()
    page.get_by_label("Number").fill("2")
    page.get_by_label("Name").fill("Duplicate")
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_role("alert")).to_contain_text("channel_number")
    assert admin("GET", "/v1/admin/channels").json()["channels"] == before


@pytest.mark.req("REQ-029")
def test_req029_content_search_and_bulk_category(page, admin):
    """[REQ-029][SPEC-001] Search content and assign a category to several items."""
    from playwright.sync_api import expect
    admin("POST", "/v1/admin/categories", json={"category_name": "acceptance-console"})
    try:
        _login(page)
        page.get_by_role("link", name="Content").click()
        page.get_by_label("Search").fill("a")
        rows = page.get_by_role("checkbox", name="Select item")
        rows.nth(0).check()
        rows.nth(1).check()
        page.get_by_label("Add category").select_option("acceptance-console")
        page.get_by_role("button", name="Apply").click()
        # The update is asynchronous: wait for the console to confirm it before checking the API.
        expect(page.get_by_text("Updated 2 items.")).to_be_visible()
        items = admin("GET", "/v1/admin/media-items", params={"category": "acceptance-console"}).json()
        assert len(items["media_items"]) == 2
    finally:
        admin("DELETE", "/v1/admin/categories/acceptance-console")


@pytest.mark.req("REQ-029")
@pytest.mark.parametrize("link, heading", [
    ("Commercials", "Commercial types"),
    ("Devices", "Devices"),
    ("Sync", "Sync runs")])
def test_req029_other_pages(page, link, heading):
    """[REQ-029][SPEC-001] Commercials, devices and sync pages are reachable and load."""
    from playwright.sync_api import expect
    _login(page)
    page.get_by_role("link", name=link).click()
    expect(page.get_by_role("heading", name=heading)).to_be_visible()  # waits for the page to render
