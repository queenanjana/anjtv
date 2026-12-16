"""One media item's cue points in the admin API (REQ-039, SPEC-003).

- `GET /v1/admin/media-items/{media_item_id}/cue-points`: scan status, times, source, admin
  override, scan time, whether the file changed since (its size or modified time differs), and the
  fades and chapter markers the scan found. An item not scanned (no row, or a row from before
  SPEC-003 revision 4) has no times at all.
- `PUT …/cue-points` with `cue_times_ms`: save the times as an admin override (source `manual`).
  They must be whole milliseconds, strictly increasing and inside the file (0 < t < duration).
- `POST …/cue-scans`: clear the override and scan the file now; 409 while another scan runs.
After a save or a scan, the item's programs that haven't started move their breaks (REQ-031).
"""

from __future__ import annotations

import itertools
import sqlite3
from typing import Any

from fastapi import APIRouter, Body, Depends

from anjtv import db
from anjtv.api.auth import require_admin_key
from anjtv.api.problems import ProblemError
from anjtv.channels import move_breaks
from anjtv.cues import detect, scan, store

router = APIRouter(prefix="/v1/admin", dependencies=[Depends(require_admin_key)])

ITEM_COLUMNS = "media_item_id, title, show_title, season_number, episode_number, year, duration_ms, local_path"


def _item(connection: sqlite3.Connection, media_item_id: int) -> sqlite3.Row:
    row: sqlite3.Row | None = connection.execute(
        f"SELECT {ITEM_COLUMNS} FROM anjtv_media_items WHERE media_item_id = ?",
        (media_item_id,),
    ).fetchone()
    if row is None:
        raise ProblemError(
            404, "Unknown media item", f"there is no media item {media_item_id}"
        )
    return row


def _stamp(path: str) -> store.FileStamp:
    try:
        return store.FileStamp.of(path)
    except OSError:  # a missing file counts as changed
        return store.FileStamp(-1, "")


def _view(connection: sqlite3.Connection, item: sqlite3.Row) -> dict[str, Any]:
    found = store.get(connection, item["media_item_id"])
    saved = found if found is not None and found.scanned else None
    return {
        "media_item_id": item["media_item_id"],
        "title": item["title"],
        "show_title": item["show_title"],
        "season_number": item["season_number"],
        "episode_number": item["episode_number"],
        "year": item["year"],
        "duration_ms": item["duration_ms"],
        "scan_status": store.SCANNED if saved else store.NOT_SCANNED,
        "source": saved.source if saved else store.NOT_SCANNED,
        "cue_times_ms": list(saved.cue_times_ms) if saved else [],
        "fade_times_ms": list(saved.fade_times_ms or ()) if saved else [],
        "chapter_times_ms": list(saved.chapter_times_ms or ()) if saved else [],
        "admin_override": bool(saved and saved.admin_override),
        "scanned_at": saved.scanned_at if saved else None,
        "file_changed": bool(saved and saved.stamp != _stamp(item["local_path"])),
    }


def _duration_ms(item: sqlite3.Row) -> int:
    if item["duration_ms"]:
        return int(item["duration_ms"])
    try:
        return int(detect.probe(item["local_path"]).duration_s * 1000)
    except (OSError, detect.DetectError) as exc:
        raise ProblemError(
            409,
            "File unreadable",
            "the file's length is unknown, so cue times can't be checked",
        ) from exc


def _invalid(detail: str) -> ProblemError:
    return ProblemError(422, "Invalid cue times", detail)


def validate(times: Any, duration_ms: int) -> list[int]:
    """Whole milliseconds, strictly increasing, each inside the file."""
    if not isinstance(times, list) or not all(
        isinstance(t, int) and not isinstance(t, bool) for t in times
    ):
        raise _invalid("cue_times_ms must be a list of whole milliseconds")
    if any(b <= a for a, b in itertools.pairwise(times)):
        raise _invalid("cue times must be strictly increasing")
    if any(not 0 < t < duration_ms for t in times):
        raise _invalid(
            f"cue times must be greater than 0 and less than the file's {duration_ms} ms"
        )
    return times


@router.get("/media-items/{media_item_id}/cue-points")
def get_cue_points(media_item_id: int) -> dict[str, Any]:
    with db.connect() as connection:
        return _view(connection, _item(connection, media_item_id))


@router.put("/media-items/{media_item_id}/cue-points")
def put_cue_points(
    media_item_id: int, body: dict[str, Any] = Body(...)
) -> dict[str, Any]:
    with db.connect() as connection:
        item = _item(connection, media_item_id)
    times = validate(body.get("cue_times_ms"), _duration_ms(item))
    stamp = _stamp(item["local_path"])
    with db.transaction() as connection:
        store.save_override(connection, media_item_id, times, stamp)
    move_breaks.move_upcoming(db.db_path(), [item["local_path"]])  # REQ-031
    with db.connect() as connection:
        return _view(connection, item)


@router.post("/media-items/{media_item_id}/cue-scans")
def rescan(media_item_id: int) -> dict[str, Any]:
    with db.connect() as connection:
        item = _item(connection, media_item_id)
    with scan.scan_lock(wait=False) as held:
        if not held:
            raise ProblemError(
                409, "Scan running", "a cue-point scan is running; try again later"
            )
        try:
            stamp = store.FileStamp.of(item["local_path"])
            result = detect.detect(item["local_path"])
        except (OSError, detect.DetectError) as exc:
            raise ProblemError(
                409, "Scan failed", f"the file couldn't be scanned: {exc}"
            ) from exc
        with db.transaction() as connection:
            store.clear_override(connection, media_item_id)
            store.save_scan(
                connection,
                media_item_id,
                result.source,
                result.cue_times_ms,
                stamp,
                result.fade_times_ms,
                result.chapter_times_ms,
            )
        move_breaks.move_upcoming(db.db_path(), [item["local_path"]])  # REQ-031
        with db.connect() as connection:
            return _view(connection, item)
