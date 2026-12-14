"""Fixtures for the cue-point acceptance tests (REQ-031, REQ-038, REQ-039, SPEC-003).

Three generated 22-minute clips live in ACCEPTANCE_CUE_MEDIA_DIR on the backend host (default
/media/shows/cuepoints), which the staging fake Plex lists as the show "Acceptance Cue Points"
(fixtures/fake_plex/seed.json). Episodes are numbered in file-name order:
  1 chapters:      chapter markers at 264, 528, 792 and 1056 s
  2 black/silence: black frames with silence at 400, 800 and 1100 s; black with sound at 600 s
  3 plain:         no chapters, black frames or silence
"""
import os
import uuid

import pytest

SHOW = "Acceptance Cue Points"
LENGTH_S = 1320
CHAPTER_CUES_S = [264, 528, 792, 1056]
BLACK_SILENCE_CUES_S = [400, 800, 1100]
DARK_SCENE_WITH_SOUND_S = 600
GAP_S = 1.5  # length of each black/silent gap in clip 2
TOLERANCE_MS = 1000

CLIPS = {"chapters": "1_chapters.mp4", "black_silence": "2_black_silence.mp4", "plain": "3_plain.mp4"}


def _between(times, length=GAP_S):
    return "+".join(f"between(t,{t},{t + length})" for t in times)


def _video(black_times=()):
    source = f"testsrc=size=160x120:rate=5:duration={LENGTH_S}"
    if black_times:
        source += f",drawbox=c=black:t=fill:enable='{_between(black_times)}'"
    return source


def _audio(silent_times=()):
    source = f"sine=frequency=440:sample_rate=22050:duration={LENGTH_S}"
    if silent_times:
        source += f",volume=enable='{_between(silent_times)}':volume=0"
    return source


def _encode(cli, video, audio, out, extra=()):
    result = cli("ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", video, "-f", "lavfi", "-i", audio,
                 *extra, "-c:v", "libx264", "-preset", "ultrafast", "-crf", "45",
                 "-c:a", "aac", "-b:a", "16k", "-ac", "1", "-shortest", out)
    assert result.returncode == 0, result.stderr


def _make_chapters_clip(cli, folder):
    meta = f"{folder}/chapters.txt"
    starts = [0, *CHAPTER_CUES_S]
    ends = [*CHAPTER_CUES_S, LENGTH_S]
    lines = [";FFMETADATA1"]
    for i, (start, end) in enumerate(zip(starts, ends), start=1):
        lines += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={start * 1000}", f"END={end * 1000}", f"title=Act {i}"]
    assert cli("sh", "-c", f"printf '%s\\n' {' '.join(repr(x) for x in lines)} > {meta}").returncode == 0
    plain = f"{folder}/.chapters_src.mp4"
    _encode(cli, _video(), _audio(), plain)
    result = cli("ffmpeg", "-y", "-v", "error", "-i", plain, "-i", meta, "-map_metadata", "1",
                 "-map_chapters", "1", "-c", "copy", f"{folder}/{CLIPS['chapters']}")
    assert result.returncode == 0, result.stderr
    cli("rm", "-f", plain, meta)


@pytest.fixture(scope="session")
def cue_media_dir():
    return os.environ.get("ACCEPTANCE_CUE_MEDIA_DIR", "/media/shows/cuepoints").rstrip("/")


@pytest.fixture
def cue_clips(cli, cue_media_dir):
    """Make the three clips if missing; returns their paths on the backend host."""
    paths = {name: f"{cue_media_dir}/{file}" for name, file in CLIPS.items()}
    if all(cli("test", "-s", path).returncode == 0 for path in paths.values()):
        return paths
    cli("mkdir", "-p", cue_media_dir)
    _make_chapters_clip(cli, cue_media_dir)
    black = [*BLACK_SILENCE_CUES_S, DARK_SCENE_WITH_SOUND_S]
    _encode(cli, _video(black), _audio(BLACK_SILENCE_CUES_S), paths["black_silence"])
    _encode(cli, _video(), _audio(), paths["plain"])
    return paths


@pytest.fixture
def cue_items(admin, cli, cue_clips):
    """Sync Plex, then return the show's media items by clip name."""
    result = cli("anjtv-sync", "--json")
    assert result.returncode == 0, result.stderr
    items = admin("GET", "/v1/admin/media-items", params={"show": SHOW, "page_size": 50}).json()["media_items"]
    by_episode = {i["episode_number"]: i for i in items}
    assert {1, 2, 3} <= set(by_episode), f"expected 3 episodes of {SHOW}, got {sorted(by_episode)}"
    return {"chapters": by_episode[1], "black_silence": by_episode[2], "plain": by_episode[3]}


@pytest.fixture
def scan(cli):
    """Run the cue-point scan on the backend host."""

    def run(*args):
        result = cli("anjtv-cue-scan", "--json", *args)
        assert result.returncode == 0, result.stderr
        return result

    return run


@pytest.fixture
def cue_points(admin):
    def get(item):
        response = admin("GET", f"/v1/admin/media-items/{item['media_item_id']}/cue-points")
        assert response.status_code == 200, response.text
        return response.json()

    return get


@pytest.fixture
def clear_overrides(admin, cue_items):
    """Leave every clip without an override after the test."""
    yield
    for item in cue_items.values():
        admin("POST", f"/v1/admin/media-items/{item['media_item_id']}/cue-scans", timeout=(5, 300))


@pytest.fixture
def single_item_channel(admin):
    """A channel whose only content is one media item, via a throwaway category (REQ-028)."""
    made = []

    def make(item, number):
        category = f"acceptance-cue-{uuid.uuid4().hex[:8]}"
        assert admin("POST", "/v1/admin/categories", json={"category_name": category}).status_code == 201
        admin("POST", "/v1/admin/category-assignments",
              json={"media_item_ids": [item["media_item_id"]], "add": [category], "remove": []})
        admin("POST", "/v1/admin/channels", json={"channel_number": number, "name": f"Acceptance Cues {number}",
                                                  "categories": [category], "slot_minutes": 30})
        made.append((number, category))
        assert admin("POST", "/v1/admin/rebuilds", json={"wait": True}, timeout=(5, 1800)).status_code == 200
        return number

    yield make
    for number, category in made:
        admin("DELETE", f"/v1/admin/channels/{number}")
        admin("DELETE", f"/v1/admin/categories/{category}")


def close_to(actual_ms, expected_s, tolerance_ms=TOLERANCE_MS):
    return abs(actual_ms - expected_s * 1000) <= tolerance_ms
