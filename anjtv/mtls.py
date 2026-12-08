"""Optional mutual TLS listener for self-built boxes (REQ-024).

When `ANJTV_CLIENT_CA_FILE` is set, the backend also listens on `ANJTV_MTLS_ADDRESS` (`IP:PORT`)
with TLS that requires a client certificate signed by that CA. The device token is still checked
by the API as usual. The CRL next to the CA file is reloaded whenever it changes, so
`anjtv-device-cert revoke` takes effect on the next connection without a restart.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import os
import ssl
import threading
from collections.abc import Mapping
from typing import Any

import uvicorn

from anjtv.access.pki import Pki
from anjtv.settings import SettingsError

WILDCARDS = {"0.0.0.0", "::"}

log = logging.getLogger(__name__)


def settings(environ: Mapping[str, str] | None = None) -> tuple[str, str, int] | None:
    """(CA file, IP, port) when mTLS is on, None when `ANJTV_CLIENT_CA_FILE` is unset."""
    env = os.environ if environ is None else environ
    ca_file = env.get("ANJTV_CLIENT_CA_FILE", "").strip()
    if not ca_file:
        return None
    raw = env.get("ANJTV_MTLS_ADDRESS", "").strip()
    if not raw:
        raise SettingsError(
            "ANJTV_MTLS_ADDRESS: required when ANJTV_CLIENT_CA_FILE is set"
        )
    host, sep, port = raw.rpartition(":")
    host = host.strip("[]")
    try:
        ipaddress.ip_address(host)
        port_number = int(port)
    except ValueError:
        raise SettingsError(
            f"ANJTV_MTLS_ADDRESS: expected IP:PORT, got {raw}"
        ) from None
    if not sep or not 0 < port_number < 65536:
        raise SettingsError(f"ANJTV_MTLS_ADDRESS: expected IP:PORT, got {raw}")
    if host in WILDCARDS:
        raise SettingsError(
            "ANJTV_MTLS_ADDRESS: would listen on every interface; use one address"
        )
    return ca_file, host, port_number


class ReloadingContext:
    """A server SSLContext that swaps in a fresh one when the CRL file changes.

    OpenSSL can't drop a CRL from a loaded context, so each change builds a new context, and the
    handshake callback (called for every ClientHello, with or without SNI) moves the connection
    onto it.
    """

    def __init__(self, pki: Pki):
        self.pki = pki
        self._lock = threading.Lock()
        self._crl_mtime: float | None = None
        self.context = self._build()

    def _crl_stamp(self) -> float | None:
        try:
            return self.pki.crl.stat().st_mtime_ns
        except FileNotFoundError:
            return None

    def _build(self) -> ssl.SSLContext:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(self.pki.server_crt, self.pki.server_key)
        ctx.load_verify_locations(cafile=str(self.pki.ca_crt))
        ctx.verify_mode = ssl.CERT_REQUIRED
        self._crl_mtime = self._crl_stamp()
        if self._crl_mtime is not None:
            ctx.load_verify_locations(cafile=str(self.pki.crl))
            ctx.verify_flags |= ssl.VERIFY_CRL_CHECK_LEAF
        ctx.sni_callback = self._on_hello
        return ctx

    def current(self) -> ssl.SSLContext:
        with self._lock:
            if self._crl_stamp() != self._crl_mtime:
                log.info("client certificate revocation list changed; reloading")
                self.context = self._build()
            return self.context

    def _on_hello(
        self, ssl_obj: ssl.SSLObject, server_name: str | None, _ctx: ssl.SSLContext
    ) -> None:
        latest = self.current()
        if ssl_obj.context is not latest:
            ssl_obj.context = latest


class _TlsConfig(uvicorn.Config):
    """uvicorn config whose SSL context is ours (uvicorn's own can't check a CRL)."""

    def __init__(self, app: Any, tls: ssl.SSLContext, **kwargs: Any) -> None:
        super().__init__(app, **kwargs)
        self._tls = tls

    def load(self) -> None:
        super().load()
        self.ssl = self._tls


def start(
    app: Any, environ: Mapping[str, str] | None = None
) -> threading.Thread | None:
    """Start the mTLS listener in a background thread; None when mTLS is off.

    The main listener keeps the signal handlers, so stopping the service stops both.
    """
    config = settings(environ)
    if config is None:
        return None
    ca_file, host, port = config
    pki = Pki(ca_file)
    pki.ensure_server_cert(host)
    tls = ReloadingContext(pki)
    server = uvicorn.Server(_TlsConfig(app, tls.context, host=host, port=port))
    log.info(
        "mTLS listener on %s:%d (client certificates from %s)", host, port, ca_file
    )
    thread = threading.Thread(
        target=lambda: asyncio.run(server.serve()), name="anjtv-mtls", daemon=True
    )
    thread.start()
    return thread
