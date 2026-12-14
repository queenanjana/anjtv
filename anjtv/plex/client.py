"""Read-only Plex Media Server client over Plex's JSON API (REQ-005).

Only the calls the sync needs: libraries, their shows/episodes/movies, and full metadata for
tags (list responses cut genres short) and subtitle streams (list responses have none, REQ-041). Every response is checked against a schema before use,
the token goes in a header (never in a URL that could be logged), and every request has
connect and read timeouts.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import jsonschema
import requests

from anjtv.plex.subtitles import SubtitleStream, english_streams

TIMEOUT = (5, 30)  # connect, read (seconds)
PAGE_SIZE = 500
METADATA_BATCH = 100
LIBRARY_TYPES = {"show", "movie"}
TYPE_MOVIE, TYPE_SHOW, TYPE_EPISODE = 1, 2, 4

_TAGS = {
    "type": "array",
    "items": {
        "type": "object",
        "required": ["tag"],
        "properties": {"tag": {"type": "string"}},
    },
}
_METADATA = {
    "type": "object",
    "required": ["ratingKey", "title"],
    "properties": {
        "ratingKey": {"type": ["string", "integer"]},
        "title": {"type": "string"},
        "grandparentRatingKey": {"type": ["string", "integer"]},
        "grandparentTitle": {"type": "string"},
        "parentIndex": {"type": "integer"},
        "index": {"type": "integer"},
        "year": {"type": "integer"},
        "summary": {"type": "string"},
        "duration": {"type": "integer"},
        "Media": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "Part": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "file": {"type": "string"},
                                "Stream": {
                                    "type": "array",
                                    "items": {"type": "object"},
                                },
                            },
                        },
                    }
                },
            },
        },
        "Collection": _TAGS,
        "Label": _TAGS,
        "Genre": _TAGS,
    },
}
SCHEMA = {
    "type": "object",
    "required": ["MediaContainer"],
    "properties": {
        "MediaContainer": {
            "type": "object",
            "properties": {
                "totalSize": {"type": "integer"},
                "size": {"type": "integer"},
                "Directory": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["key", "title", "type"],
                        "properties": {
                            "key": {"type": "string"},
                            "title": {"type": "string"},
                            "type": {"type": "string"},
                        },
                    },
                },
                "Metadata": {"type": "array", "items": _METADATA},
            },
        }
    },
}


class PlexError(Exception):
    """Plex couldn't be reached or answered with something unexpected (never holds the token)."""


@dataclass(frozen=True)
class Library:
    key: str
    title: str
    type: str  # show or movie


@dataclass(frozen=True)
class PlexItem:
    """One playable episode or movie with the metadata channel rules and the catalogue need."""

    rating_key: str
    media_type: str  # episode or movie
    library: str
    title: str
    show_title: str | None
    season_number: int | None
    episode_number: int | None
    year: int | None
    summary: str
    duration_ms: int | None
    plex_path: str | None
    collections: tuple[str, ...] = ()
    labels: tuple[str, ...] = ()
    genres: tuple[str, ...] = ()
    subtitles: tuple[SubtitleStream, ...] = ()  # English external ones (REQ-041)


def _tags(metadata: dict[str, Any], name: str) -> tuple[str, ...]:
    return tuple(t["tag"] for t in metadata.get(name, []))


def _merged(sources: tuple[dict[str, Any], ...], name: str) -> tuple[str, ...]:
    """An episode's own tags plus its show's, in order, without repeats."""
    return tuple(
        dict.fromkeys(tag for source in sources for tag in _tags(source, name))
    )


def _plex_path(metadata: dict[str, Any]) -> str | None:
    for media in metadata.get("Media", []):
        for part in media.get("Part", []):
            if part.get("file"):
                return str(part["file"])
    return None


