"""[REQ-038] The cue-scan budget: console, then env file, then 240 minutes; 0-1440 whole minutes."""

import pytest

from anjtv import db
from anjtv.cues import budget


@pytest.fixture
def connection(tmp_path, monkeypatch):
    monkeypatch.delenv("ANJTV_CUE_SCAN_MAX_MINUTES", raising=False)
    path = tmp_path / "anjtv.db"
    db.migrate(path)
    with db.connect(path) as c:
        yield c


@pytest.mark.req("REQ-038")
def test_default_is_four_hours(connection):
    assert budget.current(connection) == budget.Budget(240, "default")


@pytest.mark.req("REQ-038")
@pytest.mark.parametrize("raw", ["abc", "-5", "5000"])
def test_bad_env_value_is_ignored(connection, monkeypatch, raw):
    monkeypatch.setenv("ANJTV_CUE_SCAN_MAX_MINUTES", raw)
    assert budget.current(connection).source == "default"


@pytest.mark.req("REQ-038")
def test_console_value_wins_and_can_be_changed(connection, monkeypatch):
    monkeypatch.setenv("ANJTV_CUE_SCAN_MAX_MINUTES", "30")
    assert budget.current(connection) == budget.Budget(30, "env")
    budget.save(connection, 0)
    assert budget.current(connection) == budget.Budget(0, "console")
    budget.save(connection, 90)
    assert budget.current(connection) == budget.Budget(90, "console")


@pytest.mark.req("REQ-038")
@pytest.mark.parametrize("value", [-1, 1441, 2.5, "60", True, None])
def test_invalid_values_are_refused(connection, value):
    assert not budget.valid(value)
    with pytest.raises(ValueError):
        budget.save(connection, value)
    assert budget.current(connection).source == "default"
