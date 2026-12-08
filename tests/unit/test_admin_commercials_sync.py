"""[REQ-029][REQ-009] Commercial types with file counts, and recent sync and rebuild runs."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from anjtv import api, db
from anjtv.channels import store
from anjtv.channels.schema import Channel
from anjtv.plex import sync_runs

KEY = "unit-admin-key-c0a3"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    monkeypatch.setenv("ANJTV_API_KEY", KEY)
    for type_name, files in (("90s", 2), ("christmas", 1), ("toys", 0)):
        (tmp_path / "ads" / type_name).mkdir(parents=True)
        for i in range(files):
            (tmp_path / "ads" / type_name / f"ad{i}.mp4").write_bytes(b"x")
    monkeypatch.setenv("ANJTV_COMMERCIALS_DIR", str(tmp_path / "ads"))
    db.migrate()
    with db.connect() as connection:
        store.replace_lineup(
            connection,
            [
                Channel(2, "All"),
                Channel(4, "Xmas", commercials={"christmas": 3}),
                Channel(6, "None", commercials=False),
            ],
        )
    app = FastAPI()
    api.install(app)
    return TestClient(app, headers={"X-API-Key": KEY})


@pytest.mark.req("REQ-029", "REQ-009")
def test_commercial_types_with_file_counts_and_channels(client):
    data = client.get("/v1/admin/commercial-types").json()
    types = {
        t["type_name"]: (t["file_count"], t["channel_numbers"])
        for t in data["commercial_types"]
    }
    assert types == {"90s": (2, [2]), "christmas": (1, [2, 4]), "toys": (0, [2])}


@pytest.mark.req("REQ-029")
def test_recent_runs_newest_first_with_summaries(client):
    with db.connect() as connection:
        first = sync_runs.start(connection, "nightly")
        sync_runs.finish(connection, first, "succeeded", {"stored_items": 3})
        sync_runs.start(connection, "manual", kind="rebuild")
    runs = client.get("/v1/sync-runs", params={"limit": 5}).json()["sync_runs"]
    assert [(r["kind"], r["trigger"], r["status"]) for r in runs] == [
        ("rebuild", "manual", "running"),
        ("sync", "nightly", "succeeded"),
    ]
    assert runs[1]["summary"] == {"stored_items": 3} and runs[0]["summary"] is None
    assert client.get("/v1/sync-runs", params={"limit": 500}).status_code == 400
    assert client.get("/v1/sync-runs", headers={"X-API-Key": "nope"}).status_code == 401
