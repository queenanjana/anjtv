"""`GET /v1/sync-runs/latest` (admin key): the last Plex sync and the next nightly one (REQ-006)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from anjtv import db
from anjtv.api.auth import require_admin_key
from anjtv.plex import sync_runs

router = APIRouter()


@router.get("/v1/sync-runs/latest", dependencies=[Depends(require_admin_key)])
def latest_sync_run() -> dict[str, Any]:
    with db.connect() as connection:
        return sync_runs.latest(connection)
