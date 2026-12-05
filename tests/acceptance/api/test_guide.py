"""[REQ-013][SPEC-001] Guide data."""
from datetime import datetime, timedelta, timezone

import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]


FIELDS = ("title", "show_title", "season_number", "episode_number", "year", "summary", "start_time", "end_time")


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


@pytest.mark.req("REQ-013")
def test_req013_programs_overlap_window(api):
    """[REQ-013][SPEC-001] Guide returns programs overlapping the window, with fields."""
    start = datetime.now(timezone.utc)
    response = api("GET", "/v1/guide", params={"start_time": _iso(start), "hours": 3})
    assert response.status_code == 200
    end = _iso(start + timedelta(hours=3))
    for channel in response.json()["channels"]:
        for program in channel["programs"]:
            assert all(f in program for f in FIELDS)
            assert program["start_time"] < end and program["end_time"] > _iso(start)
            assert program["start_time"].endswith("Z") and len(program["start_time"]) == 24


@pytest.mark.req("REQ-013")
def test_req013_commercials_folded_into_programs(api):
    """[REQ-013][SPEC-001] Breaks aren't separate guide entries."""
    guide = api("GET", "/v1/guide", params={"hours": 6}).json()
    for channel in guide["channels"]:
        assert all(p.get("kind", "program") == "program" for p in channel["programs"])


@pytest.mark.req("REQ-013")
@pytest.mark.parametrize("params", [{"hours": 0}, {"hours": 25}, {"start_time": "2026-12-05T10:00:00"}])
def test_req013_bad_params_are_400_problem(api, params):
    """[REQ-013][SPEC-001] Out-of-range hours or zone-less time give 400 problem details."""
    response = api("GET", "/v1/guide", params=params)
    assert response.status_code == 400
    assert response.headers["Content-Type"].startswith("application/problem+json")
