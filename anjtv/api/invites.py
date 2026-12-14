"""`/v1/invites` (admin) and `/v1/invite-redemptions` (TVs): email invites (REQ-033, REQ-034)."""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime
from typing import Annotated, Any, NoReturn

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, StringConstraints

from anjtv import db
from anjtv.access import invite_email, invites, mailer
from anjtv.api.auth import require_admin_key
from anjtv.api.device_pairings import _address as client_address
from anjtv.api.problems import ProblemError

log = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/invites", dependencies=[Depends(require_admin_key)])
redemptions = APIRouter(prefix="/v1/invite-redemptions")


class NewInvite(BaseModel):
    email: Annotated[str, StringConstraints(strip_whitespace=True, max_length=320)]


class RedemptionRequest(BaseModel):
    email: Annotated[str, StringConstraints(strip_whitespace=True, max_length=320)]
    invite_code: Annotated[str, StringConstraints(max_length=32)]
    device_name: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
        ]
        | None
    ) = None


def raise_problem(exc: invites.InviteError) -> NoReturn:
    headers = {"Retry-After": str(exc.retry_after_s)} if exc.retry_after_s else None
    raise ProblemError(exc.status, exc.title, exc.detail, headers=headers) from exc


def _summary(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "invite_id": row["invite_id"],
        "user_id": row["user_id"],
        "email": row["email"],
        "source": row["source"],
        "status": invites.status_of(row),
        "created_at": row["created_at"],
        "expires_at": row["expires_at"],
        "sent_at": row["sent_at"],
        "send_error": row["send_error"],
        "redeemed_at": row["redeemed_at"],
        "redeemed_address": row["redeemed_address"],
        "device_id": row["device_id"],
    }


def deliver(issued: invites.Issued) -> mailer.MailError | None:
    """Email the code and record the outcome; the error when sending failed (kept as send_failed)."""
    invite_id = issued.invite["invite_id"]
    try:
        settings = mailer.settings_from_env()
        expires = datetime.fromisoformat(issued.invite["expires_at"])
        mailer.send(
            invite_email.compose(issued.invite["email"], issued.code, expires), settings
        )
    except mailer.MailError as exc:
        log.warning("invite %s: %s", invite_id, exc)
        with db.transaction() as connection:
            invites.record_send_failure(connection, invite_id, str(exc))
        return exc
    with db.transaction() as connection:
        invites.record_sent(connection, invite_id)
    return None


def _email(issued: invites.Issued) -> dict[str, Any]:
    """Send the code; on failure keep the invite as send_failed and answer 502."""
    error = deliver(issued)
    if error is not None:
        raise ProblemError(
            502,
            "Invite email not sent",
            f"{error}. The invite is kept; resend it once fixed.",
        ) from error
    with db.transaction() as connection:
        row = invites.get(connection, issued.invite["invite_id"])
    assert row is not None
    return _summary(row)


@router.post("", status_code=201)
def create_invite(body: NewInvite) -> dict[str, Any]:
    try:
        with db.transaction() as connection:
            issued = invites.create(connection, body.email)
    except invites.InviteError as exc:
        raise_problem(exc)
    return _email(issued)


@router.get("")
def list_invites() -> dict[str, Any]:
    with db.transaction() as connection:
        rows = invites.list_all(connection)
    return {"invites": [_summary(row) for row in rows]}


@router.post("/{invite_id}/resends", status_code=201)
def resend_invite(invite_id: str) -> dict[str, Any]:
    try:
        with db.transaction() as connection:
            issued = invites.resend(connection, invite_id)
    except invites.InviteError as exc:
        raise_problem(exc)
    return _email(issued)


@router.delete("/{invite_id}", status_code=204)
def cancel_invite(invite_id: str) -> Response:
    try:
        with db.transaction() as connection:
            invites.cancel(connection, invite_id)
    except invites.InviteError as exc:
        raise_problem(exc)
    return Response(status_code=204)


@redemptions.post("", status_code=201)
def redeem_invite(
    request: Request, body: RedemptionRequest, response: Response
) -> dict[str, Any]:
    """Open to any client (no token): email and code are the credential, guarded by the lockout."""
    response.headers["Cache-Control"] = "no-store"
    address = client_address(request)
    try:
        with db.transaction() as connection:
            result = invites.redeem(
                connection, body.email, body.invite_code, address, body.device_name
            )
    except invites.InviteError as exc:
        if exc.status == 400:
            with db.transaction() as connection:
                invites.record_failure(connection, address)
        raise_problem(exc)
    return {"device_id": result.device_id, "device_token": result.device_token}
