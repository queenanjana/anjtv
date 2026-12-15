"""[REQ-031][SPEC-003] Break patterns, breaks at the end, and moving breaks after a scan (revision 4).

Each test builds a channel whose only content is one generated clip and reads one airing from
now-playing (`airing` in conftest): where the episode is cut, and how long each break is.
"""
import pytest

from tests.acceptance.cue_points.conftest import (
    BLACK_SILENCE_CUES_S,
    SITCOM_ACT_S,
    SITCOM_OPENING_S,
    airing,
    close_to,
)

pytestmark = [pytest.mark.spec("SPEC-003")]

CLIP_SLACK_MS = 15_000  # breaks are whole clips, so a share can be off by about one clip


def _guide(api, number):
    channels = api("GET", "/v1/guide").json()["channels"]
    programs = next(c["programs"] for c in channels if c["channel_number"] == number)
    return [(p["title"], p["start_time"], p["end_time"]) for p in programs]


@pytest.mark.req("REQ-031")
@pytest.mark.pending  # SPEC-003-PHASE-05
def test_req031_break_pattern_set_on_channel(admin):
    """[REQ-031][SPEC-003] A channel stores its break pattern; even is the default; others get 422."""
    number = 91
    body = {"channel_number": number, "name": "Acceptance Pattern", "categories": ["sitcom"], "slot_minutes": 30}
    try:
        created = admin("POST", "/v1/admin/channels", json=body)
        assert created.status_code == 201, created.text
        assert created.json()["break_pattern"] == "even"
        changed = admin("PATCH", f"/v1/admin/channels/{number}", json={"break_pattern": "sitcom"})
        assert changed.status_code == 200 and changed.json()["break_pattern"] == "sitcom"
        listed = admin("GET", "/v1/admin/channels").json()["channels"]
        assert next(c for c in listed if c["channel_number"] == number)["break_pattern"] == "sitcom"
        bad = admin("PATCH", f"/v1/admin/channels/{number}", json={"break_pattern": "random"})
        assert bad.status_code == 422
        assert bad.headers["content-type"].startswith("application/problem+json")
    finally:
        admin("DELETE", f"/v1/admin/channels/{number}")


@pytest.mark.req("REQ-031")
@pytest.mark.pending  # SPEC-003-PHASE-05
def test_req031_sitcom_opening_and_act_breaks_at_fades(api, cue_items, scan, single_item_channel):
    """[REQ-031][SPEC-003] Opening break at the fade in 1:00-4:00, act break at the fade near the middle."""
    item = cue_items["sitcom"]
    scan("--media-item-id", str(item["media_item_id"]))
    cuts, _ = airing(api, single_item_channel(item, 90, "sitcom"))
    assert len(cuts) == 2
    assert close_to(cuts[0], SITCOM_OPENING_S) and close_to(cuts[1], SITCOM_ACT_S)


@pytest.mark.req("REQ-031")
@pytest.mark.pending  # SPEC-003-PHASE-05
def test_req031_sitcom_three_equal_breaks_with_one_at_the_end(api, cue_items, scan, single_item_channel):
    """[REQ-031][SPEC-003] Opening, act and end breaks each get about a third of the spare time."""
    item = cue_items["sitcom"]
    scan("--media-item-id", str(item["media_item_id"]))
    _, breaks = airing(api, single_item_channel(item, 89, "sitcom"))
    assert len(breaks) == 3, "expected an opening, an act and an end break"
    third = sum(breaks) / 3
    assert all(abs(b - third) <= CLIP_SLACK_MS for b in breaks)


@pytest.mark.req("REQ-031")
@pytest.mark.pending  # SPEC-003-PHASE-05
def test_req031_sitcom_missing_window_time_goes_to_end(api, cue_items, scan, single_item_channel):
    """[REQ-031][SPEC-003] No fade in 1:00-4:00: no opening break, and its third goes to the end break."""
    item = cue_items["black_silence"]  # fades at 400, 800 and 1100 s: only 800 s is in the act window
    scan("--media-item-id", str(item["media_item_id"]))
    cuts, breaks = airing(api, single_item_channel(item, 88, "sitcom"))
    assert len(cuts) == 1 and close_to(cuts[0], BLACK_SILENCE_CUES_S[1])
    assert len(breaks) == 2
    act, end = breaks
    assert abs(end - 2 * act) <= 2 * CLIP_SLACK_MS


