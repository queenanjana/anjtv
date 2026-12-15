"""[REQ-039] One item's cue points: view, save an override, and remove it and rescan."""

import fcntl
import os

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from anjtv import api, db
from anjtv.channels import move_breaks
from anjtv.cues import detect, store

KEY = "unit-admin-key-c9a1"


def _url(media_item_id=1, suffix="cue-points"):
    return f"/v1/admin/media-items/{media_item_id}/{suffix}"


@pytest.fixture
def episode(tmp_path):
    path = tmp_path / "e1.mkv"
    path.write_bytes(b"episode")
    return path


@pytest.fixture
def client(tmp_path, monkeypatch, episode):
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    monkeypatch.setenv("ANJTV_API_KEY", KEY)
    monkeypatch.setattr(
        detect, "detect", lambda path: detect.Result("chapters", [400_000, 800_000])
    )
    db.migrate()
    with db.transaction() as connection:
        for media_item_id, duration in ((1, 1_320_000), (2, None)):
            connection.execute(
                "INSERT INTO anjtv_media_items (media_item_id, plex_rating_key, title, show_title,"
                " duration_ms, local_path, updated_at)"
                " VALUES (?, ?, 'The Butler Did It', '227', ?, ?, '2026-12-14T17:00:00.000Z')",
                (media_item_id, f"rk{media_item_id}", duration, str(episode)),
            )
        store.save_scan(
            connection,
            1,
            "chapters",
            [432_000, 816_000],
            store.FileStamp.of(str(episode)),
        )
    app = FastAPI()
    api.install(app)
    return TestClient(app, headers={"X-API-Key": KEY})


@pytest.mark.req("REQ-039")
def test_view_shows_times_source_override_and_scan_state(client):
    body = client.get(_url()).json()
    assert body["source"] == "chapters" and body["cue_times_ms"] == [432_000, 816_000]
    assert body["admin_override"] is False and body["file_changed"] is False
    assert body["scanned_at"].endswith("Z") and body["duration_ms"] == 1_320_000


@pytest.mark.req("REQ-039")
def test_view_lists_fades_and_chapters(client):
    """SPEC-003 revision 4: scan status, fades and chapters; an old row shows as not scanned."""
    body = client.get(_url()).json()
    assert body["scan_status"] == "scanned"
    assert body["fade_times_ms"] == [] and body["chapter_times_ms"] == []
    with db.transaction() as connection:
        connection.execute("UPDATE anjtv_cue_points SET fade_times_ms = NULL")
    old = client.get(_url()).json()
    assert old["scan_status"] == "not_scanned" and old["source"] == "not_scanned"
    assert old["cue_times_ms"] == [] and old["scanned_at"] is None


@pytest.mark.req("REQ-039")
def test_unscanned_and_unknown_items(client):
    body = client.get(_url(2)).json()
    assert (body["source"], body["cue_times_ms"], body["scanned_at"]) == (
        "not_scanned",
        [],
        None,
    )
    response = client.get(_url(99))
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")


@pytest.mark.req("REQ-039")
def test_saved_times_become_an_override_that_scans_keep(client, episode):
    response = client.put(_url(), json={"cue_times_ms": [300_000, 650_000]})
    assert response.status_code == 200
    assert (
        response.json()["source"] == "manual"
        and response.json()["admin_override"] is True
    )
    os.utime(episode, (1, 1))  # the file is replaced
    with db.transaction() as connection:
        store.save_scan(
            connection, 1, "chapters", [1, 2], store.FileStamp.of(str(episode))
        )
    body = client.get(_url()).json()
    assert body["cue_times_ms"] == [300_000, 650_000] and body["file_changed"] is True


@pytest.mark.req("REQ-039")
@pytest.mark.parametrize(
    "times",
    [
        [500_000, 400_000],
        [0, 400_000],
        [400_000, 400_000],
        [400_000, 1_320_000],
        [1.5],
        "300000",
        None,
    ],
)
def test_bad_times_are_rejected_and_nothing_changes(client, times):
    before = client.get(_url()).json()
    response = client.put(_url(), json={"cue_times_ms": times})
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert client.get(_url()).json() == before


@pytest.mark.req("REQ-039")
def test_remove_override_and_rescan(client):
    client.put(_url(), json={"cue_times_ms": [300_000]})
    response = client.post(_url(suffix="cue-scans"))
    assert response.status_code == 200
    body = response.json()
    assert body["admin_override"] is False and body["source"] == "chapters"
    assert body["cue_times_ms"] == [400_000, 800_000]
    assert client.get(_url()).json() == body


@pytest.mark.req("REQ-039")
def test_rescan_waits_for_no_one_while_another_scan_runs(client, tmp_path):
    client.put(_url(), json={"cue_times_ms": [300_000]})
    with open(tmp_path / "anjtv-cue-scan.lock", "w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        response = client.post(_url(suffix="cue-scans"))
    assert response.status_code == 409
    assert client.get(_url()).json()["admin_override"] is True


@pytest.mark.req("REQ-031", "REQ-039")
def test_saving_or_rescanning_moves_the_items_breaks(client, episode, monkeypatch):
    """SPEC-003 revision 4: an override or a rescan moves that item's upcoming breaks."""
    moved = []
    monkeypatch.setattr(
        move_breaks, "move_upcoming", lambda db_path, paths: moved.append(paths)
    )
    assert client.put(_url(), json={"cue_times_ms": [300_000]}).status_code == 200
    assert client.post(_url(suffix="cue-scans")).status_code == 200
    assert moved == [[str(episode)], [str(episode)]]
