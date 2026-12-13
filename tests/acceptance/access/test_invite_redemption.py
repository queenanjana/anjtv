"""[REQ-034][SPEC-005] Invite redemption: one-time codes that sign a device in."""

import pytest

from tests.acceptance.access.mailbox import latest_code, unique_address, wait_out_lockout

pytestmark = [pytest.mark.spec("SPEC-005"), pytest.mark.pending]


def _invite(admin, cli):
    address = unique_address()
    invite = admin("POST", "/v1/invites", json={"email": address}).json()
    return invite, address, latest_code(cli, address)


def _redeem(anon, code, **extra):
    return anon("POST", "/v1/invite-redemptions", json={"invite_code": code, **extra})


@pytest.mark.req("REQ-034")
def test_req034_code_creates_device_once(admin, anon, cli):
    """[REQ-034][SPEC-005] A valid code (any case, with a dash) returns a working device token."""
    invite, address, code = _invite(admin, cli)
    typed = f"{code[:3].lower()}-{code[3:]}"
    response = _redeem(anon, typed)
    assert response.status_code == 201, response.text
    body = response.json()
    headers = {"Authorization": f"Bearer {body['device_token']}"}
    assert anon("GET", "/v1/channels", headers=headers).status_code == 200
    devices = {d["device_id"]: d for d in admin("GET", "/v1/devices").json()["devices"]}
    assert devices[body["device_id"]]["device_name"] == address
    listed = {i["invite_id"]: i for i in admin("GET", "/v1/invites").json()["invites"]}[invite["invite_id"]]
    assert listed["status"] == "redeemed" and listed["device_id"] == body["device_id"]
    admin("DELETE", f"/v1/devices/{body['device_id']}")


@pytest.mark.req("REQ-034")
def test_req034_device_name_can_be_given(admin, anon, cli):
    """[REQ-034][SPEC-005] A device_name sent with the code names the device."""
    _, _, code = _invite(admin, cli)
    body = _redeem(anon, code, device_name="living-room-tv").json()
    devices = {d["device_id"]: d for d in admin("GET", "/v1/devices").json()["devices"]}
    assert devices[body["device_id"]]["device_name"] == "living-room-tv"
    admin("DELETE", f"/v1/devices/{body['device_id']}")


@pytest.mark.req("REQ-034")
def test_req034_refusals_look_the_same(admin, anon, cli):
    """[REQ-034][SPEC-005] Unknown, cancelled, replaced and used codes all get the same 400."""
    _, _, used_code = _invite(admin, cli)
    device_id = _redeem(anon, used_code).json()["device_id"]
    cancelled_invite, _, cancelled_code = _invite(admin, cli)
    admin("DELETE", f"/v1/invites/{cancelled_invite['invite_id']}")
    replaced_invite, replaced_address, replaced_code = _invite(admin, cli)
    admin("POST", f"/v1/invites/{replaced_invite['invite_id']}/resends")
    latest_code(cli, replaced_address, count=2)
    refusals = [_redeem(anon, code) for code in ("ZZZZZZ", cancelled_code, replaced_code, used_code)]
    assert {r.status_code for r in refusals} == {400}
    assert all(r.headers["Content-Type"].startswith("application/problem+json") for r in refusals)
    assert len({(r.json()["title"], r.json().get("detail")) for r in refusals}) == 1
    admin("DELETE", f"/v1/invites/{replaced_invite['invite_id']}")
    admin("DELETE", f"/v1/devices/{device_id}")
    wait_out_lockout()


@pytest.mark.req("REQ-034")
def test_req034_redeemed_code_never_works_again(admin, anon, cli):
    """[REQ-034][SPEC-005] A redeemed code is refused even after its device is revoked."""
    _, _, code = _invite(admin, cli)
    device_id = _redeem(anon, code).json()["device_id"]
    assert _redeem(anon, code).status_code == 400
    admin("DELETE", f"/v1/devices/{device_id}")
    assert _redeem(anon, code).status_code == 400
    wait_out_lockout()


@pytest.mark.req("REQ-034")
def test_req034_failed_attempts_lock_the_address(admin, anon, cli):
    """[REQ-034][SPEC-005] After 5 failures an address gets 429 with Retry-After, even for a good code."""
    _, _, good_code = _invite(admin, cli)
    statuses = [_redeem(anon, "ZZZZZZ").status_code for _ in range(5)]
    assert statuses == [400] * 5
    locked = _redeem(anon, good_code)
    assert locked.status_code == 429
    assert 0 < int(locked.headers["Retry-After"]) <= 15 * 60
    wait_out_lockout()
    assert _redeem(anon, good_code).status_code == 201


@pytest.mark.req("REQ-034")
def test_req034_devices_show_invite_and_revoke_keeps_it_redeemed(admin, anon, cli):
    """[REQ-034][SPEC-005] The device list names the invite; revoking stops the token, the invite stays redeemed."""
    invite, address, code = _invite(admin, cli)
    body = _redeem(anon, code).json()
    devices = {d["device_id"]: d for d in admin("GET", "/v1/devices").json()["devices"]}
    assert devices[body["device_id"]]["invite_email"] == address
    assert admin("DELETE", f"/v1/devices/{body['device_id']}").status_code == 204
    headers = {"Authorization": f"Bearer {body['device_token']}"}
    assert anon("GET", "/v1/channels", headers=headers).status_code == 401
    listed = {i["invite_id"]: i for i in admin("GET", "/v1/invites").json()["invites"]}[invite["invite_id"]]
    assert listed["status"] == "redeemed"
