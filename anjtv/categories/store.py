"""Content categories in `anjtv_categories` and their assignments (REQ-028).

Categories live only in anjtv's database; Plex is never changed. Channels select or exclude items
by category name (`categories`, `exclude_categories`), so deleting a category reports the
channels that name it.
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass

from anjtv.timeutil import utc_now, utc_stamp

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
NAME_RULE = (
    "1-64 lower-case letters, digits, '-' or '_', starting with a letter or digit"
)


class CategoryError(Exception):
    """A request the store refuses; `status` is the HTTP status the API answers with."""

    def __init__(self, status: int, message: str, field: str | None = None):
        super().__init__(message)
        self.status, self.field = status, field


@dataclass(frozen=True)
class Category:
    category_name: str
    media_item_count: int
    created_at: str


def list_all(connection: sqlite3.Connection) -> list[Category]:
    rows = connection.execute(
        "SELECT c.category_name, c.created_at, COUNT(i.media_item_id) AS media_item_count "
        "FROM anjtv_categories c "
        "LEFT JOIN anjtv_media_item_categories a ON a.category_name = c.category_name "
        "LEFT JOIN anjtv_media_items i ON i.plex_rating_key = a.plex_rating_key "
        "GROUP BY c.category_name ORDER BY c.category_name"
    ).fetchall()
    return [
        Category(r["category_name"], r["media_item_count"], r["created_at"])
        for r in rows
    ]


def create(connection: sqlite3.Connection, name: str) -> Category:
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise CategoryError(422, f"category_name must be {NAME_RULE}", "category_name")
    now = utc_stamp(utc_now())
    try:
        with connection:
            connection.execute(
                "INSERT INTO anjtv_categories (category_name, created_at) VALUES (?, ?)",
                (name, now),
            )
    except sqlite3.IntegrityError as exc:
        raise CategoryError(
            409, f"category {name} already exists", "category_name"
        ) from exc
    return Category(name, 0, now)


def channels_using(connection: sqlite3.Connection, name: str) -> list[int]:
    """Channels naming the category in `categories` or `exclude_categories` (stored definitions,
    so a line-up that no longer validates is still reported)."""
    using = []
    for number, definition in connection.execute(
        "SELECT channel_number, definition FROM anjtv_channels ORDER BY channel_number"
    ):
        channel = json.loads(definition)
        if name in channel.get("categories", []) or name in channel.get(
            "exclude_categories", []
        ):
            using.append(number)
    return using


def delete(connection: sqlite3.Connection, name: str) -> None:
    """Remove the category and its assignments; channels keep naming it (it then matches nothing)."""
    with connection:
        deleted = connection.execute(
            "DELETE FROM anjtv_categories WHERE category_name = ?", (name,)
        ).rowcount
    if not deleted:
        raise CategoryError(404, f"there is no category {name}")


def _require(connection: sqlite3.Connection, names: list[str], field: str) -> None:
    known = {
        r[0] for r in connection.execute("SELECT category_name FROM anjtv_categories")
    }
    unknown = sorted(set(names) - known)
    if unknown:
        raise CategoryError(422, f"unknown categories: {', '.join(unknown)}", field)


def assign(
    connection: sqlite3.Connection,
    media_item_ids: list[int],
    add: list[str],
    remove: list[str],
) -> int:
    """Add and remove categories on many items at once, all or nothing; returns the item count."""
    _require(connection, add, "add")
    _require(connection, remove, "remove")
    ids = sorted(set(media_item_ids))
    keys = (
        dict(
            connection.execute(
                f"SELECT media_item_id, plex_rating_key FROM anjtv_media_items "
                f"WHERE media_item_id IN ({', '.join('?' for _ in ids)})",
                ids,
            ).fetchall()
        )
        if ids
        else {}
    )
    missing = [i for i in ids if i not in keys]
    if missing:
        raise CategoryError(
            422,
            f"unknown media items: {', '.join(map(str, missing))}",
            "media_item_ids",
        )
    now = utc_stamp(utc_now())
    with connection:
        connection.executemany(
            "INSERT OR IGNORE INTO anjtv_media_item_categories (plex_rating_key, category_name, created_at) "
            "VALUES (?, ?, ?)",
            [(key, name, now) for key in keys.values() for name in add],
        )
        connection.executemany(
            "DELETE FROM anjtv_media_item_categories WHERE plex_rating_key = ? AND category_name = ?",
            [
                (key, name)
                for key in keys.values()
                for name in remove
                if name not in add
            ],
        )
    return len(ids)


def by_rating_key(connection: sqlite3.Connection) -> dict[str, tuple[str, ...]]:
    """Every assigned item's categories, sorted, keyed by Plex rating key."""
    found: dict[str, list[str]] = {}
    for key, name in connection.execute(
        "SELECT plex_rating_key, category_name FROM anjtv_media_item_categories ORDER BY category_name"
    ):
        found.setdefault(key, []).append(name)
    return {key: tuple(names) for key, names in found.items()}
