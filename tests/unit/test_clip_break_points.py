"""[REQ-031] FS42 fork: breaks go at cue points, picked by time when there are more than breaks."""

from types import SimpleNamespace

import pytest

from fs42.block_plan import BlockPlanEntry
from fs42.liquid_blocks import LiquidBlock
from fs42.reel_cutter import ReelCutter


def _segments(*cues):
    return [{"chapter_start": 0.0}] + [{"chapter_start": float(c)} for c in cues]


def _starts(segments):
    return [s["chapter_start"] for s in segments]


@pytest.mark.req("REQ-031")
def test_break_k_of_n_uses_the_cue_point_nearest_k_over_n_plus_1():
    # 1,500 s episode, 2 breaks: targets 500 s and 1,000 s
    clipped = LiquidBlock.clip_break_points(
        _segments(100, 480, 520, 990, 1400), 3, 1500
    )
    assert _starts(clipped) == [0.0, 480.0, 990.0]
    assert clipped[-1]["chapter_end"] == 1500
    assert [s["chapter_end"] for s in clipped[:-1]] == [480.0, 990.0]


@pytest.mark.req("REQ-031")
def test_bunched_cue_points_are_not_all_taken_from_the_start():
    # picking by list position took 200 s and 1,400 s; by time it aims at 600 s and 1,200 s
    clipped = LiquidBlock.clip_break_points(
        _segments(100, 200, 300, 1300, 1400), 3, 1800
    )
    assert _starts(clipped) == [0.0, 300.0, 1300.0]


@pytest.mark.req("REQ-031")
def test_one_cue_point_is_never_used_twice():
    clipped = LiquidBlock.clip_break_points(_segments(700, 760, 1400), 3, 1500)
    assert _starts(clipped) == [0.0, 700.0, 760.0]


@pytest.mark.req("REQ-031")
def test_no_more_cue_points_than_breaks_keeps_them_all():
    clipped = LiquidBlock.clip_break_points(_segments(400, 800), 4, 1500)
    assert _starts(clipped) == [0.0, 400.0, 800.0]


class _Reel:
    def __init__(self, name):
        self.name = name

    def make_plan(self):
        return [BlockPlanEntry(self.name, 0, 60, content_type="commercial")]


def _cut(reels, break_points):
    clip = SimpleNamespace(
        path="/tv/e.mkv", duration=1500, content_type="feature", media_type="video"
    )
    return ReelCutter.cut_reels_into_base(
        clip, reels, 0, 1500, "standard", None, None, break_points
    )


@pytest.mark.req("REQ-031")
def test_a_single_break_goes_at_its_cue_point():
    plan = _cut([_Reel("ad")], _segments(700))
    assert [(e.path, e.skip, e.duration) for e in plan] == [
        ("/tv/e.mkv", 0.0, 700.0),
        ("ad", 0, 60),
        ("/tv/e.mkv", 700.0, 800.0),
    ]


@pytest.mark.req("REQ-031")
def test_without_cue_points_a_single_break_still_plays_at_the_end():
    plan = _cut([_Reel("ad")], None)
    assert [e.path for e in plan] == ["/tv/e.mkv", "ad"]


@pytest.mark.req("REQ-031")
def test_without_cue_points_breaks_are_evenly_spaced():
    plan = _cut([_Reel("a"), _Reel("b"), _Reel("c")], None)
    assert [(e.skip, e.duration) for e in plan if e.path == "/tv/e.mkv"] == [
        (0, 500),
        (500, 500),
        (1000, 500),
    ]
