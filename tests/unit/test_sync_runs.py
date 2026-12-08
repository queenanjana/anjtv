"""[REQ-006][REQ-004] Sync history, the nightly schedule and GET /v1/sync-runs/latest."""

from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from anjtv import api, db
from anjtv.plex import sync, sync_runs

KEY = "unit-admin-key-0c2e"


@pytest.fixture
def database(tmp_path, monkeypatch):
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    monkeypatch.setenv("ANJTV_API_KEY", KEY)
    db.migrate()
    return tmp_path


@pytest.mark.req("REQ-006")
@pytest.mark.parametrize(
    "now, expected",
    [
        ("2026-12-06T01:00:00", "2026-12-06T03:30:00.000Z"),
        ("2026-12-06T03:30:00", "2026-12-07T03:30:00.000Z"),
        ("2026-12-31T23:59:00", "2027-01-01T03:30:00.000Z"),
    ],
)
def test_next_nightly_run(now, expected):
    from anjtv.timeutil import utc_stamp

    assert (
        utc_stamp(
            sync_runs.next_nightly(datetime.fromisoformat(now).replace(tzinfo=UTC))
        )
        == expected
    )


@pytest.mark.req("REQ-006")
def test_latest_reports_last_run_and_count(database):
    with db.connect() as connection:
        empty = sync_runs.latest(connection)
        first = sync_runs.start(connection, "nightly")
        sync_runs.finish(connection, first, "succeeded", {})
        sync_runs.start(connection, "webhook")
        latest = sync_runs.latest(connection)
    assert empty["started_at"] is None and empty["run_count"] == 0
    assert (
        latest["trigger"] == "webhook"
        and latest["status"] == "running"
        and latest["run_count"] == 2
    )
    assert latest["started_at"].endswith("Z") and latest["next_scheduled_at"].endswith(
        "Z"
    )


@pytest.mark.req("REQ-006", "REQ-004")
def test_endpoint_needs_the_admin_key(database):
    app = FastAPI()
    api.install(app)
    client = TestClient(app)
    assert client.get("/v1/sync-runs/latest").status_code == 401
    response = client.get("/v1/sync-runs/latest", headers={"X-API-Key": KEY})
    assert response.status_code == 200 and response.json()["run_count"] == 0


@pytest.mark.req("REQ-006")
def test_failed_sync_is_recorded_without_secrets(database, monkeypatch, capsys):
    monkeypatch.setenv("ANJTV_PLEX_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("ANJTV_PLEX_TOKEN", "unit-token-should-not-leak")
    assert sync.main(["--no-env-file", "--trigger", "nightly"]) != 0
    with db.connect() as connection:
        row = connection.execute(
            "SELECT trigger, status, summary FROM anjtv_sync_runs"
        ).fetchone()
    assert (row["trigger"], row["status"]) == ("nightly", "failed")
    assert "cannot reach Plex" in row["summary"] and "unit-token" not in row["summary"]
