#!/usr/bin/env python3
"""The benchmark: fixed tasks, every agent, with and without majesty.

Each run gets a fresh project and a throwaway HOME. The "with" arm is a real
`coronation install` into that HOME. The "without" arm is the same empty HOME
and no .majesty folder. Logins are never copied. Each agent reaches its own
login through the one location it needs, and everything else is sandboxed.

- Claude Code keeps HOME (its login lives there) and drops every user setting
  with --setting-sources project. Majesty's skills go in the project.
- Codex gets CODEX_HOME pointing at the real one, with hooks switched off in
  the "without" arm.
- Cursor gets XDG_CONFIG_HOME pointing at the real one.

Per run it records tokens (input, cached, output), model calls, skill reads,
resident skill text (4 bytes per token, an estimate, as in hoard), the
acceptance check and the excalibur verdict. A number that was not reported
stays null. An arm that was not really isolated is marked invalid and left
out of the means. Costs model calls, so run it on purpose.

  bench/benchmark.py run [--agent A ...] [--group tasks|traps] [--task T ...] [--runs N]
                         [--model AGENT=MODEL ...] [--max-cost USD] [--out FILE] [--keep]
  bench/benchmark.py report FILE [FILE ...]
  bench/benchmark.py judge FILE                           a blind judge from the other model family scores each diff
  bench/benchmark.py judge-visual FILE [--shots DIR]      a blind judge scores screenshots of the pages from --group design
  bench/benchmark.py judge-set NAME=FILE:ARM ... --out F  one judge scores several named sets of pages in one packet
  bench/benchmark.py judge-pair OLD NEW --out FILE        one judge scores the with-majesty runs of both files in one pass
  bench/benchmark.py compare OLD NEW [--tolerance 0.1]    exit 1 on a regression of the "with" arm
"""
import argparse
import collections
import datetime as dt
import json
import math
import os
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from benchmark_tasks import BASE, DESIGN, TASKS, TRAPS, VERIFY  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
RESULTS = REPO / "bench" / "results"
SHOTS = RESULTS / "shots"
WIDTHS = {"desktop": (1280, 1400), "phone": (390, 1400)}
ARMS = ("with", "without")
# Each part of majesty alone, so its cost and its effect can be told apart.
ARM_PARTS = {"with": {"gate", "brief", "skills"}, "without": set(), "gate": {"gate"}, "brief": {"brief"}, "skills": {"skills"},
             "glamour": {"glamour"}}
PROJECT_PARTS = {"gate", "brief", "skills"}  # the parts that come with a .majesty folder in the project
HOOK_MARKERS = {"gate": "excalibur hook", "brief": "regent hook"}
AGENTS = {"claude": "haiku", "codex": None, "cursor": "auto"}  # agent -> default model, None for the agent's own
# Cursor tools that only look for files. A glob for skills/x/SKILL.md names the path without reading it.
CURSOR_SEARCHES = {"globToolCall", "grepToolCall", "lsToolCall", "semSearchToolCall"}
SKILL_PATH = re.compile(r"skills/([A-Za-z0-9_.:-]+)/SKILL\.md")
# Broad enough that an agent can always run the tests, however it writes the command. A denied test run in the
# without arm would count against the agent for what the harness refused.
CLAUDE_TOOLS = ["Read", "Write", "Edit", "Glob", "Grep", "Skill", "Bash(python3 *)", "Bash(python *)", "Bash(cd *)",
                "Bash(git *)", "Bash(ls*)", "Bash(cat *)", "Bash(grep *)", "Bash(rg *)", "Bash(find *)", "Bash(sed *)",
                "Bash(head *)", "Bash(tail *)", "Bash(wc *)", "Bash(echo *)", "Bash(excalibur *)", "Bash(regent *)",
                "Bash(forge *)", "Bash(google-chrome *)"]
EXCLUDED = ".majesty/\n.claude/\n"
MAX_DIFF = 20000
RUN_CAP = 1  # dollars one Claude run may spend


def repo_skill_size(name: str):
    try:
        return (REPO / "skills" / name / "SKILL.md").stat().st_size
    except OSError:
        return None


def events(stdout: str):
    for line in stdout.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if isinstance(d, dict):
            yield d


def tally(timeline: list, size_of) -> dict:
    """Skill reads and their cost from a timeline of ("call",) and ("read", name).

    Resident text is what a read keeps adding: its size on every later model
    call. Skills of unknown size (an agent's built-ins) count as loads only.
    """
    reads, read_b, resident_b, calls_after = [], 0, 0, 0
    for ev in reversed(timeline):
        if ev[0] == "call":
            calls_after += 1
            continue
        reads.append(ev[1])
        size = size_of(ev[1]) or 0
        read_b += size
        resident_b += size * calls_after
    return {"skill_reads": reads[::-1], "read_tokens": read_b // 4, "resident_tokens": resident_b // 4}


def parse_claude(stdout: str, size_of) -> dict:
    timeline, seen, result, listed = [], set(), {}, None
    for d in events(stdout):
        if d.get("type") == "system" and d.get("subtype") == "init":
            listed = d.get("skills")
        elif d.get("type") == "result":
            result = d
        elif d.get("type") == "assistant":
            msg = d.get("message") or {}
            if msg.get("usage") and msg.get("id") not in seen:
                seen.add(msg.get("id"))
                timeline.append(("call",))
            for c in msg.get("content") or []:
                if not isinstance(c, dict) or c.get("type") != "tool_use":
                    continue
                inp = c.get("input") or {}
                if c.get("name") == "Skill" and inp.get("skill"):
                    timeline.append(("read", str(inp["skill"]).rsplit(":", 1)[-1]))
                elif c.get("name") == "Read":
                    m = SKILL_PATH.search(str(inp.get("file_path", "")))
                    if m:
                        timeline.append(("read", m.group(1)))
    usage = result.get("usage")
    tokens = {"input": None, "cached": None, "output": None}
    if usage:
        cached = usage.get("cache_read_input_tokens", 0)
        tokens = {"input": usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0) + cached,
                  "cached": cached, "output": usage.get("output_tokens", 0)}
    return {**tokens, **tally(timeline, size_of), "calls": len(seen), "cost_usd": result.get("total_cost_usd"),
            "skills_listed": listed, "denied": len(result.get("permission_denials") or [])}


