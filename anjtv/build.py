"""`anjtv-build`: turn the channel line-up into FS42 stations, catalogues and schedules (REQ-002).

The line-up comes from the database (seeded from `config/anjtv.toml` when empty), or from
`--config PATH` without touching the database. Catalogues and the status file go next to the
output folder: `<out>/../catalog/` and `<out>/../channel-status.json`.
"""

from __future__ import annotations

import argparse
import datetime
import json
import logging
import os
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from anjtv import cli_support, db, fs42_runner
from anjtv.channels import (
    availability,
    break_refresh,
    catalog,
    commercials,
    move_breaks,
    report,
    stations,
    store,
)
from anjtv.channels.schema import Channel, ConfigError, commercial_types, load_lineup
from anjtv.plex import catalogue as plex_catalogue
from anjtv.plex import media_items

LIVE_CONFS = Path("confs")
SEED_CONFIGS = (Path("config/anjtv.toml"), Path("config/anjtv.example.toml"))
EXIT_INVALID = 2

log = logging.getLogger(__name__)


@dataclass
class ChannelStatus:
    channel_number: int
    name: str
    is_on_air: bool = False
    hidden: bool = (
        False  # REQ-027: inactive with when_inactive = "hidden"; clients don't list it
    )
    file_count: int = 0
    commercial_count: int = (
        0  # commercial links in the channel's break folder (REQ-010)
    )
    off_air_reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _seed_config() -> Path:
    return next((p for p in SEED_CONFIGS if p.is_file()), SEED_CONFIGS[0])


def _lineup(args: argparse.Namespace, types: set[str] | None) -> list[Channel]:
    return load_lineup(args.config, types) if args.config else stored_lineup(types)


def stored_lineup(types: set[str] | None) -> list[Channel]:
    """The database's line-up, seeded from the TOML config when it's empty."""
    db.migrate()
    with db.connect() as connection:
        store.seed_if_empty(connection, _seed_config(), types)
        return store.load_channels(connection, types)


def stored_plex_items() -> list[media_items.MediaItem]:
    """Plex items from the last sync (REQ-005)."""
    db.migrate()
    with db.connect() as connection:
        return media_items.load_all(connection)


def build(
    channels: list[Channel],
    out: Path,
    days: int,
    run_fs42: bool,
    reset: bool = True,
    plex_items: Sequence[media_items.MediaItem] = (),
    excluded_titles: tuple[str, ...] = (),
    types: dict[str, list[Path]] | None = None,
) -> list[ChannelStatus]:
    """Catalogues (folder files plus matching Plex items), commercial folders, station configs and
    (for the live confs/) FS42 schedules; one status each."""
    state = out.resolve().parent
    allowed = catalog.media_dirs(os.environ.get("ANJTV_MEDIA_DIRS"))
    types = types or {}
    today = availability.local_today()
    statuses, confs = [], {}
    for channel in channels:
        status = ChannelStatus(channel.number, channel.name)
        statuses.append(status)
        inactive = availability.inactive_reason(channel, today)
        if inactive:
            status.off_air_reasons.append(inactive)
            status.hidden = channel.when_inactive == "hidden"
        else:
            selected = plex_catalogue.select(channel, plex_items, excluded_titles)
            result = catalog.build_channel_catalog(
                channel, state / "catalog", allowed, plex_catalogue.entries(selected)
            )
            status.file_count = result.file_count
            status.off_air_reasons += result.problems
            if result.file_count == 0:
                status.off_air_reasons.append("no content matches the channel's rules")
        # Every channel gets a station (REQ-002); an off-air one shows FS42's off-air pattern (REQ-007).
        catalog.ensure_filler(state / "catalog", channel.number)
        breaks = commercials.build_channel_commercials(
            channel, state / "catalog", types
        )
        status.commercial_count = breaks.link_count
        status.warnings += [breaks.warning] if breaks.warning else []
        confs[channel.number] = stations.station_conf(
            channel,
            state / "catalog",
            on_air=not status.off_air_reasons,
            hidden=status.hidden,
            commercial_dir=breaks.folder if breaks.link_count else None,
        )
    catalog.remove_stale(state / "catalog", {c.number for c in channels})
    stations.write_station_confs(out, confs)
    errors = (
        fs42_runner.build_stations(set(confs), days, reset)
        if run_fs42 and confs
        else {}
    )
    if run_fs42 and confs:  # REQ-031: breaks to cue points, or after the episode
        move_breaks.move_upcoming(db.db_path())
    for status in statuses:
        if status.channel_number in errors:
            status.off_air_reasons.append(errors[status.channel_number])
        status.is_on_air = not status.off_air_reasons
    (state / "channel-status.json").write_text(
        json.dumps([asdict(s) for s in statuses], indent=2) + "\n", encoding="utf-8"
    )
    return statuses


def _report(
    statuses: list[ChannelStatus],
    channels: list[Channel],
    out: Path,
    days: int,
    live: bool,
    types: dict[str, list[Path]],
) -> dict[str, Any]:
    """Statuses plus commercial plays by type and dead air for the next `days` days (REQ-010)."""
    names = {c.number: c.name for c in channels}
    now = datetime.datetime.now()  # FS42 schedules in naive local time
    with tempfile.TemporaryDirectory(prefix="anjtv-report-") as tmp:
        if live:
            db_path = db.db_path()
        else:
            db_path, errors = fs42_runner.build_sandbox(
                out, set(names), days, Path(tmp)
            )
            for status in statuses:
                if status.channel_number in errors:
                    status.off_air_reasons.append(errors[status.channel_number])
                    status.is_on_air = False
        by_channel = {
            str(s.channel_number): {
                **asdict(s),
                **report.channel_report(
                    db_path,
                    names[s.channel_number],
                    now,
                    now + datetime.timedelta(days=days),
                ),
            }
            for s in statuses
        }
    return {
        "channels": by_channel,
        "commercial_types": {
            name: {"file_count": len(files)} for name, files in types.items()
        },
    }


