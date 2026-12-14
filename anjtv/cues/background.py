"""Start a cue-point scan of new and changed files in the background after a sync (REQ-038)."""

from __future__ import annotations

import logging
import subprocess
import sys

from anjtv import db

log = logging.getLogger(__name__)

# The nightly sync runs as a systemd oneshot, which kills its children when it ends; its unit
# starts anjtv-cue-scan.service instead (deploy/systemd/anjtv-sync.service).
SYSTEMD_TRIGGERS = frozenset({"nightly"})


def start_cue_scan(trigger: str) -> subprocess.Popen[bytes] | None:
    """Launch `anjtv-cue-scan --all-changed` detached, logging to a file beside the database."""
    if trigger in SYSTEMD_TRIGGERS:
        return None
    log_path = db.db_path().parent / "anjtv-cue-scan.log"
    command = [
        sys.executable,
        "-m",
        "anjtv.cues.scan",
        "--no-env-file",
        "--all-changed",
        "--if-idle",
    ]
    try:
        with open(log_path, "ab") as log_file:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
    except OSError as exc:
        log.error("could not start the background cue-point scan: %s", exc)
        return None
    log.info("started background cue-point scan (pid %d)", process.pid)
    return process
