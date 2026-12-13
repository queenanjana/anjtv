"""[REQ-022][SPEC-005] Device list: each device's user, pages of 50, search by user."""

import time

import pytest

from tests.acceptance.access.mailbox import unique_address

pytestmark = [pytest.mark.spec("SPEC-005"), pytest.mark.pending]


def _pair_for(anon, admin, user_id, name):
    pairing = anon("POST", "/v1/device-pairings").json()
    admin("POST", f"/v1/device-pairings/{pairing['pairing_id']}/approval",
          json={"device_name": name, "user_id": user_id})
    return anon("GET", f"/v1/device-pairings/{pairing['pairing_id']}").json()["device_id"]


@pytest.mark.req("REQ-022")
def test_req022_devices_show_their_user_and_filter_by_it(anon, admin):
    """[REQ-022][SPEC-005] Each device lists its user; `user` filters by email, case-insensitive."""
    address = unique_address()
    user = admin("POST", "/v1/users", json={"email": address}).json()
    device_id = _pair_for(anon, admin, user["user_id"], "acceptance-list-user")
    found = admin("GET", "/v1/devices", params={"user": address.split("@")[0].upper()}).json()
    assert [d["device_id"] for d in found["devices"]] == [device_id]
    assert found["devices"][0]["user_email"] == address and found["total"] == 1
    admin("DELETE", f"/v1/devices/{device_id}")


@pytest.mark.req("REQ-022")
def test_req022_pages_of_fifty(anon, admin):
    """[REQ-022][SPEC-005] 51 devices for one user come back as a page of 50 and a page of 1."""
    address = unique_address()
    user = admin("POST", "/v1/users", json={"email": address}).json()
    device_ids = []
    for i in range(51):
        device_ids.append(_pair_for(anon, admin, user["user_id"], f"acceptance-page-{i}"))
        if i % 5 == 4:  # stay under the pairing limit of 5 open and 10 a minute (REQ-021)
            time.sleep(31)
    first = admin("GET", "/v1/devices", params={"user": address}).json()
    second = admin("GET", "/v1/devices", params={"user": address, "page": 2}).json()
    assert first["page_size"] == 50 and first["total"] == 51 and len(first["devices"]) == 50
    assert second["page"] == 2 and len(second["devices"]) == 1
    for device_id in device_ids:
        admin("DELETE", f"/v1/devices/{device_id}")
