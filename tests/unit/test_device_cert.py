"""[REQ-024] `anjtv-device-cert issue/revoke`."""

import shutil
import subprocess

import pytest

from anjtv import device_cert
from anjtv.access.pki import Pki

pytestmark = pytest.mark.skipif(
    shutil.which("openssl") is None, reason="needs the openssl command"
)


def _verify(pki, crt):
    return subprocess.run(
        [
            "openssl",
            "verify",
            "-crl_check",
            "-CAfile",
            str(pki.ca_crt),
            "-CRLfile",
            str(pki.crl),
            str(crt),
        ],
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture
def pki(tmp_path, monkeypatch):
    p = Pki(tmp_path / "pki" / "ca.crt")
    monkeypatch.setenv("ANJTV_CLIENT_CA_FILE", str(p.ca_crt))
    return p


@pytest.mark.req("REQ-024")
def test_issue_creates_ca_signed_client_cert(pki, tmp_path, capsys):
    out = tmp_path / "out"
    assert (
        device_cert.main(["--no-env-file", "issue", "living-room", "--out", str(out)])
        == 0
    )
    crt = out / "living-room.crt"
    assert (out / "living-room.key").stat().st_mode & 0o077 == 0
    assert (out / "ca.crt").read_bytes() == pki.ca_crt.read_bytes()
    assert _verify(pki, crt).returncode == 0
    text = subprocess.run(
        [
            "openssl",
            "x509",
            "-in",
            str(crt),
            "-noout",
            "-subject",
            "-nameopt",
            "RFC2253",
            "-ext",
            "extendedKeyUsage",
        ],
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    assert "subject=CN=living-room" in text and "TLS Web Client Authentication" in text
    assert pki.ca_key.stat().st_mode & 0o077 == 0


@pytest.mark.req("REQ-024")
def test_revoke_fails_verification_and_reissue_works(pki, tmp_path):
    out = tmp_path / "out"
    device_cert.main(["--no-env-file", "issue", "box", "--out", str(out)])
    old = (out / "box.crt").read_bytes()
    assert device_cert.main(["--no-env-file", "revoke", "box"]) == 0
    (tmp_path / "old.crt").write_bytes(old)
    assert (
        "revoked"
        in _verify(pki, tmp_path / "old.crt").stdout
        + _verify(pki, tmp_path / "old.crt").stderr
    )
    assert (
        device_cert.main(["--no-env-file", "revoke", "box"]) == 1
    )  # nothing left to revoke
    device_cert.main(["--no-env-file", "issue", "box", "--out", str(out)])
    assert _verify(pki, out / "box.crt").returncode == 0


@pytest.mark.req("REQ-024")
@pytest.mark.parametrize(
    "argv", [["issue", "../etc"], ["issue", "bad name"], ["revoke", ""]]
)
def test_bad_device_names_refused(pki, argv, capsys):
    assert device_cert.main(["--no-env-file", *argv]) == 2
    assert "device name" in capsys.readouterr().err


@pytest.mark.req("REQ-024")
def test_missing_ca_setting_named(monkeypatch, capsys):
    monkeypatch.delenv("ANJTV_CLIENT_CA_FILE", raising=False)
    assert device_cert.main(["--no-env-file", "issue", "box"]) == 2
    assert "ANJTV_CLIENT_CA_FILE" in capsys.readouterr().err
