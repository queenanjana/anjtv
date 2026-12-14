"""[REQ-031] Move breaks to cue points in the built schedule, keeping every program's times."""

import datetime
import json
import os
import sqlite3

import pytest

from anjtv.channels import move_breaks

NOW = datetime.datetime(2026, 12, 14, 18, 0)
EPISODE = "/catalog/ch003/content/e1.mkv"


def _feature(skip, duration, path=EPISODE):
    return {
        "path": path,
        "skip": skip,
        "duration": duration,
        "is_stream": False,
        "content_type": "feature",
        "media_type": "video",
    }


def _ad(name, duration=60):
    return {
        "path": f"/catalog/ch003/filler/{name}.mp4",
        "skip": 0,
        "duration": duration,
        "is_stream": False,
        "content_type": "bump",
        "media_type": "video",
    }


def _even_plan():
    """A 1,500 s episode in three even pieces, two breaks, and an end bump."""
    return [
        _feature(0, 500),
        _ad("a"),
        _feature(500, 500),
        _ad("b"),
        _ad("c"),
        _feature(1000, 500),
        _ad("end"),
    ]


def _cuts(plan):
    return [e["skip"] for e in plan if e["content_type"] == "feature"][1:]


def _length(plan):
    return sum(e["duration"] for e in plan)


@pytest.mark.req("REQ-031")
def test_breaks_move_to_cue_points_with_the_same_clips_and_length():
    plan = _even_plan()
    new = move_breaks.recut(plan, [420_000, 1_100_000])
    assert new is not None
    assert _cuts(new) == [420.0, 1100.0]
    assert [e["path"] for e in new if e["content_type"] != "feature"] == [
        e["path"] for e in plan if e["content_type"] != "feature"
    ]
    assert _length(new) == pytest.approx(_length(plan))
    assert new[-1]["path"].endswith("end.mp4")


@pytest.mark.req("REQ-031")
def test_more_cue_points_than_breaks_are_picked_by_time():
    new = move_breaks.recut(
        _even_plan(), [100_000, 480_000, 520_000, 990_000, 1_400_000]
    )
    assert _cuts(new) == [480.0, 990.0]


@pytest.mark.req("REQ-031")
def test_fewer_cue_points_join_breaks_into_longer_ones():
    plan = [
        _feature(0, 400),
        _ad("a"),
        _feature(400, 400),
        _ad("b"),
        _feature(800, 400),
        _ad("c"),
        _feature(1200, 300),
    ]
    new = move_breaks.recut(plan, [700_000])
    assert new is not None
    assert _cuts(new) == [700.0]
    breaks = [
        e["path"].rsplit("/", 1)[1] for e in new if e["content_type"] != "feature"
    ]
    assert breaks == ["a.mp4", "b.mp4", "c.mp4"]
    assert _length(new) == pytest.approx(_length(plan))


@pytest.mark.req("REQ-031")
def test_nothing_to_change():
    assert move_breaks.recut(_even_plan(), []) is None
    assert move_breaks.recut(_even_plan(), [500_000, 1_000_000]) is None
    assert move_breaks.recut([_feature(0, 1500), _ad("a")], [700_000]) is None
    clips = [_feature(0, 300, "/c/1.mkv"), _ad("a"), _feature(0, 300, "/c/2.mkv")]
    assert move_breaks.recut(clips, [100_000]) is None


def _db(tmp_path, blocks):
    path = tmp_path / "anjtv.db"
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TABLE liquid_blocks (id INTEGER PRIMARY KEY, station TEXT, start_time TEXT,"
            " end_time TEXT, plan_json TEXT)"
        )
        for start, plan in blocks:
            connection.execute(
                "INSERT INTO liquid_blocks (station, start_time, end_time, plan_json) VALUES ('Star Trek', ?, ?, ?)",
                (
                    str(start),
                    str(start + datetime.timedelta(minutes=30)),
                    json.dumps(plan),
                ),
            )
    return path


def _plans(path):
    with sqlite3.connect(path) as connection:
        return [
            json.loads(p)
            for (p,) in connection.execute(
                "SELECT plan_json FROM liquid_blocks ORDER BY id"
            )
        ]


@pytest.mark.req("REQ-031")
def test_only_programs_not_yet_started_move(tmp_path):
    on_air = NOW - datetime.timedelta(minutes=10)
    later = NOW + datetime.timedelta(minutes=20)
    path = _db(tmp_path, [(on_air, _even_plan()), (later, _even_plan())])
    cues = {os.path.realpath(EPISODE): [420_000, 1_100_000]}
    assert move_breaks.move_breaks(path, cues, NOW) == {"Star Trek": 1}
    current, upcoming = _plans(path)
    assert _cuts(current) == [500, 1000]
    assert _cuts(upcoming) == [420.0, 1100.0]


@pytest.mark.req("REQ-031")
def test_items_without_cue_points_stay(tmp_path):
    path = _db(tmp_path, [(NOW + datetime.timedelta(hours=1), _even_plan())])
    assert move_breaks.move_breaks(path, {}, NOW) == {"Star Trek": 0}
    assert _plans(path) == [_even_plan()]
