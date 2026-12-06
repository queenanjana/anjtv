"""[REQ-007][SPEC-001] Starter channels from the example config."""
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


@pytest.mark.pending  # needs GET /v1/channels (PHASE-04)
@pytest.mark.req("REQ-007")
def test_req007_empty_channel_listed_off_air(api):
    """[REQ-007][SPEC-001] A channel matching nothing stays listed and is off-air.

    Seed data: staging channel 91 points at an empty Plex collection.
    """
    channels = {c["channel_number"]: c for c in api("GET", "/v1/channels").json()["channels"]}
    assert 91 in channels and channels[91]["is_on_air"] is False
