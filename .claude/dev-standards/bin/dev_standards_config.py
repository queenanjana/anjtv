#!/usr/bin/env python3
"""Read and edit a repository's `.dev-standards.yml`, and resolve its workflow (REQ-037).

The file is a small subset of YAML, parsed without a YAML dependency:

    workflow: local          # cloud | local
    auto_merge: false
    targets:
      - macos
      - linux
    manual_tests: [unit, integration, acceptance]

Workflow order: `.dev-standards.yml` > project instructions (CLAUDE.md / AGENTS.md naming the workflow)
> the user's default (claude-user install manifest) > `cloud`.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

FILE = ".dev-standards.yml"
WORKFLOWS = ("cloud", "local")
DEFAULT_WORKFLOW = "cloud"
HEADER = "# dev-standards settings for this repository (https://github.com/queenanjana/dev-standards).\n"
INSTRUCTION_FILES = ("CLAUDE.md", "AGENTS.md")
INSTRUCTION_RE = re.compile(r"(?im)^[\s>*_`-]*(?:dev-standards\s+)?workflow\s*[:=]\s*`?(cloud|local)`?\b")
KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.*?)\s*$")


class ConfigError(ValueError):
    """A `.dev-standards.yml` value that dev-standards can't accept."""


def _scalar(raw: str) -> object:
    value = raw.split(" #", 1)[0].strip() if not raw.startswith(("'", '"')) else raw.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    lowered = value.lower()
    if lowered in ("true", "yes", "on"):
        return True
    if lowered in ("false", "no", "off"):
        return False
    if lowered in ("", "~", "null"):
        return None
    if value.startswith("[") and value.endswith("]"):
        return [str(_scalar(item.strip())) for item in value[1:-1].split(",") if item.strip()]
    return value


def parse(text: str) -> dict[str, object]:
    """Top-level `key: value` pairs; a key with no value followed by `- item` lines is a list.
    A list item that is itself a mapping (`- id: X`) is kept as a dict of its `key: value` lines."""
    data: dict[str, object] = {}
    key = None
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if line[0] not in " \t-":
            match = KEY_RE.match(line)
            if not match:
                key = None
                continue
            key, raw = match.groups()
            data[key] = _scalar(raw)
            continue
        if key is None:
            continue
        if stripped.startswith("- "):
            if not isinstance(data.get(key), list):
                data[key] = []
            item = stripped[2:].strip()
            match = KEY_RE.match(item)
            data[key].append({match.group(1): _scalar(match.group(2))} if match else _scalar(item))
        elif isinstance(data.get(key), list) and data[key] and isinstance(data[key][-1], dict):
            match = KEY_RE.match(stripped)
            if match:
                data[key][-1][match.group(1)] = _scalar(match.group(2))
    return data


def read(project: Path) -> dict[str, object]:
    path = project / FILE
    return parse(path.read_text("utf-8")) if path.is_file() else {}


def workflow_from_file(project: Path) -> str | None:
    value = read(project).get("workflow")
    if value is None:
        return None
    if value not in WORKFLOWS:
        raise ConfigError(f"{project / FILE}: workflow must be one of {', '.join(WORKFLOWS)} (got {value!r})")
    return str(value)


def workflow_from_instructions(project: Path) -> str | None:
    for name in INSTRUCTION_FILES:
        path = project / name
        if path.is_file():
            match = INSTRUCTION_RE.search(path.read_text("utf-8", errors="replace"))
            if match:
                return match.group(1).lower()
    return None


def user_default(home: Path) -> str | None:
    manifest = home / ".claude" / "dev-standards" / "manifest.json"
    if not manifest.is_file():
        return None
    try:
        value = json.loads(manifest.read_text("utf-8")).get("workflow")
    except ValueError:
        return None
    return value if value in WORKFLOWS else None


def resolve(project: Path | None, home: Path) -> tuple[str, str]:
    """(workflow, where it came from)."""
    if project is not None:
        found = workflow_from_file(project)
        if found:
            return found, FILE
        found = workflow_from_instructions(project)
        if found:
            return found, "project instructions"
    found = user_default(home)
    if found:
        return found, "user default"
    return DEFAULT_WORKFLOW, "default"


TARGET_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


def targets(project: Path) -> list[str]:
    """Deploy targets (REQ-055): a list of plain names, or [] when unset."""
    value = read(project).get("targets")
    if value is None:
        return []
    if not isinstance(value, list) or not value or not all(
            isinstance(v, str) and TARGET_NAME_RE.match(v) for v in value):
        raise ConfigError(f"{project / FILE}: targets must be a list of plain names (got {value!r})")
    return [str(v) for v in value]


def lint_exclude_ok(value: object) -> bool:
    """REQ-059: `lint_exclude` is a list of non-empty path or glob strings."""
    return isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value)


def lint_exclude(project: Path) -> list[str]:
    """Paths `lint.sh` leaves out (REQ-059), or [] when unset."""
    value = read(project).get("lint_exclude")
    if value is None:
        return []
    if not lint_exclude_ok(value):
        raise ConfigError(f"{project / FILE}: lint_exclude must be a list of paths or glob patterns (got {value!r})")
    return [str(v) for v in value]


SUITES = ("unit", "integration", "acceptance")


def manual_tests_ok(value: object) -> bool:
    """REQ-060: `manual_tests` is a list drawn from the three suites (empty means none)."""
    return isinstance(value, list) and all(v in SUITES for v in value)


def manual_tests(project: Path) -> list[str]:
    """Suites that run only when the user asks (REQ-060), in suite order; [] when unset."""
    value = read(project).get("manual_tests")
    if value is None:
        return []
    if not manual_tests_ok(value):
        raise ConfigError(f"{project / FILE}: manual_tests must be a list of {', '.join(SUITES)} (got {value!r})")
    return [s for s in SUITES if s in value]


def set_key(text: str, key: str, value: str) -> str:
    """Set a top-level scalar, keeping every other line; add it at the end if missing."""
    lines = text.splitlines(keepends=True)
    for index, line in enumerate(lines):
        match = KEY_RE.match(line.rstrip("\n"))
        if match and line[0] not in " \t-" and match.group(1) == key:
            lines[index] = f"{key}: {value}\n"
            return "".join(lines)
    if not text:
        return f"{HEADER}{key}: {value}\n"
    return text + ("" if text.endswith("\n") else "\n") + f"{key}: {value}\n"


def remove_key(text: str, key: str) -> str:
    """Drop a top-level scalar line (and nothing else)."""
    kept = []
    for line in text.splitlines(keepends=True):
        match = KEY_RE.match(line.rstrip("\n"))
        if match and line[0] not in " \t-" and match.group(1) == key:
            continue
        kept.append(line)
    return "".join(kept)
