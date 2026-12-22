#!/usr/bin/env python3
"""setup_proof: run forge and the gate on real projects, without touching them or calling a model.

Unit tests never found the serious setup bugs. Real projects did, so this runs
setup on clones of them. Each project gets a bare arm, a clone with no
dependencies installed, and when the project has dependencies a deps arm with
a copy of its node_modules and virtualenvs. A copy costs disk for the length of
the run, but bundlers refuse symlinks that leave the project, and tools write
caches into these folders, so the real project is never written to.

A proof only counts once it has been seen to fail, so each arm runs two controls.

- control adds a check that always fails. The gate must say FAILED.
- probe breaks the syntax of a tracked source file. If no check notices, the
  result is "not reached", and the arm says nothing about that project's code.

  setup_proof.py run PROJECT... [--out FILE] [--timeout SECONDS]
  setup_proof.py compare OLD NEW

run exits 1 when a control did not fail. compare exits 1 when a check was lost,
or a control or probe that used to work no longer does.
"""
import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FORGE, EXCALIBUR = REPO / "scripts" / "forge", REPO / "scripts" / "excalibur"
DEPENDENCY_DIRS = {"node_modules", ".venv", "venv"}
SOURCE_SUFFIXES = (".py", ".ts", ".tsx", ".rs", ".go", ".js", ".dart")
NOT_SOURCE = ("test", "spec", "fixture", "generated", "migrations", "vendor", "config", ".d.ts")
MAX_PROBES = 2
MAX_DEPTH = 3


def tool(script, cwd, env, timeout, *args):
    """(exit code, last output line) of one majesty command."""
    p = subprocess.Popen([sys.executable, str(script), *args], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                         start_new_session=True)
    try:
        out = p.communicate(timeout=timeout)[0]
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)  # the whole group, or a compiler lives on and writes into the clone
        p.communicate()
        return None, "timed out"
    lines = [line for line in out.splitlines() if line.strip()]
    return p.returncode, lines[-1] if lines else ""


def verdict(line: str) -> str:
    for word in ("NOT verified", "FAILED", "verified"):
        if word in line:
            return word
    return "unknown"


def dependency_dirs(project: Path) -> list:
    """Dependency folders in the project, relative to it, without descending into them."""
    found = []
    for folder, subdirs, _ in os.walk(project):
        relative = Path(folder).relative_to(project)
        if len(relative.parts) >= MAX_DEPTH:
            subdirs[:] = []
            continue
        for name in [d for d in subdirs if d in DEPENDENCY_DIRS]:
            found.append(relative / name)
        subdirs[:] = [d for d in subdirs if d not in DEPENDENCY_DIRS and d != ".git"]
    return found


def probe_files(clone: Path) -> list:
    """Tracked source files likely to be checked, shallowest first, at most one per language."""
    names = subprocess.run(["git", "ls-files"], cwd=clone, capture_output=True, text=True).stdout.splitlines()
    candidates = sorted((n for n in names if n.endswith(SOURCE_SUFFIXES) and not any(w in n.lower() for w in NOT_SOURCE)),
                        key=lambda n: (n.count("/"), n))
    picked = {}
    for name in candidates:
        picked.setdefault(Path(name).suffix, name)
    return list(picked.values())[:MAX_PROBES]


def run_control(clone: Path, env, timeout) -> bool:
    path = clone / ".majesty" / "checks.json"
    original = path.read_text()
    data = json.loads(original)
    data["checks"].append({"name": "setup-proof-control", "command": "echo 'error: setup proof control'; exit 1"})
    path.write_text(json.dumps(data))
    line = tool(EXCALIBUR, clone, env, timeout, "run")[1]
    path.write_text(original)
    return verdict(line) == "FAILED"


def run_probe(clone: Path, env, timeout) -> str:
    files = probe_files(clone)
    if not files:
        return "no source file"
    for name in files:
        path = clone / name
        original = path.read_bytes()
        path.write_bytes(original + b"\n)(] setup proof probe\n")
        line = tool(EXCALIBUR, clone, env, timeout, "run")[1]
        path.write_bytes(original)
        if verdict(line) == "FAILED":
            return f"blocked ({name})"
    return "not reached"