@pytest.mark.req("REQ-031")
@pytest.mark.pending  # SPEC-003-PHASE-05
def test_req031_sitcom_chapters_without_fades_not_used(api, cue_items, scan, single_item_channel):
    """[REQ-031][SPEC-003] Chapter markers with no fade under them never break the episode."""
    item = cue_items["chapters"]
    scan("--media-item-id", str(item["media_item_id"]))
    cuts, breaks = airing(api, single_item_channel(item, 87, "sitcom"))
    assert cuts == [] and len(breaks) == 1


@pytest.mark.req("REQ-031")
def test_req031_unscanned_item_breaks_at_end(api, unscanned_item, single_item_channel):
    """[REQ-031][SPEC-003] An episode that hasn't been scanned plays straight through, then one break."""
    cuts, breaks = airing(api, single_item_channel(unscanned_item, 86))
    assert cuts == [] and len(breaks) == 1


@pytest.mark.req("REQ-031")
@pytest.mark.pending  # SPEC-003-PHASE-05
def test_req031_scan_moves_upcoming_breaks(api, unscanned_item, scan, single_item_channel):
    """[REQ-031][SPEC-003] A finished scan moves the episode's upcoming breaks with no admin action."""
    number = single_item_channel(unscanned_item, 85, "sitcom")
    assert airing(api, number)[0] == []
    before = _guide(api, number)
    scan("--media-item-id", str(unscanned_item["media_item_id"]))
    cuts, _ = airing(api, number)
    assert len(cuts) == 2 and close_to(cuts[0], SITCOM_OPENING_S) and close_to(cuts[1], SITCOM_ACT_S)
    assert _guide(api, number) == before


@pytest.mark.req("REQ-031")
@pytest.mark.pending  # SPEC-003-PHASE-05
def test_req031_override_moves_upcoming_breaks(api, admin, cue_items, scan, single_item_channel, clear_overrides):
    """[REQ-031][SPEC-003] Saving an override moves breaks straight away; on sitcom its times count as fades."""
    item = cue_items["sitcom"]
    scan("--media-item-id", str(item["media_item_id"]))
    number = single_item_channel(item, 84, "sitcom")
    saved = admin("PUT", f"/v1/admin/media-items/{item['media_item_id']}/cue-points",
                  json={"cue_times_ms": [150_000, 650_000]})
    assert saved.status_code == 200, saved.text
    cuts, _ = airing(api, number)
    assert len(cuts) == 2 and close_to(cuts[0], 150) and close_to(cuts[1], 650)


@pytest.mark.req("REQ-031")
@pytest.mark.pending  # SPEC-003-PHASE-05
def test_req031_pattern_change_moves_upcoming_breaks(api, admin, cue_items, scan, single_item_channel):
    """[REQ-031][SPEC-003] Switching a channel to sitcom moves its upcoming breaks without a rebuild."""
    item = cue_items["sitcom"]
    scan("--media-item-id", str(item["media_item_id"]))
    number = single_item_channel(item, 83)
    before = _guide(api, number)
    assert admin("PATCH", f"/v1/admin/channels/{number}", json={"break_pattern": "sitcom"}).status_code == 200
    cuts, _ = airing(api, number)
    assert len(cuts) == 2 and close_to(cuts[0], SITCOM_OPENING_S) and close_to(cuts[1], SITCOM_ACT_S)
    assert _guide(api, number) == before


@pytest.fixture
def page(base_url):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1366, "height": 900}, base_url=base_url)
        yield context.new_page()
        browser.close()


@pytest.mark.req("REQ-031")
@pytest.mark.pending  # SPEC-003-PHASE-05
def test_req031_break_pattern_in_the_console(page, admin):
    """[REQ-031][SPEC-003] The Channels page sets a channel's break pattern."""
    import os

    from playwright.sync_api import expect

    number = 82
    admin("POST", "/v1/admin/channels", json={"channel_number": number, "name": "Acceptance Pattern UI",
                                              "categories": ["sitcom"], "slot_minutes": 30})
    try:
        page.goto("/admin")
        page.get_by_label("Admin key").fill(os.environ["ACCEPTANCE_ADMIN_KEY"])
        page.get_by_role("button", name="Sign in").click()
        page.get_by_role("link", name="Channels").click()
        page.get_by_text("Acceptance Pattern UI").click()
        page.get_by_label("Break pattern").select_option(label="Sitcom")
        page.get_by_role("button", name="Save").click()
        expect(page.get_by_text("Saved")).to_be_visible()
        listed = admin("GET", "/v1/admin/channels").json()["channels"]
        assert next(c for c in listed if c["channel_number"] == number)["break_pattern"] == "sitcom"
    finally:
        admin("DELETE", f"/v1/admin/channels/{number}")
