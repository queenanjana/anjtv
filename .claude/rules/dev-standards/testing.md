# Testing (every project)

## Layout
```
tests/
  acceptance/   black-box, requirements-based tests; on the default branch these are the regression suite
  integration/  white-box tests of the application against real services, after a deploy
  unit/         white-box tests of implementation details
  test-runs/    run reports (gitignored, never committed)
  retired/      tests for retired or replaced requirements; never run, kept as the audit trail
```
- Group by functional area inside each folder (e.g. `tests/acceptance/orders/`); mirror the same relative path in `tests/retired/`.
- Shared fixtures/helpers live inside the folder that uses them (e.g. `tests/acceptance/conftest.py`).
- Configure each stack's runner to use these folders (e.g. `prove -lr tests/unit`, pytest `testpaths`, Vitest/Playwright `include`) and to exclude `tests/retired/`.

## Three Kinds of Tests
- **Unit:** internals; mocks allowed; no real external services.
- **Integration:** internals against real services (database, queues, external APIs as deployed), with none of those services mocked.
- **Acceptance:** black box, through public interfaces only.

## Running Tests: Scripts, Not Make
- IMPORTANT: Run suites only through the project's plain shell scripts, never Make:
  - `scripts/test/unit.sh`, `scripts/test/integration.sh`, `scripts/test/acceptance.sh`, and `scripts/test/all.sh` (all three in order);
  - shared reporting in `scripts/test/lib/report.py`.
- Each script accepts a filter passed through to the runner (`-k <filter>`, e.g. pytest `-k`), and integration and acceptance accept `--target <name>` and `--tenant <id>`.
- dev-standards installs default versions where missing (they detect pytest, npm/Vitest/Playwright or prove); the project owns them and may change them. A project can pass its own runner after `--`.

