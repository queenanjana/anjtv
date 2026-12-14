"""[REQ-033][REQ-034][REQ-004] Invite endpoints: admin key, email sending, redemption and lockout."""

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
    return next(
        line
        for line in message.get_content().splitlines()
        if line.startswith("Invite code: ")
    ).split()[-1]


@pytest.mark.req("REQ-033", "REQ-004")
def test_invites_need_the_admin_key(client):
    assert client.get("/v1/invites").status_code == 401
    assert (
        client.post("/v1/invites", json={"email": "a@example.com"}).status_code == 401
    )


@pytest.mark.req("REQ-033")
def test_invite_emails_code_and_hides_it(client, outbox):
    response = client.post(
        "/v1/invites", json={"email": "a@example.com"}, headers=ADMIN
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "pending" and body["sent_at"].endswith("Z")
    code = _code(outbox[0])
    assert code not in response.text and outbox[0]["To"] == "a@example.com"
    listed = client.get("/v1/invites", headers=ADMIN).json()["invites"]
    assert [i["invite_id"] for i in listed] == [body["invite_id"]] and code not in str(
        listed
    )


@pytest.mark.req("REQ-033")
def test_malformed_is_422_and_duplicate_409(client):
    assert (
        client.post("/v1/invites", json={"email": "nope"}, headers=ADMIN).status_code
        == 422
    )
    client.post("/v1/invites", json={"email": "a@example.com"}, headers=ADMIN)
    duplicate = client.post(
        "/v1/invites", json={"email": "a@example.com"}, headers=ADMIN
    )
    assert duplicate.status_code == 409
    assert duplicate.headers["content-type"].startswith("application/problem+json")


@pytest.mark.req("REQ-033")
def test_failed_send_is_502_and_kept(client, monkeypatch):
    def broken(message, settings):
        raise mailer.MailError(
            "sending through smtp.test:587 failed: ConnectionRefusedError"
        )

    monkeypatch.setattr(mailer, "send", broken)
    response = client.post(
        "/v1/invites", json={"email": "a@example.com"}, headers=ADMIN
    )
    assert (
        response.status_code == 502
        and "ConnectionRefusedError" in response.json()["detail"]
    )
    listed = client.get("/v1/invites", headers=ADMIN).json()["invites"]
    assert listed[0]["status"] == "send_failed"


@pytest.mark.req("REQ-033", "REQ-034")
def test_resend_cancel_and_redeemed_conflicts(client, outbox):
    invite = client.post(
        "/v1/invites", json={"email": "a@example.com"}, headers=ADMIN
    ).json()
    first = _code(outbox[0])
    assert (
        client.post(
            f"/v1/invites/{invite['invite_id']}/resends", headers=ADMIN
        ).status_code
        == 201
    )
    second = _code(outbox[1])
    assert (
        client.post(
            "/v1/invite-redemptions",
            json={"email": "a@example.com", "invite_code": first},
        ).status_code
        == 400
    )
    redeemed = client.post(
        "/v1/invite-redemptions", json={"email": "a@example.com", "invite_code": second}
    )
    assert (
        redeemed.status_code == 201 and redeemed.headers["cache-control"] == "no-store"
    )
    assert (
        client.post(
            f"/v1/invites/{invite['invite_id']}/resends", headers=ADMIN
        ).status_code
        == 409
    )
    assert (
        client.delete(f"/v1/invites/{invite['invite_id']}", headers=ADMIN).status_code
        == 409
    )
    other = client.post(
        "/v1/invites", json={"email": "b@example.com"}, headers=ADMIN
    ).json()
    assert (
        client.delete(f"/v1/invites/{other['invite_id']}", headers=ADMIN).status_code
        == 204
    )
    assert client.delete("/v1/invites/nope", headers=ADMIN).status_code == 404


@pytest.mark.req("REQ-034", "REQ-022")
def test_redeemed_device_works_and_shows_its_user(client, outbox):
    client.post("/v1/invites", json={"email": "a@example.com"}, headers=ADMIN)
    result = client.post(
        "/v1/invite-redemptions",
        json={"email": "a@example.com", "invite_code": _code(outbox[0])},
    ).json()
    token = {"Authorization": f"Bearer {result['device_token']}"}
    devices = client.get("/v1/devices", headers=ADMIN).json()["devices"]
    assert (
        devices[0]["user_email"] == "a@example.com"
        and devices[0]["device_id"] == result["device_id"]
    )
    assert (
        client.delete(f"/v1/devices/{result['device_id']}", headers=ADMIN).status_code
        == 204
    )
    assert client.get("/v1/channels", headers=token).status_code == 401
    listed = client.get("/v1/invites", headers=ADMIN).json()["invites"]
    assert listed[0]["status"] == "redeemed"


@pytest.mark.req("REQ-034")
def test_failures_lock_out_with_retry_after(client, outbox):
    client.post("/v1/invites", json={"email": "a@example.com"}, headers=ADMIN)
    for _ in range(5):
        assert (
            client.post(
                "/v1/invite-redemptions",
                json={"email": "a@example.com", "invite_code": "ZZZZZZ"},
            ).status_code
            == 400
        )
    locked = client.post(
        "/v1/invite-redemptions",
        json={"email": "a@example.com", "invite_code": _code(outbox[0])},
    )
    assert locked.status_code == 429 and int(locked.headers["retry-after"]) > 0


@pytest.mark.req("REQ-033")
def test_console_serves_the_invites_page_script(client):
    assert client.get("/admin/static/invites.js").status_code == 200
