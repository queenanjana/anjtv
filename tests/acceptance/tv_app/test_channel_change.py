"""[REQ-018][SPEC-001] Changing channels and the channel banner."""
import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]



@pytest.mark.req("REQ-018")
@pytest.mark.parametrize("key, expected", [("CHANNEL_UP", 3), ("DPAD_UP", 3), ("CHANNEL_DOWN", 2), ("DPAD_DOWN", 2)])
def test_req018_channel_keys(tv, key, expected):
    """[REQ-018][SPEC-001] CH+/CH- and D-pad up/down change channel."""
    tv.launch_configured()
    tv.tune(2 if expected == 3 else 3)
    tv.press(key)
    assert tv.current_channel() == expected


@pytest.mark.req("REQ-018")
def test_req018_digit_entry(tv):
    """[REQ-018][SPEC-001] Typed digits tune after a 2-second pause."""
    tv.launch_configured()
    tv.tune(2)
    tv.press("5")
    assert tv.current_channel() == 2
    tv.wait(2.5)
    assert tv.current_channel() == 5


@pytest.mark.req("REQ-018")
def test_req018_banner_shown_for_five_seconds(tv, api):
    """[REQ-018][SPEC-001] Banner shows number, name, title and times, then hides."""
    tv.launch_configured()
    tv.tune(3)
    program = api("GET", "/v1/channels/3/now-playing").json()["program"]
    banner = tv.banner_text()
    for text in ("3", "Star Trek", program["title"]):
        assert text in banner
    tv.wait(5.5)
    assert not tv.on_screen("ChannelBanner")
