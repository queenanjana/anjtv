"""[REQ-004] /v1 authentication: device tokens (hashed), admin key, problem details."""

import sqlite3

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

from anjtv import api, db
from anjtv.access.tokens import hash_token
from anjtv.api import auth
from anjtv.api.problems import ProblemError

TOKEN = "device-token-for-tests"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    monkeypatch.setenv("ANJTV_API_KEY", "admin-key-for-tests")
    db.migrate()
    with db.connect() as connection:
        connection.executemany(
            "INSERT INTO anjtv_devices (device_id, name, token_hash, created_at, revoked_at) VALUES (?, ?, ?, ?, ?)",
            [
                (
                    "d1",
                    "Living room",
                    hash_token(TOKEN),
                    "2026-12-06T00:00:00.000Z",
                    None,
                ),
                (
                    "d2",
                    "Old TV",
                    hash_token("revoked"),
                    "2026-12-06T00:00:00.000Z",
                    "2026-12-06T01:00:00.000Z",
                ),
            ],
        )
    router = APIRouter()

    @router.get("/v1/client")
    def client_route(device: auth.Device = Depends(auth.require_device)):
        return {"device_name": device.device_name}

    @router.get("/v1/admin-only", dependencies=[Depends(auth.require_admin_key)])
    def admin_route():
        return {"ok": True}

    @router.get("/v1/teapot")
    def teapot():
        raise ProblemError(418, "Teapot", "short and stout")

    @router.get("/fs42-route")
    def fs42_route():
        from fastapi import HTTPException

        raise HTTPException(404, "not here")

    app = FastAPI()
    monkeypatch.setattr(api, "ROUTERS", [router])
    api.install(app)
    return TestClient(app)


def _problem(response, status):
    assert response.status_code == status
    assert response.headers["content-type"].startswith("application/problem+json")
    return response.json()


@pytest.mark.req("REQ-004")
@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer nope"},
        {"Authorization": "Bearer revoked"},
        {"X-API-Key": "admin-key-for-tests"},
    ],
)
def test_client_route_needs_valid_device_token(client, headers):
    body = _problem(client.get("/v1/client", headers=headers), 401)
    assert body["status"] == 401 and body["title"] == "Unauthorized"


@pytest.mark.req("REQ-004")
def test_device_token_accepted(client):
    response = client.get("/v1/client", headers={"Authorization": f"Bearer {TOKEN}"})
    assert response.json() == {"device_name": "Living room"}


@pytest.mark.req("REQ-004")
@pytest.mark.parametrize(
    "headers", [{}, {"Authorization": f"Bearer {TOKEN}"}, {"X-API-Key": "wrong"}]
)
def test_admin_route_needs_admin_key(client, headers):
    _problem(client.get("/v1/admin-only", headers=headers), 401)


@pytest.mark.req("REQ-004")
def test_admin_key_accepted(client):
    assert client.get(
        "/v1/admin-only", headers={"X-API-Key": "admin-key-for-tests"}
    ).json() == {"ok": True}


@pytest.mark.req("REQ-004")
def test_errors_under_v1_are_problem_details(client):
    assert _problem(client.get("/v1/teapot"), 418)["detail"] == "short and stout"
    _problem(client.get("/v1/no-such-route"), 404)


@pytest.mark.req("REQ-004")
def test_fs42_routes_keep_their_error_format(client):
    response = client.get("/fs42-route")
    assert response.status_code == 404 and response.json() == {"detail": "not here"}


@pytest.mark.req("REQ-004")
def test_only_token_hash_is_stored(client):
    with db.connect() as connection:
        dump = "\n".join(connection.iterdump())
    assert TOKEN not in dump and hash_token(TOKEN) in dump


@pytest.mark.req("REQ-004")
def test_v1_and_admin_exempt_from_fs42_auth(client):
    from fs42.fs42_server import auth as fs42_auth

    assert fs42_auth.is_public("/v1/channels") and fs42_auth.is_public("/admin/devices")
    assert fs42_auth.is_public("/admin")
    for path in ("/stations", "/admin.html", "/administration", "/v1"):
        assert not fs42_auth.is_public(path), path


@pytest.mark.req("REQ-004")
def test_device_lookup_closes_its_connection(client, monkeypatch):
    from anjtv import db

    opened = []

    def tracking_connect(path=None):
        # check_same_thread=False: the route runs in TestClient's worker thread
        connection = sqlite3.connect(path or db.db_path(), check_same_thread=False)
        connection.row_factory = sqlite3.Row
        opened.append(connection)
        return connection

    monkeypatch.setattr(db, "connect", tracking_connect)
    client.get("/v1/client", headers={"Authorization": "Bearer nope"})
    assert opened
    for connection in opened:
        with pytest.raises(sqlite3.ProgrammingError):  # closed
            connection.execute("SELECT 1")
