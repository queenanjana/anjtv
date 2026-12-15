"""[REQ-038][REQ-039][SPEC-003] Fades found in every file, and scanned / unscanned status (revision 4)."""
import os

import pytest

from tests.acceptance.cue_points.conftest import SHOW, SITCOM_CHAPTERS_S, SITCOM_FADES_S, close_to

pytestmark = [pytest.mark.spec("SPEC-003"), pytest.mark.pending]


def _cue_points(admin, item):
    response = admin("GET", f"/v1/admin/media-items/{item['media_item_id']}/cue-points")
    assert response.status_code == 200, response.text
    return response.json()


def _listed(admin, **params):
    response = admin("GET", "/v1/admin/media-items", params={"show": SHOW, "page_size": 50, **params})
    assert response.status_code == 200, response.text
    return {i["media_item_id"]: i for i in response.json()["media_items"]}


def _matches(actual_ms, expected_s):
    return len(actual_ms) == len(expected_s) and all(close_to(a, e) for a, e in zip(actual_ms, expected_s))


@pytest.mark.req("REQ-038")
def test_req038_fades_found_even_with_chapters(admin, cue_items, scan):
    """[REQ-038][SPEC-003] A file with chapters is also scanned for fades; both lists are stored."""
    item = cue_items["sitcom"]
    scan("--media-item-id", str(item["media_item_id"]))
    body = _cue_points(admin, item)
    assert body["scan_status"] == "scanned" and body["source"] == "chapters"
    assert _matches(body["fade_times_ms"], SITCOM_FADES_S)
    assert _matches(body["chapter_times_ms"], SITCOM_CHAPTERS_S)
    assert _matches(body["cue_times_ms"], SITCOM_CHAPTERS_S)


@pytest.mark.req("REQ-038")
def test_req038_scan_status_listed_and_filtered(admin, cue_items, scan, unscanned_item):
    """[REQ-038][SPEC-003] The media-item list shows scan_status and filters by it."""
    scanned = cue_items["sitcom"]
    scan("--media-item-id", str(scanned["media_item_id"]))
    everything = _listed(admin)
    assert everything[scanned["media_item_id"]]["scan_status"] == "scanned"
    assert everything[unscanned_item["media_item_id"]]["scan_status"] == "not_scanned"
    assert everything[unscanned_item["media_item_id"]]["cue_source"] == "not_scanned"
    only_scanned = _listed(admin, scan_status="scanned")
    assert scanned["media_item_id"] in only_scanned and unscanned_item["media_item_id"] not in only_scanned
    only_unscanned = _listed(admin, scan_status="not_scanned")
    assert unscanned_item["media_item_id"] in only_unscanned and scanned["media_item_id"] not in only_unscanned


@pytest.mark.req("REQ-038")
def test_req038_unscanned_item_has_no_cue_points(admin, unscanned_item):
    """[REQ-038][SPEC-003] An item that hasn't been scanned has no cue points, fades or chapters."""
    body = _cue_points(admin, unscanned_item)
    assert body["scan_status"] == "not_scanned" and body["source"] == "not_scanned"
    assert body["cue_times_ms"] == [] and body["fade_times_ms"] == [] and body["chapter_times_ms"] == []


@pytest.fixture
def page(base_url):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1366, "height": 900}, base_url=base_url)
        yield context.new_page()
        browser.close()


def _content_page(page):
    page.goto("/admin")
    page.get_by_label("Admin key").fill(os.environ["ACCEPTANCE_ADMIN_KEY"])
    page.get_by_role("button", name="Sign in").click()
    page.get_by_role("link", name="Content").click()
    page.get_by_label("Search").fill(SHOW)


@pytest.mark.req("REQ-039")
def test_req039_content_shows_scan_status_and_filter(page, cue_items, scan, unscanned_item):
    """[REQ-039][SPEC-003] Content shows Scanned / Unscanned and filters by All, Scanned, Unscanned."""
    from playwright.sync_api import expect

    scanned = cue_items["sitcom"]
    scan("--media-item-id", str(scanned["media_item_id"]))
    _content_page(page)

    def row(item):
        return page.get_by_role("listitem").filter(has_text=item["title"])

    expect(row(scanned).get_by_text("Scanned", exact=True)).to_be_visible()
    expect(row(unscanned_item).get_by_text("Unscanned", exact=True)).to_be_visible()
    page.get_by_text("Filters").click()
    page.get_by_label("Scan").select_option(label="Unscanned")
    expect(row(scanned)).to_have_count(0)
    expect(row(unscanned_item).first).to_be_visible()
    page.get_by_label("Scan").select_option(label="Scanned")
    expect(row(unscanned_item)).to_have_count(0)
    expect(row(scanned).first).to_be_visible()
    page.get_by_label("Scan").select_option(label="All")
    expect(row(unscanned_item).first).to_be_visible()


@pytest.mark.req("REQ-039")
def test_req039_cue_points_page_shows_fades_and_chapters(page, cue_items, scan):
    """[REQ-039][SPEC-003] A scanned item's page lists the fades and chapter markers the scan found."""
    from playwright.sync_api import expect

    item = cue_items["sitcom"]
    scan("--media-item-id", str(item["media_item_id"]))
    _content_page(page)
    page.get_by_role("listitem").filter(has_text=item["title"]).get_by_role("link", name="Cue points").click()
    page.get_by_role("heading", name="Cue points").wait_for()
    fades = page.get_by_role("list", name="Fades")
    chapters = page.get_by_role("list", name="Chapters")
    expect(fades.get_by_role("listitem")).to_have_count(len(SITCOM_FADES_S))
    expect(fades.get_by_text("0:11:40.000")).to_be_visible()  # the 700 s fade, which has no chapter
    expect(chapters.get_by_role("listitem")).to_have_count(len(SITCOM_CHAPTERS_S))
    expect(chapters.get_by_text("0:06:40.000")).to_be_visible()  # the 400 s chapter, which has no fade


@pytest.mark.req("REQ-039")
def test_req039_unscanned_item_shows_no_cue_points(page, unscanned_item):
    """[REQ-039][SPEC-003] An unscanned item's page says Not scanned and shows no times."""
    from playwright.sync_api import expect

    _content_page(page)
    page.get_by_role("listitem").filter(has_text=unscanned_item["title"]).get_by_role("link", name="Cue points").click()
    page.get_by_role("heading", name="Cue points").wait_for()
    expect(page.get_by_text("Not scanned")).to_be_visible()
    expect(page.get_by_label("Cue 1")).to_have_count(0)
    expect(page.get_by_role("button", name="Scan now")).to_be_visible()
