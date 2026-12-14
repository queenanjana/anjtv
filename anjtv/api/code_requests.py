"""`/v1/code-requests`: anyone asks for a new code by email (REQ-036). No token; rate limited."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, StringConstraints

from anjtv import db
from anjtv.access import code_requests, invites
from anjtv.api.device_pairings import _address as client_address
from anjtv.api.invites import deliver, raise_problem

router = APIRouter(prefix="/v1/code-requests")

ANSWER = {"detail": "If that email is registered, a code is on its way"}


class CodeRequest(BaseModel):
    email: Annotated[str, StringConstraints(strip_whitespace=True, max_length=320)]


@router.post("", status_code=202)
def request_code(request: Request, body: CodeRequest) -> dict[str, Any]:
    """The same answer for every email, so it doesn't reveal who is registered."""
    try:
        with db.transaction() as connection:
            issued = code_requests.request(
                connection, body.email, client_address(request)
            )
    except invites.InviteError as exc:
        raise_problem(exc)
    if issued is not None:
        deliver(
            issued
        )  # a failure is logged and kept as send_failed; the answer doesn't change
    return dict(ANSWER)
