"""`/v1/devices`: the admin lists (by user, 50 a page) and revokes paired devices (REQ-022)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response

from anjtv import db
from anjtv.access import devices
from anjtv.api.auth import require_admin_key
from anjtv.api.problems import ProblemError

router = APIRouter(prefix="/v1/devices", dependencies=[Depends(require_admin_key)])


@router.get("")
def list_devices(
    user: Annotated[str | None, Query(max_length=320)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
) -> dict[str, Any]:
    with db.transaction() as connection:
        found = devices.list_page(connection, user, page)
    return {
        "total": found.total,
        "page": page,
        "page_size": devices.PAGE_SIZE,
        "devices": [
            {
                "device_id": r["device_id"],
                "device_name": r["name"],
                "created_at": r["created_at"],
                "last_seen_at": r["last_seen_at"],
                "last_seen_address": r["last_seen_address"],
                "user_id": r["user_id"],
                "user_email": r["user_email"],
            }
            for r in found.rows
        ],
    }


@router.delete("/{device_id}", status_code=204)
def revoke_device(device_id: str) -> Response:
    with db.transaction() as connection:
        if not devices.revoke(connection, device_id):
            raise ProblemError(404, "Unknown device", "no active device with that id")
    return Response(status_code=204)
