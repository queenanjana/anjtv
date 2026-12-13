"""Send invite emails over SMTP with TLS (REQ-033).

Settings come from the env file (REQ-003): `ANJTV_SMTP_HOST`, `ANJTV_SMTP_PORT` (587 STARTTLS by
default, 465 implicit TLS), `ANJTV_SMTP_USERNAME`, `ANJTV_SMTP_PASSWORD` and `ANJTV_SMTP_FROM`.
The server's certificate is always verified against the system trust store (`SSL_CERT_FILE`
points staging at its own CA); a server that offers no TLS is refused rather than sent the
password in the clear.
"""

from __future__ import annotations

import os
import smtplib
import ssl
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Any

from anjtv.settings import redact

DEFAULT_PORT = 587
IMPLICIT_TLS_PORT = 465
TIMEOUT_S = 15.0  # smtplib uses one socket timeout for connect and every read


class MailError(Exception):
    """Sending failed; the message names the cause and never holds a secret."""


@dataclass(frozen=True)
class SmtpSettings:
    host: str
    port: int
    username: str
    password: str
    sender: str


def settings_from_env(environ: Mapping[str, str] | None = None) -> SmtpSettings:
    env = os.environ if environ is None else environ
    missing = [
        name for name in ("ANJTV_SMTP_HOST", "ANJTV_SMTP_FROM") if not env.get(name)
    ]
    if missing:
        raise MailError("SMTP is not configured: set " + ", ".join(missing))
    username, password = (
        env.get("ANJTV_SMTP_USERNAME", ""),
        env.get("ANJTV_SMTP_PASSWORD", ""),
    )
    if bool(username) != bool(password):
        raise MailError(
            "set both ANJTV_SMTP_USERNAME and ANJTV_SMTP_PASSWORD, or neither"
        )
    port_text = env.get("ANJTV_SMTP_PORT") or str(DEFAULT_PORT)
    if not port_text.isdigit() or not 0 < int(port_text) < 65536:
        raise MailError("ANJTV_SMTP_PORT must be a port number, e.g. 587 or 465")
    return SmtpSettings(
        env["ANJTV_SMTP_HOST"],
        int(port_text),
        username,
        password,
        env["ANJTV_SMTP_FROM"],
    )


SmtpFactory = Callable[..., Any]


def send(
    message: EmailMessage,
    settings: SmtpSettings,
    smtp: SmtpFactory = smtplib.SMTP,
    smtp_ssl: SmtpFactory = smtplib.SMTP_SSL,
) -> None:
    """Send `message` from the configured sender; raise MailError on any failure."""
    message["From"] = settings.sender
    context = ssl.create_default_context()
    try:
        if settings.port == IMPLICIT_TLS_PORT:
            client = smtp_ssl(
                settings.host, settings.port, timeout=TIMEOUT_S, context=context
            )
        else:
            client = smtp(settings.host, settings.port, timeout=TIMEOUT_S)
        with client:
            if settings.port != IMPLICIT_TLS_PORT:
                client.ehlo()
                if not client.has_extn("starttls"):
                    raise MailError(
                        f"{settings.host} does not offer STARTTLS; refusing to send without TLS"
                    )
                client.starttls(context=context)
                client.ehlo()
            if settings.username:
                client.login(settings.username, settings.password)
            client.send_message(message)
    except MailError:
        raise
    except (OSError, smtplib.SMTPException) as exc:
        reason = redact(str(exc), [settings.password] if settings.password else [])
        raise MailError(
            f"sending through {settings.host}:{settings.port} failed: {type(exc).__name__}: {reason}"
        ) from exc
