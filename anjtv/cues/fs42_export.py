"""Hand anjtv's cue points to FS42 before a build (REQ-031, SPEC-003).

`anjtv_cue_points` is the source of truth; FS42 reads break positions from its own
`chapter_points` table (preferred) and `break_points` (black-frame scans). Before every build both
are replaced with a copy of anjtv's cue points, keyed by each file's real path as FS42's catalogue
records it. Items with no cue points get no row, so FS42 spaces their breaks evenly.

FS42 segments are `{"chapter_start": seconds}` from 0; FS42 fills in each segment's end.
"""

from __future__ import annotations

import datetime
import json
import logging
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from anjtv import db

log = logging.getLogger(__name__)
# Read in a build sandbox, whose ANJTV_DB_PATH is the sandbox's own database.
SOURCE_DB_ENV = "ANJTV_CUE_POINTS_DB"
PLACED = ("chapters", "black_silence", "manual")
TABLES = ("chapter_points", "break_points")


def segments(cue_times_ms: list[int]) -> list[dict[str, Any]]:
    """FS42 segments for cue points: one starting at 0, then one at each cue point."""
    return [{"chapter_start": 0.0}] + [
        {"chapter_start": t / 1000} for t in cue_times_ms
    ]


def load(source_db: Path) -> dict[str, list[int]]:
    """Real file path -> cue times (ms) for every item whose breaks have a place to go."""
    if not source_db.is_file():
        return {}
    with closing(sqlite3.connect(source_db)) as connection:
        rows = connection.execute(
            "SELECT m.local_path, c.cue_times_ms FROM anjtv_cue_points c"
            " JOIN anjtv_media_items m USING (media_item_id)"
            f" WHERE c.source IN ({', '.join('?' * len(PLACED))})"
            " AND (c.fade_times_ms IS NOT NULL OR c.admin_override = 1)",
            PLACED,
        ).fetchall()
    points: dict[str, list[int]] = {}
    for path, raw in rows:
        times = [int(t) for t in json.loads(raw)]
        if times:
            points[os.path.realpath(path)] = times
    return points


def write(fs42_db: str, points: dict[str, list[int]]) -> None:
    """Replace FS42's chapter and break points with `points`, in one transaction."""
    now = str(datetime.datetime.now())
    with closing(sqlite3.connect(fs42_db)) as connection, connection:
        for table in TABLES:
            connection.execute(
                f"CREATE TABLE IF NOT EXISTS {table} (path TEXT PRIMARY KEY,"
                " points TEXT, last_updated TIMESTAMP)"
            )
            connection.execute(f"DELETE FROM {table}")
        connection.executemany(
            "INSERT INTO chapter_points (path, points, last_updated) VALUES (?, ?, ?)",
            [(path, json.dumps(segments(t)), now) for path, t in points.items()],
        )
    log.info("gave FS42 the cue points of %d files", len(points))


def export(fs42_db: str, source_db: Path | None = None) -> int:
    """Copy anjtv's cue points into FS42's database; returns how many files have some."""
    source = source_db or Path(os.environ.get(SOURCE_DB_ENV) or db.db_path())
    points = load(source)
    write(fs42_db, points)
    return len(points)