class PlexClient:
    def __init__(
        self,
        url: str,
        token: str,
        session: requests.Session | None = None,
        timeout: tuple[float, float] = TIMEOUT,
    ):
        self._url = url.rstrip("/")
        self._timeout = timeout
        self._session = session or requests.Session()
        self._session.headers.update(
            {
                "Accept": "application/json",
                "X-Plex-Token": token,
                "X-Plex-Product": "anjtv",
                "X-Plex-Client-Identifier": "anjtv",
            }
        )

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            response = self._session.get(
                self._url + path, params=params, timeout=self._timeout
            )
        except requests.RequestException as exc:
            raise PlexError(f"cannot reach Plex ({type(exc).__name__})") from None
        if response.status_code == 401:
            raise PlexError("Plex refused the token (401); check ANJTV_PLEX_TOKEN")
        if response.status_code != 200:
            raise PlexError(f"Plex answered {response.status_code} for {path}")
        try:
            body = response.json()
            jsonschema.validate(body, SCHEMA)
        except (ValueError, jsonschema.ValidationError) as exc:
            reason = (
                exc.message
                if isinstance(exc, jsonschema.ValidationError)
                else "not JSON"
            )
            raise PlexError(f"unexpected Plex response for {path}: {reason}") from None
        container: dict[str, Any] = body["MediaContainer"]
        return container

    def _paged(self, path: str, params: dict[str, Any]) -> Iterator[dict[str, Any]]:
        start = 0
        while True:
            page = self._get(
                path,
                {
                    **params,
                    "X-Plex-Container-Start": start,
                    "X-Plex-Container-Size": PAGE_SIZE,
                },
            )
            rows = page.get("Metadata", [])
            yield from rows
            start += len(rows)
            if not rows or start >= page.get("totalSize", start):
                return

    def _full(self, keys: list[str]) -> dict[str, dict[str, Any]]:
        """Full metadata (all tags) by rating key, fetched in batches."""
        found: dict[str, dict[str, Any]] = {}
        for i in range(0, len(keys), METADATA_BATCH):
            batch = ",".join(keys[i : i + METADATA_BATCH])
            for row in self._get(f"/library/metadata/{batch}").get("Metadata", []):
                found[str(row["ratingKey"])] = row
        return found

    def stream(self, stream_id: str) -> bytes:
        """One subtitle file Plex serves at `/library/streams/{id}` (REQ-041), as it stores it."""
        path = f"/library/streams/{stream_id}"
        try:
            response = self._session.get(
                self._url + path, headers={"Accept": "*/*"}, timeout=self._timeout
            )
        except requests.RequestException as exc:
            raise PlexError(f"cannot reach Plex ({type(exc).__name__})") from None
        if response.status_code != 200:
            raise PlexError(f"Plex answered {response.status_code} for {path}")
        return response.content

    def libraries(self) -> list[Library]:
        return [
            Library(d["key"], d["title"], d["type"])
            for d in self._get("/library/sections").get("Directory", [])
            if d["type"] in LIBRARY_TYPES
        ]

    def items(self, library: Library) -> list[PlexItem]:
        """Every episode (with its show's tags) or movie in `library`."""
        path = f"/library/sections/{library.key}/all"
        if library.type == "movie":
            movies = list(self._paged(path, {"type": TYPE_MOVIE}))
            full = self._full([str(m["ratingKey"]) for m in movies])
            return [
                self._item(library, "movie", full.get(str(m["ratingKey"]), m), None)
                for m in movies
            ]
        shows = self._full(
            [str(s["ratingKey"]) for s in self._paged(path, {"type": TYPE_SHOW})]
        )
        episodes = list(self._paged(path, {"type": TYPE_EPISODE}))
        # Only full metadata lists each file's subtitle streams (REQ-041).
        full_episodes = self._full([str(e["ratingKey"]) for e in episodes])
        return [
            self._item(
                library,
                "episode",
                full_episodes.get(str(e["ratingKey"]), e),
                shows.get(str(e.get("grandparentRatingKey"))),
            )
            for e in episodes
        ]

    @staticmethod
    def _item(
        library: Library,
        media_type: str,
        row: dict[str, Any],
        show: dict[str, Any] | None,
    ) -> PlexItem:
        sources = (row, show) if show is not None else (row,)
        year = (
            row.get("year") if row.get("year") is not None else (show or {}).get("year")
        )
        return PlexItem(
            rating_key=str(row["ratingKey"]),
            media_type=media_type,
            library=library.title,
            title=row["title"],
            show_title=row.get("grandparentTitle") if media_type == "episode" else None,
            season_number=row.get("parentIndex"),
            episode_number=row.get("index"),
            year=year,
            summary=row.get("summary", ""),
            duration_ms=row.get("duration"),
            plex_path=_plex_path(row),
            collections=_merged(sources, "Collection"),
            labels=_merged(sources, "Label"),
            genres=_merged(sources, "Genre"),
            subtitles=english_streams(row),
        )
