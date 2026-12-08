"""Channel definitions and their validation (REQ-002, REQ-027).

The same fields are used by `config/anjtv.toml`, `--import`/`--export` and `anjtv_channels`.
Every error names the channel and the field, so a bad line-up is easy to fix.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

WHEN_INACTIVE = ("off_air", "hidden")
PLEX_KEYS = {
    "library": str,
    "collection": str,
    "collections": list,
    "labels": list,
    "genres": list,
    "years": list,
    "titles": list,
}
DATE_RE = re.compile(r"^(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")
MAX_CHANNEL = 999


_PROBLEM_RE = re.compile(
    r"^(?:channel \d+|channels\[\d+\])(?: \(.*\))?: ([A-Za-z_][\w.\[\]]*): (.+)$"
)


class ConfigError(Exception):
    """One or more channels are invalid; `problems` lists every one."""

    def __init__(self, problems: list[str]):
        super().__init__(
            "invalid channel line-up:\n" + "\n".join(f"  - {p}" for p in problems)
        )
        self.problems = problems

    def fields(self) -> list[tuple[str | None, str]]:
        """(field, message) per problem; field is None for line-up-wide ones (admin API errors)."""
        found = []
        for text in self.problems:
            match = _PROBLEM_RE.match(text)
            found.append((match.group(1), match.group(2)) if match else (None, text))
        return found


@dataclass(frozen=True)
class Window:
    start: str  # MM-DD
    end: str  # MM-DD, may be before start (wraps the new year)


@dataclass(frozen=True)
class Channel:
    number: int
    name: str
    enabled: bool = True
    availability: tuple[Window, ...] = ()
    when_inactive: str = "off_air"
    plex: Mapping[str, Any] = field(default_factory=dict)
    folders: tuple[str, ...] = ()
    title_patterns: tuple[str, ...] = ()
    exclude_title_patterns: tuple[str, ...] = ()
    categories: tuple[str, ...] = ()
    exclude_categories: tuple[str, ...] = ()
    slot_minutes: int = 30
    commercials: bool | tuple[str, ...] | Mapping[str, int] = True  # True: every type

    def to_dict(self) -> dict[str, Any]:
        """Plain TOML/JSON-friendly form; defaults left out so exports stay short."""
        out: dict[str, Any] = {"number": self.number, "name": self.name}
        default = Channel(number=self.number, name=self.name)
        for key in self.__dataclass_fields__:
            value = getattr(self, key)
            if key in out or value == getattr(default, key):
                continue
            if key == "availability":
                value = [{"start": w.start, "end": w.end} for w in value]
            elif isinstance(value, tuple):
                value = list(value)
            elif isinstance(value, Mapping):
                value = dict(value)
            out[key] = value
        return out


def _label(index: int, raw: Mapping[str, Any]) -> str:
    number, name = raw.get("number"), raw.get("name")
    if isinstance(number, int):
        return f"channel {number}" + (f" ({name})" if isinstance(name, str) else "")
    return f"channels[{index + 1}]" + (f" ({name})" if isinstance(name, str) else "")


Problem = Callable[[str, str], None]  # report a problem with a field


def _strings(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) and v for v in value)


def _check_commercials(
    value: Any, types: set[str] | None, problem: Problem
) -> bool | tuple[str, ...] | dict[str, Any]:
    if isinstance(value, bool):
        return value
    if _strings(value):
        names, weighted = list(value), None
    elif (
        isinstance(value, dict)
        and value
        and all(
            isinstance(k, str)
            and isinstance(v, int)
            and not isinstance(v, bool)
            and v > 0
            for k, v in value.items()
        )
    ):
        names, weighted = list(value), dict(value)
    else:
        problem(
            "commercials",
            "must be false, a list of types, or a table of type = weight (positive integers)",
        )
        return True
    unknown = [n for n in names if types is None or n not in types]
    if unknown:
        available = (
            ", ".join(sorted(types))
            if types
            else "none (ANJTV_COMMERCIALS_DIR has no subfolders)"
        )
        problem(
            "commercials",
            f"unknown type(s) {', '.join(unknown)}; available: {available}",
        )
    return weighted if weighted is not None else tuple(names)


def _check_availability(value: Any, problem: Problem) -> tuple[Window, ...]:
    if not isinstance(value, list):
        problem("availability", 'must be a list of { start = "MM-DD", end = "MM-DD" }')
        return ()
    windows = []
    for i, item in enumerate(value, start=1):
        if (
            not isinstance(item, dict)
            or set(item) != {"start", "end"}
            or not all(
                isinstance(item[k], str) and DATE_RE.match(item[k])
                for k in ("start", "end")
            )
        ):
            problem(f"availability[{i}]", 'needs start and end as "MM-DD"')
            continue
        windows.append(Window(item["start"], item["end"]))
    return tuple(windows)


def _check_plex(value: Any, problem: Problem) -> dict[str, Any]:
    if not isinstance(value, dict):
        problem(
            "plex",
            'must be a table, e.g. { library = "TV Shows", collection = "anjtv: Sitcoms" }',
        )
        return {}
    for key, item in value.items():
        expected = PLEX_KEYS.get(key)
        if expected is None:
            problem(f"plex.{key}", f"unknown; use {', '.join(sorted(PLEX_KEYS))}")
        elif not isinstance(item, expected) or (
            expected is list
            and not all(isinstance(v, int if key == "years" else str) for v in item)
        ):
            problem(
                f"plex.{key}",
                "years must be a list of integers"
                if key == "years"
                else f"must be {'a list of strings' if expected is list else 'a string'}",
            )
    return dict(value)


def parse_channel(
    index: int, raw: Any, types: set[str] | None, problems: list[str]
) -> Channel | None:
    """Validate one channel table; append problems naming the channel and field."""
    if not isinstance(raw, dict):
        problems.append(f"channels[{index + 1}]: must be a table")
        return None
    label = _label(index, raw)
    before = len(problems)

    def problem(name: str, message: str) -> None:
        problems.append(f"{label}: {name}: {message}")

    known = set(Channel.__dataclass_fields__)
    for key in sorted(set(raw) - known):
        problem(key, "unknown field")
    number, name = raw.get("number"), raw.get("name")
    if "number" not in raw:
        problem("number", "required")
    elif (
        not isinstance(number, int)
        or isinstance(number, bool)
        or not 1 <= number <= MAX_CHANNEL
    ):
        problem("number", f"must be a whole number from 1 to {MAX_CHANNEL}")
    if not isinstance(name, str) or not name.strip():
        problem("name", "required text")
    values: dict[str, Any] = {}
    for key in (
        "folders",
        "title_patterns",
        "exclude_title_patterns",
        "categories",
        "exclude_categories",
    ):
        if key in raw:
            if _strings(raw[key]):
                values[key] = tuple(raw[key])
            else:
                problem(key, "must be a list of text values")
    if "enabled" in raw:
        if isinstance(raw["enabled"], bool):
            values["enabled"] = raw["enabled"]
        else:
            problem("enabled", "must be true or false")
    if "when_inactive" in raw:
        if raw["when_inactive"] in WHEN_INACTIVE:
            values["when_inactive"] = raw["when_inactive"]
        else:
            problem("when_inactive", f"must be one of {', '.join(WHEN_INACTIVE)}")
    if "slot_minutes" in raw:
        slot = raw["slot_minutes"]
        if (
            isinstance(slot, int)
            and not isinstance(slot, bool)
            and slot in (15, 30, 60)
        ):
            values["slot_minutes"] = slot
        else:
            problem("slot_minutes", "must be 15, 30 or 60")
    if "availability" in raw:
        values["availability"] = _check_availability(raw["availability"], problem)
    if "plex" in raw:
        values["plex"] = _check_plex(raw["plex"], problem)
    if "commercials" in raw:
        values["commercials"] = _check_commercials(raw["commercials"], types, problem)
    if len(problems) > before:
        return None
    return Channel(number=cast(int, number), name=cast(str, name).strip(), **values)


def parse_lineup(data: Any, types: set[str] | None) -> list[Channel]:
    """Validate a whole line-up ({"channels": [...]}); raise ConfigError listing every problem."""
    problems: list[str] = []
    raw_channels = data.get("channels") if isinstance(data, dict) else None
    if not isinstance(raw_channels, list):
        raise ConfigError(["channels: expected one or more [[channels]] tables"])
    unknown = sorted(set(data) - {"channels"})
    problems += [
        f"{key}: unknown top-level setting (media folders and secrets go in anjtv.env)"
        for key in unknown
    ]
    channels = [
        parse_channel(i, raw, types, problems) for i, raw in enumerate(raw_channels)
    ]
    seen: dict[int, str] = {}
    for channel in filter(None, channels):
        if channel.number in seen:
            problems.append(
                f"channel {channel.number} ({channel.name}): number: duplicate of "
                f"channel {channel.number} ({seen[channel.number]})"
            )
        seen.setdefault(channel.number, channel.name)
    if problems:
        raise ConfigError(problems)
    return sorted(filter(None, channels), key=lambda c: c.number)


def load_lineup(path: Path, types: set[str] | None) -> list[Channel]:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError([f"{path}: cannot read ({exc.strerror})"]) from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError([f"{path}: not valid TOML ({exc})"]) from exc
    return parse_lineup(data, types)


def commercial_types(commercials_dir: str | None) -> set[str] | None:
    """Subfolder names of ANJTV_COMMERCIALS_DIR (REQ-009); None if it isn't set or doesn't exist."""
    if not commercials_dir or not Path(commercials_dir).is_dir():
        return None
    return {
        p.name
        for p in Path(commercials_dir).iterdir()
        if p.is_dir() and not p.name.startswith(".")
    }


def iter_names(channels: Iterable[Channel]) -> list[tuple[int, str]]:
    return [(c.number, c.name) for c in channels]
