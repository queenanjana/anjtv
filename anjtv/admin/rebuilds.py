"""Rebuilds started from the console (`POST /v1/admin/rebuilds`, REQ-029).

A rebuild runs `anjtv-build` for the live line-up in its own process, recorded in
`anjtv_sync_runs` as kind `rebuild`; with `sync`, it runs `anjtv-sync` instead, which records
itself and rebuilds too. Runs wait for any other sync or rebuild, then the backend reloads its
stations so clients see the result.
"""

from __future__ import annotations

import json
import logging
import subprocess
import sys
import threading
from typing import Any

from anjtv import db
from anjtv.plex import refresh, sync, sync_runs

BUILD_TIMEOUT_SECONDS = 3600

log = logging.getLogger(__name__)


def _rebuild(trigger: str) -> None:
    with db.connect() as connection:
        run_id = sync_runs.start(connection, trigger, kind="rebuild")
    command = [sys.executable, "-m", "anjtv.build", "--no-env-file", "--json"]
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
    if result.returncode == 0:
        statuses = json.loads(result.stdout or "[]")
        summary: dict[str, Any] = {
            "channels": [
                {
                    k: s[k]
                    for k in ("channel_number", "name", "is_on_air", "off_air_reasons")
                }
                for s in statuses
            ]
        }
        status = "succeeded"
    else:
        log.error(
            "console rebuild failed (exit %d): %s",
            result.returncode,
            result.stderr[-2000:],
        )
        summary, status = {"error": "the rebuild failed; see the server log"}, "failed"
    with db.connect() as connection:
        sync_runs.finish(connection, run_id, status, summary)


def run(with_sync: bool = False, trigger: str = "manual") -> None:
    """One rebuild (or sync and rebuild), after any run in progress; then reload stations."""
    if with_sync:
        refresh.run_sync(trigger)  # takes the sync lock itself and reloads stations
        return
    with sync.one_at_a_time():
        _rebuild(trigger)
    refresh.reload_stations()


def start(with_sync: bool = False) -> None:
    """Run in the background (the API answers 202)."""
    thread = threading.Thread(
        target=_safe_run, args=(with_sync,), daemon=True, name="anjtv-rebuild"
    )
    thread.start()


def _safe_run(with_sync: bool) -> None:
    try:
        run(with_sync)
    except Exception:  # a failed background run must not take the server down
        log.exception("console rebuild could not run")


def latest() -> dict[str, Any]:
    with db.connect() as connection:
        return sync_runs.latest(connection)
