"""`GET`/`PUT /v1/admin/cue-scan-settings` (admin key): the background cue-scan budget and the
backlog by cue source (REQ-038, SPEC-003 revision 2).

`max_minutes` is a whole number from 0 to 1440; 0 pauses background scans. `max_minutes_source`
says where the value in force comes from: `console`, `env` or `default`.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Body, Depends

from anjtv import db
from anjtv.api.auth import require_admin_key
from anjtv.api.problems import ProblemError
from anjtv.cues import budget, store

router = APIRouter(prefix="/v1/admin", dependencies=[Depends(require_admin_key)])


def _counts(connection: sqlite3.Connection) -> dict[str, int]:
    counts = dict.fromkeys((*store.SOURCES, store.NOT_SCANNED), 0)
    for source, n in connection.execute(
        "SELECT source, COUNT(*) FROM anjtv_cue_points"
        f" WHERE {store.SCANNED_SQL} GROUP BY source"
    ):
        counts[source] = n
    total = connection.execute("SELECT COUNT(*) FROM anjtv_media_items").fetchone()[0]
    counts[store.NOT_SCANNED] = total - sum(
        n for key, n in counts.items() if key != store.NOT_SCANNED
    )
    return counts


def _body(connection: sqlite3.Connection) -> dict[str, Any]:
    current = budget.current(connection)
    return {
        "max_minutes": current.max_minutes,
        "max_minutes_source": current.source,
        "cue_sources": _counts(connection),
    }


@router.get("/cue-scan-settings")
def get_cue_scan_settings() -> dict[str, Any]:
    with db.connect() as connection:
        return _body(connection)


@router.put("/cue-scan-settings")
def put_cue_scan_settings(body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    value = body.get("max_minutes")
    if not budget.valid(value):
        raise ProblemError(
            422,
            "Invalid scan budget",
            f"max_minutes must be a whole number from 0 to {budget.MAX_ALLOWED}",
        )
    with db.transaction() as connection:
        budget.save(connection, value)
        return _body(connection)
