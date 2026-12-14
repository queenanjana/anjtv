"""[REQ-013][REQ-008] A kept schedule follows the catalogue when a rebuild renumbers it."""

import json
import sqlite3
from pathlib import Path

import pytest

from anjtv.channels import content_ids

req = pytest.mark.req

EPISODE = "/var/lib/anjtv/catalog/ch002/content/Golden Girls - S07E06.mkv"
PART_TWO = "/var/lib/anjtv/catalog/ch002/content/Golden Girls - S07E07.mkv"
AD = "/var/lib/anjtv/catalog/ch002/commercials/ad.mp4"


def _entry(path: str, kind: str = "feature") -> dict:
    return {"path": path, "skip": 0, "duration": 600.0, "content_type": kind}


def _db(tmp_path: Path) -> Path:
    db = tmp_path / "anjtv.db"
    with sqlite3.connect(db) as connection:
        connection.execute(
            "CREATE TABLE catalog_entries (id INTEGER PRIMARY KEY, station TEXT, path TEXT, tag TEXT)"
        )
        connection.execute(
            "CREATE TABLE liquid_blocks (id INTEGER PRIMARY KEY, station TEXT, "
            "content_json TEXT, plan_json TEXT)"
        )
    return db


def _catalogue(db: Path, rows: list[tuple[int, str, str, str]]) -> None:
    with sqlite3.connect(db) as connection:
        connection.executemany(
            "INSERT INTO catalog_entries (id, station, path, tag) VALUES (?, ?, ?, ?)",
            rows,
        )


def _block(db: Path, station: str, content: object, plan: list[dict]) -> None:
    with sqlite3.connect(db) as connection:
        connection.execute(
            "INSERT INTO liquid_blocks (station, content_json, plan_json) VALUES (?, ?, ?)",
            (station, json.dumps(content), json.dumps(plan)),
        )


def _contents(db: Path) -> list[object]:
    with sqlite3.connect(db) as connection:
        return [
            json.loads(c)
            for (c,) in connection.execute(
                "SELECT content_json FROM liquid_blocks ORDER BY id"
            )
        ]


@req("REQ-013")
def test_renumbered_catalogue_repoints_block_by_program_path(tmp_path):
    db = _db(tmp_path)
    # The rebuild left the file under a new ID; the block still names the old one (10639).
    _catalogue(
        db,
        [
            (12422, "Sitcom Gold", EPISODE, "content"),
            (12500, "Sitcom Gold", AD, "commercials"),
        ],
    )
    _block(db, "Sitcom Gold", 10639, [_entry(AD, "commercial"), _entry(EPISODE)])
    assert content_ids.repoint_content(db, "Sitcom Gold") == 1
    assert _contents(db) == [12422]


@req("REQ-013")
def test_list_content_keeps_its_shape_and_order(tmp_path):
    db = _db(tmp_path)
    _catalogue(db, [(20, "A", PART_TWO, "content"), (21, "A", EPISODE, "content")])
    _block(
        db,
        "A",
        [1, 2],
        [_entry(EPISODE), _entry(AD, "commercial"), _entry(PART_TWO), _entry(EPISODE)],
    )
    content_ids.repoint_content(db, "A")
    assert _contents(db) == [[21, 20]]


@req("REQ-013")
def test_blocks_with_current_ids_or_no_catalogued_program_are_left_alone(tmp_path):
    db = _db(tmp_path)
    _catalogue(db, [(5, "A", EPISODE, "content"), (6, "B", PART_TWO, "content")])
    _block(db, "A", 5, [_entry(PART_TWO)])  # still valid: not touched
    _block(db, "A", 99, [_entry("/gone.mkv")])  # nothing to point at: kept
    _block(db, "A", 98, [_entry(PART_TWO)])  # that file is catalogued for B only
    assert content_ids.repoint_content(db, "A") == 0
    assert _contents(db) == [5, 99, 98]


@req("REQ-013")
def test_other_stations_untouched(tmp_path):
    db = _db(tmp_path)
    _catalogue(db, [(7, "A", EPISODE, "content"), (8, "B", EPISODE, "content")])
    _block(db, "A", 1, [_entry(EPISODE)])
    _block(db, "B", 2, [_entry(EPISODE)])
    content_ids.repoint_content(db, "A")
    assert _contents(db) == [7, 2]
