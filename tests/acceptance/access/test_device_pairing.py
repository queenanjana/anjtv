"""[REQ-021][SPEC-001] Device pairing."""
import re
import time

import pytest

pytestmark = [pytest.mark.spec("SPEC-001")]



def _start(anon):
    response = anon("POST", "/v1/device-pairings")
    assert response.status_code == 201
    return response.json()


@pytest.mark.req("REQ-021")
def test_req021_pairing_issues_code_and_token_once(anon, admin):
    """[REQ-021][SPEC-001] Approved pairing yields a working token exactly once."""
    pairing = _start(anon)
    assert re.fullmatch(r"[A-Z0-9]{6}", pairing["pairing_code"])
    assert pairing["expires_at"].endswith("Z")
    listed = admin("GET", "/v1/device-pairings").json()["pairings"]
    assert pairing["pairing_code"] in [p["pairing_code"] for p in listed]
    approval = admin("POST", f"/v1/device-pairings/{pairing['pairing_id']}/approval",
                     json={"device_name": "acceptance-pairing"})
    assert approval.status_code == 201
    first = anon("GET", f"/v1/device-pairings/{pairing['pairing_id']}").json()
    token = first["device_token"]
    second = anon("GET", f"/v1/device-pairings/{pairing['pairing_id']}").json()
    assert "device_token" not in second
    channels = anon("GET", "/v1/channels", headers={"Authorization": f"Bearer {token}"})
    assert channels.status_code == 200
    admin("DELETE", f"/v1/devices/{first['device_id']}")


@pytest.mark.req("REQ-021")
def test_req021_reused_or_unknown_code_refused(anon, admin):
    """[REQ-021][SPEC-001] Approving an unknown or already-used pairing fails with problem details."""
    unknown = admin("POST", "/v1/device-pairings/does-not-exist/approval", json={"device_name": "x"})
    assert unknown.status_code == 404
    pairing = _start(anon)
    url = f"/v1/device-pairings/{pairing['pairing_id']}/approval"
    assert admin("POST", url, json={"device_name": "acceptance-reuse"}).status_code == 201
    again = admin("POST", url, json={"device_name": "acceptance-reuse"})
    assert again.status_code == 409
    assert again.headers["Content-Type"].startswith("application/problem+json")
    device_id = anon("GET", f"/v1/device-pairings/{pairing['pairing_id']}").json()["device_id"]
    admin("DELETE", f"/v1/devices/{device_id}")


@pytest.mark.req("REQ-021")
def test_req021_rate_limited(anon):
    """[REQ-021][SPEC-001] More than 10 pairing requests a minute, or 5 open, are refused."""
    statuses = [anon("POST", "/v1/device-pairings").status_code for _ in range(11)]
    assert 429 in statuses
    time.sleep(61)


@pytest.mark.req("REQ-021")
def test_req021_expiry_is_ten_minutes(anon):
    """[REQ-021][SPEC-001] Codes expire 10 minutes after creation."""
    from datetime import datetime
    pairing = _start(anon)
    # both stamps come from the server's clock, so the test runner's clock skew doesn't matter
    created, expires = (datetime.fromisoformat(pairing[k].replace("Z", "+00:00")) for k in ("created_at", "expires_at"))
    assert (expires - created).total_seconds() == 600
