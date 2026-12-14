"""[REQ-041][SPEC-006] Against the real Plex: English external subtitles are found and fetched.

Settings (env):
  ANJTV_PLEX_URL, ANJTV_PLEX_TOKEN          the real Plex server and its token
  INTEGRATION_PLEX_SUBTITLE_RATING_KEY      an episode or movie with an English external subtitle
                                            (an indexed .srt beside the file, or one Plex downloaded)
"""

import os

import pytest

from anjtv.plex import subtitles
from anjtv.plex.client import PlexClient

pytestmark = [pytest.mark.spec("SPEC-006"), pytest.mark.req("REQ-041")]


def _env(name):
    value = os.environ.get(name)
    if not value:
        pytest.fail(f"set {name} (see this file's docstring)")
    return value


@pytest.fixture
def plex():
    return PlexClient(_env("ANJTV_PLEX_URL"), _env("ANJTV_PLEX_TOKEN"))


def test_req041_real_plex_lists_and_serves_english_subtitles(plex):
    """[REQ-041][SPEC-006] Full metadata lists the item's English external subtitle, and Plex serves it."""
    key = _env("INTEGRATION_PLEX_SUBTITLE_RATING_KEY")
    metadata = plex._full([key])[key]  # what the sync reads for each item
    found = subtitles.english_streams(metadata)
    assert found, f"no English external subtitle in Plex's metadata for {key}"
    body = plex.stream(found[0].plex_stream_id)
    text = body.decode("utf-8", errors="replace")
    assert "-->" in text or "Dialogue:" in text, text[:200]
