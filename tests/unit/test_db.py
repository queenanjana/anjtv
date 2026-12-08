"""[REQ-025] One SQLite file: versioned anjtv_ migrations; FS42 pointed at the same file."""

import sqlite3

import pytest

from anjtv import db, fs42_bridge, migrate

TABLES = {
    "anjtv_channels",
    "anjtv_media_items",
    "anjtv_sync_runs",
    "anjtv_devices",
    "anjtv_device_pairings",
}


def _tables(path):
    with sqlite3.connect(path) as connection:
        return {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }


@pytest.mark.req("REQ-025")
def test_migrate_creates_anjtv_tables_once(tmp_path):
    path = tmp_path / "sub" / "anjtv.db"
    assert db.migrate(path) == [version for version, _, _ in db._migrations()]
    assert TABLES <= _tables(path)
    assert db.migrate(path) == []


@pytest.mark.req("REQ-025")
def test_migrations_keep_existing_fs42_tables(tmp_path):
    path = tmp_path / "anjtv.db"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE catalog_entries (id INTEGER)")
    db.migrate(path)
    assert {"catalog_entries"} | TABLES <= _tables(path)


@pytest.mark.req("REQ-025")
def test_failed_migration_is_rolled_back(tmp_path, monkeypatch):
    path = tmp_path / "anjtv.db"
    db.migrate(path)
    applied = [version for version, _, _ in db._migrations()]
    monkeypatch.setattr(
        db,
        "_migrations",
        lambda: [(1, "initial", ""), (999, "bad", "CREATE TABLE t (x); BROKEN;")],
    )
    with pytest.raises(sqlite3.Error):
        db.migrate(path)
    assert "t" not in _tables(path)
    with sqlite3.connect(path) as connection:
        assert [
            r[0]
            for r in connection.execute("SELECT version FROM anjtv_schema_migrations")
        ] == applied


@pytest.mark.req("REQ-025")
def test_db_path_from_env_or_default(monkeypatch):
    monkeypatch.setenv("ANJTV_DB_PATH", "/x/y.db")
    assert str(db.db_path()) == "/x/y.db"
    monkeypatch.delenv("ANJTV_DB_PATH")
    assert db.db_path() == db.DEFAULT_DB_PATH


@pytest.mark.req("REQ-025")
def test_fs42_uses_the_same_database():
    conf = {"db_path": "runtime/fs42_fluid.db"}
    fs42_bridge.apply_env_overrides(conf, {"ANJTV_DB_PATH": "/var/lib/anjtv/test.db"})
    assert conf["db_path"] == "/var/lib/anjtv/test.db"
    fs42_bridge.apply_env_overrides(conf, {})
    assert conf["db_path"] == str(db.DEFAULT_DB_PATH)


@pytest.mark.req("REQ-025")
def test_migrate_cli(tmp_path, monkeypatch):
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "a.db"))
    assert migrate.main(["--no-env-file"]) == 0
    assert TABLES <= _tables(tmp_path / "a.db")
