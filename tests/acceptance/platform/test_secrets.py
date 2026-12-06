"""[REQ-003][SPEC-001] Secrets live only in the env file, never in the repo or output."""
import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]

SECRETS = ("ANJTV_PLEX_URL", "ANJTV_PLEX_TOKEN", "ANJTV_API_KEY", "ANJTV_WEBHOOK_SECRET")
ENV_FILE = "/etc/anjtv/anjtv.env"


@pytest.mark.req("REQ-003")
@pytest.mark.parametrize("missing", ["ANJTV_PLEX_TOKEN", "ANJTV_PLEX_URL"])
def test_req003_missing_variable_named(cli, missing):
    """[REQ-003][SPEC-001] A missing required variable gives an error naming it."""
    result = cli("env", "-u", missing, "anjtv-sync", "--no-env-file")
    assert result.returncode != 0
    assert missing in result.stderr


@pytest.mark.req("REQ-003")
def test_req003_env_file_permissions(cli):
    """[REQ-003][SPEC-001] The env file is root:anjtv, mode 640, and holds every secret."""
    stat = cli("stat", "-c", "%U:%G %a", ENV_FILE)
    assert stat.stdout.strip() == "root:anjtv 640"
    names = cli("sh", "-c", f"cut -d= -f1 {ENV_FILE}").stdout.split()
    assert set(SECRETS) <= set(names)


@pytest.mark.req("REQ-003")
def test_req003_service_loads_env_file_as_anjtv_user(cli):
    """[REQ-003][SPEC-001] The service uses EnvironmentFile= and runs as anjtv."""
    unit = cli("systemctl", "cat", "anjtv.service").stdout
    assert f"EnvironmentFile={ENV_FILE}" in unit
    assert "User=anjtv" in unit


@pytest.mark.req("REQ-003")
def test_req003_cli_env_file_option(cli, scratch_dir):
    """[REQ-003][SPEC-001] --env-file loads another file instead of the default."""
    cli("mkdir", "-p", scratch_dir)
    cli("sh", "-c", f"printf 'ANJTV_PLEX_URL=http://127.0.0.1:9\\n' > {scratch_dir}/t.env")
    result = cli("anjtv-sync", "--env-file", f"{scratch_dir}/t.env")
    assert result.returncode != 0
    assert "ANJTV_PLEX_TOKEN" in result.stderr


@pytest.mark.req("REQ-003")
def test_req003_secrets_never_printed(cli):
    """[REQ-003][SPEC-001] Secret values never appear in output, even on failure."""
    values = {name: f"acceptance-fake-{name.lower()}-7f3a9c" for name in SECRETS}
    values["ANJTV_PLEX_URL"] = "http://127.0.0.1:9"
    result = cli("anjtv-sync", "--no-env-file", env=values)
    assert result.returncode != 0
    for name in ("ANJTV_PLEX_TOKEN", "ANJTV_API_KEY", "ANJTV_WEBHOOK_SECRET"):
        assert values[name] not in result.stdout + result.stderr


@pytest.mark.req("REQ-003")
def test_req003_repo_has_no_secrets_and_documents_them(cli):
    """[REQ-003][SPEC-001] Tracked files hold no secrets; .env.example lists every variable, empty."""
    leaked = cli("git", "-C", "/opt/anjtv", "grep", "-nE",
                 r"X-Plex-Token=[A-Za-z0-9_-]{10,}|\"api_key\"\s*:\s*\"[^\"]+\"")
    assert leaked.stdout == ""
    example = cli("cat", "/opt/anjtv/.env.example").stdout
    for name in SECRETS:
        assert f"\n{name}=\n" in "\n" + example + "\n"