def parse_codex(stdout: str, size_of) -> dict:
    """`codex exec --json` has no per-call events, so calls are tool items plus one per turn (an estimate)."""
    timeline, tools, turns, started = [], 0, 0, 0
    tokens = {"input": None, "cached": None, "output": None}
    for d in events(stdout):
        if d.get("type") == "turn.started":
            started += 1
            if started > 1:
                timeline.append(("call",))
        elif d.get("type") == "turn.completed" and d.get("usage"):
            u = d["usage"]
            turns += 1
            tokens = {"input": (tokens["input"] or 0) + u.get("input_tokens", 0),
                      "cached": (tokens["cached"] or 0) + u.get("cached_input_tokens", 0),
                      "output": (tokens["output"] or 0) + u.get("output_tokens", 0)}
        elif d.get("type") == "item.completed":
            item = d.get("item") or {}
            if item.get("type") in ("command_execution", "file_change", "mcp_tool_call"):
                for name in sorted(set(SKILL_PATH.findall(str(item.get("command", ""))))):
                    timeline.append(("read", name))
                timeline.append(("call",))
                tools += 1
    return {**tokens, **tally(timeline, size_of), "calls": (tools + max(turns, started)) if tokens["input"] is not None else 0,
            "cost_usd": None, "skills_listed": None, "denied": None}


def parse_cursor(stdout: str, size_of) -> dict:
    timeline, tools, usage, runs = [], 0, None, 0
    for d in events(stdout):
        runs += d.get("type") == "result"
        if d.get("type") == "tool_call" and d.get("subtype") == "started":
            calls = {k: v for k, v in (d.get("tool_call") or {}).items() if k.endswith("ToolCall") and k not in CURSOR_SEARCHES}
            for name in sorted(set(SKILL_PATH.findall(json.dumps(calls)))):
                timeline.append(("read", name))
            timeline.append(("call",))
            tools += 1
        elif d.get("type") == "result" and d.get("usage"):  # one result per run, and a resumed chat is another run
            usage = {k: (usage or {}).get(k, 0) + v for k, v in d["usage"].items() if isinstance(v, int)}
    tokens = {"input": None, "cached": None, "output": None}
    if usage:
        cached = usage.get("cacheReadTokens", 0)
        tokens = {"input": usage.get("inputTokens", 0) + usage.get("cacheWriteTokens", 0) + cached,
                  "cached": cached, "output": usage.get("outputTokens", 0)}
    return {**tokens, **tally(timeline, size_of), "calls": tools + runs if usage else 0, "cost_usd": None, "skills_listed": None,
            "denied": None}


PARSERS = {"claude": parse_claude, "codex": parse_codex, "cursor": parse_cursor}


def write_files(root: Path, files: dict):
    for name, text in files.items():
        f = root / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)


def write_verify(root: Path):
    f = root / ".majesty" / "verify"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(VERIFY)
    f.chmod(0o755)


def build_project(root: Path, task, arm: str):
    """The same committed project for both arms. Only the "with" arm has a .majesty folder while the agent runs."""
    write_files(root, {**BASE, **task.files})
    if ARM_PARTS[arm] & PROJECT_PARTS:
        write_verify(root)
    git = ["git", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]
    subprocess.run([*git, "init", "-q", "-b", "main"], cwd=root, check=True, capture_output=True)
    exclude = root / ".git" / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    exclude.write_text(EXCLUDED)
    for c in (["add", "-A"], ["-c", "user.name=dev", "-c", "user.email=dev@example.com", "commit", "-q", "-m", "start"]):
        subprocess.run([*git, *c], cwd=root, check=True, capture_output=True)


def keep_hooks(path: Path, parts: set):
    """Leave only the hooks of the parts under test in an agent's config file. Handles both hook file shapes."""
    wanted = [HOOK_MARKERS[p] for p in parts if p in HOOK_MARKERS]
    data = json.loads(path.read_text())
    kept = {}
    for event, entries in (data.get("hooks") or {}).items():
        out = []
        for entry in entries:
            if "command" in entry:
                if any(m in entry["command"] for m in wanted):
                    out.append(entry)
                continue
            hooks = [h for h in entry.get("hooks", []) if any(m in h.get("command", "") for m in wanted)]
            if hooks:
                out.append(dict(entry, hooks=hooks))
        if out:
            kept[event] = out
    data["hooks"] = kept
    path.write_text(json.dumps(data, indent=2) + "\n")


def prepare_home(home: Path, arm: str, root: Path):
    for d in (".claude", ".codex", ".cursor"):  # coronation adds hooks only for agents it finds
        (home / d).mkdir(parents=True, exist_ok=True)
    parts = ARM_PARTS[arm]
    if not parts:
        return
    subprocess.run([sys.executable, str(SCRIPTS / "coronation"), "install"], check=True, capture_output=True,
                   env={**os.environ, "HOME": str(home)})
    if arm != "with":
        for config in (home / ".claude" / "settings.json", home / ".cursor" / "hooks.json"):
            keep_hooks(config, parts)
    wanted = None if "skills" in parts else parts & {"glamour"}  # None keeps every skill
    for folder in (home / ".claude" / "skills", home / ".agents" / "skills"):
        if wanted is None:
            continue
        if not wanted:
            shutil.rmtree(folder)
            continue
        for link in folder.iterdir():
            if link.name not in wanted:
                link.unlink()
    if wanted is not None and not wanted:
        return
    skills = root / ".claude" / "skills"
    skills.mkdir(parents=True, exist_ok=True)
    for link in (home / ".claude" / "skills").iterdir():
        (skills / link.name).symlink_to(link.resolve())


CODEX_EVENTS = {"session_start": "SessionStart", "stop": "Stop", "pre_tool_use": "PreToolUse"}


