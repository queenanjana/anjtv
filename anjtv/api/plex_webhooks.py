"""`POST /v1/plex/webhooks?key=<webhook secret>` (REQ-004, REQ-006).

Plex can't send headers, so the separate `ANJTV_WEBHOOK_SECRET` comes in the query; the admin
key and device tokens aren't accepted here. Plex posts multipart form data whose `payload` field
is JSON; only `library.new` does anything, every other event is acknowledged and ignored.
"""

from __future__ import annotations

import hmac
import json
import logging
import os
from email.parser import BytesParser
from email.policy import HTTP
from typing import cast
from urllib.parse import parse_qs

from fastapi import APIRouter, Request, Response

from anjtv.api.problems import ProblemError
from anjtv.plex import refresh

MAX_BODY = 1_000_000  # Plex includes a thumbnail; the payload itself is small
TRIGGERING_EVENTS = {"library.new"}

router = APIRouter()
log = logging.getLogger(__name__)


def _secret_ok(candidate: str | None) -> bool:
    secret = os.environ.get("ANJTV_WEBHOOK_SECRET")
    if not (secret and candidate):
        return False
    return hmac.compare_digest(candidate.encode(), secret.encode())


def payload_field(content_type: str, body: bytes) -> str | None:
    """The `payload` form field from a multipart or URL-encoded body."""
    if content_type.startswith("application/x-www-form-urlencoded"):
        return parse_qs(body.decode("utf-8", "replace")).get("payload", [None])[0]
    if content_type.startswith("multipart/form-data"):
        message = BytesParser(policy=HTTP).parsebytes(
            b"Content-Type: " + content_type.encode() + b"\r\n\r\n" + body
        )
        for part in message.iter_parts():
            if part.get_param("name", header="content-disposition") == "payload":
                return (
                    part.get_content()
                    if part.get_content_maintype() == "text"
                    else cast(bytes, part.get_payload(decode=True)).decode(
                        "utf-8", "replace"
                    )
                )
    return None


def event_name(payload: str | None) -> str | None:
    try:
        data = json.loads(payload) if payload else None
    except ValueError:
        return None
    return (
        data.get("event")
        if isinstance(data, dict) and isinstance(data.get("event"), str)
        else None
    )


@router.post("/v1/plex/webhooks", status_code=204, response_class=Response)
async def plex_webhook(request: Request, key: str | None = None) -> Response:
    if not _secret_ok(key):
        raise ProblemError(
            401, "Unauthorized", "the webhook secret is required in ?key="
        )
    body = (await request.body())[:MAX_BODY]
    event = event_name(payload_field(request.headers.get("content-type", ""), body))
    if event in TRIGGERING_EVENTS:
        log.info("Plex %s: sync and rebuild queued", event)
        refresh.queue.request("webhook")
    return Response(status_code=204)
