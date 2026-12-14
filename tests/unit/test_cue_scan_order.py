"""[REQ-038] Cue scans take scheduled items first, soonest airing first, then newest first."""

import datetime
import json
import os
import sqlite3

import pytest

from anjtv.cues import order

NOW = datetime.datetime(2026, 12, 14, 18, 0)


def _schedule(connection, blocks):
    connection.execute(
        "CREATE TABLE liquid_blocks (id INTEGER PRIMARY KEY, station TEXT, start_time TEXT,"
        " end_time TEXT, plan_json TEXT)"
    )
    for start, path, kind in blocks:
        end = start + datetime.timedelta(minutes=30)
        plan = [{"path": path, "content_type": kind, "duration": 600}]
        connection.execute(
            "INSERT INTO liquid_blocks (station, start_time, end_time, plan_json) VALUES ('x', ?, ?, ?)",
            (str(start), str(end), json.dumps(plan)),
        )


@pytest.mark.req("REQ-038")
def test_scheduled_paths_resolve_links_and_keep_the_first_airing(tmp_path):
    real = tmp_path / "show" / "e1.mkv"
    real.parent.mkdir()
    real.write_bytes(b"x")
    link = tmp_path / "catalog" / "e1.mkv"
    link.parent.mkdir()
    os.symlink(real, link)
    connection = sqlite3.connect(":memory:")
    _schedule(
        connection,
        [
            (NOW + datetime.timedelta(hours=5), str(link), "feature"),
            (NOW + datetime.timedelta(hours=1), str(link), "feature"),
            (NOW + datetime.timedelta(hours=2), "/filler/bump.mp4", "bump"),
            (NOW + datetime.timedelta(days=8), "/tv/later.mkv", "feature"),
            (NOW - datetime.timedelta(hours=3), "/tv/past.mkv", "feature"),
        ],
    )
    assert order.scheduled_paths(connection, NOW) == {
        os.path.realpath(real): str(NOW + datetime.timedelta(hours=1))
    }


@pytest.mark.req("REQ-038")
def test_no_schedule_table_means_nothing_scheduled():
    assert order.scheduled_paths(sqlite3.connect(":memory:"), NOW) == {}


@pytest.mark.req("REQ-038")
def test_scheduled_first_by_airing_then_newest_first():
    items = [(1, "/tv/a.mkv"), (2, "/tv/b.mkv"), (3, "/tv/c.mkv"), (4, "/movies/d.mkv")]
    scheduled = {"/tv/b.mkv": "2026-12-14 21:00:00", "/tv/a.mkv": "2026-12-14 19:00:00"}
    assert [i for i, _ in order.prioritize(items, scheduled)] == [1, 2, 4, 3]
