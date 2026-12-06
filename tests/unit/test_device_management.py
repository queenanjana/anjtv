"""[REQ-022] Device list, last-seen tracking and revoke."""
from datetime import timedelta

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

from anjtv import api, db
from anjtv.access import devices
from anjtv.access.tokens import hash_token
from anjtv.api import auth
from anjtv.timeutil import utc_now, utc_stamp

ADMIN = {"X-API-Key": "admin-key-for-tests"}
DEVICE = {"Authorization": "Bearer tv-token"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    monkeypatch.setenv("ANJTV_API_KEY", ADMIN["X-API-Key"])
    db.migrate()
    with db.transaction() as connection:
        connection.execute("INSERT INTO anjtv_devices (device_id, name, token_hash, created_at) VALUES (?, ?, ?, ?)",
                           ("d1", "Living room", hash_token("tv-token"), utc_stamp(utc_now())))
    probe = APIRouter()

    @probe.get("/v1/probe", dependencies=[Depends(auth.require_device)])
    def probe_route():
        return {}

    monkeypatch.setattr(api, "ROUTERS", api.ROUTERS + [probe])
    app = FastAPI()
    api.install(app)
    return TestClient(app)


@pytest.mark.req("REQ-022")
def test_list_shows_last_seen_after_a_request(client):
    before = client.get("/v1/devices", headers=ADMIN).json()["devices"][0]
    assert before["device_name"] == "Living room" and before["last_seen_at"] is None
    client.get("/v1/probe", headers=DEVICE)
    after = client.get("/v1/devices", headers=ADMIN).json()["devices"][0]
    assert after["last_seen_at"].endswith("Z") and after["last_seen_address"] == "testclient"


@pytest.mark.req("REQ-022")
def test_revoke_blocks_next_request(client):
    assert client.get("/v1/probe", headers=DEVICE).status_code == 200
    assert client.delete("/v1/devices/d1", headers=ADMIN).status_code == 204
    assert client.get("/v1/probe", headers=DEVICE).status_code == 401
    assert client.get("/v1/devices", headers=ADMIN).json()["devices"] == []
    assert client.delete("/v1/devices/d1", headers=ADMIN).status_code == 404


@pytest.mark.req("REQ-022")
def test_uncollected_approval_not_listed(client):
    with db.transaction() as connection:
        connection.execute("INSERT INTO anjtv_devices (device_id, name, token_hash, created_at) VALUES (?, ?, ?, ?)",
                           ("d2", "Bedroom", "unclaimed:p1", utc_stamp(utc_now())))
    names = [d["device_name"] for d in client.get("/v1/devices", headers=ADMIN).json()["devices"]]
    assert names == ["Living room"]


@pytest.mark.req("REQ-022")
def test_device_endpoints_need_admin_key(client):
    assert client.get("/v1/devices", headers=DEVICE).status_code == 401
    assert client.delete("/v1/devices/d1", headers=DEVICE).status_code == 401


@pytest.mark.req("REQ-022")
def test_last_seen_written_at_most_once_a_minute(tmp_path):
    db.migrate(tmp_path / "a.db")
    now = utc_now()
    with db.transaction(tmp_path / "a.db") as connection:
        connection.execute("INSERT INTO anjtv_devices (device_id, name, token_hash, created_at) "
                           "VALUES ('d', 'TV', 'h', ?)", (utc_stamp(now),))

        def seen():
            return tuple(connection.execute("SELECT last_seen_at, last_seen_address FROM anjtv_devices").fetchone())

        devices.mark_seen(connection, "d", "10.0.0.5", now)
        devices.mark_seen(connection, "d", "10.0.0.5", now + timedelta(seconds=30))
        assert seen() == (utc_stamp(now), "10.0.0.5")
        devices.mark_seen(connection, "d", "10.0.0.6", now + timedelta(seconds=40))
        assert seen() == (utc_stamp(now + timedelta(seconds=40)), "10.0.0.6")
        devices.mark_seen(connection, "d", "10.0.0.6", now + timedelta(seconds=100))
        assert seen()[0] == utc_stamp(now + timedelta(seconds=100))


@pytest.mark.req("REQ-022")
@pytest.mark.req("REQ-023")
def test_last_seen_address_is_the_tailnet_device_behind_tailscale_serve(tmp_path, monkeypatch):
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    monkeypatch.setenv("ANJTV_API_KEY", ADMIN["X-API-Key"])
    db.migrate()
    with db.transaction() as connection:
        connection.execute("INSERT INTO anjtv_devices (device_id, name, token_hash, created_at) VALUES (?, ?, ?, ?)",
                           ("d1", "Cabin TV", hash_token("tv-token"), utc_stamp(utc_now())))
    probe = APIRouter()

    @probe.get("/v1/probe", dependencies=[Depends(auth.require_device)])
    def probe_route():
        return {}

    monkeypatch.setattr(api, "ROUTERS", api.ROUTERS + [probe])
    app = FastAPI()
    api.install(app)
    served = TestClient(app, client=("127.0.0.1", 50000))  # tailscale serve proxies from loopback
    served.get("/v1/probe", headers={**DEVICE, "X-Forwarded-For": "100.64.0.7"})
    device = served.get("/v1/devices", headers=ADMIN).json()["devices"][0]
    assert device["last_seen_address"] == "100.64.0.7"
