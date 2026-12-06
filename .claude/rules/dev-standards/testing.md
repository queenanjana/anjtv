# Testing (every project)

## Layout
```
tests/
  acceptance/   black-box, requirements-based tests; on the default branch these are the regression suite
  unit/         white-box tests of implementation details
  retired/      tests for retired or replaced requirements; never run, kept as the audit trail
```
- Group by functional area inside each folder (e.g. `tests/acceptance/orders/`); mirror the same relative path in `tests/retired/`.
- Shared fixtures/helpers live inside the folder that uses them (e.g. `tests/acceptance/conftest.py`).
- Configure each stack's runner to use these folders (e.g. `prove -lr tests/unit`, pytest `testpaths`, Vitest/Playwright `include`) and to exclude `tests/retired/`.

## Acceptance Tests (black box)
- IMPORTANT: Write them from the spec's acceptance criteria during the spec phase, before implementation, and include them in the spec PR. At least one test per acceptance criterion.
- Test only through public interfaces: HTTP API, UI (Playwright), CLI, generated files. Never import application internals, query the database directly, or mock application code.
- Until the feature is implemented, mark new tests **pending** (skipped with reason `SPEC-NNN not implemented`). The implementation PR removes the pending marker.
- Environment-independent: base URL, credentials, and test accounts come from env/config (e.g. `ACCEPTANCE_BASE_URL`). Never hardcode URLs or secrets.
- The regression target is staging (prod-like). Never run against production unless the user explicitly asks.
- Self-contained: create your own data with unique names, clean up afterwards, no ordering dependencies, rely only on documented seed data/test accounts.

## Unit Tests
- Written during implementation for internals, edge cases, and error paths. Mocks are fine here.
- Not part of the regression suite, but still reference the requirement they support.

## Traceability
- IMPORTANT: Every test references the requirement(s) it verifies; acceptance tests also reference the spec that introduced them.
  - pytest: `@pytest.mark.req("REQ-031")`, `@pytest.mark.spec("SPEC-007")`, `@pytest.mark.pending` (register markers; `pending` skips)
  - Vitest / Playwright: title prefix `[REQ-031][SPEC-007] cancels an unshipped order`; tag `@pending`
  - Perl: `subtest '[REQ-031][SPEC-007] cancels an unshipped order'`; pending via `SKIP` or `TODO`
  - C/C++ (GoogleTest): `TEST(Orders, REQ031_CancelsUnshippedOrder)`; CTest `LABELS REQ-031 SPEC-007`
- Commit messages name the spec: `SPEC-007: add acceptance tests for REQ-031`.

## Regression Suite
- All non-pending tests in `tests/acceptance/` on the default branch. Runs ad hoc or on a schedule against staging.
- The full suite must pass before any PR merges, and new tests must never break it.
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
