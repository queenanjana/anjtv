# Implementation Plans (every project)

IMPORTANT: Once a spec is approved, the next step is always an implementation plan. Write no implementation code until the plan is approved too. Spec-tier changes only (see `.claude/rules/dev-standards/requirements-specs.md`); direct updates and no-update changes need no plan.

## Files and IDs
- Plan: `docs/plans/SPEC-NNN-plan.md`, one per spec, created from `.claude/dev-standards/templates/PLAN.md`. The number is the spec's number.
- IDs, numbered from 01/001 within the spec and never reused:
  - Phase: `SPEC-NNN-PHASE-NN` (e.g. `SPEC-001-PHASE-02`)
  - Use case: `SPEC-NNN-UC-NNN` (e.g. `SPEC-001-UC-003`), unique across the whole plan, not per phase
  - Task: `SPEC-NNN-UC-NNN-TNN` (e.g. `SPEC-001-UC-003-T02`)
- Branches, all lowercase:
  - Plan: `spec-nnn/plan`
  - Phase: `spec-nnn/phase-nn-<slug>` (e.g. `spec-001/phase-01-order-cancel`). Tasks have no branches of their own: they are commits on the phase branch.

## Writing the Plan
1. Create branch `spec-nnn/plan` from the default branch, after the spec PR has merged.
2. Break the spec into **phases** (epics) and each phase into **use cases** (user stories), then each use case into **tasks** (one or more commits each).
3. **Phases:**
   - IMPORTANT: Each phase is the **smallest** user-visible, independently releasable piece of work. The phase PR is the unit of review, so a phase too big to review comfortably in one PR is split into more phases (a plan change, recorded in the plan's *Change Log*).
   - Each phase is user-visible and releasable on its own. If a phase isn't user-visible, it isn't a phase: merge it into the phase that makes it visible.
   - Avoid feature flags. Use one only when no user-visible split exists, with the user's agreement, and plan a task to remove it.
   - Phases are ordered. A phase may depend only on earlier phases, never on a later one.
   - Each phase lists its dependencies (`none`, or the phases it needs). A dependent phase is **blocked**: create its branch only after every phase it needs has merged to the default branch. Phases with no dependency between them may run in parallel.
4. **Use cases:**
   - Each is one testable behaviour, with Given/When/Then acceptance criteria.
   - Every criterion maps to at least one test by name. Acceptance tests come from the spec PR (see `.claude/rules/dev-standards/testing.md`); a use case's tasks remove their pending markers.
   - Each use case lists the spec requirements (`REQ-NNN`) it delivers. Every acceptance criterion in the spec is covered by at least one use case.
5. **Tasks:** small, ordered steps, each one or more commits on the phase branch. Note which tasks depend on others.
6. Fill in the status table: one row per task, plus one per use case with no tasks yet.
7. Commit (`SPEC-NNN: implementation plan`), push, and open a PR titled `SPEC-NNN: implementation plan`. Set `Status: In Review` and record the PR number in the plan header.
8. IMPORTANT: **Stop.** The plan needs the same approval as a spec (approvers in `.claude/dev-standards/requirements-gate.json` (installed defaults; override per project in `.claude/requirements-gate.json`), chat or GitHub; see *Spec Workflow* step 5 in `.claude/rules/dev-standards/requirements-specs.md`). Record `Approved by:` and `Approved at:`; never self-approve.

## Skipping the Plan
- Only a listed plan-skip approver (`plan_skip_approvers` in `.claude/dev-standards/requirements-gate.json` (installed defaults; override per project in `.claude/requirements-gate.json`)) can skip the plan for a spec, and only explicitly for that spec. Approving the spec is never a skip.
- Record it in the spec header, exactly as given:
  - chat: `- Plan: skipped by <email> (chat)`, only when that approver says so in the conversation (e.g. "skip the plan for SPEC-007");
  - GitHub: `- Plan: skipped by <login> (GitHub PR #N)`, when that approver commented or reviewed on PR #N with `skip plan SPEC-NNN`.
- Never record a skip that didn't happen.

## Enforcement
- The requirements gate blocks implementation files on any branch whose specs in play (changed specs, the spec in the branch name, specs that commit subjects start with) include an Approved spec without an approved plan or a valid skip. Implemented specs need no plan.
- Project installs add `.github/workflows/dev-standards-gate.yml`, which runs the gate with `--ci` on pull requests (see *Workflow* below for which). Make "dev-standards gate" a required status check for the default branch.

## Implementing a Phase
- Create the phase branch from the default branch once the phase is unblocked. One branch and **one PR per phase**, to the default branch. Tasks are never opened as PRs; there are no stacked PRs and no line limit.
- **Commits per task:** a task may take several commits. Each commit subject starts with the task ID (`SPEC-001-UC-003-T02: add cancel endpoint`), and each commit is made only after the unit tests for the files it touched and `scripts/test/lint.sh` pass. A task is `Done` at its last commit.
- **Tests:** a task that changes behaviour adds or updates at least one test that fails without the change (see `.claude/rules/dev-standards/testing.md`).
- **Push after every task:** push the phase branch at the end of every task (see *Workflow* below for what runs first).
- **Draft phase PR:** at the first push, open the phase PR to the default branch as a **draft**, titled with the phase ID (`SPEC-001-PHASE-01: order cancellation`) and linking the plan. Mark it ready for review only at phase end. A draft is never merged.
- **Task comment:** after pushing a task, post one comment on the phase PR:
  - the task ID and a few lines on what changed;
  - the tests added or updated, or `No behaviour change: <reason>` when there are none;
  - the tests and lint run, with their results (and report file names, if the run wrote any); each manual suite (`manual_tests`) the task's tests belong to as `not run (manual)`;
  - anything the user should look at.
  The user can review as work lands with GitHub's per-commit view and "Changes since your last review". The draft PR and its comments don't replace the review of the phase PR.
- **Self-review (optional):** when `.dev-standards.yml` sets `task_self_review: true`, review your own diff for the task before its last commit, fix what you find, and add a line on it to the task comment. With the key unset or `false`, no self-review.
- **Review:** on the phase PR. An agent review is enough, except for major changes: a data model change or migration, or a large change to the user experience or application behaviour. For those, ask the user to review and let them decide whether an agent review is enough or they will give feedback.
- **Phase to default branch:** at phase end (see *Workflow* below), mark the PR ready; it is squash merged only after the user's explicit OK. Delete the phase branch afterwards, on GitHub and locally (see `.claude/rules/dev-standards/git-workflow.md`).

## Phase-End Checks
Before marking a phase PR ready:
1. Run `scripts/test/phase-check.sh --phase <PHASE-ID>`: dependency audit (Python `pip-audit`, JS/TS `npm audit`), each stack's lockfile committed and matching its manifest, and a `CHANGELOG.md` entry naming the phase. Audit findings fail unless listed in `audit_ignore` in `.dev-standards.yml`, each with an ID and a reason; only the user sets it.
2. From the phase-end acceptance report, confirm that every Given/When/Then criterion of every use case in the phase maps to a passing test, and list any gap. When `acceptance` is a manual suite, confirm instead that each criterion maps to a test by name and mark it `not run (manual)`.
- Any failure or gap keeps the PR a draft until fixed. Under `auto_merge` it counts as a failed attempt.
- Mutation testing and complexity limits are not required.

## Definition of Done
- **Task:** code plus tests (a test for every behaviour change; no coverage percentage is required, and never write tests only to raise coverage); unit tests for the touched files and `scripts/test/lint.sh` pass; commits start with the task ID; pushed; task comment posted; status row `Done`.
- **Use case:** every Given/When/Then criterion has a passing test; pending markers removed; docs updated; its status rows updated.
- **Phase:** every use case is done; the branch is rebased on the default branch; the phase-end test runs pass; the result is user-visible; an entry is added to `CHANGELOG.md` at the repository root (create it if missing), naming the phase ID; PR marked ready, reviewed, squash merged with the user's OK; branch deleted.
- **Spec:** every phase is released; then follow *Done* in `.claude/rules/dev-standards/requirements-specs.md`.

## Status Table
- The plan's status table is the source of truth for progress (no sync to GitHub issues). It has one row per task: phase, use case, task, phase PR, state.
- States: `Not started` · `Blocked` · `In progress` · `Done` · `Released` · `Deprecated`.
- Update a task's row in its last commit (`Done`), and mark the phase's rows `Released` at phase end.

## When the Plan Changes
- Change the plan only in a PR (on a `spec-nnn/plan-<slug>` branch, or in the phase PR that discovered the need when the change is small), and get it re-approved before acting on it.
- Record every change in the plan's *Change Log*: date, what changed, why, the PR, the approval, and the use cases added, changed or deprecated.
- Never delete or renumber a use case. Set a dropped one, and its open tasks, to `Deprecated` with the reason, whether its work was in progress or already merged; follow-up tasks remove or revert merged code.
- If the change alters the spec's scope or requirements, follow *Scope change* in `.claude/rules/dev-standards/requirements-specs.md` first.

## Workflow: local
Applies when the workflow in force is `local` (see the core rules): phases are developed on the user's own computer with Claude Code, never in cloud sessions, and tasks are never opened as PRs.
- **Worktrees:** develop each phase in its own git worktree at `../<repo>-pNN` (phase number, zero-padded), on that phase's branch: `git worktree add ../<repo>-p01 -b spec-nnn/phase-01-<slug> <default branch>`.
- **One phase at a time** by default. Phases run in parallel only when they're independent, each in its own worktree with its own staging environment, unless the project's docs say they can share one.
- **Tasks:** each task adds or updates unit tests. Before each commit, run only the unit tests for the files it touched (a filter, e.g. `scripts/test/unit.sh -k <name>`) and `scripts/test/lint.sh`. Nothing runs on commit: run the checks yourself.
- **Push after every task:** the pre-push hook runs `scripts/test/lint.sh` and the full unit suite and blocks the push on failure (see `.claude/rules/dev-standards/testing.md`). Never bypass it with `--no-verify`.
- **Phase end:**
  1. Rebase the phase branch on the default branch (push with `--force-with-lease`).
  2. Bring up the phase's staging environment and deploy the build (see `.claude/rules/dev-standards/testing.md`).
  3. Run `scripts/test/integration.sh` there, then `scripts/test/acceptance.sh` against it.
  4. Update `CHANGELOG.md` and the plan's status table.
  5. Run the phase-end checks (see *Phase-End Checks* above).
  6. Mark the draft phase PR (the phase's record PR, of any size) ready for review. It is squash merged only after the user's explicit OK, unless `auto_merge` is on (below). Then clean up (see `.claude/rules/dev-standards/git-workflow.md`).
- **CI:** tests are not run in CI. The only CI check is the gate, on pull requests to the default branch; make it the required status check on the default branch only.

### With `auto_merge`
Off by default. It is on only when `.dev-standards.yml` sets `auto_merge: true` (valid only with `workflow: local`). When it is on:
- **Fix freely before a push:** fix code and rerun the failing tests without asking, up to the cap in `.claude/rules/dev-standards/testing.md`.
- **Merge without asking:** once every task of the phase is committed and the phase's unit, integration and acceptance runs and the phase-end checks all pass, mark the draft record PR ready and squash merge it yourself, then clean up (see `.claude/rules/dev-standards/git-workflow.md`). This overrides "don't merge any PR unless the user asks", for phase record PRs only.
- **Continue:** after the merge and cleanup, start the next phase in the plan whose dependencies have all merged, without asking. Stop and tell the user when no phase is unblocked, the plan is finished, or the next work needs a spec or plan that isn't approved, or a plan change (which needs re-approval).
- **Still human:** specs and implementation plans still need a human approval. Never set `auto_merge`, `integration_production`, `audit_ignore`, the gate config or the approver lists yourself.
- **Turning it on or off:** when the user asks to "turn on auto_merge" (or off), open a PR to the default branch that changes only the `auto_merge` line in `.dev-standards.yml`, tell the user it needs their approval, and never merge it without that approval (the gate requires it).
