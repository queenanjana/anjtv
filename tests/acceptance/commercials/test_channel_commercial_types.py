"""[REQ-010][SPEC-001] Per-channel commercial types."""
import json

import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]


SAMPLE = "/opt/anjtv/tests/acceptance/fixtures/commercial_30s.mp4"


def _setup(cli, scratch_dir, channel_commercials):
    for kind in ("acc_a", "acc_b", "acc_c"):
        cli("mkdir", "-p", f"{scratch_dir}/commercials/{kind}")
        for i in range(3):
            cli("cp", SAMPLE, f"{scratch_dir}/commercials/{kind}/{kind}_{i}.mp4")
    config = (f'[[channels]]\nnumber = 93\n'
              f'name = "Types"\nplex = {{ library = "TV Shows", collection = "anjtv: Acceptance" }}\n'
              f"commercials = {channel_commercials}\n")
    cli("sh", "-c", f"cat > {scratch_dir}/anjtv.toml <<'X'\n{config}\nX")
    return cli("anjtv-build", "--config", f"{scratch_dir}/anjtv.toml", "--out",
               f"{scratch_dir}/confs", "--report", "--json", "--days", "2",
               env={"ANJTV_COMMERCIALS_DIR": f"{scratch_dir}/commercials"})


@pytest.mark.req("REQ-010")
def test_req010_breaks_use_only_listed_types(cli, scratch_dir):
    """[REQ-010][SPEC-001] Breaks use only the channel's types."""
    report = json.loads(_setup(cli, scratch_dir, '["acc_a", "acc_b"]').stdout)
    played = report["channels"]["93"]["commercial_plays_by_type"]
    assert set(played) <= {"acc_a", "acc_b"} and played


@pytest.mark.req("REQ-010")
def test_req010_weights_respected(cli, scratch_dir):
    """[REQ-010][SPEC-001] Weights set the mix (3:1 within a 15% margin)."""
    report = json.loads(_setup(cli, scratch_dir, "{ acc_a = 3, acc_b = 1 }").stdout)
    played = report["channels"]["93"]["commercial_plays_by_type"]
    ratio = played["acc_a"] / played["acc_b"]
    assert 3 * 0.85 <= ratio <= 3 * 1.15


@pytest.mark.req("REQ-010")
def test_req010_commercial_free_channel(cli, scratch_dir):
    """[REQ-010][SPEC-001] commercials = false schedules no commercials."""
    report = json.loads(_setup(cli, scratch_dir, "false").stdout)
    assert report["channels"]["93"]["commercial_plays_by_type"] == {}


@pytest.mark.req("REQ-010")
def test_req010_unknown_type_lists_available(cli, scratch_dir):
    """[REQ-010][SPEC-001] An unknown type fails and lists the available ones."""
    result = _setup(cli, scratch_dir, '["acc_missing"]')
    assert result.returncode != 0
    for kind in ("acc_missing", "acc_a", "acc_b", "acc_c"):
        assert kind in result.stderr
