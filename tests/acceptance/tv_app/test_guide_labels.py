"""[REQ-019] Guide boxes show the show's name; the details keep the episode (2026-12-14)."""

import pytest


@pytest.mark.req("REQ-019")
def test_req019_guide_box_shows_show_name(tv, api):
    """[REQ-019] The focused next program's box reads its show title (or its title with no show)."""
    tv.launch_configured()
    tv.press("MENU")
    tv.guide_focus(channel=2, when="next")
    state = tv.state()
    guide = api("GET", "/v1/guide", params={"hours": 3}).json()["channels"]
    programs = next(c["programs"] for c in guide if c["channel_number"] == 2)
    program = next(p for p in programs if p["title"] == state["guide_focus_title"])
    assert state["guide_focus_label"] == (program["show_title"] or program["title"])
