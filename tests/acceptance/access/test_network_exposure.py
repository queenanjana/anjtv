"""[REQ-023][SPEC-001] Network exposure: configured bind addresses, tailnet HTTPS."""
import os

import pytest

pytestmark = [pytest.mark.spec("SPEC-001")]



def _env_value(cli, name):
    return cli("sh", "-c", f". /etc/anjtv/anjtv.env && printf %s \"${name}\"").stdout


@pytest.mark.req("REQ-023")
def test_req023_listens_only_on_configured_addresses(cli):
    """[REQ-023][SPEC-001] The service binds only ANJTV_BIND_ADDRESSES, never 0.0.0.0 or ::."""
    allowed = set(_env_value(cli, "ANJTV_BIND_ADDRESSES").replace(",", " ").split())
    sockets = cli("ss", "-ltnH", "sport", "=", ":4242").stdout.split("\n")
    addresses = {line.split()[3].rsplit(":", 1)[0].strip("[]") for line in sockets if line.strip()}
    assert addresses and addresses <= allowed
    assert not addresses & {"0.0.0.0", "*", "::"}


@pytest.mark.req("REQ-023")
@pytest.mark.pending  # SPEC-001-PHASE-08
def test_req023_tailnet_https_and_tag(cli):
    """[REQ-023][SPEC-001] Tailnet access is HTTPS via tailscale serve, tagged anjtv-server."""
    assert "tag:anjtv-server" in cli("tailscale", "status", "--self", "--json").stdout
    serve = cli("tailscale", "serve", "status").stdout
    assert "https://" in serve and "4242" in serve


@pytest.mark.req("REQ-023")
@pytest.mark.pending  # SPEC-001-PHASE-08
def test_req023_untagged_tailnet_peer_refused():
    """[REQ-023][SPEC-001] A tailnet device without tag:anjtv-client can't connect.

    Run from a staging tailnet node that is not tagged (ACCEPTANCE_UNTAGGED_RUNNER=1).
    """
    import socket
    if os.environ.get("ACCEPTANCE_UNTAGGED_RUNNER") != "1":
        pytest.fail("must run on an untagged tailnet node")
    host = os.environ["ACCEPTANCE_TAILNET_HOST"]
    with pytest.raises(OSError):
        socket.create_connection((host, 443), timeout=5)
