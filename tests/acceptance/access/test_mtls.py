"""[REQ-024][SPEC-001] Optional mutual TLS for self-built boxes."""
# Change history
# 2026-12-06T16:20:00.000Z SPEC-001 (REQ-024): enabled by SPEC-001-UC-029-T02 (was pending). The
#   test runner isn't the backend host, so the issued key, certificate and CA are now read back
#   with the CLI into a local folder (previously copied to /tmp on the backend host, where curl
#   couldn't see them), and the CA comes from the issued files instead of ACCEPTANCE_MTLS_CA_FILE.
#   Same assertions. Approved by: 223433117+queenanjana@users.noreply.github.com (chat; SPEC-001 plan).
import os
import subprocess

import pytest

pytestmark = [pytest.mark.spec("SPEC-001")]



def _curl(*args):
    return subprocess.run(["curl", "-sS", "-o", "/dev/null", "-w", "%{http_code}", *args],
                          capture_output=True, text=True, timeout=30)


@pytest.mark.req("REQ-024")
def test_req024_client_cert_required_and_revocable(cli, scratch_dir, tmp_path):
    """[REQ-024][SPEC-001] mTLS listener needs a CA-signed cert; revoked certs fail."""
    url = os.environ["ACCEPTANCE_MTLS_URL"] + "/v1/channels"
    auth = f"Authorization: Bearer {os.environ['ACCEPTANCE_DEVICE_TOKEN']}"

    issued = cli("anjtv-device-cert", "issue", "acceptance-box", "--out", scratch_dir)
    assert issued.returncode == 0, issued.stderr
    for name in ("acceptance-box.crt", "acceptance-box.key", "ca.crt"):
        (tmp_path / name).write_text(cli("cat", f"{scratch_dir}/{name}").stdout)
    (tmp_path / "acceptance-box.key").chmod(0o600)
    ca = str(tmp_path / "ca.crt")
    assert _curl("--cacert", ca, "-H", auth, url).returncode != 0  # handshake refused without cert

    cert = ["--cert", str(tmp_path / "acceptance-box.crt"), "--key", str(tmp_path / "acceptance-box.key")]
    ok = _curl("--cacert", ca, *cert, "-H", auth, url)
    assert ok.stdout == "200"

    assert cli("anjtv-device-cert", "revoke", "acceptance-box").returncode == 0
    assert _curl("--cacert", ca, *cert, "-H", auth, url).returncode != 0
