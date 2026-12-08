"""Commercials by folder (REQ-009, REQ-010, REQ-011).

Each subfolder of `ANJTV_COMMERCIALS_DIR` is a commercial type. A channel's breaks come from
`chNNN/commercials/`, a folder of symlinks built from the types it lists. FS42 plays the
least-played file first, so a type with weight 3 gets three times as many links as a type with
weight 1, and airs three times as often, however many files each type has.
"""

from __future__ import annotations

import logging
import math
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from anjtv.channels.catalog import channel_dir, find_videos
from anjtv.channels.schema import Channel

COMMERCIALS_TAG = "commercials"
SEPARATOR = "--"  # link names are <type>--<file index>-<n>--<file name>, so a play maps back to its type

log = logging.getLogger(__name__)


@dataclass
class ChannelCommercials:
    folder: Path
    weights: dict[str, int] = field(default_factory=dict)  # types the channel uses
    link_count: int = 0
    warning: str | None = None


def library(commercials_dir: str | None) -> dict[str, list[Path]]:
    """Video files of each type folder; empty if `ANJTV_COMMERCIALS_DIR` is unset or missing."""
    if not commercials_dir or not Path(commercials_dir).is_dir():
        return {}
    return {
        p.name: find_videos(p)
        for p in sorted(Path(commercials_dir).iterdir())
        if p.is_dir() and not p.name.startswith(".")
    }


def weights(channel: Channel, types: dict[str, list[Path]]) -> dict[str, int]:
    """Type → weight for the channel: `true` means every type equally, a list equal weights."""
    setting = channel.commercials
    if setting is False:
        return {}
    if setting is True:
        return {name: 1 for name in types}
    if isinstance(setting, tuple):
        return {name: 1 for name in setting}
    return dict(setting)


def link_counts(
    weighted: dict[str, int], types: dict[str, list[Path]]
) -> dict[str, list[int]]:
    """Links per file for each type. Every type gets `weight × largest file count` links in all,
    spread over its files, so its share of links (and of plays) is exactly its share of weight."""
    stocked = {name: w for name, w in weighted.items() if types.get(name)}
    if not stocked:
        return {}
    common = math.gcd(*stocked.values())  # 6:2 needs no more links than 3:1
    per_share = max(len(types[name]) for name in stocked)
    counts = {}
    for name, weight in stocked.items():
        files, total = len(types[name]), weight // common * per_share
        counts[name] = [
            total // files + (1 if i < total % files else 0) for i in range(files)
        ]
    return counts


def type_of(path: str) -> str | None:
    """The commercial type a scheduled file belongs to, from its link name."""
    name = Path(path).name
    return name.split(SEPARATOR, 1)[0] if SEPARATOR in name else None


def build_channel_commercials(
    channel: Channel, catalog_root: Path, types: dict[str, list[Path]]
) -> ChannelCommercials:
    """Rebuild `chNNN/commercials/`; with no files to use, the folder is empty and breaks use filler."""
    folder = channel_dir(catalog_root, channel.number) / COMMERCIALS_TAG
    result = ChannelCommercials(folder, weights(channel, types))
    staging = folder.with_name(f".{COMMERCIALS_TAG}.new")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    for name, counts in link_counts(result.weights, types).items():
        for index, (path, count) in enumerate(zip(types[name], counts)):
            for n in range(
                count
            ):  # the file's index keeps same-named files in subfolders apart
                link = staging / f"{name}{SEPARATOR}{index}-{n}{SEPARATOR}{path.name}"
                link.symlink_to(path.resolve())
                result.link_count += 1
    shutil.rmtree(folder, ignore_errors=True)
    staging.rename(folder)
    if channel.commercials is not False and not result.link_count:
        listed = ", ".join(sorted(result.weights)) or "no types"
        result.warning = (
            f"channel {channel.number} ({channel.name}): no commercial files "
            f"({listed}); breaks use filler"
        )
        log.warning(result.warning)
    return result
