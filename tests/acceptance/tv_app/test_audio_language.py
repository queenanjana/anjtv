"""[REQ-040][SPEC-006] The English audio track plays even when it isn't the file's default.

Staging channel 96 plays an MKV whose default audio track is French, with English second;
channel 98 has French audio only (SPEC-006 adds both to the staging seed).
"""
import pytest

pytestmark = [pytest.mark.spec("SPEC-006"), pytest.mark.pending]

MULTI_AUDIO_CHANNEL = 96
FRENCH_ONLY_CHANNEL = 98
SOUND_TIMEOUT_S = 8


@pytest.mark.req("REQ-040")
def test_req040_english_audio_preferred_over_default(tv):
    """[REQ-040][SPEC-006] English plays although French is marked default."""
    tv.launch_configured()
    tv.tune(MULTI_AUDIO_CHANNEL)
    assert tv.state().get("audio_language") == "en", tv.state()


@pytest.mark.req("REQ-040")
def test_req040_no_english_audio_keeps_default(tv):
    """[REQ-040][SPEC-006] With no English track, the default (French) track plays."""
    tv.launch_configured()
    tv.tune(FRENCH_ONLY_CHANNEL)
    assert tv.state().get("audio_language") == "fr", tv.state()
    assert tv.wait_for_app_audio(timeout_s=SOUND_TIMEOUT_S)


@pytest.mark.req("REQ-040", "REQ-030")
def test_req040_english_audio_still_has_sound(tv):
    """[REQ-040][REQ-030][SPEC-006] Choosing the English track still sends sound to the device."""
    tv.launch_configured()
    tv.tune(MULTI_AUDIO_CHANNEL)
    assert tv.wait_for_app_audio(timeout_s=SOUND_TIMEOUT_S), "no audio from the English track"
