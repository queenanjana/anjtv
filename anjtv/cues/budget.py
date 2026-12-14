"""How long a background cue-point scan may run (REQ-038, SPEC-003 revision 2).

The admin's value from the console wins, then `ANJTV_CUE_SCAN_MAX_MINUTES`, then 240 minutes.
`0` pauses background scans: a run scans nothing and leaves everything for later.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
from dataclasses import dataclass
from typing import TypeGuard

from anjtv.timeutil import utc_now, utc_stamp

DEFAULT_MAX_MINUTES = 240
MAX_ALLOWED = 1440
KEY = "cue_scan_max_minutes"

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Budget:
    max_minutes: int
    source: str  # console, env or default


def _from_env() -> int | None:
    raw = os.environ.get("ANJTV_CUE_SCAN_MAX_MINUTES")
    if not raw:
        return None
    try:
        value = int(float(raw))
    except ValueError:
        log.warning("ANJTV_CUE_SCAN_MAX_MINUTES is not a number; ignoring it")
        return None
    return value if 0 <= value <= MAX_ALLOWED else None


def current(connection: sqlite3.Connection) -> Budget:
    row = connection.execute(
        "SELECT value FROM anjtv_settings WHERE setting_key = ?", (KEY,)
    ).fetchone()
    if row is not None:
        return Budget(int(json.loads(row[0])), "console")
    env = _from_env()
    if env is not None:
        return Budget(env, "env")
    return Budget(DEFAULT_MAX_MINUTES, "default")


def valid(value: object) -> TypeGuard[int]:
    """A whole number of minutes from 0 to 1440 (booleans don't count)."""
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and 0 <= value <= MAX_ALLOWED
    )


def save(connection: sqlite3.Connection, max_minutes: int) -> None:
    if not valid(max_minutes):
        raise ValueError(f"max_minutes must be a whole number from 0 to {MAX_ALLOWED}")
    connection.execute(
        "INSERT INTO anjtv_settings (setting_key, value, updated_at) VALUES (?, ?, ?)"
        " ON CONFLICT (setting_key) DO UPDATE SET value = excluded.value,"
        " updated_at = excluded.updated_at",
        (KEY, json.dumps(max_minutes), utc_stamp(utc_now())),
    )
