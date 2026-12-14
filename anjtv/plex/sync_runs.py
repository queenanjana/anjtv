"""Sync history in `anjtv_sync_runs` and the nightly schedule (REQ-006).

`anjtv-sync.timer` runs the nightly sync at NIGHTLY (UTC); keep the two in step.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, time, timedelta
from typing import Any

from anjtv.timeutil import utc_now, utc_stamp

NIGHTLY = time(3, 30, tzinfo=UTC)
RUN_COLUMNS = "sync_run_id, kind, trigger, started_at, finished_at, status"


def start(connection: sqlite3.Connection, trigger: str, kind: str = "sync") -> int:
    """Record a run starting; kind is `sync` (Plex sync and rebuild) or `rebuild` (REQ-029)."""
    with connection:
        cursor = connection.execute(
            "INSERT INTO anjtv_sync_runs (trigger, started_at, status, kind) "
            "VALUES (?, ?, 'running', ?)",
            (trigger, utc_stamp(utc_now()), kind),
        )
    assert cursor.lastrowid is not None  # set by every INSERT
    return cursor.lastrowid


def finish(
    connection: sqlite3.Connection, run_id: int, status: str, summary: dict[str, Any]
) -> None:
    with connection:
        connection.execute(
            "UPDATE anjtv_sync_runs SET finished_at = ?, status = ?, summary = ? WHERE sync_run_id = ?",
            (utc_stamp(utc_now()), status, json.dumps(summary), run_id),
        )


def next_nightly(now: datetime | None = None) -> datetime:
    now = now or utc_now()
    today = datetime.combine(now.date(), NIGHTLY)
    return today if today > now else today + timedelta(days=1)


def recent(connection: sqlite3.Connection, limit: int) -> list[dict[str, Any]]:
    """The newest runs first, with their summaries (REQ-029)."""
    rows = connection.execute(
        f"SELECT {RUN_COLUMNS}, summary FROM anjtv_sync_runs "
        "ORDER BY sync_run_id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [
        {**dict(row), "summary": json.loads(row["summary"]) if row["summary"] else None}
        for row in rows
    ]


def latest(
    connection: sqlite3.Connection, now: datetime | None = None
) -> dict[str, Any]:
    """The last run with its summary (all None before the first), the total run count and the
    next nightly run."""
    row = connection.execute(
        f"SELECT {RUN_COLUMNS}, summary FROM anjtv_sync_runs ORDER BY sync_run_id DESC LIMIT 1"
    ).fetchone()
    count = connection.execute("SELECT COUNT(*) FROM anjtv_sync_runs").fetchone()[0]
    last: dict[str, Any] = dict.fromkeys([*RUN_COLUMNS.split(", "), "summary"])
    if row:
        last = {
            **dict(row),
            "summary": json.loads(row["summary"]) if row["summary"] else None,
        }
    return {
        **last,
        "run_count": count,
        "next_scheduled_at": utc_stamp(next_nightly(now)),
    }
