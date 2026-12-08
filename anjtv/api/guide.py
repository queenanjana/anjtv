"""`GET /v1/guide`: programs per channel for a window of 1 to 24 hours (REQ-013)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from fastapi import APIRouter, Depends, Query

from anjtv import db
from anjtv.api.auth import require_device
from anjtv.api.problems import ProblemError
from anjtv.channels import guide, status
from anjtv.timeutil import utc_now, utc_stamp

router = APIRouter(prefix="/v1/guide", dependencies=[Depends(require_device)])


def _window_start(start_time: str | None) -> dt.datetime:
    if start_time is None:
        return utc_now()
    try:
        start = dt.datetime.fromisoformat(start_time)
    except ValueError:
        raise ProblemError(
            400, "Invalid start_time", "start_time must be an ISO 8601 time with a zone"
        ) from None
    if start.tzinfo is None:
        raise ProblemError(
            400, "Invalid start_time", "start_time needs a zone marker, e.g. Z"
        )
    return start


@router.get("")
def get_guide(start_time: str | None = None, hours: int = Query(3)) -> dict[str, Any]:
    if not guide.MIN_HOURS <= hours <= guide.MAX_HOURS:
        raise ProblemError(
            400,
            "Invalid hours",
            f"hours must be {guide.MIN_HOURS} to {guide.MAX_HOURS}",
        )
    start = _window_start(start_time)
    end = start + dt.timedelta(hours=hours)
    from fs42.station_manager import StationManager

    manager = StationManager()
    channels = []
    with db.connect() as connection:
        lookup = guide.media_item_lookup(connection)
        for channel in status.visible():
            station = manager.station_by_channel(channel["channel_number"])
            blocks = (
                guide.load_blocks(station["network_name"], start, end)
                if station
                else []
            )
            channels.append(
                {
                    "channel_number": channel["channel_number"],
                    "name": channel["name"],
                    "is_on_air": channel["is_on_air"],
                    "programs": guide.programs(blocks, lookup),
                }
            )
    return {
        "start_time": utc_stamp(start),
        "end_time": utc_stamp(end),
        "channels": channels,
    }
