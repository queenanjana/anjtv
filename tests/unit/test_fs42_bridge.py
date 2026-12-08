"""[REQ-003] FS42's api_key comes from ANJTV_API_KEY, never from main_config.json."""

import pytest

from anjtv import fs42_bridge, server
from fs42.station_manager import StationManager


@pytest.mark.req("REQ-003")
def test_env_api_key_overrides_main_config():
    conf = {"api_key": "from-file"}
    fs42_bridge.apply_env_overrides(conf, {"ANJTV_API_KEY": "from-env"})
    assert conf["api_key"] == "from-env"


@pytest.mark.req("REQ-003")
def test_no_env_key_leaves_config_alone():
    conf = {"api_key": "from-file"}
    fs42_bridge.apply_env_overrides(conf, {})
    assert conf["api_key"] == "from-file"


@pytest.mark.req("REQ-003")
def test_install_applies_overrides_on_every_load(monkeypatch):
    monkeypatch.setattr(
        StationManager, "load_main_config", StationManager.load_main_config
    )
    monkeypatch.setattr(
        fs42_bridge,
        "_ORIGINAL",
        lambda self: self.server_conf.update(api_key="from-file"),
    )
    monkeypatch.setenv("ANJTV_API_KEY", "from-env")
    fs42_bridge.install()
    fake = type("Fake", (), {"server_conf": {}})()
    StationManager.load_main_config(fake)
    assert fake.server_conf["api_key"] == "from-env"


@pytest.mark.req("REQ-003")
def test_server_requires_api_key(monkeypatch, capsys):
    monkeypatch.delenv("ANJTV_API_KEY", raising=False)
    assert server.main(["--no-env-file"]) != 0
    assert "ANJTV_API_KEY" in capsys.readouterr().err
