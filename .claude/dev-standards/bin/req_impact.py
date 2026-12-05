#!/usr/bin/env python3
"""req-impact: find the regression tests a spec will or might affect.

Run from the repo root:
  python3 <dev-standards bin>/req_impact.py --spec docs/specs/SPEC-007-order-cancellation.md
  python3 <dev-standards bin>/req_impact.py --req REQ-012 --interface "POST /v1/orders" --interface field:order_status

Prints Markdown for the spec's Regression Impact section:
  Direct   tests tagged with a REQ the spec changes or retires (will change)
  At risk  tests of other REQs sharing an interface, or tests mentioning a changed interface (should still pass)
  Compare  requirements whose acceptance criteria to check for conflicts (Tier 2, needs human/Claude review)
Config (paths) is read from ~/.claude/requirements-gate.json, then <repo>/.claude/ or <repo>/.cursor/requirements-gate.json.
Source: https://github.com/queenanjana/dev-standards
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REQ_RE = re.compile(r"\bREQ[-_]?0*(\d+)", re.I)
SPEC_ID_RE = re.compile(r"SPEC[-_]?0*(\d+)", re.I)
FIELD_RE = re.compile(
    r"^[-*][ \t]*\**(status|requirements|interfaces|acceptance criteria)\**[ \t]*:\**[ \t]*(.*?)[ \t]*$", re.I
)
TOKEN_RE = re.compile(r"`([^`]+)`")
HEADING_RE = re.compile(r"^(#{2,6})\s+(.*?)\s*$")
CRITERION_RE = re.compile(r"^\s{2,}[-*]\s+(.*\S)")
HTTP_RE = re.compile(r"^(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+(\S+)", re.I)
TEST_FILE_RE = re.compile(r"(^|/)(test_[^/]+\.py|[^/]+_test\.[^/]+|[^/]+\.(test|spec)\.[^/]+|[^/]+\.t)$")
DEFAULTS = {
    "requirements_file": "docs/REQUIREMENTS.md",
    "tests": {"acceptance_dir": "tests/acceptance"},
}


def load_config(root: Path) -> dict:
    config = json.loads(json.dumps(DEFAULTS))
    for path in (
        Path.home() / ".claude" / "requirements-gate.json",
        root / ".claude" / "dev-standards" / "requirements-gate.json",
        root / ".cursor" / "dev-standards" / "requirements-gate.json",
        root / ".claude" / "requirements-gate.json",
        root / ".cursor" / "requirements-gate.json",
    ):
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            config["tests"].update(data.pop("tests", {}))
            config.update(data)
    return config


def fmt_req(num: int) -> str:
    return f"REQ-{num:03d}"


def req_numbers(text: str) -> set[int]:
    return {int(n) for n in REQ_RE.findall(text)}


def interface_key(token: str) -> str:
    """Normalize an interface so equal resources compare equal (HTTP method ignored, params unified)."""
    token = token.strip()
    http = HTTP_RE.match(token)
    if http:
        return "http:" + re.sub(r"\{[^}]*\}", "{}", http.group(2).rstrip("/")).lower()
    return re.sub(r"\s+", "", token).lower()


def search_patterns(token: str) -> list[tuple[str, re.Pattern]]:
    """(label, regex) pairs to look for in test code for an interface."""
    token = token.strip()
    http = HTTP_RE.match(token)
    if http:
        path = http.group(2).rstrip("/")
        if len(path) <= 1:
            return []
        parts = re.split(r"\{[^}]*\}", path)  # {param} matches a literal ID or an interpolated variable
        regex = r"[^/\s\"'`?]+".join(re.escape(p) for p in parts)
        return [(path, re.compile(regex + r"(?![\w-])"))]
    value = token.split(":", 1)[1] if ":" in token else token
    value = value.strip().split("*")[0].rstrip("/.")
    if len(value) < 3:
        return []
    return [(value, re.compile(rf"(?<![\w-]){re.escape(value)}(?![\w-])"))]


def parse_requirements(path: Path) -> dict[int, dict]:
    reqs: dict[int, dict] = {}
    area, current, in_criteria = "", None, False
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        heading = HEADING_RE.match(line)
        if heading:
            match = REQ_RE.match(heading.group(2))
            if match:
                current = {"title": heading.group(2), "area": area, "status": "", "interfaces": [], "criteria": []}
                reqs[int(match.group(1))] = current
            else:
                area = heading.group(2) if len(heading.group(1)) == 2 else area
                current = None
            in_criteria = False
            continue
        if current is None:
            continue
        field = FIELD_RE.match(line)
        if field:
            key, value = field.group(1).lower(), field.group(2)
            in_criteria = key == "acceptance criteria"
            if key == "status":
                current["status"] = value.lower()
            elif key == "interfaces":
                current["interfaces"] = TOKEN_RE.findall(value)
            continue
        criterion = CRITERION_RE.match(line)
        if in_criteria and criterion:
            current["criteria"].append(criterion.group(1))
        elif line.strip().startswith(("-", "*")) and not line.startswith(" "):
            in_criteria = False
    return reqs


def parse_spec(path: Path) -> tuple[set[int], set[int], list[str]]:
    """Return (changed_or_retired, added, interfaces) from the spec header."""
    changed: set[int] = set()
    added: set[int] = set()
    interfaces: list[str] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        field = FIELD_RE.match(line.strip())
        if not field:
            continue
        key, value = field.group(1).lower(), re.sub(r"<!--.*?-->", "", field.group(2))
        if key == "requirements":
            for part in re.split(r"[·;|]", value):
                if re.match(r"\s*(changes|retires)\b", part, re.I):
                    changed |= req_numbers(part)
                elif re.match(r"\s*adds\b", part, re.I):
                    added |= req_numbers(part)
        elif key == "interfaces":
            interfaces = TOKEN_RE.findall(value)
    return changed, added, interfaces


def index_tests(root: Path, acceptance_dir: str) -> dict[str, dict]:
    base = root / acceptance_dir
    tests = {}
    for file in sorted(base.rglob("*")) if base.is_dir() else []:
        rel = file.relative_to(root).as_posix()
        if file.is_file() and TEST_FILE_RE.search(rel):
            text = file.read_text(encoding="utf-8", errors="replace")
            tests[rel] = {"reqs": req_numbers(text), "text": text}
    return tests


def analyse(root: Path, config: dict, changed: set[int], added: set[int], interfaces: list[str]) -> str:
    req_path = root / config["requirements_file"]
    reqs = parse_requirements(req_path) if req_path.is_file() else {}
    tests = index_tests(root, config["tests"]["acceptance_dir"])
    spec_keys = {interface_key(i) for i in interfaces}
    for num in changed | added:  # the spec's own requirements also define touched interfaces
        spec_keys |= {interface_key(i) for i in reqs.get(num, {}).get("interfaces", [])}
    patterns = [p for i in interfaces for p in search_patterns(i)]
    sharing = {
        num for num, req in reqs.items()
        if num not in changed | added and req["status"] != "retired"
        and spec_keys & {interface_key(i) for i in req["interfaces"]}
    }

    rows, direct_reqs = [], set()
    for path, test in tests.items():
        hit = test["reqs"] & changed
        if hit:
            direct_reqs |= hit
            covers = ", ".join(fmt_req(n) for n in sorted(test["reqs"]))
            rows.append(f"| Direct | `{path}` | {covers} | | | update / retire |")
    for path, test in tests.items():
        if test["reqs"] & changed:
            continue
        reasons = [f"shares interface with {fmt_req(n)}" for n in sorted(test["reqs"] & sharing)]
        reasons += [f"mentions `{label}`" for label, regex in patterns if regex.search(test["text"])]
        if reasons:
            covers = ", ".join(fmt_req(n) for n in sorted(test["reqs"])) or "none"
            rows.append(f"| At risk | `{path}` | {covers} | | {'; '.join(reasons)} | keep (expected to pass) |")

    out = ["## Regression Impact (generated by req_impact.py; review and complete)", ""]
    out.append(f"- Changes/retires: {', '.join(fmt_req(n) for n in sorted(changed)) or 'none'}")
    out.append(f"- Adds: {', '.join(fmt_req(n) for n in sorted(added)) or 'none'}")
    out.append(f"- Interfaces: {', '.join(f'`{i}`' for i in interfaces) or 'none listed'}")
    out += ["", "| Tier | Test | Covers | Originally asserted | Why it fails / risk | Decision (update / retire / keep) |",
            "|---|---|---|---|---|---|"]
    out += rows
    for num in sorted(changed - direct_reqs):
        out.append(f"| Direct | no acceptance tests | {fmt_req(num)} | | | add tests if behaviour remains |")
    if not rows and not changed:
        out.append("| None | | | | | |")

    focus_areas = {reqs[n]["area"] for n in changed | added if n in reqs}
    candidates = sorted(
        n for n, r in reqs.items()
        if n not in changed | added and r["status"] != "retired" and (n in sharing or r["area"] in focus_areas)
    )
    out += ["", "### Tier 2: compare acceptance criteria for conflicts"]
    out += [f"New/changed criteria: {', '.join(fmt_req(n) for n in sorted(changed | added)) or 'none'}", ""]
    if not candidates:
        out.append("- No candidates (no shared area or interface).")
    for num in candidates:
        req = reqs[num]
        why = "shared interface" if num in sharing else f"same area ({req['area']})"
        out.append(f"- **{req['title']}** ({why})")
        out += [f"  - {c}" for c in req["criteria"]] or ["  - (no acceptance criteria recorded)"]
    unknown = sorted((changed | added) - reqs.keys())
    if unknown:
        out += ["", f"Warning: not found in {config['requirements_file']}: {', '.join(fmt_req(n) for n in unknown)}"]
    missing_if = sorted(n for n, r in reqs.items() if r["status"] != "retired" and not r["interfaces"])
    if missing_if:
        out += ["", f"Warning: requirements without an Interfaces line (impact may be missed): "
                    f"{', '.join(fmt_req(n) for n in missing_if)}"]
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--spec", help="spec file; reads its Requirements and Interfaces lines")
    parser.add_argument("--req", action="append", default=[], help="REQ changed/retired (repeatable)")
    parser.add_argument("--interface", action="append", default=[], help="interface touched (repeatable)")
    parser.add_argument("--root", default=".", help="repository root (default: current folder)")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    changed, added, interfaces = set(), set(), list(args.interface)
    if args.spec:
        changed, added, spec_interfaces = parse_spec(root / args.spec)
        interfaces += spec_interfaces
    changed |= {n for r in args.req for n in req_numbers(r)}
    if not (changed or added or interfaces):
        parser.error("give --spec, or at least one --req or --interface")
    print(analyse(root, load_config(root), changed, added, interfaces))
    return 0


if __name__ == "__main__":
    sys.exit(main())
