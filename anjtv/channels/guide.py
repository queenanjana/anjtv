"""Guide programs per channel for a time window, from FS42's schedule (REQ-013).

FS42 keeps one block per program slot; its plan holds the program parts plus the commercial
breaks and bumps between them, so a block already is a program with its breaks folded in. A
program that FS42 continues over several adjacent blocks (same file) is joined into one.

Metadata comes from Plex (`anjtv_media_items`, matched on the catalogued file's real path). Folder
files have no Plex record: their title is the file name, with season and episode read from an
`S01E02` marker when there is one.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import sqlite3
from collections.abc import Callable, Iterable
from typing import Any

from anjtv.timeutil import utc_stamp

MIN_HOURS, MAX_HOURS = 1, 24
EPISODE_MARK = re.compile(r"[Ss](\d{1,3})[ ._-]?[Ee](\d{1,4})")
FIELDS = ("title", "show_title", "season_number", "episode_number", "year", "summary")

Lookup = Callable[[str], dict[str, Any] | None]


def to_local(instant: dt.datetime) -> dt.datetime:
    """An aware instant as FS42's naive local time (UTC in the container)."""
    return instant.astimezone().replace(tzinfo=None)


def _stamp(naive_local: dt.datetime) -> str:
    return utc_stamp(naive_local.astimezone())


def _content_path(block: Any) -> str | None:
    content = block.content
    if isinstance(content, list):
        content = content[0] if content else None
    return getattr(content, "path", None)


def from_file_name(path: str | None, fallback_title: str) -> dict[str, Any]:
    """Metadata for a file with no Plex record."""
    meta = dict.fromkeys(FIELDS)
    meta["title"] = fallback_title
    if path:
        match = EPISODE_MARK.search(os.path.basename(path))
        if match:
            meta["season_number"], meta["episode_number"] = int(match[1]), int(match[2])
    return meta


def media_item_lookup(connection: sqlite3.Connection) -> Lookup:
    """Plex metadata by the catalogued file's real path, cached per request."""
    cache: dict[str, dict[str, Any] | None] = {}

    def lookup(path: str) -> dict[str, Any] | None:
        real = os.path.realpath(path)
        if real not in cache:
            row = connection.execute(
                "SELECT title, show_title, season_number, episode_number, year, summary "
                "FROM anjtv_media_items WHERE local_path = ?",
                (real,),
            ).fetchone()
            cache[real] = dict(zip(FIELDS, row)) if row else None
        return cache[real]

    return lookup


def _metadata(block: Any, lookup: Lookup) -> dict[str, Any]:
    path = _content_path(block)
    found = lookup(path) if path else None
    return dict(found) if found else from_file_name(path, block.title)


def programs(blocks: Iterable[Any], lookup: Lookup) -> list[dict[str, Any]]:
    """One guide entry per program, in order, with UTC start and end times."""
    joined: list[tuple[Any, dt.datetime, dt.datetime]] = []
    for block in blocks:
        last = joined[-1] if joined else None
        if (
            last
            and last[2] == block.start_time
            and _content_path(block)
            and _content_path(last[0]) == _content_path(block)
            and last[0].title == block.title
        ):
            joined[-1] = (last[0], last[1], block.end_time)
        else:
            joined.append((block, block.start_time, block.end_time))
    return [
        {
            **_metadata(block, lookup),
            "start_time": _stamp(start),
            "end_time": _stamp(end),
        }
        for block, start, end in joined
    ]


def load_blocks(network_name: str, start: dt.datetime, end: dt.datetime) -> list[Any]:
    """FS42 blocks overlapping the window between two aware instants."""
    from fs42.liquid_io import LiquidIO

    return LiquidIO().query_liquid_blocks(
        network_name,
        to_local(start).isoformat(sep=" "),
        to_local(end).isoformat(sep=" "),
    )
