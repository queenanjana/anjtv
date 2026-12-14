"""Run FS42's catalogue and schedule builders for anjtv's stations (REQ-002, REQ-008).

FS42 reads `confs/` and `runtime/` relative to the working directory, so this runs from the
release folder, like the service. Each station is built on its own: one failing channel goes
off-air without stopping the others.
"""

from __future__ import annotations

import argparse
import datetime
import json
import logging
import math
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from anjtv import db, fs42_bridge
from anjtv.channels import content_ids
from anjtv.cues import fs42_export

log = logging.getLogger(__name__)


def days_to_add(
    end: datetime.datetime | None, now: datetime.datetime, days: int
) -> int:
    """Whole days FS42 must add so the schedule reaches at least `days` days past `now` (REQ-008)."""
    if end is None:
        return days + 1  # FS42 starts a new schedule at today's midnight
    return max(
        0,
        math.ceil(
            (now + datetime.timedelta(days=days) - end) / datetime.timedelta(days=1)
        ),
    )


def _drop_orphan_schedules(db_path: str, station_names: set[str]) -> None:
    """Remove schedule blocks of stations that no longer exist (a channel renamed or removed)."""
    with sqlite3.connect(db_path) as connection:
        names = [
            row[0]
            for row in connection.execute("SELECT DISTINCT station FROM liquid_blocks")
        ]
        orphans = [name for name in names if name not in station_names]
        connection.executemany(
            "DELETE FROM liquid_blocks WHERE station = ?", [(n,) for n in orphans]
        )
    if orphans:
        log.info(
            "removed schedules of stations that no longer exist: %s", ", ".join(orphans)
        )


def build_stations(numbers: set[int], days: int, reset: bool = True) -> dict[int, str]:
    """Rebuild each station's catalogue and schedule; return errors by channel number.

    `reset` starts the schedule again from today (after line-up changes); otherwise the existing
    schedule is kept, so what's on air doesn't change, and only extended to `days` days ahead.
    """
    fs42_bridge.install()
    from fs42.catalog import ShowCatalog
    from fs42.liquid_api import LiquidAPI
    from fs42.liquid_manager import LiquidManager
    from fs42.liquid_schedule import LiquidSchedule
    from fs42.station_manager import StationManager

    manager = StationManager()
    manager.reload()
    errors: dict[int, str] = {}
    # FS42 places breaks at these (REQ-031); it never scans files itself (skip_chapter_scan).
    fs42_export.export(str(manager.server_conf["db_path"]))
    for station in manager.stations:
        number = station["channel_number"]
        if number not in numbers:
            continue
        try:
            ShowCatalog(station, rebuild_catalog=True, skip_chapter_scan=True)
            if reset:
                LiquidManager().reset_schedule(station)
            else:  # the rebuild renumbered the catalogue the kept schedule points at
                content_ids.repoint_content(
                    str(manager.server_conf["db_path"]), station["network_name"]
                )
            # FS42 schedules in naive local time; the container runs in UTC.
            end = LiquidAPI.get_extents(station)[1]
            LiquidSchedule(station).add_days(
                days_to_add(end, datetime.datetime.now(), days)
            )
        except (
            Exception
        ) as exc:  # FS42 raises many types; the channel goes off-air instead
            log.exception(
                "channel %d (%s): FS42 build failed", number, station["network_name"]
            )
            errors[number] = f"FS42 build failed: {exc}"
    _drop_orphan_schedules(
        str(manager.server_conf["db_path"]),
        {s["network_name"] for s in manager.stations},
    )
    if not reset:
        LiquidAPI.prune_blocks(datetime.datetime.now() - datetime.timedelta(days=1))
    for number in numbers - {s["channel_number"] for s in manager.stations}:
        errors[number] = "FS42 did not load the station config"
    return errors


def build_sandbox(
    confs: Path, numbers: set[int], days: int, workdir: Path
) -> tuple[Path, dict[int, str]]:
    """Build schedules for station configs outside the live `confs/` (`anjtv-build --out DIR --report`).

    FS42 reads `confs/`, `runtime/` and its database relative to the working folder and keeps
    process-wide state, so this runs FS42 in a child process inside `workdir` with its own database.
    The live database and schedules are never touched. Returns the database path and errors.
    """
    (workdir / "confs").symlink_to(confs.resolve())
    (workdir / "runtime").symlink_to(Path("runtime").resolve())
    (workdir / "catalog").mkdir()
    db_path = workdir / "schedule.db"
    errors_path = workdir / "errors.json"
    command = [
        sys.executable,
        "-m",
        "anjtv.fs42_runner",
        "--days",
        str(days),
        "--errors",
        str(errors_path),
        *map(str, sorted(numbers)),
    ]
    result = subprocess.run(
        command,
        cwd=workdir,
        capture_output=True,
        text=True,
        check=False,
        env={
            **os.environ,
            "ANJTV_DB_PATH": str(db_path),
            fs42_export.SOURCE_DB_ENV: str(db.db_path()),
        },
    )
    if result.returncode != 0 or not errors_path.is_file():
        log.error("schedule build for the report failed:\n%s", result.stderr[-2000:])
        return db_path, {n: "FS42 build failed" for n in numbers}
    return db_path, {int(k): v for k, v in json.loads(errors_path.read_text()).items()}


def main(argv: list[str] | None = None) -> int:
    """Child process of `build_sandbox`: build the stations, write errors as JSON."""
    parser = argparse.ArgumentParser(prog="anjtv.fs42_runner")
    parser.add_argument("--days", type=int, required=True)
    parser.add_argument(
        "--errors", type=Path, required=True, help="where to write errors (JSON)"
    )
    parser.add_argument("numbers", type=int, nargs="+")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
    args.errors.write_text(
        json.dumps(build_stations(set(args.numbers), args.days)), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
