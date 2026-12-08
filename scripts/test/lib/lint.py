#!/usr/bin/env python3
"""Default lint, format, type and secret checks behind scripts/test/lint.sh (installed by dev-standards).

  lint.py              check everything (before every commit and push)
  lint.py --fix        format and safe autofixes on the files changed on this branch, then check
  lint.py --fix --all  the same on every file (a repository-wide reformat: its own commit)

Stacks: Python (pyproject.toml or *.py): ruff check, ruff format --check, mypy (--strict without a mypy
config); Perl (*.pl, *.pm): perlcritic, perltidy; JS/TS (package.json): eslint, prettier --check,
tsc --noEmit; C/C++: clang-format; shell (*.sh): shellcheck. Secrets: gitleaks, always.
Paths listed under `lint_exclude:` in .dev-standards.yml (vendored or upstream code) are left out of every
check and fix; gitleaks still scans everything. Each tool uses the project's own config when it has one. A missing tool fails the run; nothing is skipped.
Re-installs update this file unless it holds a line reading exactly "# dev-standards: custom".
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HINTS = {
    "ruff": "install it in .venv (.venv/bin/pip install ruff, or uv add --dev ruff)",
    "mypy": "install it in .venv (.venv/bin/pip install mypy, or uv add --dev mypy)",
    "perlcritic": "cpanm Perl::Critic",
    "perltidy": "cpanm Perl::Tidy",
    "eslint": "npm install --save-dev eslint",
    "prettier": "npm install --save-dev prettier",
    "tsc": "npm install --save-dev typescript",
    "clang-format": "install clang-format (LLVM: brew install clang-format, apt install clang-format)",
    "shellcheck": "brew install shellcheck, or apt install shellcheck",
    "gitleaks": "brew install gitleaks, or see https://github.com/gitleaks/gitleaks",
}
# dev-standards' own installed files: never decide the stack and are never linted here.
INSTALLED = (".claude/dev-standards/", ".cursor/dev-standards/", ".claude/skills/", "scripts/test/")
PATTERNS = {
    "python": r"\.py$", "perl": r"\.(pl|pm)$", "js": r"\.(js|jsx|ts|tsx|mjs|cjs)$",
    "cxx": r"\.(c|h|cc|cpp|cxx|hpp|hh)$", "shell": r"\.sh$",
    "prettier": r"\.(js|jsx|ts|tsx|mjs|cjs|json|css|scss|md|html|ya?ml)$",
}


def lint_exclude(root: Path) -> list[str]:
    """`lint_exclude:` from .dev-standards.yml, as a block list (`- path`) or a flow list (`[a, b]`)."""
    path = root / ".dev-standards.yml"
    if not path.is_file():
        return []
    lines = path.read_text("utf-8", errors="replace").splitlines()
    for index, line in enumerate(lines):
        match = re.match(r"^lint_exclude\s*:\s*(.*?)\s*(#.*)?$", line)
        if not match:
            continue
        raw = match.group(1)
        if raw.startswith("[") and raw.endswith("]"):
            return [item.strip().strip("'\"") for item in raw[1:-1].split(",") if item.strip()]
        if raw:
            raise ValueError(f"{path}: lint_exclude must be a list of paths or glob patterns (got {raw!r})")
        items = []
        for item in lines[index + 1:]:
            stripped = item.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if not stripped.startswith("- "):
                break
            items.append(stripped[2:].split(" #", 1)[0].strip().strip("'\""))
        return items
    return []


def excluded(name: str, patterns: list[str]) -> bool:
    for pattern in patterns:
        pattern = pattern.strip("/")
        if name == pattern or name.startswith(pattern + "/") or fnmatch.fnmatch(name, pattern) \
                or fnmatch.fnmatch(name.rsplit("/", 1)[-1], pattern):
            return True
    return False


def git(*args: str) -> str:
    proc = subprocess.run(["git", *args], capture_output=True, text=True)
    return proc.stdout if proc.returncode == 0 else ""


class Lint:
    def __init__(self, root: Path):
        self.root = root
        self.failures: list[str] = []
        listed = git("ls-files", "--cached", "--others", "--exclude-standard").splitlines()
        self.exclude = lint_exclude(root)
        self.files = [f for f in listed if (root / f).is_file() and not f.startswith(INSTALLED)
                      and not excluded(f, self.exclude)]

    def pick(self, kind: str, files: list[str] | None = None) -> list[str]:
        return [f for f in (self.files if files is None else files) if re.search(PATTERNS[kind], f)]

    def fail(self, message: str) -> None:
        self.failures.append(message)
        print(f"FAIL: {message}", file=sys.stderr)

    def tool(self, name: str) -> str | None:
        for candidate in (self.root / ".venv/bin" / name, self.root / "node_modules/.bin" / name):
            if os.access(candidate, os.X_OK):
                return str(candidate)
        if shutil.which(name):
            return name
        self.fail(f"{name} is not installed: {HINTS[name]}")
        return None

    def run(self, label: str, cmd: list[str], quiet: bool = False) -> bool:
        print(f"lint: {label}", flush=True)
        proc = subprocess.run(cmd, cwd=self.root, capture_output=quiet, text=True)
        if proc.returncode != 0:
            self.fail(label)
            return False
        return True

    def changed(self, all_files: bool) -> list[str]:
        if all_files:
            return self.files
        default = git("rev-parse", "--abbrev-ref", "origin/HEAD").strip() or "HEAD"
        base = git("merge-base", "HEAD", default).strip() or "HEAD"
        names = set(git("diff", "--name-only", base).splitlines()) | set(git("diff", "--name-only", "--cached").splitlines())
        names |= set(git("ls-files", "--others", "--exclude-standard").splitlines())
        return sorted(n for n in names if (self.root / n).is_file() and not n.startswith(INSTALLED)
                      and not excluded(n, self.exclude))

    # --- stacks --------------------------------------------------------------------------------------------
    def stacks(self) -> dict[str, list[str]]:
        found: dict[str, list[str]] = {}
        if (self.root / "pyproject.toml").is_file() or self.pick("python"):
            found["python"] = self.pick("python")
        if self.pick("perl"):
            found["perl"] = self.pick("perl")
        if (self.root / "package.json").is_file():
            found["js"] = self.pick("js")
        if self.pick("cxx"):
            found["cxx"] = self.pick("cxx")
        if self.pick("shell"):
            found["shell"] = self.pick("shell")
        return found

    def fix(self, stacks: dict[str, list[str]], all_files: bool) -> None:
        todo = self.changed(all_files)
        steps = [
            ("python", "ruff", lambda t, f: [[t, "check", "--fix", *f], [t, "format", *f]], self.pick("python", todo)),
            ("js", "prettier", lambda t, f: [[t, "--write", "--ignore-unknown", *f]], self.pick("prettier", todo)),
            ("js", "eslint", lambda t, f: [[t, "--fix", *f]], self.pick("js", todo)),
            ("perl", "perltidy", lambda t, f: [[t, "-b", "-bext=/", *f]], self.pick("perl", todo)),
            ("cxx", "clang-format", lambda t, f: [[t, "-i", *f]], self.pick("cxx", todo)),
        ]
        for stack, name, commands, files in steps:
            if stack in stacks and files:
                exe = self.tool(name)
                for cmd in commands(exe, files) if exe else []:
                    print(f"lint --fix: {' '.join(cmd[:2])} ({len(files)} files)", flush=True)
                    subprocess.run(cmd, cwd=self.root, capture_output=True, text=True)
        self.failures = []  # anything a fixer couldn't do is reported again by the checks

    def check(self, stacks: dict[str, list[str]]) -> None:
        if "python" in stacks:
            ruff = self.tool("ruff") if stacks["python"] else None
            if ruff:
                self.run("ruff check", [ruff, "check", *stacks["python"]])
                self.run("ruff format --check", [ruff, "format", "--check", *stacks["python"]])
            if stacks["python"]:
                mypy = self.tool("mypy")
                if mypy:
                    configured = any((self.root / n).is_file() for n in ("mypy.ini", ".mypy.ini")) or any(
                        marker in (self.root / n).read_text("utf-8", errors="replace")
                        for n, marker in (("pyproject.toml", "[tool.mypy]"), ("setup.cfg", "[mypy]"))
                        if (self.root / n).is_file())
                    flags = [] if configured else ["--strict"]
                    self.run(" ".join(["mypy", *flags]), [mypy, *flags, *stacks["python"]])
        if "perl" in stacks:
            critic = self.tool("perlcritic")
            if critic:
                profile = ["--profile", ".perlcriticrc"] if (self.root / ".perlcriticrc").is_file() else []
                self.run("perlcritic", [critic, *profile, *stacks["perl"]])
            tidy = self.tool("perltidy")
            if tidy:
                print("lint: perltidy", flush=True)
                untidy = [f for f in stacks["perl"] if subprocess.run(
                    [tidy, "-st", "-se", f], cwd=self.root, capture_output=True, text=True).stdout
                    != (self.root / f).read_text("utf-8", errors="replace")]
                if untidy:
                    self.fail(f"perltidy: not tidy: {' '.join(untidy)} (run scripts/test/lint.sh --fix)")
        if "js" in stacks:
            for name, args in (("eslint", stacks["js"]), ("prettier", ["--check", "--ignore-unknown", *self.pick("prettier")])):
                exe = self.tool(name) if args and args[-1] != "--ignore-unknown" else None
                if exe:
                    self.run(f"{name} {args[0] if name == 'prettier' else ''}".strip(), [exe, *args])
            if (self.root / "tsconfig.json").is_file():
                tsc = self.tool("tsc")
                if tsc:
                    self.run("tsc --noEmit", [tsc, "--noEmit"])
        if "cxx" in stacks:
            exe = self.tool("clang-format")
            if exe:
                self.run("clang-format", [exe, "--dry-run", "--Werror", *stacks["cxx"]])
        if "shell" in stacks:
            exe = self.tool("shellcheck")
            if exe:
                self.run("shellcheck", [exe, *stacks["shell"]])
        self.secrets()

    def secrets(self) -> None:
        """gitleaks in every repository: staged changes, and commits not yet pushed."""
        exe = self.tool("gitleaks")
        if not exe:
            return
        self.run("gitleaks (staged)", [exe, "git", "--pre-commit", "--staged", "--redact", "--no-banner", "."])
        if git("rev-parse", "--verify", "-q", "HEAD"):
            upstream = (git("rev-parse", "--abbrev-ref", "@{upstream}") or git("rev-parse", "--abbrev-ref", "origin/HEAD")).strip()
            scope = [f"--log-opts={upstream}..HEAD"] if upstream else []
            self.run("gitleaks (unpushed)", [exe, "git", "--redact", "--no-banner", *scope, "."])


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="lint.sh")
    parser.add_argument("--fix", action="store_true", help="format and autofix changed files first")
    parser.add_argument("--all", action="store_true", help="with --fix: every file, not just changed ones")
    args = parser.parse_args(argv)
    top = git("rev-parse", "--show-toplevel").strip()
    if not top:
        print("lint.sh: not in a git repository", file=sys.stderr)
        return 2
    root = Path(top)
    os.chdir(root)
    try:
        lint = Lint(root)
    except ValueError as exc:
        print(f"lint.sh: {exc}", file=sys.stderr)
        return 2
    stacks = lint.stacks()
    if not stacks:
        print("lint.sh is not configured for this project", file=sys.stderr)
        return 1
    if args.fix:
        lint.fix(stacks, args.all)
    lint.check(stacks)
    if lint.failures:
        print("lint.sh failed:\n" + "".join(f"  - {f}\n" for f in lint.failures), file=sys.stderr, end="")
        return 1
    print("lint.sh: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
