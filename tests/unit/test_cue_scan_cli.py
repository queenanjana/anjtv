"""[REQ-038] anjtv-cue-scan: one item, changed files only, time budget, overrides left alone."""

import json
import os

import pytest

from anjtv import db
from anjtv.channels import move_breaks
from anjtv.cues import budget, detect, order, scan, store


@pytest.fixture
def library(tmp_path, monkeypatch):
    """Two media items with real files, in a fresh database."""
    path = tmp_path / "anjtv.db"
    monkeypatch.setenv("ANJTV_DB_PATH", str(path))
    db.migrate(path)
    files = {}
    with db.connect(path) as connection:
        for media_item_id in (1, 2):
            media = tmp_path / f"e{media_item_id}.mp4"
            media.write_bytes(b"x" * media_item_id)
            files[media_item_id] = media
            connection.execute(
                "INSERT INTO anjtv_media_items (media_item_id, plex_rating_key, title, local_path, updated_at)"
                " VALUES (?, ?, 'Episode', ?, '2026-12-14T17:00:00.000Z')",
                (media_item_id, f"rk{media_item_id}", str(media)),
            )
    calls = []

    def fake_detect(path):
        calls.append(path)
        return detect.Result("chapters", [300_000])

    monkeypatch.setattr(detect, "detect", fake_detect)
    return files, calls


def _run(capsys, *args):
    code = scan.main(["--no-env-file", "--json", *args])
    return code, json.loads(capsys.readouterr().out or "{}")


def _row(media_item_id):
    with db.connect() as connection:
        return store.get(connection, media_item_id)


@pytest.mark.req("REQ-038")
def test_one_item_is_scanned_and_stored(library, capsys):
    code, summary = _run(capsys, "--media-item-id", "1")
    assert code == 0 and summary["scanned"] == 1
    saved = _row(1)
    assert saved is not None and saved.source == "chapters"
    assert saved.cue_times_ms == (300_000,)
    assert _row(2) is None


@pytest.mark.req("REQ-038")
def test_unknown_item_is_an_error(library, capsys):
    assert scan.main(["--no-env-file", "--media-item-id", "99"]) == 1


@pytest.mark.req("REQ-038")
def test_changed_scan_skips_unchanged_and_rescans_replaced(library, capsys):
    files, calls = library
    _run(capsys, "--all-changed")
    assert len(calls) == 2
    _run(capsys, "--all-changed")
    assert len(calls) == 2  # nothing changed
    files[2].write_bytes(b"replaced and longer")
    code, summary = _run(capsys, "--all-changed")
    assert code == 0 and summary["scanned"] == 1 and calls[-1] == str(files[2])


@pytest.mark.req("REQ-038")
def test_row_from_before_revision_4_is_scanned_again(library, capsys):
    """SPEC-003 revision 4: a row with no fade list counts as not scanned."""
    files, calls = library
    _run(capsys, "--all-changed")
    with db.transaction() as connection:
        connection.execute(
            "UPDATE anjtv_cue_points SET fade_times_ms = NULL WHERE media_item_id = 1"
        )
    _run(capsys, "--all-changed")
    assert len(calls) == 3 and calls[-1] == str(files[1])


@pytest.mark.req("REQ-038")
def test_modified_time_alone_counts_as_changed(library, capsys):
    files, calls = library
    _run(capsys, "--all-changed")
    stat = files[1].stat()
    os.utime(files[1], (stat.st_atime, stat.st_mtime + 60))
    _run(capsys, "--all-changed")
    assert calls[-1] == str(files[1]) and len(calls) == 3


@pytest.mark.req("REQ-038")
def test_budget_stops_the_run_and_reports_whats_left(library, capsys):
    code, summary = _run(capsys, "--all-changed", "--max-minutes", "0")
    assert code == 0 and summary["scanned"] == 0 and summary["remaining"] == 2


@pytest.mark.req("REQ-038")
def test_budget_comes_from_console_then_env_then_240(library, monkeypatch):
    monkeypatch.delenv("ANJTV_CUE_SCAN_MAX_MINUTES", raising=False)
    assert scan._max_minutes(None) == 240
    monkeypatch.setenv("ANJTV_CUE_SCAN_MAX_MINUTES", "15")
    assert scan._max_minutes(None) == 15
    with db.transaction() as connection:
        budget.save(connection, 45)
    assert scan._max_minutes(None) == 45
    assert scan._max_minutes(5) == 5


@pytest.mark.req("REQ-039")
def test_overridden_items_are_never_rescanned(library, capsys):
    files, calls = library
    _run(capsys, "--media-item-id", "1")
    with db.transaction() as connection:
        connection.execute(
            "UPDATE anjtv_cue_points SET admin_override = 1 WHERE media_item_id = 1"
        )
    files[1].write_bytes(b"replaced")
    before = len(calls)
    _, summary = _run(capsys, "--all-changed")
    assert str(files[1]) not in calls[before:] and summary["skipped_override"] == 1
    _, summary = _run(capsys, "--media-item-id", "1")
    assert summary["scanned"] == 0 and summary["skipped_override"] == 1


@pytest.mark.req("REQ-038")
def test_unreadable_file_is_reported_not_fatal(library, capsys, monkeypatch):
    def broken(path):
        raise detect.DetectError("ffmpeg failed")

    monkeypatch.setattr(detect, "detect", broken)
    code, summary = _run(capsys, "--media-item-id", "1")
    assert code == 0 and summary["failed"][0]["media_item_id"] == 1
    assert _row(1) is None


@pytest.mark.req("REQ-038")
def test_if_idle_gives_up_while_another_scan_runs(library, capsys):
    with scan.scan_lock(wait=True):
        assert (
            scan.main(["--no-env-file", "--all-changed", "--if-idle"]) == scan.EXIT_BUSY
        )


@pytest.mark.req("REQ-038")
def test_changed_run_scans_scheduled_items_first(library, capsys, monkeypatch):
    files, calls = library
    monkeypatch.setattr(
        order,
        "scheduled_paths",
        lambda connection, now: {os.path.realpath(files[2]): "2026-12-14 19:00:00"},
    )
    code, _ = _run(capsys, "--all-changed")
    assert code == 0 and calls == [str(files[2]), str(files[1])]


@pytest.mark.req("REQ-031", "REQ-038")
def test_a_scan_moves_that_items_upcoming_breaks(library, capsys, monkeypatch):
    """SPEC-003 revision 4: each stored scan moves the breaks of that file's programs."""
    files, _ = library
    moved = []
    monkeypatch.setattr(
        move_breaks, "move_upcoming", lambda db_path, paths: moved.append(paths)
    )
    _run(capsys, "--media-item-id", "1")
    assert moved == [[str(files[1])]]
