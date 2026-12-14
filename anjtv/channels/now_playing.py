"""What a channel is airing now, from FS42's schedule (REQ-014).

FS42 keeps each channel's schedule as blocks (one program slot each) whose plan lists the files
to play: program parts, commercials and bumps, each with a start offset into the file (`skip`)
and a duration. A segment is one plan entry placed on the clock. FS42 stores naive local times;
the container runs in UTC, and every time is returned as UTC text. Each segment lists the
English subtitles recorded for its file (REQ-041), from a lookup the caller passes in.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from anjtv.media_ids import media_url
from anjtv.timeutil import utc_stamp

UPCOMING = 10
LOOKAHEAD = dt.timedelta(hours=12)
KINDS = {
    "commercial": "commercial",
    "bump": "bump",
}  # anything else is part of the program

SubtitleLookup = Callable[[str], list[dict[str, str]]]


def _no_subtitles(path: str) -> list[dict[str, str]]:
    return []


@dataclass(frozen=True)
class Segment:
    path: str
    kind: str
    start: dt.datetime
    end: dt.datetime
    skip_s: float  # where in the file this segment starts
    block: Any

    def as_dict(
        self, now: dt.datetime | None = None, subtitles: SubtitleLookup = _no_subtitles
    ) -> dict[str, Any]:
        elapsed = (now - self.start).total_seconds() if now else 0.0
        return {
            "kind": self.kind,
            "media_url": media_url(self.path),
            "offset_ms": int((self.skip_s + elapsed) * 1000),
            "duration_ms": int((self.end - self.start).total_seconds() * 1000),
            "segment_start_time": _stamp(self.start),
            "segment_end_time": _stamp(self.end),
            "program_title": self.block.title,
            "subtitles": subtitles(self.path),
        }


def _stamp(naive_local: dt.datetime) -> str:
    return utc_stamp(naive_local.astimezone())


def segments(blocks: Iterable[Any]) -> Iterator[Segment]:
    """Every plan entry of the blocks, in order, placed on the clock."""
    for block in blocks:
        mark = block.start_time
        for entry in block.plan:
            end = min(mark + dt.timedelta(seconds=entry.duration), block.end_time)
            if end > mark:
                yield Segment(
                    entry.path,
                    KINDS.get(entry.content_type, "program"),
                    mark,
                    end,
                    entry.skip,
                    block,
                )
            mark = end


def program(block: Any) -> dict[str, Any]:
    return {
        "title": block.title,
        "start_time": _stamp(block.start_time),
        "end_time": _stamp(block.end_time),
    }


def now_playing(
    blocks: list[Any], now: dt.datetime, subtitles: SubtitleLookup = _no_subtitles
) -> dict[str, Any] | None:
    """The segment airing at `now` (naive local), its program and the next 10; None if nothing airs."""
    found = iter(segments(blocks))
    for segment in found:
        if segment.start <= now < segment.end:
            upcoming = [
                s.as_dict(subtitles=subtitles) for _, s in zip(range(UPCOMING), found)
            ]
            return {
                "segment": segment.as_dict(now, subtitles),
                "program": program(segment.block),
                "upcoming": upcoming,
            }
    return None


def load_blocks(network_name: str, now: dt.datetime) -> list[Any]:
    """FS42 blocks from the one airing now until enough lie ahead for the upcoming segments."""
    from fs42.liquid_io import LiquidIO

    io = LiquidIO()
    return io.query_liquid_blocks(
        network_name, now.isoformat(sep=" "), (now + LOOKAHEAD).isoformat(sep=" ")
    )
