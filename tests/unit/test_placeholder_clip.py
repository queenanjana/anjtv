"""[REQ-032][REQ-011] The placeholder card can stand in for static in a scheduled break (SPEC-004)."""

import struct
from pathlib import Path

import pytest


def _duration_s(path: Path) -> float:
    """Movie duration from the MP4 `mvhd` box (version 0 or 1)."""
    data = path.read_bytes()
    at = data.index(b"mvhd")
    version = data[at + 4]
    if version == 1:
        timescale, duration = struct.unpack(">IQ", data[at + 24 : at + 36])
    else:
        timescale, duration = struct.unpack(">II", data[at + 16 : at + 24])
    return float(duration) / float(timescale)


@pytest.mark.req("REQ-032")
def test_placeholder_is_at_least_as_long_as_static():
    # A refreshed break keeps the static entry's duration, so the card must not end first.
    assert _duration_s(Path("docs/commercial_placeholder.mp4")) >= _duration_s(
        Path("docs/static.mp4")
    )
