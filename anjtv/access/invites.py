"""Email invites and their one-time codes (REQ-033, REQ-034, REQ-036).

The admin invites an email address, which registers it as a user (REQ-035); the person gets a
6-character code that works once within 24 hours and signs one TV in, typed with their email.
Only a hash of each code is stored. A resend replaces the code, so the old one stops working; a
redeemed invite stays redeemed for good (the audit record). Failed redemptions lock out the
address that made them, and everyone if there are many. A registered user can also ask for a new
code by email (`source` `request`), which replaces their unused ones.
"""

from __future__ import annotations

import os
import re
import secrets
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from anjtv.access import users
from anjtv.access.pairings import CODE_ALPHABET, CODE_LENGTH
from anjtv.access.tokens import hash_token
from anjtv.timeutil import utc_now, utc_stamp

LIFETIME = timedelta(hours=24)
ADDRESS_FAILURE_LIMIT = 5
GLOBAL_FAILURE_LIMIT = 30
DEFAULT_LOCKOUT_MINUTES = 15
OPEN_STATUSES = ("pending", "send_failed")


class InviteError(Exception):
    def __init__(
        self, status: int, title: str, detail: str, retry_after_s: int | None = None
    ):
        super().__init__(detail)
        self.status, self.title, self.detail = status, title, detail
        self.retry_after_s = retry_after_s


REFUSED_DETAIL = "That email and code don't match an invitation. Check them, or send yourself a new code."


def refused() -> InviteError:
    """The one answer for every unusable email and code, so it doesn't tell a guesser which."""
    return InviteError(400, "Email and code don't match", REFUSED_DETAIL)


@dataclass(frozen=True)
class Issued:
    """An invite with its new code, which exists only until it has been emailed."""

    invite: sqlite3.Row
    code: str


@dataclass(frozen=True)
class Redemption:
    device_id: str
    device_token: str


def lockout_window() -> timedelta:
    text = os.environ.get("ANJTV_INVITE_LOCKOUT_MINUTES", "")
    minutes = int(text) if text.isdigit() and int(text) > 0 else DEFAULT_LOCKOUT_MINUTES
    return timedelta(minutes=minutes)


def normalize_code(typed: str) -> str:
    return re.sub(r"[\s-]", "", typed).upper()


def _new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def _parse(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp)


def status_of(row: sqlite3.Row, now: datetime | None = None) -> str:
    """The stored status, or `expired` for an open invite past its expiry."""
    if row["status"] in OPEN_STATUSES and _parse(row["expires_at"]) <= (
        now or utc_now()
    ):
        return "expired"
    return str(row["status"])


