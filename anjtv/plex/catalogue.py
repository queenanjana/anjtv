"""Plex items as catalogue entries: a symlink per item plus a Kodi `.nfo` sidecar (REQ-005).

FS42 reads an episode's or movie's title, show, season/episode, year and plot from the `.nfo`
next to the file it plays, so Plex metadata reaches FS42 without changing FS42.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

from anjtv.channels.schema import Channel
from anjtv.plex import rules
from anjtv.plex.media_items import MediaItem

_UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


@dataclass(frozen=True)
class Entry:
    source: Path  # the media file on this host
    name: str  # link name in the channel's content folder
    nfo: str  # Kodi .nfo XML


def select(
    channel: Channel, items: Iterable[MediaItem], excluded_titles: Iterable[str] = ()
) -> list[MediaItem]:
    excluded = list(excluded_titles)
    return [i for i in items if rules.matches(channel, i, i.local_path, excluded)]


def link_name(item: MediaItem) -> str:
    """`Show - S01E02 - Title [key].ext` or `Title (1994) [key].ext`; the key keeps names unique."""
    if item.media_type == "episode":
        stem = f"{item.show_title or ''} - S{item.season_number or 0:02d}E{item.episode_number or 0:02d} - {item.title}"
    else:
        stem = f"{item.title} ({item.year})" if item.year else item.title
    stem = _UNSAFE.sub(" ", stem).strip(" .")[:150]
    return f"{stem} [{item.rating_key}]{Path(item.local_path).suffix.lower()}"


def nfo(item: MediaItem) -> str:
    root = ET.Element("episodedetails" if item.media_type == "episode" else "movie")
    fields = {"title": item.title, "plot": item.summary, "year": item.year}
    if item.media_type == "episode":
        fields.update(
            showtitle=item.show_title,
            season=item.season_number,
            episode=item.episode_number,
        )
    for name, value in fields.items():
        if value not in (None, ""):
            ET.SubElement(root, name).text = str(value)
    for genre in item.genres:
        ET.SubElement(root, "genre").text = genre
    return ET.tostring(root, encoding="unicode", xml_declaration=True) + "\n"


def entries(items: Iterable[MediaItem]) -> list[Entry]:
    return [Entry(Path(i.local_path), link_name(i), nfo(i)) for i in items]
