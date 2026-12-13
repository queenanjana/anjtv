# Git Workflow (every project)

## Merging
- IMPORTANT: Always **squash merge** pull requests, into every target branch. Never use merge commits or rebase merging.
  - `gh pr merge <number> --squash`, or the API with `merge_method=squash`.
  - The squash commit title is the PR title (with its IDs) and the PR number, e.g. `SPEC-001-UC-003-T02: add cancel endpoint (#42)`.
- Don't merge any PR unless the user asks, and only after the approvals the other rules require.

## Deleting Branches
- IMPORTANT: Deleting a merged branch is **automatic**. Straight after any PR merges, delete its branch **both on GitHub and locally** without being asked; don't offer it or wait for a request. A merged branch is never left behind.
- Do it from the **user's own computer** (their local clone, with their own `gh` login).
- **Cloud and sandboxed sessions** can't delete branches with their own GitHub access: straight after the merge, run the steps through a Remote Control session on the user's computer, in their clone with their `gh` login. Only if that route fails, give the user the commands (or the branches page link) and say what failed. Never report a branch as deleted until it is.
- Steps, from the user's clone:
  1. Confirm the PR is merged: `gh pr view <number> --json state` shows `MERGED`. Never delete before this.
  2. On GitHub: `gh pr merge <number> --squash --delete-branch` when merging from there, or afterwards `gh api -X DELETE repos/<owner>/<repo>/git/refs/heads/<branch>` (or `git push origin --delete <branch>`).
  3. Locally: switch to the target branch and pull, then `git branch -D <branch>`. Squash merges leave the branch's own commits unmerged as far as git can tell, so `-d` refuses; use `-D` only after step 1.
  4. `git fetch --prune` to drop stale remote-tracking references.
- Never delete a branch whose PR is open or closed without merging, or that holds commits not in any PR, unless the user asks.

## Release Branch
- IMPORTANT: Work merges to `main` (the default branch). A `release` branch holds the last build that passed the full suite on staging; production deploys only from `release` (a tag on it), never from `main` or a phase branch. How production is deployed is defined by each project.
- **After every merge to `main`**, the session that merged it:
  1. brings up staging and deploys that commit (`scripts/test/staging-up.sh`, see `.claude/rules/dev-standards/testing.md`);
  2. runs the full suite (unit, integration, acceptance) against it, once per deploy target when `.dev-standards.yml` lists `targets:` (pass `--target <name>` to `staging-up.sh` and the test scripts), otherwise once against the default staging. A cloud session that can't reach staging runs this on the user's computer through Remote Control.
- **Manual suites** (`manual_tests`, see `.claude/rules/dev-standards/testing.md`) are skipped in step 2; with all three manual, skip steps 1 and 2 and move `release` straight after the merge. Deploys run no test step for a manual suite.
- **When it passes** (on every listed target): move `release` forward to that exact commit by fast-forward only, `git push origin <sha>:refs/heads/release` (it fails unless it is a fast-forward), then tag it `release-YYYY-MM-DD.N` (UTC date, `N` counting from 1 per day) and push the tag.
- The tag is annotated, and its message lists each suite as `passed` or `not run (manual)`, so a tag shows what was tested.
- **When it fails:** leave `release` unchanged and revert the merge on `main` with `git revert` in a revert PR, never a force-push. Without `auto_merge`, open the revert PR, tell the user, and merge it only on their OK. With `auto_merge` on, merge the revert PR yourself and count it as a failed merge attempt of the original phase.
- Never commit to, force-push, rebase or reset `release`; it only moves forward to a passing `main` commit. Recommend protecting it on GitHub (no force pushes, no deletion), changed only when the user asks.

## Repository Settings
Recommend these for every repository, and change them only when the user asks (from their computer, with their `gh` login):
- Allow squash merging only (turn off merge commits and rebase merging).
- Automatically delete head branches after merge.
- Default squash commit message: the PR title and description.
- `gh api -X PATCH repos/<owner>/<repo> -F allow_squash_merge=true -F allow_merge_commit=false -F allow_rebase_merge=false -F delete_branch_on_merge=true -f squash_merge_commit_title=PR_TITLE -f squash_merge_commit_message=PR_BODY`

## Workflow: local
- **Cleanup after a phase PR merges**, in one step on the user's computer (no Remote Control needed), once the PR is confirmed `MERGED`:
  1. `git worktree remove ../<repo>-pNN` (from the main clone);
  2. `gh api -X DELETE repos/<owner>/<repo>/git/refs/heads/<branch>` (or `git push origin --delete <branch>`), unless the merge already deleted it;
  3. switch the main clone to the default branch and pull, `git branch -D <branch>`, `git fetch --prune`.

### Merge attempts with `auto_merge`
- A **merge attempt** on a phase record PR: rebase the phase branch on the default branch; rerun unit, integration and acceptance (on staging); push; wait for the gate check; squash merge. Any failure in those steps fails the attempt.
- Manual suites (`manual_tests`) are skipped in a merge attempt. The attempt's PR comment lists each suite as `passed` or `not run (manual)`. When all three are manual, warn the user on the PR and in the Claude app thread that no tests ran, then merge anyway: the developer chose this.
- After a failed attempt, fix the cause and start a new attempt. Count attempts per PR.
- IMPORTANT: When the **third** attempt on a PR fails, stop changing code and leave the PR open. Post the same summary as a PR comment and in the Claude app thread:
  - for each attempt: the failing step; each failing test (name, REQ/UC, at most 3 lines of reason); what you changed; the report file names;
  - then what you think a human should look at.
- After an escalation, restart the count only if the user says to continue.
