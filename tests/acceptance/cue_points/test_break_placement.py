"""[REQ-031][SPEC-003] Commercial breaks at natural cue points.

Each test builds a channel whose only content is one generated clip, then reads the program
segments from now-playing: every segment after the first starts where a break ended, so its
`offset_ms` is where the episode was cut.
"""
import pytest

from tests.acceptance.cue_points.conftest import (
    BLACK_SILENCE_CUES_S,
    CHAPTER_CUES_S,
    LENGTH_S,
    TOLERANCE_MS,
    close_to,
)

pytestmark = [pytest.mark.spec("SPEC-003"), pytest.mark.pending]


def _cut_points_ms(api, number):
    """Offsets where the first full airing of the episode resumes after a break."""
    playing = api("GET", f"/v1/channels/{number}/now-playing").json()
    segments = [s for s in [playing["segment"], *playing["upcoming"]] if s["kind"] == "program"]
    starts = [i for i, s in enumerate(segments) if s["offset_ms"] < TOLERANCE_MS]
    if len(starts) < 2:
        pytest.skip("now-playing doesn't show a full airing of the episode yet")
    airing = segments[starts[0] + 1:starts[1]]
    return [s["offset_ms"] for s in airing]


@pytest.mark.req("REQ-031")
def test_req031_breaks_start_at_cue_points(api, cue_items, scan, single_item_channel):
    """[REQ-031][SPEC-003] Every break starts at a cue point; with fewer cue points, every one is used."""
    item = cue_items["black_silence"]
    scan("--media-item-id", str(item["media_item_id"]))
    cuts = _cut_points_ms(api, single_item_channel(item, 94))
    assert len(cuts) == len(BLACK_SILENCE_CUES_S)
    assert all(close_to(c, e) for c, e in zip(cuts, BLACK_SILENCE_CUES_S))


@pytest.mark.req("REQ-031")
def test_req031_extra_cue_points_chosen_by_time(api, cue_items, scan, single_item_channel):
    """[REQ-031][SPEC-003] With more cue points than breaks, each break uses the one nearest an even split."""
    item = cue_items["chapters"]
    scan("--media-item-id", str(item["media_item_id"]))
    cuts = _cut_points_ms(api, single_item_channel(item, 95))
    assert all(any(close_to(c, cue) for cue in CHAPTER_CUES_S) for c in cuts)
    n = len(cuts)
    if n < len(CHAPTER_CUES_S):
        wanted = []
        for k in range(1, n + 1):
            target = k * LENGTH_S / (n + 1)
            free = [c for c in CHAPTER_CUES_S if c not in wanted]
            wanted.append(min(free, key=lambda c: abs(c - target)))
        assert all(close_to(c, e) for c, e in zip(cuts, sorted(wanted)))


@pytest.mark.req("REQ-031")
def test_req031_no_cue_points_spaced_evenly(api, cue_items, scan, single_item_channel):
    """[REQ-031][SPEC-003] A file with no cue points still gets evenly spaced breaks."""
    item = cue_items["plain"]
    scan("--media-item-id", str(item["media_item_id"]))
    cuts = _cut_points_ms(api, single_item_channel(item, 93))
    assert cuts, "expected at least one break"
    step = LENGTH_S * 1000 / (len(cuts) + 1)
    assert all(abs(c - step * (i + 1)) <= TOLERANCE_MS for i, c in enumerate(cuts))
