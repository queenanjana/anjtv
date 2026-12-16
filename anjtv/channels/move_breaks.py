"""Move breaks to cue points without a rebuild (REQ-031 revisions 3 and 4, SPEC-003).

Like Refresh breaks (`break_refresh`), this edits FS42's stored plans (`liquid_blocks.plan_json`)
in one transaction and never runs FS42's builder, so which program airs and when stays the same.
For each block that hasn't started and plays one file (in one piece or several):
1. its break clips, every entry after the first piece that isn't the file, form one list in order;
   bumps before the first piece stay where they are;
2. the cut points come from the file's cue points: break k of n at the unused cue point nearest
   k/(n+1) of the file, n being the number of breaks FS42 would make; no cue points, no cuts;
3. the file is re-cut at those points and the clips are dealt out in order, each break taking clips
   while that brings it nearer its target length (the spare time shared out as FS42 does), and the
   break after the file takes the rest.
The block plays the same clips for the same total time, so nothing after it moves.

The move runs by itself after every build or extend, and for one item after a scan, a rescan or a
saved override (`move_upcoming`); the console's Move breaks runs it for everything (`run`).
"""

from __future__ import annotations

import datetime
import itertools
import json
import logging
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from anjtv.cues import fs42_export

log = logging.getLogger(__name__)

Entry = dict[str, Any]
# A cut this close to where it already is counts as unchanged (floating point in stored plans).
SAME_S = 0.01
# FS42's `break_duration` (station_io default; anjtv sets no other): one break per 120 s of spare
# time, at least one, when the file has cue points.
BREAK_S = 120.0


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


def deal(clips: list[Entry], targets: list[float]) -> list[list[Entry]]:
    """One break per target, then the rest. Each break takes at least one clip, then each next
    clip while that brings it nearer its target; with no clips left, later breaks are empty."""
    groups: list[list[Entry]] = []
    index = 0
    for target in targets:
        group: list[Entry] = []
        total = 0.0
        while index < len(clips):
            length = float(clips[index]["duration"])
            if group and abs(total + length - target) >= abs(total - target) - SAME_S:
                break
            group.append(clips[index])
            total += length
            index += 1
        groups.append(group)
    groups.append(clips[index:])
    return groups


def _layout(plan: list[Entry]) -> tuple[list[Entry], list[Entry], list[Entry]] | None:
    """(bumps before the file, its pieces, every clip after the first piece), or None unless the
    block plays one file and has clips to place."""
    features = [i for i, e in enumerate(plan) if e.get("content_type") == "feature"]
    if not features or len({plan[i]["path"] for i in features}) != 1:
        return None
    clips = [e for e in plan[features[0] :] if e.get("content_type") != "feature"]
    if not clips:
        return None
    return plan[: features[0]], [plan[i] for i in features], clips


def even_cuts(
    cues_s: list[float], start: float, end: float, spare: float
) -> tuple[list[float], list[float]]:
    """(cut points, each break's target length) for the `even` pattern."""
    cuts = pick(cues_s, max(1, int(spare / BREAK_S)), start, end)
    return cuts, [spare / len(cuts)] * len(cuts) if cuts else []


def _same(old: list[Entry], new: list[Entry]) -> bool:
    if len(old) != len(new):
        return False
    for a, b in zip(old, new):
        if a.get("path") != b.get("path") or a.get("content_type") != b.get(
            "content_type"
        ):
            return False
        if abs(float(a["skip"]) - float(b["skip"])) >= SAME_S:
            return False
    return True


def recut(plan: list[Entry], cues_ms: list[int]) -> list[Entry] | None:
    """The plan cut at cue points (or with every break after the file when there are none), or
    None when there's nothing to change."""
    parts = _layout(plan)
    if parts is None:
        return None
    prefix, pieces, clips = parts
    start = float(pieces[0]["skip"])
    end = float(pieces[-1]["skip"]) + float(pieces[-1]["duration"])
    spare = sum(float(c["duration"]) for c in clips)
    cuts, targets = even_cuts([t / 1000 for t in cues_ms], start, end, spare)
    groups = deal(clips, targets)
    while (
        len(groups) > 1 and not groups[-2]
    ):  # clips ran out: drop the empty breaks' cuts
        groups.pop(-2)
        cuts.pop()
    bounds = [start, *cuts, end]
    template = {k: v for k, v in pieces[0].items() if k not in ("skip", "duration")}
    new = list(prefix)
    for (a, b), group in zip(itertools.pairwise(bounds), groups):
        new.append({**template, "skip": a, "duration": b - a})
        new.extend(group)
    return None if _same(plan, new) else new


def move_breaks(
    db_path: Path,
    cues: dict[str, list[int]],
    now: datetime.datetime,
    paths: set[str] | None = None,
) -> dict[str, int]:
    """Re-cut every block that hasn't started (only those playing `paths`, real file paths, when
    given); programs moved, by station name."""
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
            real = os.path.realpath(features[0]["path"])
            if paths is not None and real not in paths:
                continue
            new = recut(plan, cues.get(real, []))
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


def move_upcoming(
    db_path: Path, media_paths: list[str] | None = None
) -> dict[str, int]:
    """The automatic move (REQ-031 criterion 11): every program not yet started, or only those
    playing `media_paths`. A database with no schedule yet, or one another writer holds past the
    wait, is logged and left; the next build's move catches up."""
    paths = None if media_paths is None else {os.path.realpath(p) for p in media_paths}
    try:
        moved = move_breaks(
            db_path, fs42_export.load(db_path), datetime.datetime.now(), paths
        )
    except sqlite3.OperationalError as exc:
        log.warning("breaks not moved: %s", exc)
        return {}
    if sum(moved.values()):
        log.info("moved breaks in %d programs", sum(moved.values()))
    return moved