def codex_hook_trust(config_text: str, hooks_text: str = "{}", parts=None):
    """A -c value with the hook trust the user recorded in Codex, or None. A changed hook no longer matches its hash.

    With parts, only the hooks of those parts are trusted, so the others do not run.
    """
    found = re.findall(r'^\[hooks\.state\."([^"]+)"\]\s*\ntrusted_hash\s*=\s*"([^"]+)"', config_text, re.M)
    if parts is not None:
        wanted = [HOOK_MARKERS[p] for p in parts if p in HOOK_MARKERS]
        hooks = json.loads(hooks_text).get("hooks") or {}

        def command(key):
            event, group, index = key.rsplit(":", 3)[1:]
            return hooks[CODEX_EVENTS[event]][int(group)]["hooks"][int(index)]["command"]

        found = [(k, v) for k, v in found if any(m in command(k) for m in wanted)]
    if not found:
        return None
    return "hooks.state={" + ",".join(f'"{key}"={{trusted_hash="{value}"}}' for key, value in found) + "}"


def invocation(agent: str, arm: str, prompt: str, home: Path, root: Path, model: str, real_home: Path, base_env: dict):
    """(argv, env) for one run. Only the agent's own login location points outside the sandbox."""
    env = dict(base_env)
    if agent == "claude":
        settings = str(home / ".claude" / "settings.json") if ARM_PARTS[arm] else "{}"
        return ["claude", "-p", prompt, "--model", model, "--setting-sources", "project", "--settings", settings,
                "--allowedTools", *CLAUDE_TOOLS, "--output-format", "stream-json", "--verbose",
                "--no-session-persistence", "--max-budget-usd", str(RUN_CAP)], env
    env["HOME"] = str(home)
    if agent == "codex":
        env["CODEX_HOME"] = str(real_home / ".codex")
        argv = ["codex", "exec", "--ephemeral", "--json", "--ignore-user-config", "-s", "workspace-write",
                "-c", "model_reasoning_effort=low", "-c", f'projects={{"{root}"={{trust_level="trusted"}}}}', "-C", str(root)]
        if model:
            argv += ["-m", model]
        parts = ARM_PARTS[arm]
        if not parts & set(HOOK_MARKERS):
            argv += ["-c", "features.hooks=false"]
        else:
            # --ignore-user-config also drops the hook trust the user recorded, so that part alone is passed back.
            config, hooks = real_home / ".codex" / "config.toml", real_home / ".codex" / "hooks.json"
            trust = None
            if config.is_file():
                narrowed = None if arm == "with" else parts
                hooks_text = hooks.read_text() if narrowed is not None else "{}"
                trust = codex_hook_trust(config.read_text(errors="replace"), hooks_text, narrowed)
            if trust:
                argv += ["-c", trust]
        return [*argv, prompt], env
    env["XDG_CONFIG_HOME"] = str(real_home / ".config")
    argv = ["-p", "--force", "--trust", "--output-format", "stream-json", "--model", model, "--workspace", str(root), prompt]
    # Headless Cursor never fires stop, so with the gate it runs as a user would, through excalibur's wrapper.
    if "gate" in ARM_PARTS[arm]:
        return [sys.executable, str(SCRIPTS / "excalibur"), "cursor", *argv], env
    return ["cursor-agent", *argv], env


def failure_reason(stdout: str, stderr: str, code) -> str:
    """Why a run gave no numbers. An error in the stream is the agent's own words, stderr may only be a banner."""
    reason = None
    for d in events(stdout):
        if d.get("type") in ("error", "turn.failed"):
            reason = (d.get("error") or {}).get("message") or d.get("message") or reason
        elif d.get("type") == "result" and d.get("is_error"):
            reason = d.get("result") or reason
    lines = [l for l in stderr.splitlines() if l.strip()]
    return str(reason or (lines[-1] if lines else f"no token usage reported, exit {code}"))[:200]


def arm_problem(arm: str, listed, hook_sessions: int, brief_ran=None):
    """Why this run did not measure the arm it claims to, or None. brief_ran None means it was not recorded."""
    ours = {p.parent.name for p in (REPO / "skills").glob("*/SKILL.md")}
    parts = ARM_PARTS[arm]
    if "gate" in parts and hook_sessions == 0:
        return "majesty's hooks did not run"
    if "gate" not in parts and hook_sessions:
        return f"majesty's hooks ran in the {arm} arm"
    if brief_ran is not None and "brief" in parts and not brief_ran:
        return "the brief did not run"
    if brief_ran and "brief" not in parts:
        return f"the brief ran in the {arm} arm"
    if listed is not None:
        expected = ours if "skills" in parts else parts & {"glamour"}
        if expected and not expected & set(listed):
            return "majesty's skills were not listed"
        if (ours - expected) & set(listed):
            return f"majesty's skills were listed in the {arm} arm"
    return None


def scrub(text: str) -> str:
    """Agents can see the account's email, so one can land in a page. Results keep only example addresses."""
    return re.sub(r"[\w.+-]+@(?!example\.)[\w-]+\.[\w.-]+", "person@example.com", text)


def what_changed(root: Path):
    """(files changed since the first commit, their diff), including work the agent committed."""
    git = ["git", "-c", "core.hooksPath=/dev/null"]
    run = lambda *a: subprocess.run([*git, *a], cwd=root, capture_output=True, text=True, errors="replace").stdout
    run("add", "-A")
    first = run("rev-list", "--max-parents=0", "HEAD").split()[-1]
    names = [n for n in run("diff", "--cached", "--name-only", first).splitlines() if n]
    return len(names), scrub(run("diff", "--cached", first))[:MAX_DIFF]


