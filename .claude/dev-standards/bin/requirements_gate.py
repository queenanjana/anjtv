#!/usr/bin/env python3
"""Claude Code Stop hook: requirements & spec gate.

Blocks Claude from finishing (exit 2, reason on stderr) when, on the current branch
(committed since the default branch, plus uncommitted and untracked files):
  1. Implementation files changed while a spec on the branch lacks valid approval.
  2. Behaviour-affecting files or specs changed but the requirements file did not.
  3. Tests break the traceability rules: an existing acceptance (regression) test is modified,
     moved, or deleted without an authorizing spec, or a changed test file names no REQ.
  4. A spec changes/retires REQs that its Regression Impact section does not cover.
  5. The repository's .gitignore lacks the required entries (`required_gitignore` in the config),
     a rule re-includes them, or files matching them are tracked. As a hook it first adds
     missing entries to the root .gitignore itself; --check only reports.

Each check blocks at most a few times per unchanged set of changes, so Claude can never loop.

Usage:
  As a Claude Code Stop hook: reads the hook JSON (with "cwd") on stdin.
  Manually / other tools:     requirements_gate.py --check [path]   (reports every problem, no block limits)
  Add required .gitignore entries: requirements_gate.py --fix-gitignore [path]

Rules:  the requirements-specs and testing rules installed by dev-standards (scripts/sync.py)
Config: ~/.claude/requirements-gate.json, overridden per key by <repo>/.claude/requirements-gate.json
        or <repo>/.cursor/requirements-gate.json
Source: https://github.com/queenanjana/dev-standards
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gitignore_guard  # noqa: E402  (installed next to this script)

CLAUDE_DIR = Path.home() / ".claude"
STATE_DIR = CLAUDE_DIR / "state" / "requirements-gate"
BLOCK_LIMITS = {"spec": 2, "tests": 2, "impact": 2, "requirements": 1, "gitignore": 2}  # max blocks per unchanged set of changes
APPROVED_STATUSES = {"approved", "implemented"}
CLOSED_STATUSES = {"rejected", "superseded"}
BASE_CANDIDATES = ("origin/main", "origin/master", "main", "master")
FIELD_RE = re.compile(
    r"^[ \t]*[-*]?[ \t]*\**(status|approved by|pr|requirements)\**[ \t]*:\**[ \t]*(.*?)[ \t]*$", re.I | re.M
)
APPROVER_RE = re.compile(r"([^\s(]+)\s*\((chat|github)", re.I)
REQ_RE = re.compile(r"\bREQ[-_]?0*(\d+)", re.I)  # REQ-031, REQ_031, REQ031
SPEC_ID_RE = re.compile(r"SPEC[-_]?0*(\d+)", re.I)
TEST_FILE_RE = re.compile(r"(^|/)(test_[^/]+\.py|[^/]+_test\.[^/]+|[^/]+\.(test|spec)\.[^/]+|[^/]+\.t)$")
MAX_LISTED = 10
CONFIG_PATHS = (  # later files override earlier ones, key by key
    CLAUDE_DIR / "requirements-gate.json",                      # user-level (claude-user install)
    Path(".claude/dev-standards/requirements-gate.json"),       # project defaults (claude-project install)
    Path(".cursor/dev-standards/requirements-gate.json"),       # project defaults (cursor-project install)
    Path(".claude/requirements-gate.json"),                     # hand-written project overrides
    Path(".cursor/requirements-gate.json"),
)
PROJECT_COPY = Path(".claude/dev-standards/bin/requirements_gate.py")  # installed by claude-project
IMPACT_CMD = f"python3 {Path(__file__).resolve().with_name('req_impact.py')}"
RULES_HINT = "See the dev-standards '{}' rule."

DEFAULTS = {
    "enabled": True,
    "requirements_file": "docs/REQUIREMENTS.md",
    "specs_dir": "docs/specs",
    "tests": {"acceptance_dir": "tests/acceptance", "unit_dir": "tests/unit", "retired_dir": "tests/retired"},
    "approvers": {"chat": [], "github": []},
    "non_behaviour_globs": [],
    "required_gitignore": [],
}


def run(cmd: list[str], cwd: Path) -> str | None:
    try:
        result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def git(root: Path, *args: str) -> str | None:
    return run(["git", *args], root)


def load_config(root: Path) -> dict:
    config = dict(DEFAULTS)
    for path in (CONFIG_PATHS[0], *(root / rel for rel in CONFIG_PATHS[1:])):
        if path.is_file():
            config.update(json.loads(path.read_text(encoding="utf-8")))
    return config


def find_base(root: Path) -> str | None:
    """Merge-base of HEAD with the default branch; None if there is no usable commit."""
    if git(root, "rev-parse", "--verify", "-q", "HEAD") is None:
        return None
    default = git(root, "symbolic-ref", "--short", "-q", "refs/remotes/origin/HEAD")
    for ref in ([default] if default else []) + list(BASE_CANDIDATES):
        base = git(root, "merge-base", ref, "HEAD")
        if base:
            return base
    return "HEAD"


def changed_files(root: Path, base: str | None) -> list[str]:
    tracked = git(root, "diff", "--name-only", base) if base else git(root, "diff", "--name-only", "--cached")
    untracked = git(root, "ls-files", "--others", "--exclude-standard")
    names = (tracked or "").splitlines() + (untracked or "").splitlines()
    return sorted({n for n in names if n})


def matches(path: str, patterns: list[str]) -> bool:
    return any(
        fnmatch.fnmatch(path, p) or (p.startswith("**/") and fnmatch.fnmatch(path, p[3:])) for p in patterns
    )


def fingerprint(root: Path, base: str | None, files: list[str]) -> str:
    digest = hashlib.sha256((base or "").encode())
    digest.update((git(root, "diff", base or "--cached") or "").encode())
    for name in files:
        path = root / name
        digest.update(name.encode())
        if path.is_file():
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def spec_fields(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    fields: dict[str, str] = {}
    for key, value in FIELD_RE.findall(text):
        fields.setdefault(key.lower(), re.sub(r"<!--.*?-->", "", value).strip())
    return fields


def github_approved(root: Path, pr: str, login: str) -> str | None:
    """Return None if `login`'s latest review on PR is APPROVED, else the problem."""
    out = run(["gh", "pr", "view", pr, "--json", "reviews"], root)
    if out is None:
        return f"could not verify PR #{pr} with gh (install and authenticate the GitHub CLI)"
    latest = {}
    for review in json.loads(out).get("reviews", []):
        author = ((review.get("author") or {}).get("login") or "").lower()
        if review.get("state") in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            latest[author] = review["state"]
    if latest.get(login.lower()) != "APPROVED":
        return f"PR #{pr} has no current APPROVED review from {login}"
    return None


