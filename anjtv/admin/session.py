"""Admin console sessions (REQ-029): a signed 12-hour cookie derived from the admin key.

The cookie holds its expiry and an HMAC of it keyed by `ANJTV_API_KEY`, so nothing is stored
server-side and changing the key ends every session.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import time

COOKIE = "anjtv_admin"
LIFETIME_S = 12 * 60 * 60


def _signature(key: str, expires: int) -> str:
    return hmac.new(
        key.encode(), f"anjtv-admin:{expires}".encode(), hashlib.sha256
    ).hexdigest()


def new_session(now: float | None = None) -> str:
    key = os.environ["ANJTV_API_KEY"]
    expires = int((time.time() if now is None else now) + LIFETIME_S)
    return f"{expires}.{_signature(key, expires)}"


def is_valid(cookie: str | None, now: float | None = None) -> bool:
    key = os.environ.get("ANJTV_API_KEY")
    if not key or not cookie:
        return False
    expires_text, _, signature = cookie.partition(".")
    if not expires_text.isdigit() or int(expires_text) <= (
        time.time() if now is None else now
    ):
        return False
    return hmac.compare_digest(signature, _signature(key, int(expires_text)))
