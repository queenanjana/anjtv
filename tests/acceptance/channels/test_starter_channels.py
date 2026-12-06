"""[REQ-007][SPEC-001] Starter channels from the example config.

Change history
2026-12-06T14:45:00.000Z SPEC-001 (REQ-007): the empty-channel test used seed channel 91, which
  PHASE-03 turned into the title-pattern channel (6 items, on air); it now uses seed channel 93,
  added for this. Still asserts a channel matching nothing is listed and off air.
"""
import pytest

pytestmark = [pytest.mark.spec("SPEC-001")]


EXPECTED = {2: "Sitcom Gold", 3: "Star Trek", 4: "Christmas Movies", 5: "Christmas Specials", 6: "Reality TV"}


@pytest.mark.req("REQ-007")
def test_req007_five_starter_channels(cli, scratch_dir):
    """[REQ-007][SPEC-001] The example config defines the five starter channels."""
    result = cli("anjtv-build", "--config", "/opt/anjtv/current/config/anjtv.example.toml",
                 "--out", f"{scratch_dir}/confs", "--list-channels", "--json")
    assert result.returncode == 0, result.stderr
    import json
    channels = {c["channel_number"]: c["name"] for c in json.loads(result.stdout)}
    assert channels == EXPECTED


@pytest.mark.req("REQ-007")
def test_req007_empty_channel_listed_off_air(api):
    """[REQ-007][SPEC-001] A channel matching nothing stays listed and is off-air.

    Seed data: staging channel 93 points at a Plex collection with no items.
    """
    channels = {c["channel_number"]: c for c in api("GET", "/v1/channels").json()["channels"]}
    assert 93 in channels and channels[93]["is_on_air"] is False
