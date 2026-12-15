"""[REQ-031] anjtv's cue points are copied into FS42's chapter_points before each build."""

import json
import os
import sqlite3

import pytest

from anjtv import db
from anjtv.cues import fs42_export, store


@pytest.fixture
def library(tmp_path, monkeypatch):
    """Three items: chapters, none, and one never scanned; files reached through a link."""
    path = tmp_path / "anjtv.db"
    monkeypatch.setenv("ANJTV_DB_PATH", str(path))
    monkeypatch.delenv(fs42_export.SOURCE_DB_ENV, raising=False)
    db.migrate(path)
    real = tmp_path / "media"
    real.mkdir()
    (tmp_path / "linked").symlink_to(real)
    with db.transaction(path) as connection:
        for media_item_id in (1, 2, 3):
            (real / f"e{media_item_id}.mkv").write_bytes(b"x")
            connection.execute(
                "INSERT INTO anjtv_media_items (media_item_id, plex_rating_key, title, local_path, updated_at)"
                " VALUES (?, ?, 'Episode', ?, '2026-12-14T17:00:00.000Z')",
                (
                    media_item_id,
                    f"rk{media_item_id}",
                    str(tmp_path / "linked" / f"e{media_item_id}.mkv"),
                ),
            )
        stamp = store.FileStamp(1, "m")
        store.save_scan(connection, 1, "chapters", [60_000, 432_000, 816_000], stamp)
        store.save_scan(connection, 2, "none", [], stamp)
    return path, real


def _rows(fs42_db, table):
    with sqlite3.connect(fs42_db) as connection:
        return dict(connection.execute(f"SELECT path, points FROM {table}").fetchall())


@pytest.mark.req("REQ-031")
def test_segments_start_at_zero_then_each_cue_point():
    assert fs42_export.segments([60_000, 432_500]) == [
        {"chapter_start": 0.0},
        {"chapter_start": 60.0},
        {"chapter_start": 432.5},
    ]


@pytest.mark.req("REQ-031")
def test_only_items_with_cue_points_get_rows_by_real_path(library, tmp_path):
    _, real = library
    fs42_db = tmp_path / "fs42.db"
    assert fs42_export.export(str(fs42_db)) == 1
    rows = _rows(fs42_db, "chapter_points")
    assert list(rows) == [os.path.realpath(real / "e1.mkv")]
    starts = [
        s["chapter_start"] for s in json.loads(rows[os.path.realpath(real / "e1.mkv")])
    ]
    assert starts == [0.0, 60.0, 432.0, 816.0]


@pytest.mark.req("REQ-031")
def test_old_fs42_points_are_replaced(library, tmp_path):
    _, real = library
    fs42_db = tmp_path / "fs42.db"
    with sqlite3.connect(fs42_db) as connection:
        for table in ("chapter_points", "break_points"):
            connection.execute(
                f"CREATE TABLE {table} (path TEXT PRIMARY KEY, points TEXT, last_updated TIMESTAMP)"
            )
            connection.execute(
                f"INSERT INTO {table} VALUES (?, '[]', 'x')", (str(real / "e2.mkv"),)
            )
    fs42_export.export(str(fs42_db))
    assert str(real / "e2.mkv") not in _rows(fs42_db, "chapter_points")
    assert _rows(fs42_db, "break_points") == {}


@pytest.mark.req("REQ-031")
def test_a_sandbox_build_reads_the_live_cue_points(library, tmp_path, monkeypatch):
    source, _ = library
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "sandbox.db"))
    monkeypatch.setenv(fs42_export.SOURCE_DB_ENV, str(source))
    assert fs42_export.export(str(tmp_path / "fs42.db")) == 1


@pytest.mark.req("REQ-031")
def test_no_database_yet_gives_no_points(tmp_path):
    assert fs42_export.export(str(tmp_path / "fs42.db"), tmp_path / "missing.db") == 0


@pytest.mark.req("REQ-031", "REQ-038")
def test_rows_from_before_revision_4_are_not_exported(library, tmp_path):
    """SPEC-003 revision 4: an item that isn't scanned has no cue points for FS42."""
    with db.transaction(library[0]) as connection:
        connection.execute("UPDATE anjtv_cue_points SET fade_times_ms = NULL")
    assert fs42_export.export(str(tmp_path / "fs42.db")) == 0
