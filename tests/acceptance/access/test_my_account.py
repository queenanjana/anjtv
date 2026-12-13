"""[REQ-037][REQ-036][SPEC-005] Account endpoints for a signed-in TV: who am I, my devices, unpair, new code."""

import pytest

from tests.acceptance.access.mailbox import latest_code, unique_address

pytestmark = [pytest.mark.spec("SPEC-005"), pytest.mark.pending]


def _sign_in(admin, anon, cli, address=None):
    """A new TV for `address` (a new user by default): (headers, device_id, address)."""
    address = address or unique_address()
    admin("POST", "/v1/users", json={"email": address})
    anon("POST", "/v1/code-requests", json={"email": address})
    count = len([i for i in admin("GET", "/v1/invites").json()["invites"] if i["email"] == address])
    body = anon("POST", "/v1/invite-redemptions",
                json={"email": address, "invite_code": latest_code(cli, address, count=count)}).json()
    return {"Authorization": f"Bearer {body['device_token']}"}, body["device_id"], address


@pytest.mark.req("REQ-037")
def test_req037_me_and_my_devices(admin, anon, cli):
    """[REQ-037][SPEC-005] A TV sees its user's email and only that user's TVs, marking itself."""
    first, first_id, address = _sign_in(admin, anon, cli)
    _, second_id, _ = _sign_in(admin, anon, cli, address)
    _, stranger_id, _ = _sign_in(admin, anon, cli)
    me = anon("GET", "/v1/me", headers=first).json()
    assert me["email"] == address and isinstance(me["user_id"], int)
    mine = {d["device_id"]: d for d in anon("GET", "/v1/me/devices", headers=first).json()["devices"]}
    assert set(mine) == {first_id, second_id}
    assert mine[first_id]["is_this_device"] and not mine[second_id]["is_this_device"]
    for device_id in (first_id, second_id, stranger_id):
        admin("DELETE", f"/v1/devices/{device_id}")


@pytest.mark.req("REQ-037")
def test_req037_unpair_own_devices_only(admin, anon, cli):
    """[REQ-037][SPEC-005] A TV can unpair its user's TVs (and itself), not anyone else's."""
    first, first_id, address = _sign_in(admin, anon, cli)
    second, second_id, _ = _sign_in(admin, anon, cli, address)
    _, stranger_id, _ = _sign_in(admin, anon, cli)
    assert anon("DELETE", f"/v1/me/devices/{stranger_id}", headers=first).status_code == 404
    assert anon("DELETE", f"/v1/me/devices/{second_id}", headers=first).status_code == 204
    assert anon("GET", "/v1/channels", headers=second).status_code == 401
    assert anon("DELETE", f"/v1/me/devices/{first_id}", headers=first).status_code == 204
    assert anon("GET", "/v1/me", headers=first).status_code == 401
    admin("DELETE", f"/v1/devices/{stranger_id}")


@pytest.mark.req("REQ-037", "REQ-036")
def test_req037_request_a_code_for_another_tv(admin, anon, cli):
    """[REQ-037][REQ-036][SPEC-005] A signed-in TV asks for a code for another TV; it goes to its user's email."""
    headers, device_id, address = _sign_in(admin, anon, cli)
    response = anon("POST", "/v1/me/code-requests", headers=headers)
    assert response.status_code == 202 and response.json()["email"] == address
    other = anon("POST", "/v1/invite-redemptions",
                 json={"email": address, "invite_code": latest_code(cli, address, count=2)})
    assert other.status_code == 201
    for d in (device_id, other.json()["device_id"]):
        admin("DELETE", f"/v1/devices/{d}")


@pytest.mark.req("REQ-037", "REQ-004")
def test_req037_needs_a_device_token(anon, admin):
    """[REQ-037][REQ-004][SPEC-005] The account endpoints need a device token; the admin key isn't one."""
    for client in (anon, admin):
        assert client("GET", "/v1/me").status_code == 401
        assert client("GET", "/v1/me/devices").status_code == 401
