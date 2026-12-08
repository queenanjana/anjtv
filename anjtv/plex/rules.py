"""Which Plex items a channel plays (REQ-005).

A channel's `plex.library` limits the items to that library. Within it, an item is included when
it matches any include rule: a collection, label, genre, the year range, an exact title, a title
pattern, a file under one of the channel's folders, or an anjtv category (REQ-028). A library with
no other rule includes all of it. `exclude_title_patterns`, `exclude_categories` (and the test-only
excluded titles) remove items again. Titles and patterns are case-insensitive and match the show
title for episodes, the title for movies.
"""

from __future__ import annotations

import fnmatch
from collections.abc import Iterable
from pathlib import Path
from typing import Protocol

from anjtv.channels.schema import Channel


class Item(Protocol):
    @property
    def library(self) -> str: ...
    @property
    def media_type(self) -> str: ...
    @property
    def title(self) -> str: ...
    @property
    def show_title(self) -> str | None: ...
    @property
    def year(self) -> int | None: ...
    @property
    def collections(self) -> tuple[str, ...]: ...
    @property
    def labels(self) -> tuple[str, ...]: ...
    @property
    def genres(self) -> tuple[str, ...]: ...


def display_title(item: Item) -> str:
    """The title rules match: the show's for an episode, the item's own for a movie."""
    return (
        (item.show_title or item.title) if item.media_type == "episode" else item.title
    )


def _lower(values: Iterable[str]) -> set[str]:
    return {v.lower() for v in values}


def _any_pattern(text: str, patterns: Iterable[str]) -> bool:
    lowered = text.lower()
    return any(fnmatch.fnmatchcase(lowered, p.lower()) for p in patterns)


def _in_folders(path: str | None, folders: tuple[str, ...]) -> bool:
    if not path:
        return False
    return any(Path(path).is_relative_to(Path(folder)) for folder in folders)


def has_plex_rules(channel: Channel) -> bool:
    """Whether the channel takes anything from Plex at all."""
    return (
        bool(channel.plex) or bool(channel.title_patterns) or bool(channel.categories)
    )


def _categories(item: Item) -> set[str]:
    # Items fresh from Plex carry no anjtv categories; stored ones do (media_items.load_all).
    return set(getattr(item, "categories", ()))


def _included(channel: Channel, item: Item, local_path: str | None) -> bool:
    plex = channel.plex
    collections = _lower(plex.get("collections", [])) | _lower(
        [plex["collection"]] if "collection" in plex else []
    )
    years = plex.get("years", [])
    rules = [
        bool(collections & _lower(item.collections)),
        bool(_lower(plex.get("labels", [])) & _lower(item.labels)),
        bool(_lower(plex.get("genres", [])) & _lower(item.genres)),
        bool(years) and item.year is not None and min(years) <= item.year <= max(years),
        display_title(item).lower() in _lower(plex.get("titles", [])),
        _any_pattern(display_title(item), channel.title_patterns),
        _in_folders(local_path, channel.folders),
        bool(set(channel.categories) & _categories(item)),
    ]
    if any(rules):
        return True
    only_library = "library" in plex and not (
        collections
        or years
        or channel.title_patterns
        or channel.categories
        or any(plex.get(key) for key in ("labels", "genres", "titles"))
    )
    return only_library


def matches(
    channel: Channel,
    item: Item,
    local_path: str | None = None,
    excluded_titles: Iterable[str] = (),
) -> bool:
    """Whether `item` (at `local_path` on this host, if known) belongs on `channel`."""
    if not has_plex_rules(channel):
        return False
    if (
        "library" in channel.plex
        and item.library.lower() != channel.plex["library"].lower()
    ):
        return False
    if not _included(channel, item, local_path):
        return False
    if _any_pattern(display_title(item), channel.exclude_title_patterns):
        return False
    if set(channel.exclude_categories) & _categories(item):
        return False
    excluded = _lower(excluded_titles)
    return not (
        item.title.lower() in excluded or display_title(item).lower() in excluded
    )
