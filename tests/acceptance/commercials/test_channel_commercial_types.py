"""[REQ-010][SPEC-001] Per-channel commercial types."""
import json

import pytest

from .conftest import COMMERCIAL_CLIP

pytestmark = [pytest.mark.spec("SPEC-001")]


def _setup(cli, scratch_dir, folder, channel_commercials):
    for kind in ("acc_a", "acc_b", "acc_c"):
        cli("mkdir", "-p", f"{scratch_dir}/commercials/{kind}")
        for i in range(3):
            cli("cp", COMMERCIAL_CLIP, f"{scratch_dir}/commercials/{kind}/{kind}_{i}.mp4")
    config = (f'[[channels]]\nnumber = 93\n'
              f'name = "Types"\nfolders = ["{folder}"]\n'
              f"commercials = {channel_commercials}\n")
    cli("sh", "-c", f"cat > {scratch_dir}/anjtv.toml <<'X'\n{config}\nX")
    return cli("anjtv-build", "--config", f"{scratch_dir}/anjtv.toml", "--out",
               f"{scratch_dir}/confs", "--report", "--json", "--days", "2",
               env={"ANJTV_COMMERCIALS_DIR": f"{scratch_dir}/commercials",
                    "ANJTV_MEDIA_DIRS": f"{scratch_dir}/media"})


@pytest.mark.pending  # needs anjtv-build --report (UC-008)
@pytest.mark.req("REQ-010")
def test_req010_breaks_use_only_listed_types(cli, scratch_dir, episode_folder):
    """[REQ-010][SPEC-001] Breaks use only the channel's types."""
    report = json.loads(_setup(cli, scratch_dir, episode_folder, '["acc_a", "acc_b"]').stdout)
    played = report["channels"]["93"]["commercial_plays_by_type"]
    assert set(played) <= {"acc_a", "acc_b"} and played


@pytest.mark.pending  # needs anjtv-build --report (UC-008)
@pytest.mark.req("REQ-010")
def test_req010_weights_respected(cli, scratch_dir, episode_folder):
    """[REQ-010][SPEC-001] Weights set the mix (3:1 within a 15% margin)."""
    report = json.loads(_setup(cli, scratch_dir, episode_folder, "{ acc_a = 3, acc_b = 1 }").stdout)
    played = report["channels"]["93"]["commercial_plays_by_type"]
    ratio = played["acc_a"] / played["acc_b"]
    assert 3 * 0.85 <= ratio <= 3 * 1.15


@pytest.mark.pending  # needs anjtv-build --report (UC-008)
@pytest.mark.req("REQ-010")
def test_req010_commercial_free_channel(cli, scratch_dir, episode_folder):
    """[REQ-010][SPEC-001] commercials = false schedules no commercials."""
    report = json.loads(_setup(cli, scratch_dir, episode_folder, "false").stdout)
    assert report["channels"]["93"]["commercial_plays_by_type"] == {}


@pytest.mark.pending  # needs anjtv-build --report (UC-008)
@pytest.mark.req("REQ-010")
def test_req010_unknown_type_lists_available(cli, scratch_dir):
    """[REQ-010][SPEC-001] An unknown type fails and lists the available ones."""
    result = _setup(cli, scratch_dir, f"{scratch_dir}/media/show", '["acc_missing"]')
    assert result.returncode != 0
    for kind in ("acc_missing", "acc_a", "acc_b", "acc_c"):
        assert kind in result.stderr