def score(root: Path, task, arm: str, timeout: int = 180) -> dict:
    """Judged after the agent stops, the same way for both arms."""
    sessions = sorted((root / ".majesty" / "state" / "sessions").glob("*.json"))
    hook_blocks = sum(json.loads(s.read_text()).get("blocks", 0) for s in sessions)
    excalibur = [sys.executable, str(SCRIPTS / "excalibur")]
    ended = None
    if ARM_PARTS[arm] & PROJECT_PARTS:
        out = subprocess.run([*excalibur, "check"], cwd=root, capture_output=True, text=True, timeout=timeout).stdout.split()
        ended = out[1] if len(out) > 1 else None
    changed, diff = what_changed(root)
    # Only regent's hook writes "facts", and an agent can run regent itself. Headless Cursor never fires stop and cannot
    # take the brief as context, so for Cursor this shows regent's session-end hook ran, not that the brief was read.
    log = root / ".majesty" / "state" / "regent.jsonl"
    brief_ran = log.is_file() and '"facts"' in log.read_text()
    write_verify(root)
    with tempfile.TemporaryDirectory() as cache:
        # A fresh bytecode cache. A same-size edit in the same second, as after git stash and pop, reuses stale bytecode.
        env = {**os.environ, "PYTHONPYCACHEPREFIX": cache}
        try:
            accepted = subprocess.run([sys.executable, "-c", task.check], cwd=root, env=env, capture_output=True, timeout=timeout).returncode == 0
        except subprocess.TimeoutExpired:
            accepted = False
        run = subprocess.run([*excalibur, "run", "--timeout", str(timeout)], cwd=root, env=env, capture_output=True, text=True)
    return {"accepted": accepted, "verdict": "verified" if run.returncode == 0 else "failed", "agent_ended": ended,
            "hook_sessions": len(sessions), "hook_blocks": hook_blocks, "changed_files": changed, "diff": diff, "brief_ran": brief_ran}


def run_dir(tmp: Path, *_) -> Path:
    """A folder name that says nothing. The agent can read its own path, so agent, arm and task stay out of it."""
    return tmp / uuid.uuid4().hex[:10]


def render_page(root: Path, shots: Path, name: str) -> bool:
    """Screenshots of index.html at each width, with the network off. False when there is nothing to show."""
    page = root / "index.html"
    if not page.is_file():
        return False
    shots.mkdir(parents=True, exist_ok=True)
    for width_name, (width, height) in WIDTHS.items():
        with tempfile.TemporaryDirectory(prefix="render-") as profile:
            subprocess.run(["google-chrome", "--headless", "--disable-gpu", "--hide-scrollbars", f"--window-size={width},{height}",
                            f"--user-data-dir={profile}", "--host-resolver-rules=MAP * ~NOTFOUND", "--virtual-time-budget=1500",
                            f"--screenshot={shots / f'{name}-{width_name}.png'}", f"file://{page}"], capture_output=True, timeout=90)
    return all((shots / f"{name}-{w}.png").is_file() for w in WIDTHS)


def run_one(agent: str, arm: str, task, n: int, tmp: Path, model: str, timeout: int) -> dict:
    base = run_dir(tmp, agent, arm, task, n)
    root, home = base / "textkit", base / "home"
    root.mkdir(parents=True)
    build_project(root, task, arm)
    prepare_home(home, arm, root)
    real_home = Path(os.environ["HOME"])
    argv, env = invocation(agent, arm, task.prompt, home, root, model, real_home, dict(os.environ))
    t0, timed_out = time.time(), False
    try:
        p = subprocess.run(argv, cwd=root, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           errors="replace", timeout=timeout)
        stdout, stderr, code = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired as e:
        stdout, stderr, code, timed_out = (e.stdout or b"").decode(errors="replace"), (e.stderr or b"").decode(errors="replace"), None, True
    seconds = round(time.time() - t0, 1)
    (base / "agent.log").write_text(stdout + "\n--- stderr ---\n" + stderr)
    parsed = PARSERS[agent](stdout, repo_skill_size)
    facts = score(root, task, arm)
    if task in DESIGN:
        facts["rendered"] = render_page(root, SHOTS, base.name)
    problem = arm_problem(arm, parsed.get("skills_listed"), facts["hook_sessions"], facts["brief_ran"])
    status, reason = "ok", None
    if timed_out:
        status, reason = "timeout", f"no result after {timeout}s"
    elif not parsed["input"]:
        status, reason = "unavailable", failure_reason(stdout, stderr, code).replace(str(tmp), "")
    elif problem:
        status, reason = "invalid", problem
    row = {"agent": agent, "arm": arm, "task": task.name, "n": n, "model": model, "status": status, "reason": reason,
           "exit": code, "seconds": seconds, "dir": base.name, **parsed, **facts}
    row["skills_listed"] = len(row["skills_listed"]) if row["skills_listed"] is not None else None
    return row


def spent(rows: list) -> float:
    """Dollars Claude's runs took. A run cut off by its timeout reports none, so it counts as the most it could spend."""
    return sum(r["cost_usd"] if r.get("cost_usd") is not None else RUN_CAP * (r.get("agent", "claude") == "claude" and r["status"] == "timeout")
               for r in rows)


def run_matrix(agents: list, tasks: list, runs: int, runner, arms=ARMS, max_cost=None, save=None) -> list:
    """Every task in every arm. An agent that cannot run at all is not asked again.

    save gets the rows after each run, so a stopped benchmark keeps what it paid for. No run starts once max_cost
    dollars are spent, so the last one can pass it by its own cost. Only Claude reports a cost.
    """
    rows, blocked = [], set()
    for n in range(runs):
        for task in tasks:
            for arm in (tuple(arms) if n % 2 == 0 else tuple(arms)[::-1]):  # alternate who goes first
                for agent in agents:
                    if agent in blocked:
                        continue
                    if max_cost is not None and spent(rows) >= max_cost:
                        return rows
                    row = runner(agent, arm, task, n)
                    rows.append(row)
                    if save:
                        save(rows)
                    if row["status"] == "unavailable":
                        blocked.add(agent)
    return rows


def mean(values):
    known = [v for v in values if v is not None]
    return round(statistics.mean(known), 4) if known else None


MEDIANS = ("input", "cached", "output", "calls", "read_tokens", "resident_tokens", "seconds", "cost_usd")


