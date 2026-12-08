"""[REQ-008] Schedules are kept at least 7 days ahead; slot length maps to FS42."""

import datetime

import pytest

from anjtv.channels import stations
from anjtv.channels.schema import Channel
from anjtv.fs42_runner import days_to_add

NOW = datetime.datetime(2026, 12, 6, 9, 30)


@pytest.mark.req("REQ-008")
def test_new_schedule_covers_seven_days_from_midnight():
    added = days_to_add(None, NOW, 7)
    midnight = NOW.replace(hour=0, minute=30 - 30)
    assert midnight + datetime.timedelta(days=added) >= NOW + datetime.timedelta(days=7)


@pytest.mark.req("REQ-008")
@pytest.mark.parametrize(
    "end_offset_hours, expected",
    [(24 * 7 + 1, 0), (24 * 6, 1), (24 * 2 + 5, 5), (-48, 9)],
)
def test_extension_tops_up_to_horizon(end_offset_hours, expected):
    end = NOW + datetime.timedelta(hours=end_offset_hours)
    added = days_to_add(end, NOW, 7)
    assert added == expected
    assert end + datetime.timedelta(days=added) >= NOW + datetime.timedelta(days=7)


@pytest.mark.req("REQ-008")
@pytest.mark.parametrize("slot", [15, 30, 60])
def test_slot_minutes_is_fs42_schedule_increment(slot, tmp_path):
    conf = stations.station_conf(Channel(2, "A", slot_minutes=slot), tmp_path)[
        "station_conf"
    ]
    assert conf["schedule_increment"] == slot


@pytest.mark.req("REQ-008")
def test_orphan_schedules_removed(tmp_path):
    import sqlite3

    from anjtv.fs42_runner import _drop_orphan_schedules

    path = tmp_path / "a.db"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE liquid_blocks (station TEXT)")
        connection.executemany(
            "INSERT INTO liquid_blocks VALUES (?)", [("Kept",), ("Gone",), ("Gone",)]
        )
    _drop_orphan_schedules(str(path), {"Kept"})
    with sqlite3.connect(path) as connection:
        assert [
            r[0] for r in connection.execute("SELECT station FROM liquid_blocks")
        ] == ["Kept"]
