"""[REQ-023] The backend listens only on ANJTV_BIND_ADDRESSES."""

import socket

import pytest

from anjtv import listen
from anjtv.settings import SettingsError


@pytest.mark.req("REQ-023")
def test_addresses_parsed_and_deduplicated():
    env = {"ANJTV_BIND_ADDRESSES": "127.0.0.1, 192.168.1.20 127.0.0.1,fd7a:115c::1"}
    assert listen.bind_addresses(env) == ["127.0.0.1", "192.168.1.20", "fd7a:115c::1"]


@pytest.mark.req("REQ-023")
def test_unset_means_loopback_only():
    assert listen.bind_addresses({}) == ["127.0.0.1"]


@pytest.mark.req("REQ-023")
@pytest.mark.parametrize("value", ["0.0.0.0", "::", "127.0.0.1,0.0.0.0", "lan-host"])
def test_wildcards_and_names_refused(value):
    with pytest.raises(SettingsError, match="ANJTV_BIND_ADDRESSES"):
        listen.bind_addresses({"ANJTV_BIND_ADDRESSES": value})


@pytest.mark.req("REQ-023")
def test_sockets_bound_to_each_address():
    sockets = listen.open_sockets(["127.0.0.1"], 0)
    try:
        assert [s.getsockname()[0] for s in sockets] == ["127.0.0.1"]
        assert sockets[0].family == socket.AF_INET
    finally:
        for s in sockets:
            s.close()


@pytest.mark.req("REQ-023")
def test_fs42_server_starts_through_anjtv(monkeypatch):
    from fs42.fs42_server import fs42_server

    monkeypatch.setattr(fs42_server, "uvicorn", fs42_server.uvicorn)  # type: ignore[attr-defined]  # FS42 imports it
    listen.install()
    assert fs42_server.uvicorn.run is listen.run  # type: ignore[attr-defined]
