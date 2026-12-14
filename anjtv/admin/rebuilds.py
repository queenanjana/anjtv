"""Rebuilds started from the console (`POST /v1/admin/rebuilds`, REQ-029).

A rebuild runs `anjtv-build` for the live line-up in its own process, recorded in
`anjtv_sync_runs` as kind `rebuild`; with `sync`, it runs `anjtv-sync` instead, which records
itself and rebuilds too. Mode `breaks` (REQ-032) runs `anjtv-build --refresh-breaks` instead: the
schedule stays and only the filler in its breaks is re-pointed. Mode `cues` (REQ-031) runs
`anjtv-build --move-breaks`: the schedule stays and breaks move to cue points. Runs wait for any other sync or
rebuild, then the backend reloads its stations so clients see the result.
"""

from __future__ import annotations

import json
import logging
import subprocess
import sys
import threading
from typing import Any, Literal

from anjtv import db
from anjtv.plex import refresh, sync, sync_runs

BUILD_TIMEOUT_SECONDS = 3600
Mode = Literal["full", "breaks", "cues"]

log = logging.getLogger(__name__)


def _summary(stdout: str, mode: Mode) -> dict[str, Any]:
    if mode in ("breaks", "cues"):  # these anjtv-build modes print their own summary
        result: dict[str, Any] = json.loads(stdout or "{}")
        return result
    statuses = json.loads(stdout or "[]")
    return {
        "channels": [
            {
                k: s[k]
                for k in ("channel_number", "name", "is_on_air", "off_air_reasons")
            }
            for s in statuses
        ]
    }


def _rebuild(trigger: str, mode: Mode = "full") -> None:
    with db.connect() as connection:
        run_id = sync_runs.start(connection, trigger, kind="rebuild")
    command = [sys.executable, "-m", "anjtv.build", "--no-env-file", "--json"]
    if mode == "breaks":
        command.append("--refresh-breaks")
    elif mode == "cues":
        command.append("--move-breaks")
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=BUILD_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        result = subprocess.CompletedProcess(command, 1, "", "timed out")
    summary: dict[str, Any]
    if result.returncode == 0:
        summary, status = _summary(result.stdout, mode), "succeeded"
    else:
        log.error(
            "console rebuild failed (exit %d): %s",
            result.returncode,
            result.stderr[-2000:],
        )
        summary, status = {"error": "the rebuild failed; see the server log"}, "failed"
    with db.connect() as connection:
        sync_runs.finish(connection, run_id, status, summary)


def run(with_sync: bool = False, trigger: str = "manual", mode: Mode = "full") -> None:
    """One rebuild (or sync and rebuild, or breaks refresh), after any run in progress; then
    reload stations."""
    if with_sync:
        refresh.run_sync(trigger)  # takes the sync lock itself and reloads stations
        return
    with sync.one_at_a_time():
        _rebuild(trigger, mode)
    refresh.reload_stations()


def start(with_sync: bool = False, mode: Mode = "full") -> None:
    """Run in the background (the API answers 202)."""
    thread = threading.Thread(
        target=_safe_run, args=(with_sync, mode), daemon=True, name="anjtv-rebuild"
    )
    thread.start()


def _safe_run(with_sync: bool, mode: Mode = "full") -> None:
    try:
        run(with_sync, mode=mode)
    except Exception:  # a failed background run must not take the server down
        log.exception("console rebuild could not run")


def latest() -> dict[str, Any]:
    with db.connect() as connection:
        return sync_runs.latest(connection)
