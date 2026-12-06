"""[REQ-022][SPEC-001] Device management: list, last seen, revoke."""
import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]



def _pair(anon, admin, name):
    pairing = anon("POST", "/v1/device-pairings").json()
    admin("POST", f"/v1/device-pairings/{pairing['pairing_id']}/approval", json={"device_name": name})
    result = anon("GET", f"/v1/device-pairings/{pairing['pairing_id']}").json()
    return result["device_id"], {"Authorization": f"Bearer {result['device_token']}"}


@pytest.mark.req("REQ-022")
def test_req022_list_shows_last_seen(anon, admin):
    """[REQ-022][SPEC-001] Devices list with name and last-seen time/address after use."""
    device_id, headers = _pair(anon, admin, "acceptance-list")
    anon("GET", "/v1/channels", headers=headers)
    devices = {d["device_id"]: d for d in admin("GET", "/v1/devices").json()["devices"]}
    device = devices[device_id]
    assert device["device_name"] == "acceptance-list"
    assert device["created_at"].endswith("Z") and device["last_seen_at"].endswith("Z")
    assert device["last_seen_address"]
    admin("DELETE", f"/v1/devices/{device_id}")


@pytest.mark.req("REQ-022")
def test_req022_revoke_blocks_next_request(anon, admin):
    """[REQ-022][SPEC-001] A revoked device gets 401 on its next request."""
    device_id, headers = _pair(anon, admin, "acceptance-revoke")
    assert anon("GET", "/v1/channels", headers=headers).status_code == 200
    assert admin("DELETE", f"/v1/devices/{device_id}").status_code == 204
    assert anon("GET", "/v1/channels", headers=headers).status_code == 401
