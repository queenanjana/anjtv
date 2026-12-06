"""[REQ-024][SPEC-001] Optional mutual TLS for self-built boxes."""
import os
import subprocess

import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]



def _curl(*args):
    return subprocess.run(["curl", "-sS", "-o", "/dev/null", "-w", "%{http_code}", *args],
                          capture_output=True, text=True, timeout=30)


@pytest.mark.req("REQ-024")
def test_req024_client_cert_required_and_revocable(cli, scratch_dir):
    """[REQ-024][SPEC-001] mTLS listener needs a CA-signed cert; revoked certs fail."""
    url = os.environ["ACCEPTANCE_MTLS_URL"] + "/v1/channels"
    ca = os.environ["ACCEPTANCE_MTLS_CA_FILE"]
    auth = f"Authorization: Bearer {os.environ['ACCEPTANCE_DEVICE_TOKEN']}"
    assert _curl("--cacert", ca, "-H", auth, url).returncode != 0  # handshake refused without cert

    issued = cli("anjtv-device-cert", "issue", "acceptance-box", "--out", scratch_dir)
    assert issued.returncode == 0, issued.stderr
    for name in ("acceptance-box.crt", "acceptance-box.key"):
        cli("cp", f"{scratch_dir}/{name}", f"/tmp/{name}")
    cert = ["--cert", "/tmp/acceptance-box.crt", "--key", "/tmp/acceptance-box.key"]
    ok = _curl("--cacert", ca, *cert, "-H", auth, url)
    assert ok.stdout == "200"

    cli("anjtv-device-cert", "revoke", "acceptance-box")
    assert _curl("--cacert", ca, *cert, "-H", auth, url).returncode != 0
