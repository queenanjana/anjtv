"""[REQ-009][SPEC-001] Commercial library by folder."""
import json

import pytest

from .conftest import COMMERCIAL_CLIP

pytestmark = [pytest.mark.spec("SPEC-001")]


CONFIG = '''
[[channels]]
number = 92
name = "Commercial Test"
plex = { library = "TV Shows", collection = "anjtv: Acceptance" }
commercials = ["acc_toys"]
'''


def _build(cli, scratch_dir):
    cli("sh", "-c", f"cat > {scratch_dir}/anjtv.toml <<'X'\n{CONFIG}\nX")
    result = cli("anjtv-build", "--config", f"{scratch_dir}/anjtv.toml",
                 "--out", f"{scratch_dir}/confs", "--report", "--json", "--days", "1",
                 env={"ANJTV_COMMERCIALS_DIR": f"{scratch_dir}/commercials"})
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.mark.pending  # needs anjtv-build --report (UC-008)
@pytest.mark.req("REQ-009")
def test_req009_subfolders_are_types_and_files_picked_up(cli, scratch_dir):
    """[REQ-009][SPEC-001] Subfolders are types; added/removed files apply on next build."""
    sample = COMMERCIAL_CLIP
    cli("mkdir", "-p", f"{scratch_dir}/commercials/acc_toys")
    cli("cp", sample, f"{scratch_dir}/commercials/acc_toys/ad1.mp4")
    report = _build(cli, scratch_dir)
    assert report["commercial_types"]["acc_toys"]["file_count"] == 1

    cli("cp", sample, f"{scratch_dir}/commercials/acc_toys/ad2.mp4")
    assert _build(cli, scratch_dir)["commercial_types"]["acc_toys"]["file_count"] == 2

    cli("rm", f"{scratch_dir}/commercials/acc_toys/ad1.mp4")
    assert _build(cli, scratch_dir)["commercial_types"]["acc_toys"]["file_count"] == 1
