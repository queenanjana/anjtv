"""`GET /v1/channels/{channel_number}/now-playing`: tune to the live position (REQ-014).

Each segment lists its file's English Plex subtitles (REQ-041).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from fastapi import APIRouter, Depends

from anjtv import db
from anjtv.api.auth import require_device
from anjtv.api.problems import ProblemError
from anjtv.channels import now_playing, status
from anjtv.plex import subtitles

router = APIRouter(prefix="/v1/channels", dependencies=[Depends(require_device)])


@router.get("/{channel_number}/now-playing")
def get_now_playing(channel_number: int) -> dict[str, Any]:
    from fs42.station_manager import StationManager

    station = StationManager().station_by_channel(channel_number)
    listed = {s["channel_number"] for s in status.visible()}
    if station is None or channel_number not in listed:
        raise ProblemError(
            404, "Unknown channel", f"there is no channel {channel_number}"
        )
    now = (
        dt.datetime.now()
    )  # FS42's schedule is in naive local time (UTC in the container)
    blocks = now_playing.load_blocks(station["network_name"], now)
    with db.connect() as connection:
        result = now_playing.now_playing(
            blocks, now, subtitles.by_path_lookup(connection)
        )
    if result is None:
        raise ProblemError(
            503,
            "Nothing scheduled",
            f"channel {channel_number} has no schedule for now",
            headers={"Retry-After": "10"},
        )
    return {"channel_number": channel_number, **result}
