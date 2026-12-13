"""Refresh breaks (REQ-032, SPEC-004): re-point filler already in the schedule to the current clips.

Each scheduled entry keeps its `skip` and `duration`, so no program or break moves. FS42 keeps a
block's plan as JSON in `liquid_blocks.plan_json`, and anjtv already edits that table directly
(`fs42_runner._drop_orphan_schedules`). Loading and saving blocks through FS42 instead would
rewrite titles and drop entries whose catalogue rows are gone, so the plan JSON is edited in place,
in one transaction.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any

from anjtv.channels.catalog import (
    FILLER_SOURCE,
    FILLER_TAG,
    STATIC_FILLER,
    ensure_filler,
)

# Slot-leftover clips in runtime/ and what replaces each (anjtv/channels/stations.py).
RUNTIME_SWAPS = {
    "static.mp4": "commercial_placeholder.mp4",
    "static_long.mp4": "commercial_placeholder_long.mp4",
}


def replacement(path: str) -> str | None:
    """The current clip for a retired filler path, or None to keep the entry as it is.

    A channel's old `filler/static.mp4` becomes the placeholder beside it, and `runtime/` static
    becomes the runtime placeholder. Nothing changes until the new clip exists.
    """
    old = Path(path)
    if old.parent.name == FILLER_TAG and old.name == STATIC_FILLER.name:
        new = old.with_name(FILLER_SOURCE.name)
    elif old.parent.name == "runtime" and old.name in RUNTIME_SWAPS:
        new = old.with_name(RUNTIME_SWAPS[old.name])
    else:
        return None
    return str(new) if new.is_file() else None


def repoint(plan: list[dict[str, Any]], swap: Callable[[str], str | None]) -> int:
    """Re-point the plan's filler entries in place; only `path` changes. Returns how many."""
    changed = 0
    for entry in plan:
        new = swap(str(entry.get("path", "")))
        if new is not None and new != entry["path"]:
            entry["path"] = new
            changed += 1
    return changed


def refresh_breaks(db_path: Path) -> dict[str, int]:
    """Re-point every station's retired filler entries; entries changed, by station name."""
    cache: dict[str, str | None] = {}

    def swap(path: str) -> str | None:
        if path not in cache:
            cache[path] = replacement(path)
        return cache[path]

    counts: dict[str, int] = {}
    with closing(sqlite3.connect(db_path)) as connection, connection:
        # IMMEDIATE: a build writing schedules at the same time waits, and nothing is half-done.
        connection.execute("BEGIN IMMEDIATE")
        rows = connection.execute(
            "SELECT id, station, plan_json FROM liquid_blocks"
        ).fetchall()
        for row_id, station, plan_json in rows:
            plan = json.loads(plan_json) if plan_json else []
            changed = repoint(plan, swap)
            if changed:
                connection.execute(
                    "UPDATE liquid_blocks SET plan_json = ? WHERE id = ?",
                    (json.dumps(plan), row_id),
                )
            counts[station] = counts.get(station, 0) + changed
    return counts


def run(numbers: list[int], catalog_root: Path, db_path: Path) -> dict[str, Any]:
    """`anjtv-build --refresh-breaks`: link each channel's current filler, then re-point the
    schedule's old filler entries to it. The summary is what the run history records."""
    for number in numbers:
        ensure_filler(catalog_root, number)
    counts = refresh_breaks(db_path)
    return {
        "mode": "breaks",
        "entries_repointed": counts,
        "total": sum(counts.values()),
    }
