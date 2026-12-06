"""[REQ-006][SPEC-001] Automatic refresh from Plex webhooks."""
import json
import time

import requests

import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]



def _post(base_url, secret, event):
    return requests.post(f"{base_url}/v1/plex/webhooks?key={secret}",
                         data={"payload": json.dumps({"event": event})}, timeout=(5, 30))


def _last_sync(admin):
    return admin("GET", "/v1/sync-runs/latest").json()


@pytest.mark.req("REQ-006")
def test_req006_library_new_triggers_sync(base_url, webhook_secret, admin):
    """[REQ-006][SPEC-001] library.new returns 204 and a sync runs within 10 minutes."""
    before = _last_sync(admin)["started_at"]
    assert _post(base_url, webhook_secret, "library.new").status_code == 204
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        latest = _last_sync(admin)
        if latest["started_at"] > before and latest["trigger"] == "webhook":
            return
        time.sleep(15)
    pytest.fail("no webhook-triggered sync within 10 minutes")


@pytest.mark.req("REQ-006")
def test_req006_burst_of_webhooks_batched(base_url, webhook_secret, admin):
    """[REQ-006][SPEC-001] Several library.new events close together cause one sync."""
    before = _last_sync(admin)["run_count"]
    for _ in range(5):
        _post(base_url, webhook_secret, "library.new")
    time.sleep(600)
    assert _last_sync(admin)["run_count"] - before == 1


@pytest.mark.req("REQ-006")
@pytest.mark.parametrize("event", ["media.play", "media.pause", "library.on.deck"])
def test_req006_other_events_ignored(base_url, webhook_secret, admin, event):
    """[REQ-006][SPEC-001] Other events return 204 and trigger nothing."""
    before = _last_sync(admin)["run_count"]
    assert _post(base_url, webhook_secret, event).status_code == 204
    time.sleep(30)
    assert _last_sync(admin)["run_count"] == before


@pytest.mark.req("REQ-006")
def test_req006_nightly_sync_scheduled(admin):
    """[REQ-006][SPEC-001] A nightly sync is scheduled even without webhooks."""
    latest = _last_sync(admin)
    assert latest["next_scheduled_at"].endswith("Z")