def _print_report(result: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(result, indent=2))
        return
    for name, info in result["commercial_types"].items():
        print(f"type {name:<20} {info['file_count']:>5} files")
    for number, s in result["channels"].items():
        plays = (
            ", ".join(f"{t} {n}" for t, n in s["commercial_plays_by_type"].items())
            or "none"
        )
        print(
            f"{number:>3}  {s['name']:<28} commercials: {plays}; dead air {s['gap_seconds']} s"
        )


def _print(statuses: list[ChannelStatus], as_json: bool) -> None:
    if as_json:
        print(json.dumps([asdict(s) for s in statuses], indent=2))
        return
    for s in statuses:
        state = "on air" if s.is_on_air else "off air: " + "; ".join(s.off_air_reasons)
        print(f"{s.channel_number:>3}  {s.name:<28} {s.file_count:>5} files  {state}")


def _run(args: argparse.Namespace) -> int:
    library = commercials.library(os.environ.get("ANJTV_COMMERCIALS_DIR"))
    types = commercial_types(os.environ.get("ANJTV_COMMERCIALS_DIR"))
    try:
        if args.import_path:
            channels = load_lineup(args.import_path, types)
            db.migrate()
            with db.connect() as connection:
                store.replace_lineup(connection, channels)
            log.info("imported %d channels from %s", len(channels), args.import_path)
            return 0
        channels = _lineup(args, types)
    except ConfigError as exc:
        print(f"anjtv-build: error: {exc}", file=sys.stderr)
        return EXIT_INVALID
    if args.export_path:
        args.export_path.write_text(store.to_toml(channels), encoding="utf-8")
        log.info("exported %d channels to %s", len(channels), args.export_path)
        return 0
    if args.list_channels:
        listing = [
            {"channel_number": c.number, "name": c.name, "enabled": c.enabled}
            for c in channels
        ]
        print(
            json.dumps(listing, indent=2)
            if args.json
            else "\n".join(f"{c['channel_number']:>3}  {c['name']}" for c in listing)
        )
        return 0
    if (
        args.refresh_breaks
    ):  # REQ-032: keep the schedule, swap only the filler in its breaks
        summary = break_refresh.run(
            [c.number for c in channels],
            LIVE_CONFS.resolve().parent / "catalog",
            db.db_path(),
        )
        print(
            json.dumps(summary, indent=2)
            if args.json
            else f"refreshed {summary['total']} break entries"
        )
        return 0
    if args.move_breaks:  # REQ-031: keep the schedule, move its breaks to cue points
        summary = move_breaks.run(db.db_path(), db.db_path())
        print(
            json.dumps(summary, indent=2)
            if args.json
            else f"moved breaks in {summary['total']} programs"
        )
        return 0
    run_fs42 = args.out.resolve() == LIVE_CONFS.resolve()
    plex_items = [] if args.config else stored_plex_items()
    statuses = build(
        channels,
        args.out,
        args.days,
        run_fs42,
        reset=not args.extend,
        plex_items=plex_items,
        types=library,
    )
    if args.report:
        _print_report(
            _report(statuses, channels, args.out, args.days, run_fs42, library),
            args.json,
        )
    else:
        _print(statuses, args.json)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="anjtv-build", description=__doc__.splitlines()[0]
    )
    parser.add_argument(
        "--config",
        type=Path,
        metavar="PATH",
        help="build this TOML line-up instead of the database's (the database is unchanged)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=LIVE_CONFS,
        metavar="DIR",
        help="where station configs go (default: confs/, which also builds FS42 schedules)",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=7,
        help="days of schedule to keep ahead of now (REQ-008)",
    )
    parser.add_argument(
        "--extend",
        action="store_true",
        help="keep the current schedule and only extend it (the daily timer); "
        "without it the schedule restarts from today",
    )
    parser.add_argument(
        "--refresh-breaks",
        action="store_true",
        help="keep the schedule and only re-point the filler in its breaks to the current clips "
        "(static to the commercial placeholder); no program moves",
    )
    parser.add_argument(
        "--move-breaks",
        action="store_true",
        help="keep the schedule and move the breaks of programs not yet started to their "
        "cue points; no program moves",
    )
    parser.add_argument(
        "--list-channels", action="store_true", help="list the line-up and exit"
    )
    parser.add_argument(
        "--report",
        action="store_true",
        help="also report commercial plays by type and dead air per channel; for an --out "
        "other than confs/, builds a throwaway schedule to report on",
    )
    parser.add_argument("--json", action="store_true", help="print results as JSON")
    io = parser.add_mutually_exclusive_group()
    io.add_argument(
        "--import",
        dest="import_path",
        type=Path,
        metavar="PATH",
        help="validate a TOML line-up and replace the database's with it",
    )
    io.add_argument(
        "--export",
        dest="export_path",
        type=Path,
        metavar="PATH",
        help="write the database's line-up as TOML",
    )
    return cli_support.run(parser, _run, argv)


if __name__ == "__main__":
    sys.exit(main())
