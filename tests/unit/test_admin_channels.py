"""[REQ-029][REQ-002][REQ-027] Channel admin API: list, add, edit, renumber, delete; rebuilds."""

import subprocess

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from anjtv import api, db
from anjtv.admin import rebuilds
from anjtv.channels import status, store
from anjtv.channels.schema import Channel
from anjtv.plex import refresh

KEY = "unit-admin-key-77d0"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    monkeypatch.setenv("ANJTV_API_KEY", KEY)
    (tmp_path / "commercials" / "90s").mkdir(parents=True)
    monkeypatch.setenv("ANJTV_COMMERCIALS_DIR", str(tmp_path / "commercials"))
    monkeypatch.setattr(status, "status_file", lambda: tmp_path / "channel-status.json")
    db.migrate()
    with db.connect() as connection:
        store.replace_lineup(
            connection,
            [Channel(2, "Sitcom Gold", plex={"collection": "anjtv: Sitcoms"})],
        )
    app = FastAPI()
    api.install(app)
    return TestClient(app, headers={"X-API-Key": KEY})


def _numbers(client):
    return [
        c["channel_number"] for c in client.get("/v1/admin/channels").json()["channels"]
    ]


@pytest.mark.req("REQ-029")
def test_list_shows_every_field_with_defaults(client):
    channel = client.get("/v1/admin/channels").json()["channels"][0]
    assert channel["channel_number"] == 2 and channel["name"] == "Sitcom Gold"
    assert (
        channel["enabled"] is True
        and channel["availability"] == []
        and channel["slot_minutes"] == 30
    )
    assert channel["commercials"] is True and channel["created_at"].endswith("Z")
    assert channel["is_on_air"] is None  # no build yet


@pytest.mark.req("REQ-029", "REQ-002")
def test_add_validates_like_the_config_file(client):
    response = client.post(
        "/v1/admin/channels",
        json={
            "channel_number": 98,
            "name": "New",
            "plex": {"collection": "x"},
            "commercials": {"90s": 2},
        },
    )
    assert (
        response.status_code == 201
        and response.headers["location"] == "/v1/admin/channels/98"
    )
    assert _numbers(client) == [2, 98]
    duplicate = client.post(
        "/v1/admin/channels", json={"channel_number": 2, "name": "Duplicate"}
    )
    assert duplicate.status_code == 409 and duplicate.headers[
        "content-type"
    ].startswith("application/problem+json")
    assert duplicate.json()["errors"][0]["field"] == "channel_number"
    bad = client.post(
        "/v1/admin/channels",
        json={
            "channel_number": 97,
            "name": "Bad",
            "commercials": ["toys"],
            "slot_minutes": 7,
        },
    )
    assert bad.status_code == 422 and {e["field"] for e in bad.json()["errors"]} == {
        "commercials",
        "slot_minutes",
    }
    assert "90s" in bad.json()["detail"]  # lists the available types (REQ-010)
    assert (
        client.post(
            "/v1/admin/channels", json={"number": 96, "name": "Old name"}
        ).status_code
        == 422
    )
    assert _numbers(client) == [2, 98]


@pytest.mark.req("REQ-029", "REQ-027")
def test_patch_edits_resets_and_renumbers(client):
    patched = client.patch(
        "/v1/admin/channels/2",
        json={
            "enabled": False,
            "when_inactive": "hidden",
            "availability": [{"start": "11-15", "end": "01-05"}],
        },
    )
    assert patched.status_code == 200 and patched.json()["enabled"] is False
    reset = client.patch("/v1/admin/channels/2", json={"when_inactive": None}).json()
    assert reset["when_inactive"] == "off_air" and reset["availability"] == [
        {"start": "11-15", "end": "01-05"}
    ]
    assert (
        client.patch("/v1/admin/channels/2", json={"channel_number": 12}).json()[
            "channel_number"
        ]
        == 12
    )
    assert _numbers(client) == [12]
    assert client.patch("/v1/admin/channels/2", json={"name": "x"}).status_code == 404
    invalid = client.patch(
        "/v1/admin/channels/12",
        json={"availability": [{"start": "13-01", "end": "12-01"}]},
    )
    assert (
        invalid.status_code == 422
        and invalid.json()["errors"][0]["field"] == "availability[1]"
    )


@pytest.mark.req("REQ-029")
def test_delete_and_unknown_channel(client):
    assert client.delete("/v1/admin/channels/2").status_code == 204
    assert _numbers(client) == []
    missing = client.delete("/v1/admin/channels/2")
    assert missing.status_code == 404 and missing.headers["content-type"].startswith(
        "application/problem+json"
    )


@pytest.mark.req("REQ-029")
def test_admin_key_required(client):
    assert (
        client.get("/v1/admin/channels", headers={"X-API-Key": "nope"}).status_code
        == 401
    )


