"""English external subtitles from Plex (REQ-041).

Plex lists the subtitles it knows for a media item in its full metadata, as `Stream` entries with
`streamType` 3: ones inside the file have no `key`, while external ones (`.srt` files beside the
media that Plex indexed, and subtitles its agents downloaded) have a `key` Plex serves them at.
The sync keeps the English external ones in a text format the TV can show and records them in
`anjtv_subtitle_streams`; now-playing lists them per segment, and `GET /v1/subtitles/{id}`
fetches them from Plex.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from anjtv.timeutil import utc_now, utc_stamp

STREAM_TYPE_SUBTITLE = 3
ENGLISH_CODES = {"en", "eng"}
FORMATS = {
    "srt": "srt",
    "subrip": "srt",
    "vtt": "vtt",
    "webvtt": "vtt",
    "ass": "ass",
    "ssa": "ass",
}
CONTENT_TYPES = {"srt": "application/x-subrip", "vtt": "text/vtt", "ass": "text/x-ssa"}
URL_PREFIX = "/v1/subtitles/"


@dataclass(frozen=True)
class SubtitleStream:
    plex_stream_id: str
    format: str  # srt, vtt or ass
    language: str = "en"


def _is_english(stream: dict[str, Any]) -> bool:
    code = str(stream.get("languageCode") or "").lower()
    tag = str(stream.get("languageTag") or "").lower().split("-")[0]
    return code in ENGLISH_CODES or tag in ENGLISH_CODES


def english_streams(metadata: dict[str, Any]) -> tuple[SubtitleStream, ...]:
    """The English external text subtitles in one item's full Plex metadata, without repeats."""
    found: dict[str, SubtitleStream] = {}
    for media in metadata.get("Media", []):
        for part in media.get("Part", []):
            for stream in part.get("Stream", []):
                if stream.get("streamType") != STREAM_TYPE_SUBTITLE or not stream.get(
                    "key"
                ):
                    continue  # not a subtitle, or one inside the file (the TV reads those itself)
                fmt = FORMATS.get(str(stream.get("codec") or "").lower())
                if fmt is None or stream.get("id") is None or not _is_english(stream):
                    continue  # image formats, untagged and other languages aren't shown
                stream_id = str(stream["id"])
                found.setdefault(stream_id, SubtitleStream(stream_id, fmt))
    return tuple(found.values())


def replace_all(
    connection: sqlite3.Connection, streams: Mapping[str, tuple[SubtitleStream, ...]]
) -> None:
    """Make each stored media item's rows match `streams` (by rating key), in one transaction.

    Rows Plex still lists keep their `subtitle_id`, so URLs a TV already holds stay valid.
    """
    now = utc_stamp(utc_now())
    items = connection.execute(
        "SELECT media_item_id, plex_rating_key FROM anjtv_media_items"
    ).fetchall()
    rows = [
        (item_id, s.plex_stream_id, s.format, s.language, now)
        for item_id, rating_key in items
        for s in streams.get(rating_key, ())
    ]
    with connection:
        connection.execute(
            "CREATE TEMP TABLE IF NOT EXISTS keep_subtitles "
            "(media_item_id INTEGER, plex_stream_id TEXT, PRIMARY KEY (media_item_id, plex_stream_id))"
        )
        connection.execute("DELETE FROM keep_subtitles")
        connection.executemany(
            "INSERT OR IGNORE INTO keep_subtitles VALUES (?, ?)", [r[:2] for r in rows]
        )
        connection.execute(
            "DELETE FROM anjtv_subtitle_streams WHERE (media_item_id, plex_stream_id) "
            "NOT IN (SELECT media_item_id, plex_stream_id FROM keep_subtitles)"
        )
        connection.executemany(
            "INSERT INTO anjtv_subtitle_streams "
            "(media_item_id, plex_stream_id, format, language, updated_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT (media_item_id, plex_stream_id) DO UPDATE SET "
            "format = excluded.format, language = excluded.language, updated_at = excluded.updated_at",
            rows,
        )


def by_path_lookup(
    connection: sqlite3.Connection,
) -> Callable[[str], list[dict[str, str]]]:
    """A segment file's recorded subtitles as now-playing lists them, cached per request."""
    cache: dict[str, list[dict[str, str]]] = {}

    def lookup(path: str) -> list[dict[str, str]]:
        real = os.path.realpath(path)
        if real not in cache:
            rows = connection.execute(
                "SELECT s.subtitle_id, s.format, s.language FROM anjtv_subtitle_streams s "
                "JOIN anjtv_media_items m USING (media_item_id) WHERE m.local_path = ? "
                "ORDER BY s.subtitle_id",
                (real,),
            ).fetchall()
            cache[real] = [
                {"language": lang, "format": fmt, "url": f"{URL_PREFIX}{sid}"}
                for sid, fmt, lang in rows
            ]
        return cache[real]

    return lookup


def find(connection: sqlite3.Connection, subtitle_id: int) -> tuple[str, str] | None:
    """The Plex stream id and format of a recorded subtitle, or None."""
    row = connection.execute(
        "SELECT plex_stream_id, format FROM anjtv_subtitle_streams WHERE subtitle_id = ?",
        (subtitle_id,),
    ).fetchone()
    return (str(row[0]), str(row[1])) if row else None
