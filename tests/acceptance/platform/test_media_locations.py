"""[REQ-026][SPEC-001] Media locations from the env file."""
import json

import pytest

pytestmark = [pytest.mark.spec("SPEC-001")]

@pytest.mark.pending  # needs anjtv-sync (PHASE-03)
@pytest.mark.req("REQ-026")
def test_req026_media_settings_read_from_env(cli, scratch_dir):
    """[REQ-026][SPEC-001] ANJTV_MEDIA_DIRS / PLEX_PATH_MAP / COMMERCIALS_DIR drive the sync."""
    cli("mkdir", "-p", f"{scratch_dir}/media", f"{scratch_dir}/ads")
    env = {"ANJTV_MEDIA_DIRS": f"{scratch_dir}/media", "ANJTV_COMMERCIALS_DIR": f"{scratch_dir}/ads"}
    summary = json.loads(cli("anjtv-sync", "--json", env=env).stdout)
    assert summary["settings"]["media_dirs"] == [f"{scratch_dir}/media"]
    assert summary["settings"]["commercials_dir"] == f"{scratch_dir}/ads"


@pytest.mark.pending  # needs anjtv-sync (PHASE-03)
@pytest.mark.req("REQ-026")
def test_req026_missing_media_dir_marks_off_air(cli):
    """[REQ-026][SPEC-001] A missing media folder is logged and its channels go off-air, not a crash."""
    result = cli("anjtv-sync", "--json", env={"ANJTV_MEDIA_DIRS": "/nonexistent-acceptance"})
    assert "/nonexistent-acceptance" in result.stderr
    summary = json.loads(result.stdout)
    assert all(not c["is_on_air"] for c in summary["channels"])
    cli("anjtv-sync")  # restore


@pytest.mark.pending  # needs anjtv-sync (PHASE-03)
@pytest.mark.req("REQ-026")
def test_req026_paths_outside_media_dirs_skipped(cli):
    """[REQ-026][SPEC-001] Items mapping outside ANJTV_MEDIA_DIRS are skipped and reported."""
    summary = json.loads(cli("anjtv-sync", "--json",
                             env={"ANJTV_PLEX_PATH_MAP": "/=/outside-acceptance/"}).stdout)
    assert summary["skipped"] and all(s["reason"] == "outside_media_dirs" for s in summary["skipped"])
    cli("anjtv-sync")  # restore


# PHASE-01 has no anjtv-sync yet: these check ANJTV_MEDIA_DIRS through `anjtv-build --config`.

def _build(cli, scratch_dir, folder, media_dirs):
    toml = f'[[channels]]\nnumber = 96\nname = "Acceptance Media"\nfolders = ["{folder}"]\ncommercials = false\n'
    cli("sh", "-c", f"cat > {scratch_dir}/anjtv.toml <<'X'\n{toml}X")
    result = cli("anjtv-build", "--config", f"{scratch_dir}/anjtv.toml", "--out", f"{scratch_dir}/confs",
                 "--json", env={"ANJTV_MEDIA_DIRS": media_dirs})
    assert result.returncode == 0, result.stderr
    return result, json.loads(result.stdout)[0]


@pytest.mark.req("REQ-026")
def test_req026_build_uses_media_dirs_from_env(cli, scratch_dir):
    """[REQ-026][SPEC-001] Folders inside ANJTV_MEDIA_DIRS are catalogued; others are refused."""
    cli("mkdir", "-p", f"{scratch_dir}/media/show")
    cli("touch", f"{scratch_dir}/media/show/acceptance_s01e01.mp4")
    _, inside = _build(cli, scratch_dir, f"{scratch_dir}/media/show", f"{scratch_dir}/media")
    assert inside["file_count"] == 1 and inside["is_on_air"] is True
    _, outside = _build(cli, scratch_dir, f"{scratch_dir}/media/show", f"{scratch_dir}/elsewhere")
    assert outside["is_on_air"] is False
    assert any("ANJTV_MEDIA_DIRS" in reason for reason in outside["off_air_reasons"])


@pytest.mark.req("REQ-026")
def test_req026_build_missing_media_dir_logged_off_air(cli, scratch_dir):
    """[REQ-026][SPEC-001] A missing media folder is logged and the channel goes off air, no crash."""
    cli("mkdir", "-p", scratch_dir)
    result, status = _build(cli, scratch_dir, f"{scratch_dir}/missing", scratch_dir)
    assert f"{scratch_dir}/missing" in result.stderr
    assert status["is_on_air"] is False
