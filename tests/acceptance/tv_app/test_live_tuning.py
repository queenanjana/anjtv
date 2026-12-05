"""[REQ-017][SPEC-001] Live tuning."""
import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]



@pytest.mark.req("REQ-017")
def test_req017_plays_at_live_position(tv, api):
    """[REQ-017][SPEC-001] Playback position is within 2 s of the schedule."""
    tv.launch_configured()
    tv.tune(2)
    expected = api("GET", "/v1/channels/2/now-playing").json()["segment"]
    assert abs(tv.playback_position_ms(expected["media_url"]) - expected["offset_ms"]) <= 2000


@pytest.mark.req("REQ-017")
def test_req017_continues_across_segments(tv, api):
    """[REQ-017][SPEC-001] Playback continues into the next segment without a menu."""
    tv.launch_configured()
    tv.tune(2)
    tv.wait_for_segment_change(timeout_s=900)
    assert tv.is_playing() and tv.on_screen("LiveTv")


@pytest.mark.req("REQ-017")
def test_req017_reopens_last_channel(tv):
    """[REQ-017][SPEC-001] Reopening the app tunes the last channel."""
    tv.launch_configured()
    tv.tune(5)
    tv.restart()
    assert tv.current_channel() == 5
