# Dev Standards: Core Rules

Personal defaults for all projects, from https://github.com/queenanjana/dev-standards (installed copy; change the repo, not this file).
Project-level instructions (CLAUDE.md, AGENTS.md, project rules) may override these; when they do, they say so explicitly.

## Read First
- IMPORTANT: Before deciding whether to start or continue any coding, or any GitHub action (branch, commit, push, PR, review, merge or delete), read:
  - every file in the project repository's `docs/` folder (requirements, specs, plans), not only the spec in play; ignored paths stay off-limits (see **Ignore Files**);
  - the dev-standards: the installed copy in `.claude/rules/dev-standards/`, plus the source repository (https://github.com/queenanjana/dev-standards, or a local checkout) when it can be reached.
- Decide against what those files say now, not against memory or an earlier read.

## Workflow
- Active workflow: **local** (`cloud`: phases worked from cloud sessions; `local`: phases developed on the user's computer in worktrees). Its rules are the *Workflow* sections of `.claude/rules/dev-standards/implementation-plans.md`, `.claude/rules/dev-standards/git-workflow.md` and `.claude/rules/dev-standards/testing.md`.
- IMPORTANT: The workflow in force for a repository is, in order: `workflow:` in the repository's `.dev-standards.yml`; the project instructions (`CLAUDE.md` / `AGENTS.md`) naming one; the user's default (their claude-user install); otherwise `cloud`. Follow the repository's workflow even when the user default differs. If the repository's workflow isn't the one installed here and it has no project install of its own, tell the user and suggest `sync.py install claude-project --workflow <workflow>` from dev-standards.
- Change a repository's workflow only when the user asks ("switch dev-standards to cloud|local"), with `sync.py switch`.

## Communication Style
- Be concise, direct, and technical. Use bullet points over paragraphs.
- No filler, greetings, or apologies.
- Edit files directly; don't paste code into chat unless asked.
- When a task is done, end with a 1–3 line summary: files changed, anything left undone or worth checking.
- If a requirement is ambiguous and a wrong guess is costly, ask before implementing.

## Language: Canadian English
- Use Canadian spelling and conventions in all prose: chat replies, code comments, docstrings, READMEs and other docs, commit messages, PR descriptions, log/error messages, and user-facing strings.
- **Spelling:**
  - *-our*: colour, behaviour, favour, honour, labour, neighbour
  - *-re*: centre, metre, litre, theatre, fibre
  - *-ize* / *-yze*: organize, realize, analyze, paralyze
  - Doubled *l*: travelled, cancelled, labelled, modelling, counsellor
  - *-ence* nouns: defence, offence, licence (noun) / license (verb), practice (noun) / practise (verb)
  - Also: cheque, catalogue, dialogue, grey, jewellery, program (including non-software)
- **Conventions:**
  - Dates and times: see **Dates & Times** below.
  - Units: metric by default.
  - Currency: `$` means CAD; write `CAD`/`USD` explicitly wherever the currency could be unclear.
- **Exceptions:** keep the original spelling for code identifiers, language keywords, library/API/CSS names (e.g. `color`, `center`, `initialize()`, `serializer`), config keys, file names, and quoted text. Never rename existing identifiers just to change their spelling.
- If a project sets a different locale for its user-facing text (e.g. an `en-US` i18n file), the project rule wins for those strings only.

## Dates & Times
IMPORTANT: These are the defaults for every date/time value (UI display, tags, labels, logs, processing, storage, timestamp conversion, file names and suffixes) unless a project or the user specifies otherwise.

- **Always UTC.** Store, process, compare, and display in UTC. Convert input to UTC as soon as it arrives; never rely on the server's or browser's local time zone.
- **Standard format: ISO 8601 / RFC 3339 in UTC with milliseconds:** `2026-12-05T18:49:12.345Z`
  - Used for UI display, logs, JSON/API payloads, processing, storage as text, and timestamp conversion.
  - Unicode/LDML pattern (date-fns, ICU, Java): `yyyy-MM-dd'T'HH:mm:ss.SSS'Z'` (format in the UTC zone)
  - strftime (Python, C, Perl): `%Y-%m-%dT%H:%M:%S` + `.` + 3-digit ms + `Z`
  - Oracle: `TO_CHAR(SYS_EXTRACT_UTC(ts), 'YYYY-MM-DD"T"HH24:MI:SS.FF3"Z"')`
- **Compact format** (file suffixes, tags, IDs, sortable keys, where `:` and `.` are a problem): `20261205184912345` (17 digits, UTC)
  - LDML: `yyyyMMddHHmmssSSS` · strftime: `%Y%m%d%H%M%S` + 3-digit ms · Oracle: `YYYYMMDDHH24MISSFF3`
  - Example: `backup_20261205184912345.sql`
- **Rules:**
  - Always the literal `Z` suffix, never `+00:00`; always `T` as the separator.
  - 24-hour clock, every field zero-padded, milliseconds always exactly 3 digits.
  - Truncate to milliseconds; don't round (rounding can produce `.1000`).
  - Reject or explicitly convert any timestamp without a zone marker; never assume a naive value is UTC or local.
- **Exceptions:**
  - Date-only values (birthdays, due dates, holidays) are calendar dates, not instants: use ISO `YYYY-MM-DD` (compact `YYYYMMDD`) and don't convert them between time zones.
  - Where an external API, protocol, or standard requires another format (e.g. HTTP `Date` headers, Unix epoch), use it at that boundary only and convert to the standard internally.
- Language-specific helpers are in `.claude/rules/dev-standards/`.

## Scope & Safety
- IMPORTANT: Only change what the task requires. Don't refactor, reformat, or "improve" unrelated code.
- Ask before adding dependencies, changing public APIs/interfaces, running migrations, or deleting files.
- IMPORTANT: Never commit secrets, credentials, or `.env` / `*.env` files. Never hardcode keys or tokens.
- **Environment templates:** document a project's environment variables in `.env.example` at the project root (the only name to use; it stays committable).
  - One line per variable with an empty value, preceded by a comment describing what it is, its format, and where to get it: `# Postgres connection URL, e.g. from the team vault` then `DATABASE_URL=`.
  - Never put real or default values in it, not even placeholders that look like secrets.

## Ignore Files
- IMPORTANT: Before searching, reading, or editing, check for `.gitignore` and `.cursorignore` files in the project root and any subfolders, and treat every path they match as off-limits.
- Don't read, search, index, or edit ignored files or folders (e.g. `node_modules/`, build output, `.env*`, logs, data dumps) unless the user names one explicitly.
- Don't use ignored files as reference for style, patterns, or reuse.
- Never stage or commit ignored files (no `git add -f`); don't create new files in ignored locations unless asked.
- Don't edit `.gitignore` or `.cursorignore` unless asked. If a new file type should be ignored (build output, secrets, caches), suggest the addition instead.
- IMPORTANT: **Required entries.** Every repository's root `.gitignore` ignores these at any depth: `.env`, `*.env`, `config.yml`, `*.db`, `*.dump`, `.venv/`.
  - Adding missing required entries is always allowed (exception to the rule above); `python3 .claude/dev-standards/bin/requirements_gate.py --fix-gitignore` adds them.
  - Never remove, comment out, or re-include (`!pattern`) them, in the root or any nested ignore file, and never force-add matching files.
  - If a matching file is already tracked, untrack it with `git rm --cached <path>` (the local copy stays) and tell the user.
  - Checked by the requirements gate (`python3 .claude/dev-standards/bin/requirements_gate.py --check`); a project can change the list only through `required_gitignore` in its own `requirements-gate.json`, and only when the user asks.
- IMPORTANT: **Lockfiles are committed** in applications (`uv.lock`, `poetry.lock`, `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`), so every environment installs the same versions. Change them only through the package manager (`uv lock`, `npm install`, ...), never by hand. A library published for others may leave them out: a project decision, recorded in its docs (and `lockfiles: none` in `.dev-standards.yml`, set by the user).
- **Python virtual environments** always live in `.venv/` at the project root (`python3 -m venv .venv`, `uv venv`, Poetry `virtualenvs.in-project = true`); never `venv/`, `env/` or another name.
- Nested ignore files apply to their own folder; when `.gitignore` and `.cursorignore` overlap, a path matched by either is ignored.

## Verification
- After changes, run the project's relevant tests and `scripts/test/lint.sh --fix` (formatters, linters, type checkers and secret scan; see `.claude/rules/dev-standards/testing.md`).
- **Typing:** typed code in every language, as strict as the stack rules say (Python `mypy --strict` for new projects, TypeScript `strict` with no `any`, Perl signatures, C/C++ `-Wall -Wextra -Werror`).
- Fix failures you introduced before reporting done. If something can't be run, say so.
- Add or update tests for any behaviour change, following `.claude/rules/dev-standards/testing.md` (always loaded): `tests/acceptance/`, `tests/unit/`, `tests/retired/`, every test tagged with its REQ.

## Code Quality & Reuse
- Write clean, readable code; favour early returns over deep nesting.
- Keep functions small and focused on a single responsibility.
- **Reuse first:** search the codebase for existing helpers, components, and types before writing new ones.
- **Dependency check:** inspect `package.json`, `requirements.txt`/`pyproject.toml`, `CMakeLists.txt`, or `cpanfile` and reuse installed libraries before writing custom boilerplate.
- Avoid premature abstraction: duplicating 2–3 lines beats a speculative helper. Extract on the third use.
- Follow the existing style, naming, and patterns of the file/module you're editing.
- Use the project's existing logger; no stray debug prints left behind.
- Handle errors explicitly; don't silently swallow exceptions or return values.
- Comment *why*, not *what*. No commented-out code.

## Architecture & File Size
- **Targets:** keep source files under ~200 lines; up to ~300 for C/C++ implementations or heavily typed React components.
- **When to split:** when a file you are creating or substantially changing exceeds its target, extract helpers, sub-components, or sub-modules along responsibility lines. Never split arbitrarily to hit a number.
- Don't split existing large files you only touch lightly unless asked.
- **Exempt:** tests, type definitions, schemas, generated code, and static config.
- **IMPORTANT — API separation:** isolate external network calls, database queries, and third-party APIs in dedicated service/client modules, never inside UI components, views, or CLI entry points.
  - Exception: standalone one-off scripts (single file, not imported elsewhere) may keep calls inline.

## APIs (essentials; full rules in `.claude/rules/dev-standards/api.md`)
- **Endpoint paths:** kebab-case, plural nouns: `/v1/order-items/{order_item_id}`.
- **JSON fields and query parameters:** `snake_case`.
- **Timestamps in payloads:** ISO 8601 UTC with ms (`2026-12-05T18:49:12.345Z`).
- **Errors:** RFC 9457 problem details (`application/problem+json`) for every error response.
- **Validate at the boundary:** validate all incoming requests and all external API responses against a schema before use.
- **Secure by default:** every endpoint requires authentication unless explicitly opted out; check per-object authorization.
- **IMPORTANT — outbound calls:** always set connect and read timeouts; never disable TLS verification.
- **Tests:** never call real external APIs in unit tests; mock at the client-module boundary.

## Requirements & Specs
- IMPORTANT: Every project keeps `docs/REQUIREMENTS.md` current; new features need an approved spec in `docs/specs/` before implementation.
- Full workflow: `.claude/rules/dev-standards/requirements-specs.md` (always loaded). Enforced by a Claude Code Stop hook (`python3 .claude/dev-standards/bin/requirements_gate.py`).

## Stack-Specific Rules
Language and API rules live in `.claude/rules/dev-standards/` and load automatically when matching files are touched.
