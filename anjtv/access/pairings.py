"""Device pairing (REQ-021).

A TV asks for a pairing and shows its 6-character code; the admin approves the code with a
device name. The TV then collects its device token once. The token is generated at that moment
and only its hash is stored (REQ-004), so no plain token ever reaches the database. Until then
the new device holds an unusable placeholder hash. Approval gives the TV a fresh 10 minutes to
collect the token; if it doesn't, the pairing expires and the placeholder device is removed, so
no device is left that can never sign in.
"""

from __future__ import annotations

import math
import secrets
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from anjtv.access.tokens import hash_token
from anjtv.timeutil import utc_now, utc_stamp

CODE_ALPHABET = (
    "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I, which look alike on a TV
)
CODE_LENGTH = 6
LIFETIME = timedelta(minutes=10)
MAX_OPEN = 5
UNCLAIMED = "unclaimed:"  # token_hash prefix of an approved device that hasn't collected its token


class PairingError(Exception):
    def __init__(
        self, status: int, title: str, detail: str, retry_after_s: int | None = None
    ):
        super().__init__(detail)
        self.status, self.title, self.detail = status, title, detail
        self.retry_after_s = retry_after_s


@dataclass(frozen=True)
class Claim:
    device_id: str
    device_token: str | None  # set only the first time an approved pairing is read


def _expire(connection: sqlite3.Connection, now: datetime) -> None:
    stamp = utc_stamp(now)
    uncollected = connection.execute(
        "SELECT device_id, pairing_id FROM anjtv_device_pairings "
        "WHERE status = 'approved' AND expires_at <= ?",
        (stamp,),
    ).fetchall()
    connection.execute(
        "UPDATE anjtv_device_pairings SET status = 'expired', device_id = NULL "
        "WHERE status IN ('pending', 'approved') AND expires_at <= ?",
        (stamp,),
    )
    # the placeholder hash names the pairing, so only a device that never got its token is removed
    connection.executemany(
        "DELETE FROM anjtv_devices WHERE device_id = ? AND token_hash = ?",
        [(row["device_id"], UNCLAIMED + row["pairing_id"]) for row in uncollected],
    )


def _seconds_until_a_slot(connection: sqlite3.Connection, now: datetime) -> int:
    oldest = connection.execute(
        "SELECT MIN(expires_at) FROM anjtv_device_pairings WHERE status = 'pending'"
    ).fetchone()[0]
    expires = datetime.fromisoformat(oldest)
    return max(1, math.ceil((expires - now).total_seconds()))


def _new_code(connection: sqlite3.Connection) -> str:
    while True:
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        if not connection.execute(
            "SELECT 1 FROM anjtv_device_pairings WHERE code = ? AND status = 'pending'",
            (code,),
        ).fetchone():
            return code


def start(
    connection: sqlite3.Connection, address: str, now: datetime | None = None
) -> sqlite3.Row:
    """Open a pairing for the device at `address`; its earlier pending code from there is cancelled."""
    now = now or utc_now()
    _expire(connection, now)
    connection.execute(
        "UPDATE anjtv_device_pairings SET status = 'expired' "
        "WHERE status = 'pending' AND source_address = ?",
        (address,),
    )
    open_count = connection.execute(
        "SELECT COUNT(*) FROM anjtv_device_pairings WHERE status = 'pending'"
    ).fetchone()[0]
    if open_count >= MAX_OPEN:
        raise PairingError(
            429,
            "Too many open pairings",
            f"at most {MAX_OPEN} pairings can be open at once; approve or wait for one to expire",
            retry_after_s=_seconds_until_a_slot(connection, now),
        )
    pairing_id = secrets.token_urlsafe(
        24
    )  # unguessable: reading it yields the device token once
    connection.execute(
        "INSERT INTO anjtv_device_pairings (pairing_id, code, status, created_at, expires_at, "
        "source_address) VALUES (?, ?, 'pending', ?, ?, ?)",
        (
            pairing_id,
            _new_code(connection),
            utc_stamp(now),
            utc_stamp(now + LIFETIME),
            address,
        ),
    )
    row = get(connection, pairing_id)
    assert row is not None  # inserted just above
    return row


def get(connection: sqlite3.Connection, pairing_id: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = connection.execute(
        "SELECT * FROM anjtv_device_pairings WHERE pairing_id = ?", (pairing_id,)
    ).fetchone()
    return row


def list_open(
    connection: sqlite3.Connection, code: str | None = None, now: datetime | None = None
) -> list[sqlite3.Row]:
    _expire(connection, now or utc_now())
    sql, args = "SELECT * FROM anjtv_device_pairings WHERE status = 'pending'", []
    if code:
        sql, args = sql + " AND code = ?", [code.upper()]
    return connection.execute(sql + " ORDER BY created_at", args).fetchall()


def approve(
    connection: sqlite3.Connection,
    pairing_id: str,
    device_name: str,
    now: datetime | None = None,
    user_id: int | None = None,
) -> str:
    """Create the device for a pending pairing, belonging to `user_id`; return its device_id.
    The TV then has LIFETIME to collect it."""
    now = now or utc_now()
    _expire(connection, now)
    pairing = get(connection, pairing_id)
    if pairing is None:
        raise PairingError(404, "Unknown pairing", "no pairing with that id")
    if pairing["status"] != "pending":
        raise PairingError(
            409, "Pairing not open", f"this pairing is {pairing['status']}"
        )
    device_id = str(uuid.uuid4())
    connection.execute(
        "INSERT INTO anjtv_devices (device_id, name, token_hash, created_at, user_id) "
        "VALUES (?, ?, ?, ?, ?)",
        (device_id, device_name, UNCLAIMED + pairing_id, utc_stamp(now), user_id),
    )
    connection.execute(
        "UPDATE anjtv_device_pairings SET status = 'approved', approved_at = ?, device_id = ?, "
        "expires_at = ? WHERE pairing_id = ?",
        (utc_stamp(now), device_id, utc_stamp(now + LIFETIME), pairing_id),
    )
    return device_id


def claim(
    connection: sqlite3.Connection, pairing_id: str, now: datetime | None = None
) -> Claim | None:
    """The device id once approved, with its new token the first time only; None while pending or expired."""
    _expire(connection, now or utc_now())
    pairing = get(connection, pairing_id)
    if pairing is None or pairing["device_id"] is None:
        return None
    updated = connection.execute(
        "UPDATE anjtv_device_pairings SET status = 'claimed' "
        "WHERE pairing_id = ? AND status = 'approved'",
        (pairing_id,),
    ).rowcount
    if not updated:
        return Claim(pairing["device_id"], None)
    token = secrets.token_urlsafe(32)
    connection.execute(
        "UPDATE anjtv_devices SET token_hash = ? WHERE device_id = ?",
        (hash_token(token), pairing["device_id"]),
    )
    return Claim(pairing["device_id"], token)
