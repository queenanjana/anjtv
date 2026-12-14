"""Which items a cue scan takes first (REQ-038, SPEC-003 revision 2).

Items in the next 7 days of built schedule come first, soonest airing first, so what airs gets
real break points within days. The rest follow newest first, so new shows and movies go ahead of
the backlog. "Newest" is the highest media item ID: every sync refreshes `updated_at` on every
row, but IDs are handed out as items first arrive. FS42 keeps its schedule (`liquid_blocks`) in the same SQLite file; a
block's plan lists the files it plays through catalog links, resolved here to the real path.
"""

from __future__ import annotations

import datetime
import json
import os
import sqlite3

LOOKAHEAD = datetime.timedelta(days=7)


def _has_schedule(connection: sqlite3.Connection) -> bool:
    row = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'liquid_blocks'"
    ).fetchone()
    return row is not None


def scheduled_paths(
    connection: sqlite3.Connection, now: datetime.datetime
) -> dict[str, str]:
    """Real file path -> first start time (FS42 local time, as stored) in the next 7 days."""
    if not _has_schedule(connection):
        return {}
    rows = connection.execute(
        "SELECT start_time, plan_json FROM liquid_blocks"
        " WHERE end_time > ? AND start_time < ? ORDER BY start_time",
        (now.isoformat(" "), (now + LOOKAHEAD).isoformat(" ")),
    ).fetchall()
    first: dict[str, str] = {}
    for start, plan_json in rows:
        for entry in json.loads(plan_json or "[]"):
            if entry.get("content_type") != "feature":
                continue
            first.setdefault(os.path.realpath(entry["path"]), str(start))
    return first


def prioritize(
    items: list[tuple[int, str]], scheduled: dict[str, str]
) -> list[tuple[int, str]]:
    """Order (media_item_id, local_path): scheduled by airing, then newest first."""
    on_air: list[tuple[str, int, str]] = []
    rest: list[tuple[int, str]] = []
    for media_item_id, path in items:
        airs = scheduled.get(os.path.realpath(path))
        if airs is None:
            rest.append((media_item_id, path))
        else:
            on_air.append((airs, media_item_id, path))
    on_air.sort()
    rest.sort(reverse=True)
    return [(media_item_id, path) for _, media_item_id, path in on_air] + rest