def approval_problem(fields: dict[str, str], config: dict, root: Path) -> str | None:
    match = APPROVER_RE.match(fields.get("approved by", ""))
    if not match:
        return "no valid 'Approved by: <who> (chat|GitHub PR #N)' entry"
    who, channel = match.group(1), match.group(2).lower()
    allowed = [a.lower() for a in config.get("approvers", {}).get(channel, [])]
    if who.lower() not in allowed:
        return f"{who} is not a listed {channel} approver"
    if channel == "chat":
        session = (git(root, "config", "user.email") or "").lower()
        if session != who.lower():
            return f"session git user.email ({session or 'unset'}) is not the approver {who}"
        return None
    pr = re.search(r"\d+", fields.get("pr", "") + " " + fields.get("approved by", ""))
    if not pr:
        return "no PR number recorded for the GitHub approval"
    return github_approved(root, pr.group(0), who)


def unapproved_specs(root: Path, specs: list[str], config: dict) -> list[str]:
    problems = []
    for spec in specs:
        fields = spec_fields(root / spec)
        status = fields.get("status", "").lower()
        if status in CLOSED_STATUSES:
            continue
        if status not in APPROVED_STATUSES:
            problems.append(f"{spec}: status is '{status or 'missing'}'")
            continue
        problem = approval_problem(fields, config, root)
        if problem:
            problems.append(f"{spec}: {problem}")
    return problems


