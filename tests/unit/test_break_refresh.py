"""[REQ-032][SPEC-004] Refresh breaks: filler entries re-pointed in place, timing untouched."""

import json
import sqlite3
from pathlib import Path

import pytest

from anjtv.channels import break_refresh

req = pytest.mark.req


def _entry(path: str, duration: float = 10.041667, kind: str = "commercial") -> dict:
    return {
        "path": path,
        "skip": 0,
        "duration": duration,
        "is_stream": False,
        "content_type": kind,
        "media_type": "video",
    }


@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    filler = tmp_path / "catalog" / "ch002" / "filler"
    filler.mkdir(parents=True)
    (filler / "commercial_placeholder.mp4").write_bytes(b"card")
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    for name in ("commercial_placeholder.mp4", "commercial_placeholder_long.mp4"):
        (runtime / name).write_bytes(b"card")
    return tmp_path


def _db(path: Path, blocks: list[tuple[str, list[dict]]]) -> Path:
    db = path / "anjtv.db"
    with sqlite3.connect(db) as connection:
        connection.execute(
            "CREATE TABLE liquid_blocks (id INTEGER PRIMARY KEY, station TEXT, start_time TEXT, plan_json TEXT)"
        )
        connection.executemany(
            "INSERT INTO liquid_blocks (station, start_time, plan_json) VALUES (?, ?, ?)",
            [
                (station, f"2026-12-13T{i:02d}:00:00", json.dumps(plan))
                for i, (station, plan) in enumerate(blocks)
            ],
        )
    return db


def _plans(db: Path) -> list[list[dict]]:
    with sqlite3.connect(db) as connection:
        return [
            json.loads(p)
            for (p,) in connection.execute(
                "SELECT plan_json FROM liquid_blocks ORDER BY id"
            )
        ]


@req("REQ-032")
def test_filler_and_runtime_static_become_the_placeholder_keeping_timing(state):
    old = str(state / "catalog" / "ch002" / "filler" / "static.mp4")
    show = str(state / "catalog" / "ch002" / "content" / "Roseanne - S07E11.mkv")
    plan = [
        _entry(show, 264.192, "feature"),
        _entry(old, kind="bump"),
        _entry(old),
        _entry("runtime/static_long.mp4", 37.5),
    ]
    db = _db(state, [("Sitcom Gold", plan)])
    assert break_refresh.refresh_breaks(db) == {"Sitcom Gold": 3}
    [after] = _plans(db)
    assert [e["path"] for e in after] == [
        show,
        str(state / "catalog" / "ch002" / "filler" / "commercial_placeholder.mp4"),
        str(state / "catalog" / "ch002" / "filler" / "commercial_placeholder.mp4"),
        "runtime/commercial_placeholder_long.mp4",
    ]
    # Only the path changes: skip, duration and kind stay, so nothing on the schedule moves.
    for before, now in zip(plan, after, strict=True):
        assert {k: v for k, v in before.items() if k != "path"} == {
            k: v for k, v in now.items() if k != "path"
        }


@req("REQ-032")
def test_nothing_changes_without_the_new_clip(state):
    (state / "catalog" / "ch002" / "filler" / "commercial_placeholder.mp4").unlink()
    old = str(state / "catalog" / "ch002" / "filler" / "static.mp4")
    db = _db(state, [("Sitcom Gold", [_entry(old)])])
    assert break_refresh.refresh_breaks(db) == {"Sitcom Gold": 0}
    assert _plans(db)[0][0]["path"] == old


@req("REQ-032")
def test_other_files_named_static_are_left_alone(state):
    content = str(
        state / "catalog" / "ch002" / "content" / "static.mp4"
    )  # an episode that happens to be called that
    db = _db(state, [("Sitcom Gold", [_entry(content, 1300.0, "feature")])])
    assert break_refresh.refresh_breaks(db) == {"Sitcom Gold": 0}
    assert _plans(db)[0][0]["path"] == content


@req("REQ-032")
def test_counts_each_station_and_a_second_refresh_changes_nothing(state):
    old = str(state / "catalog" / "ch002" / "filler" / "static.mp4")
    db = _db(
        state,
        [
            ("Sitcom Gold", [_entry(old)]),
            ("Sitcom Gold", [_entry(old)]),
            ("Star Trek", []),
        ],
    )
    assert break_refresh.refresh_breaks(db) == {"Sitcom Gold": 2, "Star Trek": 0}
    assert break_refresh.refresh_breaks(db) == {"Sitcom Gold": 0, "Star Trek": 0}


@req("REQ-032")
def test_a_failure_leaves_the_schedule_as_it_was(state, monkeypatch):
    old = str(state / "catalog" / "ch002" / "filler" / "static.mp4")
    db = _db(state, [("Sitcom Gold", [_entry(old)]), ("Star Trek", [{"bad": "entry"}])])
    real = break_refresh.repoint
    calls = []

    def failing(plan, swap):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("disk full")
        return real(plan, swap)

    monkeypatch.setattr(break_refresh, "repoint", failing)
    with pytest.raises(RuntimeError):
        break_refresh.refresh_breaks(db)
    assert _plans(db)[0][0]["path"] == old


@req("REQ-032")
def test_run_links_the_placeholder_then_repoints(state):
    filler = state / "catalog" / "ch002" / "filler"
    (filler / "commercial_placeholder.mp4").unlink()
    (filler / "static.mp4").symlink_to(
        state / "runtime" / "commercial_placeholder.mp4"
    )  # stands in for static
    old = str(filler / "static.mp4")
    db = _db(state, [("Sitcom Gold", [_entry(old)])])
    summary = break_refresh.run([2], state / "catalog", db)
    assert summary == {
        "mode": "breaks",
        "entries_repointed": {"Sitcom Gold": 1},
        "total": 1,
    }
    assert [p.name for p in filler.iterdir()] == ["commercial_placeholder.mp4"]
