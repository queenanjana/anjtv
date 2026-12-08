"""Listen only on `ANJTV_BIND_ADDRESSES` (REQ-023).

FS42 binds `server_host` from main_config.json (0.0.0.0 by default). anjtv replaces FS42's
uvicorn start with one that opens a socket per configured address, so the backend is never
reachable on an address nobody chose. Unset means 127.0.0.1 only.
"""

from __future__ import annotations

import ipaddress
import logging
import os
import socket
import types
from typing import Any

import uvicorn

from anjtv.settings import SettingsError

DEFAULT_ADDRESSES = ("127.0.0.1",)
WILDCARDS = {"0.0.0.0", "::"}

log = logging.getLogger(__name__)


def bind_addresses(environ: dict[str, str] | None = None) -> list[str]:
    """Parse the comma- or space-separated list; wildcards and invalid addresses are refused."""
    raw = (os.environ if environ is None else environ).get("ANJTV_BIND_ADDRESSES", "")
    addresses = [a for a in raw.replace(",", " ").split() if a]
    if not addresses:
        log.warning("ANJTV_BIND_ADDRESSES is not set; listening on 127.0.0.1 only")
        return list(DEFAULT_ADDRESSES)
    for address in addresses:
        try:
            ipaddress.ip_address(address)
        except ValueError:
            raise SettingsError(
                f"ANJTV_BIND_ADDRESSES: not an IP address: {address}"
            ) from None
        if address in WILDCARDS:
            raise SettingsError(
                f"ANJTV_BIND_ADDRESSES: {address} would listen on every interface; "
                "list the LAN and tailnet addresses instead"
            )
    return list(dict.fromkeys(addresses))


def open_sockets(addresses: list[str], port: int) -> list[socket.socket]:
    sockets = []
    for address in addresses:
        family = socket.AF_INET6 if ":" in address else socket.AF_INET
        sock = socket.socket(family, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((address, port))
        sockets.append(sock)
    return sockets


def run(app: Any, host: str = "", port: int = 4242, **kwargs: Any) -> None:
    """Drop-in for `uvicorn.run` that ignores `host` and binds the configured addresses."""
    addresses = bind_addresses()
    log.info("listening on %s, port %d", ", ".join(addresses), port)
    from anjtv import mtls

    mtls.start(app)  # REQ-024: optional client-certificate listener beside this one
    server = uvicorn.Server(uvicorn.Config(app, port=port, **kwargs))
    server.run(sockets=open_sockets(addresses, port))


def install() -> None:
    """Make FS42's server start through `run` instead of binding `server_host` itself."""
    from fs42.fs42_server import fs42_server

    fs42_server.uvicorn = types.SimpleNamespace(run=run)  # type: ignore[attr-defined,assignment]  # swap FS42's uvicorn
