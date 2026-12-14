"""[REQ-033][REQ-034][REQ-035] Invites: users, codes, expiry, resend, cancel, redemption and lockout."""

from datetime import timedelta

import pytest

from anjtv import db
from anjtv.access import invite_email, invites
from anjtv.access.tokens import hash_token
from anjtv.timeutil import utc_now


def _row(connection, invite_id):
    row = invites.get(connection, invite_id)
    assert row is not None
    return row


@pytest.fixture
def connection(tmp_path, monkeypatch):
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    monkeypatch.delenv("ANJTV_INVITE_LOCKOUT_MINUTES", raising=False)
    db.migrate()
    with db.transaction() as conn:
        yield conn


@pytest.mark.req("REQ-033")
def test_code_is_six_unambiguous_characters_and_only_hashed(connection):
    issued = invites.create(connection, "Friend@Example.com")
    assert len(issued.code) == 6 and set(issued.code) <= set(
        "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    )
    assert issued.invite["code_hash"] == hash_token(issued.code)
    assert issued.code not in str(dict(issued.invite))


@pytest.mark.req("REQ-033")
def test_expires_after_24_hours(connection):
    now = utc_now()
    issued = invites.create(connection, "a@example.com", now=now)
    assert invites.status_of(issued.invite, now + timedelta(hours=23)) == "pending"
    assert (
        invites.status_of(issued.invite, now + timedelta(hours=24, seconds=1))
        == "expired"
    )


@pytest.mark.req("REQ-033")
@pytest.mark.parametrize(
    "email", ["", "no-at-sign", "two@@example.com", "a@b", "x" * 250 + "@example.com"]
)
def test_malformed_address_refused(connection, email):
    with pytest.raises(invites.InviteError) as caught:
        invites.create(connection, email)
    assert caught.value.status == 422


@pytest.mark.req("REQ-033")
def test_second_pending_invite_refused_until_expired(connection):
    now = utc_now()
    invites.create(connection, "a@example.com", now=now)
    with pytest.raises(invites.InviteError) as caught:
        invites.create(connection, "A@EXAMPLE.COM", now=now)
    assert caught.value.status == 409
    invites.create(connection, "a@example.com", now=now + timedelta(hours=25))


@pytest.mark.req("REQ-033")
def test_resend_replaces_code_and_cancel_keeps_record(connection):
    issued = invites.create(connection, "a@example.com")
    again = invites.resend(connection, issued.invite["invite_id"])
    assert (
        again.invite["code_hash"] == hash_token(again.code) != hash_token(issued.code)
    )
    with pytest.raises(invites.InviteError) as caught:
        invites.redeem(connection, "a@example.com", issued.code, "10.0.0.2")
    assert caught.value.status == 400
    invites.cancel(connection, issued.invite["invite_id"])
    row = _row(connection, issued.invite["invite_id"])
    assert row["status"] == "cancelled"
    with pytest.raises(invites.InviteError) as caught:
        invites.resend(connection, issued.invite["invite_id"])
    assert caught.value.status == 409


@pytest.mark.req("REQ-033")
def test_send_failure_kept_and_resendable(connection):
    issued = invites.create(connection, "a@example.com")
    invites.record_send_failure(
        connection, issued.invite["invite_id"], "SMTP is not configured"
    )
    row = _row(connection, issued.invite["invite_id"])
    assert (
        invites.status_of(row) == "send_failed"
        and row["send_error"] == "SMTP is not configured"
    )
    assert (
        invites.resend(connection, issued.invite["invite_id"]).invite["status"]
        == "pending"
    )


@pytest.mark.req("REQ-033")
def test_email_holds_code_expiry_and_steps(monkeypatch):
    monkeypatch.setenv("ANJTV_LOCAL_TIMEZONE", "America/Edmonton")
    expires = utc_now() + timedelta(hours=24)
    message = invite_email.compose("friend@example.com", "ABC234", expires)
    body = message.get_content()
    assert message["To"] == "friend@example.com"
    assert "Email: friend@example.com\nInvite code: ABC234\n" in body
    assert "Send me a new code" in body
    assert "Z (" in body and "M" in body.split("expires at ")[1]


@pytest.mark.req("REQ-034")
def test_redeem_normalizes_and_records(connection):
    issued = invites.create(connection, "a@example.com")
    typed = f" {issued.code[:3].lower()}-{issued.code[3:]} "
    result = invites.redeem(connection, "A@Example.com", typed, "10.0.0.2")
    row = _row(connection, issued.invite["invite_id"])
    assert row["status"] == "redeemed" and row["device_id"] == result.device_id
    assert row["redeemed_address"] == "10.0.0.2" and row["redeemed_at"].endswith("Z")
    device = connection.execute(
        "SELECT * FROM anjtv_devices WHERE device_id = ?", (result.device_id,)
    ).fetchone()
    assert device["name"] == "a@example.com" and device["token_hash"] == hash_token(
        result.device_token
    )
    assert device["invite_id"] == issued.invite["invite_id"]
    assert device["user_id"] == issued.invite["user_id"] is not None


@pytest.mark.req("REQ-034")
def test_used_expired_cancelled_and_unknown_codes_refused_alike(connection):
    now = utc_now()
    used = invites.create(connection, "used@example.com", now=now)
    invites.redeem(connection, "used@example.com", used.code, "10.0.0.2", now=now)
    old = invites.create(connection, "old@example.com", now=now - timedelta(hours=25))
    cancelled = invites.create(connection, "gone@example.com", now=now)
    invites.cancel(connection, cancelled.invite["invite_id"])
    other = invites.create(connection, "other@example.com", now=now)
    answers = set()
    for email, code in (
        ("used@example.com", used.code),
        ("old@example.com", old.code),
        ("gone@example.com", cancelled.code),
        ("used@example.com", "ZZZZZZ"),
        ("used@example.com", "short"),
        ("used@example.com", "OOOOOO"),
        ("used@example.com", other.code),  # another user's code
        ("stranger@example.com", other.code),  # not a user
    ):
        with pytest.raises(invites.InviteError) as caught:
            invites.redeem(connection, email, code, "10.0.0.3", now=now)
        answers.add((caught.value.status, caught.value.title, caught.value.detail))
    assert len(answers) == 1 and next(iter(answers))[:2] == (
        400,
        "Email and code don't match",
    )


@pytest.mark.req("REQ-034")
def test_device_name_given_wins(connection):
    issued = invites.create(connection, "a@example.com")
    result = invites.redeem(
        connection, "a@example.com", issued.code, "10.0.0.2", device_name="Den TV"
    )
    name = connection.execute(
        "SELECT name FROM anjtv_devices WHERE device_id = ?", (result.device_id,)
    ).fetchone()[0]
    assert name == "Den TV"


def _fail(connection, address, now, times):
    for i in range(times):
        invites.record_failure(connection, address, now=now + timedelta(seconds=i))


@pytest.mark.req("REQ-034")
def test_five_failures_lock_the_address_for_the_window(connection):
    now = utc_now()
    issued = invites.create(connection, "a@example.com", now=now)
    _fail(connection, "10.0.0.9", now, 5)
    with pytest.raises(invites.InviteError) as caught:
        invites.redeem(
            connection,
            "a@example.com",
            issued.code,
            "10.0.0.9",
            now=now + timedelta(minutes=1),
        )
    wait = caught.value.retry_after_s
    assert caught.value.status == 429 and wait is not None and 0 < wait <= 15 * 60
    invites.redeem(
        connection,
        "a@example.com",
        issued.code,
        "10.0.0.8",
        now=now + timedelta(minutes=1),
    )  # others unaffected


@pytest.mark.req("REQ-034")
def test_lockout_ends_one_window_after_last_failure(connection):
    now = utc_now()
    issued = invites.create(connection, "a@example.com", now=now)
    _fail(connection, "10.0.0.9", now, 5)
    with pytest.raises(invites.InviteError):
        invites.redeem(
            connection,
            "a@example.com",
            issued.code,
            "10.0.0.9",
            now=now + timedelta(minutes=14),
        )
    invites.redeem(
        connection,
        "a@example.com",
        issued.code,
        "10.0.0.9",
        now=now + timedelta(minutes=15, seconds=10),
    )


@pytest.mark.req("REQ-034")
def test_four_failures_spread_out_do_not_lock(connection):
    now = utc_now()
    issued = invites.create(connection, "a@example.com", now=now)
    for minutes in (0, 10, 20, 30, 40):
        invites.record_failure(
            connection, "10.0.0.9", now=now + timedelta(minutes=minutes)
        )
    invites.redeem(
        connection,
        "a@example.com",
        issued.code,
        "10.0.0.9",
        now=now + timedelta(minutes=41),
    )


@pytest.mark.req("REQ-034")
def test_thirty_failures_overall_lock_everyone(connection):
    now = utc_now()
    issued = invites.create(connection, "a@example.com", now=now)
    for i in range(30):
        invites.record_failure(
            connection, f"10.0.1.{i}", now=now + timedelta(seconds=i)
        )
    with pytest.raises(invites.InviteError) as caught:
        invites.redeem(
            connection,
            "a@example.com",
            issued.code,
            "10.0.2.1",
            now=now + timedelta(minutes=2),
        )
    assert caught.value.status == 429


@pytest.mark.req("REQ-034")
def test_lockout_minutes_from_env(monkeypatch):
    monkeypatch.setenv("ANJTV_INVITE_LOCKOUT_MINUTES", "1")
    assert invites.lockout_window() == timedelta(minutes=1)
    monkeypatch.setenv("ANJTV_INVITE_LOCKOUT_MINUTES", "soon")
    assert invites.lockout_window() == timedelta(minutes=15)


@pytest.mark.req("REQ-035")
def test_invite_registers_the_user_once(connection):
    first = invites.create(connection, "Friend@Example.com")
    invites.cancel(connection, first.invite["invite_id"])
    second = invites.create(connection, "friend@example.com")
    assert first.invite["user_id"] == second.invite["user_id"]
    assert first.invite["source"] == "invite"
    assert connection.execute("SELECT COUNT(*) FROM anjtv_users").fetchone()[0] == 1


@pytest.mark.req("REQ-036")
def test_replace_for_retires_unused_codes(connection):
    issued = invites.create(connection, "a@example.com")
    user = connection.execute("SELECT * FROM anjtv_users").fetchone()
    fresh = invites.replace_for(connection, user)
    assert _row(connection, issued.invite["invite_id"])["status"] == "replaced"
    assert fresh.invite["source"] == "request"
    with pytest.raises(invites.InviteError):
        invites.redeem(connection, "a@example.com", issued.code, "10.0.0.2")
    invites.redeem(connection, "a@example.com", fresh.code, "10.0.0.2")
