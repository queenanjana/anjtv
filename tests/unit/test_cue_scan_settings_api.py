"""[REQ-038] GET/PUT /v1/admin/cue-scan-settings: the scan budget and the backlog by cue source."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from anjtv import api, db
from anjtv.cues import store

KEY = "unit-admin-key-c9a1"
URL = "/v1/admin/cue-scan-settings"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    monkeypatch.setenv("ANJTV_API_KEY", KEY)
    monkeypatch.delenv("ANJTV_CUE_SCAN_MAX_MINUTES", raising=False)
    db.migrate()
    with db.transaction() as connection:
        for media_item_id in (1, 2, 3):
            connection.execute(
                "INSERT INTO anjtv_media_items (media_item_id, plex_rating_key, title, local_path, updated_at)"
                " VALUES (?, ?, 'Episode', '/tv/e.mkv', '2026-12-14T17:00:00.000Z')",
                (media_item_id, f"rk{media_item_id}"),
            )
        store.save_scan(connection, 1, "chapters", [300_000], store.FileStamp(1, "m"))
        store.save_scan(connection, 2, "none", [], store.FileStamp(1, "m"))
    app = FastAPI()
    api.install(app)
    return TestClient(app, headers={"X-API-Key": KEY})


@pytest.mark.req("REQ-038")
def test_reports_budget_and_counts(client):
    body = client.get(URL).json()
    assert body["max_minutes"] == 240 and body["max_minutes_source"] == "default"
    assert body["cue_sources"] == {
        "chapters": 1,
        "black_silence": 0,
        "manual": 0,
        "none": 1,
        "not_scanned": 1,
    }


@pytest.mark.req("REQ-038")
def test_put_stores_the_budget(client):
    response = client.put(URL, json={"max_minutes": 30})
    assert response.status_code == 200
    assert response.json()["max_minutes"] == 30
    body = client.get(URL).json()
    assert body["max_minutes"] == 30 and body["max_minutes_source"] == "console"


@pytest.mark.req("REQ-038")
@pytest.mark.parametrize("value", [-1, 1441, 2.5, "60", None, True])
def test_bad_budget_is_rejected(client, value):
    response = client.put(URL, json={"max_minutes": value})
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert client.get(URL).json()["max_minutes_source"] == "default"


@pytest.mark.req("REQ-038")
def test_needs_the_admin_key(client):
    assert client.get(URL, headers={"X-API-Key": "wrong"}).status_code == 401
