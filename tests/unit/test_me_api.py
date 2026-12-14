"""[REQ-037][REQ-036][REQ-004] Account endpoints for a signed-in TV, and POST /v1/code-requests."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from anjtv import api, db
from anjtv.access import mailer

ADMIN = {"X-API-Key": "admin-key-for-tests"}


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(
        mailer,
        "settings_from_env",
        lambda: mailer.SmtpSettings("smtp.test", 587, "", "", "tv@x.test"),
    )
    monkeypatch.setattr(mailer, "send", lambda message, settings: sent.append(message))
    return sent


@pytest.fixture
def client(tmp_path, monkeypatch, outbox):
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    monkeypatch.setenv("ANJTV_API_KEY", ADMIN["X-API-Key"])
    db.migrate()
    app = FastAPI()
    api.install(app)
    return TestClient(app)


def _code(message):
    lines = message.get_content().splitlines()
    return next(line for line in lines if line.startswith("Invite code: ")).split()[-1]


def _sign_in(client, outbox, email):
    """A new TV for `email`, via an emailed code: (headers, device_id)."""
    client.post("/v1/users", json={"email": email}, headers=ADMIN)
    assert client.post("/v1/code-requests", json={"email": email}).status_code == 202
    body = client.post(
        "/v1/invite-redemptions",
        json={"email": email, "invite_code": _code(outbox[-1])},
    ).json()
    return {"Authorization": f"Bearer {body['device_token']}"}, body["device_id"]


@pytest.mark.req("REQ-036")
def test_code_requests_answer_the_same_for_anyone(client, outbox):
    client.post("/v1/users", json={"email": "a@example.com"}, headers=ADMIN)
    known = client.post("/v1/code-requests", json={"email": "a@example.com"})
    unknown = client.post("/v1/code-requests", json={"email": "b@example.com"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    assert [m["To"] for m in outbox] == ["a@example.com"]


@pytest.mark.req("REQ-037")
def test_me_and_my_devices(client, outbox):
    first, first_id = _sign_in(client, outbox, "a@example.com")
    _, second_id = _sign_in(client, outbox, "a@example.com")
    _sign_in(client, outbox, "b@example.com")
    me = client.get("/v1/me", headers=first).json()
    assert me == {"user_id": 1, "email": "a@example.com"}
    mine = client.get("/v1/me/devices", headers=first).json()["devices"]
    assert {d["device_id"]: d["is_this_device"] for d in mine} == {
        first_id: True,
        second_id: False,
    }


@pytest.mark.req("REQ-037")
def test_unpair_own_devices_only(client, outbox):
    first, first_id = _sign_in(client, outbox, "a@example.com")
    second, second_id = _sign_in(client, outbox, "a@example.com")
    _, stranger_id = _sign_in(client, outbox, "b@example.com")
    assert (
        client.delete(f"/v1/me/devices/{stranger_id}", headers=first).status_code == 404
    )
    assert (
        client.delete(f"/v1/me/devices/{second_id}", headers=first).status_code == 204
    )
    assert client.get("/v1/me", headers=second).status_code == 401
    assert client.delete(f"/v1/me/devices/{first_id}", headers=first).status_code == 204
    assert client.get("/v1/me", headers=first).status_code == 401


@pytest.mark.req("REQ-037", "REQ-036")
def test_code_for_another_tv(client, outbox):
    headers, _ = _sign_in(client, outbox, "a@example.com")
    response = client.post("/v1/me/code-requests", headers=headers)
    assert response.status_code == 202 and response.json() == {"email": "a@example.com"}
    other = client.post(
        "/v1/invite-redemptions",
        json={"email": "a@example.com", "invite_code": _code(outbox[-1])},
    )
    assert other.status_code == 201


@pytest.mark.req("REQ-037", "REQ-004")
def test_account_needs_a_device_token(client):
    for headers in ({}, ADMIN):
        assert client.get("/v1/me", headers=headers).status_code == 401
        assert client.get("/v1/me/devices", headers=headers).status_code == 401
        assert client.post("/v1/me/code-requests", headers=headers).status_code == 401
