"""Commercials by folder (REQ-009, REQ-010, REQ-011).

Each subfolder of `ANJTV_COMMERCIALS_DIR` is a commercial type; adding or removing files there
takes effect at the next build, with no config change.
"""
from __future__ import annotations

from pathlib import Path

from anjtv.channels.catalog import find_videos


def library(commercials_dir: str | None) -> dict[str, list[Path]]:
    """Video files of each type folder; empty if `ANJTV_COMMERCIALS_DIR` is unset or missing."""
    if not commercials_dir or not Path(commercials_dir).is_dir():
        return {}
    return {p.name: find_videos(p) for p in sorted(Path(commercials_dir).iterdir())
            if p.is_dir() and not p.name.startswith(".")}
