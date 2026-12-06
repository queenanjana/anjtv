---
name: dev-standards
description: Install, update, or check the user's dev-standards (core rules, stack rules, templates, requirements/spec/test gate) for Claude Code or Cursor, on this machine or in the current project. Use when asked to sync, update, apply, install, or check dev standards.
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

## 3. Install
1. Preview: `python3 <source>/scripts/sync.py install <target> [--project <repo root>] --dry-run`
2. Show the user the summary (files added/updated/removed, settings changes, legacy files backed up).
3. Run the same command without `--dry-run`.
   - Windows: add `--python python`.

## 4. Report
- List what changed and where backups went.
- New rules load in the next session; tell the user to start one.
- Project targets also merge the required entries into the repo's `.gitignore`; relay any `warning` lines (tracked files that should be ignored) and offer to untrack them with `git rm --cached`.
- Project targets also add `.github/workflows/dev-standards-gate.yml` (the gate as a pull request check); tell the user to make "dev-standards gate" a required status check in the repository's rules or branch protection.
- Project targets: the files under `.claude/` or `.cursor/`, the workflow and `.gitignore` must be committed to take effect for others and in cloud sessions. Commit only if the user asks.

## Check without installing
`python3 <installed bin>/requirements_gate.py --check [repo]` reports every requirements/spec/test/.gitignore problem in a repo; `--fix-gitignore [repo]` adds missing required `.gitignore` entries.
