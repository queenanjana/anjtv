"""Find a video file's natural ad-break cue points (REQ-038).

Every file gets both passes (SPEC-003 revision 4): its chapter markers, and one ffmpeg pass over a
scaled-down picture that finds its fades, the middle of each moment that is both black and silent,
so dark scenes with sound (and quiet scenes with picture) don't count. The cue points are the
chapter markers when any are usable, else the fades.
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
from dataclasses import dataclass, field

EDGE_S = 60.0  # no cue point this close to the start or the end
MIN_SEGMENT_S = 60.0  # no segment shorter than this between cue points
BLACK_FILTER = "scale=160:-2,fps=5,blackdetect=d=0.3:pix_th=0.10"
SILENCE_FILTER = "silencedetect=n=-50dB:d=0.3"
PROBE_TIMEOUT_S = 60

log = logging.getLogger(__name__)

_BLACK = re.compile(r"black_start:\s*([\d.]+)\s+black_end:\s*([\d.]+)")
_SILENCE_START = re.compile(r"silence_start:\s*(-?[\d.]+)")
_SILENCE_END = re.compile(r"silence_end:\s*([\d.]+)")


class DetectError(Exception):
    """ffprobe or ffmpeg couldn't read the file."""


@dataclass(frozen=True)
class Probe:
    duration_s: float
    chapter_starts_s: tuple[float, ...]
    has_audio: bool


@dataclass(frozen=True)
class Result:
    source: str  # chapters, black_silence or none
    cue_times_ms: list[int]
    fade_times_ms: list[int] = field(default_factory=list)
    chapter_times_ms: list[int] = field(default_factory=list)


def _run(cmd: list[str], timeout_s: float) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout_s, check=False
        )
    except subprocess.TimeoutExpired as exc:
        raise DetectError(f"{cmd[0]} timed out after {timeout_s:.0f} s") from exc
    except OSError as exc:
        raise DetectError(f"{cmd[0]} could not run: {exc}") from exc
    return result


def probe(path: str) -> Probe:
    cmd = ["ffprobe", "-v", "error", "-print_format", "json"]
    cmd += ["-show_format", "-show_streams", "-show_chapters", path]
    result = _run(cmd, PROBE_TIMEOUT_S)
    if result.returncode != 0:
        raise DetectError(f"ffprobe failed: {result.stderr.strip()[:200]}")
    return parse_probe(result.stdout)


def parse_probe(stdout: str) -> Probe:
    data = json.loads(stdout or "{}")
    try:
        duration = float(data["format"]["duration"])
    except (KeyError, TypeError, ValueError) as exc:
        raise DetectError("ffprobe reported no duration") from exc
    starts = tuple(
        float(c["start_time"]) for c in data.get("chapters", []) if "start_time" in c
    )
    has_audio = any(s.get("codec_type") == "audio" for s in data.get("streams", []))
    return Probe(duration, starts, has_audio)


def keep_usable(cues_s: list[float], duration_s: float) -> list[float]:
    """Drop cue points near either end, then any that would leave a segment under 60 s."""
    kept: list[float] = []
    last = 0.0
    for cue in sorted(cues_s):
        if cue < EDGE_S or cue > duration_s - EDGE_S:
            continue
        if cue - last < MIN_SEGMENT_S:
            continue
        kept.append(cue)
        last = cue
    return kept


def _intervals(
    stderr: str,
) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    blacks = [(float(a), float(b)) for a, b in _BLACK.findall(stderr)]
    silences: list[tuple[float, float]] = []
    start: float | None = None
    for line in stderr.splitlines():
        if (m := _SILENCE_START.search(line)) is not None:
            start = max(0.0, float(m.group(1)))
        elif (m := _SILENCE_END.search(line)) is not None and start is not None:
            silences.append((start, float(m.group(1))))
            start = None
    return blacks, silences


def black_silence_midpoints(stderr: str, *, has_audio: bool = True) -> list[float]:
    """Middle of each overlap of a black stretch with a silence, from ffmpeg's log."""
    blacks, silences = _intervals(stderr)
    if not has_audio:  # a file with no sound is silent throughout
        return [(a + b) / 2 for a, b in blacks]
    found = []
    for b_start, b_end in blacks:
        for s_start, s_end in silences:
            start, end = max(b_start, s_start), min(b_end, s_end)
            if end > start:
                found.append((start + end) / 2)
    return sorted(found)


def scan_black_silence(path: str, info: Probe) -> list[float]:
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-i", path]
    if info.has_audio:
        graph = f"[0:v:0]{BLACK_FILTER}[v];[0:a:0]{SILENCE_FILTER}[a]"
        cmd += ["-filter_complex", graph, "-map", "[v]", "-map", "[a]"]
    else:
        cmd += ["-map", "0:v:0", "-vf", BLACK_FILTER]
    cmd += ["-f", "null", "-"]
    result = _run(cmd, max(600.0, info.duration_s * 2))
    if result.returncode != 0:
        raise DetectError(f"ffmpeg failed: {result.stderr.strip()[-200:]}")
    return black_silence_midpoints(result.stderr, has_audio=info.has_audio)


def _ms(times_s: list[float]) -> list[int]:
    return [int(t * 1000) for t in times_s]


def detect(path: str) -> Result:
    """Fades and chapters, both always; cue points are the chapters if any survive the 60 s
    rules, else the fades, else none."""
    info = probe(path)
    chapters = _ms(
        keep_usable([s for s in info.chapter_starts_s if s > 0], info.duration_s)
    )
    fades = _ms(keep_usable(scan_black_silence(path, info), info.duration_s))
    if chapters:
        return Result("chapters", chapters, fades, chapters)
    if fades:
        return Result("black_silence", fades, fades, chapters)
    return Result("none", [], fades, chapters)
