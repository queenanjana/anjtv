# Requirements & Specs (every project)

IMPORTANT: Every project keeps a living requirements file, and every functionality or behaviour change is reflected in it. New features go through an approved spec first.

## Files
- `docs/REQUIREMENTS.md`: what the application does *now*. Single source of truth. If missing, create it from `.claude/dev-standards/templates/REQUIREMENTS.md`.
- `docs/specs/SPEC-NNN-short-description.md`: a proposed change that needs review and approval. Create from `.claude/dev-standards/templates/SPEC.md`.
  - `NNN` is the next unused number (zero-padded, never reused); the description is kebab-case.
  - Naming and sections are provisional until the spec rules are finalized.
- `docs/plans/SPEC-NNN-plan.md`: the implementation plan for an approved spec. See `.claude/rules/dev-standards/implementation-plans.md`.
- Requirement IDs (`REQ-NNN`) are stable and never reused. Retired requirements stay in the file with `Status: Retired`.
- Tests reference the requirement they cover (e.g. `# REQ-012` / `// REQ-012`).
- IMPORTANT: Every requirement has an `Interfaces:` line listing what it touches, each item in backticks:
  - HTTP: `` `POST /v1/order-items/{order_item_id}` `` · UI: `` `screen:OrderDetail` `` · CLI: `` `cli:export-orders` ``
  - Data: `` `field:order_status` `` · `` `table:orders` `` · Events/files: `` `event:order.cancelled` `` · `` `file:exports/*.csv` ``
  - Impact analysis depends on this field; keep it accurate whenever behaviour changes.

## Which Path
Decide before writing code:
- **Spec required:** new feature; API contract change; data model change or migration; breaking change; auth/security change; change spanning several modules. → Spec workflow below.
- **Direct update:** bug fix restoring documented behaviour, or a small tweak to existing behaviour. → Update `docs/REQUIREMENTS.md` (requirement + changelog line) in the same change. No spec or approval needed.
- **No update:** refactor, formatting, tooling, test-only, or dependency changes with no behaviour change. → State `No requirement change: <reason>` in the end-of-task summary.
- **Unsure:** treat it as spec required, or ask.

## Spec Workflow
1. Create branch `spec/SPEC-NNN-short-description` from the default branch.
2. Write the spec with `Status: In Review`, and in the same branch:
   - update `docs/REQUIREMENTS.md`: new/changed requirements get `Status: Proposed`, an `Interfaces:` line, and a link to the spec;
   - write pending black-box acceptance tests for every acceptance criterion and map them in the spec's *Test Plan* (see `.claude/rules/dev-standards/testing.md`);
   - run the **impact analysis** below and fill in *Regression Impact*;
   - update or move every Direct-tier regression test with its change history.
3. Commit (`SPEC-NNN: <title>`), push, and open a PR with `gh pr create` titled `SPEC-NNN: <title>`. The PR body lists the REQ IDs added/changed/retired and the tests added/changed/retired. Record the PR number in the spec header.
   - If there is no remote or `gh` isn't available, keep the branch local and tell the user.
4. IMPORTANT: **Stop.** Write no implementation code until the spec is approved. Give the user the PR link and wait.
5. **Approval** counts only from approvers listed in `.claude/dev-standards/requirements-gate.json` (installed defaults; override per project in `.claude/requirements-gate.json`):
   - **Chat:** the user explicitly approves this spec in the conversation (e.g. "approved SPEC-007", "proceed with SPEC-007"), and the session's `git config user.email` is a listed chat approver. Record `Approved by: <email> (chat)`.
   - **GitHub:** the spec PR has an `APPROVED` review from a listed GitHub approver. Record `Approved by: <login> (GitHub PR #N)`.
   - Nothing else counts: not other reviewers, comments, general go-aheads given before the spec existed, or your own judgement.
   - Never self-approve, never record an approval that didn't happen, and never edit the approver lists, the gate config, or the hook unless the user explicitly asks.
6. **After approval:** set `Status: Approved`, `Approved by:` and `Approved at:` on the spec branch and push. Once the spec PR has merged, write the implementation plan and get it approved before any implementation code (see `.claude/rules/dev-standards/implementation-plans.md`). Then implement phase by phase as the plan says:
   - make the pending acceptance tests pass and remove their pending markers; add unit tests;
   - run the full regression suite; if anything breaks, follow *When a Change Breaks a Regression Test* in `.claude/rules/dev-standards/testing.md`.
7. **Merging:** don't merge any PR unless the user asks. The spec PR (including its `REQUIREMENTS.md` changes) merges only after a required approver approves it; GitHub branch rules will enforce this.
8. **Done** (after the last phase is released): move the spec's requirements from `Proposed` to `Implemented`, set the spec to `Status: Implemented`, link tests, and add changelog lines.
9. **Scope change** during implementation: update the spec, set it back to `In Review`, and get re-approval before continuing.

## Impact Analysis (before opening the spec PR)
Find the regression tests the spec will or might affect, in three tiers:
1. **Direct** (will change): tests tagged with REQs the spec `changes`/`retires`.
2. **Conflict** (will fail unless addressed): tests for REQs the spec doesn't list but whose acceptance criteria contradict the new ones. Compare each new/changed `WHEN … SHALL …` against the candidate requirements. Every conflict found means adding that REQ to `changes`/`retires`, which moves its tests to Direct.
3. **At risk** (should still pass): tests for other REQs that share an interface with the spec, or that mention a changed endpoint, field, or screen.

Steps:
- Run `python3 .claude/dev-standards/bin/req_impact.py --spec docs/specs/SPEC-NNN-….md` from the repo root. It lists Direct and At-risk tests as table rows and prints the requirements to compare for Tier 2.
- Review the Tier 2 candidates yourself; the script can't judge contradictions.
- Fill the spec's *Regression Impact* table: every changed/retired REQ gets a row (write `no acceptance tests` if it has none); At-risk rows have decision `keep (expected to pass)`.
- After implementation, compare actual regression failures with the table. A failure not predicted there means the analysis missed something: amend the spec and get re-approval.

## Enforcement
- A Claude Code Stop hook (`python3 .claude/dev-standards/bin/requirements_gate.py`) blocks finishing when:
  - behaviour-affecting files changed but `docs/REQUIREMENTS.md` didn't (blocks once per set of changes; not needed on branches implementing an Approved spec with an approved plan), or
  - implementation files changed while a spec in play isn't validly approved, or while an Approved spec has no approved implementation plan or recorded plan skip (see `.claude/rules/dev-standards/implementation-plans.md`). Specs in play: specs changed on the branch, the spec in the branch name (`spec-nnn/…`, `spec/SPEC-NNN-…`), and specs that commit subjects start with (`SPEC-NNN…`); or
  - a spec changed without a matching `docs/REQUIREMENTS.md` change, or
  - a spec changes/retires REQs that its *Regression Impact* section doesn't cover, or
  - a test change breaks the rules in `.claude/rules/dev-standards/testing.md` (unauthorized regression-test change, deletion, missing REQ reference).
- Project installs also add `.github/workflows/dev-standards-gate.yml`, which runs the same checks (`--ci`) on every pull request. Make it a required status check so unapproved work can't merge; the hook is the early warning, the check is the hard stop.
- When blocked, fix the cause (update the docs, or move implementation changes off the branch and wait for approval) or explain why no requirement changed. Never work around the checks.
