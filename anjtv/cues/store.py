"""Read and write `anjtv_cue_points` rows (REQ-038, REQ-039)."""

from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime

from anjtv.timeutil import utc_now, utc_stamp

SOURCES = ("chapters", "black_silence", "manual", "none")
NOT_SCANNED = "not_scanned"


@dataclass(frozen=True)
class FileStamp:
    """A file's size and modified time, to tell when it was replaced."""

    size: int
    mtime: str

    @classmethod
    def of(cls, path: str) -> FileStamp:
        stat = os.stat(path)
        mtime = datetime.fromtimestamp(stat.st_mtime, UTC)
        return cls(stat.st_size, utc_stamp(mtime))


@dataclass(frozen=True)
class CuePoints:
    media_item_id: int
    source: str
    cue_times_ms: tuple[int, ...]
    admin_override: bool
    stamp: FileStamp
    scanned_at: str | None
    updated_at: str


def _from_row(row: sqlite3.Row) -> CuePoints:
    return CuePoints(
        media_item_id=row["media_item_id"],
        source=row["source"],
        cue_times_ms=tuple(json.loads(row["cue_times_ms"])),
        admin_override=bool(row["admin_override"]),
        stamp=FileStamp(row["file_size"], row["file_mtime"]),
        scanned_at=row["scanned_at"],
        updated_at=row["updated_at"],
    )


def get(connection: sqlite3.Connection, media_item_id: int) -> CuePoints | None:
    connection.row_factory = sqlite3.Row
    row = connection.execute(
        "SELECT * FROM anjtv_cue_points WHERE media_item_id = ?", (media_item_id,)
    ).fetchone()
    return _from_row(row) if row else None


def all_by_item(connection: sqlite3.Connection) -> dict[int, CuePoints]:
    connection.row_factory = sqlite3.Row
    rows = connection.execute("SELECT * FROM anjtv_cue_points")
    return {row["media_item_id"]: _from_row(row) for row in rows}


def save_scan(
    connection: sqlite3.Connection,
    media_item_id: int,
    source: str,
    cue_times_ms: list[int],
    stamp: FileStamp,
) -> None:
    """Store a scan result; a row with an admin override keeps its cue times and source."""
    if source not in SOURCES or source == "manual":
        raise ValueError(f"not a scan source: {source}")
    now = utc_stamp(utc_now())
    connection.execute(
        "INSERT INTO anjtv_cue_points (media_item_id, source, cue_times_ms, admin_override,"
        " file_size, file_mtime, scanned_at, updated_at) VALUES (?, ?, ?, 0, ?, ?, ?, ?)"
        " ON CONFLICT (media_item_id) DO UPDATE SET"
        " source = excluded.source, cue_times_ms = excluded.cue_times_ms,"
        " file_size = excluded.file_size, file_mtime = excluded.file_mtime,"
        " scanned_at = excluded.scanned_at, updated_at = excluded.updated_at"
        " WHERE anjtv_cue_points.admin_override = 0",
        (
            media_item_id,
            source,
            json.dumps(cue_times_ms),
            stamp.size,
            stamp.mtime,
            now,
            now,
        ),
    )


def save_override(
    connection: sqlite3.Connection,
    media_item_id: int,
    cue_times_ms: list[int],
    stamp: FileStamp,
) -> None:
    """Store the admin's cue times as source `manual` with `admin_override` (REQ-039); scans
    leave them alone from then on. The file stamp is the file as it is now, so a later
    replacement shows as "file changed"."""
    now = utc_stamp(utc_now())
    connection.execute(
        "INSERT INTO anjtv_cue_points (media_item_id, source, cue_times_ms, admin_override,"
        " file_size, file_mtime, scanned_at, updated_at) VALUES (?, 'manual', ?, 1, ?, ?, NULL, ?)"
        " ON CONFLICT (media_item_id) DO UPDATE SET"
        " source = 'manual', cue_times_ms = excluded.cue_times_ms, admin_override = 1,"
        " file_size = excluded.file_size, file_mtime = excluded.file_mtime,"
        " updated_at = excluded.updated_at",
        (media_item_id, json.dumps(cue_times_ms), stamp.size, stamp.mtime, now),
    )


def clear_override(connection: sqlite3.Connection, media_item_id: int) -> None:
    """Let scans replace this item's cue times again (REQ-039)."""
    connection.execute(
        "UPDATE anjtv_cue_points SET admin_override = 0 WHERE media_item_id = ?",
        (media_item_id,),
    )
