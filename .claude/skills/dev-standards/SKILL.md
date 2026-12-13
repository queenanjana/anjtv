---
name: dev-standards
description: Install, update, switch, or check the user's dev-standards (core rules, stack rules, templates, requirements/spec/test gate, cloud or local workflow) for Claude Code or Cursor, on this machine or in the current project. Use when asked to sync, update, apply, install, switch, or check dev standards, e.g. "install my dev-standards local" or "switch dev-standards to cloud".
---
# dev-standards

Source of truth: https://github.com/queenanjana/dev-standards. Never edit installed copies; change the repo instead.

## 1. Find the source checkout
In order:
1. `source_dir` in `~/.claude/dev-standards/manifest.json` (user install) or `.claude/dev-standards/manifest.json` (project install), if that folder exists and is a git repo.
2. A `dev-standards` repository attached to this session.
3. Otherwise ask the user before cloning: `git clone https://github.com/queenanjana/dev-standards ~/dev-standards`.

Then update it with `git -C <source> pull --ff-only`. If that fails, report it and stop; never force.

## 2. Pick the target
- **claude-user**: Claude Code on this computer (all projects). Writes to `~/.claude/`.
- **claude-project**: the current repository, for cloud/web/mobile sessions and collaborators. Writes to `<repo>/.claude/`.
- **cursor-project**: Cursor in the current repository. Writes to `<repo>/.cursor/`.

In a cloud session (no persistent home folder), use **claude-project**. If unclear, ask.

## 3. Pick the workflow
- `cloud`: phases worked from cloud sessions. `local`: phases developed on the user's computer in git worktrees, with a pre-push hook.
- "install my dev-standards cloud" / "install my dev-standards local": pass `--workflow cloud|local`.
- Otherwise omit `--workflow`: the installer uses the repository's `.dev-standards.yml`, then its `CLAUDE.md` / `AGENTS.md`, then the user default, then `cloud`.
- A claude-user install records its workflow as the user default; a project install writes `workflow:` to `<repo>/.dev-standards.yml`.

## 4. Install
1. Preview: `python3 <source>/scripts/sync.py install <target> [--project <repo root>] [--workflow cloud|local] --dry-run`
2. Show the user the summary (files added/updated/removed, settings changes, legacy files backed up).
3. Run the same command without `--dry-run`.
   - Windows: add `--python python`.

## 5. Report
- List what changed and where backups went.
- New rules load in the next session; tell the user to start one.
- Project targets also merge the required entries into the repo's `.gitignore`; relay any `warning` lines (tracked files that should be ignored) and offer to untrack them with `git rm --cached`.
- Project targets also add `.github/workflows/dev-standards-gate.yml` (the gate as a pull request check); tell the user to make "dev-standards gate" a required status check in the repository's rules or branch protection.
- Project targets add the test scripts under `scripts/test/` where missing (never overwriting the project's own), and update `lint.sh`, `phase-check.sh` and their `lib/` files unless marked `# dev-standards: custom` (relay any `updated` lines: the old copy is in backups); tell the user to fill in `scripts/test/staging-up.sh`, which fails until they do, and to install the lint tools `lint.sh` names (e.g. `gitleaks`).
- Project targets: the files under `.claude/` or `.cursor/`, the workflow and `.gitignore` must be committed to take effect for others and in cloud sessions. Commit only if the user asks.

## Switch a repository's workflow
"switch dev-standards to cloud" / "switch dev-standards to local":
1. Preview: `python3 <source>/scripts/sync.py switch cloud|local --project <repo root> --dry-run`, and show the summary.
2. Run it without `--dry-run`.
3. Tell the user which files to commit: `.dev-standards.yml`, the rules under `.claude/` or `.cursor/`, `.github/workflows/dev-standards-gate.yml`, `.gitignore` and any new `scripts/test/` files. The pre-push hook (`local` only) lives in `.git/hooks/` and isn't committed: each clone gets it from an install or switch.

## Make test suites manual or automatic
"make unit tests manual", "run integration tests automatically again", "turn off automatic tests":
- Change only the `manual_tests` line or list in `.dev-standards.yml` (`unit`, `integration`, `acceptance`; drop the key when none are manual).
- Re-run the installer for the repository (dry run first, show the summary), so the `local` pre-push hook matches.
- Tell the user which files to commit, and that other clones need the installer re-run for their own hook.

## Turn auto_merge on or off
"turn on auto_merge" / "turn off auto_merge":
- Read `.dev-standards.yml`. If the workflow isn't `local`, refuse: `auto_merge` needs `workflow: local` (offer "switch dev-standards to local").
- Otherwise open a PR to the default branch that changes only the `auto_merge` line (`auto_merge: true` or `false`), tell the user it needs their approval, and never merge it without that approval. The gate requires a listed approver's review on any PR that changes `.dev-standards.yml` while `auto_merge` is on, before or after the change.

## Check without installing
`python3 <installed bin>/requirements_gate.py --check [repo]` reports every requirements/spec/test/.gitignore problem in a repo; `--fix-gitignore [repo]` adds missing required `.gitignore` entries.
