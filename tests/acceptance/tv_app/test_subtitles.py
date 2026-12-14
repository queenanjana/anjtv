"""[REQ-041][REQ-042][SPEC-006] English subtitles and the Guide's Subtitles toggle.

Staging channels (SPEC-006 adds them to the staging seed):
  96  MKV with English and French subtitle tracks inside
  97  MP4 with no subtitle track inside; its fake Plex item lists an English external SRT
  98  MKV with only a French subtitle track
"""
import pytest

# Channel 97 and its Plex subtitles come with SPEC-006-PHASE-02: the tests that tune it stay pending
# until then.

pytestmark = [pytest.mark.spec("SPEC-006")]

EMBEDDED_CHANNEL = 96
PLEX_SUBS_CHANNEL = 97
NO_ENGLISH_CHANNEL = 98


def _set_subtitles(tv, on):
    """Open the Guide, go to "Subtitles" (Up past the first row, then Right), switch it, close."""
    tv.press("MENU")
    rows = tv.guide_grid().row_channels
    for _ in range(len(rows) + 1):
        if tv.state().get("guide_focus_account") == "true":
            break
        tv.press("DPAD_UP")
    tv.press("DPAD_RIGHT")
    assert tv.state().get("guide_focus_subtitles") == "true", tv.state()
    if (tv.state().get("subtitles_enabled") == "true") != on:
        tv.press("DPAD_CENTER")
    assert tv.state().get("subtitles_enabled") == str(on).lower(), tv.state()
    tv.press("BACK")


@pytest.mark.req("REQ-041", "REQ-042")
def test_req041_embedded_english_subtitles_show(tv):
    """[REQ-041][SPEC-006] With subtitles on, the English track inside the file shows."""
    tv.launch_configured()
    _set_subtitles(tv, True)
    tv.tune(EMBEDDED_CHANNEL)
    assert tv.state().get("subtitle_language") == "en", tv.state()


@pytest.mark.pending
@pytest.mark.req("REQ-041", "REQ-042")
def test_req041_plex_english_subtitles_show(tv):
    """[REQ-041][SPEC-006] With subtitles on, the English subtitle Plex lists for the item shows."""
    tv.launch_configured()
    _set_subtitles(tv, True)
    tv.tune(PLEX_SUBS_CHANNEL)
    assert tv.state().get("subtitle_language") == "en", tv.state()


@pytest.mark.req("REQ-041")
def test_req041_no_english_subtitles_keeps_playing(tv):
    """[REQ-041][SPEC-006] A file with only French subtitles shows none and keeps playing."""
    tv.launch_configured()
    _set_subtitles(tv, True)
    tv.tune(NO_ENGLISH_CHANNEL)
    assert tv.state().get("subtitle_language") == "none", tv.state()
    assert tv.is_playing()


@pytest.mark.pending
@pytest.mark.req("REQ-041")
def test_req041_off_shows_no_subtitles(tv):
    """[REQ-041][SPEC-006] With subtitles off, no subtitles show."""
    tv.launch_configured()
    _set_subtitles(tv, False)
    for channel in (EMBEDDED_CHANNEL, PLEX_SUBS_CHANNEL):
        tv.tune(channel)
        assert tv.state().get("subtitle_language") == "none", f"channel {channel}: {tv.state()}"


@pytest.mark.req("REQ-042")
def test_req042_guide_toggle_turns_subtitles_on_and_off(tv):
    """[REQ-042][SPEC-006] The toggle applies straight away to the channel behind the Guide."""
    tv.launch_configured()
    tv.tune(EMBEDDED_CHANNEL)
    _set_subtitles(tv, True)
    assert tv.state().get("subtitle_language") == "en", tv.state()
    _set_subtitles(tv, False)
    assert tv.state().get("subtitle_language") == "none", tv.state()


@pytest.mark.pending
@pytest.mark.req("REQ-042")
def test_req042_toggle_applies_to_every_channel(tv):
    """[REQ-042][SPEC-006] Once on, subtitles stay on across channel changes."""
    tv.launch_configured()
    _set_subtitles(tv, True)
    for channel in (EMBEDDED_CHANNEL, PLEX_SUBS_CHANNEL, EMBEDDED_CHANNEL):
        tv.tune(channel)
        assert tv.state().get("subtitles_enabled") == "true"
        assert tv.state().get("subtitle_language") == "en", f"channel {channel}: {tv.state()}"


@pytest.mark.req("REQ-042")
def test_req042_toggle_survives_restart(tv):
    """[REQ-042][SPEC-006] The setting is kept when the app restarts."""
    tv.launch_configured()
    _set_subtitles(tv, True)
    tv.restart()
    assert tv.state().get("subtitles_enabled") == "true", tv.state()
    _set_subtitles(tv, False)
    tv.restart()
    assert tv.state().get("subtitles_enabled") == "false", tv.state()


@pytest.mark.req("REQ-042")
def test_req042_new_tv_starts_with_subtitles_off(tv):
    """[REQ-042][SPEC-006] A TV set up from scratch starts with subtitles off."""
    tv.clear_app_data()
    tv.launch_configured()
    assert tv.state().get("subtitles_enabled") == "false", tv.state()
