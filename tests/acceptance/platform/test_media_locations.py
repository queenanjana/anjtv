"""[REQ-026][SPEC-001] Media locations from the env file."""
import json

import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]



@pytest.mark.req("REQ-026")
def test_req026_media_settings_read_from_env(cli, scratch_dir):
    """[REQ-026][SPEC-001] ANJTV_MEDIA_DIRS / PLEX_PATH_MAP / COMMERCIALS_DIR drive the sync."""
    cli("mkdir", "-p", f"{scratch_dir}/media", f"{scratch_dir}/ads")
    env = {"ANJTV_MEDIA_DIRS": f"{scratch_dir}/media", "ANJTV_COMMERCIALS_DIR": f"{scratch_dir}/ads"}
    summary = json.loads(cli("anjtv-sync", "--json", env=env).stdout)
    assert summary["settings"]["media_dirs"] == [f"{scratch_dir}/media"]
    assert summary["settings"]["commercials_dir"] == f"{scratch_dir}/ads"


@pytest.mark.req("REQ-026")
def test_req026_missing_media_dir_marks_off_air(cli):
    """[REQ-026][SPEC-001] A missing media folder is logged and its channels go off-air, not a crash."""
    result = cli("anjtv-sync", "--json", env={"ANJTV_MEDIA_DIRS": "/nonexistent-acceptance"})
    assert "/nonexistent-acceptance" in result.stderr
    summary = json.loads(result.stdout)
    assert all(not c["is_on_air"] for c in summary["channels"])
    cli("anjtv-sync")  # restore


@pytest.mark.req("REQ-026")
def test_req026_paths_outside_media_dirs_skipped(cli):
    """[REQ-026][SPEC-001] Items mapping outside ANJTV_MEDIA_DIRS are skipped and reported."""
    summary = json.loads(cli("anjtv-sync", "--json",
                             env={"ANJTV_PLEX_PATH_MAP": "/=/outside-acceptance/"}).stdout)
    assert summary["skipped"] and all(s["reason"] == "outside_media_dirs" for s in summary["skipped"])
    cli("anjtv-sync")  # restore
