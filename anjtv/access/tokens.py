"""Device tokens are stored only as SHA-256 hashes (REQ-004)."""

from __future__ import annotations

import hashlib


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
