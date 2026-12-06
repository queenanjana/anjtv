"""[REQ-019][SPEC-001] Navigable Guide."""
import pytest

pytestmark = [pytest.mark.spec("SPEC-001")]

# enabled by SPEC-001-UC-023-T02 (24-hour scrolling, selection and details)
UC_023_T02 = pytest.mark.pending(reason="SPEC-001-UC-023-T02")


@pytest.mark.req("REQ-019")
@pytest.mark.parametrize("open_key", ["GUIDE", "DPAD_CENTER"])
def test_req019_guide_grid_layout(tv, open_key):
    """[REQ-019][SPEC-001] Guide opens as a grid: channel rows, 30-min columns, 3 h, now marker."""
    tv.launch_configured()
    tv.press(open_key)
    grid = tv.guide_grid()
    assert grid.row_channels[:5] == [2, 3, 4, 5, 6]
    assert grid.column_minutes == 30 and grid.visible_hours == 3 and grid.has_now_marker


@UC_023_T02
@pytest.mark.req("REQ-019")
def test_req019_scrolls_24_hours(tv):
    """[REQ-019][SPEC-001] Guide scrolls up to 24 hours ahead."""
    tv.launch_configured()
    tv.press("GUIDE")
    tv.press("DPAD_RIGHT", times=60)
    assert 21 <= tv.guide_grid().hours_ahead_of_now <= 24


@UC_023_T02
@pytest.mark.req("REQ-019")
def test_req019_select_now_tunes_future_shows_details(tv):
    """[REQ-019][SPEC-001] Selecting a current program tunes; a future one shows details."""
    tv.launch_configured()
    tv.press("GUIDE")
    tv.guide_focus(channel=4, when="now")
    tv.press("DPAD_CENTER")
    assert tv.current_channel() == 4 and tv.on_screen("LiveTv")
    tv.press("GUIDE")
    tv.guide_focus(channel=4, when="next")
    tv.press("DPAD_CENTER")
    assert tv.on_screen("ProgramDetails") and tv.current_channel() == 4
