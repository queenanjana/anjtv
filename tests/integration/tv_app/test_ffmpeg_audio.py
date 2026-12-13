"""[REQ-030][SPEC-002] The TV app carries the FFmpeg AC3, E-AC3 and DTS decoders."""

import time

import pytest

pytestmark = [pytest.mark.spec("SPEC-002")]


@pytest.mark.req("REQ-030")
def test_req030_ffmpeg_decoders_loaded(tv_app):
    """[REQ-030][SPEC-002] The installed app loads FFmpeg with the ac3, eac3 and dca decoders."""
    tv_app.launch()
    deadline = time.monotonic() + 15
    decoders = None
    while time.monotonic() < deadline and decoders is None:
        decoders = tv_app.state().get("ffmpeg_audio_decoders")
        time.sleep(0.5)
    assert decoders is not None, "the app never reported ffmpeg_audio_decoders"
    assert set(decoders.split(",")) == {"ac3", "eac3", "dca"}, decoders
