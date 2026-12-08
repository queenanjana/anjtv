"""When a channel is on the air: enabled flag and yearly availability windows (REQ-027)."""

from __future__ import annotations

import datetime
import os
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from anjtv.channels.schema import Channel
from anjtv.settings import SettingsError


def local_today(environ: dict[str, str] | None = None) -> datetime.date:
    """Today's date in ANJTV_LOCAL_TIMEZONE (IANA name, default UTC)."""
    name = (environ if environ is not None else os.environ).get(
        "ANJTV_LOCAL_TIMEZONE"
    ) or "UTC"
    try:
        zone = ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise SettingsError(
            f"ANJTV_LOCAL_TIMEZONE: unknown time zone {name!r}"
        ) from exc
    return datetime.datetime.now(datetime.UTC).astimezone(zone).date()


def in_season(channel: Channel, today: datetime.date) -> bool:
    """True when the channel has no windows or `today` falls in one (windows may wrap 1 January)."""
    if not channel.availability:
        return True
    day = today.strftime("%m-%d")
    for window in channel.availability:
        if window.start <= window.end:
            if window.start <= day <= window.end:
                return True
        elif day >= window.start or day <= window.end:
            return True
    return False


def inactive_reason(channel: Channel, today: datetime.date) -> str | None:
    """Why the channel isn't scheduled today, or None when it should be."""
    if not channel.enabled:
        return "disabled"
    if not in_season(channel, today):
        return "outside its availability windows"
    return None
