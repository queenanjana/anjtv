"""Device tokens and the admin key (REQ-004).

Client endpoints need a paired device's bearer token; only its SHA-256 hash is stored, so the
lookup hashes what the client sends. Admin endpoints need `ANJTV_API_KEY` in `X-API-Key` (or the
web console's session cookie, which only the admin key can create); a device token never grants
admin access.
"""

from __future__ import annotations

import hmac
import os
import sqlite3
from dataclasses import dataclass

from fastapi import Request

from anjtv import db
from anjtv.access import devices
from anjtv.access.tokens import hash_token
from anjtv.admin import session
from anjtv.api.problems import ProblemError

BEARER = "bearer "


@dataclass(frozen=True)
class Device:
    device_id: str
    device_name: str


def _bearer_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith(BEARER):
        return header[len(BEARER) :].strip() or None
    return None


def find_device(connection: sqlite3.Connection, token: str) -> Device | None:
    row = connection.execute(
        "SELECT device_id, name FROM anjtv_devices "
        "WHERE token_hash = ? AND revoked_at IS NULL",
        (hash_token(token),),
    ).fetchone()
    return Device(row["device_id"], row["name"]) if row else None


def require_device(request: Request) -> Device:
    """Dependency for client endpoints: the paired, unrevoked device making the request."""
    token = _bearer_token(request)
    device = None
    if token:
        with db.transaction() as connection:
            device = find_device(connection, token)
            if device is not None:
                devices.mark_seen(
                    connection,
                    device.device_id,
                    request.client.host if request.client else "unknown",
                )
    if device is None:
        raise ProblemError(
            401,
            "Unauthorized",
            "a valid device token is required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return device


def admin_key_matches(candidate: str | None) -> bool:
    key = os.environ.get("ANJTV_API_KEY")
    if not (key and candidate):
        return False
    return hmac.compare_digest(candidate.encode(), key.encode())


def require_admin_key(request: Request) -> None:
    """Dependency for admin endpoints: `X-API-Key` must be the admin key, or a console session."""
    if not (
        admin_key_matches(request.headers.get("x-api-key"))
        or session.is_valid(request.cookies.get(session.COOKIE))
    ):
        raise ProblemError(401, "Unauthorized", "the admin key is required")
