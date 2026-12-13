"""[REQ-036][SPEC-005] New codes by email: same answer for anyone, limits, replaced codes."""

import pytest

from tests.acceptance.access.mailbox import latest_code, messages_to, unique_address, wait_for_messages

pytestmark = [pytest.mark.spec("SPEC-005"), pytest.mark.pending]


def _request(anon, address):
    return anon("POST", "/v1/code-requests", json={"email": address})


def _user(admin):
    address = unique_address()
    assert admin("POST", "/v1/users", json={"email": address}).status_code == 201
    return address


@pytest.mark.req("REQ-036")
def test_req036_same_answer_registered_or_not(admin, anon, cli):
    """[REQ-036][SPEC-005] Registered and unknown emails get the same 202; only the registered one gets mail."""
    registered, stranger = _user(admin), unique_address()
    first, second = _request(anon, registered), _request(anon, stranger)
    assert first.status_code == second.status_code == 202
    assert first.json() == second.json()
    wait_for_messages(cli, registered, 1)
    assert messages_to(cli, stranger) == []


@pytest.mark.req("REQ-036")
def test_req036_new_code_replaces_the_unused_one(admin, anon, cli):
    """[REQ-036][SPEC-005] A requested code works; the user's earlier unused code is replaced."""
    address = _user(admin)
    _request(anon, address)
    old = latest_code(cli, address)
    _request(anon, address)
    new = latest_code(cli, address, count=2)
    assert anon("POST", "/v1/invite-redemptions", json={"email": address, "invite_code": old}).status_code == 400
    redeemed = anon("POST", "/v1/invite-redemptions", json={"email": address, "invite_code": new})
    assert redeemed.status_code == 201
    statuses = [i["status"] for i in admin("GET", "/v1/invites").json()["invites"] if i["email"] == address]
    assert sorted(statuses) == ["redeemed", "replaced"]
    admin("DELETE", f"/v1/devices/{redeemed.json()['device_id']}")


@pytest.mark.req("REQ-036")
def test_req036_three_codes_an_hour_per_email(admin, anon, cli):
    """[REQ-036][SPEC-005] A fourth request within the hour answers the same but sends nothing."""
    address = _user(admin)
    answers = [_request(anon, address) for _ in range(4)]
    assert {a.status_code for a in answers} == {202}
    wait_for_messages(cli, address, 3)
    assert len(messages_to(cli, address)) == 3


@pytest.mark.req("REQ-036")
def test_req036_ten_requests_an_hour_per_address(anon):
    """[REQ-036][SPEC-005] One source address gets 429 with Retry-After after 10 requests in an hour.

    Run it last or alone: the address stays limited for the rest of the hour.
    """
    answers = [_request(anon, unique_address()) for _ in range(11)]
    assert answers[-1].status_code == 429 and int(answers[-1].headers["Retry-After"]) > 0
