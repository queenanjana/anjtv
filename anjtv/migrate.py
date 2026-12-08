"""`anjtv-migrate`: create or upgrade anjtv's tables in the database at ANJTV_DB_PATH (REQ-025)."""

from __future__ import annotations

import argparse
import logging
import sys

from anjtv import cli_support, db


def _run(args: argparse.Namespace) -> int:
    applied = db.migrate()
    logging.getLogger(__name__).info(
        "database %s: %s",
        db.db_path(),
        f"applied {applied}" if applied else "up to date",
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="anjtv-migrate", description=__doc__.splitlines()[0]
    )
    return cli_support.run(parser, _run, argv)


if __name__ == "__main__":
    sys.exit(main())
