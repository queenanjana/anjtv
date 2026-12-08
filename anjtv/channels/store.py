"""The channel line-up in `anjtv_channels`: seed, import and export (REQ-002, REQ-025).

The database is the source of truth. `config/anjtv.toml` only seeds an empty database;
`--import` replaces the line-up (validated first, all or nothing) and `--export` writes it back
as TOML in the same format.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from anjtv.channels.schema import Channel, load_lineup, parse_lineup
from anjtv.timeutil import utc_now, utc_stamp

log = logging.getLogger(__name__)


def load_channels(
    connection: sqlite3.Connection, types: set[str] | None
) -> list[Channel]:
    """Read and re-validate the stored line-up (a commercial type folder may have gone)."""
    rows = connection.execute(
        "SELECT definition FROM anjtv_channels ORDER BY channel_number"
    ).fetchall()
    return parse_lineup({"channels": [json.loads(row[0]) for row in rows]}, types)


def has_channels(connection: sqlite3.Connection) -> bool:
    return (
        connection.execute("SELECT 1 FROM anjtv_channels LIMIT 1").fetchone()
        is not None
    )


def replace_lineup(connection: sqlite3.Connection, channels: Iterable[Channel]) -> None:
    """Replace every channel in one transaction, keeping created_at for numbers that stay, and
    updated_at for channels whose settings didn't change (so an export/import round-trips)."""
    now = utc_stamp(utc_now())
    with connection:
        before = {
            row[0]: row[1:]
            for row in connection.execute(
                "SELECT channel_number, definition, created_at, updated_at FROM anjtv_channels"
            )
        }
        connection.execute("DELETE FROM anjtv_channels")
        rows = []
        for c in channels:
            definition = json.dumps(c.to_dict(), sort_keys=True)
            old_definition, created, updated = before.get(c.number, (None, now, now))
            rows.append(
                (
                    c.number,
                    c.name,
                    definition,
                    created,
                    updated if old_definition == definition else now,
                )
            )
        connection.executemany(
            "INSERT INTO anjtv_channels (channel_number, name, definition, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?)",
            rows,
        )


def timestamps(connection: sqlite3.Connection) -> dict[int, tuple[str, str]]:
    """created_at and updated_at per channel number."""
    return {
        row[0]: (row[1], row[2])
        for row in connection.execute(
            "SELECT channel_number, created_at, updated_at FROM anjtv_channels"
        )
    }


def seed_if_empty(
    connection: sqlite3.Connection, config: Path, types: set[str] | None
) -> bool:
    """Seed an empty database from the TOML config; return True if it seeded."""
    if has_channels(connection):
        return False
    channels = load_lineup(config, types)
    replace_lineup(connection, channels)
    log.info("seeded %d channels from %s", len(channels), config)
    return True


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return json.dumps(
            value, ensure_ascii=False
        )  # a JSON string is a valid TOML basic string
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    if isinstance(value, dict):
        return (
            "{ "
            + ", ".join(f"{_toml_key(k)} = {_toml_value(v)}" for k, v in value.items())
            + " }"
        )
    raise TypeError(f"cannot write {type(value).__name__} as TOML")


def _toml_key(key: str) -> str:
    return (
        key
        if key.replace("_", "").replace("-", "").isalnum()
        and key.isascii()
        and not key[0].isdigit()
        else json.dumps(key)
    )


def to_toml(channels: Iterable[Channel]) -> str:
    """The line-up as `[[channels]]` tables, readable by load_lineup."""
    blocks = [
        "# anjtv channel line-up (anjtv-build --export). Import with: anjtv-build --import FILE"
    ]
    for channel in channels:
        lines = ["[[channels]]"] + [
            f"{_toml_key(k)} = {_toml_value(v)}" for k, v in channel.to_dict().items()
        ]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + "\n"
