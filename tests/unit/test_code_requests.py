"""[REQ-036] New codes on request: neutral answers, replaced codes, per-email and per-address limits."""

from datetime import timedelta

import pytest

from anjtv import db
from anjtv.access import code_requests, invites, users
from anjtv.timeutil import utc_now


@pytest.fixture
def connection(tmp_path, monkeypatch):
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    monkeypatch.delenv("ANJTV_CODE_REQUEST_WINDOW_MINUTES", raising=False)
    db.migrate()
    with db.transaction() as conn:
        yield conn


@pytest.mark.req("REQ-036")
def test_unknown_email_gets_nothing_but_is_counted(connection):
    assert code_requests.request(connection, "nobody@example.com", "10.0.0.1") is None
    assert (
        connection.execute("SELECT COUNT(*) FROM anjtv_code_requests").fetchone()[0]
        == 1
    )


@pytest.mark.req("REQ-036")
def test_registered_email_gets_a_code_replacing_the_unused_one(connection):
    users.add(connection, "a@example.com")
    first = code_requests.request(connection, "A@example.com", "10.0.0.1")
    second = code_requests.request(connection, "a@example.com", "10.0.0.1")
    assert first is not None and second is not None
    old = invites.get(connection, first.invite["invite_id"])
    assert old is not None and old["status"] == "replaced"
    assert (
        second.invite["source"] == "request"
        and second.invite["email"] == "a@example.com"
    )


@pytest.mark.req("REQ-036")
def test_three_codes_an_hour_per_email_then_silence(connection):
    users.add(connection, "a@example.com")
    now = utc_now()
    sent = [
        code_requests.request(
            connection, "a@example.com", f"10.0.0.{i}", now=now + timedelta(minutes=i)
        )
        for i in range(4)
    ]
    assert [s is not None for s in sent] == [True, True, True, False]
    later = now + timedelta(hours=1, seconds=1)
    assert (
        code_requests.request(connection, "a@example.com", "10.0.0.9", now=later)
        is not None
    )


@pytest.mark.req("REQ-036")
def test_ten_requests_an_hour_per_address_then_429(connection):
    now = utc_now()
    for i in range(10):
        code_requests.request(
            connection, f"x{i}@example.com", "10.0.0.1", now=now + timedelta(seconds=i)
        )
    with pytest.raises(invites.InviteError) as caught:
        code_requests.request(
            connection, "y@example.com", "10.0.0.1", now=now + timedelta(minutes=5)
        )
    wait = caught.value.retry_after_s
    assert caught.value.status == 429 and wait is not None and 0 < wait <= 3600
    assert (
        code_requests.request(connection, "y@example.com", "10.0.0.2", now=now) is None
    )


@pytest.mark.req("REQ-036", "REQ-037")
def test_signed_in_request_is_told_when_the_limit_is_reached(connection):
    user = users.add(connection, "a@example.com")
    for _ in range(3):
        code_requests.request_for_user(connection, user)
    with pytest.raises(invites.InviteError) as caught:
        code_requests.request_for_user(connection, user)
    assert caught.value.status == 429 and caught.value.retry_after_s


@pytest.mark.req("REQ-036")
def test_window_from_env(monkeypatch):
    monkeypatch.setenv("ANJTV_CODE_REQUEST_WINDOW_MINUTES", "1")
    assert code_requests.window() == timedelta(minutes=1)
    monkeypatch.setenv("ANJTV_CODE_REQUEST_WINDOW_MINUTES", "soon")
    assert code_requests.window() == timedelta(hours=1)
