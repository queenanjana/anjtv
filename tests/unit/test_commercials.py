"""[REQ-009][REQ-010][REQ-011] Commercial types, weighted break folders and the fallback to filler."""
from pathlib import Path

import pytest

from anjtv.channels import commercials

req = pytest.mark.req


def _library(tmp_path: Path, counts: dict[str, int]) -> Path:
    root = tmp_path / "commercials"
    for name, count in counts.items():
        (root / name).mkdir(parents=True)
        for i in range(count):
            (root / name / f"{name}_{i}.mp4").write_bytes(b"")
    return root


@req("REQ-009")
def test_library_types_are_subfolders_with_their_videos(tmp_path):
    root = _library(tmp_path, {"80s": 2, "toys": 1})
    (root / ".hidden").mkdir()
    (root / "toys" / "notes.txt").write_text("not a video")
    (root / "toys" / "nested").mkdir()
    (root / "toys" / "nested" / "extra.mkv").write_bytes(b"")
    found = commercials.library(str(root))
    assert set(found) == {"80s", "toys"}
    assert [p.name for p in found["toys"]] == ["toys_0.mp4", "extra.mkv"]


@req("REQ-011")
@pytest.mark.parametrize("value", [None, "", "/does/not/exist"])
def test_library_empty_without_a_commercials_folder(value):
    assert commercials.library(value) == {}
