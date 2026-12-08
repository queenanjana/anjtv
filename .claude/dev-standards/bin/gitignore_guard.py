"""Required .gitignore entries: check a repository and add missing ones.

Used by requirements_gate.py (check, `--fix-gitignore`) and by scripts/sync.py (project installs).
Patterns come from `required_gitignore` in requirements-gate.json; plain names such as `.env`,
`*.db` or `.venv/` match at any depth from the root .gitignore.
Source: https://github.com/queenanjana/dev-standards
"""
from __future__ import annotations

import fnmatch
import os
import subprocess
from pathlib import Path

HEADER = "# Required by dev-standards (https://github.com/queenanjana/dev-standards). Keep these lines."
NESTED_PROBE_DIR = "dev-standards-probe/nested/"
RETIRED = ("package-lock.json", "yarn.lock")  # lockfiles are committed now (REQ-056)


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=30)


def _norm(line: str) -> str:
    """Pattern as written, minus a leading `**/`, so `**/.env` counts as `.env`."""
    line = line.strip()
    return line[3:] if line.startswith("**/") else line


def missing_lines(text: str, patterns: list[str]) -> list[str]:
    present = {_norm(line) for line in text.splitlines()}
    return [p for p in patterns if _norm(p) not in present]


def merge(text: str, patterns: list[str]) -> str:
    """Add the missing patterns under the dev-standards header, keeping every existing line."""
    missing = missing_lines(text, patterns)
    if not missing:
        return text
    lines = text.splitlines()
    if HEADER in lines:
        at = lines.index(HEADER) + 1
        return "\n".join(lines[:at] + missing + lines[at:]) + "\n"
    block = [HEADER, *missing]
    if lines and lines[-1].strip():
        block.insert(0, "")
    return "\n".join(lines + block) + "\n"


def _probe(pattern: str) -> str:
    name = _norm(pattern).lstrip("/").rstrip("/").replace("*", "example")
    return name + "/probe" if pattern.endswith("/") else name


def _matches(path: str, pattern: str) -> bool:
    """Whether a tracked file falls under a simple, any-depth gitignore pattern."""
    pattern = _norm(pattern)
    parts = path.split("/")
    if pattern.endswith("/"):
        return any(fnmatch.fnmatch(part, pattern[:-1]) for part in parts[:-1])
    return fnmatch.fnmatch(parts[-1], pattern)


def _negations(root: Path, ignore_files: list[str], patterns: list[str]) -> list[str]:
    problems = []
    for rel in ignore_files:
        file = root / rel
        if not file.is_file():
            continue
        for line in file.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.startswith("!"):
                continue
            negated = _norm(line[1:]).lstrip("/").rstrip("/")
            for pattern in patterns:
                bare = _norm(pattern).rstrip("/")
                if fnmatch.fnmatch(negated, bare) or fnmatch.fnmatch(_probe(pattern).split("/")[0], negated):
                    problems.append(f"{rel}: '{line.strip()}' re-includes files that must stay ignored ({pattern})")
                    break
    return problems


def problems(root: Path, patterns: list[str]) -> list[str]:
    """Everything that stops the required patterns from being ignored in this repository."""
    if not patterns:
        return []
    found = []
    gitignore = root / ".gitignore"
    text = gitignore.read_text(encoding="utf-8", errors="replace") if gitignore.is_file() else ""
    missing = missing_lines(text, patterns)
    if missing:
        found.append(f".gitignore: missing {', '.join(missing)}")
    listed = _git(root, "ls-files", "-z")
    tracked = [p for p in listed.stdout.split("\0") if p] if listed.returncode == 0 else []
    ignore_files = sorted({".gitignore", *(p for p in tracked if p.endswith("/.gitignore"))})
    found += _negations(root, ignore_files, patterns)
    if not missing:  # entries present: confirm git really ignores them, at the root and in nested folders
        dirs = ["", NESTED_PROBE_DIR, *(p[: -len(".gitignore")] for p in ignore_files if "/" in p)]
        for pattern in patterns:
            probes = [d + _probe(pattern) for d in dirs]
            ignored = set(_check_ignored(root, probes))
            for path in probes:
                if path not in ignored:
                    found.append(f"{path}: not ignored by git; check for rules that re-include {pattern}")
                    break
    for path in tracked:
        hit = next((p for p in patterns if _matches(path, p)), None)
        if hit:
            found.append(f"{path}: tracked although it matches {hit}; untrack it with `git rm --cached`")
    return found


def _check_ignored(root: Path, paths: list[str]) -> list[str]:
    result = subprocess.run(
        ["git", "-c", f"core.excludesFile={os.devnull}", "check-ignore", "--no-index", "--stdin"],
        cwd=root, input="\n".join(paths) + "\n", capture_output=True, text=True, timeout=30,
    )
    return result.stdout.splitlines()


def fix(root: Path, patterns: list[str]) -> list[str]:
    """Add missing patterns to the root .gitignore; return the lines added."""
    gitignore = root / ".gitignore"
    text = gitignore.read_text(encoding="utf-8") if gitignore.is_file() else ""
    added = missing_lines(text, patterns)
    if added:
        gitignore.write_text(merge(text, patterns), encoding="utf-8")
    return added


def retire(text: str) -> tuple[str, list[str], list[str]]:
    """Drop retired patterns from the dev-standards block (the header and the lines after it, up to a blank line).
    Return (new text, lines removed, retired lines left elsewhere for the user to decide on)."""
    lines, removed, outside, in_block = text.splitlines(), [], [], False
    kept = []
    for line in lines:
        if line.strip() == HEADER:
            in_block = True
        elif not line.strip():
            in_block = False
        elif _norm(line) in RETIRED:
            if in_block:
                removed.append(line.strip())
                continue
            outside.append(line.strip())
        kept.append(line)
    if not removed:
        return text, [], outside
    return "\n".join(kept) + "\n", removed, outside


def retire_in_file(root: Path) -> tuple[list[str], list[str]]:
    """Apply `retire` to the root .gitignore; return (removed, left elsewhere)."""
    gitignore = root / ".gitignore"
    if not gitignore.is_file():
        return [], []
    new, removed, outside = retire(gitignore.read_text(encoding="utf-8"))
    if removed:
        gitignore.write_text(new, encoding="utf-8")
    return removed, outside
