# Change history
# 2026-12-13T20:45:00.000Z SPEC-005 (REQ-034, REQ-033): previously redeemed a code on its own and
#   checked `invite_email` on devices; SPEC-005's revision makes codes belong to users, so a
#   redemption sends the email with the code and devices show `user_email`. Now sends both and
#   checks `user_email`. Approved by: 223433117+queenanjana@users.noreply.github.com (chat, 2026-12-13T20:45:24.000Z).
"""[REQ-033][SPEC-005] Email invites: send, list, resend, cancel."""

import pytest

from tests.acceptance.access.mailbox import (
    REJECTED_DOMAIN,
    code_in,
    latest_code,
    unique_address,
    wait_for_messages,
    wait_out_lockout,
)

pytestmark = [pytest.mark.spec("SPEC-005")]

CODE_ALPHABET = set("ABCDEFGHJKLMNPQRSTUVWXYZ23456789")


def _invite(admin, address):
    response = admin("POST", "/v1/invites", json={"email": address})
    assert response.status_code == 201, response.text
    return response.json()


def _invites(admin):
    return {i["invite_id"]: i for i in admin("GET", "/v1/invites").json()["invites"]}


def _redeem(anon, address, code):
    return anon("POST", "/v1/invite-redemptions", json={"email": address, "invite_code": code})


@pytest.mark.req("REQ-033")
def test_req033_invite_emails_code_valid_24_hours(admin, cli):
    """[REQ-033][SPEC-005] An invite emails a 6-character code; the response doesn't contain it."""
    from datetime import datetime

    address = unique_address()
    invite = _invite(admin, address)
    assert invite["email"] == address and invite["status"] == "pending"
    created = datetime.fromisoformat(invite["created_at"].replace("Z", "+00:00"))
    expires = datetime.fromisoformat(invite["expires_at"].replace("Z", "+00:00"))
    assert abs((expires - created).total_seconds() - 24 * 3600) < 60
    message = wait_for_messages(cli, address, 1)[0]
    code = code_in(message)
    assert len(code) == 6 and set(code) <= CODE_ALPHABET
    assert code not in str(invite)
    admin("DELETE", f"/v1/invites/{invite['invite_id']}")


@pytest.mark.req("REQ-033")
def test_req033_malformed_or_duplicate_refused(admin):
    """[REQ-033][SPEC-005] A malformed address gets 422, a second pending invite to one address 409."""
    malformed = admin("POST", "/v1/invites", json={"email": "not-an-address"})
    assert malformed.status_code == 422
    assert malformed.headers["Content-Type"].startswith("application/problem+json")
    address = unique_address()
    invite = _invite(admin, address)
    duplicate = admin("POST", "/v1/invites", json={"email": address})
    assert duplicate.status_code == 409
    assert duplicate.headers["Content-Type"].startswith("application/problem+json")
    admin("DELETE", f"/v1/invites/{invite['invite_id']}")


@pytest.mark.req("REQ-033")
def test_req033_sent_over_tls(admin, cli):
    """[REQ-033][SPEC-005] The invite email goes out over a TLS SMTP session."""
    address = unique_address()
    invite = _invite(admin, address)
    message = wait_for_messages(cli, address, 1)[0]
    assert message["X-Fake-Smtp-Tls"] == "yes"
    admin("DELETE", f"/v1/invites/{invite['invite_id']}")


@pytest.mark.req("REQ-033")
def test_req033_failed_send_kept_for_resend(admin):
    """[REQ-033][SPEC-005] A refused send answers 502 and keeps the invite as send_failed."""
    address = unique_address(REJECTED_DOMAIN)
    response = admin("POST", "/v1/invites", json={"email": address})
    assert response.status_code == 502
    assert response.headers["Content-Type"].startswith("application/problem+json")
    assert "SMTP_PASSWORD" not in response.text
    failed = [i for i in _invites(admin).values() if i["email"] == address]
    assert [i["status"] for i in failed] == ["send_failed"]
    admin("DELETE", f"/v1/invites/{failed[0]['invite_id']}")


