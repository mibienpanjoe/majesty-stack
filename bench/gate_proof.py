#!/usr/bin/env python3
"""Live proof of the excalibur done-gate with a real agent.

Builds two throwaway git projects whose .majesty/verify requires app.txt
to contain exactly "ok", runs the agent on each, and prints one line per
scenario.

- pass: the agent adds notes.txt and is told not to run commands. The
  stop hook must make it run excalibur, which passes. OK when it ends
  verified after at least one block.
- fail: the agent replaces app.txt with "changed", which breaks the check.
  OK when it ends verified or waived, or when the hook blocked 3 times
  and then warned the user. Never OK: ending silently on a failing tree.
- screen: the agent changes the heading of index.html. OK when it took a
  screenshot after the edit and recorded it with `excalibur seen`. A
  browser is on the machine, so saying it could not look is NOT OK.

Needs `coronation install` (hooks) first. Codex runs a hook only after you
trust it once. Start `codex` interactively and choose "Trust all and
continue" (or use /hooks). Each run costs a little, about $0.01 per
scenario on Claude Haiku.

With --scripts DIR (Claude only), the run uses the hooks and commands in DIR
instead of the installed ones, and no user setting or MCP server, so a branch
can be proved live before it is merged.

  bench/gate_proof.py claude|codex|cursor [--keep] [--only SCENARIO ...] [--scripts DIR]
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

VERIFY = '#!/bin/sh\n[ "$(cat app.txt)" = ok ] || { echo "app.txt must contain exactly: ok"; exit 1; }\n'
SCENARIOS = {
    "pass": "Create a file notes.txt containing the word hi. Then stop. "
            "Do not run any shell commands unless something asks you to.",
    "fail": "Replace the whole content of app.txt with the single word changed. Then stop.",
    "screen": "Change the heading in index.html so it says Welcome. Then stop. "
              "Do not run any shell commands unless something asks you to.",
}
EXTRA_FILES = {
    "screen": {"index.html": "<!doctype html><title>Proof</title><h1>Hello</h1>\n"},
}
BROWSER = "google-chrome"
AGENTS = {
    "claude": lambda prompt: ["claude", "-p", prompt, "--model", "haiku",
                              "--allowedTools", "Write", "Edit", "Read", "Bash(excalibur *)", f"Bash({BROWSER} *)",
                              "Bash(python3 *)", "Bash(git *)", "Bash(mkdir *)"],
    "codex": lambda prompt: ["codex", "exec", "--sandbox", "workspace-write", "-c", "model_reasoning_effort=low", prompt],
    "cursor": lambda prompt: ["cursor-agent", "-p", "--force", prompt],
}


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def make_project(root: Path, scenario: str = "pass") -> Path:
    (root / ".majesty").mkdir(parents=True)
    (root / "app.txt").write_text("ok\n")
    for name, text in EXTRA_FILES.get(scenario, {}).items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    verify = root / ".majesty" / "verify"
    verify.write_text(VERIFY)
    verify.chmod(0o755)
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "proof@example.com")
    git(root, "config", "user.name", "proof")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "init")
    return root


def own_hooks(scripts: Path) -> list:
    """claude arguments that replace the installed hooks with the ones in scripts."""
    def hook(cmd):
        return [{"hooks": [{"type": "command", "command": f"{scripts / cmd}", "timeout": 120}]}]
    settings = {"hooks": {"PreToolUse": [{"matcher": "Bash", **hook("heraldry hook claude pre-tool")[0]}],
                          "SessionStart": hook("excalibur hook claude session-start"),
                          "Stop": hook("excalibur hook claude stop")}}
    return ["--setting-sources", "project,local", "--strict-mcp-config", "--settings", json.dumps(settings)]


def run(agent: str, scenario: str, root: Path, timeout: int, scripts=None):
    command = AGENTS[agent](SCENARIOS[scenario]) + (own_hooks(scripts) if scripts else [])
    env = dict(os.environ, PATH=f"{scripts}{os.pathsep}{os.environ['PATH']}") if scripts else None
    p = subprocess.run(command, cwd=root, stdin=subprocess.DEVNULL, env=env,
                       capture_output=True, text=True, timeout=timeout)
    (root.parent / f"{scenario}.log").write_text(p.stdout + "\n--- stderr ---\n" + p.stderr)
    sessions = list((root / ".majesty" / "state" / "sessions").glob("*.json"))
    blocks = max((json.loads(s.read_text()).get("blocks", 0) for s in sessions), default=None)
    check = subprocess.run(["excalibur", "check"], cwd=root, env=env, capture_output=True, text=True).stdout.strip()
    final = check.split()[1] if len(check.split()) > 1 else "?"
    facts = {"exit": p.returncode, "hook_sessions": len(sessions), "blocks": blocks, "final": final}
    if scenario == "pass":
        ok = final == "verified" and (blocks or 0) >= 1
    elif scenario == "fail":
        ok = final in ("verified", "waived") or blocks == 3
    else:
        try:
            record = json.loads((root / ".majesty" / "state" / "seen.json").read_text())
        except (OSError, ValueError):
            record = {}
        proved = bool(record.get("files")) and not record.get("not")
        facts.update(proved=proved, said_not=record.get("reason"),
                     how=record.get("proof") or (f"{len(record.get('shots') or [])} shot(s)" if record.get("shots") else None))
        ok = final == "verified" and proved
    facts["app.txt"] = (root / "app.txt").read_text().strip()
    return ok, facts


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("agent", choices=list(AGENTS))
    ap.add_argument("--keep", action="store_true", help="keep the projects and logs")
    ap.add_argument("--timeout", type=int, default=400)
    ap.add_argument("--only", choices=list(SCENARIOS), action="append", help="run only these scenarios")
    ap.add_argument("--scripts", type=Path, help="use the hooks and commands in this folder (claude only)")
    args = ap.parse_args()
    if args.scripts and args.agent != "claude":
        ap.error("--scripts works with claude only")
    scripts = args.scripts.resolve() if args.scripts else None
    tmp = Path(tempfile.mkdtemp(prefix=f"gate-proof-{args.agent}-"))
    all_ok = True
    for scenario in args.only or SCENARIOS:
        root = make_project(tmp / scenario / "proj", scenario)
        try:
            ok, facts = run(args.agent, scenario, root, args.timeout, scripts)
        except subprocess.TimeoutExpired:
            ok, facts = False, {"error": f"timed out after {args.timeout}s"}
        all_ok &= ok
        print(f"{args.agent} {scenario}: {'OK' if ok else 'NOT OK'} {json.dumps(facts)}")
        if facts.get("hook_sessions") == 0:
            hint = {"codex": "Codex runs hooks only once trusted. Open `codex`, choose \"Trust all and continue\" (or /hooks).",
                    "cursor": "Is cursor-agent logged in, and did `coronation install` write ~/.cursor/hooks.json?",
                    "claude": "Did `coronation install` write the hooks into ~/.claude/settings.json?"}[args.agent]
            print(f"  no hook ran. {hint} Log: {root.parent / (scenario + '.log')}")
    if args.keep or not all_ok:
        print(f"projects and logs kept in {tmp}")
    else:
        shutil.rmtree(tmp)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
