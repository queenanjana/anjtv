"""`GET /v1/subtitles/{subtitle_id}`: an English Plex subtitle for a device (REQ-041).

The subtitle is fetched from Plex with the server's token, which never reaches the device.
"""

from __future__ import annotations

import logging
import os
import re

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from anjtv import db
from anjtv.api.auth import require_device
from anjtv.api.problems import ProblemError
from anjtv.plex import subtitles
from anjtv.plex.client import PlexClient, PlexError

SUBTITLE_ID = re.compile(r"[1-9][0-9]{0,17}")

router = APIRouter(prefix="/v1/subtitles", dependencies=[Depends(require_device)])
log = logging.getLogger(__name__)


def plex_client() -> PlexClient | None:
    url, token = os.environ.get("ANJTV_PLEX_URL"), os.environ.get("ANJTV_PLEX_TOKEN")
    return PlexClient(url, token) if url and token else None


@router.get("/{subtitle_id}")
def get_subtitle(subtitle_id: str) -> Response:
    found = None
    if SUBTITLE_ID.fullmatch(subtitle_id):
        with db.connect() as connection:
            found = subtitles.find(connection, int(subtitle_id))
    if found is None:
        raise ProblemError(404, "Unknown subtitle", "no recorded subtitle has that id")
    stream_id, fmt = found
    client = plex_client()
    if client is None:
        raise ProblemError(502, "Plex unavailable", "Plex isn't configured")
    try:
        body = client.stream(stream_id)
    except PlexError as exc:
        log.warning("subtitle %s: %s", subtitle_id, exc)
        raise ProblemError(
            502, "Plex unavailable", "the subtitle couldn't be fetched from Plex"
        ) from None
    return Response(
        body,
        media_type=subtitles.CONTENT_TYPES[fmt],
        headers={"Cache-Control": "private, max-age=3600"},
    )
