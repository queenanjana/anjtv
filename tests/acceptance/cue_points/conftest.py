"""Fixtures for the cue-point acceptance tests (REQ-031, REQ-038, REQ-039, SPEC-003).

Four generated 22-minute clips live in ACCEPTANCE_CUE_MEDIA_DIR on the backend host (default
/media/shows/cuepoints), which the staging fake Plex lists as the show "Acceptance Cue Points"
(fixtures/fake_plex/seed.json). Episodes are numbered in file-name order:
  1 chapters:      chapter markers at 264, 528, 792 and 1056 s
  2 black/silence: black frames with silence at 400, 800 and 1100 s; black with sound at 600 s
  3 plain:         no chapters, black frames or silence
  4 sitcom:        fades (black with silence) at 120, 200, 600, 700 and 1000 s; chapter markers at
                   200, 400, 600 and 1000 s (SPEC-003 revision 4: opening break 120 s, act break 700 s)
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
SITCOM_FADES_S = [120, 200, 600, 700, 1000]
SITCOM_CHAPTERS_S = [200, 400, 600, 1000]
SITCOM_OPENING_S = 120  # the earliest fade in 60-240 s (chapters are not used on sitcom channels)
SITCOM_ACT_S = 700  # the fade in 35-65 % nearest 660 s, though 600 s has a chapter marker

CLIPS = {
    "chapters": "1_chapters.mp4",
    "black_silence": "2_black_silence.mp4",
    "plain": "3_plain.mp4",
    "sitcom": "4_sitcom.mp4",
}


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


def _make_chapters_clip(cli, folder, name="chapters", chapters=CHAPTER_CUES_S, fades=()):
    meta = f"{folder}/chapters.txt"
    starts = [0, *chapters]
    ends = [*chapters, LENGTH_S]
    lines = [";FFMETADATA1"]
    for i, (start, end) in enumerate(zip(starts, ends), start=1):
        lines += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={start * 1000}", f"END={end * 1000}", f"title=Act {i}"]
    assert cli("sh", "-c", f"printf '%s\\n' {' '.join(repr(x) for x in lines)} > {meta}").returncode == 0
    plain = f"{folder}/.chapters_src.mp4"
    _encode(cli, _video(fades), _audio(fades), plain)
    result = cli("ffmpeg", "-y", "-v", "error", "-i", plain, "-i", meta, "-map_metadata", "1",
                 "-map_chapters", "1", "-c", "copy", f"{folder}/{CLIPS[name]}")
    assert result.returncode == 0, result.stderr
    cli("rm", "-f", plain, meta)


@pytest.fixture(scope="session")
def cue_media_dir():
    return os.environ.get("ACCEPTANCE_CUE_MEDIA_DIR", "/media/shows/cuepoints").rstrip("/")


@pytest.fixture
def cue_clips(cli, cue_media_dir):
    """Make the clips if missing; returns their paths on the backend host."""
    paths = {name: f"{cue_media_dir}/{file}" for name, file in CLIPS.items()}
    if all(cli("test", "-s", path).returncode == 0 for path in paths.values()):
        return paths
    cli("mkdir", "-p", cue_media_dir)
    _make_chapters_clip(cli, cue_media_dir)
    black = [*BLACK_SILENCE_CUES_S, DARK_SCENE_WITH_SOUND_S]
    _encode(cli, _video(black), _audio(BLACK_SILENCE_CUES_S), paths["black_silence"])
    _encode(cli, _video(), _audio(), paths["plain"])
    _make_chapters_clip(cli, cue_media_dir, "sitcom", SITCOM_CHAPTERS_S, SITCOM_FADES_S)
    return paths


@pytest.fixture
def cue_items(admin, cli, cue_clips):
    """Sync Plex, then return the show's media items by clip name."""
    result = cli("anjtv-sync", "--json")
    assert result.returncode == 0, result.stderr
    items = admin("GET", "/v1/admin/media-items", params={"show": SHOW, "page_size": 50}).json()["media_items"]
    by_episode = {i["episode_number"]: i for i in items}
    assert {1, 2, 3, 4} <= set(by_episode), f"expected 4 episodes of {SHOW}, got {sorted(by_episode)}"
    return {"chapters": by_episode[1], "black_silence": by_episode[2], "plain": by_episode[3],
            "sitcom": by_episode[4]}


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

    def make(item, number, break_pattern=None):
        category = f"acceptance-cue-{uuid.uuid4().hex[:8]}"
        assert admin("POST", "/v1/admin/categories", json={"category_name": category}).status_code == 201
        admin("POST", "/v1/admin/category-assignments",
              json={"media_item_ids": [item["media_item_id"]], "add": [category], "remove": []})
        channel = {"channel_number": number, "name": f"Acceptance Cues {number}",
                   "categories": [category], "slot_minutes": 30}
        if break_pattern:
            channel["break_pattern"] = break_pattern  # SPEC-003 revision 4
        admin("POST", "/v1/admin/channels", json=channel)
        made.append((number, category))
        assert admin("POST", "/v1/admin/rebuilds", json={"wait": True}, timeout=(5, 1800)).status_code == 200
        return number

    yield make
    for number, category in made:
        admin("DELETE", f"/v1/admin/channels/{number}")
        admin("DELETE", f"/v1/admin/categories/{category}")


def close_to(actual_ms, expected_s, tolerance_ms=TOLERANCE_MS):
    return abs(actual_ms - expected_s * 1000) <= tolerance_ms


@pytest.fixture
def unscanned_item(admin, cli, cue_clips, cue_media_dir):
    """A copy of the sitcom clip that has never been scanned (SPEC-003 revision 4).

    Background scans are paused (budget 0) while it exists, so the sync can't scan it.
    """
    settings = "/v1/admin/cue-scan-settings"
    budget = admin("GET", settings).json()["max_minutes"]
    admin("PUT", settings, json={"max_minutes": 0})
    copy = f"{cue_media_dir}/5_unscanned_{uuid.uuid4().hex[:8]}.mp4"
    assert cli("cp", cue_clips["sitcom"], copy).returncode == 0
    assert cli("anjtv-sync", "--json").returncode == 0
    items = admin("GET", "/v1/admin/media-items", params={"show": SHOW, "page_size": 50}).json()["media_items"]
    found = [i for i in items if i["episode_number"] == 5]
    assert found, f"the sync didn't list {copy}"
    yield found[0]
    cli("rm", "-f", copy)
    cli("anjtv-sync", "--json")
    admin("PUT", settings, json={"max_minutes": budget})


def airing(api, number):
    """(cut points in ms, break lengths in ms) of the first full airing in now-playing.

    The last break length is the break after the episode ends (before the next airing).
    """
    playing = api("GET", f"/v1/channels/{number}/now-playing").json()
    segments = [playing["segment"], *playing["upcoming"]]
    starts = [i for i, s in enumerate(segments) if s["kind"] == "program" and s["offset_ms"] < TOLERANCE_MS]
    if len(starts) < 2:
        pytest.skip("now-playing doesn't show a full airing of the episode yet")
    cuts, breaks, in_break = [], [], False
    for segment in segments[starts[0]:starts[1]]:
        if segment["kind"] == "program":
            if segment["offset_ms"] >= TOLERANCE_MS:
                cuts.append(segment["offset_ms"])
            in_break = False
        else:
            if not in_break:
                breaks.append(0)
            breaks[-1] += segment["duration_ms"]
            in_break = True
    return cuts, breaks
