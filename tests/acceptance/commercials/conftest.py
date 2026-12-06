"""Fixtures for the commercials acceptance tests (REQ-009, REQ-010, REQ-011)."""
import pytest

# Shipped with every release (tests/acceptance/fixtures/README.md says how it was made).
COMMERCIAL_CLIP = "/opt/anjtv/current/tests/acceptance/fixtures/commercial_30s.mp4"


@pytest.fixture
def episode_folder(cli, scratch_dir):
    """A media folder on the backend host with one generated 22-minute episode.

    Episode length matters: FS42 packs short clips several to a slot, which leaves no breaks.
    """
    folder = f"{scratch_dir}/media/show"
    cli("mkdir", "-p", folder)
    result = cli("ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=1",
                 "-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono", "-t", "1320", "-c:v", "libx264",
                 "-preset", "ultrafast", "-c:a", "aac", "-shortest", f"{folder}/acceptance_s01e01.mp4")
    assert result.returncode == 0, result.stderr
    return folder