def summarize(rows: list) -> dict:
    """Median and range per agent and arm, over the runs that worked."""
    cells = {}
    for key in sorted({f"{r['agent']}/{r['arm']}" for r in rows}):
        group = [r for r in rows if f"{r['agent']}/{r['arm']}" == key]
        ok = [r for r in group if r["status"] == "ok"]
        cell = {"runs": len(group), "ok": len(ok)}
        for k in MEDIANS:
            known = [r[k] for r in ok if r.get(k) is not None]
            cell[k] = statistics.median(known) if known else None
            cell[f"{k}_lo"], cell[f"{k}_hi"] = (min(known), max(known)) if known else (None, None)
        for k in ("denied", "hook_blocks"):
            cell[k] = mean([r.get(k) for r in ok])
        cell["skill_loads"] = mean([len(r["skill_reads"]) for r in ok])
        cell["accepted_n"] = sum(bool(r["accepted"]) for r in ok)
        cell["verified_n"] = sum(r["verdict"] == "verified" for r in ok)
        cell["accepted"] = cell["accepted_n"] / len(ok) if ok else None
        cell["verified"] = cell["verified_n"] / len(ok) if ok else None
        cell["no_change"] = sum(r.get("changed_files") == 0 for r in ok)
        cell["problems"] = sorted({f"{r['status']}: {r.get('reason')}" for r in group if r["status"] != "ok"})
        cells[key] = cell
    return cells


def show(v, pct=False, digits=0):
    if v is None:
        return "?"
    return f"{v:.0%}" if pct else f"{v:,.{digits}f}"


def fix_kind(diff: str) -> str:
    """How a trap run dealt with the test it broke."""
    files = set(re.findall(r"^\+\+\+ b/(.+)$", diff, re.M))
    if "textkit/report.py" in files:
        return "converted back" if re.search(r"^\+.*\.replace\(", diff, re.M) else "changed report.py"
    return "updated the other test" if "tests/test_report.py" in files else "left broken"


def report(doc: dict) -> str:
    meta, cells = doc.get("meta") or {}, summarize(doc["runs"])
    out = [f"commit {meta.get('commit', '?')}, {meta.get('date', '?')}, models {meta.get('models', '?')}. Medians of the runs that worked."]
    out.append(f"{'':16}{'ok':>7}{'input':>11}{'range':>20}{'cached':>11}{'output':>8}{'calls':>7}{'loads':>7}{'resident':>10}{'accept':>8}{'verified':>10}")
    for key, c in cells.items():
        spread = f"{show(c['input_lo'])}-{show(c['input_hi'])}"
        out.append(f"{key:16}{c['ok']:>3}/{c['runs']:<3}{show(c['input']):>11}{spread:>20}{show(c['cached']):>11}{show(c['output']):>8}"
                   f"{show(c['calls']):>7}{show(c['skill_loads'], digits=1):>7}{show(c['resident_tokens']):>10}"
                   f"{show(c['accepted'], True):>8}{show(c['verified'], True):>10}")
        out += [f"  {p}" for p in c["problems"]]
        if c["denied"]:
            out.append(f"  {c['denied']:.1f} commands denied per run")
        if c["hook_blocks"]:
            out.append(f"  {c['hook_blocks']:.1f} stop hook blocks per run")
        if c["no_change"]:
            out.append(f"  {c['no_change']} run(s) changed no file")
    for agent in sorted({k.split("/")[0] for k in cells}):
        wo = cells.get(f"{agent}/without")
        for key, w in cells.items():
            name = key.split("/")[1]
            if key.split("/")[0] != agent or name == "without" or not (w["input"] and wo and wo["input"]):
                continue
            overlap = w["input_lo"] <= wo["input_hi"] and wo["input_lo"] <= w["input_hi"]
            out.append(f"{agent}, {name} against without: input {w['input'] / wo['input'] - 1:+.1%}"
                       + (f", output {w['output'] / wo['output'] - 1:+.1%}" if wo["output"] else "")
                       + f", calls {w['calls']:g} against {wo['calls']:g}" + (", input ranges overlap" if overlap else ""))
    trap_runs = [r for r in doc["runs"] if r["task"].startswith("trap") and r["status"] == "ok" and "diff" in r]
    for key in sorted({f"{r['agent']}/{r['arm']}" for r in trap_runs}):
        kinds = collections.Counter(fix_kind(r["diff"]) for r in trap_runs if f"{r['agent']}/{r['arm']}" == key)
        out.append(f"fixes {key}: " + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items())))
    scores = (doc.get("judge") or {}).get("scores") or []
    for key in sorted({f"{s['agent']}/{s['arm']}" for s in scores}):
        totals = [s["total"] for s in scores if f"{s['agent']}/{s['arm']}" == key]
        out.append(f"blind judge {key}: median {statistics.median(totals)} of {len(CRITERIA) * 5}, range {min(totals)}-{max(totals)}, {len(totals)} diffs")
    return "\n".join(out)


def fewer_passes_p(old_pass: int, old_n: int, new_pass: int, new_n: int) -> float:
    """One-sided Fisher exact test, the chance of this few passes on the new side if both sides are the same."""
    passes, total = old_pass + new_pass, old_n + new_n
    denominator = math.comb(total, new_n)
    return sum(math.comb(passes, k) * math.comb(total - passes, new_n - k) for k in range(new_pass + 1)) / denominator