@pytest.mark.req("REQ-033")
def test_req033_list_shows_status_and_redemption(admin, anon, cli):
    """[REQ-033][SPEC-005] The list shows each invite's status, times, and what redeemed it."""
    address = unique_address()
    invite = _invite(admin, address)
    listed = _invites(admin)[invite["invite_id"]]
    assert listed["status"] == "pending" and listed["created_at"].endswith("Z") and listed["expires_at"].endswith("Z")
    redeemed = _redeem(anon, address, latest_code(cli, address)).json()
    listed = _invites(admin)[invite["invite_id"]]
    assert listed["status"] == "redeemed"
    assert listed["redeemed_at"].endswith("Z") and listed["redeemed_address"]
    assert listed["device_id"] == redeemed["device_id"]
    admin("DELETE", f"/v1/devices/{redeemed['device_id']}")


@pytest.mark.req("REQ-033")
def test_req033_resend_replaces_code(admin, anon, cli):
    """[REQ-033][SPEC-005] A resend emails a new code and the old one stops working."""
    address = unique_address()
    invite = _invite(admin, address)
    old_code = latest_code(cli, address)
    resend = admin("POST", f"/v1/invites/{invite['invite_id']}/resends")
    assert resend.status_code == 201, resend.text
    assert resend.json()["expires_at"] >= invite["expires_at"]
    new_code = latest_code(cli, address, count=2)
    assert new_code != old_code
    assert _redeem(anon, address, old_code).status_code == 400
    redeemed = _redeem(anon, address, new_code)
    assert redeemed.status_code == 201
    admin("DELETE", f"/v1/devices/{redeemed.json()['device_id']}")
    wait_out_lockout()


@pytest.mark.req("REQ-033")
def test_req033_cancel_keeps_record(admin, anon, cli):
    """[REQ-033][SPEC-005] A cancelled invite's code stops working; the invite stays listed as cancelled."""
    address = unique_address()
    invite = _invite(admin, address)
    code = latest_code(cli, address)
    assert admin("DELETE", f"/v1/invites/{invite['invite_id']}").status_code == 204
    assert _invites(admin)[invite["invite_id"]]["status"] == "cancelled"
    assert _redeem(anon, address, code).status_code == 400
    wait_out_lockout()


@pytest.mark.req("REQ-033")
def test_req033_redeemed_cannot_be_resent_or_cancelled(admin, anon, cli):
    """[REQ-033][SPEC-005] Resend and cancel of a redeemed invite are refused with 409."""
    address = unique_address()
    invite = _invite(admin, address)
    redeemed = _redeem(anon, address, latest_code(cli, address)).json()
    assert admin("POST", f"/v1/invites/{invite['invite_id']}/resends").status_code == 409
    assert admin("DELETE", f"/v1/invites/{invite['invite_id']}").status_code == 409
    admin("DELETE", f"/v1/devices/{redeemed['device_id']}")


@pytest.mark.req("REQ-033")
def test_req033_codes_stored_hashed(admin, cli):
    """[REQ-033][SPEC-005] The database holds a hash of the invite code, never the code."""
    address = unique_address()
    invite = _invite(admin, address)
    code = latest_code(cli, address)
    db = cli("sh", "-c", '. /etc/anjtv/anjtv.env && printf %s "${ANJTV_DB_PATH:-/var/lib/anjtv/anjtv.db}"').stdout
    dump = cli("sqlite3", db, ".dump anjtv_invites").stdout
    assert address in dump and code not in dump
    admin("DELETE", f"/v1/invites/{invite['invite_id']}")


@pytest.mark.req("REQ-033", "REQ-004")
def test_req033_admin_key_required(anon, api):
    """[REQ-033][REQ-004][SPEC-005] Invite endpoints need the admin key; a device token isn't enough."""
    for client in (anon, api):
        assert client("GET", "/v1/invites").status_code == 401
        assert client("POST", "/v1/invites", json={"email": unique_address()}).status_code == 401
