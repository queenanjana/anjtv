"""anjtv-cue-scan: find and store media items' ad-break cue points (REQ-038).

`--media-item-id N` scans one item now; `--all-changed` scans
every item (scheduled ones first, then newest) with no cue points yet or whose file changed, and stops after `--max-minutes`
(default: the console's budget, else `ANJTV_CUE_SCAN_MAX_MINUTES`, else 240). A run waits for any running scan unless `--if-idle`
(background runs) says to give up. Items with an admin override are never rescanned.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import fcntl
import json
import logging
import os
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from anjtv import cli_support, db
from anjtv.channels import move_breaks
from anjtv.cues import budget, detect, order, store

EXIT_BUSY = 3

log = logging.getLogger(__name__)


@dataclass
class Summary:
    scanned: int = 0
    remaining: int = 0
    skipped_override: int = 0
    failed: list[dict[str, Any]] = field(default_factory=list)
    items: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "scanned": self.scanned,
            "remaining": self.remaining,
            "skipped_override": self.skipped_override,
            "failed": self.failed,
            "items": self.items,
        }


@contextlib.contextmanager
def scan_lock(wait: bool) -> Iterator[bool]:
    """Hold the scan lock; yields False when another scan holds it and `wait` is off."""
    path = db.db_path().parent / "anjtv-cue-scan.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            yield False
            return
        yield True


def _items(media_item_id: int | None) -> list[tuple[int, str]]:
    with db.connect() as connection:
        sql = "SELECT media_item_id, local_path FROM anjtv_media_items"
        if media_item_id is not None:
            return [
                tuple(r)
                for r in connection.execute(
                    sql + " WHERE media_item_id = ?", (media_item_id,)
                )
            ]
        return [tuple(r) for r in connection.execute(sql + " ORDER BY media_item_id")]


def _items_in_scan_order() -> list[tuple[int, str]]:
    """Every item, scheduled ones first (REQ-038 revision 2); see `order`."""
    with db.connect() as connection:
        rows = connection.execute(
            "SELECT media_item_id, local_path FROM anjtv_media_items"
        ).fetchall()
        scheduled = order.scheduled_paths(connection, datetime.datetime.now())
    return order.prioritize([tuple(r) for r in rows], scheduled)


def needs_scan(saved: store.CuePoints | None, stamp: store.FileStamp) -> bool:
    """Not scanned (no row, or a row from before revision 4), or the file's size or modified
    time changed since the last scan. An admin override is never rescanned."""
    if saved is None:
        return True
    if saved.admin_override:
        return False
    return not saved.scanned or saved.stamp != stamp


def scan_one(media_item_id: int, path: str, summary: Summary) -> None:
    try:
        stamp = store.FileStamp.of(path)
        result = detect.detect(path)
    except (OSError, detect.DetectError) as exc:
        log.warning("cue scan failed for media item %d: %s", media_item_id, exc)
        summary.failed.append({"media_item_id": media_item_id, "error": str(exc)})
        return
    with db.transaction() as connection:
        store.save_scan(
            connection,
            media_item_id,
            result.source,
            result.cue_times_ms,
            stamp,
            result.fade_times_ms,
            result.chapter_times_ms,
        )
    move_breaks.move_upcoming(
        db.db_path(), [path]
    )  # REQ-031: its upcoming breaks follow
    summary.scanned += 1
    summary.items.append(
        {
            "media_item_id": media_item_id,
            "source": result.source,
            "cue_times_ms": result.cue_times_ms,
        }
    )


def _due(items: list[tuple[int, str]], summary: Summary) -> list[tuple[int, str]]:
    with db.connect() as connection:
        saved = store.all_by_item(connection)
    due = []
    for media_item_id, path in items:
        row = saved.get(media_item_id)
        if row is not None and row.admin_override:
            summary.skipped_override += 1
            continue
        try:
            stamp = store.FileStamp.of(path)
        except OSError:
            stamp = store.FileStamp(-1, "")
        if needs_scan(row, stamp):
            due.append((media_item_id, path))
    return due


def scan_changed(max_minutes: float, summary: Summary) -> None:
    due = _due(_items_in_scan_order(), summary)
    deadline = time.monotonic() + max_minutes * 60
    for index, (media_item_id, path) in enumerate(due):
        if time.monotonic() >= deadline:
            summary.remaining = len(due) - index
            log.info("cue scan budget used; %d items left", summary.remaining)
            return
        scan_one(media_item_id, path, summary)


def scan_item(media_item_id: int, summary: Summary) -> bool:
    """Scan one item now; False if it doesn't exist. An overridden item is left alone."""
    found = _items(media_item_id)
    if not found:
        return False
    with db.connect() as connection:
        saved = store.get(connection, media_item_id)
    if saved is not None and saved.admin_override:
        summary.skipped_override += 1
        return True
    scan_one(*found[0], summary)
    return True


def _max_minutes(value: float | None) -> float:
    """`--max-minutes` if given, else the console's budget, the env file's, or 240."""
    if value is not None:
        return value
    with db.connect() as connection:
        return float(budget.current(connection).max_minutes)


def _run(args: argparse.Namespace) -> int:
    with contextlib.suppress(OSError):
        os.nice(10)  # stay out of the way of playback and the API
    db.migrate()
    summary = Summary()
    with scan_lock(wait=not args.if_idle) as held:
        if not held:
            print("anjtv-cue-scan: another scan is running", file=sys.stderr)
            return EXIT_BUSY
        if args.media_item_id is not None:
            if not scan_item(args.media_item_id, summary):
                print(
                    f"anjtv-cue-scan: error: no media item {args.media_item_id}",
                    file=sys.stderr,
                )
                return 1
        else:
            scan_changed(_max_minutes(args.max_minutes), summary)
    if args.json:
        print(json.dumps(summary.as_dict()))
    else:
        print(
            f"scanned {summary.scanned}, failed {len(summary.failed)},"
            f" left for later {summary.remaining}, overridden {summary.skipped_override}"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="anjtv-cue-scan", description=__doc__.splitlines()[0]
    )
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument(
        "--media-item-id", type=int, metavar="N", help="scan one item now"
    )
    which.add_argument(
        "--all-changed",
        action="store_true",
        help="scan every item not scanned yet or whose file changed",
    )
    parser.add_argument(
        "--max-minutes",
        type=float,
        metavar="M",
        help="stop --all-changed after this long (default: the console budget, else ANJTV_CUE_SCAN_MAX_MINUTES, else 240)",
    )
    parser.add_argument(
        "--if-idle",
        action="store_true",
        help="exit at once (status 3) if another scan is running, instead of waiting",
    )
    parser.add_argument("--json", action="store_true", help="print the summary as JSON")
    return cli_support.run(parser, _run, argv)


if __name__ == "__main__":
    sys.exit(main())
