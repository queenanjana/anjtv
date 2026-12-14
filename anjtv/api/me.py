"""`/v1/me…`: a signed-in TV's own account (REQ-037): its user, that user's TVs, new codes."""

from __future__ import annotations

import sqlite3
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response

from anjtv import db
from anjtv.access import code_requests, devices, invites
from anjtv.api.auth import Device, require_device
from anjtv.api.invites import deliver, raise_problem
from anjtv.api.problems import ProblemError

router = APIRouter(prefix="/v1/me")

SignedIn = Annotated[Device, Depends(require_device)]


def _user(connection: sqlite3.Connection, device: Device) -> sqlite3.Row:
    row = devices.owner(connection, device.device_id)
    if row is None:
        raise ProblemError(404, "No account", "this TV doesn't belong to a user")
    return row


@router.get("")
def me(device: SignedIn) -> dict[str, Any]:
    with db.transaction() as connection:
        user = _user(connection, device)
    return {"user_id": user["user_id"], "email": user["email"]}


@router.get("/devices")
def my_devices(device: SignedIn) -> dict[str, Any]:
    with db.transaction() as connection:
        rows = devices.list_for_user(connection, _user(connection, device)["user_id"])
    return {
        "devices": [
            {
                "device_id": r["device_id"],
                "device_name": r["name"],
                "created_at": r["created_at"],
                "last_seen_at": r["last_seen_at"],
                "is_this_device": r["device_id"] == device.device_id,
            }
            for r in rows
        ]
    }


@router.delete("/devices/{device_id}", status_code=204)
def unpair(device_id: str, device: SignedIn) -> Response:
    with db.transaction() as connection:
        user_id = _user(connection, device)["user_id"]
        if not devices.revoke(connection, device_id, user_id=user_id):
            raise ProblemError(404, "Unknown device", "none of your TVs has that id")
    return Response(status_code=204)


@router.post("/code-requests", status_code=202)
def request_code(device: SignedIn) -> dict[str, Any]:
    try:
        with db.transaction() as connection:
            user = _user(connection, device)
            issued = code_requests.request_for_user(connection, user)
    except invites.InviteError as exc:
        raise_problem(exc)
    error = deliver(issued)
    if error is not None:
        raise ProblemError(502, "Code email not sent", str(error)) from error
    return {"email": user["email"]}
