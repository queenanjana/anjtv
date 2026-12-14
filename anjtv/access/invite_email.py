"""The code email (REQ-033, REQ-036): the email and code to type, the expiry, and how on the TV."""

from __future__ import annotations

import os
from datetime import datetime
from email.message import EmailMessage
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from anjtv.timeutil import utc_stamp

SUBJECT = "You're invited to anjtv"


def _local_time(when: datetime) -> str | None:
    """`when` in ANJTV_LOCAL_TIMEZONE, for people who don't think in UTC; None when it is unset."""
    name = os.environ.get("ANJTV_LOCAL_TIMEZONE", "")
    if not name or name == "UTC":
        return None
    try:
        zone = ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return None
    return when.astimezone(zone).strftime("%Y-%m-%d %H:%M %Z")


def compose(to: str, code: str, expires_at: datetime) -> EmailMessage:
    local = _local_time(expires_at)
    expiry = utc_stamp(expires_at) + (f" ({local})" if local else "")
    message = EmailMessage()
    message["To"] = to
    message["Subject"] = SUBJECT
    message.set_content(
        "Hello,\n\n"
        "You're invited to watch anjtv, a 90s-style TV service.\n\n"
        f"Email: {to}\n"
        f"Invite code: {code}\n\n"
        f"The code works once, for one TV, and expires at {expiry}.\n\n"
        "To set up your TV:\n"
        "1. Install and open the anjtv app on your Google TV.\n"
        "2. Press OK to accept the server address.\n"
        "3. Type your email and the code above, then choose Sign in.\n\n"
        'If the code has expired, type just your email and choose "Send me a new code".\n'
    )
    return message
