"""[REQ-038] Cue-point detection: chapters, black frames with silence, the 60 s rules."""

import json
import shutil
import subprocess

import pytest

from anjtv.cues import detect

FFMPEG_LOG = """\
[blackdetect @ 0x1] black_start:399.8 black_end:401.4 black_duration:1.6
[silencedetect @ 0x2] silence_start: 399.9
[silencedetect @ 0x2] silence_end: 401.5 | silence_duration: 1.6
[blackdetect @ 0x1] black_start:600 black_end:602 black_duration:2
[silencedetect @ 0x2] silence_start: 700
[silencedetect @ 0x2] silence_end: 702 | silence_duration: 2
[blackdetect @ 0x1] black_start:800 black_end:801.5 black_duration:1.5
[silencedetect @ 0x2] silence_start: 800.5
[silencedetect @ 0x2] silence_end: 802 | silence_duration: 1.5
"""


@pytest.mark.req("REQ-038")
def test_cue_is_middle_of_black_and_silence_overlap():
    assert detect.black_silence_midpoints(FFMPEG_LOG) == pytest.approx([400.65, 801.0])


@pytest.mark.req("REQ-038")
def test_black_with_sound_and_silence_with_picture_are_ignored():
    cues = detect.black_silence_midpoints(FFMPEG_LOG)
    assert not any(590 < c < 610 for c in cues)  # black, but with sound
    assert not any(690 < c < 710 for c in cues)  # silent, but with picture


@pytest.mark.req("REQ-038")
def test_file_without_audio_uses_black_alone():
    assert detect.black_silence_midpoints(FFMPEG_LOG, has_audio=False) == pytest.approx(
        [400.6, 601.0, 800.75]
    )


@pytest.mark.req("REQ-038")
def test_edges_and_short_segments_are_dropped():
    cues = [30.0, 200.0, 230.0, 500.0, 1290.0]
    assert detect.keep_usable(cues, 1320.0) == [200.0, 500.0]


@pytest.mark.req("REQ-038")
def test_probe_reads_duration_chapters_and_audio():
    out = json.dumps(
        {
            "format": {"duration": "1320.5"},
            "streams": [{"codec_type": "video"}, {"codec_type": "audio"}],
            "chapters": [{"start_time": "0.000"}, {"start_time": "264.000"}],
        }
    )
    info = detect.parse_probe(out)
    assert info == detect.Probe(1320.5, (0.0, 264.0), True)


@pytest.mark.req("REQ-038")
def test_probe_without_duration_is_an_error():
    with pytest.raises(detect.DetectError):
        detect.parse_probe("{}")


@pytest.mark.req("REQ-038")
def test_chapters_win_but_fades_are_found_too(monkeypatch):
    """SPEC-003 revision 4: a file with chapters still gets the fade pass."""
    info = detect.Probe(1320.0, (0.0, 264.0, 528.0), True)
    monkeypatch.setattr(detect, "probe", lambda path: info)
    monkeypatch.setattr(detect, "scan_black_silence", lambda path, i: [30.0, 400.5])
    assert detect.detect("x.mp4") == detect.Result(
        "chapters", [264_000, 528_000], [400_500], [264_000, 528_000]
    )


@pytest.mark.req("REQ-038")
def test_falls_back_to_black_silence_then_none(monkeypatch):
    info = detect.Probe(
        1320.0, (0.0, 1300.0), True
    )  # the only chapter is too near the end
    monkeypatch.setattr(detect, "probe", lambda path: info)
    monkeypatch.setattr(detect, "scan_black_silence", lambda path, i: [400.5])
    assert detect.detect("x.mp4") == detect.Result(
        "black_silence", [400_500], [400_500], []
    )
    monkeypatch.setattr(detect, "scan_black_silence", lambda path, i: [])
    assert detect.detect("x.mp4") == detect.Result("none", [], [], [])


@pytest.mark.req("REQ-038")
@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_real_clip_black_with_silence(tmp_path):
    """A generated 4-minute clip: black+silence at 120 s, black with sound at 180 s."""
    clip = tmp_path / "clip.mp4"
    video = "testsrc=size=64x48:rate=5:duration=240,drawbox=c=black:t=fill:enable='between(t,120,121.5)+between(t,180,181.5)'"
    audio = "sine=frequency=440:sample_rate=8000:duration=240,volume=enable='between(t,120,121.5)':volume=0"
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        video,
        "-f",
        "lavfi",
        "-i",
        audio,
    ]
    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-c:a",
        "aac",
        "-shortest",
        str(clip),
    ]
    subprocess.run(cmd, check=True, timeout=120)
    result = detect.detect(str(clip))
    assert result.source == "black_silence"
    assert len(result.cue_times_ms) == 1 and abs(result.cue_times_ms[0] - 120_750) < 500
