"""[REQ-014][SPEC-001] Now playing / tune."""
from datetime import datetime, timezone

import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]



@pytest.mark.req("REQ-014")
def test_req014_current_segment_and_upcoming(api):
    """[REQ-014][SPEC-001] now-playing gives the live segment, offset and next 10."""
    response = api("GET", "/v1/channels/2/now-playing")
    assert response.status_code == 200
    body = response.json()
    segment = body["segment"]
    assert segment["kind"] in ("program", "commercial", "bump")
    assert segment["media_url"].startswith("/v1/media/")
    assert segment["offset_ms"] >= 0
    end = datetime.fromisoformat(segment["segment_end_time"][:-1]).replace(tzinfo=timezone.utc)
    assert end > datetime.now(timezone.utc)
    assert "title" in body["program"]
    assert len(body["upcoming"]) == 10


@pytest.mark.req("REQ-014")
def test_req014_unknown_channel_404_problem(api):
    """[REQ-014][SPEC-001] Unknown channel gives 404 problem details."""
    response = api("GET", "/v1/channels/999/now-playing")
    assert response.status_code == 404
    assert response.headers["Content-Type"].startswith("application/problem+json")
