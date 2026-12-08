"""`anjtv-device-cert`: issue and revoke client certificates for the mTLS listener (REQ-024).

    anjtv-device-cert issue <device_name> [--out DIR]   key + certificate signed by the anjtv CA
    anjtv-device-cert revoke <device_name>              the listener refuses it from the next connection

The CA is `ANJTV_CLIENT_CA_FILE` (created on first use, with the rest of the CA folder).
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from anjtv import cli_support
from anjtv.access.pki import Pki
from anjtv.settings import SettingsError

log = logging.getLogger(__name__)


def _pki() -> Pki:
    ca_file = os.environ.get("ANJTV_CLIENT_CA_FILE", "").strip()
    if not ca_file:
        raise SettingsError(
            "ANJTV_CLIENT_CA_FILE: not set; set it to turn on the mTLS listener"
        )
    return Pki(ca_file)


def _run(args: argparse.Namespace) -> int:
    pki = _pki()
    if args.command == "issue":
        out = args.out or pki.dir / "issued" / args.device_name
        crt, key = pki.issue(args.device_name, Path(out))
        print(f"certificate: {crt}\nkey: {key}\nCA: {crt.parent / 'ca.crt'}")
        log.info("issued a client certificate for %s", args.device_name)
        return 0
    count = pki.revoke(args.device_name)
    if not count:
        print(f"{args.device_name}: no valid certificate to revoke", file=sys.stderr)
        return 1
    print(f"revoked {count} certificate(s) for {args.device_name}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="anjtv-device-cert", description=__doc__.splitlines()[0]
    )
    commands = parser.add_subparsers(dest="command", required=True)
    issue = commands.add_parser("issue", help="issue a client certificate for a device")
    issue.add_argument("device_name")
    issue.add_argument(
        "--out",
        type=Path,
        metavar="DIR",
        help="folder for <device_name>.crt/.key and ca.crt (default: the CA folder's issued/)",
    )
    revoke = commands.add_parser(
        "revoke", help="revoke every certificate issued to a device"
    )
    revoke.add_argument("device_name")
    return cli_support.run(parser, _run, argv)


if __name__ == "__main__":
    sys.exit(main())
