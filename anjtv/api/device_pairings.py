"""`/v1/device-pairings`: TVs request a code, the admin approves it, the TV collects its token (REQ-021)."""

from __future__ import annotations

import sqlite3
import threading
import time
from collections import deque
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, StringConstraints

from anjtv import db
from anjtv.access import pairings, users
from anjtv.api.auth import require_admin_key
from anjtv.api.problems import ProblemError

REQUESTS_PER_MINUTE = 10

router = APIRouter(prefix="/v1/device-pairings")


class RateLimiter:
    """Sliding one-minute window per source address."""

    def __init__(self, limit: int, window_s: float = 60.0):
        self.limit, self.window_s = limit, window_s
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] >= self.window_s:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            self._prune(now)
            return True

    def _prune(self, now: float) -> None:
        """Forget addresses whose window has emptied, so the table doesn't grow with every address seen."""
        idle = [
            key
            for key, hits in self._hits.items()
            if not hits or now - hits[-1] >= self.window_s
        ]
        for key in idle:
            del self._hits[key]

    def __len__(self) -> int:
        return len(self._hits)


limiter = RateLimiter(REQUESTS_PER_MINUTE)


class Approval(BaseModel):
    # stripped before the length check, so a name of only spaces is refused
    device_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
    ]
    user_id: int | None = (
        None  # REQ-021: who the TV belongs to; the admin user by default
    )


LOOPBACK = {"127.0.0.1", "::1"}


def _address(request: Request) -> str:
    """Who is asking, for the rate limit and code replacement.

    Over the tailnet, `tailscale serve` proxies from loopback, so every TV would share 127.0.0.1.
    Only then are its forwarding headers trusted: the last X-Forwarded-For entry (the one Serve
    adds) is the TV's own tailnet address. The login is only a fallback, because every TV in a
    household is usually signed in as the same person and would otherwise share one key.
    """
    peer = request.client.host if request.client else "unknown"
    if peer not in LOOPBACK:
        return peer
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
    if forwarded:
        return forwarded
    login = request.headers.get("tailscale-user-login")
    return f"tailnet-user:{login}" if login else peer


def _summary(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "pairing_id": row["pairing_id"],
        "pairing_code": row["code"],
        "status": row["status"],
        "created_at": row["created_at"],
        "expires_at": row["expires_at"],
    }


def _raise(exc: pairings.PairingError) -> None:
    headers = {"Retry-After": str(exc.retry_after_s)} if exc.retry_after_s else None
    raise ProblemError(exc.status, exc.title, exc.detail, headers=headers) from exc


@router.post("", status_code=201)
def start_pairing(request: Request) -> dict[str, Any]:
    address = _address(request)
    if not limiter.allow(address):
        raise ProblemError(
            429,
            "Too many requests",
            f"at most {REQUESTS_PER_MINUTE} pairing requests a minute",
            headers={"Retry-After": "60"},
        )
    try:
        with db.transaction() as connection:
            row = pairings.start(connection, address)
    except pairings.PairingError as exc:
        _raise(exc)
    return _summary(row)


@router.get("", dependencies=[Depends(require_admin_key)])
def list_pairings(pairing_code: str | None = None) -> dict[str, Any]:
    with db.transaction() as connection:
        rows = pairings.list_open(connection, pairing_code)
    return {"pairings": [_summary(row) for row in rows]}


@router.get("/{pairing_id}")
def get_pairing(pairing_id: str, response: Response) -> dict[str, Any]:
    """Polled by the TV. Holds the device token the first time it is read after approval."""
    response.headers["Cache-Control"] = "no-store"
    with db.transaction() as connection:
        claim = pairings.claim(connection, pairing_id)
        row = pairings.get(connection, pairing_id)
    if row is None:
        raise ProblemError(404, "Unknown pairing", "no pairing with that id")
    body = _summary(row)
    if claim is not None:
        body["device_id"] = claim.device_id
        if claim.device_token:
            body["device_token"] = claim.device_token
    return body


@router.post(
    "/{pairing_id}/approval", status_code=201, dependencies=[Depends(require_admin_key)]
)
def approve_pairing(pairing_id: str, approval: Approval) -> dict[str, Any]:
    try:
        with db.transaction() as connection:
            user = (
                users.get(connection, approval.user_id)
                if approval.user_id is not None
                else users.admin_user(connection)
            )
            if approval.user_id is not None and user is None:
                raise ProblemError(404, "Unknown user", "no user with that id")
            user_id = user["user_id"] if user is not None else None
            device_id = pairings.approve(
                connection, pairing_id, approval.device_name, user_id=user_id
            )
    except pairings.PairingError as exc:
        _raise(exc)
    return {
        "device_id": device_id,
        "device_name": approval.device_name,
        "user_id": user_id,
    }
