"""`anjtv-server`: run FieldStation42's web console and API with anjtv's settings and `/v1` API.

REQ-001, REQ-003, REQ-004.

Runs from the release folder (FS42 uses relative `confs/` and `runtime/` paths); systemd sets
WorkingDirectory and loads the env file.
"""

from __future__ import annotations

import argparse
import sys

from anjtv import cli_support, settings

REQUIRED = ("ANJTV_API_KEY",)


def _serve(args: argparse.Namespace) -> int:
    settings.require(*REQUIRED)
    from anjtv import api, db, fs42_bridge, listen, mtls
    from anjtv.access import users

    listen.bind_addresses()  # fail before FS42 starts if a setting is invalid
    mtls.settings()
    db.migrate()
    with db.transaction() as connection:
        users.seed_admin(connection)
    fs42_bridge.install()
    sys.path.insert(0, ".")
    from fs42.fs42_server import fs42_server

    api.install(fs42_server.fapi)
    listen.install()
    import station_42  # FS42's entry script, at the release root

    sys.argv = [sys.argv[0], "--server"]
    station_42.main()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="anjtv-server", description=__doc__.splitlines()[0]
    )
    return cli_support.run(parser, _serve, argv)


if __name__ == "__main__":
    sys.exit(main())
