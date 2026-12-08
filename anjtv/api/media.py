"""`GET /v1/media/{media_id}`: stream a catalogued file with range support (REQ-015)."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse

from anjtv import media_library
from anjtv.api.auth import require_device
from anjtv.api.problems import ProblemError

MEDIA_ID = re.compile(r"[0-9a-f]{24}")

router = APIRouter(prefix="/v1/media", dependencies=[Depends(require_device)])


@router.api_route("/{media_id}", methods=["GET", "HEAD"])
def get_media(media_id: str) -> FileResponse:
    path = (
        media_library.library.path_for(media_id)
        if MEDIA_ID.fullmatch(media_id)
        else None
    )
    if path is None:
        raise ProblemError(404, "Unknown media", "no catalogued file has that id")
    # Starlette answers Range requests with 206 and sets Accept-Ranges: bytes.
    return FileResponse(path, headers={"Cache-Control": "private, max-age=3600"})
