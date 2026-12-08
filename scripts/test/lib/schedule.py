#!/usr/bin/env python3
"""Scheduled test runs through cron (installed by dev-standards; the project owns this file).

  schedule.py add <integration|acceptance> --target NAME [--tenant ID] "<cron expression in UTC>"
  schedule.py list
  schedule.py remove <id>
  schedule.py due "<cron expression>"     # exit 0 if the expression matches the current UTC minute

cron reads times in the computer's local zone, so each entry fires every hour at its minute (every minute
where the zone isn't a whole number of hours from UTC) and runs only when `due` matches the UTC time.
Entries carry a `# dev-standards schedule <id> repo=<path>` tag; other lines are never touched.
"""
from __future__ import annotations

import argparse
import shlex
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TAG = "# dev-standards schedule"
RANGES = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 6))


def crontab() -> list[str]:
    proc = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    return proc.stdout.splitlines() if proc.returncode == 0 else []


def save(lines: list[str]) -> None:
    subprocess.run(["crontab", "-"], input="\n".join(lines) + "\n", text=True, check=True)


def field_matches(field: str, value: int, low: int, high: int) -> bool:
    for part in field.split(","):
        part, step = (part.split("/", 1) + ["1"])[:2]
        if part == "*":
            start, end = low, high
        elif "-" in part:
            start, end = (int(x) for x in part.split("-", 1))
        else:
            start = end = int(part)
        if start <= value <= end and (value - start) % int(step) == 0:
            return True
    return False


def due(expression: str, now: datetime) -> bool:
    fields = expression.split()
    if len(fields) != 5:
        raise ValueError(f"a cron expression has 5 fields: {expression!r}")
    weekday = (now.weekday() + 1) % 7  # cron: Sunday is 0
    values = (now.minute, now.hour, now.day, now.month, weekday)
    if fields[4] == "7":
        fields[4] = "0"
    return all(field_matches(f, v, lo, hi) for f, v, (lo, hi) in zip(fields, values, RANGES))


def mine(line: str) -> bool:
    return TAG in line and f"repo={ROOT}" in line


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="schedule.sh")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add")
    add.add_argument("suite", choices=("integration", "acceptance", "unit", "all"))
    add.add_argument("--target", required=True)
    add.add_argument("--tenant")
    add.add_argument("expression", help='cron expression in UTC, e.g. "0 6 * * 1-5"')
    commands.add_parser("list")
    remove = commands.add_parser("remove")
    remove.add_argument("id")
    check = commands.add_parser("due")
    check.add_argument("expression")
    args = parser.parse_args(argv)

    if args.command == "due":
        return 0 if due(args.expression, datetime.now(timezone.utc)) else 1
    lines = crontab()
    if args.command == "list":
        for line in filter(mine, lines):
            print(line)
        return 0
    if args.command == "remove":
        kept = [line for line in lines if not (mine(line) and f"{TAG} {args.id} " in line)]
        if len(kept) == len(lines):
            print(f"no entry {args.id} for this repository", file=sys.stderr)
            return 1
        save(kept)
        print(f"removed {args.id}")
        return 0

    due(args.expression, datetime.now(timezone.utc))  # validates the expression
    minute = args.expression.split()[0] if time.localtime().tm_gmtoff % 3600 == 0 else "*"
    entry_id = uuid.uuid4().hex[:8]
    here = shlex.quote(str(ROOT))
    run = [f"scripts/test/{args.suite}.sh", "--target", args.target] + (["--tenant", args.tenant] if args.tenant else [])
    command = (f"cd {here} && scripts/test/schedule.sh due {shlex.quote(args.expression)} && "
               f"{' '.join(shlex.quote(p) for p in run)} >/dev/null 2>&1")
    save(lines + [f"{minute} * * * * {command} {TAG} {entry_id} repo={ROOT}"])
    print(f"added {entry_id}: {args.suite} on {args.target} at {args.expression!r} (UTC)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