def req_numbers(text: str) -> set[int]:
    return {int(n) for n in REQ_RE.findall(text)}


def changed_reqs(fields: dict[str, str]) -> set[int]:
    """REQ numbers a spec lists under `changes` or `retires`."""
    reqs: set[int] = set()
    for part in re.split(r"[·;|]", fields.get("requirements", "")):
        if re.match(r"\s*(changes|retires)\b", part, re.I):
            reqs |= req_numbers(part)
    return reqs


def authorized_reqs(root: Path, specs: list[str]) -> dict[int, set[int]]:
    """REQ number -> spec numbers on this branch that list it under `changes` or `retires`."""
    authorized: dict[int, set[int]] = {}
    for spec in specs:
        fields = spec_fields(root / spec)
        spec_id = SPEC_ID_RE.search(Path(spec).name)
        if not spec_id or fields.get("status", "").lower() in CLOSED_STATUSES:
            continue
        for req in changed_reqs(fields):
            authorized.setdefault(req, set()).add(int(spec_id.group(1)))
    return authorized


def impact_problems(root: Path, specs: list[str]) -> list[str]:
    """Specs that change/retire REQs must cover each of them in their Regression Impact section."""
    problems = []
    for spec in specs:
        fields = spec_fields(root / spec)
        if fields.get("status", "").lower() in CLOSED_STATUSES:
            continue
        reqs = changed_reqs(fields)
        if not reqs:
            continue
        text = re.sub(r"<!--.*?-->", "", (root / spec).read_text(encoding="utf-8", errors="replace"), flags=re.S)
        section = re.search(r"^##\s+Regression Impact\b(.*?)(?=^##\s|\Z)", text, re.M | re.S | re.I)
        covered = req_numbers(section.group(1)) if section else set()
        missing = sorted(reqs - covered)
        if missing:
            listed = ", ".join(f"REQ-{n:03d}" for n in missing)
            problems.append(f"{spec}: Regression Impact does not cover {listed}")
    return problems


def impact_message(problems: list[str]) -> str:
    return (
        "Impact gate: specs change or retire requirements without a completed Regression Impact section:\n"
        f"{bullet_list(problems)}\n"
        f"Run `{IMPACT_CMD} --spec <spec file>` from the repo root, review the Tier 2 "
        "candidates, and fill in the table (every changed/retired REQ needs a row, even 'no acceptance tests').\n"
        + RULES_HINT.format("requirements-specs")
    )


def test_dirs(config: dict) -> tuple[str, str, list[str]]:
    dirs = {**DEFAULTS["tests"], **config.get("tests", {})}
    acceptance, retired = dirs["acceptance_dir"].rstrip("/") + "/", dirs["retired_dir"].rstrip("/") + "/"
    return acceptance, retired, [d.rstrip("/") + "/" for d in dirs.values()]


def regression_problem(root: Path, base: str, old: str, new: str, authorized: dict[int, set[int]]) -> str | None:
    """Check that a modified/moved existing acceptance test is authorized by a spec on this branch."""
    reqs = req_numbers(git(root, "show", f"{base}:{old}") or "")
    if not reqs:
        return f"{old}: existing acceptance test references no REQ, so no spec can authorize changing it"
    missing = sorted(reqs - authorized.keys())
    if missing:
        listed = ", ".join(f"REQ-{n:03d}" for n in missing)
        return f"{old}: covers {listed}, which no spec on this branch lists under changes/retires"
    spec_nums = set().union(*(authorized[r] for r in reqs))
    text = (root / new).read_text(encoding="utf-8", errors="replace") if (root / new).is_file() else ""
    if not {int(n) for n in SPEC_ID_RE.findall(text)} & spec_nums:
        names = ", ".join(f"SPEC-{n:03d}" for n in sorted(spec_nums))
        return f"{new}: add a 'Change history' entry naming {names}"
    return None