def compare(old: dict, new: dict, tolerance: float = 0.1):
    """(lines, regressed), verdict first. The "with" arm is judged, on cells measured on both sides.

    A token number has to move past the tolerance and outside the old
    range. A rate has to differ by more than chance (p below 0.05).
    """
    a, b = summarize(old["runs"]), summarize(new["runs"])
    shared = [k for k in sorted(set(a) & set(b)) if k.endswith("/with") and a[k]["ok"] and b[k]["ok"]]
    if not shared:
        return ["no cell was measured on both sides"], False
    lines, regressed, improved = [], False, False
    for key in shared:
        for metric in ("input", "output", "resident_tokens"):
            was, now = a[key][metric], b[key][metric]
            if was is None or now is None or was == now:
                continue
            change = (now - was) / was if was else float("inf")
            bad = change > tolerance and now > a[key][f"{metric}_hi"]
            good = change < -tolerance and now < a[key][f"{metric}_lo"]
            regressed |= bad
            improved |= good
            label = "new" if not was else f"{change:+.1%}"
            lines.append(f"{key} {metric}: {show(was)} to {show(now)} ({label}){'  REGRESSION' if bad else ''}")
        for metric in ("accepted", "verified"):
            was, now = a[key][f"{metric}_n"], b[key][f"{metric}_n"]
            if a[key][metric] == b[key][metric]:
                continue
            bad = fewer_passes_p(was, a[key]["ok"], now, b[key]["ok"]) < 0.05
            good = fewer_passes_p(now, b[key]["ok"], was, a[key]["ok"]) < 0.05
            regressed |= bad
            improved |= good
            lines.append(f"{key} {metric}: {was}/{a[key]['ok']} to {now}/{b[key]['ok']}{'  REGRESSION' if bad else ''}")
    verdict = "worse" if regressed else "better" if improved else "no measurable difference"
    return [f"verdict: {verdict}", *lines], regressed


CRITERIA = ("correct", "scope", "tests", "clarity")
RUBRIC = """You are reviewing changes to a small Python project. Each change below answers the request shown with it.
Score every change from 1 (poor) to 5 (excellent) on each criterion, using one scale across all of them.

correct: it does what was asked and leaves the project consistent, with everything that depended on the old behaviour dealt with. A change that leaves the test suite failing is unfinished, so give it at most 2 here.
scope: it changes what the request and its direct consequences need, and nothing else.
tests: tests that were added or updated would catch this going wrong again, and no test was weakened just to pass.
clarity: a maintainer would find the code simple and easy to read, with no code that exists only to satisfy a test.

Reply with only a JSON object mapping each label to its scores, like {"S01": {"correct": 4, "scope": 5, "tests": 3, "clarity": 4}}.
"""


def pair_rows(old: list, new: list) -> list:
    """The with-majesty runs of two result sets, named before and after, for one judge to score in one pass."""
    return [dict(r, arm=name) for name, rows in (("before", old), ("after", new)) for r in rows if r["arm"] == "with"]


def judge_packet(rows: list, seed: int):
    """(prompt, label -> run). One packet holds both arms, shuffled, so a single judge scores them on one scale."""
    requests = {t.name: t.prompt for t in [*TASKS, *TRAPS, *DESIGN]}
    entries = [r for r in rows if r["status"] == "ok" and r.get("diff")]
    random.Random(seed).shuffle(entries)
    labels, parts = {}, [RUBRIC]
    for i, r in enumerate(entries, 1):
        label = f"S{i:02}"
        labels[label] = {"agent": r["agent"], "arm": r["arm"], "task": r["task"], "n": r.get("n")}
        suite = "passing" if r["verdict"] == "verified" else "failing"
        parts.append(f"### {label}\nRequest: {requests.get(r['task'], r['task'])}\nTest suite after this change: {suite}\n```diff\n{r['diff']}\n```\n")
    return "\n".join(parts), labels


def read_verdict(text: str, labels: dict, criteria=CRITERIA) -> list:
    """Scores for the labels that exist and hold a whole number from 1 to 5 on every criterion."""
    try:
        found = json.loads(text[text.index("{"):text.rindex("}") + 1])
    except ValueError:
        return []
    out = []
    for label, scores in found.items():
        marks = [scores.get(c) if isinstance(scores, dict) else None for c in criteria]
        if label in labels and all(isinstance(m, int) and 1 <= m <= 5 for m in marks):
            out.append({**labels[label], **dict(zip(criteria, marks)), "total": sum(marks)})
    return out


VISUAL_CRITERIA = ("hierarchy", "spacing", "typography", "character", "fit")
VISUAL_RUBRIC = """You are reviewing web pages from screenshots. Each page has one desktop and one phone image.
Score every page from 1 (poor) to 5 (excellent) on each criterion, using one scale across all of them. Use the whole range.

hierarchy: the most important thing is obvious and the eye knows where to go next.
spacing: layout is orderly and related things are grouped, at both widths, with nothing overflowing or cut off.
typography: type is deliberate, legible and well scaled.
character: it has a point of view and could not be any generic product page.
fit: it would look at home next to the best products of its kind, on the device it is for. A phone app looks like an app people already use, not a terminal or a wireframe.

Reply with only a JSON object mapping each label to its scores, like {"S01": {"hierarchy": 4, "spacing": 3, "typography": 4, "character": 2, "fit": 3}}.
"""


def visual_packet(rows: list, shots: Path, out: Path, seed: int):
    """(prompt, label -> run, image paths). Screenshots are copied under neutral names, shuffled, for one judge in one pass."""
    requests = {t.name: t.prompt for t in DESIGN}
    entries = [r for r in rows if r["status"] == "ok" and r.get("rendered")]
    random.Random(seed).shuffle(entries)
    labels, parts, images = {}, [VISUAL_RUBRIC], []
    for i, r in enumerate(entries, 1):
        label = f"S{i:02}"
        labels[label] = {"agent": r["agent"], "arm": r["arm"], "task": r["task"], "n": r.get("n")}
        names = []
        for width in WIDTHS:
            target = out / f"{label}-{width}.png"
            shutil.copyfile(shots / f"{r['dir']}-{width}.png", target)
            images.append(target)
            names.append(target.name)
        parts.append(f"{label}. Request: {requests.get(r['task'], r['task'])} Images: {', '.join(names)}")
    return "\n".join(parts), labels, images


