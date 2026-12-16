"""[REQ-038][REQ-039] anjtv_cue_points storage: scans, overrides, file stamps."""

import pytest

from anjtv import db
from anjtv.cues import store

STAMP = store.FileStamp(1000, "2026-12-14T17:00:00.000Z")
NEWER = store.FileStamp(2000, "2026-12-14T18:00:00.000Z")


@pytest.fixture
def connection(tmp_path):
    path = tmp_path / "anjtv.db"
    db.migrate(path)
    connection = db.connect(path)
    connection.execute(
        "INSERT INTO anjtv_media_items (media_item_id, plex_rating_key, title, local_path, updated_at)"
        " VALUES (7, 'rk7', 'Pilot', '/media/a.mp4', '2026-12-14T17:00:00.000Z')"
    )
    yield connection
    connection.close()


@pytest.mark.req("REQ-038")
def test_missing_row_is_none(connection):
    assert store.get(connection, 7) is None


@pytest.mark.req("REQ-038")
def test_scan_is_stored_and_replaced(connection):
    store.save_scan(connection, 7, "chapters", [300_000, 600_000], STAMP)
    saved = store.get(connection, 7)
    assert saved is not None
    assert saved.source == "chapters" and saved.cue_times_ms == (300_000, 600_000)
    assert saved.stamp == STAMP and not saved.admin_override
    assert saved.scanned_at is not None and saved.scanned_at.endswith("Z")
    store.save_scan(connection, 7, "none", [], NEWER)
    again = store.get(connection, 7)
    assert again is not None and again.source == "none" and again.stamp == NEWER


@pytest.mark.req("REQ-039")
def test_scan_never_replaces_an_override(connection):
    store.save_scan(connection, 7, "chapters", [300_000], STAMP)
    connection.execute(
        "UPDATE anjtv_cue_points SET admin_override = 1, source = 'manual',"
        " cue_times_ms = '[123000]' WHERE media_item_id = 7"
    )
    store.save_scan(connection, 7, "black_silence", [400_000], NEWER)
    kept = store.get(connection, 7)
    assert kept is not None
    assert kept.admin_override and kept.source == "manual"
    assert kept.cue_times_ms == (123_000,) and kept.stamp == STAMP


@pytest.mark.req("REQ-038")
def test_manual_is_not_a_scan_source(connection):
    with pytest.raises(ValueError):
        store.save_scan(connection, 7, "manual", [1], STAMP)


@pytest.mark.req("REQ-038")
def test_row_goes_with_its_media_item(connection):
    store.save_scan(connection, 7, "none", [], STAMP)
    connection.execute("DELETE FROM anjtv_media_items WHERE media_item_id = 7")
    assert store.all_by_item(connection) == {}


@pytest.mark.req("REQ-038")
def test_file_stamp_reads_size_and_utc_mtime(tmp_path):
    path = tmp_path / "f.mp4"
    path.write_bytes(b"12345")
    stamp = store.FileStamp.of(str(path))
    assert stamp.size == 5 and stamp.mtime.endswith("Z") and "T" in stamp.mtime


@pytest.mark.req("REQ-038")
def test_fades_and_chapters_are_stored(connection):
    """SPEC-003 revision 4: both lists are kept, and the row counts as scanned."""
    store.save_scan(connection, 7, "chapters", [300_000], STAMP, [120_000], [300_000])
    saved = store.get(connection, 7)
    assert saved is not None and saved.scanned and saved.cue_source == "chapters"
    assert saved.fade_times_ms == (120_000,) and saved.chapter_times_ms == (300_000,)


@pytest.mark.req("REQ-038")
def test_row_from_before_revision_4_is_not_scanned(connection):
    store.save_scan(connection, 7, "chapters", [300_000], STAMP)
    connection.execute(
        "UPDATE anjtv_cue_points SET fade_times_ms = NULL WHERE media_item_id = 7"
    )
    saved = store.get(connection, 7)
    assert saved is not None and not saved.scanned and saved.cue_source == "not_scanned"
    connection.execute(
        "UPDATE anjtv_cue_points SET admin_override = 1 WHERE media_item_id = 7"
    )
    overridden = store.get(connection, 7)
    assert overridden is not None and overridden.scanned