def run_arm(project: Path, with_deps: bool, timeout: int) -> dict:
    with tempfile.TemporaryDirectory(prefix="setup-proof-", ignore_cleanup_errors=True) as tmp:
        clone = Path(tmp) / project.name
        subprocess.run(["git", "clone", "-q", "--local", str(project), str(clone)], check=True, capture_output=True)
        if with_deps:
            for relative in dependency_dirs(project):
                if (clone / relative.parent).is_dir():
                    shutil.copytree(project / relative, clone / relative, symlinks=True)
        env = dict(os.environ, HOME=tmp)
        init_code, init_line = tool(FORGE, clone, env, timeout, "init")
        checks_file = clone / ".majesty" / "checks.json"
        if not checks_file.exists():
            return {"init_exit": init_code, "error": init_line, "checks": [], "debt": [], "verdict": "unknown",
                    "gate_line": "", "control_fails": False, "probe": "no checks"}
        checks = [c["name"] for c in json.loads(checks_file.read_text())["checks"]]
        baseline = clone / ".majesty" / "baseline.json"
        debt = sorted(json.loads(baseline.read_text())) if baseline.exists() else []
        line = tool(EXCALIBUR, clone, env, timeout, "run")[1]
        return {"init_exit": init_code, "checks": checks, "debt": debt, "verdict": verdict(line), "gate_line": line,
                "control_fails": run_control(clone, env, timeout), "probe": run_probe(clone, env, timeout)}


def cmd_run(args) -> int:
    results = {}
    bad = 0
    for raw in args.projects:
        project = Path(raw).expanduser().resolve()
        try:
            arms = {"bare": run_arm(project, False, args.timeout)}
            if dependency_dirs(project):
                arms["deps"] = run_arm(project, True, args.timeout)
        except (OSError, subprocess.SubprocessError) as error:
            print(f"{project.name}: could not run ({error})")
            bad += 1
            continue
        results[project.name] = arms
        if args.out:  # after each project, so a later crash keeps the hours already spent
            Path(args.out).write_text(json.dumps(results, indent=1, sort_keys=True) + "\n")
        for name, arm in arms.items():
            control = "fails as it must" if arm["control_fails"] else "DID NOT FAIL, this arm proves nothing"
            bad += not arm["control_fails"]
            print(f"{project.name} {name}: {arm['verdict']}, {len(arm['checks'])} checks, debt in {len(arm['debt'])}, "
                  f"control {control}, probe {arm['probe']}")
    return 1 if bad else 0


def cmd_compare(args) -> int:
    old, new = json.loads(Path(args.old).read_text()), json.loads(Path(args.new).read_text())
    regressions = 0
    for project in sorted(set(old) & set(new)):
        for arm in sorted(set(old[project]) & set(new[project])):
            before, after = old[project][arm], new[project][arm]
            problems, notes = [], []
            lost = sorted(set(before["checks"]) - set(after["checks"]))
            if lost:
                problems.append(f"lost checks {', '.join(lost)}")
            if before["control_fails"] and not after["control_fails"]:
                problems.append("control no longer fails")
            if before["probe"].startswith("blocked") and not after["probe"].startswith("blocked"):
                problems.append(f"probe now {after['probe']}")
            if before["verdict"] != after["verdict"]:
                notes.append(f"verdict {before['verdict']} to {after['verdict']}")
            gained = sorted(set(after["checks"]) - set(before["checks"]))
            if gained:
                notes.append(f"gained checks {', '.join(gained)}")
            for label, items in (("REGRESSION", problems), ("changed", notes)):
                if items:
                    print(f"{project} {arm}: {label}: {'; '.join(items)}")
            regressions += len(problems)
    print(f"setup_proof: {regressions} regression(s)")
    return 1 if regressions else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run")
    p.add_argument("projects", nargs="+")
    p.add_argument("--out")
    p.add_argument("--timeout", type=int, default=1800, help="seconds for each forge or gate run")
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("compare")
    p.add_argument("old")
    p.add_argument("new")
    p.set_defaults(fn=cmd_compare)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
