"""Channel status written by `anjtv-build`, read by the API (REQ-007, REQ-012, REQ-027).

`anjtv-build` writes `channel-status.json` next to the live `confs/` folder, which is the state
folder (`/var/lib/anjtv`): in a release, `confs/` is a symlink into it. The backend resolves the
same symlink, so it reads what the last build decided: on air, off air, or hidden.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

LIVE_CONFS = Path("confs")

log = logging.getLogger(__name__)


def status_file() -> Path:
    """Where `anjtv-build` writes the status: next to the resolved live `confs/` (see build.py)."""
    return LIVE_CONFS.resolve().parent / "channel-status.json"


def load(path: Path | None = None) -> list[dict[str, Any]]:
    """Every built channel's status, or none if no build has run yet."""
    path = path or status_file()
    try:
        statuses: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
        return statuses
    except FileNotFoundError:
        log.warning("%s not found; run anjtv-build", path)
        return []


def visible(path: Path | None = None) -> list[dict[str, Any]]:
    """Channels clients list: not hidden, sorted by number."""
    return sorted(
        (s for s in load(path) if not s.get("hidden")),
        key=lambda s: s["channel_number"],
    )
