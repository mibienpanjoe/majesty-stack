"""Agent hook configuration that coronation installs.

Each agent gets these hooks:
- session start  `excalibur hook <agent> session-start` records the tree's baseline,
                 and `regent hook <agent> session-start` injects the start-of-session brief;
- stop           `excalibur hook <agent> stop` is the done-gate,
                 and `regent hook <agent> stop` logs the facts for the next session;
- the user's message  `excalibur hook <agent> prompt` notes what the files were, so the stop hook only judges
  what changed during the turn, and `regent hook <agent> prompt` adds one line when GitHub changed for the
  user since their last message (Claude Code and Codex, whose prompt hooks can add context);
- before a shell command  `heraldry hook <agent> pre-tool` refuses AI attribution
  in commit messages and pull request bodies;
- session end (Cursor only)  the same two scripts with `session-end`. cursor-agent -p never
  fires stop (checked on 2026.09.18), so this is where its facts are logged and an
  unverified ending is recorded. It cannot block, so `excalibur cursor` wraps headless runs.

Config files are merged, never replaced. Only entries whose command
contains one of MARKERS are added or removed, the original file is backed
up once to <file>.majesty-bak, and a file that is not valid JSON is
refused rather than overwritten.

File formats (checked against each agent's code, 2026-11-07):
- Claude Code  ~/.claude/settings.json  {"hooks": {"Stop": [{"matcher"?, "hooks": [{"type": "command", ...}]}]}}
- Codex        ~/.codex/hooks.json      same shape as Claude Code
- Cursor       ~/.cursor/hooks.json     {"version": 1, "hooks": {"stop": [{"command": ...}]}}
- Antigravity  ~/.gemini/config/hooks.json  {"majesty": {"SessionStart": [{"type": "command", ...}],
               "PreToolUse": [{"matcher": "run_command", "hooks": [{"type": "command", ...}]}], ...}}
"""
import json
import shutil
from pathlib import Path

import realms as R

MARKERS = ("excalibur hook", "heraldry hook", "regent hook")

# agent -> [(event key in the agent's config, script, our event name, matcher or None)]
SPECS = {
    "claude": [("SessionStart", "excalibur", "session-start", None),
               ("SessionStart", "regent", "session-start", None),
               ("Stop", "excalibur", "stop", None),
               ("Stop", "regent", "stop", None),
               ("PreToolUse", "heraldry", "pre-tool", "Bash"),
               ("UserPromptSubmit", "excalibur", "prompt", None),
               ("UserPromptSubmit", "regent", "prompt", None)],
    "codex": [("SessionStart", "excalibur", "session-start", None),
              ("SessionStart", "regent", "session-start", None),
              ("Stop", "excalibur", "stop", None),
              ("Stop", "regent", "stop", None),
              ("PreToolUse", "heraldry", "pre-tool", None),
              ("UserPromptSubmit", "excalibur", "prompt", None),
              ("UserPromptSubmit", "regent", "prompt", None)],
    "cursor": [("sessionStart", "excalibur", "session-start", None),
               ("sessionStart", "regent", "session-start", None),
               ("stop", "excalibur", "stop", None),
               ("stop", "regent", "stop", None),
               ("sessionEnd", "excalibur", "session-end", None),
               ("sessionEnd", "regent", "session-end", None),
               ("beforeShellExecution", "heraldry", "pre-tool", None),
               ("beforeSubmitPrompt", "excalibur", "prompt", None)],
    "antigravity": [("SessionStart", "excalibur", "session-start", None),
                    ("SessionStart", "regent", "session-start", None),
                    ("PreInvocation", "excalibur", "prompt", None),
                    ("PreToolUse", "heraldry", "pre-tool", "run_command"),
                    ("Stop", "excalibur", "stop", None),
                    ("Stop", "regent", "stop", None)],
}


def command(script: str, agent: str, event: str) -> str:
    return f"{R.REPO / 'scripts' / script} hook {agent} {event}"


def targets() -> dict:
    h = R.home()
    return {
        "claude": h / ".claude" / "settings.json",
        "codex": h / ".codex" / "hooks.json",
        "cursor": h / ".cursor" / "hooks.json",
        "antigravity": h / ".gemini" / "config" / "hooks.json",
    }


class BadConfig(Exception):
    pass


def load(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text() or "{}")
    except ValueError as e:
        raise BadConfig(f"{path} is not valid JSON ({e}); left untouched")
    if not isinstance(data, dict):
        raise BadConfig(f"{path} is not a JSON object; left untouched")
    return data


