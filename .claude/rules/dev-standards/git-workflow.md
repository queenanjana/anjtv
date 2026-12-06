# Git Workflow (every project)

## Merging
- IMPORTANT: Always **squash merge** pull requests, into every target branch (default branch, phase branches, any other). Never use merge commits or rebase merging.
  - `gh pr merge <number> --squash`, or the API with `merge_method=squash`.
  - The squash commit title is the PR title (with its IDs) and the PR number, e.g. `SPEC-001-UC-003-T02: add cancel endpoint (#42)`.
- Don't merge any PR unless the user asks, and only after the approvals the other rules require.
- **Stacked PRs:** squashing rewrites history, so after the bottom PR merges, rebase the next PR onto the target branch (`git rebase --onto <target> <old base> <branch>`), push with `--force-with-lease`, retarget it, then merge it.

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

## Repository Settings
Recommend these for every repository, and change them only when the user asks (from their computer, with their `gh` login):
- Allow squash merging only (turn off merge commits and rebase merging).
- Automatically delete head branches after merge.
- Default squash commit message: the PR title and description.
- `gh api -X PATCH repos/<owner>/<repo> -F allow_squash_merge=true -F allow_merge_commit=false -F allow_rebase_merge=false -F delete_branch_on_merge=true -f squash_merge_commit_title=PR_TITLE -f squash_merge_commit_message=PR_BODY`
