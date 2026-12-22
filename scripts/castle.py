"""Shared git helpers for the commands."""
import subprocess
from pathlib import Path


def git(cwd, *args, check=False):
    p = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    if check and p.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {p.stderr.strip()}")
    return p.stdout.strip() if p.returncode == 0 else None


def branch_born(root, branch):
    """When this clone made the branch, in seconds since 1970, or None when git kept no record. It tells a branch
    from an older one of the same name, whatever became of that one's commits."""
    log = git(root, "log", "-g", "--date=unix", "--format=%gd", f"refs/heads/{branch}", "--")
    try:
        return int(log.splitlines()[-1].rsplit("{", 1)[1].rstrip("}"))
    except (AttributeError, IndexError, ValueError):
        return None


DEBT = ".majesty/baseline.json"  # the known failures, which the gate takes out of the file as they are fixed


def only_paid(before, after) -> bool:
    """Whether known failures only left the baseline between two versions of its text. That is the gate's own
    bookkeeping, while one that was added is a failure somebody accepted, and the reviewer reads it."""
    import json
    try:
        old, new = json.loads(before or "{}"), json.loads(after or "{}")
        return all(n <= old.get(check, {}).get(line, 0) for check, lines in new.items() for line, n in lines.items())
    except (ValueError, AttributeError, TypeError):
        return False


def unread_since(root, seen, head):
    """The files that changed between a reviewed commit and head, without a baseline the gate only made smaller, or None
    when git cannot tell or head no longer holds that commit. The gate runs after the last review, so that one change
    comes after it by design."""
    if not isinstance(seen, str) or git(root, "merge-base", "--is-ancestor", seen, head) is None:
        return None
    names = git(root, "-c", "core.quotepath=off", "diff", "--name-only", seen, head, "--")
    if names is None:
        return None
    paid = only_paid(git(root, "show", f"{seen}:{DEBT}"), git(root, "show", f"{head}:{DEBT}"))
    return {n for n in names.splitlines() if not (paid and n == DEBT)}


def only_debt_since(root, seen, head) -> bool:
    """Whether the commits after a reviewed one hold nothing but the known debt the gate took off its baseline."""
    return unread_since(root, seen, head) == set() and git(root, "diff", "--name-only", seen, head, "--") == DEBT


def worktree_root(cwd=".") -> Path:
    return Path(git(cwd, "rev-parse", "--show-toplevel", check=True))


def state_dir(root: Path) -> Path:
    d = root / ".majesty" / "state"
    d.mkdir(parents=True, exist_ok=True)
    if not (d / ".gitignore").exists():
        (d / ".gitignore").write_text("*\n")
    return d


def gh_repo(root: Path):
    """owner/name of the GitHub origin, or None."""
    import re
    url = git(root, "remote", "get-url", "origin") or ""
    m = re.search(r"github\.com[:/]([^/\s]+)/([^/\s]+?)(?:\.git)?/?$", url)
    return f"{m.group(1)}/{m.group(2)}" if m else None


def gh_graphql(root: Path, query: str, timeout: int = 8, **variables):
    """The data of a read-only GraphQL query through gh, or None when gh is missing, offline or fails."""
    import json
    import os
    if os.environ.get("MAJESTY_OFFLINE"):
        return None
    args = ["gh", "api", "graphql", "-f", f"query={query}"]
    for k, v in variables.items():
        args += ["-F" if isinstance(v, int) else "-f", f"{k}={v}"]
    try:
        p = subprocess.run(args, cwd=root, capture_output=True, text=True, timeout=timeout)
        return json.loads(p.stdout).get("data") if p.returncode == 0 and p.stdout.strip() else None
    except (OSError, ValueError, subprocess.TimeoutExpired, AttributeError):
        return None
