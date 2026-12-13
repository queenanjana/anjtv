"""Settings and secrets from the anjtv env file (REQ-003, REQ-026).

Every secret and deployment setting is an environment variable. The service gets them from
systemd `EnvironmentFile=/etc/anjtv/anjtv.env`; CLIs load the same file themselves (or another
with `--env-file`, or none with `--no-env-file`). Variables already in the environment win over
the file, so a caller can always override one.
"""

from __future__ import annotations

import argparse
import logging
import os
from collections.abc import Iterable, Mapping
from pathlib import Path

DEFAULT_ENV_FILE = Path("/etc/anjtv/anjtv.env")

SECRET_NAMES = (
    "ANJTV_PLEX_URL",
    "ANJTV_PLEX_TOKEN",
    "ANJTV_API_KEY",
    "ANJTV_WEBHOOK_SECRET",
    "ANJTV_SMTP_PASSWORD",
)
REDACTED = "[redacted]"

log = logging.getLogger(__name__)


class SettingsError(Exception):
    """A setting is missing or invalid; the message names the variable, never its value."""


def parse_env_file(path: Path) -> dict[str, str]:
    """Parse `NAME=value` lines; `#` comments and blank lines are skipped, quotes stripped."""
    values: dict[str, str] = {}
    for number, raw in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        name, sep, value = line.partition("=")
        name = name.strip()
        if not sep or not name.isidentifier():
            raise SettingsError(f"{path}:{number}: expected NAME=value")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        values[name] = value
    return values


def load_env_file(path: Path | None, *, required: bool) -> None:
    """Load `path` into os.environ without overriding variables that are already set."""
    if path is None:
        return
    if not path.is_file():
        if required:
            raise SettingsError(f"env file not found: {path}")
        log.debug("no env file at %s; using the environment only", path)
        return
    try:
        values = parse_env_file(path)
    except PermissionError as exc:
        raise SettingsError(f"env file not readable: {path}") from exc
    for name, value in values.items():
        os.environ.setdefault(name, value)


def add_env_file_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the standard `--env-file PATH` / `--no-env-file` options to a CLI."""
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--env-file",
        type=Path,
        metavar="PATH",
        help=f"load settings from PATH instead of {DEFAULT_ENV_FILE}",
    )
    group.add_argument(
        "--no-env-file",
        action="store_true",
        help="load no env file; use only the environment",
    )


def load_from_args(args: argparse.Namespace) -> None:
    """Load the env file the CLI arguments ask for (the default file only if it exists)."""
    if args.no_env_file:
        return
    if args.env_file is not None:
        load_env_file(args.env_file, required=True)
    else:
        load_env_file(DEFAULT_ENV_FILE, required=False)


def require(*names: str, environ: Mapping[str, str] | None = None) -> dict[str, str]:
    """Return the named variables, or raise SettingsError naming every missing one."""
    env = os.environ if environ is None else environ
    missing = [name for name in names if not env.get(name)]
    if missing:
        raise SettingsError("missing required setting(s): " + ", ".join(missing))
    return {name: env[name] for name in names}


def secret_values(environ: Mapping[str, str] | None = None) -> list[str]:
    env = os.environ if environ is None else environ
    return [env[name] for name in SECRET_NAMES if env.get(name)]


def redact(text: str, secrets: Iterable[str] | None = None) -> str:
    """Replace every secret value in `text`; longest first so overlapping values stay hidden."""
    values = secret_values() if secrets is None else list(secrets)
    for value in sorted(values, key=len, reverse=True):
        text = text.replace(value, REDACTED)
    return text


class RedactingFilter(logging.Filter):
    """Logging filter that removes secret values from formatted records (REQ-003)."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        clean = redact(message)
        if clean != message:
            record.msg, record.args = clean, None
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = redact(record.exc_text)
        return True


def install_log_redaction(logger: logging.Logger | None = None) -> None:
    """Attach the redacting filter to every handler of `logger` (default: the root logger)."""
    target = logger or logging.getLogger()
    for handler in target.handlers:
        if not any(isinstance(f, RedactingFilter) for f in handler.filters):
            handler.addFilter(RedactingFilter())
