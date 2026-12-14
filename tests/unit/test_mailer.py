"""[REQ-033] Invite mail: SMTP settings, TLS always, timeouts, no secret in errors."""

import smtplib
from email.message import EmailMessage

import pytest

from anjtv.access import mailer

ENV = {
    "ANJTV_SMTP_HOST": "smtp.example.com",
    "ANJTV_SMTP_FROM": "anjtv <tv@example.com>",
    "ANJTV_SMTP_USERNAME": "tv@example.com",
    "ANJTV_SMTP_PASSWORD": "pw-not-for-logs",
}


class FakeSmtp:
    """Stands in for smtplib.SMTP / SMTP_SSL and records what was asked of it."""

    def __init__(
        self, host, port, timeout=None, context=None, starttls=True, fail_login=False
    ):
        self.host, self.port, self.timeout, self.context = host, port, timeout, context
        self.offers_starttls, self.fail_login = starttls, fail_login
        self.calls: list[str] = []
        self.sent: list[EmailMessage] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.calls.append("quit")

    def ehlo(self):
        self.calls.append("ehlo")

    def has_extn(self, name):
        return name == "starttls" and self.offers_starttls

    def starttls(self, context=None):
        self.calls.append("starttls")
        self.context = context

    def login(self, username, password):
        self.calls.append("login")
        if self.fail_login:
            raise smtplib.SMTPAuthenticationError(
                535, f"bad credentials for {password}".encode()
            )

    def send_message(self, message):
        self.calls.append("send")
        self.sent.append(message)


def _factory(made, **options):
    def make(host, port, timeout=None, context=None):
        client = FakeSmtp(host, port, timeout, context, **options)
        made.append(client)
        return client

    return make


def _message():
    message = EmailMessage()
    message["To"] = "friend@example.com"
    message.set_content("hi")
    return message


@pytest.mark.req("REQ-033")
def test_settings_need_host_and_sender():
    with pytest.raises(mailer.MailError, match="ANJTV_SMTP_HOST, ANJTV_SMTP_FROM"):
        mailer.settings_from_env({})
    settings = mailer.settings_from_env(ENV)
    assert settings.port == 587 and settings.username == "tv@example.com"


@pytest.mark.req("REQ-033")
def test_settings_refuse_half_a_login_and_bad_port():
    with pytest.raises(mailer.MailError, match="both"):
        mailer.settings_from_env({**ENV, "ANJTV_SMTP_PASSWORD": ""})
    with pytest.raises(mailer.MailError, match="port"):
        mailer.settings_from_env({**ENV, "ANJTV_SMTP_PORT": "smtp"})


@pytest.mark.req("REQ-033")
def test_starttls_before_login_with_verified_context():
    made: list[FakeSmtp] = []
    mailer.send(
        _message(),
        mailer.settings_from_env(ENV),
        smtp=_factory(made),
        smtp_ssl=_factory([]),
    )
    client = made[0]
    assert client.calls[:4] == ["ehlo", "starttls", "ehlo", "login"]
    assert (
        client.context.verify_mode.name == "CERT_REQUIRED"
        and client.context.check_hostname
    )
    assert client.timeout == mailer.TIMEOUT_S
    assert client.sent[0]["From"] == "anjtv <tv@example.com>"


@pytest.mark.req("REQ-033")
def test_port_465_uses_implicit_tls():
    made: list[FakeSmtp] = []
    mailer.send(
        _message(),
        mailer.settings_from_env({**ENV, "ANJTV_SMTP_PORT": "465"}),
        smtp=_factory([]),
        smtp_ssl=_factory(made),
    )
    assert (
        made[0].context is not None
        and "starttls" not in made[0].calls
        and "send" in made[0].calls
    )


@pytest.mark.req("REQ-033")
def test_server_without_starttls_is_refused():
    made: list[FakeSmtp] = []
    with pytest.raises(mailer.MailError, match="STARTTLS"):
        mailer.send(
            _message(),
            mailer.settings_from_env(ENV),
            smtp=_factory(made, starttls=False),
        )
    assert "login" not in made[0].calls and "send" not in made[0].calls


@pytest.mark.req("REQ-033", "REQ-003")
def test_errors_name_the_cause_but_not_the_password():
    with pytest.raises(mailer.MailError) as caught:
        mailer.send(
            _message(),
            mailer.settings_from_env(ENV),
            smtp=_factory([], fail_login=True),
        )
    text = str(caught.value)
    assert "SMTPAuthenticationError" in text and "smtp.example.com" in text
    assert "pw-not-for-logs" not in text
