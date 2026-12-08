"""`anjtv-build --report`: commercial plays by type and dead air per channel (REQ-010, REQ-011).

Read from FS42's schedule (`liquid_blocks`): each block's plan lists the files it plays, and
commercial links are named after their type (see `commercials.type_of`).
"""

from __future__ import annotations

import datetime
import json
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

from anjtv.channels.commercials import type_of

# FS42 leaves up to 3 s of a block unfilled by design (ShowCatalog.min_gap).
TOLERANCE_SECONDS = 3


def _blocks(
    db_path: Path, station: str, start: datetime.datetime, end: datetime.datetime
) -> list[tuple[datetime.datetime, datetime.datetime, list[Any]]]:
    with sqlite3.connect(db_path) as connection:
        rows = connection.execute(
            "SELECT start_time, end_time, plan_json FROM liquid_blocks "
            "WHERE station = ? AND end_time > ? AND start_time < ? ORDER BY start_time",
            (station, start.isoformat(" "), end.isoformat(" ")),
        ).fetchall()  # FS42 stores str(datetime)
    return [
        (
            datetime.datetime.fromisoformat(s),
            datetime.datetime.fromisoformat(e),
            json.loads(p or "[]"),
        )
        for s, e, p in rows
    ]


def channel_report(
    db_path: Path, station: str, start: datetime.datetime, end: datetime.datetime
) -> dict[str, Any]:
    """Plays by commercial type and seconds of dead air between `start` and `end` (FS42 local time)."""
    plays: Counter[str] = Counter()
    gap = 0.0
    cursor = start
    for block_start, block_end, plan in _blocks(db_path, station, start, end):
        gap += max(0.0, (block_start - cursor).total_seconds())
        unfilled = (block_end - block_start).total_seconds() - sum(
            e["duration"] for e in plan
        )
        gap += unfilled if unfilled > TOLERANCE_SECONDS else 0.0
        plays.update(t for t in (type_of(e["path"]) for e in plan) if t)
        cursor = max(cursor, block_end)
    gap += max(0.0, (end - cursor).total_seconds())
    return {
        "commercial_plays_by_type": dict(sorted(plays.items())),
        "gap_seconds": round(gap),
    }
