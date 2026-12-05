"""[REQ-008][SPEC-001] Continuous schedule."""
from datetime import datetime, timedelta, timezone

import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]



def _parse(ts):
    assert ts.endswith("Z")
    return datetime.fromisoformat(ts[:-1]).replace(tzinfo=timezone.utc)


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def _programs(api, start, hours, channel):
    guide = api("GET", "/v1/guide", params={"start_time": _iso(start), "hours": hours}).json()
    return next(c for c in guide["channels"] if c["channel_number"] == channel)["programs"]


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


@pytest.mark.req("REQ-008")
@pytest.mark.parametrize("channel", [2, 4])  # 2 = episodic, 4 = movies
def test_req008_programs_start_on_slot_boundaries(api, channel):
    """[REQ-008][SPEC-001] Programs start on 30-minute boundaries."""
    for program in _programs(api, datetime.now(timezone.utc), 24, channel):
        start = _parse(program["start_time"])
        assert start.minute in (0, 30) and start.second == 0
