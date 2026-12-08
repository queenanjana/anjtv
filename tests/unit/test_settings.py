"""[REQ-003][REQ-026] Settings loading, required variables and secret redaction."""

import argparse
import logging
import os
from pathlib import Path

import pytest

from anjtv import cli_support, settings

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in list(os.environ):
        if name.startswith("ANJTV_"):
            monkeypatch.delenv(name)


@pytest.mark.req("REQ-003")
def test_parse_env_file_handles_comments_quotes_and_export(tmp_path):
    env = tmp_path / "a.env"
    env.write_text(
        "# c\n\nANJTV_A=1\nexport ANJTV_B='two words'\nANJTV_C=\"x=y\"\n",
        encoding="utf-8",
    )
    assert settings.parse_env_file(env) == {
        "ANJTV_A": "1",
        "ANJTV_B": "two words",
        "ANJTV_C": "x=y",
    }


@pytest.mark.req("REQ-003")
def test_parse_env_file_rejects_bad_line_without_echoing_it(tmp_path):
    env = tmp_path / "a.env"
    env.write_text("supersecretvalue\n", encoding="utf-8")
    with pytest.raises(settings.SettingsError) as err:
        settings.parse_env_file(env)
    assert "a.env:1" in str(err.value) and "supersecretvalue" not in str(err.value)


@pytest.mark.req("REQ-003")
def test_environment_wins_over_file(tmp_path, monkeypatch):
    env = tmp_path / "a.env"
    env.write_text("ANJTV_DB_PATH=/file\nANJTV_MEDIA_DIRS=/m\n", encoding="utf-8")
    monkeypatch.setenv("ANJTV_DB_PATH", "/env")
    settings.load_env_file(env, required=True)
    assert os.environ["ANJTV_DB_PATH"] == "/env"
    assert os.environ["ANJTV_MEDIA_DIRS"] == "/m"


@pytest.mark.req("REQ-003")
def test_explicit_env_file_must_exist(tmp_path):
    with pytest.raises(settings.SettingsError, match="not found"):
        settings.load_env_file(tmp_path / "missing.env", required=True)
    settings.load_env_file(tmp_path / "missing.env", required=False)


@pytest.mark.req("REQ-003")
def test_require_names_every_missing_variable(monkeypatch):
    monkeypatch.setenv("ANJTV_DB_PATH", "/db")
    with pytest.raises(settings.SettingsError) as err:
        settings.require("ANJTV_DB_PATH", "ANJTV_MEDIA_DIRS", "ANJTV_API_KEY")
    assert "ANJTV_MEDIA_DIRS" in str(err.value) and "ANJTV_API_KEY" in str(err.value)
    assert "ANJTV_DB_PATH" not in str(err.value)


@pytest.mark.req("REQ-003")
def test_redact_hides_every_secret(monkeypatch):
    monkeypatch.setenv("ANJTV_PLEX_TOKEN", "tok123")
    monkeypatch.setenv("ANJTV_API_KEY", "key456")
    assert (
        settings.redact("a tok123 b key456")
        == f"a {settings.REDACTED} b {settings.REDACTED}"
    )


@pytest.mark.req("REQ-003")
def test_log_filter_redacts_messages_and_tracebacks(monkeypatch, caplog):
    monkeypatch.setenv("ANJTV_WEBHOOK_SECRET", "hook789")
    logger = logging.getLogger("anjtv.test")
    caplog.handler.addFilter(settings.RedactingFilter())
    try:
        raise ValueError("bad hook789")
    except ValueError:
        logger.exception("failed with %s", "hook789")
    assert "hook789" not in caplog.text


@pytest.mark.req("REQ-003")
@pytest.mark.parametrize(
    "argv, expected",
    [([], "default"), (["--no-env-file"], None), (["--env-file", "x.env"], "x.env")],
)
def test_cli_env_file_options(monkeypatch, argv, expected):
    seen = []
    monkeypatch.setattr(
        settings, "load_env_file", lambda path, required: seen.append(path)
    )
    cli_support.run(argparse.ArgumentParser(prog="t"), lambda args: 0, argv)
    if expected is None:
        assert seen == []
    elif expected == "default":
        assert seen == [settings.DEFAULT_ENV_FILE]
    else:
        assert seen == [Path(expected)]


@pytest.mark.req("REQ-003")
def test_cli_settings_error_exits_non_zero_without_secret(monkeypatch, capsys):
    monkeypatch.setenv("ANJTV_API_KEY", "key456")

    def body(args):
        raise settings.SettingsError("bad value key456 for ANJTV_DB_PATH")

    code = cli_support.run(argparse.ArgumentParser(prog="t"), body, ["--no-env-file"])
    err = capsys.readouterr().err
    assert (
        code == cli_support.EXIT_SETTINGS
        and "ANJTV_DB_PATH" in err
        and "key456" not in err
    )


@pytest.mark.req("REQ-003")
@pytest.mark.req("REQ-026")
def test_env_example_lists_every_variable_empty():
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    names = {
        line.split("=")[0]: line.split("=", 1)[1]
        for line in lines
        if line and not line.startswith("#")
    }
    for name in settings.SECRET_NAMES + (
        "ANJTV_DB_PATH",
        "ANJTV_MEDIA_DIRS",
        "ANJTV_COMMERCIALS_DIR",
        "ANJTV_PLEX_PATH_MAP",
        "ANJTV_LOCAL_TIMEZONE",
    ):
        assert names.get(name) == "", name
    assert all(value == "" for value in names.values())
