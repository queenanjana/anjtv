"""[REQ-008][SPEC-001] Continuous schedule."""
from datetime import datetime, timedelta, timezone
import json

import pytest

pytestmark = [pytest.mark.spec("SPEC-001")]

def _parse(ts):
    assert ts.endswith("Z")
    return datetime.fromisoformat(ts[:-1]).replace(tzinfo=timezone.utc)


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def _programs(api, start, hours, channel):
    guide = api("GET", "/v1/guide", params={"start_time": _iso(start), "hours": hours}).json()
    return next(c for c in guide["channels"] if c["channel_number"] == channel)["programs"]


@pytest.mark.pending  # needs /v1/guide (PHASE-05)
@pytest.mark.req("REQ-008")
@pytest.mark.parametrize("channel", [2, 4])
def test_req008_gapless_seven_days(api, channel):
    """[REQ-008][SPEC-001] Every channel is scheduled gaplessly for 7 days ahead."""
    start = datetime.now(timezone.utc)
    for day in range(7):
        window = start + timedelta(days=day)
        programs = _programs(api, window, 24, channel)
        assert _parse(programs[0]["start_time"]) <= window
        for prev, nxt in zip(programs, programs[1:]):
            assert prev["end_time"] == nxt["start_time"]
        assert _parse(programs[-1]["end_time"]) >= window + timedelta(hours=24)


@pytest.mark.pending  # needs /v1/guide (PHASE-05)
@pytest.mark.req("REQ-008")
@pytest.mark.parametrize("channel", [2, 4])  # 2 = episodic, 4 = movies
def test_req008_programs_start_on_slot_boundaries(api, channel):
    """[REQ-008][SPEC-001] Programs start on 30-minute boundaries."""
    for program in _programs(api, datetime.now(timezone.utc), 24, channel):
        start = _parse(program["start_time"])
        assert start.minute in (0, 30) and start.second == 0


# PHASE-01 has no /v1/guide yet: these read the same schedule through the FS42 API (admin key).
# FS42 stores naive server-local times, so "now" comes from the backend host.

def _server_now(cli):
    return datetime.fromisoformat(cli("date", "+%Y-%m-%dT%H:%M:%S").stdout.strip())


def _on_air_station(cli, channel):
    statuses = json.loads(cli("cat", "/var/lib/anjtv/channel-status.json").stdout)
    status = next(s for s in statuses if s["channel_number"] == channel)
    assert status["is_on_air"], f"channel {channel} is off air: {status['off_air_reasons']} (seed media?)"
    return status["name"]


def _fs42_blocks(admin, name, start, end):
    response = admin("GET", "/schedules/all", params={"start": start.isoformat(), "end": end.isoformat()})
    assert response.status_code == 200
    return [(datetime.fromisoformat(b["start_time"]), datetime.fromisoformat(b["end_time"]))
            for b in response.json()["schedules"].get(name, [])]


@pytest.mark.req("REQ-008")
def test_req008_station_schedule_gapless_seven_days(admin, cli):
    """[REQ-008][SPEC-001] An on-air channel's FS42 schedule covers the next 7 days with no gaps."""
    now = _server_now(cli)
    blocks = _fs42_blocks(admin, _on_air_station(cli, 2), now, now + timedelta(days=7))
    assert blocks and blocks[0][0] <= now
    for (_, prev_end), (next_start, _) in zip(blocks, blocks[1:]):
        assert prev_end == next_start
    assert blocks[-1][1] >= now + timedelta(days=7)


@pytest.mark.req("REQ-008")
def test_req008_station_blocks_start_on_slot_boundaries(admin, cli):
    """[REQ-008][SPEC-001] Channel 2 (30-minute slots) starts every block on a 30-minute boundary."""
    now = _server_now(cli)
    for start, _ in _fs42_blocks(admin, _on_air_station(cli, 2), now, now + timedelta(days=1)):
        assert start.minute % 30 == 0 and start.second == 0
