"""[REQ-002][SPEC-001] Single channel config file."""
import pytest

pytestmark = [pytest.mark.spec("SPEC-001")]


VALID = '''
[[channels]]
number = 90
name = "Acceptance Test Channel"
plex = {{ library = "TV Shows", collection = "anjtv: Acceptance" }}
commercials = false
'''


@pytest.mark.req("REQ-002")
def test_req002_valid_config_generates_station(cli, scratch_dir):
    """[REQ-002][SPEC-001] A valid config generates one FS42 station config per channel."""
    cli("mkdir", "-p", f"{scratch_dir}/commercials")
    cli("sh", "-c", f"cat > {scratch_dir}/anjtv.toml <<'X'\n{VALID.format(media=scratch_dir)}\nX")
    result = cli("anjtv-build", "--config", f"{scratch_dir}/anjtv.toml", "--out", f"{scratch_dir}/confs",
                 env={"ANJTV_COMMERCIALS_DIR": f"{scratch_dir}/commercials"})
    assert result.returncode == 0, result.stderr
    listing = cli("ls", f"{scratch_dir}/confs")
    assert len([f for f in listing.stdout.split() if f.endswith(".json")]) == 1


@pytest.mark.req("REQ-002")
@pytest.mark.parametrize("bad, field", [
    ('[[channels]]\nname = "No Number"\n', "number"),
    ('[[channels]]\nnumber = 2\nname = "A"\n[[channels]]\nnumber = 2\nname = "B"\n', "number"),
    ('[[channels]]\nnumber = 2\nname = "A"\ncommercials = ["nope"]\n', "commercials"),
])
def test_req002_invalid_config_names_field_and_changes_nothing(cli, scratch_dir, bad, field):
    """[REQ-002][SPEC-001] Invalid config exits non-zero, names the field, writes nothing."""
    cli("mkdir", "-p", scratch_dir)
    cli("sh", "-c", f"cat > {scratch_dir}/anjtv.toml <<'X'\n{bad}\nX")
    result = cli("anjtv-build", "--config", f"{scratch_dir}/anjtv.toml", "--out", f"{scratch_dir}/confs")
    assert result.returncode != 0
    assert field in result.stderr
    assert cli("test", "-e", f"{scratch_dir}/confs").returncode != 0


@pytest.mark.pending  # needs the admin channels API (PHASE-06)
@pytest.mark.req("REQ-002")
def test_req002_export_import_round_trip(cli, admin, scratch_dir):
    """[REQ-002][SPEC-001] --export writes the DB line-up as TOML; --import restores it."""
    before = admin("GET", "/v1/admin/channels").json()["channels"]
    cli("mkdir", "-p", scratch_dir)
    assert cli("anjtv-build", "--export", f"{scratch_dir}/lineup.toml").returncode == 0
    assert cli("anjtv-build", "--import", f"{scratch_dir}/lineup.toml").returncode == 0
    assert admin("GET", "/v1/admin/channels").json()["channels"] == before


@pytest.mark.pending  # needs the admin channels API (PHASE-06)
@pytest.mark.req("REQ-002")
def test_req002_invalid_import_changes_nothing(cli, admin, scratch_dir):
    """[REQ-002][SPEC-001] An invalid import is refused and the line-up is unchanged."""
    before = admin("GET", "/v1/admin/channels").json()["channels"]
    cli("mkdir", "-p", scratch_dir)
    cli("sh", "-c", f"printf '[[channels]]\\nname = \"No Number\"\\n' > {scratch_dir}/bad.toml")
    result = cli("anjtv-build", "--import", f"{scratch_dir}/bad.toml")
    assert result.returncode != 0 and "number" in result.stderr
    assert admin("GET", "/v1/admin/channels").json()["channels"] == before
