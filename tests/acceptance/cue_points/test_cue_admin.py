# Change history
# 2026-12-15T04:00:00.000Z SPEC-003 revision 4 (REQ-039): test_req039_console_shows_and_edits_cue_points
#   chose the Cue points filter option "None or not scanned (even spacing)"; revision 4 changes
#   REQ-031 so those items' breaks come at the end, and the option reads "None or not scanned
#   (breaks at end)"; now selects that label, pending until SPEC-003 revision 4 is built.
#   Approved by: pending (SPEC-003 revision 4 PR).
"""[REQ-039][SPEC-003] View, override and rescan cue points (admin API and console)."""
import os

import pytest

from tests.acceptance.cue_points.conftest import CHAPTER_CUES_S, SHOW, close_to

pytestmark = [pytest.mark.spec("SPEC-003")]

OVERRIDE_MS = [300_000, 650_000, 1_000_000]
FIELDS = {"media_item_id", "duration_ms", "source", "cue_times_ms", "admin_override", "scanned_at", "file_changed"}


def _path(item, suffix="cue-points"):
    return f"/v1/admin/media-items/{item['media_item_id']}/{suffix}"


@pytest.mark.req("REQ-039")
def test_req039_view_cue_points(admin, cue_items, scan):
    """[REQ-039][SPEC-003] A media item's cue points show times, source, override and scan state."""
    item = cue_items["chapters"]
    scan("--media-item-id", str(item["media_item_id"]))
    body = admin("GET", _path(item)).json()
    assert FIELDS <= set(body)
    assert body["source"] == "chapters" and body["admin_override"] is False
    assert body["scanned_at"].endswith("Z") and body["file_changed"] is False
    assert admin("GET", "/v1/admin/media-items/999999999/cue-points").status_code == 404


@pytest.mark.req("REQ-039")
def test_req039_override_saved(admin, cue_items, clear_overrides):
    """[REQ-039][SPEC-003] Saved cue times become a manual admin override."""
    item = cue_items["plain"]
    response = admin("PUT", _path(item), json={"cue_times_ms": OVERRIDE_MS})
    assert response.status_code == 200, response.text
    body = admin("GET", _path(item)).json()
    assert body["source"] == "manual" and body["admin_override"] is True
    assert body["cue_times_ms"] == OVERRIDE_MS
    listed = admin("GET", "/v1/admin/media-items", params={"cue_source": "manual", "page_size": 200}).json()
    assert item["media_item_id"] in {i["media_item_id"] for i in listed["media_items"]}


@pytest.mark.req("REQ-039")
@pytest.mark.parametrize("times", [[500_000, 400_000], [0, 400_000], [400_000, 400_000], [400_000, 99_999_999]])
def test_req039_invalid_override_rejected(admin, cue_items, scan, times):
    """[REQ-039][SPEC-003] Unordered or out-of-file cue times get 422 and the stored ones stay."""
    item = cue_items["chapters"]
    scan("--media-item-id", str(item["media_item_id"]))
    before = admin("GET", _path(item)).json()
    response = admin("PUT", _path(item), json={"cue_times_ms": times})
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert admin("GET", _path(item)).json() == before


@pytest.mark.req("REQ-039")
def test_req039_override_survives_rescan_of_replaced_file(admin, cli, cue_clips, cue_items, scan, clear_overrides):
    """[REQ-039][SPEC-003] An override is kept when its file changes and is scanned again."""
    item = cue_items["chapters"]
    assert admin("PUT", _path(item), json={"cue_times_ms": OVERRIDE_MS}).status_code == 200
    assert cli("touch", cue_clips["chapters"]).returncode == 0
    scan("--all-changed")
    body = admin("GET", _path(item)).json()
    assert body["admin_override"] is True and body["cue_times_ms"] == OVERRIDE_MS
    assert body["file_changed"] is True


@pytest.mark.req("REQ-039")
def test_req039_remove_override_and_rescan(admin, cue_items):
    """[REQ-039][SPEC-003] Removing the override rescans the file and returns what was found."""
    item = cue_items["chapters"]
    assert admin("PUT", _path(item), json={"cue_times_ms": OVERRIDE_MS}).status_code == 200
    response = admin("POST", _path(item, "cue-scans"), timeout=(5, 300))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["admin_override"] is False and body["source"] == "chapters"
    assert all(close_to(a, e) for a, e in zip(body["cue_times_ms"], CHAPTER_CUES_S))
    assert admin("GET", _path(item)).json() == body


@pytest.fixture
def page(base_url):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1366, "height": 900}, base_url=base_url)
        yield context.new_page()
        browser.close()


@pytest.mark.req("REQ-039")
@pytest.mark.pending
def test_req039_console_shows_and_edits_cue_points(page, admin, cue_items, scan, clear_overrides):
    """[REQ-039][SPEC-003] The console lists cue sources, filters, edits an override and removes it."""
    from playwright.sync_api import expect
    item = cue_items["chapters"]
    scan("--media-item-id", str(item["media_item_id"]))
    page.goto("/admin")
    page.get_by_label("Admin key").fill(os.environ["ACCEPTANCE_ADMIN_KEY"])
    page.get_by_role("button", name="Sign in").click()
    page.get_by_role("link", name="Content").click()
    page.get_by_label("Search").fill(SHOW)
    row = page.get_by_role("listitem").filter(has_text=item["title"])
    expect(row.get_by_text("Chapters")).to_be_visible()
    page.get_by_text("Filters").click()
    page.get_by_label("Cue points").select_option(label="None or not scanned (breaks at end)")
    expect(page.get_by_role("listitem").filter(has_text=item["title"])).to_have_count(0)
    page.get_by_label("Cue points").select_option(label="Any")
    page.get_by_role("listitem").filter(has_text=item["title"]).get_by_role("link", name="Cue points").click()
    page.get_by_role("heading", name="Cue points").wait_for()
    page.get_by_label("Cue 1").fill("0:05:00.000")
    page.get_by_role("button", name="Save as override").click()
    expect(page.get_by_text("Admin override")).to_be_visible()
    assert admin("GET", _path(item)).json()["cue_times_ms"][0] == 300_000
    page.get_by_role("button", name="Remove override and rescan").click()
    expect(page.get_by_text("Admin override")).to_have_count(0, timeout=300_000)
    assert admin("GET", _path(item)).json()["admin_override"] is False
