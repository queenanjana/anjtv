"""[REQ-035][REQ-021] Users: registration, ANJTV_ADMIN_EMAIL seeding, the user API, approvals."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from anjtv import api, db
from anjtv.access import users
from anjtv.timeutil import utc_now, utc_stamp

ADMIN = {"X-API-Key": "admin-key-for-tests"}


@pytest.fixture
def database(tmp_path, monkeypatch):
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    monkeypatch.setenv("ANJTV_API_KEY", ADMIN["X-API-Key"])
    monkeypatch.delenv("ANJTV_ADMIN_EMAIL", raising=False)
    db.migrate()


@pytest.fixture
def connection(database):
    with db.transaction() as conn:
        yield conn


@pytest.fixture
def client(database):
    app = FastAPI()
    api.install(app)
    return TestClient(app)


@pytest.mark.req("REQ-035")
def test_ids_follow_a_sequence_and_email_case_is_ignored(connection):
    first = users.add(connection, "One@Example.com")
    second = users.ensure(connection, "two@example.com")
    assert second["user_id"] == first["user_id"] + 1
    assert users.ensure(connection, "ONE@example.com")["user_id"] == first["user_id"]
    with pytest.raises(users.UserError) as caught:
        users.add(connection, "one@EXAMPLE.com")
    assert caught.value.status == 409


@pytest.mark.req("REQ-035")
@pytest.mark.parametrize("email", ["", "nope", "a@b", "x" * 250 + "@example.com"])
def test_malformed_email_is_422(connection, email):
    with pytest.raises(users.UserError) as caught:
        users.add(connection, email)
    assert caught.value.status == 422


@pytest.mark.req("REQ-035")
def test_seed_admin_registers_and_adopts_devices(connection, monkeypatch):
    connection.execute(
        "INSERT INTO anjtv_devices (device_id, name, token_hash, created_at) VALUES (?, ?, ?, ?)",
        ("old", "Old TV", "hash", utc_stamp(utc_now())),
    )
    assert users.seed_admin(connection) is None  # unset: nothing to do
    monkeypatch.setenv("ANJTV_ADMIN_EMAIL", " admin@example.com ")
    admin = users.seed_admin(connection)
    assert admin is not None and admin["user_id"] == 1
    owner = connection.execute("SELECT user_id FROM anjtv_devices").fetchone()[0]
    assert owner == admin["user_id"]
    again, found = users.seed_admin(connection), users.admin_user(connection)
    assert again is not None and again["user_id"] == 1  # idempotent
    assert found is not None and found["email"] == "admin@example.com"


@pytest.mark.req("REQ-035")
def test_migration_registers_users_already_invited(tmp_path, monkeypatch):
    """Invites made before 0081 become users, in invite order, with their invites and TVs."""
    path = tmp_path / "old.db"
    monkeypatch.setenv("ANJTV_DB_PATH", str(path))
    real = db._migrations
    monkeypatch.setattr(db, "_migrations", lambda: [m for m in real() if m[0] < 81])
    db.migrate()
    with db.transaction() as conn:
        for n, email in enumerate(["b@example.com", "A@example.com", "a@example.com"]):
            conn.execute(
                "INSERT INTO anjtv_invites (invite_id, email, code_hash, status, created_at, "
                "expires_at) VALUES (?, ?, 'h', 'cancelled', ?, ?)",
                (
                    f"i{n}",
                    email,
                    f"2026-12-13T0{n}:00:00.000Z",
                    "2026-12-14T00:00:00.000Z",
                ),
            )
        conn.execute(
            "INSERT INTO anjtv_devices (device_id, name, token_hash, created_at, invite_id) "
            "VALUES ('d', 'TV', 't', '2026-12-13T05:00:00.000Z', 'i1')"
        )
    monkeypatch.setattr(db, "_migrations", real)
    db.migrate()
    with db.transaction() as conn:
        rows = conn.execute(
            "SELECT user_id, email FROM anjtv_users ORDER BY user_id"
        ).fetchall()
        assert [(r[0], r[1].lower()) for r in rows] == [
            (1, "b@example.com"),
            (2, "a@example.com"),
        ]
        assert (
            conn.execute(
                "SELECT user_id FROM anjtv_invites WHERE invite_id = 'i2'"
            ).fetchone()[0]
            == 2
        )
        assert conn.execute("SELECT user_id FROM anjtv_devices").fetchone()[0] == 2


@pytest.mark.req("REQ-035", "REQ-004")
def test_user_api_needs_admin_key_and_lists_counts(client):
    assert client.get("/v1/users").status_code == 401
    assert client.post("/v1/users", json={"email": "a@example.com"}).status_code == 401
    added = client.post("/v1/users", json={"email": "a@example.com"}, headers=ADMIN)
    assert added.status_code == 201 and added.json()["created_at"].endswith("Z")
    again = client.post("/v1/users", json={"email": "A@example.com"}, headers=ADMIN)
    assert again.status_code == 409
    assert (
        client.post("/v1/users", json={"email": "x"}, headers=ADMIN).status_code == 422
    )
    listed = client.get("/v1/users", headers=ADMIN).json()["users"]
    assert listed == [{**added.json(), "device_count": 0}]


def _pair(client):
    return client.post("/v1/device-pairings").json()["pairing_id"]


@pytest.mark.req("REQ-021", "REQ-035")
def test_approval_assigns_the_named_user_or_the_admin(client, monkeypatch):
    user = client.post(
        "/v1/users", json={"email": "u@example.com"}, headers=ADMIN
    ).json()
    named = client.post(
        f"/v1/device-pairings/{_pair(client)}/approval",
        json={"device_name": "Den", "user_id": user["user_id"]},
        headers=ADMIN,
    )
    assert named.status_code == 201 and named.json()["user_id"] == user["user_id"]
    unknown = client.post(
        f"/v1/device-pairings/{_pair(client)}/approval",
        json={"device_name": "Den", "user_id": 999},
        headers=ADMIN,
    )
    assert unknown.status_code == 404
    monkeypatch.setenv("ANJTV_ADMIN_EMAIL", "u@example.com")
    default = client.post(
        f"/v1/device-pairings/{_pair(client)}/approval",
        json={"device_name": "Hall"},
        headers=ADMIN,
    )
    assert default.json()["user_id"] == user["user_id"]
