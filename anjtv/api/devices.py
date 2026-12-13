"""`/v1/devices`: the admin lists and revokes paired devices (REQ-022)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response

from anjtv import db
from anjtv.access import devices
from anjtv.api.auth import require_admin_key
from anjtv.api.problems import ProblemError

router = APIRouter(prefix="/v1/devices", dependencies=[Depends(require_admin_key)])


@router.get("")
def list_devices() -> dict[str, Any]:
    with db.transaction() as connection:
        rows = devices.list_active(connection)
    return {
        "devices": [
            {
                "device_id": r["device_id"],
                "device_name": r["name"],
                "created_at": r["created_at"],
                "last_seen_at": r["last_seen_at"],
                "last_seen_address": r["last_seen_address"],
                "invite_email": r["invite_email"],
            }
            for r in rows
        ]
    }


@router.delete("/{device_id}", status_code=204)
def revoke_device(device_id: str) -> Response:
    with db.transaction() as connection:
        if not devices.revoke(connection, device_id):
            raise ProblemError(404, "Unknown device", "no active device with that id")
    return Response(status_code=204)
