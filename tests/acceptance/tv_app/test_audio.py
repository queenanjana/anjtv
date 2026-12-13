"""[REQ-030][SPEC-002] Sound for every audio codec in the catalogue.

Staging channels 94 (AC3 in AVI) and 95 (E-AC3 in MKV) carry generated tone clips; SPEC-002 adds
them to the staging seed. Whether the app's audio reaches the device is read from Android's audio
service (see TvDriver.app_audio_active), so the test needs no access to the app's internals.
"""
import pytest

pytestmark = [pytest.mark.spec("SPEC-002"), pytest.mark.pending(reason="SPEC-002 not implemented")]

AC3_CHANNEL = 94
EAC3_CHANNEL = 95
AAC_CHANNEL = 2  # staging channel whose content and filler use AAC audio
SOUND_TIMEOUT_S = 8


@pytest.mark.req("REQ-030")
def test_req030_dolby_ac3_has_sound(tv):
    """[REQ-030][SPEC-002] An AC3 segment plays with sound."""
    tv.launch_configured()
    tv.tune(AC3_CHANNEL)
    assert tv.state().get("audio_format") == "audio/ac3"
    assert tv.wait_for_app_audio(timeout_s=SOUND_TIMEOUT_S), "no audio from the app on the AC3 channel"


@pytest.mark.req("REQ-030")
def test_req030_dolby_eac3_has_sound(tv):
    """[REQ-030][SPEC-002] An E-AC3 segment plays with sound."""
    tv.launch_configured()
    tv.tune(EAC3_CHANNEL)
    assert tv.state().get("audio_format") == "audio/eac3"
    assert tv.wait_for_app_audio(timeout_s=SOUND_TIMEOUT_S), "no audio from the app on the E-AC3 channel"


@pytest.mark.req("REQ-030")
def test_req030_aac_still_has_sound(tv):
    """[REQ-030][SPEC-002] AAC segments keep their sound (the box's own decoder)."""
    tv.launch_configured()
    tv.tune(AAC_CHANNEL)
    assert tv.wait_for_app_audio(timeout_s=SOUND_TIMEOUT_S), "no audio from the app on an AAC channel"


@pytest.mark.req("REQ-030")
def test_req030_unsupported_audio_reported(tv):
    """[REQ-030][SPEC-002] A segment whose audio can't be decoded keeps its video and says so."""
    tv.launch_configured()
    for channel in (AC3_CHANNEL, EAC3_CHANNEL, AAC_CHANNEL):
        tv.tune(channel)
        state = tv.state()
        assert state.get("audio_supported") in ("true", "false"), f"channel {channel}: {state}"
        if state["audio_supported"] == "false":
            assert tv.is_playing(), f"channel {channel}: video stopped with unsupported audio"
