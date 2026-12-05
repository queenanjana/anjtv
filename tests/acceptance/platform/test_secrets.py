"""[REQ-003][SPEC-001] Plex secrets stay out of the repo and logs."""
import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]



@pytest.mark.req("REQ-003")
def test_req003_missing_token_names_variable(cli):
    """[REQ-003][SPEC-001] Missing ANJTV_PLEX_TOKEN gives a clear error."""
    result = cli("env", "-u", "ANJTV_PLEX_TOKEN", "anjtv-sync", "--no-env-file")
    assert result.returncode != 0
    assert "ANJTV_PLEX_TOKEN" in result.stderr


@pytest.mark.req("REQ-003")
def test_req003_token_never_printed(cli):
    """[REQ-003][SPEC-001] A bad token is never echoed in output."""
    marker = "acceptance-fake-token-7f3a9c"
    result = cli("anjtv-sync", "--no-env-file",
                 env={"ANJTV_PLEX_URL": "http://127.0.0.1:9", "ANJTV_PLEX_TOKEN": marker})
    assert result.returncode != 0
    assert marker not in result.stdout + result.stderr


@pytest.mark.req("REQ-003")
def test_req003_repo_has_no_plex_secrets(cli):
    """[REQ-003][SPEC-001] Tracked files hold no Plex token values."""
    result = cli("git", "-C", "/opt/anjtv", "grep", "-nE", "X-Plex-Token=[A-Za-z0-9_-]{10,}")
    assert result.stdout == ""
