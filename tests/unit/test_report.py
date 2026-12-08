"""[REQ-010][REQ-011] `anjtv-build --report`: commercial plays by type and dead air, from FS42's schedule."""

import datetime
import json
import sqlite3

import pytest

from anjtv.channels import report

req = pytest.mark.req
T0 = datetime.datetime(2026, 12, 6, 0, 0)


def _db(tmp_path, blocks):
    path = tmp_path / "s.db"
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TABLE liquid_blocks (station TEXT, start_time TIMESTAMP, "
            "end_time TIMESTAMP, plan_json TEXT)"
        )
        for station, start_min, end_min, plan in blocks:
            connection.execute(
                "INSERT INTO liquid_blocks VALUES (?, ?, ?, ?)",
                (
                    station,
                    str(T0 + datetime.timedelta(minutes=start_min)),
                    str(T0 + datetime.timedelta(minutes=end_min)),
                    json.dumps([{"path": p, "duration": d} for p, d in plan]),
                ),
            )
    return path


def _slot(*commercial_types, content=1680):
    return [("/c/content/show.mp4", content)] + [
        (f"/c/commercials/{t}--0--ad.mp4", 30) for t in commercial_types
    ]


@req("REQ-010")
def test_counts_plays_by_type_in_the_window(tmp_path):
    db = _db(
        tmp_path,
        [
            ("Two", 0, 30, _slot("80s", "80s", "toys", "toys")),
            ("Two", 30, 60, _slot("80s", "80s", "80s", "toys")),
            ("Two", 60, 90, _slot("cars", "cars", "cars", "cars")),
            ("Other", 0, 30, _slot("cars", "cars", "cars", "cars")),
        ],
    )
    result = report.channel_report(db, "Two", T0, T0 + datetime.timedelta(minutes=60))
    assert result == {
        "commercial_plays_by_type": {"80s": 5, "toys": 3},
        "gap_seconds": 0,
    }


@req("REQ-011")
def test_dead_air_inside_and_between_blocks(tmp_path):
    db = _db(
        tmp_path,
        [
            ("Two", 0, 30, _slot("80s", "80s", "80s")),  # 30 s short
            ("Two", 31, 60, _slot("80s", content=1710)),  # starts a minute late
            ("Two", 60, 90, _slot("80s", content=1767)),
        ],
    )  # 3 s short: FS42 tolerance
    result = report.channel_report(db, "Two", T0, T0 + datetime.timedelta(minutes=100))
    assert result["gap_seconds"] == 30 + 60 + 600


@req("REQ-011")
def test_no_schedule_is_all_dead_air(tmp_path):
    db = _db(tmp_path, [])
    assert (
        report.channel_report(db, "Two", T0, T0 + datetime.timedelta(hours=1))[
            "gap_seconds"
        ]
        == 3600
    )
