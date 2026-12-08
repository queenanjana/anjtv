"""[REQ-021] Device pairing: codes, approval, one-time token, limits, expiry."""

import re
from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from anjtv import api, db
from anjtv.access import pairings
from anjtv.access.tokens import hash_token
from anjtv.api import device_pairings
from anjtv.api.problems import ProblemError
from anjtv.timeutil import utc_now

ADMIN = {"X-API-Key": "admin-key-for-tests"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    monkeypatch.setenv("ANJTV_API_KEY", ADMIN["X-API-Key"])
    monkeypatch.setattr(device_pairings, "limiter", device_pairings.RateLimiter(10))
    db.migrate()
    app = FastAPI()
    api.install(app)
    return TestClient(app)


def _approve(client, pairing_id, name="Living room"):
    return client.post(
        f"/v1/device-pairings/{pairing_id}/approval",
        json={"device_name": name},
        headers=ADMIN,
    )


@pytest.mark.req("REQ-021")
def test_pairing_flow_issues_token_once(client):
    started = client.post("/v1/device-pairings")
    assert started.status_code == 201
    pairing = started.json()
    assert re.fullmatch(r"[A-Z0-9]{6}", pairing["pairing_code"]) and pairing[
        "expires_at"
    ].endswith("Z")
    assert (
        "device_id"
        not in client.get(f"/v1/device-pairings/{pairing['pairing_id']}").json()
    )
    listed = client.get(
        "/v1/device-pairings",
        params={"pairing_code": pairing["pairing_code"]},
        headers=ADMIN,
    )
    assert [p["pairing_id"] for p in listed.json()["pairings"]] == [
        pairing["pairing_id"]
    ]
    assert _approve(client, pairing["pairing_id"]).status_code == 201
    first = client.get(f"/v1/device-pairings/{pairing['pairing_id']}").json()
    second = client.get(f"/v1/device-pairings/{pairing['pairing_id']}").json()
    assert first["device_token"] and "device_token" not in second
    assert first["device_id"] == second["device_id"]
    with db.transaction() as connection:
        stored = connection.execute("SELECT token_hash FROM anjtv_devices").fetchone()[
            0
        ]
        dump = "\n".join(connection.iterdump())
    assert (
        stored == hash_token(first["device_token"])
        and first["device_token"] not in dump
    )


@pytest.mark.req("REQ-021")
def test_listing_and_approval_need_admin_key(client):
    pairing_id = client.post("/v1/device-pairings").json()["pairing_id"]
    assert client.get("/v1/device-pairings").status_code == 401
    assert (
        client.post(
            f"/v1/device-pairings/{pairing_id}/approval", json={"device_name": "x"}
        ).status_code
        == 401
    )


@pytest.mark.req("REQ-021")
def test_unknown_or_used_pairing_refused(client):
    unknown = _approve(client, "does-not-exist")
    assert unknown.status_code == 404 and unknown.headers["content-type"].startswith(
        "application/problem+json"
    )
    pairing_id = client.post("/v1/device-pairings").json()["pairing_id"]
    assert _approve(client, pairing_id).status_code == 201
    again = _approve(client, pairing_id)
    assert again.status_code == 409 and again.headers["content-type"].startswith(
        "application/problem+json"
    )


@pytest.mark.req("REQ-021")
def test_device_name_required(client):
    pairing_id = client.post("/v1/device-pairings").json()["pairing_id"]
    assert _approve(client, pairing_id, name="").status_code == 400
    assert _approve(client, pairing_id, name="   ").status_code == 400
    approved = _approve(client, pairing_id, name="  Den  ")
    assert approved.status_code == 201 and approved.json()["device_name"] == "Den"


@pytest.mark.req("REQ-021")
def test_eleventh_request_in_a_minute_refused(client):
    statuses = [client.post("/v1/device-pairings").status_code for _ in range(11)]
    assert statuses[:10] == [201] * 10 and statuses[10] == 429


@pytest.mark.req("REQ-021")
def test_rate_limit_window_slides():
    limiter = device_pairings.RateLimiter(2)
    assert limiter.allow("a", 0) and limiter.allow("a", 1) and not limiter.allow("a", 2)
    assert limiter.allow("b", 2) and limiter.allow("a", 60.5)


@pytest.mark.req("REQ-021")
def test_at_most_five_open_pairings(tmp_path):
    db.migrate(tmp_path / "a.db")
    with db.transaction(tmp_path / "a.db") as connection:
        for n in range(5):
            pairings.start(connection, f"10.0.0.{n}")
        with pytest.raises(pairings.PairingError) as refused:
            pairings.start(connection, "10.0.0.9")
    assert refused.value.status == 429
    assert refused.value.retry_after_s is not None
    assert 0 < refused.value.retry_after_s <= pairings.LIFETIME.total_seconds()


@pytest.mark.req("REQ-021")
def test_too_many_open_pairings_sends_retry_after():
    with pytest.raises(ProblemError) as raised:
        device_pairings._raise(
            pairings.PairingError(
                429, "Too many open pairings", "full", retry_after_s=42
            )
        )
    assert raised.value.headers == {"Retry-After": "42"}


@pytest.mark.req("REQ-021")
def test_new_request_replaces_the_same_address_code(tmp_path):
    db.migrate(tmp_path / "a.db")
    with db.transaction(tmp_path / "a.db") as connection:
        first = pairings.start(connection, "10.0.0.1")
        second = pairings.start(connection, "10.0.0.1")
        assert [r["pairing_id"] for r in pairings.list_open(connection)] == [
            second["pairing_id"]
        ]
        expired = pairings.get(connection, first["pairing_id"])
        assert expired is not None and expired["status"] == "expired"


@pytest.mark.req("REQ-021")
def test_code_expires_after_ten_minutes(tmp_path):
    db.migrate(tmp_path / "a.db")
    now = utc_now()
    with db.transaction(tmp_path / "a.db") as connection:
        row = pairings.start(connection, "10.0.0.1", now)
        assert pairings.list_open(
            connection, now=now + timedelta(minutes=9, seconds=59)
        )
        later = now + timedelta(minutes=10)
        assert not pairings.list_open(connection, now=later)
        with pytest.raises(pairings.PairingError) as refused:
            pairings.approve(connection, row["pairing_id"], "TV", later)
    assert refused.value.status == 409


@pytest.mark.req("REQ-021")
def test_approval_gives_the_tv_ten_minutes_to_collect(tmp_path):
    db.migrate(tmp_path / "a.db")
    now = utc_now()
    with db.transaction(tmp_path / "a.db") as connection:
        row = pairings.start(connection, "10.0.0.1", now)
        pairings.approve(
            connection, row["pairing_id"], "TV", now + timedelta(minutes=9)
        )
        claim = pairings.claim(
            connection, row["pairing_id"], now + timedelta(minutes=18)
        )
    assert claim is not None and claim.device_token


@pytest.mark.req("REQ-021")
def test_uncollected_approval_expires_and_removes_the_device(tmp_path):
    db.migrate(tmp_path / "a.db")
    now = utc_now()
    with db.transaction(tmp_path / "a.db") as connection:
        row = pairings.start(connection, "10.0.0.1", now)
        pairings.approve(connection, row["pairing_id"], "TV", now)
        assert (
            pairings.claim(connection, row["pairing_id"], now + timedelta(minutes=10))
            is None
        )
        expired = pairings.get(connection, row["pairing_id"])
        assert expired is not None
        assert expired["status"] == "expired" and expired["device_id"] is None
        assert (
            connection.execute("SELECT COUNT(*) FROM anjtv_devices").fetchone()[0] == 0
        )


@pytest.mark.req("REQ-021")
def test_expiry_keeps_devices_that_collected_their_token(tmp_path):
    db.migrate(tmp_path / "a.db")
    now = utc_now()
    with db.transaction(tmp_path / "a.db") as connection:
        row = pairings.start(connection, "10.0.0.1", now)
        device_id = pairings.approve(connection, row["pairing_id"], "TV", now)
        claim = pairings.claim(connection, row["pairing_id"], now)
        assert claim is not None and claim.device_token
        pairings.list_open(connection, now=now + timedelta(minutes=30))
        assert (
            connection.execute("SELECT device_id FROM anjtv_devices").fetchone()[0]
            == device_id
        )


@pytest.mark.req("REQ-021")
def test_rate_limiter_forgets_idle_addresses():
    limiter = device_pairings.RateLimiter(2)
    for n in range(100):
        limiter.allow(f"10.0.0.{n}", 0)
    assert limiter.allow("10.0.1.1", 61) and len(limiter) == 1


def _request(peer, headers=None):
    from starlette.requests import Request

    raw = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    return Request({"type": "http", "client": (peer, 1234), "headers": raw})


@pytest.mark.req("REQ-021")
def test_source_address_behind_tailscale_serve():
    address = device_pairings._address
    assert address(_request("192.168.1.20")) == "192.168.1.20"
    # forwarding headers are ignored unless the peer is the local proxy
    assert (
        address(_request("192.168.1.20", {"X-Forwarded-For": "100.64.0.9"}))
        == "192.168.1.20"
    )
    # two TVs signed in as the same person stay apart: the forwarded tailnet address wins
    owner = {"Tailscale-User-Login": "owner@example.com"}
    assert (
        address(_request("127.0.0.1", {**owner, "X-Forwarded-For": "100.64.0.9"}))
        == "100.64.0.9"
    )
    assert (
        address(_request("127.0.0.1", {**owner, "X-Forwarded-For": "100.64.0.10"}))
        == "100.64.0.10"
    )
    assert (
        address(_request("127.0.0.1", {"X-Forwarded-For": "6.6.6.6, 100.64.0.9"}))
        == "100.64.0.9"
    )
    assert address(_request("127.0.0.1", owner)) == "tailnet-user:owner@example.com"
    assert (
        address(_request("127.0.0.1", {"X-Forwarded-For": "100.64.0.9"}))
        == "100.64.0.9"
    )
    assert address(_request("127.0.0.1")) == "127.0.0.1"
