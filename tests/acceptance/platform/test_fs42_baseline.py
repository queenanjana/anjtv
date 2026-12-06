"""[REQ-001][SPEC-001] FieldStation42 fork baseline."""
import pytest

pytestmark = [pytest.mark.spec("SPEC-001")]


@pytest.mark.req("REQ-001")
def test_req001_fs42_console_and_api_served(base_url, admin):
    """[REQ-001][SPEC-001] FS42 web console and summary API answer on the backend port."""
    assert admin("GET", "/").status_code == 200
    summary = admin("GET", "/summary/")
    assert summary.status_code == 200


@pytest.mark.req("REQ-001")
def test_req001_licence_and_package_layout(cli):
    """[REQ-001][SPEC-001] FS42 MPL-2.0 licence is kept and the anjtv package exists."""
    licence = cli("cat", "/opt/anjtv/current/LICENSE")
    assert licence.returncode == 0 and "Mozilla Public License" in licence.stdout
    assert cli("test", "-d", "/opt/anjtv/current/anjtv").returncode == 0
