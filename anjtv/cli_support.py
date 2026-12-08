"""Shared CLI plumbing: env file options, logging with secret redaction, error exits (REQ-003)."""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable

from anjtv import settings

EXIT_SETTINGS = 2


def setup_logging(verbose: bool = False) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    settings.install_log_redaction()


def run(
    parser: argparse.ArgumentParser,
    body: Callable[[argparse.Namespace], int],
    argv: list[str] | None = None,
) -> int:
    """Parse args, load the env file, run `body`; report settings errors without secrets."""
    settings.add_env_file_arguments(parser)
    parser.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    args = parser.parse_args(argv)
    setup_logging(args.verbose)
    try:
        settings.load_from_args(args)
        return body(args)
    except settings.SettingsError as exc:
        print(f"{parser.prog}: error: {settings.redact(str(exc))}", file=sys.stderr)
        return EXIT_SETTINGS
