---
paths:
  - "**/*.py"
---
# Python (Django / Flask)

- Respect `.gitignore` / `.cursorignore` (see global rules): never read, search, or edit ignored paths such as `.venv/`, `venv/`, `__pycache__/`, `*.egg-info/`, `.pytest_cache/`, `staticfiles/`, `media/`, `*.sqlite3`, or `.env*`.

## Virtual Environments
- Create every local virtual environment in `.venv/` at the project root: `python3 -m venv .venv` (or `uv venv`; Poetry: `poetry config virtualenvs.in-project true`).
- Don't create `venv/`, `env/`, `.env/` or other names; if one exists, tell the user rather than reusing or deleting it.
- `.venv/` is a required `.gitignore` entry; never commit a virtual environment.

## General
- Follow the project's formatter/linter (e.g. ruff, black) and Python version in `pyproject.toml`; `scripts/test/lint.sh` runs them.

## Typing
- Type hints on every public function and method, and on new and changed function signatures.
- New projects run `mypy --strict` (`lint.sh` uses `--strict` when the project has no mypy config). Existing projects keep their own mypy config, but changes add no new `Any`.
- Every `# type: ignore` names the error code and a reason: `# type: ignore[attr-defined]  # stub lacks X`.
- Use `pytest` for tests unless the project uses something else.
- Use `logging`, not `print`, outside scripts.

## Dates & Times (UTC; format rules in global CLAUDE.md)
- Use timezone-aware datetimes only. Never use `datetime.utcnow()` / `datetime.now()` without a zone; they return naive values.
```python
from datetime import datetime, timezone

now = datetime.now(timezone.utc)
def utc_stamp(dt: datetime) -> str:          # 2026-12-05T18:49:12.345Z
    return dt.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'

def utc_compact(dt: datetime) -> str:        # 20261205184912345
    return dt.astimezone(timezone.utc).strftime('%Y%m%d%H%M%S%f')[:-3]

def parse_utc(s: str) -> datetime:           # Python 3.11+ accepts the trailing Z
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        raise ValueError(f'Timestamp without zone: {s}')
    return dt.astimezone(timezone.utc)
```
- Don't use `isoformat()` for output: it emits `+00:00` and 6-digit microseconds.
- Django: `USE_TZ = True` and `TIME_ZONE = 'UTC'`. DRF: use a shared `DateTimeField` subclass whose `to_representation` calls `utc_stamp`.

## Structure
- Keep views/routes thin: parse input, call a service, return a response.
- Put business logic in `services.py` (or a `services/` package) and external API calls in `clients/`.

## Django
- Use built-in generic views, forms/serializers, and ORM features before writing custom query loops.
- Watch for N+1 queries; use `select_related` / `prefetch_related`.
- Never edit an applied migration; create a new one.

## Flask
- Organize routes with Blueprints.
- Isolate external requests in dedicated service modules.
