"""`anjtv-sync`: fill the channels from Plex, then rebuild them (REQ-005, REQ-026).

Reads every show and movie library, maps Plex file paths to local ones (`ANJTV_PLEX_PATH_MAP`),
keeps the items that are inside `ANJTV_MEDIA_DIRS` and readable in `anjtv_media_items`, and runs
the `anjtv-build` rebuild so each channel's catalogue holds its matching items with `.nfo`
metadata. Items a channel would play but can't are reported as skipped.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import logging
import os
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from anjtv import build, cli_support, db, settings
from anjtv.channels import catalog
from anjtv.channels.schema import Channel, ConfigError, commercial_types
from anjtv.cues import background
from anjtv.plex import catalogue, media_items, rules, subtitles, sync_runs
from anjtv.plex.client import PlexClient, PlexError, PlexItem

REQUIRED = ("ANJTV_PLEX_URL", "ANJTV_PLEX_TOKEN")
TRIGGERS = ("manual", "webhook", "nightly")
EXIT_FAILED = 1

log = logging.getLogger(__name__)


def path_map(value: str | None) -> list[tuple[str, str]]:
    """`plex_prefix=local_prefix` pairs, `;`-separated; longest Plex prefix first."""
    pairs = [tuple(p.split("=", 1)) for p in (value or "").split(";") if "=" in p]
    return sorted(
        ((plex, local) for plex, local in pairs if plex),
        key=lambda p: len(p[0]),
        reverse=True,
    )


def local_path(plex_path: str, mapping: list[tuple[str, str]]) -> str:
    for plex, local in mapping:
        if plex_path.startswith(plex):
            return local + plex_path[len(plex) :]
    return plex_path


def _problem(path: str | None, allowed: list[Path]) -> str | None:
    if not path:
        return "no_file"
    if not any(Path(path).resolve().is_relative_to(d.resolve()) for d in allowed):
        return "outside_media_dirs"
    if not (os.path.isfile(path) and os.access(path, os.R_OK)):
        return "unreadable"
    return None


def _media_item(item: PlexItem, path: str) -> media_items.MediaItem:
    return media_items.MediaItem(
        rating_key=item.rating_key,
        media_type=item.media_type,
        library=item.library,
        title=item.title,
        show_title=item.show_title,
        season_number=item.season_number,
        episode_number=item.episode_number,
        year=item.year,
        summary=item.summary,
        duration_ms=item.duration_ms,
        local_path=path,
        collections=item.collections,
        labels=item.labels,
        genres=item.genres,
    )


def fetch(client: PlexClient) -> list[PlexItem]:
    return [item for library in client.libraries() for item in client.items(library)]


def resolve(
    plex_items: list[PlexItem],
    channels: list[Channel],
    mapping: list[tuple[str, str]],
    allowed: list[Path],
) -> tuple[list[media_items.MediaItem], list[dict[str, Any]]]:
    """Playable items, plus a report of items some channel wants but can't play here."""
    usable, skipped = [], []
    for item in plex_items:
        path = local_path(item.plex_path, mapping) if item.plex_path else None
        problem = _problem(path, allowed)
        if problem is None and path is not None:  # _problem rejects a missing path
            usable.append(_media_item(item, path))
            continue
        wanted = [c.number for c in channels if rules.matches(c, item, path)]
        if wanted:
            skipped.append(
                {
                    "title": item.title,
                    "show_title": item.show_title,
                    "plex_path": item.plex_path,
                    "local_path": path,
                    "reason": problem,
                    "channel_numbers": wanted,
                }
            )
    for entry in skipped:
        log.warning(
            "skipped %r (%s): %s", entry["title"], entry["local_path"], entry["reason"]
        )
    return usable, skipped


def _channel_report(
    channel: Channel,
    status: build.ChannelStatus,
    before: set[str],
    selected: list[media_items.MediaItem],
) -> dict[str, Any]:
    after = {i.rating_key for i in selected}
    return {
        "channel_number": channel.number,
        "name": channel.name,
        "is_on_air": status.is_on_air,
        "off_air_reasons": status.off_air_reasons,
        "file_count": status.file_count,
        "items_added": len(after - before),
        "items_unchanged": len(after & before),
        "items_removed": len(before - after),
        "items": [i.summary_dict() for i in selected],
    }


