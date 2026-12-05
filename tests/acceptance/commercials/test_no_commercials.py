"""[REQ-011][SPEC-001] Channels work with no commercials yet."""
import json

import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]



@pytest.mark.req("REQ-011")
@pytest.mark.parametrize("commercials_block", ["", '[commercials]\nroot = "{d}/commercials"\n'])
def test_req011_gapless_without_commercials(cli, scratch_dir, commercials_block):
    """[REQ-011][SPEC-001] Empty or unset commercial root still builds gaplessly, with a warning."""
    cli("mkdir", "-p", f"{scratch_dir}/commercials/acc_empty")
    types = '["acc_empty"]' if commercials_block else "[]"
    config = (commercials_block.format(d=scratch_dir) +
              '[[channels]]\nnumber = 94\nname = "No Ads"\n'
              'plex = { library = "TV Shows", collection = "anjtv: Acceptance" }\n'
              f"commercials = {types}\n")
    cli("sh", "-c", f"cat > {scratch_dir}/anjtv.toml <<'X'\n{config}\nX")
    result = cli("anjtv-build", "--config", f"{scratch_dir}/anjtv.toml", "--out",
                 f"{scratch_dir}/confs", "--report", "--json", "--days", "1")
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["channels"]["94"]["gap_seconds"] == 0
    assert "94" in result.stderr and "commercial" in result.stderr.lower()
