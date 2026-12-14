"""Keep scheduled blocks pointing at catalogue entries after a catalogue rebuild (REQ-013, REQ-008).

FS42's `ShowCatalog(rebuild_catalog=True)` deletes a station's `catalog_entries` and inserts them
again under new IDs. A kept schedule (the daily `--extend` run) still names the old IDs in each
block's `content_json`, so FS42 finds no content for it and the guide falls back to the block title
with no Plex metadata. Each block's plan still carries the real file paths, so a block whose
content IDs are gone is re-pointed to the entries that now hold its program files.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

PROGRAM = (
    "feature"  # FS42's plan content_type for program parts (not commercials or bumps)
)


def new_content(
    old: Any, plan: list[dict[str, Any]], ids_by_path: dict[str, int]
) -> Any:
    """The block's content IDs for the current catalogue, in the shape of `old`, or None when
    no program file in the plan is catalogued."""
    ids: list[int] = []
    for entry in plan:
        found = ids_by_path.get(str(entry.get("path", "")))
        is_program = entry.get("content_type", PROGRAM) == PROGRAM
        if is_program and found is not None and found not in ids:
            ids.append(found)
    if not ids:
        return None
    return ids if isinstance(old, list) else ids[0]


def repoint_content(db_path: Path | str, station: str) -> int:
    """Re-point the station's blocks whose content IDs are no longer catalogued; returns how many."""
    with closing(sqlite3.connect(db_path)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        entries = connection.execute(
            "SELECT id, path FROM catalog_entries WHERE station = ? ORDER BY id",
            (station,),
        ).fetchall()
        known = {row_id for row_id, _ in entries}
        ids_by_path: dict[str, int] = {}
        for row_id, path in entries:
            ids_by_path.setdefault(path, row_id)  # a file under several tags: the first
        blocks = connection.execute(
            "SELECT id, content_json, plan_json FROM liquid_blocks "
            "WHERE station = ? AND content_json IS NOT NULL",
            (station,),
        ).fetchall()
        changed = 0
        for block_id, content_json, plan_json in blocks:
            old = json.loads(content_json)
            old_ids = old if isinstance(old, list) else [old]
            if all(i in known for i in old_ids):
                continue
            new = new_content(old, json.loads(plan_json or "[]"), ids_by_path)
            if new is None:
                continue
            connection.execute(
                "UPDATE liquid_blocks SET content_json = ? WHERE id = ?",
                (json.dumps(new), block_id),
            )
            changed += 1
    return changed