def test_problems(root: Path, base: str | None, specs: list[str], config: dict) -> list[str]:
    acceptance, retired, all_dirs = test_dirs(config)
    in_tests = lambda p: any(p.startswith(d) for d in all_dirs) and TEST_FILE_RE.search(p)
    authorized = authorized_reqs(root, specs)
    problems: list[str] = []
    changed: list[str] = []
    status = git(root, "diff", "--name-status", "-M", base) if base else None
    for line in (status or "").splitlines():
        parts = line.split("\t")
        code, old, new = parts[0], parts[1], parts[-1]
        if code != "D":
            changed.append(new)
        if not (old.startswith(acceptance) and in_tests(old)):
            continue
        if code == "D":
            retired_path = retired + old[len(acceptance):]
            if (root / retired_path).is_file():  # retired with edits, so git no longer sees a rename
                problem = regression_problem(root, base, old, retired_path, authorized)
                if problem:
                    problems.append(problem)
            else:
                problems.append(f"{old}: deleted; move it to {retired} with a change history instead")
        elif code == "R100" and new.startswith(acceptance):
            continue  # pure move within the suite
        elif code != "A":
            problem = regression_problem(root, base, old, new, authorized)
            if problem:
                problems.append(problem)
    changed += (git(root, "ls-files", "--others", "--exclude-standard") or "").splitlines()
    for path in sorted(set(changed)):
        file = root / path
        if in_tests(path) and file.is_file() and not req_numbers(file.read_text(encoding="utf-8", errors="replace")):
            problems.append(f"{path}: references no REQ-NNN")
    return problems


def tests_message(problems: list[str]) -> str:
    return (
        "Test gate: these test changes break the traceability rules:\n"
        f"{bullet_list(problems)}\n"
        "Never change or delete a regression test just to make it pass. If an approved spec changes the "
        "requirement, list the REQ under 'changes'/'retires' in that spec, fill in Regression Impact, and add a "
        "change history to the test (or move it to the retired folder). Otherwise fix the code.\n"
        + RULES_HINT.format("testing")
    )


def bullet_list(items: list[str]) -> str:
    lines = [f"  - {item}" for item in items[:MAX_LISTED]]
    if len(items) > MAX_LISTED:
        lines.append(f"  - (+{len(items) - MAX_LISTED} more)")
    return "\n".join(lines)


def spec_message(problems: list[str], config: dict) -> str:
    return (
        "Spec gate: implementation files changed while these specs lack valid approval:\n"
        f"{bullet_list(problems)}\n"
        "Do not implement before approval. Move implementation changes off this branch "
        "(e.g. `git stash`), make sure the spec PR is open, then stop and ask the user for approval.\n"
        f"Valid approvers: {json.dumps(config.get('approvers', {}))}. "
        + RULES_HINT.format("requirements-specs")
    )


def requirements_message(changed: list[str], req_file: str) -> str:
    return (
        f"Requirements gate: these changes may affect behaviour, but {req_file} was not updated:\n"
        f"{bullet_list(changed)}\n"
        "Before finishing, do one of:\n"
        f"  - Update {req_file} (requirement + changelog line), or follow the spec workflow if a spec is needed.\n"
        "  - If behaviour did not change, state 'No requirement change: <reason>' in your summary.\n"
        + RULES_HINT.format("requirements-specs")
    )


def gitignore_message(problems: list[str], added: list[str] | None = None) -> str:
    if added and not problems:
        return (
            f"Gitignore gate: added the required entries {', '.join(added)} to the root .gitignore. "
            "Keep them, include .gitignore in your changes, and mention it in your summary.\n"
            + RULES_HINT.format("core")
        )
    note = f"Added {', '.join(added)} to the root .gitignore, but problems remain:\n" if added else ""
    return (
        "Gitignore gate: the required .gitignore entries are not in force:\n"
        + note
        + f"{bullet_list(problems)}\n"
        f"Run `python3 {Path(__file__).resolve()} --fix-gitignore` to add missing entries to the root .gitignore. "
        "Remove any rule that re-includes them, and untrack matching files with `git rm --cached <path>` "
        "(the local copy stays); tell the user what you untracked. Never remove the required entries.\n"
        + RULES_HINT.format("core")
    )


