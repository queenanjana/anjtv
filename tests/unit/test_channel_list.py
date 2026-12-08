"""[REQ-012] GET /v1/channels lists visible channels from the last build, sorted."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from anjtv import api, db
from anjtv.access.tokens import hash_token
from anjtv.channels import status

STATUSES = [
    {
        "channel_number": 5,
        "name": "Christmas Specials",
        "is_on_air": False,
        "hidden": True,
    },
    {"channel_number": 3, "name": "Star Trek", "is_on_air": True, "hidden": False},
    {"channel_number": 91, "name": "Empty", "is_on_air": False, "hidden": False},
    {"channel_number": 2, "name": "Sitcom Gold", "is_on_air": True, "hidden": False},
]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    db.migrate()
    with db.connect() as connection:
        connection.execute(
            "INSERT INTO anjtv_devices (device_id, name, token_hash, created_at) "
            "VALUES ('d', 'TV', ?, '2026-12-06T00:00:00.000Z')",
            (hash_token("t"),),
        )
    app = FastAPI()
    api.install(app)
    return TestClient(app, headers={"Authorization": "Bearer t"})


@pytest.mark.req("REQ-012")
def test_visible_channels_sorted_with_fields(client):
    status.status_file().write_text(json.dumps(STATUSES))
    channels = client.get("/v1/channels").json()["channels"]
    assert channels == [
        {"channel_number": 2, "name": "Sitcom Gold", "is_on_air": True},
        {"channel_number": 3, "name": "Star Trek", "is_on_air": True},
        {"channel_number": 91, "name": "Empty", "is_on_air": False},
    ]


@pytest.mark.req("REQ-012")
def test_reads_status_from_the_state_folder_behind_confs(client, tmp_path):
    # a release links confs/ to the state folder, where anjtv-build writes channel-status.json
    state = tmp_path / "state"
    (state / "confs").mkdir(parents=True)
    (tmp_path / "confs").symlink_to(state / "confs")
    (state / "channel-status.json").write_text(json.dumps(STATUSES))
    assert [
        c["channel_number"] for c in client.get("/v1/channels").json()["channels"]
    ] == [2, 3, 91]


@pytest.mark.req("REQ-012")
def test_no_build_yet_lists_nothing(client):
    assert client.get("/v1/channels").json() == {"channels": []}


@pytest.mark.req("REQ-012")
def test_needs_device_token(client):
    assert client.get("/v1/channels", headers={"Authorization": ""}).status_code == 401
