"""Registered users (REQ-035): everyone invited, added by the admin, or named in ANJTV_ADMIN_EMAIL.

A user is a sequence `user_id` and an email (unique, case ignored). Invite codes and TVs belong
to a user. The admin's own address comes from the env file, so it never sits in the repository.
"""

from __future__ import annotations

import os
import re
import sqlite3
from datetime import datetime

from anjtv.access.pairings import UNCLAIMED
from anjtv.timeutil import utc_now, utc_stamp

ADMIN_EMAIL_VARIABLE = "ANJTV_ADMIN_EMAIL"
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
MAX_EMAIL_LENGTH = 254


class UserError(Exception):
    def __init__(self, status: int, title: str, detail: str):
        super().__init__(detail)
        self.status, self.title, self.detail = status, title, detail


def checked_email(email: str) -> str:
    """`email` stripped, or 422 when it isn't one plausible address."""
    email = email.strip()
    if len(email) > MAX_EMAIL_LENGTH or not EMAIL_PATTERN.fullmatch(email):
        raise UserError(
            422,
            "Invalid email address",
            "give one email address, like name@example.com",
        )
    return email


def find(connection: sqlite3.Connection, email: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = connection.execute(
        "SELECT * FROM anjtv_users WHERE email = ? COLLATE NOCASE", (email.strip(),)
    ).fetchone()
    return row


def get(connection: sqlite3.Connection, user_id: int) -> sqlite3.Row | None:
    row: sqlite3.Row | None = connection.execute(
        "SELECT * FROM anjtv_users WHERE user_id = ?", (user_id,)
    ).fetchone()
    return row


def _insert(
    connection: sqlite3.Connection, email: str, now: datetime | None
) -> sqlite3.Row:
    cursor = connection.execute(
        "INSERT INTO anjtv_users (email, created_at) VALUES (?, ?)",
        (email, utc_stamp(now or utc_now())),
    )
    row = get(connection, int(cursor.lastrowid or 0))
    assert row is not None  # inserted just above
    return row


def ensure(
    connection: sqlite3.Connection, email: str, now: datetime | None = None
) -> sqlite3.Row:
    """The user with `email`, registering one if there is none."""
    email = checked_email(email)
    return find(connection, email) or _insert(connection, email, now)


def add(
    connection: sqlite3.Connection, email: str, now: datetime | None = None
) -> sqlite3.Row:
    """Register a new user; 409 when the address already is one."""
    email = checked_email(email)
    if find(connection, email) is not None:
        raise UserError(409, "User already registered", f"{email} is already a user")
    return _insert(connection, email, now)


def list_all(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    """Every user with their number of active TVs, in id order."""
    return connection.execute(
        "SELECT u.*, (SELECT COUNT(*) FROM anjtv_devices d WHERE d.user_id = u.user_id "
        "AND d.revoked_at IS NULL AND d.token_hash NOT LIKE ?) AS device_count "
        "FROM anjtv_users u ORDER BY u.user_id",
        (UNCLAIMED + "%",),
    ).fetchall()


def admin_user(connection: sqlite3.Connection) -> sqlite3.Row | None:
    """The user named in ANJTV_ADMIN_EMAIL, if it is set and registered."""
    email = os.environ.get(ADMIN_EMAIL_VARIABLE, "").strip()
    return find(connection, email) if email else None


def seed_admin(connection: sqlite3.Connection) -> sqlite3.Row | None:
    """At startup: register ANJTV_ADMIN_EMAIL and give it every TV that has no user yet."""
    email = os.environ.get(ADMIN_EMAIL_VARIABLE, "").strip()
    if not email:
        return None
    user = ensure(connection, email)
    connection.execute(
        "UPDATE anjtv_devices SET user_id = ? WHERE user_id IS NULL", (user["user_id"],)
    )
    return user