## Lint, Format, Types and Secrets
- IMPORTANT: `scripts/test/lint.sh` must pass before every commit and every push (the pre-push hook runs it). There is no CI lint job.
- Run `scripts/test/lint.sh --fix` first: it runs the formatters and safe autofixes (`ruff format`, `ruff check --fix`, `prettier --write`, `eslint --fix`, `perltidy -b`, `clang-format -i`) on the files changed on the branch, then the full check, so formatting never costs a failed attempt.
- Formatting fixes stay within the files the task touched. Never reformat unrelated files in a task; a repository-wide reformat (`lint.sh --fix --all`) is its own commit.
- The default detects each stack: Python (`ruff check`, `ruff format --check`, `mypy`, from `.venv/`), Perl (`perlcritic`, `perltidy`, with the project's `.perlcriticrc` / `.perltidyrc`), JS/TS (`eslint`, `prettier --check`, `tsc --noEmit`), C/C++ (`clang-format`), shell (`shellcheck`), and always scans staged and unpushed changes for secrets with `gitleaks`.
- The project's own tool config always wins (`pyproject.toml`, `.prettierrc`, `.perltidyrc`, `.clang-format`, `eslint.config.*`); without one, the tools' own defaults apply. dev-standards ships no config files.
- A missing tool fails the run, naming the tool and how to install it; never skip a check.
- Code the project doesn't own (vendored or upstream sources) can be left out of every lint, format and type check with `lint_exclude:` in `.dev-standards.yml`, a list of paths or glob patterns; gitleaks still scans everything. Only the user sets it; the agent may propose it.
- Installs update `lint.sh` and `lib/lint.py` unless the project's copy has a line reading exactly `# dev-standards: custom`; a marked file is never overwritten.

## Run Reports
- Every run, wherever it happens (the user's computer, a cloud session or CI), writes `tests/test-runs/<YYYY-MM-DDTHHMM>-<suite>.txt` (UTC) and the full runner log beside it as `.log`. `tests/test-runs/` is gitignored and never committed.
- Report format:
  1. a `key: value` header: `suite`, `result`, `started`, `duration`, `branch`, `commit`, `spec`, `phase`, `filter`, `counts`; integration adds `services`; acceptance adds `target`, `deploy`, `uc` (runs with `--target` also name `target`, and `tenant`);
  2. failures, at most 3 lines each (acceptance failures tagged with their use case ID);
  3. skipped tests.
- Read the report, not the log, unless a failure needs more detail. Quote report file names in task comments and summaries.

## Staging
- dev-standards says when staging must be up; the project says how. Before an integration or acceptance run against staging, run `scripts/test/staging-up.sh`: the project's own script, which brings up its staging environment and any devices or emulators the run needs, then deploys the current build. The script, not these rules, names the environment, devices and deploy command, from project config or env (never hardcoded in the rules).
- Run it where staging is reachable: on the user's computer in the `local` workflow; in `cloud`, from the session if it can reach staging, otherwise on the user's computer through Remote Control.
- A non-zero exit stops the run; report it with its output. Installs add a stub that fails with "staging-up.sh is not configured for this project" until the project fills it in.

## Deploy Targets
- A project may list the platforms or environments it deploys to in `.dev-standards.yml` (optional):
  ```yaml
  targets:
    - macos
    - linux
  ```
  Then the pre-release full suite runs once per target (see *Release Branch* in `.claude/rules/dev-standards/git-workflow.md`), with `--target <name>` passed to `staging-up.sh` and the test scripts, and each report names its target. Without `targets:`, it runs once against the project's default staging. Anything other than a list of plain names is an error.
- What each target is and how it is brought up lives in the project's scripts (`staging-up.sh`). Per-environment values (ports, paths, service names) live in that environment's gitignored config (`.env`, `config.yml`), documented in `.env.example`; never in committed code or in dev-standards.

## Integration Tests (white box, real services)
- Kept in `tests/integration/`, grouped by functional area, each referencing its `REQ-NNN`. They may import application code. Not part of the regression suite.
- IMPORTANT: Run only after a build is deployed to a staging environment with real services, never in a pre-commit or pre-push hook.
- **Production:** only when the project has no staging environment, and only as `.dev-standards.yml` allows: `integration_production: tenant:<id>` (only in that tenant) or `integration_production: global`. Only the user sets this key; with it unset, tests never run against production. The scripts refuse a production target (`production` or `prod`) that the key doesn't allow, before running any test.
- The target environment and tenant come from env/config (the scripts export `TEST_TARGET` and `TEST_TENANT`), never hardcoded. Tests create and clean up their own data.

## On-Demand and Scheduled Runs
- Run integration or acceptance tests against an environment at any time: `scripts/test/integration.sh --target <name> [--tenant <id>]` (same for `acceptance.sh`). Address and credentials come from env/config; the report names the target.
- Schedule them on the user's computer with cron: `scripts/test/schedule.sh add <suite> --target <name> [--tenant <id>] "<cron expression>"`, `schedule.sh list`, `schedule.sh remove <id>`. Cron times are in **UTC**. Only this repository's entries made by the script are listed or removed. A scheduled run that fails leaves its report with `result: fail`, like a manual run.

## Manual Test Suites
- A repository can list suites that run only when the user asks, in `.dev-standards.yml` (only the user sets it):
  ```yaml
  manual_tests:
    - unit
    - integration
    - acceptance
  ```
  Any of the three, each chosen separately; unset or `[]` means every suite runs automatically as these rules say.
- IMPORTANT: For a manual suite, still write and update its tests for every behaviour change (pending markers, traceability and regression rules unchanged), but never run it automatically: no hook, no CI job, and no workflow step (before a commit or push, at phase end, in a merge attempt, after a merge to `main`, before `release` moves or a deploy). Every step in these rules that runs a suite skips the manual ones, and a step whose suites are all manual brings up no staging for them. Run a manual suite only when the user asks in the conversation.
- `scripts/test/lint.sh` and the secret scan always run as these rules say: they aren't tests.
- Wherever a step would report a manual suite's result (task comments, phase-end checks, merge attempts, release tags), write `not run (manual)` for it.
- Cron schedules the user made with `schedule.sh` keep running for manual suites: the user set them up. Never add a schedule for a manual suite unless the user asks.
- A project's own CI jobs for a manual suite run only on manual dispatch (e.g. `workflow_dispatch`), never on pull requests, pushes or merges. dev-standards installs no test CI (the gate checks documents, not tests).
- Changing `manual_tests` means re-running the dev-standards installer, which rewrites the pre-push hook in `local` (lint only when `unit` is manual). Each clone has its own hook; the gate warns when a clone's hook doesn't match the setting.

## Acceptance Tests (black box)
- IMPORTANT: Write them from the spec's acceptance criteria during the spec phase, before implementation, and include them in the spec PR. At least one test per acceptance criterion.
- Test only through public interfaces: HTTP API, UI (Playwright), CLI, generated files. Never import application internals, query the database directly, or mock application code.
- Until the feature is implemented, mark new tests **pending** (skipped with reason `SPEC-NNN not implemented`). The implementation PR removes the pending marker.
- Environment-independent: base URL, credentials, and test accounts come from env/config (e.g. `ACCEPTANCE_BASE_URL`). Never hardcode URLs or secrets.
- The regression target is staging (prod-like). Never run against production unless the user explicitly asks and `.dev-standards.yml` allows it (see *Integration Tests*).
- Self-contained: create your own data with unique names, clean up afterwards, no ordering dependencies, rely only on documented seed data/test accounts.

## Unit Tests
- Written during implementation for internals, edge cases, and error paths. Mocks are fine here.
- Not part of the regression suite, but still reference the requirement they support.

## Tests for Every Behaviour Change
- IMPORTANT: A task that changes behaviour adds or updates at least one test that fails without the change.
- Never write tests only to raise coverage. There is no coverage threshold.
- The task comment on the phase PR lists the tests added or updated, or says `No behaviour change: <reason>` (see `.claude/rules/dev-standards/implementation-plans.md`).

## Traceability
- IMPORTANT: Every test references the requirement(s) it verifies; acceptance tests also reference the spec that introduced them.
  - pytest: `@pytest.mark.req("REQ-031")`, `@pytest.mark.spec("SPEC-007")`, `@pytest.mark.pending` (register markers; `pending` skips)
  - Vitest / Playwright: title prefix `[REQ-031][SPEC-007] cancels an unshipped order`; tag `@pending`
  - Perl: `subtest '[REQ-031][SPEC-007] cancels an unshipped order'`; pending via `SKIP` or `TODO`
  - C/C++ (GoogleTest): `TEST(Orders, REQ031_CancelsUnshippedOrder)`; CTest `LABELS REQ-031 SPEC-007`
- Commit messages name the spec: `SPEC-007: add acceptance tests for REQ-031`.

## Regression Suite
- All non-pending tests in `tests/acceptance/` on the default branch. Runs ad hoc or on a schedule against staging.
- The full suite must pass before any PR merges (unless `acceptance` is a manual suite, see *Manual Test Suites*), and new tests must never break it.
- IMPORTANT: Never edit, weaken, skip, or delete an existing acceptance test just to make it pass.

## When a Change Breaks a Regression Test
1. **Stop** and write a conflict report (in chat and in the spec's *Regression Impact* section): the test, the REQ(s) it covers, the failing assertion and actual result, and the new REQ/spec it conflicts with.
2. **Verify the new functionality** works exactly as the spec says.
3. **Classify:**
   - **Bug in the new code:** fix the code. The test stays unchanged.
   - **The spec lists that REQ under `changes`/`retires`:** update or retire the test (steps 4–5).
   - **The spec doesn't list it:** this is an unapproved behaviour change. Amend the spec (add the REQ to `changes`/`retires`, fill in *Regression Impact*), set it back to `In Review`, and get re-approval. The test changes go in the spec PR.
4. **Updating a regression test:** keep the file and update the assertions. Add an entry to a `Change history` comment at the top:
   ```
   # Change history
   # 2026-12-05T19:08:00.000Z SPEC-007 (REQ-012): previously asserted <old behaviour>; failed because
   #   SPEC-007 changed REQ-012 to <new behaviour>; now asserts <new behaviour>. Approved by: <approver>.
   ```
5. **Retiring a test:** `git mv` it to `tests/retired/` (same relative path) and add a `Change history` entry naming the retiring spec, the REQ, the date, and the reason. Never delete it.
6. Record the change in the spec's *Regression Impact* section and in the `docs/REQUIREMENTS.md` changelog.

## Enforcement
The Stop hook blocks finishing when:
- an existing acceptance (regression) test is modified or moved without a spec on the branch listing its REQ(s) under `changes`/`retires`, or without that spec's ID in the file's change history. Exception: a test still pending on the default branch may be enabled and corrected by the implementation of the spec it names, once that spec is Approved with an approved plan (or plan skip);
- an existing acceptance test is deleted instead of moved to `tests/retired/`;
- an added or changed test file references no `REQ-NNN`.

## Workflow: local
- **Pre-push hook** (`.git/hooks/pre-push`, installed by dev-standards): runs `scripts/test/lint.sh` and `scripts/test/unit.sh` in full and blocks the push on failure; `lint.sh` only when `unit` is a manual suite (`manual_tests`). It doesn't run integration tests. No hook runs on commit.
- Before each commit, run only the unit tests for the files it touched (a filter passed through to the runner, e.g. pytest `-k`), unless `unit` is a manual suite.

### Fix attempts with `auto_merge`
- One attempt is a code change followed by a rerun of the failing tests, counted per task (or per phase-end run), and reset when that run passes.
- IMPORTANT: When the **10th** attempt fails, stop changing code, commit nothing broken, and post a concise summary in the Claude app thread (and on the PR if one is open): the failing tests (name, REQ/UC, at most 3 lines of reason), what each attempt changed, the report file names, and what a human should look at.
