"""UTC timestamps in the project format: 2026-12-05T18:49:12.345Z."""

from __future__ import annotations

from datetime import UTC, datetime


def utc_now() -> datetime:
    return datetime.now(UTC)


def utc_stamp(dt: datetime) -> str:
    if dt.tzinfo is None:
        raise ValueError("naive datetime; give it a time zone")
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
