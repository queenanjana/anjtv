"""[REQ-027][SPEC-001] Channel on-air schedule (seasonality)."""
from datetime import datetime, timedelta, timezone

import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]


TEST_CHANNEL = {"channel_number": 95, "name": "Acceptance Seasonal",
                "plex": {"library": "TV Shows", "collection": "anjtv: Acceptance"}, "commercials": False}


def _mmdd(dt):
    return dt.strftime("%m-%d")


@pytest.fixture
def seasonal(admin):
    """Creates channel 95 and removes it afterwards; yields a function to patch and rebuild."""
    assert admin("POST", "/v1/admin/channels", json=TEST_CHANNEL).status_code == 201

    def apply(**fields):
        assert admin("PATCH", "/v1/admin/channels/95", json=fields).status_code == 200
        assert admin("POST", "/v1/admin/rebuilds", json={"wait": True}).status_code in (200, 202)

    yield apply
    admin("DELETE", "/v1/admin/channels/95")


def _listed(api):
    return {c["channel_number"]: c for c in api("GET", "/v1/channels").json()["channels"]}


@pytest.mark.req("REQ-027")
def test_req027_disabled_channel_not_scheduled(api, seasonal):
    """[REQ-027][SPEC-001] enabled = false stops scheduling; default when_inactive shows off-air."""
    seasonal(enabled=False)
    channel = _listed(api)[95]
    assert channel["is_on_air"] is False


@pytest.mark.req("REQ-027")
def test_req027_outside_window_hidden(api, seasonal):
    """[REQ-027][SPEC-001] Outside its window with when_inactive = hidden, the channel is hidden."""
    today = datetime.now(timezone.utc)
    window = {"start": _mmdd(today + timedelta(days=30)), "end": _mmdd(today + timedelta(days=40))}
    seasonal(availability=[window], when_inactive="hidden")
    assert 95 not in _listed(api)


@pytest.mark.req("REQ-027")
def test_req027_window_wrapping_new_year(api, seasonal):
    """[REQ-027][SPEC-001] A window that wraps the new year (today inside it) is on air."""
    today = datetime.now(timezone.utc)
    window = {"start": _mmdd(today - timedelta(days=1)), "end": _mmdd(today - timedelta(days=2))}
    seasonal(availability=[window])
    assert _listed(api)[95]["is_on_air"] is True


@pytest.mark.req("REQ-027")
def test_req027_no_availability_runs_year_round(api, seasonal):
    """[REQ-027][SPEC-001] No availability means always on air."""
    seasonal(availability=[])
    assert _listed(api)[95]["is_on_air"] is True
