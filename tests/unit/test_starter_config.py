"""[REQ-007] The example config defines the five starter channels."""

from pathlib import Path

import pytest

from anjtv.channels.schema import load_lineup

EXAMPLE = Path(__file__).resolve().parents[2] / "config" / "anjtv.example.toml"


@pytest.mark.req("REQ-007")
def test_req007_example_config_has_starter_channels():
    channels = load_lineup(EXAMPLE, None)
    assert [(c.number, c.name) for c in channels] == [
        (2, "Sitcom Gold"),
        (3, "Star Trek"),
        (4, "Christmas Movies"),
        (5, "Christmas Specials"),
        (6, "Reality TV"),
    ]
    assert all(c.folders and c.plex for c in channels)
