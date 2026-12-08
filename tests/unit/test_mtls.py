"""[REQ-024] Optional mutual TLS listener: CA-signed client certificates, live CRL reload."""

import shutil
import socket
import ssl
import time

import pytest

from anjtv import mtls
from anjtv.access.pki import Pki
from anjtv.settings import SettingsError

pytestmark = pytest.mark.skipif(
    shutil.which("openssl") is None, reason="needs the openssl command"
)


async def _app(scope, receive, send):
    if scope["type"] != "http":
        return
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"ok"})


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _client_cert(pki, tmp_path, name):
    key, csr, crt = (
        tmp_path / f"{name}.key",
        tmp_path / f"{name}.csr",
        tmp_path / f"{name}.crt",
    )
    pki.new_key_and_csr(key, csr, name)
    pki.sign(csr, crt, "client_ext")
    return crt, key


def _get(port, pki, cert=None):
    ctx = ssl.create_default_context(cafile=str(pki.ca_crt))
    if cert:
        ctx.load_cert_chain(*cert)
    with (
        socket.create_connection(("127.0.0.1", port), timeout=5) as raw,
        ctx.wrap_socket(raw, server_hostname="127.0.0.1") as tls,
    ):
        tls.sendall(b"GET / HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
        return tls.recv(100).split(b"\r\n")[0]


def _refused(port, pki, cert=None):
    """TLS 1.3 reports a rejected client certificate after the client's handshake, on read."""
    try:
        return _get(port, pki, cert) == b""
    except (ssl.SSLError, ConnectionError):
        return True


@pytest.mark.req("REQ-024")
@pytest.mark.parametrize(
    "env, message",
    [
        ({"ANJTV_CLIENT_CA_FILE": "/x/ca.crt"}, "required"),
        (
            {"ANJTV_CLIENT_CA_FILE": "/x/ca.crt", "ANJTV_MTLS_ADDRESS": "host:4443"},
            "IP:PORT",
        ),
        (
            {"ANJTV_CLIENT_CA_FILE": "/x/ca.crt", "ANJTV_MTLS_ADDRESS": "0.0.0.0:4443"},
            "every interface",
        ),
    ],
)
def test_bad_settings_named(env, message):
    with pytest.raises(SettingsError, match=f"ANJTV_MTLS_ADDRESS.*{message}"):
        mtls.settings(env)


@pytest.mark.req("REQ-024")
def test_off_without_ca_file_and_ipv6_parsed():
    assert mtls.settings({}) is None
    env = {
        "ANJTV_CLIENT_CA_FILE": "/x/ca.crt",
        "ANJTV_MTLS_ADDRESS": "[fd7a:115c::1]:4443",
    }
    assert mtls.settings(env) == ("/x/ca.crt", "fd7a:115c::1", 4443)


@pytest.mark.req("REQ-024")
def test_listener_requires_ca_signed_cert_and_reloads_crl(tmp_path):
    port = _free_port()
    pki = Pki(tmp_path / "pki" / "ca.crt")
    env = {
        "ANJTV_CLIENT_CA_FILE": str(pki.ca_crt),
        "ANJTV_MTLS_ADDRESS": f"127.0.0.1:{port}",
    }
    assert mtls.start(_app, env) is not None
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            break
        except OSError:
            time.sleep(0.1)

    assert _refused(port, pki)  # no client certificate
    cert = _client_cert(pki, tmp_path, "box")
    assert _get(port, pki, cert) == b"HTTP/1.1 200 OK"

    pki._openssl(
        "ca", "-batch", "-config", str(pki.dir / "openssl.cnf"), "-revoke", str(cert[0])
    )
    time.sleep(0.01)  # a distinct CRL mtime
    pki.update_crl()
    assert _refused(port, pki, cert)
    assert _get(port, pki, _client_cert(pki, tmp_path, "other")) == b"HTTP/1.1 200 OK"
