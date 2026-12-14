"""[REQ-038][SPEC-003] Cue-point scan and storage.

Change history
2026-12-14T18:30:00.000Z SPEC-003-UC-003-T03 (REQ-038): pending marker removed; the media-item list
  is read from `media_items` (the endpoint's existing key), not `items`.
"""
import json

import pytest

from tests.acceptance.cue_points.conftest import (
    BLACK_SILENCE_CUES_S,
    CHAPTER_CUES_S,
    DARK_SCENE_WITH_SOUND_S,
    close_to,
)

pytestmark = [pytest.mark.spec("SPEC-003")]


def _matches(times_ms, expected_s):
    return len(times_ms) == len(expected_s) and all(close_to(a, e) for a, e in zip(times_ms, expected_s))


@pytest.mark.req("REQ-038")
def test_req038_chapters_are_cue_points(cue_items, scan, cue_points):
    """[REQ-038][SPEC-003] A file's chapter markers become its cue points."""
    scan("--media-item-id", str(cue_items["chapters"]["media_item_id"]))
    points = cue_points(cue_items["chapters"])
    assert points["source"] == "chapters"
    assert _matches(points["cue_times_ms"], CHAPTER_CUES_S)


@pytest.mark.req("REQ-038")
def test_req038_black_with_silence_are_cue_points(cue_items, scan, cue_points):
    """[REQ-038][SPEC-003] Without chapters, black frames with silence become the cue points."""
    scan("--media-item-id", str(cue_items["black_silence"]["media_item_id"]))
    points = cue_points(cue_items["black_silence"])
    assert points["source"] == "black_silence"
    assert _matches(points["cue_times_ms"], BLACK_SILENCE_CUES_S)


@pytest.mark.req("REQ-038")
def test_req038_dark_scene_with_sound_is_not_a_cue_point(cue_items, scan, cue_points):
    """[REQ-038][SPEC-003] A black stretch that still has sound is not a cue point."""
    scan("--media-item-id", str(cue_items["black_silence"]["media_item_id"]))
    times = cue_points(cue_items["black_silence"])["cue_times_ms"]
    assert not any(close_to(t, DARK_SCENE_WITH_SOUND_S, 3000) for t in times)


@pytest.mark.req("REQ-038")
def test_req038_no_cue_points_listed_as_none(admin, cue_items, scan, cue_points):
    """[REQ-038][SPEC-003] A file with nothing to find is stored as `none` and listed by that filter."""
    item = cue_items["plain"]
    scan("--media-item-id", str(item["media_item_id"]))
    points = cue_points(item)
    assert points["source"] == "none" and points["cue_times_ms"] == []
    listed = admin("GET", "/v1/admin/media-items", params={"cue_source": "none", "page_size": 200}).json()["media_items"]
    assert item["media_item_id"] in {i["media_item_id"] for i in listed}
    assert all(i["cue_source"] == "none" for i in listed)


@pytest.mark.req("REQ-038")
def test_req038_unchanged_file_not_rescanned(cue_items, scan, cue_points):
    """[REQ-038][SPEC-003] A changed-files scan leaves an unchanged, already scanned file alone."""
    item = cue_items["chapters"]
    scan("--media-item-id", str(item["media_item_id"]))
    before = cue_points(item)["scanned_at"]
    scan("--all-changed")
    assert cue_points(item)["scanned_at"] == before


@pytest.mark.req("REQ-038")
def test_req038_replaced_file_rescanned(cli, cue_clips, cue_items, scan, cue_points):
    """[REQ-038][SPEC-003] A file whose modified time changes is scanned again."""
    item = cue_items["plain"]
    scan("--media-item-id", str(item["media_item_id"]))
    before = cue_points(item)["scanned_at"]
    assert cli("touch", cue_clips["plain"]).returncode == 0
    scan("--all-changed")
    assert cue_points(item)["scanned_at"] > before


@pytest.mark.req("REQ-038")
def test_req038_scan_stops_at_time_budget(cli, cue_clips, cue_items, scan, cue_points):
    """[REQ-038][SPEC-003] A run with no time left scans nothing and reports what is left."""
    item = cue_items["plain"]
    scan("--media-item-id", str(item["media_item_id"]))
    before = cue_points(item)["scanned_at"]
    assert cli("touch", cue_clips["plain"]).returncode == 0
    summary = json.loads(scan("--all-changed", "--max-minutes", "0").stdout)
    assert summary["scanned"] == 0 and summary["remaining"] >= 1
    assert cue_points(item)["scanned_at"] == before
    scan("--all-changed")  # leave it scanned
