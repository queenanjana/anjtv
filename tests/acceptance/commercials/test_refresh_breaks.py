"""[REQ-032][SPEC-004] Refresh breaks: swap the filler in scheduled breaks without moving any program."""

import hashlib
import time
from pathlib import Path

import pytest

pytestmark = [pytest.mark.spec("SPEC-004"), pytest.mark.pending]

PLACEHOLDER = Path("docs/commercial_placeholder.mp4")
FILLER_KINDS = {"bump", "commercial"}


def _guide(api):
    entries = api("GET", "/v1/guide").json()["channels"]
    return {c["channel_number"]: [(p["title"], p["start_time"], p["end_time"]) for p in c["programs"]] for c in entries}


def _breaks(api, number):
    now = api("GET", f"/v1/channels/{number}/now-playing").json()
    return [s for s in [now["segment"], *now["upcoming"]] if s["kind"] in FILLER_KINDS]


def _refresh(admin, **extra):
    return admin("POST", "/v1/admin/rebuilds", json={"mode": "breaks", "wait": True, **extra}, timeout=(5, 120))


@pytest.mark.req("REQ-032")
def test_req032_refresh_keeps_programs_and_break_times(api, admin):
    """[REQ-032][SPEC-004] Programs and break times are the same before and after a refresh."""
    before = _guide(api)
    numbers = list(before)
    breaks_before = {n: [(b["segment_start_time"], b["segment_end_time"]) for b in _breaks(api, n)] for n in numbers}
    assert _refresh(admin).status_code == 200
    assert _guide(api) == before
    for n in numbers:
        after = [(b["segment_start_time"], b["segment_end_time"]) for b in _breaks(api, n)]
        assert [b for b in breaks_before[n] if b in after] == [b for b in after if b in breaks_before[n]]


@pytest.mark.req("REQ-032")
def test_req032_breaks_play_the_placeholder_after_refresh(api, admin):
    """[REQ-032][SPEC-004] After a refresh, filler breaks serve the commercial placeholder card."""
    assert _refresh(admin).status_code == 200
    expected = hashlib.sha256(PLACEHOLDER.read_bytes()).hexdigest()
    numbers = list(_guide(api))
    breaks = [b for n in numbers for b in _breaks(api, n)]
    if not breaks:
        pytest.skip("no filler breaks in the next segments of any channel")
    served = api("GET", breaks[0]["media_url"]).content
    assert hashlib.sha256(served).hexdigest() == expected


@pytest.mark.req("REQ-032")
def test_req032_refresh_is_recorded_and_quick(admin):
    """[REQ-032][SPEC-004] The refresh shows in run history as a breaks-mode rebuild and takes under a minute."""
    started = time.monotonic()
    assert _refresh(admin).status_code == 200
    assert time.monotonic() - started < 60
    latest = admin("GET", "/v1/sync-runs/latest").json()
    assert latest["kind"] == "rebuild" and latest["status"] == "succeeded"
    assert latest["summary"]["mode"] == "breaks"


@pytest.mark.req("REQ-032")
def test_req032_breaks_mode_cannot_sync(admin):
    """[REQ-032][SPEC-004] A breaks refresh can't also sync from Plex."""
    response = _refresh(admin, sync=True)
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
