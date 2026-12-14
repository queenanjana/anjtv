"""Paired devices: list, revoke and last-seen tracking (REQ-022); each belongs to a user (REQ-035)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta

from anjtv.access.pairings import UNCLAIMED
from anjtv.timeutil import utc_now, utc_stamp

LAST_SEEN_EVERY = timedelta(minutes=1)
PAGE_SIZE = 50
# Paired devices that collected their token; an approval the TV hasn't collected yet isn't one.
ACTIVE = "d.revoked_at IS NULL AND d.token_hash NOT LIKE ?"


@dataclass(frozen=True)
class Page:
    rows: list[sqlite3.Row]
    total: int


def list_page(
    connection: sqlite3.Connection, user: str | None = None, page: int = 1
) -> Page:
    """One page of active devices, newest first, with their user; `user` filters on part of
    the user's email, case ignored."""
    where, params = ACTIVE, [UNCLAIMED + "%"]
    if user:
        where += " AND u.email LIKE ? ESCAPE '\\'"
        params.append("%" + _escape_like(user.strip()) + "%")
    base = f"FROM anjtv_devices d LEFT JOIN anjtv_users u ON u.user_id = d.user_id WHERE {where}"
    total = int(connection.execute(f"SELECT COUNT(*) {base}", params).fetchone()[0])
    rows = connection.execute(
        f"SELECT d.*, u.email AS user_email {base} "
        "ORDER BY d.created_at DESC, d.rowid DESC LIMIT ? OFFSET ?",
        [*params, PAGE_SIZE, (max(page, 1) - 1) * PAGE_SIZE],
    ).fetchall()
    return Page(rows, total)


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_for_user(connection: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    return connection.execute(
        f"SELECT d.* FROM anjtv_devices d WHERE {ACTIVE} AND d.user_id = ? "
        "ORDER BY d.created_at, d.rowid",
        (UNCLAIMED + "%", user_id),
    ).fetchall()


def owner(connection: sqlite3.Connection, device_id: str) -> sqlite3.Row | None:
    """The user a device belongs to, if any."""
    row: sqlite3.Row | None = connection.execute(
        "SELECT u.* FROM anjtv_devices d JOIN anjtv_users u ON u.user_id = d.user_id "
        "WHERE d.device_id = ?",
        (device_id,),
    ).fetchone()
    return row


def revoke(
    connection: sqlite3.Connection,
    device_id: str,
    now: datetime | None = None,
    user_id: int | None = None,
) -> bool:
    """Revoke an active device (only one of `user_id`'s when given); False if there is none."""
    sql = "UPDATE anjtv_devices SET revoked_at = ? WHERE device_id = ? AND revoked_at IS NULL"
    params: list[object] = [utc_stamp(now or utc_now()), device_id]
    if user_id is not None:
        sql += " AND user_id = ?"
        params.append(user_id)
    return connection.execute(sql, params).rowcount == 1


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