def save(path: Path, data: dict):
    backup = path.with_name(path.name + ".majesty-bak")
    if path.exists() and not backup.exists():
        shutil.copy2(path, backup)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def ours(cmd) -> bool:
    return any(m in str(cmd) for m in MARKERS)


def _commands(agent: str, entries: list) -> list:
    if agent == "cursor":
        return [e.get("command", "") for e in entries if isinstance(e, dict)]
    if agent == "antigravity":
        out = []
        for e in entries:
            if not isinstance(e, dict):
                continue
            if "hooks" in e:
                out += [h.get("command", "") for h in (e.get("hooks") or []) if isinstance(h, dict)]
            elif "command" in e:
                out.append(e.get("command", ""))
        return out
    return [h.get("command", "") for e in entries if isinstance(e, dict)
            for h in e.get("hooks", []) if isinstance(h, dict)]


def _strip(agent: str, entries: list) -> list:
    """entries without majesty's hooks; groups left empty are dropped."""
    if agent == "cursor":
        return [e for e in entries if not ours(e.get("command", ""))]
    if agent == "antigravity":
        out = []
        for e in entries:
            if not isinstance(e, dict):
                out.append(e)
                continue
            if "hooks" in e:
                kept = [h for h in (e.get("hooks") or []) if not ours(h.get("command", ""))]
                if kept or not e.get("hooks"):
                    out.append(dict(e, hooks=kept))
            elif not ours(e.get("command", "")):
                out.append(e)
        return out
    out = []
    for e in entries:
        if not isinstance(e, dict):
            out.append(e)
            continue
        kept = [h for h in e.get("hooks", []) if not ours(h.get("command", ""))]
        if kept or not e.get("hooks"):
            out.append(dict(e, hooks=kept))
    return out


def _container(agent: str) -> str:
    return "majesty" if agent == "antigravity" else "hooks"


def state(agent: str) -> str:
    """installed | partial | missing | stale | invalid"""
    try:
        hooks = load(targets()[agent]).get(_container(agent)) or {}
    except BadConfig:
        return "invalid"
    if not isinstance(hooks, dict):
        return "invalid"
    found = 0
    for key, script, event, _ in SPECS[agent]:
        mine = [c for c in _commands(agent, hooks.get(key) or []) if f"{script} hook" in str(c)]
        if mine == [command(script, agent, event)]:
            found += 1
        elif mine:
            return "stale"
    total = len(SPECS[agent])
    return "installed" if found == total else ("partial" if found else "missing")


def install(agent: str):
    path = targets()[agent]
    data = load(path)
    hooks = data.setdefault(_container(agent), {})
    if agent == "cursor":
        data.setdefault("version", 1)
    for key in {k for k, *_ in SPECS[agent]}:
        hooks[key] = _strip(agent, hooks.get(key) or [])
    for key, script, event, matcher in SPECS[agent]:
        cmd = command(script, agent, event)
        if agent == "cursor":
            entry = {"command": cmd}
        elif agent == "antigravity":
            handler = {"type": "command", "command": cmd, "timeout": 120}
            entry = {"matcher": matcher, "hooks": [handler]} if matcher else handler
        else:
            entry = {"hooks": [{"type": "command", "command": cmd, "timeout": 120}]}
            if matcher:
                entry = {"matcher": matcher, **entry}
        hooks[key].append(entry)
    save(path, data)


def uninstall(agent: str) -> bool:
    path = targets()[agent]
    if not path.exists():
        return False
    data = load(path)
    container = _container(agent)
    hooks = data.get(container) or {}
    if not isinstance(hooks, dict):
        return False
    changed = False
    for key in {k for k, *_ in SPECS[agent]}:
        if key in hooks:
            stripped = _strip(agent, hooks[key])
            if stripped != hooks[key]:
                changed = True
                if stripped:
                    hooks[key] = stripped
                else:
                    del hooks[key]
    if changed:
        if agent == "antigravity" and not hooks:
            data.pop(container, None)
        save(path, data)
    return changed


# Claude Code adds a co-author trailer and a PR footer unless told not to.
ATTRIBUTION_OFF = {"commit": "", "pr": "", "sessionUrl": False}


def attribution_state() -> str:
    """off | on | invalid, for Claude Code's user settings."""
    try:
        current = load(targets()["claude"]).get("attribution")
    except BadConfig:
        return "invalid"
    return "off" if current == ATTRIBUTION_OFF else "on"


def attribution_off():
    path = targets()["claude"]
    data = load(path)
    data["attribution"] = dict(ATTRIBUTION_OFF)
    save(path, data)
