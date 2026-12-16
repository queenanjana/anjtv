"""Search and filter stored media items for the console's Content page (REQ-029, REQ-028).

The household library is thousands of items, not millions, so filters run over the stored items
in Python; that lets the channel filter reuse the exact channel rules the build applies.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any

from anjtv.channels.schema import Channel
from anjtv.cues import store as cue_store
from anjtv.plex import media_items, rules

CUE_SOURCES = (*cue_store.SOURCES, cue_store.NOT_SCANNED)
SCAN_STATUSES = (cue_store.SCANNED, cue_store.NOT_SCANNED)


@dataclass(frozen=True)
class Filters:
    query: str | None = None  # in the title or show title
    show: str | None = None
    year: int | None = None
    collection: str | None = None
    genre: str | None = None
    category: str | None = None
    channel: Channel | None = None  # items the channel's rules select
    cue_sources: frozenset[str] = frozenset()  # any of CUE_SOURCES (REQ-038)
    scan_status: str | None = None  # one of SCAN_STATUSES (SPEC-003 revision 4)


def _has(values: tuple[str, ...], wanted: str) -> bool:
    return wanted.lower() in {v.lower() for v in values}


def _keep(item: media_items.MediaItem, f: Filters) -> bool:
    if (
        f.query
        and f.query.lower() not in f"{item.title}\n{item.show_title or ''}".lower()
    ):
        return False
    if f.show and (item.show_title or "").lower() != f.show.lower():
        return False
    if f.year is not None and item.year != f.year:
        return False
    if f.collection and not _has(item.collections, f.collection):
        return False
    if f.genre and not _has(item.genres, f.genre):
        return False
    if f.category and f.category not in item.categories:
        return False
    return f.channel is None or rules.matches(f.channel, item, item.local_path)


def as_dict(
    media_item_id: int, item: media_items.MediaItem, cue_source: str
) -> dict[str, Any]:
    scanned = cue_source != cue_store.NOT_SCANNED
    return {
        "media_item_id": media_item_id,
        **item.summary_dict(),
        "media_type": item.media_type,
        "library": item.library,
        "collections": list(item.collections),
        "genres": list(item.genres),
        "labels": list(item.labels),
        "categories": list(item.categories),
        "cue_source": cue_source,
        "scan_status": cue_store.SCANNED if scanned else cue_store.NOT_SCANNED,
    }


def _status_matches(cue_source: str, wanted: str | None) -> bool:
    if wanted is None:
        return True
    scanned = cue_source != cue_store.NOT_SCANNED
    return scanned == (wanted == cue_store.SCANNED)


def search(
    connection: sqlite3.Connection, filters: Filters, page: int, page_size: int
) -> dict[str, Any]:
    """One page (from 1) of matching items, in show, season, episode and title order."""
    ids = dict(
        connection.execute(
            "SELECT plex_rating_key, media_item_id FROM anjtv_media_items"
        )
    )
    cues = dict(
        connection.execute(
            "SELECT media_item_id, source FROM anjtv_cue_points"
            f" WHERE {cue_store.SCANNED_SQL}"
        )
    )

    def cue_source(item: media_items.MediaItem) -> str:
        return str(cues.get(ids[item.rating_key], cue_store.NOT_SCANNED))

    found = [
        i
        for i in media_items.load_all(connection)
        if _keep(i, filters)
        and (not filters.cue_sources or cue_source(i) in filters.cue_sources)
        and _status_matches(cue_source(i), filters.scan_status)
    ]
    start = (page - 1) * page_size
    return {
        "media_items": [
            as_dict(ids[i.rating_key], i, cue_source(i))
            for i in found[start : start + page_size]
        ],
        "page": page,
        "page_size": page_size,
        "total": len(found),
        "has_more": start + page_size < len(found),
    }