def sync(client: PlexClient, excluded_titles: tuple[str, ...] = ()) -> dict[str, Any]:
    """One full sync and rebuild; returns the summary `--json` prints."""
    allowed = catalog.media_dirs(os.environ.get("ANJTV_MEDIA_DIRS"))
    for folder in allowed:
        if not folder.is_dir():
            log.error(
                "media folder %s (ANJTV_MEDIA_DIRS) is missing; its channels go off air",
                folder,
            )
    mapping = path_map(os.environ.get("ANJTV_PLEX_PATH_MAP"))
    plex_items = fetch(client)
    types = commercial_types(os.environ.get("ANJTV_COMMERCIALS_DIR"))
    channels = build.stored_lineup(types)
    usable, skipped = resolve(plex_items, channels, mapping, allowed)
    db.migrate()
    with db.connect() as connection:
        previous = media_items.load_all(connection)
        media_items.replace_all(connection, usable)
        subtitles.replace_all(
            connection, {i.rating_key: i.subtitles for i in plex_items}
        )
        usable = media_items.load_all(
            connection
        )  # with their anjtv categories (REQ-028)
    statuses = build.build(
        channels,
        build.LIVE_CONFS,
        7,
        run_fs42=True,
        plex_items=usable,
        excluded_titles=excluded_titles,
    )
    reports = []
    for channel, status in zip(channels, statuses):
        before = {i.rating_key for i in catalogue.select(channel, previous)}
        reports.append(
            _channel_report(
                channel,
                status,
                before,
                catalogue.select(channel, usable, excluded_titles),
            )
        )
    return {
        "settings": {
            "media_dirs": [str(d) for d in allowed],
            "commercials_dir": os.environ.get("ANJTV_COMMERCIALS_DIR") or None,
            "plex_path_map": [list(p) for p in mapping],
        },
        "plex_items": len(plex_items),
        "stored_items": len(usable),
        "channels": reports,
        "skipped": skipped,
    }


def _print(summary: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(summary, indent=2))
        return
    print(
        f"Plex items: {summary['plex_items']}, playable here: {summary['stored_items']}"
    )
    for c in summary["channels"]:
        state = (
            "on air"
            if c["is_on_air"]
            else "off air: " + "; ".join(c["off_air_reasons"])
        )
        print(
            f"{c['channel_number']:>3}  {c['name']:<28} {len(c['items']):>5} Plex items  {state}"
        )
    for s in summary["skipped"]:
        print(f"skipped: {s['title']} ({s['local_path']}): {s['reason']}")


@contextlib.contextmanager
def one_at_a_time() -> Iterator[None]:
    """Wait for any other sync or console rebuild to finish before starting."""
    lock = db.db_path().parent / "anjtv-sync.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    with open(lock, "w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def _run(args: argparse.Namespace) -> int:
    values = settings.require(*REQUIRED)
    client = PlexClient(values["ANJTV_PLEX_URL"], values["ANJTV_PLEX_TOKEN"])
    # FS42 prints progress; stdout stays for results
    with one_at_a_time(), contextlib.redirect_stdout(sys.stderr):
        db.migrate()
        with db.connect() as connection:
            run_id = sync_runs.start(connection, args.trigger)
        try:
            summary = sync(client, tuple(args.exclude_title))
        except (PlexError, ConfigError) as exc:
            message = settings.redact(str(exc))
            with db.connect() as connection:
                sync_runs.finish(connection, run_id, "failed", {"error": message})
            print(f"anjtv-sync: error: {message}", file=sys.stderr)
            return EXIT_FAILED
        except BaseException:
            with db.connect() as connection:
                sync_runs.finish(
                    connection,
                    run_id,
                    "failed",
                    {"error": "unexpected error; see the log"},
                )
            raise
        with db.connect() as connection:
            sync_runs.finish(
                connection,
                run_id,
                "succeeded",
                {k: v for k, v in summary.items() if k != "channels"}
                | {
                    "channels": [
                        {k: v for k, v in c.items() if k != "items"}
                        for c in summary["channels"]
                    ]
                },
            )
    background.start_cue_scan(args.trigger)
    _print(summary, args.json)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="anjtv-sync", description=__doc__.splitlines()[0]
    )
    parser.add_argument("--json", action="store_true", help="print the summary as JSON")
    parser.add_argument(
        "--exclude-title",
        action="append",
        default=[],
        metavar="TITLE",
        help="leave items with this title out of every channel (test-only)",
    )
    parser.add_argument(
        "--trigger", choices=TRIGGERS, default="manual", help=argparse.SUPPRESS
    )
    return cli_support.run(parser, _run, argv)


if __name__ == "__main__":
    sys.exit(main())
