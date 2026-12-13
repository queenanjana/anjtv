"""Per-channel catalogue folders of symlinks, from folder rules (REQ-002, REQ-026).

FS42 schedules a channel from its `content_dir`. anjtv builds that folder as
`<catalog root>/chNNN/content/` holding symlinks to the media the channel's rules select, so
FS42's scheduler runs unchanged and the media folders stay read-only.
"""

from __future__ import annotations

import fnmatch
import hashlib
import logging
import os
import shutil
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from anjtv.channels.schema import Channel
from fs42.media_processor import MediaProcessor

CONTENT_TAG = "content"
FILLER_TAG = "filler"
# Until commercials arrive, breaks show a "commercial placeholder" card (REQ-011), made from
# docs/commercial_placeholder.mp4 by install.sh; FS42's static clip only on hosts without it.
FILLER_SOURCE = Path("runtime/commercial_placeholder.mp4")
STATIC_FILLER = Path("runtime/static.mp4")
VIDEO_SUFFIXES = {f".{ext}" for ext in MediaProcessor.VIDEO_FORMATS}

log = logging.getLogger(__name__)


class Entry(Protocol):
    """A catalogue entry from another source (Plex items, REQ-005): file, link name, `.nfo` text."""

    @property
    def source(self) -> Path: ...
    @property
    def name(self) -> str: ...
    @property
    def nfo(self) -> str: ...


@dataclass
class CatalogResult:
    channel_number: int
    content_dir: Path
    file_count: int = 0
    problems: list[str] = field(default_factory=list)


def media_dirs(value: str | None) -> list[Path]:
    """`ANJTV_MEDIA_DIRS`: colon-separated folders anjtv may read."""
    return [Path(p) for p in (value or "").split(":") if p.strip()]


def channel_dir(catalog_root: Path, number: int) -> Path:
    return catalog_root / f"ch{number:03d}"


def _inside(path: Path, roots: list[Path]) -> bool:
    resolved = path.resolve()
    return any(
        resolved == r.resolve() or resolved.is_relative_to(r.resolve()) for r in roots
    )


def _matches(name: str, include: tuple[str, ...], exclude: tuple[str, ...]) -> bool:
    lowered = name.lower()
    if include and not any(fnmatch.fnmatch(lowered, p.lower()) for p in include):
        return False
    return not any(fnmatch.fnmatch(lowered, p.lower()) for p in exclude)


def find_videos(folder: Path) -> list[Path]:
    found = []
    for root, dirs, files in os.walk(folder, followlinks=True):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        found += [
            Path(root) / f
            for f in sorted(files)
            if Path(f).suffix.lower() in VIDEO_SUFFIXES and not f.startswith(".")
        ]
    return found


def select_files(
    channel: Channel, allowed: list[Path], result: CatalogResult
) -> list[Path]:
    """Files under the channel's folders that match its title patterns; problems are recorded."""
    selected: list[Path] = []
    for raw in channel.folders:
        folder = Path(raw)
        if not _inside(folder, allowed):
            result.problems.append(f"folder {folder} is outside ANJTV_MEDIA_DIRS")
        elif not folder.is_dir() or not os.access(folder, os.R_OK | os.X_OK):
            result.problems.append(f"media folder {folder} is missing or not readable")
        else:
            selected += [
                f
                for f in find_videos(folder)
                if _matches(
                    f.stem, channel.title_patterns, channel.exclude_title_patterns
                )
            ]
    return selected


def _link_name(path: Path, used: set[str]) -> str:
    name = path.name
    if name in used:
        digest = hashlib.sha1(str(path).encode()).hexdigest()[:8]
        name = f"{path.stem}-{digest}{path.suffix}"
    used.add(name)
    return name


def _readable(path: Path) -> bool:
    return path.is_file() and os.access(path, os.R_OK)


def build_channel_catalog(
    channel: Channel,
    catalog_root: Path,
    allowed: list[Path],
    extra: Iterable[Entry] = (),
) -> CatalogResult:
    """Rebuild `chNNN/content/` for one channel from its folders plus `extra` entries (with
    `.nfo` sidecars); a folder file that is also an extra entry is linked once, as the entry."""
    base = channel_dir(catalog_root, channel.number)
    result = CatalogResult(channel.number, base)
    files = select_files(channel, allowed, result)
    for problem in result.problems:
        log.error("channel %d (%s): %s", channel.number, channel.name, problem)
    content = base / CONTENT_TAG
    staging = base / f".{CONTENT_TAG}.new"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    used: set[str] = set()
    extra = [e for e in extra if _inside(e.source, allowed) and _readable(e.source)]
    for entry in extra:
        used.add(entry.name)
        (staging / entry.name).symlink_to(entry.source.resolve())
        (staging / entry.name).with_suffix(".nfo").write_text(
            entry.nfo, encoding="utf-8"
        )
    linked = {e.source.resolve() for e in extra}
    files = [f for f in files if f.resolve() not in linked]
    for path in files:
        (staging / _link_name(path, used)).symlink_to(path.resolve())
    shutil.rmtree(content, ignore_errors=True)
    staging.rename(content)
    result.file_count = len(files) + len(extra)
    return result


def ensure_filler(catalog_root: Path, number: int, source: Path | None = None) -> Path:
    """`chNNN/filler/` holding only the filler clip FS42 uses as bumps to fill each slot."""
    filler = channel_dir(catalog_root, number) / FILLER_TAG
    filler.mkdir(parents=True, exist_ok=True)
    if source is None:
        source = FILLER_SOURCE if FILLER_SOURCE.is_file() else STATIC_FILLER
    # FS42 picks bumps at random from the folder, so an older filler left beside it would keep playing.
    for old in filler.iterdir():
        if old.is_symlink() or old.is_file():
            old.unlink()
    (filler / source.name).symlink_to(source.resolve())
    return filler


def remove_stale(catalog_root: Path, keep: set[int]) -> None:
    """Remove catalogue folders of channels no longer in the line-up."""
    if not catalog_root.is_dir():
        return
    for entry in catalog_root.iterdir():
        if (
            entry.is_dir()
            and entry.name.startswith("ch")
            and entry.name[2:].isdigit()
            and int(entry.name[2:]) not in keep
        ):
            shutil.rmtree(entry)
