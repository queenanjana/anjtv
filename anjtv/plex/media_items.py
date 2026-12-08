"""Plex items in `anjtv_media_items` (REQ-005, REQ-025).

The sync replaces the whole set each run: new items are added, changed ones updated and items
gone from Plex (or no longer playable here) dropped. `anjtv-build` reads them back to apply each
channel's rules without calling Plex.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from anjtv.timeutil import utc_now, utc_stamp

COLUMNS = (
    "plex_rating_key",
    "title",
    "show_title",
    "season_number",
    "episode_number",
    "year",
    "summary",
    "duration_ms",
    "local_path",
    "media_type",
    "library",
    "tags",
)


@dataclass(frozen=True)
class MediaItem:
    rating_key: str
    media_type: str
    library: str
    title: str
    show_title: str | None
    season_number: int | None
    episode_number: int | None
    year: int | None
    summary: str
    duration_ms: int | None
    local_path: str
    collections: tuple[str, ...] = ()
    labels: tuple[str, ...] = ()
    genres: tuple[str, ...] = ()
    categories: tuple[
        str, ...
    ] = ()  # anjtv categories (REQ-028), read with the item, never synced

    def summary_dict(self) -> dict[str, Any]:
        """The fields `anjtv-sync --json` reports per item."""
        return {
            "plex_rating_key": self.rating_key,
            "title": self.title,
            "show_title": self.show_title,
            "season_number": self.season_number,
            "episode_number": self.episode_number,
            "year": self.year,
            "summary": self.summary,
            "duration_ms": self.duration_ms,
            "local_path": self.local_path,
        }


def _row(item: MediaItem) -> tuple[Any, ...]:
    tags = json.dumps(
        {
            "collections": list(item.collections),
            "labels": list(item.labels),
            "genres": list(item.genres),
        }
    )
    return (
        item.rating_key,
        item.title,
        item.show_title,
        item.season_number,
        item.episode_number,
        item.year,
        item.summary,
        item.duration_ms,
        item.local_path,
        item.media_type,
        item.library,
        tags,
    )


def _item(row: sqlite3.Row, categories: dict[str, tuple[str, ...]]) -> MediaItem:
    tags = json.loads(row["tags"] or "{}")
    return MediaItem(
        rating_key=row["plex_rating_key"],
        media_type=row["media_type"],
        library=row["library"],
        title=row["title"],
        show_title=row["show_title"],
        season_number=row["season_number"],
        episode_number=row["episode_number"],
        year=row["year"],
        summary=row["summary"] or "",
        duration_ms=row["duration_ms"],
        local_path=row["local_path"],
        collections=tuple(tags.get("collections", ())),
        labels=tuple(tags.get("labels", ())),
        genres=tuple(tags.get("genres", ())),
        categories=categories.get(row["plex_rating_key"], ()),
    )


def load_all(connection: sqlite3.Connection) -> list[MediaItem]:
    """Every stored item with its anjtv categories."""
    from anjtv.categories import store as categories

    assigned = categories.by_rating_key(connection)
    rows = connection.execute(
        f"SELECT {', '.join(COLUMNS)} FROM anjtv_media_items "
        "ORDER BY show_title, season_number, episode_number, title"
    ).fetchall()
    return [_item(row, assigned) for row in rows]


def replace_all(connection: sqlite3.Connection, items: Iterable[MediaItem]) -> None:
    """Make the table hold exactly `items` (by rating key), in one transaction."""
    items = list(items)
    now = utc_stamp(utc_now())
    placeholders = ", ".join("?" for _ in COLUMNS)
    updates = ", ".join(f"{c} = excluded.{c}" for c in COLUMNS[1:])
    with connection:
        connection.execute(
            "CREATE TEMP TABLE IF NOT EXISTS keep (plex_rating_key TEXT PRIMARY KEY)"
        )
        connection.execute("DELETE FROM keep")
        connection.executemany(
            "INSERT OR IGNORE INTO keep VALUES (?)", [(i.rating_key,) for i in items]
        )
        connection.execute(
            "DELETE FROM anjtv_media_items WHERE plex_rating_key NOT IN (SELECT plex_rating_key FROM keep)"
        )
        connection.executemany(
            f"INSERT INTO anjtv_media_items ({', '.join(COLUMNS)}, updated_at) VALUES ({placeholders}, ?) "
            f"ON CONFLICT (plex_rating_key) DO UPDATE SET {updates}, updated_at = excluded.updated_at",
            [(*_row(item), now) for item in items],
        )
