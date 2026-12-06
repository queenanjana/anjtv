"""Channel status written by `anjtv-build`, read by the API (REQ-007, REQ-012, REQ-027).

`anjtv-build` writes `channel-status.json` next to the live `confs/` folder. The backend runs
from the same folder, so it reads what the last build decided: on air, off air, or hidden.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

STATUS_FILE = Path("channel-status.json")

log = logging.getLogger(__name__)


def load(path: Path = STATUS_FILE) -> list[dict]:
    """Every built channel's status, or none if no build has run yet."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        log.warning("%s not found; run anjtv-build", path)
        return []


def visible(path: Path = STATUS_FILE) -> list[dict]:
    """Channels clients list: not hidden, sorted by number."""
    return sorted((s for s in load(path) if not s.get("hidden")), key=lambda s: s["channel_number"])