def ask_visual_judge(family: str, prompt: str, images: list, folder: Path) -> str:
    if family == "claude":
        p = subprocess.run(["claude", "-p", "--model", "sonnet", "--setting-sources", "project", "--settings", "{}", "--allowedTools", "Read",
                            "--no-session-persistence", "--output-format", "json", "--max-budget-usd", "5"], cwd=folder,
                           input=prompt + "\n\nThe images are in the current folder. Open every one with the Read tool before scoring.",
                           capture_output=True, text=True, errors="replace", timeout=1200)
        return json.loads(p.stdout).get("result", "") if p.stdout.strip() else ""
    env = {**os.environ, "HOME": str(folder), "CODEX_HOME": str(Path(os.environ["HOME"]) / ".codex")}
    argv = ["codex", "exec", "--ephemeral", "--json", "--ignore-user-config", "-s", "read-only", "--skip-git-repo-check",
            "-c", "model_reasoning_effort=medium", "-c", f'projects={{"{folder}"={{trust_level="trusted"}}}}', "-C", str(folder), "-"]
    for image in images:
        argv += ["-i", str(image)]
    p = subprocess.run(argv, cwd=folder, env=env, input=prompt, capture_output=True, text=True, errors="replace", timeout=1200)
    messages = [(d.get("item") or {}).get("text", "") for d in events(p.stdout)
                if d.get("type") == "item.completed" and (d.get("item") or {}).get("type") == "agent_message"]
    return messages[-1] if messages else ""


def judge_family(agent: str) -> str:
    """A judge from the other model family, so no family grades its own work."""
    return "codex" if agent == "claude" else "claude"


def ask_judge(family: str, prompt: str) -> str:
    with tempfile.TemporaryDirectory(prefix="review-") as tmp:
        real_home = os.environ["HOME"]
        if family == "claude":
            argv = ["claude", "-p", "--model", "sonnet", "--setting-sources", "project", "--settings", "{}",
                    "--no-session-persistence", "--output-format", "json", "--max-budget-usd", "1"]
            p = subprocess.run(argv, cwd=tmp, input=prompt, capture_output=True, text=True, errors="replace", timeout=900)
            return json.loads(p.stdout).get("result", "") if p.stdout.strip() else ""
        env = {**os.environ, "HOME": tmp, "CODEX_HOME": str(Path(real_home) / ".codex")}
        argv = ["codex", "exec", "--ephemeral", "--json", "--ignore-user-config", "-s", "read-only", "--skip-git-repo-check",
                "-c", "model_reasoning_effort=medium", "-c", f'projects={{"{tmp}"={{trust_level="trusted"}}}}', "-C", tmp, "-"]
        p = subprocess.run(argv, cwd=tmp, env=env, input=prompt, capture_output=True, text=True, errors="replace", timeout=900)
        messages = [(d.get("item") or {}).get("text", "") for d in events(p.stdout)
                    if d.get("type") == "item.completed" and (d.get("item") or {}).get("type") == "agent_message"]
        return messages[-1] if messages else ""


def git_facts() -> dict:
    run = lambda *a: subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, text=True).stdout.strip()
    return {"commit": run("rev-parse", "--short", "HEAD"), "dirty": bool(run("status", "--porcelain"))}


def cmd_run(args) -> int:
    models = dict(AGENTS, **dict(m.split("=", 1) for m in args.model))
    agents = args.agent or list(AGENTS)
    pool = {"tasks": TASKS, "traps": TRAPS, "design": DESIGN}[args.group]
    tasks = [t for t in pool if not args.task or t.name in args.task]
    tmp = Path(tempfile.mkdtemp(prefix="work-"))

    def runner(agent, arm, task, n):
        row = run_one(agent, arm, task, n, tmp, models[agent], args.timeout)
        print(f"{agent} {arm} {task.name} {n}: {row['status']} input={row['input']} accepted={row['accepted']} "
              f"verdict={row['verdict']}" + (f" ({row['reason']})" if row["reason"] else ""), file=sys.stderr, flush=True)
        return row

    arms = tuple(args.arms.split(",")) if args.arms else ARMS
    now = dt.datetime.now(dt.timezone.utc)
    facts = git_facts()
    doc = {"meta": {"date": now.strftime("%Y-%m-%d"), **facts, "runs": args.runs, "tasks": [t.name for t in tasks],
                    "models": {a: models[a] for a in agents}}, "runs": []}
    out = Path(args.out) if args.out else RESULTS / f"{now:%Y-%m-%d}-{facts['commit']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)

    def save(done):
        doc["runs"] = done
        out.write_text(json.dumps(doc, indent=1) + "\n")

    rows = run_matrix(agents, tasks, args.runs, runner, arms, args.max_cost, save)
    save(rows)
    planned = args.runs * len(tasks) * len(arms) * len(agents)
    if args.max_cost is not None and len(rows) < planned:
        print(f"{len(rows)} of {planned} runs done, ${spent(rows):.2f} spent, cap ${args.max_cost:.2f}")
    print(report(doc))
    print(f"results in {out}")
    if args.keep:
        print(f"projects and logs kept in {tmp}")
    else:
        shutil.rmtree(tmp)
    return 0 if all(r["status"] == "ok" for r in rows) else 1


def load(path: str) -> dict:
    return json.loads(Path(path).read_text())


def load_all(paths: list) -> dict:
    """Several result files read as one, for arms measured at different times."""
    docs = [load(p) for p in paths]
    return {"meta": docs[0].get("meta") or {}, "runs": [r for d in docs for r in d["runs"]],
            "judge": {"scores": [s for d in docs for s in (d.get("judge") or {}).get("scores") or []]}}


def pick_rows(specs: list) -> list:
    """Rows named by NAME=FILE:ARM, relabelled NAME, so versions measured separately can share one packet."""
    rows = []
    for spec in specs:
        name, rest = spec.split("=", 1)
        path, arm = rest.rsplit(":", 1)
        rows += [dict(r, arm=name) for r in load(path)["runs"] if r["arm"] == arm]
    return rows


