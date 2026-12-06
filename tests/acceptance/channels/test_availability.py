"""[REQ-027][SPEC-001] Channel on-air schedule (seasonality)."""
from datetime import datetime, timedelta, timezone
import json

import pytest

pytestmark = [pytest.mark.spec("SPEC-001")]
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


@pytest.mark.pending  # needs the admin channels API (PHASE-06)
@pytest.mark.req("REQ-027")
def test_req027_disabled_channel_not_scheduled(api, seasonal):
    """[REQ-027][SPEC-001] enabled = false stops scheduling; default when_inactive shows off-air."""
    seasonal(enabled=False)
    channel = _listed(api)[95]
    assert channel["is_on_air"] is False


@pytest.mark.pending  # needs the admin channels API (PHASE-06)
@pytest.mark.req("REQ-027")
def test_req027_outside_window_hidden(api, seasonal):
    """[REQ-027][SPEC-001] Outside its window with when_inactive = hidden, the channel is hidden."""
    today = datetime.now(timezone.utc)
    window = {"start": _mmdd(today + timedelta(days=30)), "end": _mmdd(today + timedelta(days=40))}
    seasonal(availability=[window], when_inactive="hidden")
    assert 95 not in _listed(api)


@pytest.mark.pending  # needs the admin channels API (PHASE-06)
@pytest.mark.req("REQ-027")
def test_req027_window_wrapping_new_year(api, seasonal):
    """[REQ-027][SPEC-001] A window that wraps the new year (today inside it) is on air."""
    today = datetime.now(timezone.utc)
    window = {"start": _mmdd(today - timedelta(days=1)), "end": _mmdd(today - timedelta(days=2))}
    seasonal(availability=[window])
    assert _listed(api)[95]["is_on_air"] is True


@pytest.mark.pending  # needs the admin channels API (PHASE-06)
@pytest.mark.req("REQ-027")
def test_req027_no_availability_runs_year_round(api, seasonal):
    """[REQ-027][SPEC-001] No availability means always on air."""
    seasonal(availability=[])
    assert _listed(api)[95]["is_on_air"] is True


# PHASE-01 has no admin API yet: these build a scratch line-up with `anjtv-build --config`
# and read its channel status. Dates use the backend host's ANJTV_LOCAL_TIMEZONE day.

def _server_today(cli):
    return datetime.strptime(cli("date", "+%Y-%m-%d").stdout.strip(), "%Y-%m-%d")


def _build_status(cli, scratch_dir, extra):
    """Builds channel 95 with `extra` TOML lines; returns its status."""
    toml = (f'[[channels]]\nnumber = 95\nname = "Acceptance Seasonal"\n'
            f'folders = ["{scratch_dir}/media"]\ncommercials = false\n{extra}\n')
    cli("mkdir", "-p", f"{scratch_dir}/media")
    cli("touch", f"{scratch_dir}/media/acceptance_show_s01e01.mp4")
    cli("sh", "-c", f"cat > {scratch_dir}/anjtv.toml <<'X'\n{toml}X")
    result = cli("anjtv-build", "--config", f"{scratch_dir}/anjtv.toml", "--out", f"{scratch_dir}/confs",
                 "--json", env={"ANJTV_MEDIA_DIRS": scratch_dir})
    assert result.returncode == 0, result.stderr
    return next(s for s in json.loads(result.stdout) if s["channel_number"] == 95)


@pytest.mark.req("REQ-027")
def test_req027_build_disabled_channel_off_air(cli, scratch_dir):
    """[REQ-027][SPEC-001] enabled = false: off air (default when_inactive), still listed."""
    status = _build_status(cli, scratch_dir, "enabled = false")
    assert status["is_on_air"] is False and status["hidden"] is False


@pytest.mark.req("REQ-027")
def test_req027_build_outside_window_hidden(cli, scratch_dir):
    """[REQ-027][SPEC-001] Outside its window with when_inactive = "hidden", the channel is hidden."""
    today = _server_today(cli)
    window = f'{{ start = "{_mmdd(today + timedelta(days=30))}", end = "{_mmdd(today + timedelta(days=40))}" }}'
    status = _build_status(cli, scratch_dir, f'when_inactive = "hidden"\navailability = [{window}]')
    assert status["is_on_air"] is False and status["hidden"] is True


@pytest.mark.req("REQ-027")
def test_req027_build_window_wrapping_new_year(cli, scratch_dir):
    """[REQ-027][SPEC-001] A window that wraps the new year, with today inside it, is on air."""
    today = _server_today(cli)
    window = f'{{ start = "{_mmdd(today - timedelta(days=1))}", end = "{_mmdd(today - timedelta(days=2))}" }}'
    assert _build_status(cli, scratch_dir, f"availability = [{window}]")["is_on_air"] is True


@pytest.mark.req("REQ-027")
def test_req027_build_no_availability_year_round(cli, scratch_dir):
    """[REQ-027][SPEC-001] No availability means always on air."""
    assert _build_status(cli, scratch_dir, "")["is_on_air"] is True
