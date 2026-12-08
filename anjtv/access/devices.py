"""Paired devices: list, revoke and last-seen tracking (REQ-022)."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

from anjtv.access.pairings import UNCLAIMED
from anjtv.timeutil import utc_now, utc_stamp

LAST_SEEN_EVERY = timedelta(minutes=1)


def list_active(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    """Paired devices that collected their token; an approval the TV hasn't collected yet isn't one."""
    return connection.execute(
        "SELECT * FROM anjtv_devices WHERE revoked_at IS NULL AND token_hash NOT LIKE ? "
        "ORDER BY created_at",
        (UNCLAIMED + "%",),
    ).fetchall()


def revoke(
    connection: sqlite3.Connection, device_id: str, now: datetime | None = None
) -> bool:
    """Revoke an active device; False if there is none with that id."""
    return (
        connection.execute(
            "UPDATE anjtv_devices SET revoked_at = ? WHERE device_id = ? AND revoked_at IS NULL",
            (utc_stamp(now or utc_now()), device_id),
        ).rowcount
        == 1
    )


def mark_seen(
    connection: sqlite3.Connection,
    device_id: str,
    address: str,
    now: datetime | None = None,
) -> None:
    """Record a request, writing at most once a minute per device (or when the address changes)."""
    now = now or utc_now()
    connection.execute(
        "UPDATE anjtv_devices SET last_seen_at = ?, last_seen_address = ? WHERE device_id = ? "
        "AND (last_seen_at IS NULL OR last_seen_at <= ? OR last_seen_address IS NOT ?)",
        (utc_stamp(now), address, device_id, utc_stamp(now - LAST_SEEN_EVERY), address),
    )
