#!/usr/bin/env python3
"""Claude Code Stop hook: requirements & spec gate.

Blocks Claude from finishing (exit 2, reason on stderr) when, on the current branch
(committed since the default branch, plus uncommitted and untracked files):
  1. Implementation files changed while a spec in play lacks valid approval, or an Approved spec
     lacks an approved implementation plan (docs/plans/SPEC-NNN-plan.md) or a verified plan skip.
     Specs in play: specs changed on the branch, the spec named in the branch name (spec-NNN/...),
     and specs named at the start of commit subjects (SPEC-NNN: ...).
  2. Behaviour-affecting files or specs changed but the requirements file did not (not needed when
     every spec in play is Approved with an approved plan: the spec PR changed the requirements).
  3. Tests break the traceability rules: an existing acceptance (regression) test is modified,
     moved, or deleted without an authorizing spec, or a changed test file names no REQ.
  4. A spec changes/retires REQs that its Regression Impact section does not cover.
  5. `.dev-standards.yml` is invalid (unknown workflow; `auto_merge` without `workflow: local`), or, in CI
     on a repository with `auto_merge` on (on the base or the PR branch), the PR changes `.dev-standards.yml`,
     the gate config or the gate workflow without an APPROVED review from a listed GitHub approver.
  6. The repository's .gitignore lacks the required entries (`required_gitignore` in the config),
     a rule re-includes them, or files matching them are tracked. As a hook it first adds
     missing entries to the root .gitignore itself; --check only reports.

Each check blocks at most a few times per unchanged set of changes, so Claude can never loop.

Usage:
  As a Claude Code Stop hook: reads the hook JSON (with "cwd") on stdin.
  Manually / other tools:     requirements_gate.py --check [path]   (reports every problem, no block limits)
  GitHub Actions:             requirements_gate.py --ci [path]      (as --check; base and branch from
                              GITHUB_BASE_REF / GITHUB_HEAD_REF; chat approvals from listed approvers count)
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
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dev_standards_config  # noqa: E402  (installed next to this script)
import gitignore_guard  # noqa: E402

CLAUDE_DIR = Path.home() / ".claude"
STATE_DIR = CLAUDE_DIR / "state" / "requirements-gate"
BLOCK_LIMITS = {"spec": 2, "plan": 2, "tests": 2, "impact": 2, "requirements": 1, "gitignore": 2, "settings": 2}  # max blocks per unchanged set of changes
APPROVED_STATUSES = {"approved", "implemented"}
CLOSED_STATUSES = {"rejected", "superseded"}
BASE_CANDIDATES = ("origin/main", "origin/master", "main", "master")
FIELD_RE = re.compile(
    r"^[ \t]*[-*]?[ \t]*\**(status|approved by|pr|requirements|plan)\**[ \t]*:\**[ \t]*(.*?)[ \t]*$", re.I | re.M
)
APPROVER_RE = re.compile(r"([^\s(]+)\s*\((chat|github)", re.I)
SKIP_RE = re.compile(r"skipped\s+by\s+([^\s(]+)\s*\((chat|github)[^)]*?(\d*)\s*\)", re.I)
BRANCH_SPEC_RE = re.compile(r"(?:^|/)spec[-_]?0*(\d+)(?![0-9])", re.I)  # spec-003/phase-01-x, spec/SPEC-003-x
SUBJECT_SPEC_RE = re.compile(r"^\s*SPEC[-_]?0*(\d+)(?![0-9])", re.I)  # SPEC-003: ..., SPEC-003-UC-001-T01: ...
REQ_RE = re.compile(r"\bREQ[-_]?0*(\d+)", re.I)  # REQ-031, REQ_031, REQ031
SPEC_ID_RE = re.compile(r"SPEC[-_]?0*(\d+)", re.I)
PENDING_RE = re.compile(r"mark\.pending\b|@pending\b|SPEC[-_]?\d+ not implemented", re.I)  # REQ-026
TEST_FILE_RE = re.compile(r"(^|/)(test_[^/]+\.py|[^/]+_test\.[^/]+|[^/]+\.(test|spec)\.[^/]+|[^/]+\.t)$")
MAX_LISTED = 10
CONFIG_PATHS = (  # later files override earlier ones, key by key
    CLAUDE_DIR / "requirements-gate.json",                      # user-level (claude-user install)
    Path(".claude/dev-standards/requirements-gate.json"),       # project defaults (claude-project install)
    Path(".cursor/dev-standards/requirements-gate.json"),       # project defaults (cursor-project install)
    Path(".claude/requirements-gate.json"),                     # hand-written project overrides
    Path(".cursor/requirements-gate.json"),
)
# Files that decide what the gate and the agent may do: a PR changing them needs a human approval (REQ-044).
PROTECTED = (dev_standards_config.FILE, ".claude/requirements-gate.json", ".cursor/requirements-gate.json",
             ".claude/dev-standards/requirements-gate.json", ".cursor/dev-standards/requirements-gate.json",
             ".github/workflows/dev-standards-gate.yml")
PROJECT_COPY = Path(".claude/dev-standards/bin/requirements_gate.py")  # installed by claude-project
IMPACT_CMD = f"python3 {Path(__file__).resolve().with_name('req_impact.py')}"
RULES_HINT = "See the dev-standards '{}' rule."

DEFAULTS = {
    "enabled": True,
    "requirements_file": "docs/REQUIREMENTS.md",
    "specs_dir": "docs/specs",
    "plans_dir": "docs/plans",
    "tests": {"acceptance_dir": "tests/acceptance", "unit_dir": "tests/unit", "retired_dir": "tests/retired"},
    "approvers": {"chat": [], "github": []},
    "plan_skip_approvers": {"chat": [], "github": []},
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


def find_base(root: Path, ci: bool = False) -> str | None:
    """Merge-base of HEAD with the default branch (the PR's base branch in CI); None if there is no usable commit."""
    if git(root, "rev-parse", "--verify", "-q", "HEAD") is None:
        return None
    default = git(root, "symbolic-ref", "--short", "-q", "refs/remotes/origin/HEAD")
    preferred = [default] if default else []
    if ci and os.environ.get("GITHUB_BASE_REF"):
        preferred = [f"origin/{os.environ['GITHUB_BASE_REF']}", os.environ["GITHUB_BASE_REF"]]
    for ref in preferred + list(BASE_CANDIDATES):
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


def approval_problem(fields: dict[str, str], config: dict, root: Path, ci: bool = False) -> str | None:
    match = APPROVER_RE.match(fields.get("approved by", ""))
    if not match:
        return "no valid 'Approved by: <who> (chat|GitHub PR #N)' entry"
    who, channel = match.group(1), match.group(2).lower()
    allowed = [a.lower() for a in config.get("approvers", {}).get(channel, [])]
    if who.lower() not in allowed:
        return f"{who} is not a listed {channel} approver"
    if channel == "chat":
        if ci:  # CI has no chat session: a listed chat approver is enough
            return None
        session = (git(root, "config", "user.email") or "").lower()
        if session != who.lower():
            return f"session git user.email ({session or 'unset'}) is not the approver {who}"
        return None
    pr = re.search(r"\d+", fields.get("pr", "") + " " + fields.get("approved by", ""))
    if not pr:
        return "no PR number recorded for the GitHub approval"
    return github_approved(root, pr.group(0), who)


def branch_name(root: Path, ci: bool) -> str:
    if ci and os.environ.get("GITHUB_HEAD_REF"):
        return os.environ["GITHUB_HEAD_REF"]
    name = git(root, "rev-parse", "--abbrev-ref", "HEAD") or ""
    return "" if name == "HEAD" else name


def specs_in_play(root: Path, base: str | None, changed_specs: list[str], specs_dir: str,
                  ci: bool) -> tuple[list[str], list[str]]:
    """Specs this branch implements: changed specs, the spec in the branch name, and specs that
    commit subjects start with. Returns (spec paths, problems for numbers with no spec file)."""
    numbers = {int(n) for n in BRANCH_SPEC_RE.findall(branch_name(root, ci))}
    if base:
        for subject in (git(root, "log", "--format=%s", f"{base}..HEAD") or "").splitlines():
            match = SUBJECT_SPEC_RE.match(subject)
            if match:
                numbers.add(int(match.group(1)))
    found = {p: SPEC_ID_RE.search(Path(p).name) for p in changed_specs}
    in_play = list(changed_specs)
    have = {int(m.group(1)) for m in found.values() if m}
    folder = root / specs_dir
    files = sorted(folder.glob("*.md")) if folder.is_dir() else []
    problems = []
    for number in sorted(numbers - have):
        matches = [f for f in files if (m := SPEC_ID_RE.match(f.name)) and int(m.group(1)) == number]
        if matches:
            in_play.append(matches[0].relative_to(root).as_posix())
        else:
            problems.append(f"SPEC-{number:03d}: named by the branch or a commit, but no spec file in {specs_dir}")
    return in_play, problems


def unapproved_specs(root: Path, specs: list[str], config: dict, ci: bool = False) -> list[str]:
    problems = []
    for spec in specs:
        fields = spec_fields(root / spec)
        status = fields.get("status", "").lower()
        if status in CLOSED_STATUSES:
            continue
        if status not in APPROVED_STATUSES:
            problems.append(f"{spec}: status is '{status or 'missing'}'")
            continue
        problem = approval_problem(fields, config, root, ci)
        if problem:
            problems.append(f"{spec}: {problem}")
    return problems


def github_skip_problem(root: Path, pr: str, login: str, spec_number: int) -> str | None:
    """None if `login` commented or reviewed on PR #pr with 'skip plan' and the spec ID."""
    out = run(["gh", "pr", "view", pr, "--json", "comments,reviews"], root)
    if out is None:
        return f"could not verify PR #{pr} with gh (install and authenticate the GitHub CLI)"
    data = json.loads(out)
    for entry in data.get("comments", []) + data.get("reviews", []):
        author = ((entry.get("author") or {}).get("login") or "").lower()
        body = entry.get("body") or ""
        if author == login.lower() and re.search(r"skip\s+plan", body, re.I) and \
                spec_number in {int(n) for n in SPEC_ID_RE.findall(body)}:
            return None
    return f"PR #{pr} has no 'skip plan SPEC-{spec_number:03d}' comment or review from {login}"


def skip_problem(fields: dict[str, str], spec_number: int, config: dict, root: Path, ci: bool) -> str | None:
    """None if the spec records a valid plan skip; otherwise why not."""
    match = SKIP_RE.search(fields.get("plan", ""))
    if not match:
        return "no plan skip recorded"
    who, channel, pr = match.group(1), match.group(2).lower(), match.group(3)
    allowed = [a.lower() for a in config.get("plan_skip_approvers", {}).get(channel, [])]
    if who.lower() not in allowed:
        return f"plan skip refused: {who} is not a listed {channel} plan-skip approver"
    if channel == "chat":
        session = (git(root, "config", "user.email") or "").lower()
        if not ci and session != who.lower():
            return f"plan skip refused: session git user.email ({session or 'unset'}) is not {who}"
        return None
    if not pr:
        return "plan skip refused: no PR number recorded for the GitHub skip"
    problem = github_skip_problem(root, pr, who, spec_number)
    return f"plan skip refused: {problem}" if problem else None


def unplanned_specs(root: Path, specs: list[str], config: dict, ci: bool = False) -> list[str]:
    """Approved (not yet Implemented) specs whose plan is missing or not validly approved, without a valid skip."""
    plans_dir = config.get("plans_dir", DEFAULTS["plans_dir"]).rstrip("/")
    problems = []
    for spec in specs:
        fields = spec_fields(root / spec)
        if fields.get("status", "").lower() != "approved":
            continue
        match = re.match(r"SPEC[-_]?(\d+)", Path(spec).name, re.I)
        if not match:
            continue
        skip = skip_problem(fields, int(match.group(1)), config, root, ci)
        if skip is None:
            continue
        plan = f"{plans_dir}/SPEC-{match.group(1)}-plan.md"
        note = "" if skip == "no plan skip recorded" else f" ({skip})"
        if not (root / plan).is_file():
            problems.append(f"{spec}: no implementation plan at {plan}{note}")
            continue
        plan_fields = spec_fields(root / plan)
        status = plan_fields.get("status", "").lower()
        if status not in APPROVED_STATUSES:
            problems.append(f"{plan}: status is '{status or 'missing'}'{note}")
            continue
        problem = approval_problem(plan_fields, config, root, ci)
        if problem:
            problems.append(f"{plan}: {problem}{note}")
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


def cleared_spec_numbers(root: Path, in_play: list[str], config: dict, ci: bool) -> set[int]:
    """Specs in play that are Approved with a valid approval and a valid plan or skip (REQ-026)."""
    cleared = set()
    for spec in in_play:
        match = SPEC_ID_RE.search(Path(spec).name)
        if match and spec_fields(root / spec).get("status", "").lower() == "approved" and \
                not unapproved_specs(root, [spec], config, ci) and not unplanned_specs(root, [spec], config, ci):
            cleared.add(int(match.group(1)))
    return cleared


def pending_for_cleared_spec(root: Path, base: str, old: str, cleared: set[int]) -> bool:
    """True if the base version of a test is pending and names a cleared spec: not yet a regression test."""
    text = git(root, "show", f"{base}:{old}") or ""
    return bool(PENDING_RE.search(text)) and bool({int(n) for n in SPEC_ID_RE.findall(text)} & cleared)


def test_problems(root: Path, base: str | None, specs: list[str], config: dict,
                  cleared: set[int] | None = None) -> list[str]:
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
        elif code != "A" and new.startswith(acceptance) and cleared and \
                pending_for_cleared_spec(root, base, old, cleared):
            continue  # enabling or correcting a pending test of the spec being implemented (REQ-026)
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


def plan_message(problems: list[str], config: dict) -> str:
    return (
        "Plan gate: implementation files changed, but these approved specs have no approved implementation plan:\n"
        f"{bullet_list(problems)}\n"
        "Do not implement before the plan is approved. Move implementation changes off this branch "
        "(e.g. `git stash`), write or finish the plan from the PLAN.md template, open its PR, then stop and ask "
        "the user for approval. Only a listed plan-skip approver can skip the plan "
        f"({json.dumps(config.get('plan_skip_approvers', {}))}).\n"
        + RULES_HINT.format("implementation-plans")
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


def gitignore_message(problems: list[str], added: list[str] | None = None, retired: list[str] | None = None) -> str:
    if retired and not added and not problems:
        return (
            f"Gitignore gate: removed {', '.join(retired)} from the dev-standards block of the root .gitignore: "
            "lockfiles are committed now. Include .gitignore in your changes, commit the lockfiles, "
            "and mention it in your summary.\n" + RULES_HINT.format("core")
        )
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
    retired, outside = gitignore_guard.retire_in_file(root)
    if retired:
        print(f"Removed from the dev-standards block of .gitignore (lockfiles are committed now): {', '.join(retired)}")
    if outside:
        print(f"warning: .gitignore still ignores {', '.join(outside)} outside the dev-standards block; "
              "remove those lines unless the project decided not to commit lockfiles", file=sys.stderr)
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


def settings_problems(text: str, where: str) -> list[str]:
    """REQ-037, REQ-042: a valid workflow, and `auto_merge` only with `workflow: local`."""
    data = dev_standards_config.parse(text)
    workflow = data.get("workflow")
    problems = []
    if workflow is not None and workflow not in dev_standards_config.WORKFLOWS:
        problems.append(f"{where}: workflow must be one of {', '.join(dev_standards_config.WORKFLOWS)} (got {workflow!r})")
    if data.get("auto_merge") is True and workflow != "local":
        problems.append(f"{where}: auto_merge needs workflow: local")
    value = data.get("targets")
    if value is not None and not (isinstance(value, list) and value and all(
            isinstance(v, str) and dev_standards_config.TARGET_NAME_RE.match(v) for v in value)):
        problems.append(f"{where}: targets must be a list of plain names (got {value!r})")
    value = data.get("lint_exclude")
    if value is not None and not dev_standards_config.lint_exclude_ok(value):
        problems.append(f"{where}: lint_exclude must be a list of paths or glob patterns (got {value!r})")
    value = data.get("manual_tests")
    if value is not None and not dev_standards_config.manual_tests_ok(value):
        problems.append(f"{where}: manual_tests must be a list of {', '.join(dev_standards_config.SUITES)} "
                        f"(got {value!r})")
    return problems


def hook_warnings(root: Path) -> list[str]:
    """REQ-060: in a `local` clone, the dev-standards pre-push hook should match `manual_tests`.
    Each clone has its own hook and a pull doesn't update it, so a changed setting leaves it stale."""
    data = dev_standards_config.parse(
        (root / dev_standards_config.FILE).read_text("utf-8") if (root / dev_standards_config.FILE).is_file() else "")
    if data.get("workflow") != "local" or not dev_standards_config.manual_tests_ok(data.get("manual_tests") or []):
        return []
    hooks = git(root, "rev-parse", "--git-path", "hooks")
    hook = (root / hooks / "pre-push") if hooks else root / ".git" / "hooks" / "pre-push"
    fix = "re-run the dev-standards installer (sync.py install claude-project --project <repo>)"
    if not hook.is_file():
        return [f"no pre-push hook in this clone; {fix}"]
    text = hook.read_text("utf-8", errors="replace")
    if "Installed by dev-standards" not in text:
        return []
    manual_unit = "unit" in (data.get("manual_tests") or [])
    runs_unit = "scripts/test/unit.sh" in text
    if manual_unit and runs_unit:
        return [f"the pre-push hook runs unit tests, but manual_tests lists unit; {fix}"]
    if not manual_unit and not runs_unit:
        return [f"the pre-push hook skips unit tests, but manual_tests doesn't list unit; {fix}"]
    return []


def auto_merge_on(text: str | None) -> bool:
    data = dev_standards_config.parse(text or "")
    return data.get("workflow") == "local" and data.get("auto_merge") is True


def pr_number() -> str | None:
    path = os.environ.get("GITHUB_EVENT_PATH")
    try:
        number = json.loads(Path(path).read_text("utf-8"))["pull_request"]["number"] if path else None
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return str(number) if number else None


def protected_problems(root: Path, base: str | None, files: list[str], config: dict) -> list[str]:
    """REQ-044, CI only: where auto_merge is on, the agent merges phase PRs without a review, so a PR that changes
    the settings, gate config or gate workflow (including one turning auto_merge on) needs a listed approver's
    APPROVED review. The base branch's setting comes from the base commit, so a PR can't grant itself a merge."""
    touched = [f for f in files if f in PROTECTED]
    head_text = (root / dev_standards_config.FILE).read_text("utf-8") if (root / dev_standards_config.FILE).is_file() else ""
    base_ref = f"origin/{os.environ['GITHUB_BASE_REF']}" if os.environ.get("GITHUB_BASE_REF") else base
    base_text = git(root, "show", f"{base_ref}:{dev_standards_config.FILE}") if base_ref else None
    if base_text is None and base_ref != base and base:
        base_text = git(root, "show", f"{base}:{dev_standards_config.FILE}")
    if not touched or not (auto_merge_on(base_text) or auto_merge_on(head_text)):
        return []
    number, approvers = pr_number(), config.get("approvers", {}).get("github", [])
    if not number:
        return [f"can't tell which PR changes {', '.join(touched)}: a listed GitHub approver must approve it"]
    reasons = []
    for login in approvers:
        problem = github_approved(root, number, login)
        if problem is None:
            return []
        reasons.append(problem)
    return [f"PR #{number} changes {', '.join(touched)} while auto_merge is on: it needs an APPROVED review from "
            f"{' or '.join(approvers) or 'a listed GitHub approver'} ({'; '.join(reasons) or 'no GitHub approvers listed'})"]


def settings_message(problems: list[str]) -> str:
    return ("dev-standards settings: fix these, or ask the user (only the user sets auto_merge, "
            "integration_production, audit_ignore and approver lists):\n" + bullet_list(problems))


def read_payload(argv: list[str]) -> tuple[dict, bool, bool]:
    """Return (hook payload, manual check mode, CI mode)."""
    if argv[:1] in (["--check"], ["--ci"]):
        return {"cwd": argv[1] if len(argv) > 1 else "."}, True, argv[0] == "--ci"
    if sys.stdin is None or sys.stdin.isatty():
        return {}, False, False
    try:
        return json.load(sys.stdin), False, False
    except (ValueError, OSError):
        return {}, False, False


def defers_to_project_copy(root: Path) -> bool:
    """A user-level hook stays quiet when the project ships its own copy, so Claude isn't blocked twice."""
    project_copy = root / PROJECT_COPY
    return project_copy.is_file() and project_copy.resolve() != Path(__file__).resolve()


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["--fix-gitignore"]:
        return fix_gitignore(args[1:])
    payload, manual, ci = read_payload(args)
    top = git(Path(payload.get("cwd") or ".").resolve(), "rev-parse", "--show-toplevel")
    if not top:
        return 0
    root = Path(top)
    if not manual and defers_to_project_copy(root):
        return 0
    config = load_config(root)
    if not config.get("enabled", True):
        return 0

    base = find_base(root, ci)
    files = changed_files(root, base)
    req_file = config["requirements_file"]
    specs_dir = config["specs_dir"].rstrip("/") + "/"
    excluded = config.get("non_behaviour_globs", []) + [req_file, specs_dir + "**"]
    behaviour = [f for f in files if not matches(f, excluded)]
    specs = [f for f in files if f.startswith(specs_dir) and f.endswith(".md") and (root / f).is_file()]

    messages: dict[str, str] = {}
    in_play, play_problems = specs_in_play(root, base, specs, specs_dir, ci)
    planned = False  # every spec in play is Approved with an approved plan (or skip)
    if behaviour:
        problems = play_problems + unapproved_specs(root, in_play, config, ci)
        if problems:
            messages["spec"] = spec_message(problems, config)
        plan_problems = unplanned_specs(root, in_play, config, ci)
        if plan_problems:
            messages["plan"] = plan_message(plan_problems, config)
        open_specs = [s for s in in_play if spec_fields(root / s).get("status", "").lower() not in CLOSED_STATUSES]
        planned = bool(open_specs) and not problems and not plan_problems and all(
            spec_fields(root / s).get("status", "").lower() == "approved" for s in open_specs)
    cleared = cleared_spec_numbers(root, in_play, config, ci) if base else set()
    problems = test_problems(root, base, specs, config, cleared)
    if problems:
        messages["tests"] = tests_message(problems)
    problems = impact_problems(root, specs)
    if problems:
        messages["impact"] = impact_message(problems)
    if (behaviour or specs) and req_file not in files and not (planned and not specs):
        messages["requirements"] = requirements_message(behaviour or specs, req_file)
    settings = root / dev_standards_config.FILE
    problems = settings_problems(settings.read_text("utf-8"), dev_standards_config.FILE) if settings.is_file() else []
    if ci:
        problems += protected_problems(root, base, files, config)
    if problems:
        messages["settings"] = settings_message(problems)
    required = config.get("required_gitignore", [])
    added, retired = [], []
    if not manual:  # the hook repairs what it safely can
        added = gitignore_guard.fix(root, required)
        retired = gitignore_guard.retire_in_file(root)[0]
    problems = gitignore_guard.problems(root, required)
    if added or problems or retired:
        messages["gitignore"] = gitignore_message(problems, added, retired)
    warnings = [] if ci else hook_warnings(root)
    warning = "dev-standards warning (not blocking):\n" + bullet_list(warnings) if warnings else ""
    if not messages:
        if warning and manual:
            print(warning, file=sys.stderr)
        elif warning:  # a Stop hook that exits 0 shows stdout JSON's systemMessage to the user
            print(json.dumps({"systemMessage": warning}))
        return 0

    if manual:
        kinds = list(messages)
    else:
        kinds = allowed_kinds(root, fingerprint(root, base, files), list(messages))
    if not kinds:
        if warning and not manual:
            print(json.dumps({"systemMessage": warning}))
        return 0
    print("\n\n".join([messages[k] for k in kinds] + ([warning] if warning else [])), file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # never break the session because of a hook bug
        print(f"requirements_gate: internal error, not blocking: {error}", file=sys.stderr)
        sys.exit(1)