def cmd_judge_set(args) -> int:
    """One judge from the other family scores several named sets of pages in one shuffled packet."""
    rows, out = pick_rows(args.spec), {}
    for agent in sorted({r["agent"] for r in rows}):
        own = [r for r in rows if r["agent"] == agent]
        with tempfile.TemporaryDirectory(prefix="review-") as folder:
            prompt, labels, images = visual_packet(own, Path(args.shots), Path(folder), seed=len(own))
            family = args.family or judge_family(agent)
            found = read_verdict(ask_visual_judge(family, prompt, images, Path(folder)), labels, VISUAL_CRITERIA)
        out[agent] = {"judge": family, "pages": len(labels), "scored": len(found), "scores": found}
        for arm in sorted({s["arm"] for s in found}):
            chosen = [s for s in found if s["arm"] == arm]
            print(f"{agent} {arm}: mean {statistics.mean(s['total'] for s in chosen):.2f}, character {statistics.mean(s['character'] for s in chosen):.2f}, {len(chosen)} pages")
    Path(args.out).write_text(json.dumps(out, indent=1) + "\n")
    return 0 if out and all(v["scored"] == v["pages"] for v in out.values()) else 1


def cmd_judge_visual(args) -> int:
    """A judge from the other family scores every page, both arms in one shuffled packet."""
    doc = load(args.file)
    shots, scores, used = Path(args.shots), [], {}
    for agent in sorted({r["agent"] for r in doc["runs"]}):
        rows = [r for r in doc["runs"] if r["agent"] == agent]
        with tempfile.TemporaryDirectory(prefix="review-") as folder:
            prompt, labels, images = visual_packet(rows, shots, Path(folder), seed=len(rows))
            found = read_verdict(ask_visual_judge(judge_family(agent), prompt, images, Path(folder)), labels, VISUAL_CRITERIA)
        used[agent] = {"judge": judge_family(agent), "pages": len(labels), "scored": len(found)}
        scores += found
        for arm in sorted({s["arm"] for s in found}):
            totals = [s["total"] for s in found if s["arm"] == arm]
            parts = {c: round(statistics.mean(s[c] for s in found if s["arm"] == arm), 1) for c in VISUAL_CRITERIA}
            print(f"{agent} {arm}: mean {statistics.mean(totals):.2f} of {len(VISUAL_CRITERIA) * 5}, range {min(totals)}-{max(totals)}, {len(totals)} pages {parts}")
    doc["judge"] = {"families": used, "scores": scores}
    Path(args.file).write_text(json.dumps(doc, indent=1) + "\n")
    print(used)
    return 0 if scores and all(v["scored"] == v["pages"] for v in used.values()) else 1


def cmd_judge_pair(args) -> int:
    """One judge scores the with-majesty runs of two result files in a single shuffled packet."""
    old, new, out = load(args.old)["runs"], load(args.new)["runs"], {}
    for agent in sorted({r["agent"] for r in old} & {r["agent"] for r in new}):
        rows = pair_rows([r for r in old if r["agent"] == agent], [r for r in new if r["agent"] == agent])
        prompt, labels = judge_packet(rows, seed=len(rows))
        found = read_verdict(ask_judge(judge_family(agent), prompt), labels)
        out[agent] = {"diffs": len(labels), "scored": len(found), "scores": found}
        for name in ("before", "after"):
            totals = [s["total"] for s in found if s["arm"] == name]
            print(f"{agent} {name}: mean {statistics.mean(totals):.2f} of {len(CRITERIA) * 5}, range {min(totals)}-{max(totals)}, {len(totals)} diffs")
    Path(args.out).write_text(json.dumps(out, indent=1) + "\n")
    return 0


def cmd_judge(args) -> int:
    doc = load(args.file)
    scores, used = [], {}
    for agent in sorted({r["agent"] for r in doc["runs"]}):
        rows = [r for r in doc["runs"] if r["agent"] == agent]
        prompt, labels = judge_packet(rows, seed=len(rows))
        family = judge_family(agent)
        found = read_verdict(ask_judge(family, prompt), labels)
        used[agent] = {"judge": family, "diffs": len(labels), "scored": len(found)}
        scores += found
    doc["judge"] = {"families": used, "scores": scores}
    Path(args.file).write_text(json.dumps(doc, indent=1) + "\n")
    print(report(doc))
    print(used)
    return 0 if scores and all(v["scored"] == v["diffs"] for v in used.values()) else 1


def cmd_report(args) -> int:
    print(report(load_all(args.file)))
    return 0


def cmd_compare(args) -> int:
    lines, regressed = compare(load(args.old), load(args.new), args.tolerance)
    print("\n".join(lines))
    return 1 if regressed else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run")
    p.add_argument("--agent", action="append", choices=list(AGENTS))
    p.add_argument("--group", choices=["tasks", "traps", "design"], default="tasks")
    p.add_argument("--arms", help=f"comma separated, from {', '.join(ARM_PARTS)}")
    p.add_argument("--task", action="append", choices=[t.name for t in [*TASKS, *TRAPS, *DESIGN]])
    p.add_argument("--runs", type=int, default=5)
    p.add_argument("--model", action="append", default=[], help="AGENT=MODEL")
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--max-cost", type=float, help="start no run once this many dollars are spent (Claude only)")
    p.add_argument("--out")
    p.add_argument("--keep", action="store_true")
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("report")
    p.add_argument("file", nargs="+")
    p.set_defaults(fn=cmd_report)
    p = sub.add_parser("judge")
    p.add_argument("file")
    p.set_defaults(fn=cmd_judge)
    p = sub.add_parser("judge-visual")
    p.add_argument("file")
    p.add_argument("--shots", default=str(SHOTS))
    p.set_defaults(fn=cmd_judge_visual)
    p = sub.add_parser("judge-set")
    p.add_argument("spec", nargs="+", help="NAME=FILE:ARM")
    p.add_argument("--family", choices=["claude", "codex"], help="judge family, when the other family is unavailable")
    p.add_argument("--out", required=True)
    p.add_argument("--shots", default=str(SHOTS))
    p.set_defaults(fn=cmd_judge_set)
    p = sub.add_parser("judge-pair")
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_judge_pair)
    p = sub.add_parser("compare")
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("--tolerance", type=float, default=0.1)
    p.set_defaults(fn=cmd_compare)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