def get(connection: sqlite3.Connection, invite_id: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = connection.execute(
        "SELECT * FROM anjtv_invites WHERE invite_id = ?", (invite_id,)
    ).fetchone()
    return row


def list_all(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    return connection.execute(
        "SELECT * FROM anjtv_invites ORDER BY created_at DESC, rowid DESC"
    ).fetchall()


def _issue(
    connection: sqlite3.Connection, user: sqlite3.Row, source: str, now: datetime
) -> Issued:
    code = _new_code()
    invite_id = str(uuid.uuid4())
    connection.execute(
        "INSERT INTO anjtv_invites (invite_id, user_id, email, source, code_hash, status, "
        "created_at, expires_at) VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)",
        (
            invite_id,
            user["user_id"],
            user["email"],
            source,
            hash_token(code),
            utc_stamp(now),
            utc_stamp(now + LIFETIME),
        ),
    )
    row = get(connection, invite_id)
    assert row is not None  # inserted just above
    return Issued(row, code)


def create(
    connection: sqlite3.Connection, email: str, now: datetime | None = None
) -> Issued:
    """A new pending invite for `email`, registering the user if needed; 422 if malformed,
    409 if one is already pending."""
    now = now or utc_now()
    try:
        user = users.ensure(connection, email, now)
    except users.UserError as exc:
        raise InviteError(exc.status, exc.title, exc.detail) from exc
    for row in connection.execute(
        "SELECT * FROM anjtv_invites WHERE user_id = ? AND status = 'pending'",
        (user["user_id"],),
    ):
        if status_of(row, now) == "pending":
            raise InviteError(
                409,
                "Invite already pending",
                f"{user['email']} already has an invite that hasn't been used",
            )
    return _issue(connection, user, "invite", now)


def replace_for(
    connection: sqlite3.Connection, user: sqlite3.Row, now: datetime | None = None
) -> Issued:
    """A requested code for `user` (REQ-036); their earlier unused codes become `replaced`."""
    now = now or utc_now()
    connection.execute(
        "UPDATE anjtv_invites SET status = 'replaced' WHERE user_id = ? AND status IN (?, ?)",
        (user["user_id"], *OPEN_STATUSES),
    )
    return _issue(connection, user, "request", now)


def resend(
    connection: sqlite3.Connection, invite_id: str, now: datetime | None = None
) -> Issued:
    """Give an invite that isn't redeemed or cancelled a new code and expiry; the old code dies."""
    now = now or utc_now()
    row = _open(connection, invite_id, "resend")
    code = _new_code()
    connection.execute(
        "UPDATE anjtv_invites SET code_hash = ?, status = 'pending', expires_at = ?, sent_at = NULL, "
        "send_error = NULL WHERE invite_id = ?",
        (hash_token(code), utc_stamp(now + LIFETIME), row["invite_id"]),
    )
    updated = get(connection, invite_id)
    assert updated is not None
    return Issued(updated, code)


def cancel(connection: sqlite3.Connection, invite_id: str) -> None:
    _open(connection, invite_id, "cancel")
    connection.execute(
        "UPDATE anjtv_invites SET status = 'cancelled' WHERE invite_id = ?",
        (invite_id,),
    )


def _open(connection: sqlite3.Connection, invite_id: str, action: str) -> sqlite3.Row:
    row = get(connection, invite_id)
    if row is None:
        raise InviteError(404, "Unknown invite", "no invite with that id")
    if row["status"] not in OPEN_STATUSES:
        raise InviteError(
            409,
            "Invite closed",
            f"this invite is {row['status']}, so it can't {action}; send a new one",
        )
    return row


def record_sent(
    connection: sqlite3.Connection, invite_id: str, now: datetime | None = None
) -> None:
    connection.execute(
        "UPDATE anjtv_invites SET sent_at = ?, send_error = NULL WHERE invite_id = ?",
        (utc_stamp(now or utc_now()), invite_id),
    )


def record_send_failure(
    connection: sqlite3.Connection, invite_id: str, error: str
) -> None:
    connection.execute(
        "UPDATE anjtv_invites SET status = 'send_failed', send_error = ? WHERE invite_id = ? AND status = 'pending'",
        (error, invite_id),
    )


def _locked_for(
    failures: list[datetime], limit: int, now: datetime, window: timedelta
) -> int | None:
    """Seconds left of a lockout that `limit` failures within one window started, if any.

    `failures` is newest first. The lockout lasts one window from the last failure, so it ends
    at the same time however the failures were spread.
    """
    if len(failures) < limit or failures[0] - failures[limit - 1] > window:
        return None
    left = (failures[0] + window - now).total_seconds()
    return max(1, int(left) + 1) if left > 0 else None


def _check_lockout(
    connection: sqlite3.Connection, address: str, now: datetime, window: timedelta
) -> None:
    since = utc_stamp(
        now - 2 * window
    )  # older failures can't be part of a lockout still running
    connection.execute(
        "DELETE FROM anjtv_invite_failures WHERE failed_at < ?", (since,)
    )
    rows = connection.execute(
        "SELECT source_address, failed_at FROM anjtv_invite_failures ORDER BY failed_at DESC"
    ).fetchall()
    everyone = [_parse(r["failed_at"]) for r in rows]
    mine = [_parse(r["failed_at"]) for r in rows if r["source_address"] == address]
    for failures, limit, who in (
        (mine, ADDRESS_FAILURE_LIMIT, "from this address"),
        (everyone, GLOBAL_FAILURE_LIMIT, "overall"),
    ):
        wait = _locked_for(failures, limit, now, window)
        if wait is not None:
            raise InviteError(
                429,
                "Too many wrong invite codes",
                f"too many wrong codes {who}; try again later",
                retry_after_s=wait,
            )


def record_failure(
    connection: sqlite3.Connection, address: str, now: datetime | None = None
) -> None:
    connection.execute(
        "INSERT INTO anjtv_invite_failures (source_address, failed_at) VALUES (?, ?)",
        (address, utc_stamp(now or utc_now())),
    )


def redeem(
    connection: sqlite3.Connection,
    email: str,
    typed_code: str,
    address: str,
    device_name: str | None = None,
    now: datetime | None = None,
) -> Redemption:
    """Turn a pending code of `email`'s user into a device and its token. A refusal raises
    refused(); the caller records the failure in its own transaction, so the rollback here
    doesn't undo it."""
    now = now or utc_now()
    _check_lockout(connection, address, now, lockout_window())
    code = normalize_code(typed_code)
    user = users.find(connection, email)
    if user is None or len(code) != CODE_LENGTH or not set(code) <= set(CODE_ALPHABET):
        raise refused()
    row = connection.execute(
        "SELECT * FROM anjtv_invites WHERE code_hash = ? AND user_id = ? AND status = 'pending' "
        "AND expires_at > ?",
        (hash_token(code), user["user_id"], utc_stamp(now)),
    ).fetchone()
    if row is None:
        raise refused()
    device_id, token = str(uuid.uuid4()), secrets.token_urlsafe(32)
    connection.execute(
        "INSERT INTO anjtv_devices (device_id, name, token_hash, created_at, invite_id, user_id) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            device_id,
            device_name or user["email"],
            hash_token(token),
            utc_stamp(now),
            row["invite_id"],
            user["user_id"],
        ),
    )
    claimed = connection.execute(
        "UPDATE anjtv_invites SET status = 'redeemed', redeemed_at = ?, redeemed_address = ?, device_id = ? "
        "WHERE invite_id = ? AND status = 'pending'",
        (utc_stamp(now), address, device_id, row["invite_id"]),
    ).rowcount
    if not claimed:  # another request redeemed it first
        raise refused()
    return Redemption(device_id, token)
