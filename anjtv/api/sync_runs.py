"""Sync history (admin key): `GET /v1/sync-runs/latest`, the last run and the next nightly one
(REQ-006), and `GET /v1/sync-runs`, recent syncs and rebuilds for the console (REQ-029)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from anjtv import db
from anjtv.api.auth import require_admin_key
from anjtv.plex import sync_runs

router = APIRouter()


@router.get("/v1/sync-runs/latest", dependencies=[Depends(require_admin_key)])
def latest_sync_run() -> dict[str, Any]:
    with db.connect() as connection:
        return sync_runs.latest(connection)


@router.get("/v1/sync-runs", dependencies=[Depends(require_admin_key)])
def recent_sync_runs(limit: int = Query(20, ge=1, le=100)) -> dict[str, Any]:
    """Newest first; a short list, so `limit` instead of paging."""
    with db.connect() as connection:
        return {"sync_runs": sync_runs.recent(connection, limit)}