def fix_gitignore(argv: list[str]) -> int:
    top = git(Path(argv[0] if argv else ".").resolve(), "rev-parse", "--show-toplevel")
    if not top:
        print("requirements_gate: not a git repository", file=sys.stderr)
        return 2
    root = Path(top)
    patterns = load_config(root).get("required_gitignore", [])
    added = gitignore_guard.fix(root, patterns)
    print(f"Added to .gitignore: {', '.join(added)}" if added else ".gitignore already has the required entries.")
    remaining = gitignore_guard.problems(root, patterns)
    if remaining:
        print(gitignore_message(remaining), file=sys.stderr)
        return 2
    return 0


def allowed_kinds(root: Path, fp: str, kinds: list[str]) -> list[str]:
    """Record a block for each kind still under its limit for this fingerprint."""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    state_path = STATE_DIR / (hashlib.sha1(str(root).encode()).hexdigest() + ".json")
    state = json.loads(state_path.read_text()) if state_path.is_file() else {}
    counts = state.get("counts", {}) if state.get("fingerprint") == fp else {}
    allowed = [k for k in kinds if counts.get(k, 0) < BLOCK_LIMITS[k]]
    for kind in allowed:
        counts[kind] = counts.get(kind, 0) + 1
    state_path.write_text(json.dumps({"fingerprint": fp, "counts": counts}))
    return allowed


def read_payload(argv: list[str]) -> tuple[dict, bool]:
    """Return (hook payload, manual check mode)."""
    if argv[:1] == ["--check"]:
        return {"cwd": argv[1] if len(argv) > 1 else "."}, True
    if sys.stdin is None or sys.stdin.isatty():
        return {}, False
    try:
        return json.load(sys.stdin), False
    except (ValueError, OSError):
        return {}, False


def defers_to_project_copy(root: Path) -> bool:
    """A user-level hook stays quiet when the project ships its own copy, so Claude isn't blocked twice."""
    project_copy = root / PROJECT_COPY
    return project_copy.is_file() and project_copy.resolve() != Path(__file__).resolve()


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["--fix-gitignore"]:
        return fix_gitignore(args[1:])
    payload, manual = read_payload(args)
    top = git(Path(payload.get("cwd") or ".").resolve(), "rev-parse", "--show-toplevel")
    if not top:
        return 0
    root = Path(top)
    if not manual and defers_to_project_copy(root):
        return 0
    config = load_config(root)
    if not config.get("enabled", True):
        return 0

    base = find_base(root)
    files = changed_files(root, base)
    req_file = config["requirements_file"]
    specs_dir = config["specs_dir"].rstrip("/") + "/"
    excluded = config.get("non_behaviour_globs", []) + [req_file, specs_dir + "**"]
    behaviour = [f for f in files if not matches(f, excluded)]
    specs = [f for f in files if f.startswith(specs_dir) and f.endswith(".md") and (root / f).is_file()]

    messages: dict[str, str] = {}
    if behaviour and specs:
        problems = unapproved_specs(root, specs, config)
        if problems:
            messages["spec"] = spec_message(problems, config)
    problems = test_problems(root, base, specs, config)
    if problems:
        messages["tests"] = tests_message(problems)
    problems = impact_problems(root, specs)
    if problems:
        messages["impact"] = impact_message(problems)
    if (behaviour or specs) and req_file not in files:
        messages["requirements"] = requirements_message(behaviour or specs, req_file)
    required = config.get("required_gitignore", [])
    added = [] if manual else gitignore_guard.fix(root, required)  # the hook repairs what it safely can
    problems = gitignore_guard.problems(root, required)
    if added or problems:
        messages["gitignore"] = gitignore_message(problems, added)
    if not messages:
        return 0

    if manual:
        kinds = list(messages)
    else:
        kinds = allowed_kinds(root, fingerprint(root, base, files), list(messages))
    if not kinds:
        return 0
    print("\n\n".join(messages[k] for k in kinds), file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # never break the session because of a hook bug
        print(f"requirements_gate: internal error, not blocking: {error}", file=sys.stderr)
        sys.exit(1)
