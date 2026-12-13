"""[REQ-035][REQ-021][SPEC-005] Users: registered by invite or by the admin; TVs belong to them."""

import os

import pytest

from tests.acceptance.access.mailbox import unique_address

pytestmark = [pytest.mark.spec("SPEC-005"), pytest.mark.pending]


def _users(admin):
    return {u["email"]: u for u in admin("GET", "/v1/users").json()["users"]}


@pytest.mark.req("REQ-035")
def test_req035_invite_registers_a_user_once(admin):
    """[REQ-035][SPEC-005] An invite registers its email as a user with a sequence id, once."""
    address = unique_address()
    invite = admin("POST", "/v1/invites", json={"email": address}).json()
    user = _users(admin)[address]
    assert isinstance(user["user_id"], int) and user["user_id"] == invite["user_id"]
    assert user["created_at"].endswith("Z") and user["device_count"] == 0
    admin("DELETE", f"/v1/invites/{invite['invite_id']}")
    again = admin("POST", "/v1/invites", json={"email": address.upper()}).json()
    assert again["user_id"] == user["user_id"]
    admin("DELETE", f"/v1/invites/{again['invite_id']}")


@pytest.mark.req("REQ-035")
def test_req035_admin_adds_users_in_order(admin):
    """[REQ-035][SPEC-005] Users added by the admin get increasing ids; duplicates 409, malformed 422."""
    first = admin("POST", "/v1/users", json={"email": unique_address()})
    second = admin("POST", "/v1/users", json={"email": unique_address()})
    assert first.status_code == second.status_code == 201
    assert second.json()["user_id"] > first.json()["user_id"]
    assert admin("POST", "/v1/users", json={"email": first.json()["email"].upper()}).status_code == 409
    assert admin("POST", "/v1/users", json={"email": "not-an-address"}).status_code == 422


@pytest.mark.req("REQ-035")
def test_req035_admin_email_is_a_user(admin):
    """[REQ-035][SPEC-005] ANJTV_ADMIN_EMAIL (staging: ACCEPTANCE_ADMIN_EMAIL) is a registered user."""
    address = os.environ.get("ACCEPTANCE_ADMIN_EMAIL")
    if not address:
        pytest.fail("ACCEPTANCE_ADMIN_EMAIL is not set")
    assert address.lower() in {email.lower() for email in _users(admin)}


@pytest.mark.req("REQ-035", "REQ-022")
def test_req035_every_device_has_a_user(admin):
    """[REQ-035][SPEC-005] Devices paired before users existed belong to the admin user."""
    devices = admin("GET", "/v1/devices").json()["devices"]
    assert all(d["user_id"] is not None and d["user_email"] for d in devices)


@pytest.mark.req("REQ-021")
def test_req021_approval_assigns_a_user(anon, admin):
    """[REQ-021][SPEC-005] A console approval can name the user the TV belongs to."""
    user = admin("POST", "/v1/users", json={"email": unique_address()}).json()
    pairing = anon("POST", "/v1/device-pairings").json()
    approval = admin("POST", f"/v1/device-pairings/{pairing['pairing_id']}/approval",
                     json={"device_name": "acceptance-user-tv", "user_id": user["user_id"]})
    assert approval.status_code == 201
    device_id = anon("GET", f"/v1/device-pairings/{pairing['pairing_id']}").json()["device_id"]
    devices = {d["device_id"]: d for d in admin("GET", "/v1/devices", params={"user": user["email"]}).json()["devices"]}
    assert devices[device_id]["user_id"] == user["user_id"]
    admin("DELETE", f"/v1/devices/{device_id}")


@pytest.mark.req("REQ-035", "REQ-004")
def test_req035_users_need_the_admin_key(anon, api):
    """[REQ-035][REQ-004][SPEC-005] The user endpoints need the admin key; a device token isn't enough."""
    for client in (anon, api):
        assert client("GET", "/v1/users").status_code == 401
        assert client("POST", "/v1/users", json={"email": unique_address()}).status_code == 401
