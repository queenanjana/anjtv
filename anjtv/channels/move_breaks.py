"""Move breaks to cue points without a rebuild (REQ-031 revision 3, SPEC-003).

Like Refresh breaks (`break_refresh`), this edits FS42's stored plans (`liquid_blocks.plan_json`)
in one transaction and never runs FS42's builder, so which program airs and when stays the same.
For each block that hasn't started and plays one file in pieces with breaks between them, the
pieces are re-cut at the file's cue points. The breaks keep their clips and order; with fewer cue
points than breaks, neighbouring breaks are joined. The block plays the same clips for the same
total time, so nothing after it moves. Bumps before the first piece or after the last stay put.
"""

from __future__ import annotations

import datetime
import itertools
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from anjtv.cues import fs42_export

Entry = dict[str, Any]
# A cut this close to where it already is counts as unchanged (floating point in stored plans).
SAME_S = 0.01


def pick(cues_s: list[float], breaks: int, start: float, end: float) -> list[float]:
    """Break k of n goes at the unused cue point nearest k/(n+1) of the content (as at build)."""
    usable = [c for c in cues_s if start < c < end]
    if len(usable) <= breaks:
        return usable
    chosen: list[float] = []
    for k in range(1, breaks + 1):
        target = start + k * (end - start) / (breaks + 1)
        free = [c for c in usable if c not in chosen]
        chosen.append(min(free, key=lambda c: (abs(c - target), c)))
    return sorted(chosen)


def join(groups: list[list[Entry]], count: int) -> list[list[Entry]]:
    """Join neighbouring breaks so there are `count`, as evenly as possible, keeping order."""
    joined: list[list[Entry]] = [[] for _ in range(count)]
    for index, group in enumerate(groups):
        joined[index * count // len(groups)].extend(group)
    return joined


def _split(
    plan: list[Entry],
) -> tuple[list[Entry], list[Entry], list[list[Entry]], list[Entry]] | None:
    """(prefix, pieces, breaks between pieces, suffix), or None unless one file plays in pieces."""
    features = [i for i, e in enumerate(plan) if e.get("content_type") == "feature"]
    if len(features) < 2 or len({plan[i]["path"] for i in features}) != 1:
        return None
    breaks = [plan[a + 1 : b] for a, b in itertools.pairwise(features)]
    if any(not group for group in breaks):
        return None
    pieces = [plan[i] for i in features]
    return plan[: features[0]], pieces, breaks, plan[features[-1] + 1 :]


def recut(plan: list[Entry], cues_ms: list[int]) -> list[Entry] | None:
    """The plan cut at cue points, or None when there's nothing to change."""
    parts = _split(plan)
    if parts is None:
        return None
    prefix, pieces, breaks, suffix = parts
    start = float(pieces[0]["skip"])
    end = float(pieces[-1]["skip"]) + float(pieces[-1]["duration"])
    cuts = pick([t / 1000 for t in cues_ms], len(breaks), start, end)
    if not cuts:
        return None
    if len(cuts) < len(breaks):
        breaks = join(breaks, len(cuts))
    old_cuts = [float(p["skip"]) for p in pieces[1:]]
    if len(old_cuts) == len(cuts) and all(
        abs(a - b) < SAME_S for a, b in zip(old_cuts, cuts)
    ):
        return None
    bounds = [start, *cuts, end]
    template = {k: v for k, v in pieces[0].items() if k not in ("skip", "duration")}
    new = list(prefix)
    for index, (a, b) in enumerate(itertools.pairwise(bounds)):
        new.append({**template, "skip": a, "duration": b - a})
        if index < len(breaks):
            new.extend(breaks[index])
    return new + list(suffix)


def move_breaks(
    db_path: Path, cues: dict[str, list[int]], now: datetime.datetime
) -> dict[str, int]:
    """Re-cut every block that hasn't started; programs moved, by station name."""
    moved: dict[str, int] = {}
    with closing(sqlite3.connect(db_path)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")  # a build waits; nothing is half-done
        rows = connection.execute(
            "SELECT id, station, plan_json FROM liquid_blocks WHERE start_time > ?",
            (now.isoformat(" "),),  # FS42 stores str(datetime), local time
        ).fetchall()
        for row_id, station, plan_json in rows:
            moved.setdefault(station, 0)
            plan = json.loads(plan_json) if plan_json else []
            features = [e for e in plan if e.get("content_type") == "feature"]
            if not features:
                continue
            times = cues.get(os.path.realpath(features[0]["path"]))
            new = recut(plan, times) if times else None
            if new is None:
                continue
            connection.execute(
                "UPDATE liquid_blocks SET plan_json = ? WHERE id = ?",
                (json.dumps(new), row_id),
            )
            moved[station] += 1
    return moved


def run(db_path: Path, source_db: Path) -> dict[str, Any]:
    """`anjtv-build --move-breaks`: the run history's summary."""
    moved = move_breaks(db_path, fs42_export.load(source_db), datetime.datetime.now())
    return {"mode": "cues", "programs_moved": moved, "total": sum(moved.values())}
