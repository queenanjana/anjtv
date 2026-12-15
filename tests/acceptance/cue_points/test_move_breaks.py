# Change history
# 2026-12-15T04:00:00.000Z SPEC-003 revision 4 (REQ-031): test_req031_no_cue_points_stay_as_they_are
#   asserted that a move leaves an item with no cue points as built (then evenly spaced); revision 4
#   changes REQ-031 so such an item's breaks are all at the end, built and moved alike; now asserts
#   no cut before and after the move. Pending until SPEC-003 revision 4 is built.
#   Approved by: pending (SPEC-003 revision 4 PR).
"""[REQ-031][SPEC-003] Move breaks to cue points in the schedule already built (revision 3).

The channel is built while the item has no stored cue points only if no earlier test scanned it,
so the test checks the end state: after the move, every program not yet started is cut at cue
points, and the guide (which program airs, start and end) is exactly as before.
"""

import os

import pytest

from tests.acceptance.cue_points.conftest import BLACK_SILENCE_CUES_S, TOLERANCE_MS, close_to

pytestmark = [pytest.mark.spec("SPEC-003")]


def _guide(api, number):
    channels = api("GET", "/v1/guide").json()["channels"]
    programs = next(c["programs"] for c in channels if c["channel_number"] == number)
    return [(p["title"], p["start_time"], p["end_time"]) for p in programs]


def _next_airing_cuts_ms(api, number):
    """Cut points of the first airing that starts after now (the one on air is left alone)."""
    playing = api("GET", f"/v1/channels/{number}/now-playing").json()
    segments = [s for s in [playing["segment"], *playing["upcoming"]] if s["kind"] == "program"]
    starts = [i for i, s in enumerate(segments) if s["offset_ms"] < TOLERANCE_MS and i > 0]
    if len(starts) < 2:
        pytest.skip("now-playing doesn't show a full upcoming airing of the episode yet")
    return [s["offset_ms"] for s in segments[starts[0] + 1 : starts[1]]]


def _move(admin):
    return admin("POST", "/v1/admin/rebuilds", json={"mode": "cues", "wait": True}, timeout=(5, 300))


@pytest.mark.req("REQ-031")
def test_req031_move_breaks_in_place(api, admin, cue_items, scan, single_item_channel):
    """[REQ-031][SPEC-003] Breaks move to cue points; programs and their times don't change."""
    item = cue_items["black_silence"]
    number = single_item_channel(item, 96)
    scan("--media-item-id", str(item["media_item_id"]))
    before = _guide(api, number)
    assert _move(admin).status_code == 200
    assert _guide(api, number) == before
    cuts = _next_airing_cuts_ms(api, number)
    assert len(cuts) == len(BLACK_SILENCE_CUES_S)
    assert all(close_to(c, e) for c, e in zip(cuts, BLACK_SILENCE_CUES_S))
    latest = admin("GET", "/v1/sync-runs/latest").json()
    assert latest["kind"] == "rebuild" and latest["status"] == "succeeded"
    assert latest["summary"]["mode"] == "cues"


@pytest.mark.req("REQ-031")
@pytest.mark.pending
def test_req031_no_cue_points_stay_as_they_are(api, admin, cue_items, scan, single_item_channel):
    """[REQ-031][SPEC-003] An item with no cue points keeps all its break time at the end."""
    item = cue_items["plain"]
    scan("--media-item-id", str(item["media_item_id"]))
    number = single_item_channel(item, 97)
    assert _next_airing_cuts_ms(api, number) == []
    assert _move(admin).status_code == 200
    assert _next_airing_cuts_ms(api, number) == []


@pytest.fixture
def page(base_url):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1366, "height": 900}, base_url=base_url)
        yield context.new_page()
        browser.close()


@pytest.mark.req("REQ-031")
def test_req031_move_breaks_in_the_console(page, admin):
    """[REQ-031][SPEC-003] The Sync page starts the move and the run shows in the history."""
    from playwright.sync_api import expect

    page.goto("/admin")
    page.get_by_label("Admin key").fill(os.environ["ACCEPTANCE_ADMIN_KEY"])
    page.get_by_role("button", name="Sign in").click()
    page.get_by_role("link", name="Sync").click()
    page.get_by_role("button", name="Move breaks to cue points").click()
    expect(page.get_by_text("Move breaks to cue points (manual)")).to_be_visible(timeout=120_000)
