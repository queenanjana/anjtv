"""[REQ-033][REQ-034][SPEC-005] Read invite emails caught by the staging SMTP sink.

Staging runs a fake SMTP server (like the fake Plex) that saves every message it accepts as a
`.eml` file in ACCEPTANCE_MAILBOX_DIR on the backend host, adds an `X-Fake-Smtp-Tls: yes|no`
header saying whether the session used TLS, and refuses recipients at `@smtp-reject.example`.
"""

import email
import os
import re
import time
import uuid
from email.message import Message

CODE_LINE = re.compile(r"^Invite code: ([A-HJ-NP-Z2-9]{6})$", re.MULTILINE)
REJECTED_DOMAIN = "smtp-reject.example"


def unique_address(domain: str = "example.com") -> str:
    return f"acceptance-{uuid.uuid4().hex[:10]}@{domain}"


def _mailbox_dir() -> str:
    value = os.environ.get("ACCEPTANCE_MAILBOX_DIR")
    assert value, "ACCEPTANCE_MAILBOX_DIR is not set"
    return value.rstrip("/")


def messages_to(cli, address: str) -> list[Message]:
    """Every message sent to `address`, oldest first."""
    listing = cli("sh", "-c", f'grep -l -i -F "To: {address}" "{_mailbox_dir()}"/*.eml 2>/dev/null | sort').stdout
    return [email.message_from_string(cli("cat", path).stdout) for path in listing.split()]


def wait_for_messages(cli, address: str, count: int, timeout_s: float = 30) -> list[Message]:
    deadline = time.monotonic() + timeout_s
    while True:
        found = messages_to(cli, address)
        if len(found) >= count or time.monotonic() > deadline:
            assert len(found) >= count, f"expected {count} message(s) to {address}, got {len(found)}"
            return found
        time.sleep(1)


def code_in(message: Message) -> str:
    body = message.get_payload(decode=True)
    text = body.decode() if isinstance(body, bytes) else str(message.get_payload())
    match = CODE_LINE.search(text)
    assert match, "no 'Invite code:' line in the email"
    return match.group(1)


def latest_code(cli, address: str, count: int = 1) -> str:
    return code_in(wait_for_messages(cli, address, count)[-1])


def wait_out_lockout() -> None:
    """Let failed redemptions age out (staging sets ANJTV_INVITE_LOCKOUT_MINUTES=1)."""
    time.sleep(int(os.environ.get("ACCEPTANCE_INVITE_LOCKOUT_S", "61")))
