# Change history
# 2026-12-15T04:00:00.000Z SPEC-003 revision 4 (REQ-031): test_req031_no_cue_points_spaced_evenly
#   asserted evenly spaced breaks for a file with no cue points; it would fail because revision 4
#   changes REQ-031 to put all of such a file's break time after the episode; renamed
#   test_req031_no_cue_points_breaks_at_end, now asserts no cut and one break at the end.
#   Pending until SPEC-003 revision 4 is built. Approved by: pending (SPEC-003 revision 4 PR).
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

pytestmark = [pytest.mark.spec("SPEC-003")]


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
@pytest.mark.pending
def test_req031_no_cue_points_breaks_at_end(api, cue_items, scan, single_item_channel):
    """[REQ-031][SPEC-003] A file with no cue points plays without a break, then all break time at the end."""
    from tests.acceptance.cue_points.conftest import airing

    item = cue_items["plain"]
    scan("--media-item-id", str(item["media_item_id"]))
    cuts, breaks = airing(api, single_item_channel(item, 93))
    assert cuts == [] and len(breaks) == 1
