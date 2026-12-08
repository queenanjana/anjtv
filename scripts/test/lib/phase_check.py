#!/usr/bin/env python3
"""Phase-end checks behind scripts/test/phase-check.sh (installed by dev-standards).

  phase_check.py [--phase SPEC-NNN-PHASE-NN]

- Dependency audit for each detected stack: Python `pip-audit` (from .venv/), JS/TS `npm audit` (or the yarn or
  pnpm equivalent). Findings fail unless listed in `audit_ignore` in .dev-standards.yml, each with an id and a
  reason (only the user sets it).
- Lockfiles: each stack's lockfile is committed and matches its manifest (uv, Poetry, npm, Yarn, pnpm).
  `lockfiles: none` in .dev-standards.yml (a library's recorded decision, set by the user) skips this check.
- With --phase: CHANGELOG.md at the repository root has an entry naming that phase ID.
A missing tool fails the run; nothing is skipped silently.
Re-installs update this file unless it holds a line reading exactly "# dev-standards: custom".
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HINTS = {
    "pip-audit": "install it in .venv (.venv/bin/pip install pip-audit, or uv add --dev pip-audit)",
    "npm": "install Node.js and npm", "yarn": "corepack enable", "pnpm": "corepack enable",
    "uv": "https://docs.astral.sh/uv/", "poetry": "https://python-poetry.org/docs/",
}


def settings(root: Path) -> dict[str, object]:
    """Top-level scalars and `audit_ignore` (a list of `- id: X` / `reason: Y` items) from .dev-standards.yml."""
    path, data, key = root / ".dev-standards.yml", {}, None
    if not path.is_file():
        return data
    for line in path.read_text("utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        top = re.match(r"^([A-Za-z_]\w*)\s*:\s*(.*?)\s*$", line)
        item = re.match(r"^\s+-\s+(\w+)\s*:\s*(.*?)\s*$", line)
        more = re.match(r"^\s+(\w+)\s*:\s*(.*?)\s*$", line)
        if top:
            key = top.group(1)
            data[key] = top.group(2).strip("'\"") or []
        elif item and isinstance(data.get(key), list):
            data[key].append({item.group(1): item.group(2).strip("'\"")})
        elif more and isinstance(data.get(key), list) and data[key]:
            data[key][-1][more.group(1)] = more.group(2).strip("'\"")
    return data


class PhaseCheck:
    def __init__(self, root: Path):
        self.root, self.failures = root, []
        self.config = settings(root)

    def fail(self, message: str) -> None:
        self.failures.append(message)
        print(f"FAIL: {message}", file=sys.stderr)

    def tool(self, name: str) -> str | None:
        local = self.root / ".venv/bin" / name
        if os.access(local, os.X_OK):
            return str(local)
        if shutil.which(name):
            return name
        self.fail(f"{name} is not installed: {HINTS.get(name, 'install it')}")
        return None

    def run(self, cmd: list[str]) -> subprocess.CompletedProcess:
        print(f"phase-check: {' '.join(cmd)}", flush=True)
        return subprocess.run(cmd, cwd=self.root, capture_output=True, text=True)

    def exists(self, name: str) -> bool:
        return (self.root / name).is_file()

    def tracked(self, name: str) -> bool:
        return subprocess.run(["git", "ls-files", "--error-unmatch", name], cwd=self.root,
                              capture_output=True).returncode == 0

    def ignored_ids(self) -> set[str]:
        entries = self.config.get("audit_ignore") or []
        ids = set()
        for entry in entries if isinstance(entries, list) else []:
            if not entry.get("id") or not entry.get("reason"):
                self.fail(f"audit_ignore entries need an id and a reason: {entry}")
            elif entry.get("id"):
                ids.add(entry["id"])
        return ids

    # --- audit ---------------------------------------------------------------------------------------------
    def audit_python(self, ignore: set[str]) -> None:
        exe = self.tool("pip-audit")
        if not exe:
            return
        proc = self.run([exe, "--format", "json", "--progress-spinner", "off"])
        try:
            deps = json.loads(proc.stdout or "{}").get("dependencies", [])
        except ValueError:
            self.fail(f"pip-audit failed: {(proc.stderr or proc.stdout).strip()[:300]}")
            return
        for dep in deps:
            for vuln in dep.get("vulns", []):
                ids = {vuln.get("id", ""), *vuln.get("aliases", [])}
                if not ids & ignore:
                    self.fail(f"pip-audit: {dep['name']} {dep.get('version', '')}: {vuln.get('id')}")

    def audit_js(self, ignore: set[str]) -> None:
        if self.exists("package-lock.json"):
            exe = self.tool("npm")
            if not exe:
                return
            proc = self.run([exe, "audit", "--json"])
            try:
                vulnerabilities = json.loads(proc.stdout or "{}").get("vulnerabilities", {})
            except ValueError:
                self.fail(f"npm audit failed: {(proc.stderr or proc.stdout).strip()[:300]}")
                return
            for name, info in vulnerabilities.items():
                for via in info.get("via", []):
                    if isinstance(via, dict):
                        ids = {str(via.get("source", "")), via.get("url", "").rsplit("/", 1)[-1]}
                        if not ids & ignore:
                            self.fail(f"npm audit: {name}: {via.get('url') or via.get('source')} {via.get('title', '')}")
            return
        for lock, manager in (("yarn.lock", "yarn"), ("pnpm-lock.yaml", "pnpm")):
            if self.exists(lock):
                exe = self.tool(manager)
                if exe and self.run([exe, "audit"]).returncode != 0:
                    self.fail(f"{manager} audit reported vulnerabilities (audit_ignore applies to npm and pip-audit only)")
                return

    # --- lockfiles -----------------------------------------------------------------------------------------
    def lock(self, name: str, command: list[str], tool: str) -> None:
        if not self.tracked(name):
            self.fail(f"{name} exists but isn't committed: commit it")
        exe = self.tool(tool)
        if exe:
            proc = self.run([exe, *command])
            if proc.returncode != 0:
                self.fail(f"{name} is out of date with its manifest: {(proc.stderr or proc.stdout).strip()[:300]}")

    def lockfiles_python(self) -> None:
        pyproject = (self.root / "pyproject.toml").read_text("utf-8") if self.exists("pyproject.toml") else ""
        if self.exists("uv.lock"):
            self.lock("uv.lock", ["lock", "--check"], "uv")
        elif self.exists("poetry.lock"):
            self.lock("poetry.lock", ["check", "--lock"], "poetry")
        elif "[tool.poetry" in pyproject:
            self.fail("no poetry.lock: run `poetry lock` and commit it")
        elif re.search(r"(?m)^dependencies\s*=\s*\[\s*[^\]\s]", pyproject):
            self.fail("no uv.lock (or poetry.lock): run `uv lock` and commit it")

    def lockfiles_js(self) -> None:
        if self.exists("package-lock.json"):
            self.lock("package-lock.json", ["ci", "--dry-run", "--ignore-scripts"], "npm")
        elif self.exists("pnpm-lock.yaml"):
            self.lock("pnpm-lock.yaml", ["install", "--frozen-lockfile", "--lockfile-only", "--ignore-scripts"], "pnpm")
        elif self.exists("yarn.lock"):
            berry = self.exists(".yarnrc.yml")
            args = ["install", "--immutable", "--mode=skip-build"] if berry else ["install", "--frozen-lockfile", "--ignore-scripts"]
            self.lock("yarn.lock", args, "yarn")
        else:
            self.fail("no lockfile for package.json: run `npm install` and commit package-lock.json")

    def changelog(self, phase: str) -> None:
        path = self.root / "CHANGELOG.md"
        if not path.is_file():
            self.fail("CHANGELOG.md is missing at the repository root")
        elif phase not in path.read_text("utf-8"):
            self.fail(f"CHANGELOG.md has no entry naming {phase}")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="phase-check.sh")
    parser.add_argument("--phase", help="phase ID that CHANGELOG.md must name, e.g. SPEC-001-PHASE-02")
    args = parser.parse_args(argv)
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip()
    if not top:
        print("phase-check.sh: not in a git repository", file=sys.stderr)
        return 2
    check = PhaseCheck(Path(top))
    python = any(check.exists(n) for n in ("pyproject.toml", "requirements.txt", "setup.py"))
    js = check.exists("package.json")
    ignore = check.ignored_ids()
    if python:
        check.audit_python(ignore)
    if js:
        check.audit_js(ignore)
    if check.config.get("lockfiles") != "none":
        if python:
            check.lockfiles_python()
        if js:
            check.lockfiles_js()
    if args.phase:
        check.changelog(args.phase)
    if check.failures:
        print("phase-check.sh failed:\n" + "".join(f"  - {f}\n" for f in check.failures), file=sys.stderr, end="")
        return 1
    print("phase-check.sh: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
