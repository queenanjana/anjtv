"""The single anjtv SQLite database: FS42's tables plus versioned `anjtv_` tables (REQ-025)."""

from __future__ import annotations

import logging
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from importlib import resources
from pathlib import Path

from anjtv.timeutil import utc_now, utc_stamp

DEFAULT_DB_PATH = Path("/var/lib/anjtv/anjtv.db")
MIGRATIONS_TABLE = "anjtv_schema_migrations"

log = logging.getLogger(__name__)


def db_path() -> Path:
    """`ANJTV_DB_PATH`, or the default under /var/lib/anjtv."""
    return Path(os.environ.get("ANJTV_DB_PATH") or DEFAULT_DB_PATH)


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    connection = sqlite3.connect(path or db_path())
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _migrations() -> list[tuple[int, str, str]]:
    """(version, name, sql) for every packaged migration, in order."""
    found = []
    for entry in resources.files("anjtv.migrations").iterdir():
        if entry.name.endswith(".sql"):
            version, _, name = entry.name.removesuffix(".sql").partition("_")
            found.append((int(version), name, entry.read_text(encoding="utf-8")))
    return sorted(found)


def migrate(path: Path | None = None) -> list[int]:
    """Apply pending migrations, each in its own transaction; return the versions applied."""
    target = path or db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    applied: list[int] = []
    with connect(target) as connection:
        connection.execute(
            f"CREATE TABLE IF NOT EXISTS {MIGRATIONS_TABLE} "
            "(version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"
        )
        done = {
            row[0]
            for row in connection.execute(f"SELECT version FROM {MIGRATIONS_TABLE}")
        }
    for version, name, sql in _migrations():
        if version in done:
            continue
        connection = connect(target)
        try:
            connection.executescript(
                f"BEGIN;\n{sql}\nINSERT INTO {MIGRATIONS_TABLE} VALUES "
                f"({version}, '{name}', '{utc_stamp(utc_now())}');\nCOMMIT;"
            )
        except sqlite3.Error:
            connection.rollback()
            raise
        finally:
            connection.close()
        log.info("applied database migration %04d_%s", version, name)
        applied.append(version)
    return applied


@contextmanager
def transaction(path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """A connection that commits on success, rolls back on error and is always closed."""
    connection = connect(path)
    try:
        with connection:
            yield connection
    finally:
        connection.close()
