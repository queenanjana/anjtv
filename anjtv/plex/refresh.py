"""Debounced sync + rebuild runs for Plex webhooks (REQ-006).

Plex sends `library.new` once per added item, so a season arriving is a burst. The first event
starts a short wait; events during the wait join it, and one `anjtv-sync` runs when it ends.
Events that arrive while a sync runs cause one more sync afterwards, so nothing is missed.
"""

from __future__ import annotations

import logging
import subprocess
import sys
import threading
from collections.abc import Callable

DEBOUNCE_SECONDS = 120.0
SYNC_TIMEOUT_SECONDS = 3600

log = logging.getLogger(__name__)


def run_sync(trigger: str) -> None:
    """Run `anjtv-sync` in its own process with the service's environment (no env file)."""
    command = [
        sys.executable,
        "-m",
        "anjtv.plex.sync",
        "--no-env-file",
        "--trigger",
        trigger,
    ]
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
        timeout=SYNC_TIMEOUT_SECONDS,
    )
    if result.returncode != 0:
        log.error(
            "webhook-triggered sync failed (exit %d): %s",
            result.returncode,
            result.stderr[-2000:],
        )
    else:
        log.info("webhook-triggered sync finished")
        reload_stations()


def reload_stations() -> None:
    """Let the running backend see station configs the rebuild changed (e.g. a channel now on air)."""
    try:
        from fs42.station_manager import StationManager

        StationManager().reload()
    except Exception:
        log.exception("could not reload FS42 stations after the sync")


class Debouncer:
    def __init__(
        self, action: Callable[[str], None] = run_sync, delay: float = DEBOUNCE_SECONDS
    ) -> None:
        self._action, self._delay = action, delay
        self._lock = threading.Lock()
        self._waiting = False  # a run is scheduled and hasn't started
        self._running = False
        self._again = False  # events arrived during a run

    def request(self, trigger: str = "webhook") -> None:
        with self._lock:
            if self._waiting:
                return
            if self._running:
                self._again = True
                return
            self._waiting = True
        timer = threading.Timer(self._delay, self._fire, args=(trigger,))
        timer.daemon = True
        timer.start()

    def _fire(self, trigger: str) -> None:
        with self._lock:
            self._waiting, self._running = False, True
        try:
            self._action(trigger)
        except Exception:  # a failed run must not stop later webhooks from working
            log.exception("webhook-triggered sync could not run")
        finally:
            with self._lock:
                self._running = False
                again, self._again = self._again, False
            if again:
                self.request(trigger)


queue = Debouncer()
