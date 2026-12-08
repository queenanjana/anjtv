"""Edit the stored line-up one channel at a time, validated like `config/anjtv.toml` (REQ-002, REQ-029).

The admin API speaks `channel_number`; the line-up's own field is `number`. Every change re-validates
the whole line-up (so a duplicate number is caught) and is written in one transaction. Changes take
effect on the next rebuild.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import fields
from typing import Any

from anjtv.channels import store
from anjtv.channels.schema import Channel, parse_lineup

EDITABLE = tuple(f.name for f in fields(Channel))  # number, name, enabled, ...


class NotFound(Exception):
    pass


def from_api(body: dict[str, Any]) -> dict[str, Any]:
    """API body to line-up fields (the API refuses a bare `number` before this)."""
    raw = dict(body)
    if "channel_number" in raw:
        raw["number"] = raw.pop("channel_number")
    return raw


def to_api(channel: Channel) -> dict[str, Any]:
    """Every field, defaults included, so clients always see the full shape."""
    out: dict[str, Any] = {"channel_number": channel.number}
    for name in EDITABLE[1:]:
        value = getattr(channel, name)
        if name == "availability":
            value = [{"start": w.start, "end": w.end} for w in value]
        elif isinstance(value, tuple):
            value = list(value)
        elif hasattr(value, "items"):
            value = dict(value)
        out[name] = value
    return out


def api_field(name: str | None) -> str | None:
    return "channel_number" if name == "number" else name


def _raw_lineup(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    return [
        json.loads(row[0])
        for row in connection.execute(
            "SELECT definition FROM anjtv_channels ORDER BY channel_number"
        )
    ]


def types_for_reading(
    connection: sqlite3.Connection, types: set[str] | None
) -> set[str]:
    """Commercial types to accept when only reading: also those stored channels name, so a missing
    folder doesn't hide the line-up from the console (a save still checks it)."""
    named = set()
    for raw in _raw_lineup(connection):
        commercials = raw.get("commercials")
        if isinstance(commercials, (list, dict)):
            named |= set(commercials)
    return (types or set()) | named


def _save(
    connection: sqlite3.Connection, raw: list[dict[str, Any]], types: set[str] | None
) -> list[Channel]:
    channels = parse_lineup({"channels": raw}, types)
    store.replace_lineup(connection, channels)
    return channels


def add(
    connection: sqlite3.Connection, body: dict[str, Any], types: set[str] | None
) -> Channel:
    raw = from_api(body)
    channels = _save(connection, _raw_lineup(connection) + [raw], types)
    return next(c for c in channels if c.number == raw["number"])


def update(
    connection: sqlite3.Connection,
    number: int,
    changes: dict[str, Any],
    types: set[str] | None,
) -> Channel:
    """Apply a partial update; a field set to null goes back to its default. May renumber."""
    lineup = _raw_lineup(connection)
    current = next((c for c in lineup if c.get("number") == number), None)
    if current is None:
        raise NotFound(number)
    merged = dict(current)
    for key, value in from_api(changes).items():
        if value is None and key not in ("number", "name"):
            merged.pop(key, None)
        else:
            merged[key] = value
    others = [c for c in lineup if c is not current]
    channels = _save(connection, others + [merged], types)
    return next(c for c in channels if c.number == merged["number"])


def delete(connection: sqlite3.Connection, number: int) -> None:
    with connection:
        if not connection.execute(
            "DELETE FROM anjtv_channels WHERE channel_number = ?", (number,)
        ).rowcount:
            raise NotFound(number)
