"""Shared facts about where agents look for skills.

Each realm is one user-level skill folder. Which agents read it was
checked in each agent's code, then confirmed with the skill listings of
Claude Code, Codex, OpenCode and Gemini (2026-11-07; Cursor not yet run):

- ~/.claude/skills  Claude Code; Cursor and OpenCode also read it
- ~/.agents/skills  Codex, OpenCode, Cursor and Gemini CLI

Gemini also reads ~/.gemini/skills, but a copy there makes `gemini skills
list` report a conflict with ~/.agents/skills, so majesty does not
install there. The same goes for ~/.codex/skills and ~/.cursor/skills:
no agent should see a skill more often than needed.
"""
import json
import os
import re
import subprocess
from pathlib import Path

# GitHub's annotation on a job that never ran because the account's Actions billing is blocked. Such a check
# failed without running anything, so it says nothing about the change.
CI_BILLING = re.compile(r"job was not started because .{0,80}(?:payments have failed|spending limit)", re.I | re.S)


def ci_never_started(messages) -> bool:
    """True when a check's annotations say the job never started for billing."""
    return any(CI_BILLING.search(m or "") for m in messages)

REPO = Path(__file__).resolve().parent.parent
SKILLS = REPO / "skills"
LEGACY_FILE = SKILLS / "legacy-names.json"


def home() -> Path:
    return Path(os.environ.get("HOME", str(Path.home())))


def preferences() -> dict:
    """The user's own choices, from ~/.majesty/preferences.json. A missing or broken file means the defaults."""
    try:
        own = json.loads((home() / ".majesty" / "preferences.json").read_text())
    except (OSError, ValueError):
        return {}
    return own if isinstance(own, dict) else {}


def attribution_allowed() -> bool:
    """True when the user lets AI tools sign commits and pull requests ("attribution": "allow")."""
    return preferences().get("attribution") == "allow"


def repo_ownership(root: Path) -> str:
    """mine | other | unknown. No origin is local work, so mine. A fork is someone else's project."""
    def run(*cmd):
        try:
            return subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=15).stdout.rstrip("\n")
        except (OSError, subprocess.TimeoutExpired):
            return ""
    if not run("git", "remote", "get-url", "origin"):
        return "mine"
    repo = run("gh", "repo", "view", "--json", "owner,isFork", "--jq", "[.owner.login,.isFork]|@tsv").split("\t")
    login = run("gh", "api", "user", "--jq", ".login")
    if len(repo) != 2 or not repo[0] or not login:
        return "unknown"
    return "mine" if repo[0] == login and repo[1] == "false" else "other"


def second_hand_hook(agent: str, payload: dict) -> bool:
    """True when Cursor runs a hook written for Claude Code. Cursor also loads ~/.claude/settings.json, so every
    majesty hook would fire twice there, once in a format Cursor does not read. Cursor's own hooks do the work."""
    if agent != "claude" or not isinstance(payload, dict):
        return False
    return bool(payload.get("cursor_version") or payload.get("conversation_id")
                or "/.cursor/" in str(payload.get("transcript_path") or ""))


def gate_log() -> Path:
    """One file per machine, since hoard reports on every project. excalibur writes it and hoard reads it."""
    return home() / ".local" / "share" / "majesty" / "gate-events.jsonl"


def log_event(project, agent: str, event: str, detail: str, **extra):
    """Add a line to the gate log hoard reads. A rule that fires passes its decree id as rule=. The log is a record
    only, so failing to write it must never touch what the caller decides."""
    import datetime as dt
    import json
    entry = {"ts": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "project": str(project),
             "agent": agent, "event": event, "detail": detail, **extra}
    try:
        path = gate_log()
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError:
        pass


def realms() -> dict:
    h = home()
    return {
        "claude": h / ".claude" / "skills",
        "agents": h / ".agents" / "skills",
    }


def all_skill_dirs() -> list:
    """Every user-level folder any supported agent reads, majesty's or not."""
    h = home()
    return [
        h / ".claude" / "skills",
        h / ".agents" / "skills",
        h / ".gemini" / "skills",
        h / ".codex" / "skills",
        h / ".cursor" / "skills",
        h / ".config" / "opencode" / "skills",
    ]


def repo_skills(skills_dir: Path = SKILLS) -> dict:
    """name -> folder, for every folder in skills/ that holds a SKILL.md."""
    out = {}
    if skills_dir.is_dir():
        for d in sorted(skills_dir.iterdir()):
            if d.is_dir() and (d / "SKILL.md").is_file():
                out[d.name] = d
    return out


def legacy_names(path: Path = LEGACY_FILE) -> dict:
    """old name -> new name, for skills renamed when they moved into majesty."""
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))
