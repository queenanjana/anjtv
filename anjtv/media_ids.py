"""Stable ids for media files, so URLs never carry file paths (REQ-015)."""

from __future__ import annotations

import hashlib
import os


def media_id(path: str) -> str:
    """24 hex characters from the file's absolute path (symlinks are not resolved)."""
    return hashlib.sha256(os.path.abspath(path).encode()).hexdigest()[:24]


def media_url(path: str) -> str:
    return f"/v1/media/{media_id(path)}"
