"""[REQ-011][SPEC-001] Channels work with no commercials yet."""
import json

import pytest

pytestmark = [pytest.mark.spec("SPEC-001")]


@pytest.mark.req("REQ-011")
@pytest.mark.parametrize("commercials_dir_set", [False, True])
def test_req011_gapless_without_commercials(cli, scratch_dir, episode_folder, commercials_dir_set):
    """[REQ-011][SPEC-001] Empty or unset ANJTV_COMMERCIALS_DIR still builds gaplessly, with a warning."""
    cli("mkdir", "-p", f"{scratch_dir}/commercials/acc_empty")
    types = '["acc_empty"]' if commercials_dir_set else "[]"
    config = ('[[channels]]\nnumber = 94\nname = "No Ads"\n'
              f'folders = ["{episode_folder}"]\n'
              f"commercials = {types}\n")
    cli("sh", "-c", f"cat > {scratch_dir}/anjtv.toml <<'X'\n{config}\nX")
    # Set but empty counts as unset; the env file would fill in a variable that is missing.
    commercials_dir = f"{scratch_dir}/commercials" if commercials_dir_set else ""
    result = cli("anjtv-build", "--config", f"{scratch_dir}/anjtv.toml", "--out",
                 f"{scratch_dir}/confs", "--report", "--json", "--days", "1",
                 env={"ANJTV_COMMERCIALS_DIR": commercials_dir, "ANJTV_MEDIA_DIRS": f"{scratch_dir}/media"})
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["channels"]["94"]["is_on_air"] is True
    assert report["channels"]["94"]["gap_seconds"] == 0
    assert "94" in result.stderr and "commercial" in result.stderr.lower()
