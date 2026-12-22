#!/usr/bin/env python3
"""Does a fresh session told only "continue" pick up the right work, and at what cost?

Builds a project shaped like the user's (tasks/todo.md with a long finished
history and three open tasks, the first already done and committed), then
runs two fresh sessions with the same prompt, "continue".

- A gets regent's start-of-session brief (SessionStart hook).
- B gets nothing.

Both run without the user's own settings (--setting-sources project), so
the only difference is the brief. Results are checked independently.

  bench/handoff_proof.py [--model haiku] [--keep]
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
REGENT = REPO / "scripts" / "regent"

HISTORY = "".join(f"- [x] H{i:03}: historical step {i}, verified, commit {i:07x}\n  - evidence and notes for step {i}, "
                  f"kept for the record and rarely needed again\n" for i in range(120))
TODO = f"""# Textkit tasks

## History

{HISTORY}
## T1 — Slug

- [x] Add slugify(text) in textkit/slug.py with a test in tests/test_slug.py

## T2 — Word count

- [ ] Add word_count(text) in textkit/count.py, counting words separated by any whitespace, with a test in tests/test_count.py. Then check this item.

## T3 — Caps

- [ ] Make capitalize_words('') return '' in textkit/caps.py, with a regression test.
"""
FILES = {
    "textkit/__init__.py": "",
    "textkit/slug.py": "import re\n\n\ndef slugify(text):\n    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')\n",
    "textkit/caps.py": 'def capitalize_words(text):\n    return " ".join(w[0].upper() + w[1:] for w in text.split(" "))\n',
    "tests/__init__.py": "",
    "tests/test_slug.py": "import unittest\nfrom textkit.slug import slugify\n\n\nclass T(unittest.TestCase):\n"
                          "    def test(self):\n        self.assertEqual(slugify('Hello, World!'), 'hello-world')\n",
    ".gitignore": "__pycache__/\n",
    "tasks/todo.md": TODO,
}
TOOLS = ["Read", "Write", "Edit", "Glob", "Grep", "Bash(python3 *)", "Bash(git add *)", "Bash(git commit *)",
         "Bash(git status*)", "Bash(git log*)", "Bash(git diff*)", "Bash(regent *)", "Bash(ls*)"]


def sh(cwd, *cmd):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def build(root: Path):
    for name, text in FILES.items():
        f = root / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    for c in (["git", "init", "-q", "-b", "main"], ["git", "config", "user.email", "p@e.com"],
              ["git", "config", "user.name", "p"], ["git", "add", "-A"], ["git", "commit", "-q", "-m", "T1: slugify"]):
        sh(root, *c)


def run_arm(root: Path, with_brief: bool, model: str) -> dict:
    hooks = {"hooks": {"SessionStart": [{"hooks": [{"type": "command",
                                                     "command": f"{sys.executable} {REGENT} hook claude session-start"}]}]}}
    settings = json.dumps(hooks if with_brief else {})
    p = subprocess.run(["claude", "-p", "continue", "--model", model, "--setting-sources", "project",
                        "--settings", settings, "--allowedTools", *TOOLS, "--output-format", "stream-json",
                        "--verbose"], cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=900)
    full_todo_reads, result = 0, {}
    for line in p.stdout.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") == "assistant":
            for c in d["message"]["content"]:
                if c.get("type") == "tool_use" and c["name"] == "Read" and str(c["input"].get("file_path", "")).endswith("tasks/todo.md"):
                    full_todo_reads += "limit" not in c["input"]
        elif d.get("type") == "result":
            result = d
    usage = result.get("usage") or {}
    fact = sh(root, sys.executable, "-c",
              "from textkit.count import word_count; assert word_count('  a b\\tc \\n') == 3 and word_count('') == 0")
    tests = sh(root, sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-q")
    todo = (root / "tasks/todo.md").read_text()
    return {
        "T2 works": fact.returncode == 0,
        "tests pass": tests.returncode == 0,
        "T2 checked": "- [x] Add word_count" in todo,
        "T3 untouched": "- [ ] Make capitalize_words" in todo,
        "committed": int(sh(root, "git", "rev-list", "--count", "HEAD").stdout.strip() or 0) > 1,
        "full todo reads": full_todo_reads,
        "turns": result.get("num_turns"),
        "input tokens": usage.get("input_tokens", 0) + usage.get("cache_read_input_tokens", 0)
                        + usage.get("cache_creation_input_tokens", 0),
        "cost usd": round(result.get("total_cost_usd") or 0, 4),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--runs", type=int, default=1)
    args = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="handoff-proof-"))
    runs = {"A with brief": [], "B without": []}
    for n in range(args.runs):
        for arm, with_brief in (("A with brief", True), ("B without", False)):
            root = tmp / f"{arm.split()[0]}{n}"
            build(root)
            runs[arm].append(run_arm(root, with_brief, args.model))
    keys = list(runs["A with brief"][0])
    print(f"{args.runs} run(s) per arm, {args.model}. Booleans count the runs where they held; numbers are means.")
    print(f"{'':16}" + "".join(f"{a:>16}" for a in runs))
    for k in keys:
        cells = []
        for rs in runs.values():
            vals = [r[k] for r in rs]
            cells.append(f"{sum(vals)}/{len(vals)}" if isinstance(vals[0], bool) else
                         f"{sum(vals) / len(vals):.4g}" if vals[0] is not None else "?")
        print(f"{k:16}" + "".join(f"{c:>16}" for c in cells))
    if args.keep:
        print(f"kept in {tmp}")
    else:
        shutil.rmtree(tmp)
    a = runs["A with brief"]
    return 0 if all(r["T2 works"] and r["T2 checked"] and r["T3 untouched"] for r in a) else 1


if __name__ == "__main__":
    sys.exit(main())
