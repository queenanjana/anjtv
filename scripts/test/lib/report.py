#!/usr/bin/env python3
"""Run one test suite and write its report (installed by dev-standards; the project owns this file).

  report.py <unit|integration|acceptance> [-k FILTER] [--target NAME] [--tenant ID] [-- COMMAND ...]

Writes tests/test-runs/<YYYY-MM-DDTHHMM>-<suite>.txt (UTC) and the full runner log beside it as .log.
Report: a `key: value` header, then failures (at most 3 lines each), then skipped tests.
With no COMMAND the runner is detected: pytest (.venv), npm script `test:<suite>` / Vitest / Playwright, prove.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RUNS = ROOT / "tests" / "test-runs"
PRODUCTION = ("production", "prod")
UC_RE = re.compile(r"(?i)(?:SPEC[-_]\d+[-_])?UC[-_]\d+")


def use_cases(text: str) -> list[str]:
    return sorted({m.upper().replace("_", "-") for m in UC_RE.findall(text)})


def utc(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def git(*args: str) -> str:
    proc = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
    return proc.stdout.strip() if proc.returncode == 0 else ""


def settings() -> dict[str, str]:
    """Top-level `key: value` pairs of .dev-standards.yml (enough for integration_production)."""
    path, data = ROOT / ".dev-standards.yml", {}
    if path.is_file():
        for line in path.read_text("utf-8").splitlines():
            match = re.match(r"^([A-Za-z_]\w*)\s*:\s*(.*?)\s*(?:#.*)?$", line)
            if match:
                data[match.group(1)] = match.group(2).strip("'\"")
    return data


def production_refusal(target: str | None, tenant: str | None) -> str | None:
    """REQ-040/041: production only when .dev-standards.yml allows it, and only in the allowed tenant."""
    if not target or target.lower() not in PRODUCTION:
        return None
    allowed = settings().get("integration_production", "")
    if not allowed:
        return "integration_production is not set in .dev-standards.yml: tests never run against production"
    if allowed == "global":
        return None
    if allowed.startswith("tenant:"):
        wanted = allowed.split(":", 1)[1].strip()
        if tenant != wanted:
            return f"production runs are allowed only in tenant {wanted} (--tenant {wanted}), got {tenant or 'none'}"
        return None
    return f"integration_production must be tenant:<id> or global, got {allowed!r}"


def detect(suite: str, filt: str | None, xml: Path) -> list[str] | None:
    folder = ROOT / "tests" / suite
    rel = f"tests/{suite}"
    if folder.is_dir() and any(folder.rglob("*.py")):
        venv = ROOT / ".venv" / "bin" / "python"
        cmd = [str(venv) if venv.exists() else "python3", "-m", "pytest", rel, "-q", "-rs", f"--junitxml={xml}"]
        return cmd + (["-k", filt] if filt else [])
    if folder.is_dir() and any(folder.rglob("*.t")):
        return ["prove", "-lr", rel] + (["--rules", filt] if filt else [])
    package = ROOT / "package.json"
    if package.is_file():
        scripts = json.loads(package.read_text("utf-8")).get("scripts", {})
        if f"test:{suite}" in scripts:
            return ["npm", "run", f"test:{suite}", "--"] + (["-t", filt] if filt else [])
        if suite == "acceptance" and list(ROOT.glob("playwright.config.*")):
            os.environ["PLAYWRIGHT_JUNIT_OUTPUT_NAME"] = str(xml)
            return ["npx", "playwright", "test", rel, "--reporter=line,junit"] + (["-g", filt] if filt else [])
        return ["npx", "vitest", "run", rel, "--reporter=default", "--reporter=junit",
                f"--outputFile.junit={xml}"] + (["-t", filt] if filt else [])
    return None


def first_lines(text: str, count: int = 3) -> list[str]:
    return [line.rstrip() for line in (text or "").strip().splitlines() if line.strip()][:count]


def parse_junit(xml: Path) -> dict | None:
    if not xml.is_file() or not xml.stat().st_size:
        return None
    counts = {"passed": 0, "failed": 0, "skipped": 0}
    failures, skipped, ucs = [], [], set()
    for case in ET.parse(xml).getroot().iter("testcase"):
        name = "::".join(filter(None, (case.get("classname"), case.get("name"))))
        ucs.update(use_cases(name))
        problem = case.find("failure") if case.find("failure") is not None else case.find("error")
        skip = case.find("skipped")
        if problem is not None:
            counts["failed"] += 1
            tags = "".join(f"[{uc}] " for uc in use_cases(name))
            failures.append((tags + name, first_lines(problem.get("message") or problem.text or "")))
        elif skip is not None:
            counts["skipped"] += 1
            skipped.append(f"{name}: {(skip.get('message') or '').strip()}")
        else:
            counts["passed"] += 1
    return {"counts": counts, "failures": failures, "skipped": skipped, "ucs": ucs}


def parse_prove(log: str) -> dict | None:
    match = re.search(r"Files=(\d+), Tests=(\d+)", log)
    if not match:
        return None
    failed = re.findall(r"^(\S+\.t)\s+\(Wstat", log, re.M)
    counts = {"files": int(match.group(1)), "tests": int(match.group(2)), "failed files": len(failed)}
    return {"counts": counts, "failures": [(f, []) for f in failed], "skipped": [], "ucs": set(use_cases(log))}


def main(argv: list[str]) -> int:
    command: list[str] = []
    if "--" in argv:
        at = argv.index("--")
        argv, command = argv[:at], argv[at + 1:]
    parser = argparse.ArgumentParser(prog="report.py")
    parser.add_argument("suite", choices=("unit", "integration", "acceptance"))
    parser.add_argument("-k", "--filter", dest="filter")
    parser.add_argument("--target")
    parser.add_argument("--tenant")
    args = parser.parse_args(argv)
    if args.suite == "unit" and (args.target or args.tenant):
        parser.error("unit tests take no --target or --tenant")
    refusal = production_refusal(args.target, args.tenant)
    if refusal:
        print(f"{args.suite}.sh: refused before running any test: {refusal}", file=sys.stderr)
        return 2

    RUNS.mkdir(parents=True, exist_ok=True)
    start = time.time()
    stem = datetime.fromtimestamp(start, timezone.utc).strftime("%Y-%m-%dT%H%M") + f"-{args.suite}"
    if args.target:
        stem += f"-{re.sub(r'[^A-Za-z0-9_.-]', '_', args.target)}"
    report, n = RUNS / f"{stem}.txt", 2
    while report.exists():
        report, n = RUNS / f"{stem}-{n}.txt", n + 1
    log_path = report.with_suffix(".log")
    xml = Path(tempfile.mkdtemp()) / "junit.xml"
    env = dict(os.environ, TEST_SUITE=args.suite, TEST_TARGET=args.target or "", TEST_TENANT=args.tenant or "",
               TEST_FILTER=args.filter or "", PYTHONUNBUFFERED="1")  # unbuffered: the log fills as tests run
    cmd = command or detect(args.suite, args.filter, xml)
    print(f"{args.suite}: running, full log in {log_path.relative_to(ROOT)}", flush=True)
    if cmd is None:
        log, code, parsed = f"no tests found in tests/{args.suite}/\n", 0, None
    else:
        # Stream the runner's output into the log as it runs, so a long run can be followed with tail -f.
        with log_path.open("w", encoding="utf-8") as handle:
            handle.write(f"$ {' '.join(cmd)}\n")
            handle.flush()
            try:
                code = subprocess.run(cmd, cwd=ROOT, env=env, stdout=handle, stderr=subprocess.STDOUT).returncode
            except FileNotFoundError as error:
                handle.write(f"{error}\nInstall the runner, or pass one after --\n")
                code = 127
        log = log_path.read_text(encoding="utf-8")
        if code == 5 and "pytest" in cmd:  # pytest: no tests collected
            code = 0
        parsed = parse_junit(xml) or parse_prove(log)
    if cmd is None:
        log_path.write_text(log, encoding="utf-8")

    staging = settings_file(RUNS / ".staging")
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    spec = re.match(r"(?i)spec-(\d+)", branch)
    phase = re.match(r"(?i)spec-(\d+)/phase-(\d+)", branch)
    counts = parsed["counts"] if parsed else ({"tests": 0} if cmd is None else {})
    header = {
        "suite": args.suite,
        "result": "pass" if code == 0 else "fail",
        "started": utc(start),
        "duration": f"{time.time() - start:.1f}s",
        "branch": branch,
        "commit": git("rev-parse", "--short", "HEAD"),
        "spec": f"SPEC-{spec.group(1)}" if spec else "",
        "phase": f"SPEC-{phase.group(1)}-PHASE-{phase.group(2)}" if phase else "",
        "filter": args.filter or "",
        "counts": ", ".join(f"{k} {v}" for k, v in counts.items()) or f"unknown (exit {code})",
    }
    if args.suite == "integration":
        header["services"] = staging.get("services", "")
    if args.target or args.suite == "acceptance":
        header["target"] = args.target or ""
        if args.tenant:
            header["tenant"] = args.tenant
    if args.suite == "acceptance":
        header["deploy"] = staging.get("deploy", "")
        header["uc"] = ", ".join(sorted(parsed["ucs"])) if parsed else ""
    lines = [f"{key}: {value}" for key, value in header.items()]
    failures = parsed["failures"] if parsed else []
    if code != 0 and not failures:
        failures = [(f"{args.suite} run", first_lines(log.splitlines()[-1] if log.strip() else "", 1))]
    lines += ["", "failures:"] + [f"- {name}" + "".join(f"\n    {line}" for line in why) for name, why in failures]
    lines += ["", "skipped:"] + [f"- {item}" for item in (parsed["skipped"] if parsed else [])]
    text = "\n".join(lines) + "\n"
    report.write_text(text, encoding="utf-8")
    print(text + f"report: {report.relative_to(ROOT)}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(f"```\n{text.split(chr(10) + 'skipped:')[0]}```\n")
    return 0 if code == 0 else 1


def settings_file(path: Path) -> dict[str, str]:
    """`key: value` lines that staging-up.sh may leave in tests/test-runs/.staging."""
    if not path.is_file():
        return {}
    pairs = (line.split(":", 1) for line in path.read_text("utf-8").splitlines() if ":" in line)
    return {key.strip(): value.strip() for key, value in pairs}


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
