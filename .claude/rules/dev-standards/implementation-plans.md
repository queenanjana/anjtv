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
  - Phase: `spec-nnn/phase-nn-<slug>` (e.g. `spec-001/phase-01-order-cancel`)
  - Task: `spec-nnn/uc-nnn-tnn-<slug>` (e.g. `spec-001/uc-003-t02-cancel-endpoint`). Never nest a task branch under a phase branch's name (`spec-001/phase-01-x/…`): git cannot hold both refs.

## Writing the Plan
1. Create branch `spec-nnn/plan` from the default branch, after the spec PR has merged.
2. Break the spec into **phases** (epics) and each phase into **use cases** (user stories), then each use case into **tasks** (one PR each).
3. **Phases:**
   - Each phase is user-visible and releasable on its own. If a phase isn't user-visible, it isn't a phase: merge it into the phase that makes it visible.
   - Avoid feature flags. Use one only when no user-visible split exists, with the user's agreement, and plan a task to remove it.
   - Phases are ordered. A phase may depend only on earlier phases, never on a later one.
   - Each phase lists its dependencies (`none`, or the phases it needs). A dependent phase is **blocked**: create its branch only after every phase it needs has merged to the default branch. Phases with no dependency between them may run in parallel.
4. **Use cases:**
   - Each is one testable behaviour, with Given/When/Then acceptance criteria.
   - Every criterion maps to at least one test by name. Acceptance tests come from the spec PR (see `.claude/rules/dev-standards/testing.md`); a use case's tasks remove their pending markers.
   - Each use case lists the spec requirements (`REQ-NNN`) it delivers. Every acceptance criterion in the spec is covered by at least one use case.
5. **Tasks:** small, ordered steps, each one PR. Note which tasks depend on others (stack them) and which don't (parallel).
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
- Project installs add `.github/workflows/dev-standards-gate.yml`, which runs the gate with `--ci` on every pull request. Make "dev-standards gate" a required status check for the default branch and `spec-*/**` branches.

## Implementing a Phase
- Create the phase branch from the default branch once the phase is unblocked.
- Task PRs target the phase branch, never the default branch.
- **Stacked PRs:** when tasks depend on each other, stack them (each PR targets the one below it) and merge bottom-up. Keep a stack to 3–4 PRs. Tools such as `gh stack`, Graphite or git-spice make restacking easier. Independent tasks branch from the phase branch in parallel.
- **Rebase:** rebase the phase branch on the default branch before every commit to it (including merging a task PR into it) and before opening the phase PR. Push with `--force-with-lease`, never plain `--force`, and restack open task PRs on the result.
- **Size:** keep each PR to at most 500 changed lines (additions plus deletions). Generated files, lockfiles and test fixtures don't count. A larger PR is allowed only when splitting it would leave a broken or meaningless step; say why in the PR body.
- **Traceability:** PR titles and commit messages start with the most specific ID: `SPEC-001-UC-003-T02: add cancel endpoint`, `SPEC-001-PHASE-01: order cancellation`. PR bodies link the plan.
- **Review:** an agent review is enough for a task PR, except for major changes: a data model change or migration, or a large change to the user experience or application behaviour. For those, ask the user to review and let them decide whether an agent review is enough or they will give feedback.
- **Merging into the phase branch:** squash merge, when the task meets its definition of done.
- **Phase to default branch:** one PR from the phase branch, squash merged, only with approval from a GitHub user allowed to merge to the default branch. Delete the phase branch afterwards, on GitHub and locally (see `.claude/rules/dev-standards/git-workflow.md`). Don't merge any PR unless the user asks.

## Definition of Done
- **Task PR:** CI is green; tests added or updated for the change (no coverage percentage is required, and never write tests only to raise coverage); within the size limit (or the exception explained); IDs in the title and commits; reviewed (see *Review* above).
- **Use case:** every Given/When/Then criterion has a passing test; pending markers removed; docs updated; its status rows updated.
- **Phase:** every use case is done; the branch is rebased on the default branch; the full regression suite passes; the result is user-visible; an entry is added to `CHANGELOG.md` at the repository root (create it if missing); squash merged by an approved user; branch deleted.
- **Spec:** every phase is released; then follow *Done* in `.claude/rules/dev-standards/requirements-specs.md`.

## Status Table
- The plan's status table is the source of truth for progress (no sync to GitHub issues). It has one row per task: phase, use case, task, PR, state.
- States: `Not started` · `Blocked` · `In progress` · `In review` · `Merged to phase` · `Released` · `Deprecated`.
- Update the row in the PR that changes its state (add the PR number once the PR exists). Mark rows `Released` in the phase PR.

## When the Plan Changes
- Change the plan only in a PR (on a `spec-nnn/plan-<slug>` branch, or in the task PR that discovered the need when the change is small), and get it re-approved before acting on it.
- Record every change in the plan's *Change Log*: date, what changed, why, the PR, the approval, and the use cases added, changed or deprecated.
- Never delete or renumber a use case. Set a dropped one, and its open tasks, to `Deprecated` with the reason, whether its work was in progress or already merged; follow-up tasks remove or revert merged code.
- If the change alters the spec's scope or requirements, follow *Scope change* in `.claude/rules/dev-standards/requirements-specs.md` first.
