"""New codes on request (REQ-036): a registered user asks for a code with just their email.

The answer never says whether an email is registered. Limits keep it from flooding an inbox or
being used to probe: 3 codes an hour per email (more requests are answered the same, silently
sending nothing) and 10 requests an hour per source address (then 429). A signed-in TV asking
for its own user has only the per-email limit, and is told when it is reached.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timedelta

from anjtv.access import invites, users
from anjtv.timeutil import utc_now, utc_stamp

DEFAULT_WINDOW_MINUTES = 60
PER_EMAIL_LIMIT = 3
PER_ADDRESS_LIMIT = 10
ACCOUNT_SOURCE = "account"  # source_address of requests from a signed-in TV


def window() -> timedelta:
    """An hour; staging shortens it with ANJTV_CODE_REQUEST_WINDOW_MINUTES so tests can follow each other."""
    text = os.environ.get("ANJTV_CODE_REQUEST_WINDOW_MINUTES", "")
    minutes = int(text) if text.isdigit() and int(text) > 0 else DEFAULT_WINDOW_MINUTES
    return timedelta(minutes=minutes)


def _wait(stamps: list[str], limit: int, now: datetime) -> int | None:
    """Seconds until the oldest of the last `limit` stamps (newest first) leaves the window."""
    if len(stamps) < limit:
        return None
    left = (datetime.fromisoformat(stamps[limit - 1]) + window() - now).total_seconds()
    return max(1, int(left) + 1)


def _recent(
    connection: sqlite3.Connection, where: str, value: str, now: datetime
) -> list[str]:
    connection.execute(
        "DELETE FROM anjtv_code_requests WHERE requested_at <= ?",
        (utc_stamp(now - window()),),
    )
    rows = connection.execute(
        f"SELECT requested_at FROM anjtv_code_requests WHERE {where} ORDER BY requested_at DESC",
        (value,),
    ).fetchall()
    return [str(r["requested_at"]) for r in rows]


def _sent_wait(connection: sqlite3.Connection, email: str, now: datetime) -> int | None:
    sent = _recent(connection, "sent = 1 AND email = ? COLLATE NOCASE", email, now)
    return _wait(sent, PER_EMAIL_LIMIT, now)


def _record(
    connection: sqlite3.Connection, email: str, address: str, sent: bool, now: datetime
) -> None:
    connection.execute(
        "INSERT INTO anjtv_code_requests (email, source_address, requested_at, sent) "
        "VALUES (?, ?, ?, ?)",
        (email, address, utc_stamp(now), int(sent)),
    )


def request(
    connection: sqlite3.Connection,
    email: str,
    address: str,
    now: datetime | None = None,
) -> invites.Issued | None:
    """A new code for `email` if it is a user within its limit, else None; 429 per address."""
    now = now or utc_now()
    wait = _wait(
        _recent(connection, "source_address = ?", address, now), PER_ADDRESS_LIMIT, now
    )
    if wait is not None:
        raise invites.InviteError(
            429,
            "Too many code requests",
            f"at most {PER_ADDRESS_LIMIT} code requests an hour from one address",
            retry_after_s=wait,
        )
    user = users.find(connection, email)
    if user is None or _sent_wait(connection, user["email"], now) is not None:
        _record(connection, email.strip(), address, False, now)
        return None
    _record(connection, user["email"], address, True, now)
    return invites.replace_for(connection, user, now)


def request_for_user(
    connection: sqlite3.Connection, user: sqlite3.Row, now: datetime | None = None
) -> invites.Issued:
    """A new code for a signed-in TV's own user; 429 once the per-email limit is reached."""
    now = now or utc_now()
    wait = _sent_wait(connection, user["email"], now)
    if wait is not None:
        raise invites.InviteError(
            429,
            "Too many codes",
            f"at most {PER_EMAIL_LIMIT} codes an hour; try again later",
            retry_after_s=wait,
        )
    _record(connection, user["email"], ACCOUNT_SOURCE, True, now)
    return invites.replace_for(connection, user, now)