@pytest.mark.req("REQ-002")
def test_unchanged_channels_keep_updated_at_on_import():
    connection = db.connect(":memory:")
    connection.execute(
        "CREATE TABLE anjtv_channels (channel_number INTEGER PRIMARY KEY, name TEXT, "
        "definition TEXT, created_at TEXT, updated_at TEXT)"
    )
    store.replace_lineup(connection, [Channel(2, "A"), Channel(3, "B")])
    connection.execute("UPDATE anjtv_channels SET updated_at = 'earlier'")
    store.replace_lineup(connection, [Channel(2, "A"), Channel(3, "B renamed")])
    updated = {n: u for n, (_, u) in store.timestamps(connection).items()}
    assert updated[2] == "earlier" and updated[3] != "earlier"


@pytest.mark.req("REQ-029")
def test_rebuild_waits_and_records_a_rebuild_run(client, monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(
            command,
            0,
            '[{"channel_number": 2, "name": "Sitcom Gold", '
            '"is_on_air": true, "off_air_reasons": []}]',
            "",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(refresh, "reload_stations", lambda: None)
    response = client.post("/v1/admin/rebuilds", json={"wait": True})
    assert response.status_code == 200
    run = response.json()
    assert (run["kind"], run["trigger"], run["status"], run["run_count"]) == (
        "rebuild",
        "manual",
        "succeeded",
        1,
    )
    assert calls[0][-3:] == ["anjtv.build", "--no-env-file", "--json"]


@pytest.mark.req("REQ-029")
def test_rebuild_without_wait_answers_202(client, monkeypatch):
    started = []
    monkeypatch.setattr(
        rebuilds, "start", lambda with_sync=False: started.append(with_sync)
    )
    response = client.post("/v1/admin/rebuilds", json={"sync": True})
    assert response.status_code == 202 and started == [True]


@pytest.mark.req("REQ-032")
def test_breaks_refresh_runs_refresh_breaks_and_records_its_summary(
    client, monkeypatch
):
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(
            command,
            0,
            '{"mode": "breaks", "entries_repointed": {"Sitcom Gold": 3}, "total": 3}',
            "",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(refresh, "reload_stations", lambda: None)
    response = client.post("/v1/admin/rebuilds", json={"wait": True, "mode": "breaks"})
    assert response.status_code == 200
    run = response.json()
    assert (run["kind"], run["status"]) == ("rebuild", "succeeded")
    assert run["summary"]["mode"] == "breaks" and run["summary"]["total"] == 3
    assert calls[0][-1] == "--refresh-breaks"


@pytest.mark.req("REQ-032")
def test_breaks_refresh_cannot_sync(client):
    response = client.post("/v1/admin/rebuilds", json={"mode": "breaks", "sync": True})
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")


@pytest.mark.req("REQ-032")
def test_breaks_refresh_without_wait_answers_202(client, monkeypatch):
    started = []
    monkeypatch.setattr(
        rebuilds, "start", lambda with_sync=False, mode="full": started.append(mode)
    )
    response = client.post("/v1/admin/rebuilds", json={"mode": "breaks"})
    assert response.status_code == 202 and started == ["breaks"]
    assert response.json()["mode"] == "breaks"


@pytest.mark.req("REQ-032")
def test_unknown_rebuild_mode_is_refused(client):
    assert (
        client.post("/v1/admin/rebuilds", json={"mode": "everything"}).status_code
        == 422
    )


@pytest.mark.req("REQ-031")
def test_cues_mode_runs_move_breaks_and_records_its_summary(client, monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(
            command,
            0,
            '{"mode": "cues", "programs_moved": {"Star Trek": 5}, "total": 5}',
            "",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(refresh, "reload_stations", lambda: None)
    response = client.post("/v1/admin/rebuilds", json={"wait": True, "mode": "cues"})
    assert response.status_code == 200
    run = response.json()
    assert (run["kind"], run["status"]) == ("rebuild", "succeeded")
    assert run["summary"]["mode"] == "cues" and run["summary"]["total"] == 5
    assert calls[0][-1] == "--move-breaks"


@pytest.mark.req("REQ-031")
def test_cues_mode_cannot_sync_and_starts_in_the_background(client, monkeypatch):
    assert (
        client.post(
            "/v1/admin/rebuilds", json={"mode": "cues", "sync": True}
        ).status_code
        == 422
    )
    started = []
    monkeypatch.setattr(
        rebuilds, "start", lambda with_sync=False, mode="full": started.append(mode)
    )
    response = client.post("/v1/admin/rebuilds", json={"mode": "cues"})
    assert response.status_code == 202 and started == ["cues"]
