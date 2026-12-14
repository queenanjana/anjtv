"""[REQ-013][REQ-008] Guide details survive the daily schedule extend (bug fix, 2026-12-14)."""

from datetime import datetime, timedelta, timezone

import pytest


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


@pytest.mark.req("REQ-013")
@pytest.mark.req("REQ-008")
def test_req013_guide_details_survive_daily_extend(api, cli):
    """[REQ-013] Programs scheduled before the daily extend keep their details after it."""
    params = {"start_time": _iso(datetime.now(timezone.utc) + timedelta(hours=1)), "hours": 6}
    before = api("GET", "/v1/guide", params=params).json()["channels"]
    assert any(c["programs"] for c in before), "no programs scheduled to compare"
    # What anjtv-schedule.timer runs: the catalogue is rebuilt, the schedule kept and extended.
    result = cli("anjtv-build", "--no-env-file", "--extend", timeout=1800)
    assert result.returncode == 0, result.stderr[-2000:]
    after = api("GET", "/v1/guide", params=params).json()["channels"]
    assert after == before
